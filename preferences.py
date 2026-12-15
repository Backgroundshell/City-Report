"""Validated preferences scoped to the authenticated account."""
THEMES=('light','dark','system')


def migrate_theme(connection):
    connection.execute("ALTER TABLE users ADD COLUMN theme TEXT NOT NULL DEFAULT 'system' CHECK(theme IN ('light','dark','system'))")


def read(connection,user):
    row=connection.execute('SELECT theme FROM users WHERE id=?',(user['id'],)).fetchone()
    return {'theme':row['theme']}


def set_theme(connection,user,data):
    if set(data)!={'theme'} or data['theme'] not in THEMES:raise ValueError('Invalid appearance preference.')
    connection.execute('UPDATE users SET theme=? WHERE id=?',(data['theme'],user['id']))
    return read(connection,user)
