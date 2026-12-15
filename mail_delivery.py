"""Encrypted persistent outbox; one leased worker, bounded SMTP and retries."""
from contextlib import closing
from email.message import EmailMessage
from email.utils import parseaddr
import hashlib
import json
import os
import re
import smtplib
import socket
import ssl
import threading
import time
import uuid

from cryptography.fernet import Fernet, InvalidToken


class MailError(RuntimeError):
    def __init__(self,code,retryable=False):
        super().__init__(code);self.code,self.retryable=code,retryable


def setting(name,default,maximum):
    try:value=int(os.getenv('CITYREPORT_MAIL_'+name,str(default)))
    except ValueError:raise MailError('invalid_configuration') from None
    if not 1<=value<=maximum:raise MailError('invalid_configuration')
    return value


def cipher():
    try:return Fernet(os.environ['CITYREPORT_MAIL_KEY'].encode('ascii'))
    except (KeyError,ValueError,UnicodeError):raise MailError('encryption_key_unavailable') from None


def address(value):
    if not isinstance(value,str) or len(value)>254 or any(char in value for char in '\r\n\0'):
        raise MailError('invalid_destination')
    name,parsed=parseaddr(value)
    if name or parsed!=value or not re.fullmatch(r'[^\s@<>"(),:;]+@[^\s@<>"(),:;]+\.[^\s@<>"(),:;]+',value):
        raise MailError('invalid_destination')
    return value


def migrate(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS mail_state(id INTEGER PRIMARY KEY CHECK(id=1),
        generation INTEGER NOT NULL DEFAULT 0,worker_token TEXT,worker_until INTEGER NOT NULL DEFAULT 0,
        rate_bucket INTEGER NOT NULL DEFAULT 0,rate_count INTEGER NOT NULL DEFAULT 0)''')
    connection.execute('INSERT INTO mail_state(id) VALUES(1) ON CONFLICT(id) DO NOTHING')
    connection.execute('''CREATE TABLE IF NOT EXISTS mail_outbox(id INTEGER PRIMARY KEY AUTOINCREMENT,
        dedupe_key TEXT NOT NULL UNIQUE,payload TEXT,message_id TEXT NOT NULL,kind TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('queued','processing','delivered','failed','expired')),
        attempts INTEGER NOT NULL DEFAULT 0,next_attempt INTEGER NOT NULL,created_at INTEGER NOT NULL,
        expires_at INTEGER NOT NULL,lease_token TEXT,lease_until INTEGER NOT NULL DEFAULT 0,
        delivered_at INTEGER,last_error TEXT)''')
    connection.execute('CREATE INDEX IF NOT EXISTS mail_ready ON mail_outbox(status,next_attempt,id)')
    connection.execute('CREATE INDEX IF NOT EXISTS mail_expiry ON mail_outbox(status,expires_at)')


def lock(connection):
    if not connection.in_transaction:connection.execute('BEGIN IMMEDIATE')
    connection.execute('UPDATE mail_state SET generation=generation+1 WHERE id=1')


def maintain(connection,now):
    maximum=setting('MAX_ATTEMPTS',5,10)
    connection.execute("""UPDATE mail_outbox SET status='expired',payload=NULL,lease_token=NULL,lease_until=0,
        last_error='expired' WHERE id IN (SELECT id FROM mail_outbox WHERE status IN ('queued','processing') AND expires_at<=? LIMIT 200)""",(now,))
    connection.execute("""UPDATE mail_outbox SET status=CASE WHEN attempts>=? THEN 'failed' ELSE 'queued' END,
        payload=CASE WHEN attempts>=? THEN NULL ELSE payload END,lease_token=NULL,lease_until=0,
        next_attempt=?,last_error='interrupted' WHERE status='processing' AND lease_until<=?""",(maximum,maximum,now,now))
    connection.execute("""DELETE FROM mail_outbox WHERE id IN (SELECT id FROM mail_outbox
        WHERE status IN ('delivered','failed','expired') AND created_at<? ORDER BY id LIMIT 200)""",(now-7*86400,))


def enqueue(connection,dedupe_key,to,subject,text,html=None,*,kind='report',expires_at=None,now=None):
    now=int(time.time() if now is None else now)
    if not isinstance(dedupe_key,str) or not 1<=len(dedupe_key)<=180 or kind not in ('report','verification','security'):
        raise MailError('invalid_message')
    address(to)
    if not isinstance(subject,str) or not 1<=len(subject)<=200 or any(char in subject for char in '\r\n\0'):
        raise MailError('invalid_message')
    if not isinstance(text,str) or not text or html is not None and not isinstance(html,str):raise MailError('invalid_message')
    payload=json.dumps({'to':to,'subject':subject,'text':text,'html':html},ensure_ascii=False).encode('utf-8')
    if len(payload)>65536:raise MailError('message_too_large')
    expiry=now+7*86400 if expires_at is None else expires_at
    if type(expiry) is not int or expiry<=now:raise MailError('invalid_expiry')
    encrypted=cipher().encrypt(payload).decode('ascii')
    lock(connection);maintain(connection,now)
    existing=connection.execute('SELECT id FROM mail_outbox WHERE dedupe_key=?',(dedupe_key,)).fetchone()
    if existing:return existing['id']
    pending=connection.execute("SELECT COUNT(*) FROM mail_outbox WHERE status IN ('queued','processing')").fetchone()[0]
    if pending>=setting('MAX_PENDING',2000,10000) or connection.execute('SELECT COUNT(*) FROM mail_outbox').fetchone()[0]>=10000:
        raise MailError('outbox_full')
    message_id='<'+hashlib.sha256(dedupe_key.encode()).hexdigest()+'@cityreport.local>'
    connection.execute('''INSERT INTO mail_outbox(dedupe_key,payload,message_id,kind,status,next_attempt,created_at,expires_at)
        VALUES(?,?,?,?,'queued',?,?,?)''',(dedupe_key,encrypted,message_id,kind,now,now,expiry))
    return connection.execute('SELECT id FROM mail_outbox WHERE dedupe_key=?',(dedupe_key,)).fetchone()['id']


class SMTP:
    def __init__(self):
        self.host=os.getenv('CITYREPORT_SMTP_HOST','')
        self.sender=address(os.getenv('CITYREPORT_MAIL_FROM',''))
        self.mode=os.getenv('CITYREPORT_SMTP_SECURITY','starttls')
        try:self.port=int(os.getenv('CITYREPORT_SMTP_PORT','587'))
        except ValueError:raise MailError('smtp_unconfigured') from None
        self.timeout=setting('TIMEOUT',10,30)
        if not self.host or len(self.host)>253 or not 1<=self.port<=65535 or self.mode not in ('starttls','ssl'):
            raise MailError('smtp_unconfigured')

    def deliver(self,payload,message_id):
        message=EmailMessage();message['From']=self.sender;message['To']=address(payload['to'])
        message['Subject']=payload['subject'];message['Message-ID']=message_id
        message.set_content(payload['text'])
        if payload['html'] is not None:message.add_alternative(payload['html'],subtype='html')
        connection=None
        try:
            context=ssl.create_default_context()
            if self.mode=='ssl':connection=smtplib.SMTP_SSL(self.host,self.port,timeout=self.timeout,context=context)
            else:
                connection=smtplib.SMTP(self.host,self.port,timeout=self.timeout)
                connection.ehlo();connection.starttls(context=context);connection.ehlo()
            username=os.getenv('CITYREPORT_SMTP_USERNAME','');password=os.getenv('CITYREPORT_SMTP_PASSWORD','')
            if bool(username)!=bool(password):raise MailError('smtp_unconfigured')
            if username:connection.login(username,password)
            connection.send_message(message,from_addr=self.sender,to_addrs=[payload['to']])
        except smtplib.SMTPAuthenticationError:raise MailError('authentication_rejected') from None
        except smtplib.SMTPRecipientsRefused as error:
            temporary=any(code<500 for code,_ in error.recipients.values())
            raise MailError('recipient_rejected',temporary) from None
        except (smtplib.SMTPDataError,smtplib.SMTPSenderRefused) as error:
            raise MailError('provider_rejected',error.smtp_code<500) from None
        except (TimeoutError,socket.timeout):raise MailError('timeout',True) from None
        except (smtplib.SMTPException,OSError):raise MailError('provider_unavailable',True) from None
        finally:
            if connection is not None:
                try:connection.quit()
                except (smtplib.SMTPException,OSError):connection.close()


def claim(connect,now):
    with closing(connect()) as connection,connection:
        lock(connection);maintain(connection,now)
        state=connection.execute('SELECT * FROM mail_state WHERE id=1').fetchone()
        if state['worker_until']>now:return None
        row=connection.execute("SELECT * FROM mail_outbox WHERE status='queued' AND next_attempt<=? AND expires_at>? ORDER BY next_attempt,id LIMIT 1",(now,now)).fetchone()
        if row is None:return None
        bucket=now//3600;count=state['rate_count'] if state['rate_bucket']==bucket else 0
        if count>=setting('HOURLY_LIMIT',100,10000):
            connection.execute('UPDATE mail_outbox SET next_attempt=? WHERE id=?',((bucket+1)*3600,row['id']))
            return None
        token=uuid.uuid4().hex;lease=now+120
        connection.execute('UPDATE mail_state SET worker_token=?,worker_until=?,rate_bucket=?,rate_count=? WHERE id=1',(token,lease,bucket,count+1))
        connection.execute("UPDATE mail_outbox SET status='processing',attempts=attempts+1,lease_token=?,lease_until=? WHERE id=?",(token,lease,row['id']))
        result=dict(row);result.update(lease_token=token,attempts=row['attempts']+1);return result


def run_batch(connect,*,transport=None,now=None,limit=10):
    if type(limit) is not int or not 1<=limit<=20:raise ValueError('Mail batch must be 1..20.')
    mode=os.getenv('CITYREPORT_MAIL_TRANSPORT','disabled')
    if transport is None:
        with closing(connect()) as connection,connection:
            lock(connection);maintain(connection,int(time.time() if now is None else now))
        if mode!='smtp':return {'processed':0,'status':'disabled'}
        try:transport=SMTP();cipher()
        except MailError as error:return {'processed':0,'status':error.code}
    processed=0
    for _ in range(limit):
        timestamp=int(time.time() if now is None else now);row=claim(connect,timestamp)
        if row is None:break
        error=None
        try:
            payload=json.loads(cipher().decrypt(row['payload'].encode('ascii')))
            transport.deliver(payload,row['message_id'])
        except MailError as failure:error=failure
        except (InvalidToken,ValueError,TypeError,KeyError):error=MailError('payload_unreadable')
        except Exception:error=MailError('delivery_interrupted',True)
        with closing(connect()) as connection,connection:
            lock(connection)
            retry=error is not None and error.retryable and row['attempts']<setting('MAX_ATTEMPTS',5,10)
            status='queued' if retry else 'failed' if error else 'delivered'
            delay=min(3600,60*2**(row['attempts']-1))
            connection.execute('''UPDATE mail_outbox SET status=?,payload=CASE WHEN ?=1 THEN payload ELSE NULL END,
                next_attempt=?,delivered_at=?,last_error=?,lease_token=NULL,lease_until=0
                WHERE id=? AND status='processing' AND lease_token=?''',
                (status,int(retry),timestamp+delay,timestamp if error is None else None,error.code if error else None,row['id'],row['lease_token']))
            connection.execute('UPDATE mail_state SET worker_token=NULL,worker_until=0 WHERE id=1 AND worker_token=?',(row['lease_token'],))
        processed+=1
    return {'processed':processed,'status':'ready'}


def status(connect):
    mode=os.getenv('CITYREPORT_MAIL_TRANSPORT','disabled')
    configured=False;reason='transport_disabled'
    if mode=='smtp':
        try:SMTP();cipher();configured=True;reason='ready'
        except MailError as error:reason=error.code
    with closing(connect()) as connection:
        counts={row['status']:row['count'] for row in connection.execute('SELECT status,COUNT(*) count FROM mail_outbox GROUP BY status')}
    return {'transport':mode,'configured':configured,'reason':reason,'counts':counts}


def start_worker(connect):
    stop=threading.Event()
    def work():
        while not stop.is_set():
            try:run_batch(connect)
            except Exception:pass  # No payload/provider exception is printed; state remains recoverable.
            stop.wait(2 if os.getenv('CITYREPORT_MAIL_TRANSPORT','disabled')=='smtp' else 30)
    threading.Thread(target=work,name='cityreport-mail',daemon=True).start()
    return stop
