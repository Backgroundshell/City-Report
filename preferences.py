"""Validated preferences scoped to the authenticated account."""
THEMES=('light','dark','system')
REPORT_EVENTS=('response','status','resolved','rejected','information')


def migrate_theme(connection):
    connection.execute("ALTER TABLE users ADD COLUMN theme TEXT NOT NULL DEFAULT 'system' CHECK(theme IN ('light','dark','system'))")


def read(connection,user):
    row=connection.execute('SELECT theme,notify_response,notify_status,notify_resolved,notify_rejected,notify_information FROM users WHERE id=?',(user['id'],)).fetchone()
    return {'theme':row['theme'],'report_emails':{kind:bool(row['notify_'+kind]) for kind in REPORT_EVENTS}}


def migrate_report_emails(connection):
    for kind in ('response','status','resolved','rejected','information'):
        connection.execute('ALTER TABLE users ADD COLUMN notify_'+kind+' INTEGER NOT NULL DEFAULT 1 CHECK(notify_'+kind+' IN (0,1))')


def set_report_emails(connection,user,data):
    if not data or not set(data)<=set(REPORT_EVENTS) or any(type(value) is not bool for value in data.values()):
        raise ValueError('Invalid notification preference.')
    kinds=sorted(data)
    connection.execute('UPDATE users SET '+','.join('notify_'+kind+'=?' for kind in kinds)+' WHERE id=?',
        tuple(int(data[kind]) for kind in kinds)+(user['id'],))
    return read(connection,user)


def set_theme(connection,user,data):
    if set(data)!={'theme'} or data['theme'] not in THEMES:raise ValueError('Invalid appearance preference.')
    connection.execute('UPDATE users SET theme=? WHERE id=?',(data['theme'],user['id']))
    return read(connection,user)
