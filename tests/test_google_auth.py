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
            'CITYREPORT_GOOGLE_CLIENT_SECRET':'synthetic-only','CITYREPORT_GOOGLE_REDIRECT_URI':'http://127.0.0.1/api/auth/google/callback',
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
        response=connection.getresponse();headers=response.getheaders();response.read();connection.close()
        self.assertEqual(response.status,303)
        return dict(headers)['Location'],next((value.split(';',1)[0] for key,value in headers if key=='Set-Cookie' and value.startswith('cityreport_session=')),None)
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
