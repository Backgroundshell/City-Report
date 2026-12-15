"""Synthetic signed identities and loopback callbacks; no Google requests."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import http.client
import json
import os
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit,parse_qs
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric import rsa
import jwt
import app,google_auth as google
import test_auth as fixtures


class GoogleAuthTests(unittest.TestCase):
    close_server=fixtures.AuditIdentityTests.close_server
    request=fixtures.AuditIdentityTests.request
    login=fixtures.AuditIdentityTests.login
    def setUp(self):
        fixtures.AuditIdentityTests.setUp(self)
        environment=patch.dict(os.environ,{'CITYREPORT_GOOGLE_CLIENT_ID':'fixture.apps.googleusercontent.com',
            'CITYREPORT_GOOGLE_CLIENT_SECRET':'synthetic-only','CITYREPORT_GOOGLE_REDIRECT_URI':f'http://127.0.0.1:{self.server.server_port}/api/auth/google/callback',
            'CITYREPORT_OAUTH_KEY':Fernet.generate_key().decode(),'CITYREPORT_RATE_OAUTH':'100'})
        environment.start();self.addCleanup(environment.stop)
    def claims(self,**changes):
        now=int(time.time())
        return {'iss':'https://accounts.google.com','aud':google.config()[0],'sub':'synthetic-subject',
            'email':'google@example.invalid','email_verified':True,'name':'Synthetic Google Resident','iat':now,'exp':now+3600,'nonce':'synthetic-nonce',**changes}
    def start(self,cookie=None,data=None):
        result=self.request('POST','/api/auth/google/start',data or {'action':'signin'},cookie)
        self.assertEqual(result[0],200,result[2]);state=parse_qs(urlsplit(result[2]['authorization_url']).query)['state'][0]
        return state,result[1]['Set-Cookie'].split(';',1)[0]
    def callback(self,state,cookie):
        connection=http.client.HTTPConnection(*self.server.server_address,timeout=10)
        connection.request('GET','/api/auth/google/callback?state='+state+'&code=synthetic-code',headers={'Cookie':cookie})
        response=connection.getresponse();headers=response.getheaders();body=response.read();connection.close()
        self.assertIn(response.status,(200,303))
        if response.status==200:
            import re
            target=re.search(rb'id="oauth-continue" href="([^"]+)"',body)[1].decode()
            self.assertNotIn(b'synthetic-code',body)
            self.assertEqual(dict(headers)['Referrer-Policy'],'no-referrer')
            self.assertEqual(dict(headers)['Cache-Control'],'no-store')
            self.assertIn('SameSite=Strict',next(value for key,value in headers if key=='Set-Cookie' and value.startswith('cityreport_session=')))
        else:target=dict(headers)['Location']
        return target,next((value.split(';',1)[0] for key,value in headers if key=='Set-Cookie' and value.startswith('cityreport_session=')),None)
    def test_signed_claim_validation_and_algorithm_rejection(self):
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        public=json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()));public.update(kid='fixture',use='sig',alg='RS256')
        encode=lambda claims:jwt.encode(claims,key,algorithm='RS256',headers={'kid':'fixture'})
        self.assertEqual(google.validate_token(encode(self.claims()),'synthetic-nonce',jwks=[public])['sub'],'synthetic-subject')
        for changes in ({'iss':'https://untrusted.invalid'},{'aud':'other'},{'nonce':'wrong'},{'exp':int(time.time())-1},{'iat':int(time.time())+600},{'email_verified':False},{'sub':3}):
            with self.subTest(changes=changes),self.assertRaises(google.OAuthError):google.validate_token(encode(self.claims(**changes)),'synthetic-nonce',jwks=[public])
        token=jwt.encode(self.claims(),'synthetic-secret-at-least-thirty-two-bytes',algorithm='HS256',headers={'kid':'fixture'})
        with self.assertRaises(google.OAuthError):google.validate_token(token,'synthetic-nonce',jwks=[public])
    def test_state_browser_binding_expiry_encryption_and_single_use_race(self):
        with closing(app.db()) as connection,connection:
            url,browser=google.start(connection,None,{},'',verify=app.verify_password)
        state=parse_qs(urlsplit(url).query)['state'][0]
        stored=app.rows('SELECT * FROM oauth_states')[0];self.assertNotIn(browser,stored['payload']);self.assertNotIn('verifier',stored['payload'])
        with closing(app.db()) as connection,connection:
            with self.assertRaises(google.OAuthError):google.consume(connection,state,'a'*43)
        def consume(_):
            try:
                with closing(app.db()) as connection,connection:google.consume(connection,state,browser)
                return True
            except google.OAuthError:return False
        with ThreadPoolExecutor(max_workers=4) as executor:self.assertEqual(sum(executor.map(consume,range(4))),1)
        self.assertIsNone(app.rows('SELECT payload FROM oauth_states')[0]['payload'])
        with closing(app.db()) as connection,connection:
            url,browser=google.start(connection,None,{},'',verify=app.verify_password,now=100)
        with closing(app.db()) as connection,connection:
            with self.assertRaises(google.OAuthError):google.consume(connection,parse_qs(urlsplit(url).query)['state'][0],browser,now=400)
    def test_mocked_callback_registers_verified_resident_and_rejects_replay(self):
        state,binding=self.start()
        with patch.object(google,'exchange',return_value=self.claims()):target,cookie=self.callback(state,binding)
        self.assertEqual(target,'/');self.assertIsNotNone(cookie)
        user=self.request('GET','/api/session',cookie=cookie)[2]['user'];self.assertEqual(user['email'],'google@example.invalid');self.assertEqual(user['role'],'Mieszkaniec');self.assertTrue(user['email_verified'])
        self.assertFalse(self.request('GET','/api/account',cookie=cookie)[2]['password_available'])
        with patch.object(google,'exchange') as provider:
            self.assertEqual(self.callback(state,binding)[0],'/login?google=failed');provider.assert_not_called()
    def test_email_collision_requires_deliberate_authenticated_link_and_unlink(self):
        claims=self.claims(email='jan@cityreport.local')
        state,binding=self.start()
        with patch.object(google,'exchange',return_value=claims):self.assertEqual(self.callback(state,binding)[0],'/login?google=link_required')
        self.assertFalse(app.rows('SELECT * FROM external_identities'))
        local=self.login('jan@cityreport.local','CityReport123!')
        self.assertEqual(self.request('POST','/api/auth/google/start',{'action':'link','current_password':'wrong'},local)[0],401)
        state,binding=self.start(local,{'action':'link','current_password':'CityReport123!'})
        with patch.object(google,'exchange',return_value=claims):target,linked=self.callback(state,binding)
        self.assertEqual(target,'/#/settings');self.assertEqual(self.request('GET','/api/session',cookie=local)[0],401)
        self.assertTrue(self.request('GET','/api/auth/google/status',cookie=linked)[2]['linked'])
        result=self.request('POST','/api/auth/google/unlink',{'current_password':'CityReport123!'},linked)
        self.assertEqual(result[0],200,result[2]);self.assertFalse(app.rows('SELECT * FROM external_identities'))
    def test_session_revocation_during_consent_blocks_link(self):
        local=self.login('jan@cityreport.local','CityReport123!')
        state,binding=self.start(local,{'action':'link','current_password':'CityReport123!'})
        self.request('POST','/api/logout',{},local)
        with patch.object(google,'exchange',return_value=self.claims()):self.assertEqual(self.callback(state,binding)[0],'/login?google=proof')
        self.assertFalse(app.rows('SELECT * FROM external_identities'))

    def signed_provider(self,state,email='google@example.invalid',subject='synthetic-subject'):
        row=app.rows('SELECT payload FROM oauth_states WHERE state_hash=?',(__import__('hashlib').sha256(state.encode()).hexdigest(),))[0]
        pending=json.loads(google.config()[3].decrypt(row['payload'].encode()))
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        public=json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()));public.update(kid='fixture',use='sig',alg='RS256')
        token=jwt.encode(self.claims(email=email,sub=subject,nonce=pending['nonce']),key,algorithm='RS256',headers={'kid':'fixture'})
        def provider(url,data=None,**kwargs):
            if url==google.TOKEN:
                fields=parse_qs(data.decode())
                self.assertEqual(fields['redirect_uri'],[google.config()[2]])
                self.assertEqual(fields['code_verifier'],[pending['verifier']])
                self.assertEqual(fields['grant_type'],['authorization_code'])
                return {'id_token':token}
            self.assertEqual(url,google.CERTS)
            return {'keys':[public]}
        return patch.object(google,'request_json',side_effect=provider)

    def test_signed_exchange_new_account_and_subsequent_sign_in(self):
        before=len(app.rows('SELECT id FROM users'))
        for attempt in range(2):
            state,binding=self.start()
            with patch.object(google,'_cache',(0,[])),self.signed_provider(state):
                target,cookie=self.callback(state,binding)
            self.assertEqual(target,'/');self.assertIsNotNone(cookie)
            user=self.request('GET','/api/session',cookie=cookie)[2]['user']
            self.assertEqual(user['email'],'google@example.invalid')
            self.assertEqual(user['role'],'Mieszkaniec');self.assertTrue(user['email_verified'])
            self.assertFalse(self.request('GET','/api/account',cookie=cookie)[2]['password_available'])
        self.assertEqual(len(app.rows('SELECT id FROM users')),before+1)
        self.assertEqual(len(app.rows('SELECT * FROM external_identities')),1)
        self.assertFalse(app.rows('SELECT * FROM email_verifications'))

    def test_signed_exchange_existing_link_then_subsequent_sign_in(self):
        state,binding=self.start()
        with patch.object(google,'_cache',(0,[])),self.signed_provider(state,email='jan@cityreport.local'):
            self.assertEqual(self.callback(state,binding)[0],'/login?google=link_required')
        self.assertFalse(app.rows('SELECT * FROM external_identities'))
        local=self.login('jan@cityreport.local','CityReport123!')
        state,binding=self.start(local,{'action':'link','current_password':'CityReport123!'})
        with patch.object(google,'_cache',(0,[])),self.signed_provider(state,email='jan@cityreport.local'):
            target,linked=self.callback(state,binding)
        self.assertEqual(target,'/#/settings');self.assertIsNotNone(linked)
        self.assertEqual(self.request('GET','/api/session',cookie=local)[0],401)
        state,binding=self.start()
        with patch.object(google,'_cache',(0,[])),self.signed_provider(state,email='jan@cityreport.local'):
            target,cookie=self.callback(state,binding)
        self.assertEqual(target,'/');self.assertIsNotNone(cookie)
        self.assertTrue(self.request('GET','/api/auth/google/status',cookie=cookie)[2]['linked'])

    def test_wrong_host_is_rejected_before_provider_navigation(self):
        with patch.dict(os.environ,{'CITYREPORT_GOOGLE_REDIRECT_URI':f'http://localhost:{self.server.server_port}/api/auth/google/callback'}):
            status=self.request('GET','/api/auth/google/status')[2]
            self.assertTrue(status['available']);self.assertFalse(status['origin_matches'])
            self.assertEqual(self.request('POST','/api/auth/google/start',{})[0],400)
        self.assertFalse(app.rows('SELECT * FROM oauth_states'))

    def test_diagnostics_contain_only_controlled_stage_and_reason(self):
        state,binding=self.start()
        import urllib.error,io
        failure=urllib.error.HTTPError(google.TOKEN,400,'private-provider-secret',{},io.BytesIO(b'private-code-and-token'))
        with patch.object(google.urllib.request,'build_opener') as opener:
            opener.return_value.open.side_effect=failure
            with self.assertLogs('cityreport.oauth',level='WARNING') as logs:
                self.assertEqual(self.callback(state,binding)[0],'/login?google=unavailable')
        text=' '.join(logs.output)
        self.assertIn('stage=token_exchange result=provider_http_error',text)
        for secret in ('private-provider-secret','private-code-and-token','synthetic-code',state,binding,google.config()[1]):self.assertNotIn(secret,text)
        with self.assertLogs('cityreport.oauth',level='WARNING') as logs:google.diagnostic('secret-stage','private-provider-secret')
        self.assertIn('stage=request result=internal_error',' '.join(logs.output))

    def test_claim_failures_have_precise_safe_reasons(self):
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        public=json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()));public.update(kid='fixture',use='sig',alg='RS256')
        cases=[({'iat':int(time.time())+600},'future_token'),
            ({'iat':str(int(time.time()))},'timestamp_format'),
            ({'exp':int(time.time())+10000},'timestamp_window'),
            ({'azp':'other.apps.googleusercontent.com'},'audience_policy'),
            ({'email':'Invalid Name <private@example.invalid>'},'invalid_address'),
            ({'nonce':'wrong'},'invalid_nonce')]
        for changes,reason in cases:
            encoded=jwt.encode(self.claims(**changes),key,algorithm='RS256',headers={'kid':'fixture'})
            with self.subTest(reason=reason),self.assertRaises(google.OAuthError) as failed:
                google.validate_token(encoded,'synthetic-nonce',jwks=[public])
            self.assertEqual(failed.exception.stage,'token_validation')
            self.assertEqual(failed.exception.reason,reason)

    def test_bounded_clock_skew_accepts_next_second_and_rejects_stale_or_future_tokens(self):
        from datetime import datetime,timezone
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        public=json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()));public.update(kid='fixture',use='sig',alg='RS256')
        now=int(time.time())
        fresh=jwt.encode(self.claims(iat=now+1,exp=now+3600),key,algorithm='RS256',headers={'kid':'fixture'})
        invalid=[jwt.encode(claims,key,algorithm='RS256',headers={'kid':'fixture'})
            for claims in (self.claims(iat=now+3),self.claims(exp=now-3))]
        decode=jwt.decode
        def zero_tolerance(*args,**kwargs):
            kwargs['leeway']=0
            return decode(*args,**kwargs)
        with patch.object(jwt.api_jwt,'datetime') as clock:
            clock.now.return_value=datetime.fromtimestamp(now,timezone.utc)
            with patch.object(jwt,'decode',side_effect=zero_tolerance):
                with self.assertRaises(google.OAuthError) as failure:google.validate_token(fresh,'synthetic-nonce',jwks=[public])
                self.assertEqual(failure.exception.reason,'future_token')
            self.assertEqual(google.validate_token(fresh,'synthetic-nonce',jwks=[public])['sub'],'synthetic-subject')
            for token in invalid:
                with self.assertRaises(google.OAuthError):google.validate_token(token,'synthetic-nonce',jwks=[public])
