"""Google authorization-code sign-in with browser-bound, single-use OIDC state."""
from contextlib import closing
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import ssl
import threading
import time
import urllib.request
from urllib.parse import urlencode,urlsplit
from cryptography.fernet import Fernet,InvalidToken
import jwt
import database
import localization
import mail_delivery
import security

AUTH='https://accounts.google.com/o/oauth2/v2/auth'
TOKEN='https://oauth2.googleapis.com/token'
CERTS='https://www.googleapis.com/oauth2/v3/certs'
_cache=(0,[])
_cache_lock=threading.Lock()


class OAuthError(ValueError):
    def __init__(self,key='google.failed',status=400):super().__init__(key);self.status=status


def config():
    client=os.getenv('CITYREPORT_GOOGLE_CLIENT_ID','');secret=os.getenv('CITYREPORT_GOOGLE_CLIENT_SECRET','');redirect=os.getenv('CITYREPORT_GOOGLE_REDIRECT_URI','')
    try:
        parts=urlsplit(redirect);parts.port
        valid=(parts.scheme=='https' or parts.scheme=='http' and parts.hostname in ('localhost','127.0.0.1')) and parts.hostname and not parts.username and not parts.password and not parts.query and not parts.fragment and parts.path=='/api/auth/google/callback'
        cipher=Fernet(os.environ['CITYREPORT_OAUTH_KEY'].encode('ascii'))
    except (ValueError,KeyError,UnicodeError):raise OAuthError('google.unavailable',503) from None
    if not valid or not re.fullmatch(r'[A-Za-z0-9._-]{1,250}\.apps\.googleusercontent\.com',client) or not 1<=len(secret)<=512 or any(c in secret for c in '\r\n\0'):
        raise OAuthError('google.unavailable',503)
    return client,secret,redirect,cipher


def available():
    try:config();return True
    except OAuthError:return False


def migrate(connection):
    connection.execute('''CREATE TABLE external_identities(provider TEXT NOT NULL CHECK(provider='google'),subject TEXT NOT NULL,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,created_at INTEGER NOT NULL,
        PRIMARY KEY(provider,subject),UNIQUE(provider,user_id))''')
    connection.execute('''CREATE TABLE oauth_states(state_hash TEXT PRIMARY KEY,browser_hash TEXT NOT NULL,payload TEXT,
        expires_at INTEGER NOT NULL,used_at INTEGER)''')
    connection.execute('CREATE INDEX oauth_expiry ON oauth_states(expires_at)')


def lock(connection):
    if not connection.in_transaction:connection.execute('BEGIN IMMEDIATE')
    connection.execute("UPDATE security_lock SET generation=generation+1 WHERE name='admission'")


def start(connection,user,data,token,*,verify,language='pl',now=None):
    client,secret,redirect,cipher=config();now=int(time.time() if now is None else now)
    action=data.get('action','signin')
    if action not in ('signin','link') or set(data)-{'action','current_password'}:raise OAuthError()
    owner=None;session_hash=None
    lock(connection)
    if action=='link':
        if not user:raise OAuthError('google.proof',401)
        account=connection.execute('SELECT password_hash,email_verified FROM users WHERE id=?',(user['id'],)).fetchone()
        proof=data.get('current_password')
        session_hash=hashlib.sha256(token.encode()).hexdigest()
        session=connection.execute('SELECT user_id FROM sessions WHERE token_hash=? AND expires_at>?',(session_hash,now)).fetchone()
        if not account or not account['email_verified'] or not account['password_hash'] or not isinstance(proof,str) or not 1<=len(proof)<=128 or not verify(proof,account['password_hash']) or not session or session['user_id']!=user['id']:
            raise OAuthError('google.proof',401)
        owner=user['id']
    elif 'current_password' in data:raise OAuthError()
    connection.execute('DELETE FROM oauth_states WHERE state_hash IN (SELECT state_hash FROM oauth_states WHERE expires_at<=? LIMIT 200)',(now,))
    if connection.execute('SELECT COUNT(*) FROM oauth_states').fetchone()[0]>=1000:raise OAuthError('google.unavailable',503)
    state,browser,nonce,verifier=(secrets.token_urlsafe(32) for _ in range(4))
    payload=cipher.encrypt(json.dumps({'nonce':nonce,'verifier':verifier,'user_id':owner,'session_hash':session_hash,'locale':localization.locale(language)}).encode()).decode()
    connection.execute('INSERT INTO oauth_states(state_hash,browser_hash,payload,expires_at) VALUES(?,?,?,?)',
        (hashlib.sha256(state.encode()).hexdigest(),hashlib.sha256(browser.encode()).hexdigest(),payload,now+300))
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    return AUTH+'?'+urlencode({'client_id':client,'redirect_uri':redirect,'response_type':'code','scope':'openid email profile',
        'state':state,'nonce':nonce,'code_challenge':challenge,'code_challenge_method':'S256','prompt':'select_account'}),browser


def consume(connection,state,browser,*,now=None):
    now=int(time.time() if now is None else now)
    if not all(isinstance(value,str) and re.fullmatch('[A-Za-z0-9_-]{43}',value) for value in (state,browser)):raise OAuthError()
    lock(connection)
    row=connection.execute('SELECT * FROM oauth_states WHERE state_hash=?',(hashlib.sha256(state.encode()).hexdigest(),)).fetchone()
    if not row or row['used_at'] is not None or row['expires_at']<=now or not hmac.compare_digest(row['browser_hash'],hashlib.sha256(browser.encode()).hexdigest()):raise OAuthError()
    connection.execute('UPDATE oauth_states SET used_at=?,payload=NULL WHERE state_hash=?',(now,row['state_hash']))
    try:return json.loads(config()[3].decrypt(row['payload'].encode()))
    except (InvalidToken,ValueError,TypeError):raise OAuthError() from None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def request_json(url,data=None):
    try:
        client=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
        request=urllib.request.Request(url,data=data,headers={'Accept':'application/json','Content-Type':'application/x-www-form-urlencoded'})
        with client.open(request,timeout=8) as response:
            raw=response.read(131073)
            if len(raw)>131072:raise OAuthError()
        return json.loads(raw)
    except (OSError,ValueError):raise OAuthError('google.unavailable',503) from None


def keys():
    global _cache
    with _cache_lock:
        if time.monotonic()-_cache[0]>300 or not _cache[1]:
            result=request_json(CERTS)
            found=result.get('keys') if isinstance(result,dict) else None
            if not isinstance(found,list) or not 1<=len(found)<=20:raise OAuthError()
            _cache=(time.monotonic(),found)
        return _cache[1]


def validate_token(encoded,nonce,*,jwks=None):
    if not isinstance(encoded,str) or len(encoded)>32768:raise OAuthError()
    try:
        header=jwt.get_unverified_header(encoded)
        if header.get('alg')!='RS256' or not isinstance(header.get('kid'),str) or len(header['kid'])>128 or header.get('crit'):raise OAuthError()
        found=[key for key in (keys() if jwks is None else jwks) if key.get('kid')==header['kid'] and key.get('kty')=='RSA' and key.get('use','sig')=='sig' and key.get('alg','RS256')=='RS256']
        if len(found)!=1:raise OAuthError()
        key=jwt.PyJWK.from_dict(found[0],algorithm='RS256').key
        if not 2048<=key.key_size<=4096:raise OAuthError()
        claims=jwt.decode(encoded,key,algorithms=['RS256'],audience=config()[0],issuer=['accounts.google.com','https://accounts.google.com'],
            options={'require':['exp','iat','sub','aud','iss','nonce','email','email_verified']})
        now=int(time.time())
        if claims['aud']!=config()[0] or claims.get('azp',config()[0])!=config()[0] or type(claims['exp']) is not int or type(claims['iat']) is not int or claims['exp']>now+7200 or claims['iat']<now-86400:
            raise OAuthError()
        if not isinstance(claims['nonce'],str) or not hmac.compare_digest(claims['nonce'],nonce) or claims['email_verified'] is not True:raise OAuthError()
        if not isinstance(claims['sub'],str) or not 1<=len(claims['sub'])<=255:raise OAuthError()
        claims['email']=mail_delivery.address(claims['email']).lower()
        return claims
    except (jwt.PyJWTError,ValueError,TypeError,KeyError,AttributeError,RuntimeError):raise OAuthError() from None


def exchange(code,pending):
    if not isinstance(code,str) or not 1<=len(code)<=4096:raise OAuthError()
    client,secret,redirect,_=config()
    response=request_json(TOKEN,urlencode({'code':code,'client_id':client,'client_secret':secret,'redirect_uri':redirect,
        'grant_type':'authorization_code','code_verifier':pending['verifier']}).encode())
    return validate_token(response.get('id_token'),pending['nonce'])


def finish(connection,claims,pending,*,session_seconds):
    now=int(time.time());lock(connection)
    identity=connection.execute("SELECT user_id FROM external_identities WHERE provider='google' AND subject=?",(claims['sub'],)).fetchone()
    owner=pending.get('user_id')
    if owner:
        connection.execute('UPDATE users SET id=id WHERE id=?',(owner,))
        session=connection.execute('SELECT user_id FROM sessions WHERE token_hash=? AND expires_at>?',(pending['session_hash'],now)).fetchone()
        if not session or session['user_id']!=owner:raise OAuthError('google.proof',401)
        if identity and identity['user_id']!=owner:raise OAuthError('google.failed',409)
    elif identity:owner=identity['user_id']
    else:
        if connection.execute('SELECT id FROM users WHERE lower(email)=?',(claims['email'],)).fetchone():raise OAuthError('google.link_required',409)
        name=claims.get('name')
        if not isinstance(name,str) or not name.strip() or len(name)>100 or any(ord(char)<32 for char in name):name=claims['email'].split('@')[0][:80]
        owner=connection.execute('''INSERT INTO users(name,email,role,password_hash,locale,locale_explicit,email_verified)
            VALUES(?,?,'Mieszkaniec',NULL,?,1,1)''',(name.strip(),claims['email'],pending['locale'])).lastrowid
        database.write_audit(connection,'account.registered',owner,context={'account_id':owner})
    if not identity:
        if connection.execute("SELECT subject FROM external_identities WHERE provider='google' AND user_id=?",(owner,)).fetchone():raise OAuthError('google.failed',409)
        connection.execute("INSERT INTO external_identities(provider,subject,user_id,created_at) VALUES('google',?,?,?)",(claims['sub'],owner,now))
        if pending.get('user_id'):database.write_audit(connection,'account.google_linked',owner,actor={'id':owner})
    verified=connection.execute('SELECT email_verified FROM users WHERE id=?',(owner,)).fetchone()
    if not verified or not verified['email_verified']:raise OAuthError('google.proof',401)
    if pending.get('user_id'):connection.execute('DELETE FROM sessions WHERE user_id=?',(owner,))
    token=secrets.token_urlsafe(32)
    connection.execute('INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),owner,now+session_seconds))
    return token


def unlink(connection,user,data,token,*,verify,session_seconds):
    if set(data)!={'current_password'} or not isinstance(data['current_password'],str) or not 1<=len(data['current_password'])<=128:raise OAuthError('google.proof',401)
    lock(connection)
    account=connection.execute('SELECT password_hash,email_verified FROM users WHERE id=?',(user['id'],)).fetchone()
    session=connection.execute('SELECT user_id FROM sessions WHERE token_hash=? AND expires_at>?',(hashlib.sha256(token.encode()).hexdigest(),int(time.time()))).fetchone()
    if not session or session['user_id']!=user['id'] or not account or not account['email_verified'] or not account['password_hash'] or not verify(data['current_password'],account['password_hash']):raise OAuthError('google.proof',401)
    connection.execute("DELETE FROM external_identities WHERE provider='google' AND user_id=?",(user['id'],))
    database.write_audit(connection,'account.google_unlinked',user['id'],actor=user)
    connection.execute('DELETE FROM sessions WHERE user_id=?',(user['id'],))
    replacement=secrets.token_urlsafe(32)
    connection.execute('INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,?)',(hashlib.sha256(replacement.encode()).hexdigest(),user['id'],int(time.time())+session_seconds))
    return replacement


for _key in ('failed','unavailable','proof','link_required'):
    localization.API_MESSAGE_KEYS['google.'+_key]='google.'+_key
