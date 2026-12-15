"""Account-bound single-use codes; digests only, encrypted delivery payloads."""
import hashlib
import hmac
import os
import secrets
import time
import uuid
import mail_delivery as mail
import localization


def delivery_ready():
    if os.getenv('CITYREPORT_MAIL_TRANSPORT','disabled')!='smtp':return False
    try:mail.SMTP();mail.cipher();return True
    except mail.MailError:return False


def migrate(connection):
    columns={row[1] for row in connection.execute('PRAGMA table_info(users)')}
    if 'email_verified' not in columns:
        connection.execute('ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 1')
    connection.execute('''CREATE TABLE IF NOT EXISTS email_verifications(
        user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        destination TEXT NOT NULL,nonce TEXT NOT NULL,digest TEXT NOT NULL,created_at INTEGER NOT NULL,
        expires_at INTEGER NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,consumed_at INTEGER)''')


def config(name,default,maximum):
    try:value=int(os.getenv('CITYREPORT_VERIFY_'+name,str(default)))
    except ValueError:raise ValueError('Invalid verification configuration.') from None
    if not 1<=value<=maximum:raise ValueError('Invalid verification configuration.')
    return value


def digest(user_id,email,nonce,code):
    mail.cipher()  # Require a valid backend-only encryption secret.
    key=hashlib.sha256(b'cityreport-verification\0'+os.environ['CITYREPORT_MAIL_KEY'].encode()).digest()
    return hmac.new(key,('\0'.join((str(user_id),email,nonce,code))).encode(),hashlib.sha256).hexdigest()


def issue(connection,email,language='pl',*,now=None,generator=None):
    now=int(time.time() if now is None else now)
    mail.lock(connection)
    user=connection.execute('SELECT id,email,email_verified,locale FROM users WHERE lower(email)=?',(email.strip().lower(),)).fetchone()
    if user is None or user['email_verified']:return 'accepted'
    previous=connection.execute('SELECT created_at FROM email_verifications WHERE user_id=?',(user['id'],)).fetchone()
    if previous and now-previous['created_at']<config('COOLDOWN',60,3600):return 'cooldown'
    code=(generator or (lambda:f'{secrets.randbelow(1000000):06d}'))()
    if not isinstance(code,str) or len(code)!=6 or not code.isascii() or not code.isdecimal():raise ValueError('Invalid secure-code generator.')
    nonce=uuid.uuid4().hex;expires=now+config('TTL',600,3600)
    hashed=digest(user['id'],user['email'],nonce,code)
    # Replacing a challenge also makes its old queued payload inaccessible.
    connection.execute("UPDATE mail_outbox SET status='expired',payload=NULL WHERE dedupe_key LIKE ? AND status IN ('queued','processing')",('verify:'+str(user['id'])+':%',))
    connection.execute('''INSERT INTO email_verifications(user_id,destination,nonce,digest,created_at,expires_at,attempts,consumed_at)
        VALUES(?,?,?,?,?,?,0,NULL) ON CONFLICT(user_id) DO UPDATE SET destination=excluded.destination,
        nonce=excluded.nonce,digest=excluded.digest,created_at=excluded.created_at,expires_at=excluded.expires_at,
        attempts=0,consumed_at=NULL''',(user['id'],user['email'],nonce,hashed,now,expires))
    language=localization.locale(language)
    subject={'pl':'Potwierdź adres e-mail CityReport','en':'Verify your CityReport email','uk':'Підтвердьте електронну адресу CityReport'}[language]
    body={'pl':'Twój kod potwierdzenia: {code}. Ważność: {minutes} min. Nie udostępniaj kodu.',
          'en':'Your verification code: {code}. Valid for {minutes} minutes. Do not share it.',
          'uk':'Ваш код підтвердження: {code}. Дійсний {minutes} хв. Не передавайте код.'}[language]
    mail.enqueue(connection,'verify:'+str(user['id'])+':'+nonce,user['email'],subject,
                 body.format(code=code,minutes=config('TTL',600,3600)//60),kind='verification',expires_at=expires,now=now)
    return 'accepted'


def consume(connection,email,code,*,now=None):
    now=int(time.time() if now is None else now);mail.lock(connection)
    user=connection.execute('SELECT id,email,email_verified FROM users WHERE lower(email)=?',(email.strip().lower(),)).fetchone()
    row=connection.execute('SELECT * FROM email_verifications WHERE user_id=?',(user['id'],)).fetchone() if user else None
    if row is None or user['email_verified'] or row['consumed_at'] is not None or row['expires_at']<=now or row['attempts']>=config('ATTEMPTS',5,10):return False
    connection.execute('UPDATE email_verifications SET attempts=attempts+1 WHERE user_id=?',(user['id'],))
    valid=isinstance(code,str) and len(code)==6 and code.isascii() and code.isdecimal()
    if not valid or not hmac.compare_digest(row['digest'],digest(user['id'],user['email'],row['nonce'],code)):return False
    connection.execute('UPDATE users SET email_verified=1 WHERE id=?',(user['id'],))
    connection.execute("UPDATE email_verifications SET consumed_at=?,digest='' WHERE user_id=?",(now,user['id']))
    connection.execute("UPDATE mail_outbox SET status='expired',payload=NULL WHERE dedupe_key LIKE ? AND status IN ('queued','processing')",('verify:'+str(user['id'])+':%',))
    return True

for _locale in localization.LOCALES:
    for _key in ("invalid","sent","success","required","unavailable"):
        localization.API_MESSAGE_KEYS[localization.translate("verification."+_key,_locale)]="verification."+_key

for _locale in localization.LOCALES:
    localization.API_MESSAGE_KEYS[localization.translate("resident.registration_confirmation",_locale)]="resident.registration_confirmation"
