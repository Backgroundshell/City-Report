"""PostgreSQL support for the application's SQLite-style queries."""
import re
import sqlite3
import hashlib
import inspect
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
            query = "BEGIN"
        returning = bool(re.match(
            r"\s*INSERT INTO (users|categories|reports|audit_log|city_cases|city_messages)\b",
            query, re.IGNORECASE,
        ))
        query = query.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        query = query.replace("strftime('%s','now')", "EXTRACT(EPOCH FROM CURRENT_TIMESTAMP)")
        query = re.sub(r"\bREAL\b", "DOUBLE PRECISION", query)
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
