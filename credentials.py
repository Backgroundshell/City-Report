"""Atomic current-password proof, credential replacement and session rotation."""
import hashlib
import secrets
import time
import database
import localization
import mail_delivery as mail
import re


class CredentialError(ValueError):
    def __init__(self,key,status=400,language='pl'):
        super().__init__(localization.translate(key,language));self.status=status


def migrate_recovery(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS password_recovery(
        user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        digest TEXT NOT NULL, password_version TEXT NOT NULL,
        created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL)''')


def request_recovery(connection,email,language='pl',*,now=None):
    now=int(time.time() if now is None else now)
    mail.lock(connection)
    account=connection.execute('SELECT id,email,email_verified,password_hash FROM users WHERE lower(email)=?',(email.strip().lower(),)).fetchone()
    if not account or not account['email_verified'] or not account['password_hash']:return
    previous=connection.execute('SELECT created_at FROM password_recovery WHERE user_id=?',(account['id'],)).fetchone()
    if previous and now-previous['created_at']<60:return
    token=secrets.token_urlsafe(32)
    expiry=now+900
    connection.execute('''INSERT INTO password_recovery(user_id,digest,password_version,created_at,expires_at)
        VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET digest=excluded.digest,
        password_version=excluded.password_version,created_at=excluded.created_at,expires_at=excluded.expires_at''',
        (account['id'],hashlib.sha256(token.encode()).hexdigest(),hashlib.sha256(account['password_hash'].encode()).hexdigest(),now,expiry))
    connection.execute("UPDATE mail_outbox SET status='expired',payload=NULL WHERE dedupe_key LIKE ? AND status IN ('queued','processing')",('recovery:'+str(account['id'])+':%',))
    mail.enqueue(connection,'recovery:'+str(account['id'])+':'+secrets.token_hex(16),account['email'],
        localization.translate('recovery.title',language),localization.translate('recovery.email',language).format(token=token),kind='security',expires_at=expiry,now=now)


def recover(connection,email,token,password,*,hash_password,now=None):
    now=int(time.time() if now is None else now)
    # Do the same costly password work for valid and invalid recovery proofs.
    replacement=hash_password(password)
    mail.lock(connection)
    account=connection.execute('SELECT id,password_hash,email_verified FROM users WHERE lower(email)=?',(email.strip().lower(),)).fetchone()
    if not account:return False
    connection.execute('UPDATE users SET id=id WHERE id=?',(account['id'],))
    # Re-read after the row lock: a concurrent password change invalidates proof.
    account=connection.execute('SELECT id,password_hash,email_verified FROM users WHERE id=?',(account['id'],)).fetchone()
    row=connection.execute('SELECT * FROM password_recovery WHERE user_id=?',(account['id'],)).fetchone()
    if not row or not account['email_verified'] or not account['password_hash'] or row['expires_at']<=now:return False
    import hmac
    if not isinstance(token,str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',token):return False
    if not hmac.compare_digest(row['digest'],hashlib.sha256(token.encode()).hexdigest()) or not hmac.compare_digest(row['password_version'],hashlib.sha256(account['password_hash'].encode()).hexdigest()):return False
    connection.execute('UPDATE users SET password_hash=? WHERE id=?',(replacement,account['id']))
    connection.execute("UPDATE password_recovery SET digest='',password_version='',expires_at=0 WHERE user_id=?",(account['id'],))
    connection.execute('DELETE FROM sessions WHERE user_id=?',(account['id'],))
    connection.execute("UPDATE mail_outbox SET status='expired',payload=NULL WHERE dedupe_key LIKE ? AND status IN ('queued','processing')",('recovery:'+str(account['id'])+':%',))
    database.write_audit(connection,'account.password_changed',account['id'],context={'account_id':account['id']})
    return True


def change(connection,user,data,token,*,verify,hash_password,valid,session_seconds,language='pl'):
    if set(data)!={'current_password','new_password'}:raise CredentialError('password.invalid',language=language)
    current,new=data['current_password'],data['new_password']
    if not isinstance(current,str) or not 1<=len(current)<=128 or not valid(new):raise CredentialError('password.invalid',language=language)
    if current==new:raise CredentialError('password.different',language=language)
    if not connection.in_transaction:connection.execute('BEGIN IMMEDIATE')
    connection.execute('UPDATE users SET id=id WHERE id=?',(user['id'],))
    account=connection.execute('SELECT password_hash,email_verified FROM users WHERE id=?',(user['id'],)).fetchone()
    session=connection.execute('SELECT user_id FROM sessions WHERE token_hash=? AND user_id=? AND expires_at>?',
        (hashlib.sha256(token.encode()).hexdigest(),user['id'],int(time.time()))).fetchone()
    if not session or not account or not account['email_verified'] or not account['password_hash'] or not verify(current,account['password_hash']):
        raise CredentialError('password.proof_failed',401,language)
    connection.execute('UPDATE users SET password_hash=? WHERE id=?',(hash_password(new),user['id']))
    connection.execute('DELETE FROM sessions WHERE user_id=?',(user['id'],))
    replacement=secrets.token_urlsafe(32)
    connection.execute('INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,?)',
        (hashlib.sha256(replacement.encode()).hexdigest(),user['id'],int(time.time())+session_seconds))
    database.write_audit(connection,'account.password_changed',user['id'],actor=user)
    return replacement


for _language in localization.LOCALES:
    for _key in ('recovery.invalid','recovery.sent','recovery.success','password.invalid'):
        localization.API_MESSAGE_KEYS[localization.translate(_key,_language)]=_key
