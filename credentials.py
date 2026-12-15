"""Atomic current-password proof, credential replacement and session rotation."""
import hashlib
import secrets
import time
import database
import localization


class CredentialError(ValueError):
    def __init__(self,key,status=400,language='pl'):
        super().__init__(localization.translate(key,language));self.status=status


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
