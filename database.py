"""PostgreSQL support for the application's SQLite-style queries."""
import re
import sqlite3
import hashlib
import inspect
import json
from dataclasses import dataclass
from datetime import datetime, timezone


class Row(dict):
    def __getitem__(self, key):
        return tuple(self.values())[key] if isinstance(key, int) else super().__getitem__(key)


def row_factory(cursor):
    names = [column.name for column in (cursor.description or ())]
    return lambda values: Row(zip(names, values))


class Cursor:
    def __init__(self, cursor, returning=False):
        self.cursor = cursor
        self.rowcount = cursor.rowcount
        self.lastrowid = cursor.fetchone()[0] if returning and cursor.rowcount else None

    def fetchone(self):
        return self.cursor.fetchone()

    def fetchall(self):
        return self.cursor.fetchall()

    def __iter__(self):
        return iter(self.cursor)


class Connection:
    dialect = 'postgresql'

    def __init__(self, url):
        import psycopg
        self.connection = psycopg.connect(url, row_factory=row_factory)

    def execute(self, query, args=()):
        pragma = re.fullmatch(r"PRAGMA table_info\((\w+)\)", query.strip())
        if pragma:
            return self.execute(
                "SELECT ordinal_position AS cid,column_name AS name FROM information_schema.columns "
                "WHERE table_schema=current_schema() AND table_name=? ORDER BY ordinal_position",
                (pragma[1],),
            )
        if query.strip() == "BEGIN IMMEDIATE":
            # psycopg starts a transaction before executing the first statement.
            # Sending BEGIN here starts it twice and PostgreSQL emits a warning
            # on every mail-worker poll. The caller's following UPDATE obtains
            # the row lock; this read only establishes the transaction boundary.
            query = "SELECT 1 WHERE FALSE"
        returning = bool(re.match(
            r"\s*INSERT INTO (users|categories|reports|audit_log|city_cases|city_messages|report_events)\b",
            query, re.IGNORECASE,
        ))
        query = query.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        query = query.replace("strftime('%s','now')", "EXTRACT(EPOCH FROM CURRENT_TIMESTAMP)")
        query = re.sub(r"\bREAL\b", "DOUBLE PRECISION", query)
        query = query.replace("instr(", "strpos(")
        query = query.replace("%", "%%").replace("?", "%s")
        if returning:
            query = query.rstrip().rstrip(";") + " RETURNING id"
        try:
            return Cursor(self.connection.execute(query, args), returning)
        except Exception as error:
            import psycopg
            if isinstance(error, psycopg.Error):
                raise sqlite3.DatabaseError(str(error)) from error
            raise

    def executemany(self, query, parameters):
        for args in parameters:
            self.execute(query, args)

    def executescript(self, script):
        for statement in script.split(";"):
            if statement.strip():
                self.execute(statement)
        self.commit()

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    @property
    def in_transaction(self):
        return self.connection.info.transaction_status != 0

    def close(self):
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, kind, value, traceback):
        try:
            if kind is None:
                self.commit()
            else:
                self.connection.rollback()
        finally:
            self.close()


def migrate_audit_identity(connection):
    """Append-only audit expansion; existing records keep explicit legacy authors."""
    columns = {row[1] for row in connection.execute('PRAGMA table_info(audit_log)')}
    additions = {
        'actor_id': 'INTEGER REFERENCES users(id) ON DELETE SET NULL',
        'actor_ref': 'INTEGER',
        'actor_kind': "TEXT NOT NULL DEFAULT 'legacy' CHECK(actor_kind IN ('user','system','legacy'))",
        'event_code': "TEXT NOT NULL DEFAULT 'legacy'",
        'context_json': "TEXT NOT NULL DEFAULT '{}'",
    }
    for name, definition in additions.items():
        if name not in columns:
            connection.execute(f'ALTER TABLE audit_log ADD COLUMN {name} {definition}')
    connection.execute('CREATE INDEX IF NOT EXISTS audit_actor_id ON audit_log(actor_id,id)')
    connection.execute('CREATE INDEX IF NOT EXISTS audit_entity_id ON audit_log(entity,entity_id,id)')


# Codes are the persisted contract. Labels can be translated independently.
AUDIT_EVENTS = {
    'system.initialized': ('SYSTEM', 'database', 'Utworzono dane demonstracyjne CityReport'),
    'system.fixtures_created': ('SYSTEM', 'database', 'Dodano zgłoszenia testowe AI'),
    'system.reports_deleted': ('DELETE', 'report', 'Usunięto zgłoszenia'),
    'account.registered': ('CREATE', 'user', 'Utworzono konto mieszkańca'),
    'account.password_changed':('UPDATE','user','Zmieniono hasło konta'),
    'account.google_linked':('UPDATE','user','Połączono konto Google'),
    'account.google_unlinked':('UPDATE','user','Odłączono konto Google'),
    'account.language_changed': ('UPDATE', 'user', 'Zmieniono język konta'),
    'report.created': ('CREATE', 'report', 'Utworzono zgłoszenie'),
    'report.status_changed': ('UPDATE', 'report', 'Zmieniono status zgłoszenia'),
    'report.priority_changed': ('UPDATE', 'report', 'Zmieniono priorytet zgłoszenia'),
    'report.message_created': ('CREATE', 'report', 'Zapisano wiadomość w zgłoszeniu'),
    'category.created': ('CREATE', 'category', 'Dodano kategorię'),
    'city.case_created': ('CREATE', 'city_case', 'Utworzono sprawę miejską (demo)'),
    'city.message_created': ('CREATE', 'city_message', 'Zapisano wiadomość w sprawie miejskiej (demo)'),
    'city.case_updated': ('UPDATE', 'city_case', 'Zaktualizowano sprawę miejską (demo)'),
    'ai.chat_completed': ('AI', 'chat', 'Zakończono działanie asystenta'),
    'ai.photo_described': ('AI', 'report', 'Wygenerowano sugestię opisu zdjęcia'),
}
AUDIT_CONTEXT = {
    'locale': ('pl','en','uk'),
    'report_id': None, 'case_id': None, 'message_id': None, 'category_id': None, 'account_id': None, 'event_id': None,
    'report_count': 'count', 'attachment': 'bool',
    'report_status': ('new', 'in_progress', 'resolved', 'rejected'),
    'previous_report_status': ('new', 'in_progress', 'resolved', 'rejected', 'legacy'),
    'case_status': ('open', 'in_progress', 'resolved'),
    'department': ('roads', 'lighting', 'cleaning', 'greenery'),
    'direction': ('incoming', 'outgoing'), 'priority': ('critical', 'high', 'medium', 'low'),
    'source': ('manual', 'ai'), 'description_source': ('manual', 'ai', 'ai_edited'),
    'mode': ('chat', 'prioritize', 'similar', 'map'),
}


def write_audit(connection, code, entity_id=None, *, actor=None, context=None, timestamp=None, report_reason=None):
    """Insert into the caller's transaction; actor must come from authentication.

    No names, message bodies, prompts, addresses or credentials are copied into
    new events. The nullable FK resolves the current name; actor_ref retains the
    original numeric identity after account deletion.
    """
    kind, entity, label = AUDIT_EVENTS[code]
    actor_id = actor['id'] if actor is not None else None
    if actor is not None and (type(actor_id) is not int or not 1 <= actor_id <= 2**63-1):
        raise ValueError('Invalid authenticated audit actor.')
    safe = {}
    for key, value in (context or {}).items():
        if key not in AUDIT_CONTEXT:
            continue
        rule = AUDIT_CONTEXT[key]
        if rule is None:
            valid = type(value) is int and 1 <= value <= 2**63-1
        elif rule == 'count':
            valid = type(value) is int and 0 <= value <= 2**63-1
        elif rule == 'bool':
            valid = type(value) is bool
        else:
            valid = isinstance(value, str) and value in rule
        if not valid:
            raise ValueError('Invalid audit context.')
        safe[key] = value
    if entity == 'report' and entity_id is not None:
        safe['report_id'] = entity_id
    created_at = timestamp or datetime.now(timezone.utc).isoformat(timespec='seconds')
    if datetime.fromisoformat(created_at).utcoffset() != timezone.utc.utcoffset(None):
        raise ValueError('Audit timestamps must be UTC.')
    cursor = connection.execute('''INSERT INTO audit_log(event_type,entity,entity_id,details,created_at,
        actor_id,actor_ref,actor_kind,event_code,context_json) VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (kind, entity, entity_id, label, created_at, actor_id, actor_id,
         'user' if actor is not None else 'system', code,
         json.dumps(safe, ensure_ascii=False, sort_keys=True, separators=(',', ':'))))
    if code in ('report.created', 'report.status_changed'):
        event_id=append_report_audit_event(connection, code, entity_id, actor, safe, created_at, cursor.lastrowid, report_reason)
        if code=='report.status_changed' and event_id and not safe.get('event_id'):
            import report_notifications
            report_notifications.enqueue_event(connection,entity_id,event_id)
    return cursor.lastrowid


def audit_events(connection):
    result = []
    for row in connection.execute('''SELECT a.*,u.name AS actor_name FROM audit_log a
            LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 50'''):
        event = dict(row)
        event['context'] = json.loads(event.pop('context_json'))
        result.append(event)
    return result


def initialize_report_history(connection):
    """Record an explicit activation snapshot only for reports with no history."""
    connection.execute('''INSERT INTO report_events(report_id,actor_role,event_type,new_status,legacy_status,created_at)
        SELECT r.id,'legacy','baseline',
            CASE r.status WHEN 'Nowe' THEN 'new' WHEN 'W toku' THEN 'in_progress'
                WHEN 'Rozwiązane' THEN 'resolved' ELSE 'legacy' END,
            CASE WHEN r.status NOT IN ('Nowe','W toku','Rozwiązane') THEN r.status ELSE NULL END,?
        FROM reports r WHERE NOT EXISTS(SELECT 1 FROM report_events e WHERE e.report_id=r.id)
        ON CONFLICT DO NOTHING''', (datetime.now(timezone.utc).isoformat(timespec='seconds'),))


def migrate_report_history(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS report_events(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        report_id INTEGER NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
        actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL, actor_ref INTEGER,
        actor_role TEXT NOT NULL CHECK(actor_role IN ('administrator','resident','system','legacy')),
        event_type TEXT NOT NULL CHECK(event_type IN ('baseline','created','message','status_changed')),
        message_type TEXT, body TEXT, old_status TEXT, new_status TEXT, legacy_status TEXT,
        created_at TEXT NOT NULL,request_id TEXT,payload_hash TEXT,audit_ref INTEGER,
        related_event_id INTEGER REFERENCES report_events(id) ON DELETE SET NULL,
        UNIQUE(report_id,actor_ref,request_id),
        CHECK(event_type<>'message' OR (body IS NOT NULL AND length(body) BETWEEN 1 AND 4000)))''')
    connection.execute('CREATE INDEX IF NOT EXISTS report_events_time ON report_events(report_id,created_at,id)')
    connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS report_events_baseline ON report_events(report_id) WHERE event_type='baseline'")
    initialize_report_history(connection)


REPORT_STATUSES = {'new':'Nowe', 'in_progress':'W toku', 'resolved':'Rozwiązane', 'rejected':'Odrzucone'}
MESSAGE_TYPES = ('message','progress','work_planned','work_completed','repair_confirmed',
                 'rejection_explanation','information_request')


class HistoryError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def report_status_code(value):
    return value if value in REPORT_STATUSES else next((key for key,label in REPORT_STATUSES.items() if label==value),'legacy')


def _actor_role(actor):
    if actor is None:
        return 'system'
    role = {'Administrator':'administrator','Mieszkaniec':'resident'}.get(actor['role'])
    if role is None:
        raise HistoryError('Brak uprawnień do historii zgłoszenia.',403)
    return role


def append_report_audit_event(connection, code, report_id, actor, context, timestamp, audit_ref, reason=None):
    previous, current = context.get('previous_report_status'), context.get('report_status')
    if code=='report.status_changed' and previous==current:
        return
    if code=='report.created':
        current = report_status_code(connection.execute('SELECT status FROM reports WHERE id=?',(report_id,)).fetchone()['status'])
    # Existing trusted audit callers may supply only a server-resolved actor ID.
    role_actor = (connection.execute('SELECT role FROM users WHERE id=?',(actor['id'],)).fetchone()
                  if actor is not None and 'role' not in actor else actor)
    cursor=connection.execute('''INSERT INTO report_events(report_id,actor_id,actor_ref,actor_role,event_type,
        old_status,new_status,created_at,audit_ref,related_event_id,body) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
        (report_id,actor['id'] if actor else None,actor['id'] if actor else None,_actor_role(role_actor),
         'created' if code=='report.created' else 'status_changed',previous,current,timestamp,audit_ref,context.get('event_id'),reason))
    return cursor.lastrowid


def authorized_report(connection, report_id, user, *, lock=False):
    if type(report_id) is not int or not 1<=report_id<=2**63-1:
        raise HistoryError('Nie znaleziono zgłoszenia.',404)
    parameters = (report_id,user['id'],user['role'])
    permission = "id=? AND (user_id=? OR ?='Administrator')"
    if lock:
        if not connection.in_transaction:
            connection.execute('BEGIN IMMEDIATE')
        # PostgreSQL row lock serializes retries and combined writes per report;
        # SQLite's admission transaction prevents a deferred lock upgrade race.
        connection.execute('UPDATE reports SET id=id WHERE '+permission,parameters)
    report = connection.execute('SELECT id,user_id,status,status_version FROM reports WHERE '+permission,parameters).fetchone()
    if report is None:
        raise HistoryError('Nie znaleziono zgłoszenia.',404)
    return report


def migrate_read_receipts(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS report_read_receipts(
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        event_id INTEGER NOT NULL REFERENCES report_events(id) ON DELETE CASCADE,
        viewed_at TEXT NOT NULL,PRIMARY KEY(user_id,event_id))''')
    connection.execute('CREATE INDEX IF NOT EXISTS read_receipt_event ON report_read_receipts(event_id)')
    connection.execute('CREATE INDEX IF NOT EXISTS report_admin_messages ON report_events(report_id,actor_role,event_type,id)')


def unread_messages(connection,user,report_ids=None):
    if user['role']!='Mieszkaniec':return {}
    args=[user['id'],user['id']];clause=''
    if report_ids is not None:
        if not report_ids:return {}
        clause=' AND r.id IN ('+','.join('?' for _ in report_ids)+')';args+=list(report_ids)
    return {row['report_id']:{'unread_count':row['unread_count'],'unread_attachments':bool(row['attachment_count'])}
        for row in connection.execute('''SELECT e.report_id,COUNT(*) unread_count,
            SUM(CASE WHEN EXISTS(SELECT 1 FROM attachments a WHERE a.message_id=e.id AND a.status='linked')
                THEN 1 ELSE 0 END) attachment_count
            FROM report_events e JOIN reports r ON r.id=e.report_id
            LEFT JOIN report_read_receipts seen ON seen.event_id=e.id AND seen.user_id=?
            WHERE r.user_id=? AND e.actor_role='administrator' AND e.event_type='message'
                AND seen.event_id IS NULL'''+clause+' GROUP BY e.report_id',tuple(args))}


def acknowledge_messages(connection,report_id,user,event_ids):
    if user['role']!='Mieszkaniec':raise HistoryError('Only residents acknowledge received messages.',403)
    authorized_report(connection,report_id,user)
    if not isinstance(event_ids,list) or not 1<=len(event_ids)<=100 or any(type(value) is not int or not 1<=value<=2**63-1 for value in event_ids) or len(set(event_ids))!=len(event_ids):
        raise HistoryError('Choose up to 100 distinct displayed message IDs.')
    placeholders=','.join('?' for _ in event_ids)
    actual=[row['id'] for row in connection.execute("SELECT id FROM report_events WHERE report_id=? AND actor_role='administrator' AND event_type='message' AND id IN ("+placeholders+')',tuple([report_id]+event_ids))]
    if set(actual)!=set(event_ids):raise HistoryError('Message not found.',404)
    timestamp=datetime.now(timezone.utc).isoformat(timespec='seconds')
    connection.executemany('INSERT INTO report_read_receipts(user_id,event_id,viewed_at) VALUES(?,?,?) ON CONFLICT(user_id,event_id) DO NOTHING',
                           [(user['id'],event_id,timestamp) for event_id in actual])
    return {'ok':True,'acknowledged':actual}


def report_history(connection, report_id, user, *, after=None, limit=50):
    authorized_report(connection,report_id,user)
    if type(limit) is not int or not 1<=limit<=100:
        raise HistoryError('Wybierz limit od 1 do 100 wpisów.')
    clause, args = '', [report_id]
    if after is not None:
        if type(after) is not int or not 1<=after<=2**63-1:
            raise HistoryError('Nieprawidłowy kursor historii.')
        anchor = connection.execute('SELECT created_at,id FROM report_events WHERE report_id=? AND id=?',(report_id,after)).fetchone()
        if anchor is None:
            raise HistoryError('Nieprawidłowy kursor historii.')
        clause = ' AND (e.created_at>? OR (e.created_at=? AND e.id>?))'
        args += [anchor['created_at'],anchor['created_at'],anchor['id']]
    entries = [dict(row) for row in connection.execute('''SELECT e.id,e.report_id,e.actor_ref,e.actor_role,
        e.event_type,e.message_type,e.body,e.old_status,e.new_status,e.legacy_status,e.created_at,
        e.related_event_id,u.name AS actor_name FROM report_events e LEFT JOIN users u ON u.id=e.actor_id
        WHERE e.report_id=?'''+clause+' ORDER BY e.created_at,e.id LIMIT ?',tuple(args+[limit+1]))]
    more = len(entries)>limit
    entries = entries[:limit]
    by_id={entry['id']:entry for entry in entries}
    for entry in entries:entry['attachments']=[]
    if entries:
        placeholders=','.join('?' for _ in entries)
        for row in connection.execute("SELECT id,filename,media_type,size,message_id FROM attachments WHERE report_id=? AND status='linked' AND message_id IN ("+placeholders+") ORDER BY id",tuple([report_id]+list(by_id))):
            item=dict(row);by_id[item.pop('message_id')]['attachments'].append(item)
    return {'events':entries,'next_cursor':entries[-1]['id'] if more else None}


def add_report_message(connection, report_id, user, data):
    report = authorized_report(connection,report_id,user,lock=True)
    role = _actor_role(user)
    body = data.get('body')
    kind = data.get('type','message')
    request_id = data.get('request_id')
    status = data.get('status')
    if not isinstance(body,str) or not 1<=len(body.strip())<=4000:
        raise HistoryError('Wpisz wiadomość od 1 do 4000 znaków.')
    if not isinstance(kind,str) or kind not in MESSAGE_TYPES:
        raise HistoryError('Wybierz poprawny rodzaj wiadomości.')
    if role!='administrator' and ('status' in data or 'reason' in data or kind!='message'):
        raise HistoryError('Tylko administrator może zmienić status lub rodzaj odpowiedzi.',403)
    if status is not None and (not isinstance(status,str) or status not in REPORT_STATUSES):
        raise HistoryError('Wybierz poprawny kod statusu zgłoszenia.')
    attachments=data.get('attachments',[])
    if attachments is None:attachments=[]
    if not isinstance(attachments,list) or len(attachments)>10 or any(not isinstance(key,str) or not re.fullmatch('[0-9a-f]{32}',key) for key in attachments) or len(set(attachments))!=len(attachments):
        raise HistoryError('Wybierz do dziesięciu różnych załączników.')
    if not isinstance(request_id,str) or not re.fullmatch(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}',request_id,re.I):
        raise HistoryError('Przekaż identyfikator UUID request_id, zachowywany przy ponowieniu.')
    request_id = request_id.lower()
    fingerprint={'body':body.strip(),'type':kind,'status':status}
    if attachments:fingerprint['attachments']=attachments
    # Keep existing retry hashes unchanged when the new optional fields are absent.
    for key in ('reason','expected_status_version'):
        if key in data:fingerprint[key]=data[key]
    payload_hash = hashlib.sha256(json.dumps(fingerprint,sort_keys=True).encode()).hexdigest()
    previous = connection.execute('SELECT id,payload_hash FROM report_events WHERE report_id=? AND actor_ref=? AND request_id=?',
                                  (report_id,user['id'],request_id)).fetchone()
    if previous:
        if previous['payload_hash']!=payload_hash:
            raise HistoryError('Ten identyfikator ponowienia dotyczy innej wiadomości.',409)
        return {'ok':True,'id':previous['id'],'report_id':report_id,'replayed':True}
    timestamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
    event_id = connection.execute('''INSERT INTO report_events(report_id,actor_id,actor_ref,actor_role,
        event_type,message_type,body,created_at,request_id,payload_hash) VALUES(?,?,?,?,'message',?,?,?,?,?)''',
        (report_id,user['id'],user['id'],role,kind,body.strip(),timestamp,request_id,payload_hash)).lastrowid
    audit_ref = write_audit(connection,'report.message_created',report_id,actor=user,timestamp=timestamp,context={'event_id':event_id})
    connection.execute('UPDATE report_events SET audit_ref=? WHERE id=?',(audit_ref,event_id))
    connection.execute('UPDATE reports SET updated_at=? WHERE id=?',(timestamp,report_id))
    if status is not None:
        change_report_status(connection,report_id,user,status,data.get('reason'),
                             expected_version=data.get('expected_status_version'),timestamp=timestamp,event_id=event_id)
    if attachments:
        import app
        import attachment_api
        app.attachment_storage().link(connection,attachments,user,report_id,event_id,max_total=attachment_api.limit('message'))
    return {'ok':True,'id':event_id,'report_id':report_id,'replayed':False}


def migrate_status_policy(connection):
    """Version the status contract; old writers must not bypass rejection reasons."""
    columns={row[1] for row in connection.execute('PRAGMA table_info(reports)')}
    if 'status_version' not in columns:
        connection.execute('ALTER TABLE reports ADD COLUMN status_version INTEGER NOT NULL DEFAULT 0')


def change_report_status(connection, report_id, user, status, reason=None, *, expected_version=None, timestamp=None, event_id=None):
    if user['role']!='Administrator':
        raise HistoryError('Tylko administrator może zmienić status zgłoszenia.',403)
    if not isinstance(status,str) or status not in REPORT_STATUSES:
        raise HistoryError('Wybierz poprawny kod statusu zgłoszenia.')
    if reason is not None and (not isinstance(reason,str) or len(reason)>2000):
        raise HistoryError('Uzasadnienie może mieć najwyżej 2000 znaków.')
    reason=reason.strip() if reason else None
    if status=='rejected' and not reason:
        raise HistoryError('Odrzucenie zgłoszenia wymaga uzasadnienia od 1 do 2000 znaków.')
    if expected_version is not None and (type(expected_version) is not int or expected_version<0):
        raise HistoryError('Nieprawidłowa wersja statusu.')
    report=authorized_report(connection,report_id,user,lock=True)
    if expected_version is not None and expected_version!=report['status_version']:
        raise HistoryError('Status został zmieniony. Odśwież zgłoszenie przed ponowieniem.',409)
    if report_status_code(report['status'])==status:
        return {'ok':True,'changed':False,'status_version':report['status_version']}
    timestamp=timestamp or datetime.now(timezone.utc).isoformat(timespec='seconds')
    connection.execute('UPDATE reports SET status=?,updated_at=?,status_version=status_version+1 WHERE id=?',
                       (REPORT_STATUSES[status],timestamp,report_id))
    import city
    city.sync_report_status(connection,report_id,REPORT_STATUSES[status],user,timestamp)
    context={'previous_report_status':report_status_code(report['status']),'report_status':status}
    if event_id is not None:context['event_id']=event_id
    write_audit(connection,'report.status_changed',report_id,actor=user,timestamp=timestamp,context=context,report_reason=reason)
    return {'ok':True,'changed':True,'status_version':report['status_version']+1}


class MigrationError(RuntimeError):
    """A safe startup/preflight error; never contains database rows or credentials."""


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    apply: object
    minimum_reader: int
    checksum: str | None = None
    dependencies: tuple = ()

    def digest(self):
        if self.checksum is not None:
            if not isinstance(self.checksum, str) or not re.fullmatch('[0-9a-f]{64}', self.checksum):
                raise MigrationError('Migration checksum must be a SHA-256 hexadecimal value.')
            return self.checksum
        try:
            source = '\n'.join(inspect.getsource(function).replace('\r\n', '\n')
                               for function in (self.apply, *self.dependencies))
        except (OSError, TypeError):
            raise MigrationError('Migration source is unavailable; supply an explicit checksum.') from None
        return hashlib.sha256(source.encode('utf-8')).hexdigest()


class MigrationSession:
    """Callbacks can issue statements, but cannot end the runner's transaction."""

    def __init__(self, connection):
        self._connection = connection
        self.dialect = getattr(connection, 'dialect', 'sqlite')

    def execute(self, query, args=()):
        # Ignore literals/identifiers/comments when checking statement boundaries;
        # comments must not hide a COMMIT and data may contain semicolons.
        skeleton = re.sub(r'''--[^\n]*(?:\n|$)|/\*.*?\*/|'(?:''|[^'])*'|"(?:""|[^"])*"|\$(?P<tag>\w*)\$.*?\$(?P=tag)\$''',
                          ' ',query,flags=re.S)
        statements = [item.strip() for item in skeleton.split(';') if item.strip()]
        if len(statements) > 1:
            raise MigrationError('Use one statement per migration execute call.')
        if statements and re.match(r'(BEGIN|COMMIT|END|ROLLBACK|SAVEPOINT|RELEASE|VACUUM|ATTACH|DETACH)\b', statements[0], re.I):
            raise MigrationError('Migration callbacks cannot control transactions.')
        # Older releases added these preference columns without an existence
        # guard. Preserve their immutable callbacks when adopting a lost ledger.
        preference=re.fullmatch(r"ALTER TABLE users ADD COLUMN (theme|notify_(?:response|status|resolved|rejected|information)) (?:TEXT|INTEGER) NOT NULL DEFAULT .*",query)
        if preference:
            name=preference[1]
            existing={row['name']:row for row in self._connection.execute('PRAGMA table_info(users)')}
            if name in existing:
                allowed="('light','dark','system')" if name=='theme' else '(0,1)'
                invalid=self._connection.execute('SELECT COUNT(*) FROM users WHERE '+name+' IS NULL OR '+name+' NOT IN '+allowed).fetchone()[0]
                if invalid:raise MigrationError('Existing account preferences are incompatible with this migration.')
                return self._connection.execute('SELECT 1')
        if re.match(r'CREATE TABLE (external_identities|oauth_states)\(',query):
            table=re.match(r'CREATE TABLE (\w+)',query)[1]
            expected={'external_identities':{'provider','subject','user_id','created_at'},'oauth_states':{'state_hash','browser_hash','payload','expires_at','used_at'}}[table]
            columns={row['name'] for row in self._connection.execute('PRAGMA table_info('+table+')')}
            if columns and not expected<=columns:raise MigrationError('Existing identity schema is incompatible with this migration.')
            query=query.replace('CREATE TABLE ','CREATE TABLE IF NOT EXISTS ',1)
        if query=='CREATE INDEX oauth_expiry ON oauth_states(expires_at)':
            query=query.replace('CREATE INDEX ','CREATE INDEX IF NOT EXISTS ',1)
        return self._connection.execute(query, args)

    def executemany(self, query, parameters):
        for args in parameters:
            self.execute(query, args)

    def commit(self):
        raise MigrationError('Migration callbacks cannot commit.')

    def rollback(self):
        raise MigrationError('Migration callbacks cannot roll back.')

    def executescript(self, script):
        raise MigrationError('Use individual execute calls inside a migration.')


def _migration_plan(migrations):
    plan = tuple(migrations)
    names = set()
    for version, migration in enumerate(plan, 1):
        if (not isinstance(migration, Migration) or type(migration.version) is not int
                or migration.version != version or not isinstance(migration.name, str)
                or not re.fullmatch('[a-z][a-z0-9_-]{0,79}', migration.name)
                or migration.name in names or not callable(migration.apply)
                or type(migration.minimum_reader) is not int
                or not 1 <= migration.minimum_reader <= version):
            raise MigrationError('Migrations must have contiguous versions, unique names and valid reader compatibility.')
        names.add(migration.name)
    if not plan:
        raise MigrationError('At least one migration is required.')
    return plan, {item.version:item.digest() for item in plan}


def migration_status(connection, migrations):
    """Read-only preflight; no ledger/table is created for a legacy database."""
    plan, checksums = _migration_plan(migrations)
    exists = connection.execute('PRAGMA table_info(schema_migrations)').fetchall()
    history = ([dict(row) for row in connection.execute(
        'SELECT version,name,checksum,minimum_reader,applied_at FROM schema_migrations ORDER BY version')]
        if exists else [])
    for expected, row in enumerate(history, 1):
        if row['version'] != expected or not 1 <= row['minimum_reader'] <= expected:
            raise MigrationError('Migration history is not contiguous or has invalid compatibility metadata.')
        if expected <= len(plan):
            known = plan[expected-1]
            if (row['name'] != known.name or row['checksum'] != checksums[expected]
                    or row['minimum_reader'] != known.minimum_reader):
                raise MigrationError(f'Applied migration {expected} differs from this release. Restore its original definition.')
    required = max((row['minimum_reader'] for row in history), default=1)
    if required > len(plan):
        raise MigrationError(f'Database requires schema reader {required}; this release supports {len(plan)}. Use a compatible release or restore a verified backup.')
    current = len(history)
    return {'version':current,'supported_version':len(plan),'minimum_reader':required,
            'pending':[item.version for item in plan if item.version > current],
            'history':history}


def migrate(connection, migrations, *, initialize=None):
    """Serialize and atomically apply all pending DDL/data plus startup initialization."""
    plan, _ = _migration_plan(migrations)
    if connection.in_transaction:
        raise MigrationError('Migrations require an idle dedicated database connection.')
    try:
        connection.execute('BEGIN IMMEDIATE')
        if getattr(connection, 'dialect', None) == 'postgresql':
            connection.execute("SET LOCAL lock_timeout='30s'")
            # Transaction-scoped, before any CREATE TABLE; concurrent fresh
            # PostgreSQL startups must not race in the system catalogs.
            connection.execute('SELECT pg_advisory_xact_lock(?)', (4850187934048186001,))
        connection.execute('''CREATE TABLE IF NOT EXISTS schema_migrations(
            version INTEGER PRIMARY KEY CHECK(version>0), name TEXT NOT NULL UNIQUE,
            checksum TEXT NOT NULL, minimum_reader INTEGER NOT NULL,
            applied_at TEXT NOT NULL, CHECK(minimum_reader>=1 AND minimum_reader<=version))''')
        state = migration_status(connection, plan)
        session = MigrationSession(connection)
        for migration in plan:
            if migration.version not in state['pending']:
                continue
            migration.apply(session)
            connection.execute('INSERT INTO schema_migrations(version,name,checksum,minimum_reader,applied_at) '
                               'VALUES(?,?,?,?,?)', (migration.version, migration.name, migration.digest(),
                               migration.minimum_reader, datetime.now(timezone.utc).isoformat(timespec='seconds')))
        if initialize is not None:
            initialize(session)
        result = migration_status(connection, plan)
        result['applied'] = state['pending']
        connection.commit()
        return result
    except Exception as error:
        connection.rollback()
        if isinstance(error, MigrationError):
            raise
        raise MigrationError('Database upgrade failed and was rolled back. Preserve the database and retry with a corrected release; see MIGRATIONS.md.') from None


def migrate_query_indexes(connection):
    connection.execute('CREATE INDEX IF NOT EXISTS reports_owner_created ON reports(user_id,created_at DESC,id DESC)')
    connection.execute('CREATE INDEX IF NOT EXISTS reports_owner_status_created ON reports(user_id,status_code,created_at DESC,id DESC)')
    connection.execute('CREATE INDEX IF NOT EXISTS history_report_activity ON report_events(report_id,event_type,created_at DESC,id DESC)')
    connection.execute("CREATE INDEX IF NOT EXISTS history_unread_owner ON report_events(report_id,id DESC) WHERE actor_role='administrator' AND event_type='message'")
    connection.execute('CREATE INDEX IF NOT EXISTS attachment_message_state ON attachments(message_id,status)')
