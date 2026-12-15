"""Recovery and registration retries use temporary accounts and encrypted test mail."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from cryptography.fernet import Fernet

import app
import credentials
import mail_delivery as mail


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        env=patch.dict(os.environ,{'DATABASE_URL':'','CITYREPORT_MAIL_TRANSPORT':'smtp',
            'CITYREPORT_MAIL_KEY':Fernet.generate_key().decode(),'CITYREPORT_MAIL_FROM':'sender@example.invalid',
            'CITYREPORT_SMTP_HOST':'smtp.example.invalid','CITYREPORT_RATE_RECOVERY':'50',
            'CITYREPORT_RESIDENT_PASSWORD':'CityReport123!','CITYREPORT_ADMIN_PASSWORD':'CityReportAdmin123!'})
        env.start();self.addCleanup(env.stop)
        db=patch.object(app,'DB_PATH',Path(temp.name)/'fixture.db');db.start();self.addCleanup(db.stop)
        app.init_db()
        with closing(app.db()) as c,c:
            c.execute("INSERT INTO sessions VALUES('old-session',2,9999999999)")
        self.server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        thread=threading.Thread(target=self.server.serve_forever,daemon=True);thread.start()
        self.addCleanup(self.stop,thread)

    def stop(self,thread):
        self.server.shutdown();self.server.server_close();thread.join()

    def post(self,path,data,language='en',origin=None):
        c=http.client.HTTPConnection(*self.server.server_address,timeout=10)
        headers={'Content-Type':'application/json','Accept-Language':language,'X-CityReport-Language':language}
        if origin:headers['Origin']=origin
        try:
            c.request('POST',path,json.dumps(data),headers)
            r=c.getresponse();return r.status,dict(r.getheaders()),json.loads(r.read())
        finally:c.close()

    def request_token(self,now=100,language='en'):
        with closing(app.db()) as c,c:credentials.request_recovery(c,'jan@cityreport.local',language,now=now)
        with closing(app.db()) as c:
            encrypted=c.execute("SELECT payload FROM mail_outbox WHERE kind='security' ORDER BY id DESC LIMIT 1").fetchone()[0]
        text=json.loads(mail.cipher().decrypt(encrypted.encode()))['text']
        import re
        return re.search(r'[A-Za-z0-9_-]{43}',text).group(),encrypted

    def recover(self,token,now=101,email='jan@cityreport.local'):
        with closing(app.db()) as c,c:return credentials.recover(c,email,token,'RecoveredPassword123!',hash_password=app.hash_password,now=now)

    def test_expiring_single_use_token_revokes_sessions_and_clears_payload(self):
        token,encrypted=self.request_token()
        self.assertNotIn(token,encrypted)
        with closing(app.db()) as c:self.assertNotEqual(c.execute('SELECT digest FROM password_recovery').fetchone()[0],token)
        self.assertTrue(self.recover(token));self.assertFalse(self.recover(token))
        with closing(app.db()) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM sessions WHERE user_id=2').fetchone()[0],0)
            self.assertIsNone(c.execute('SELECT payload FROM mail_outbox').fetchone()[0])
        self.assertEqual(self.post('/api/login',{'email':'jan@cityreport.local','password':'RecoveredPassword123!'})[0],200)
        self.assertEqual(self.post('/api/login',{'email':'jan@cityreport.local','password':'CityReport123!'})[0],401)

    def test_expiry_wrong_account_and_bad_token_leave_password_unchanged(self):
        token,_=self.request_token()
        self.assertFalse(self.recover(token,email='anna@cityreport.local'))
        self.assertFalse(self.recover('x'*43))
        self.assertFalse(self.recover(token,now=1000))
        self.assertEqual(self.post('/api/login',{'email':'jan@cityreport.local','password':'CityReport123!'})[0],200)

    def test_cooldown_and_replacement_invalidate_old_token(self):
        old,_=self.request_token()
        same,_=self.request_token(now=159);self.assertEqual(old,same)
        new,_=self.request_token(now=160);self.assertNotEqual(old,new)
        self.assertFalse(self.recover(old,161));self.assertTrue(self.recover(new,162))

    def test_concurrent_consumption_has_one_winner(self):
        token,_=self.request_token()
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(lambda _:self.recover(token),range(2))),[False,True])

    def test_password_change_invalidates_pending_recovery(self):
        token,_=self.request_token()
        with closing(app.db()) as c,c:c.execute('UPDATE users SET password_hash=? WHERE id=2',(app.hash_password('OtherPassword123!'),))
        self.assertFalse(self.recover(token))

    def test_queue_failure_rolls_back_replacement(self):
        token,_=self.request_token()
        with patch.object(mail,'enqueue',side_effect=mail.MailError('outbox_full')):
            with self.assertRaises(mail.MailError):self.request_token(now=160)
        self.assertTrue(self.recover(token,161))

    def test_request_response_is_neutral_for_unknown_unverified_and_external_accounts(self):
        accepted=self.post('/api/password/request',{'email':'jan@cityreport.local'})
        for email in ('absent@example.invalid','anna@cityreport.local'):
            if email.startswith('anna'):
                with closing(app.db()) as c,c:c.execute('UPDATE users SET password_hash=NULL WHERE id=1')
            result=self.post('/api/password/request',{'email':email})
            self.assertEqual(result[0],accepted[0]);self.assertEqual(result[2],accepted[2])
        with closing(app.db()) as c,c:c.execute('UPDATE users SET email_verified=0 WHERE id=2')
        self.assertEqual(self.post('/api/password/request',{'email':'jan@cityreport.local'})[2],accepted[2])
        self.assertNotIn('Set-Cookie',accepted[1])
        with patch.object(mail,'enqueue',side_effect=mail.MailError('outbox_full')):
            self.assertEqual(self.post('/api/password/request',{'email':'nobody@example.invalid'})[2],accepted[2])

    def test_ip_and_normalized_email_limits_and_cross_origin(self):
        with patch.dict(os.environ,{'CITYREPORT_RATE_RECOVERY':'2'}):
            for i in range(3):
                status,headers,_=self.post('/api/password/request',{'email':' JAN@CITYREPORT.LOCAL '})
                self.assertEqual(status,202 if i<2 else 429)
            self.assertIn('Retry-After',headers)
        self.assertEqual(self.post('/api/password/reset',{},origin='https://evil.example')[0],403)

    def test_api_reset_validation_and_no_auto_login(self):
        import time
        token,_=self.request_token(now=int(time.time()))
        payload={'email':'jan@cityreport.local','token':token,'new_password':'weak'}
        self.assertEqual(self.post('/api/password/reset',payload)[0],400)
        payload['new_password']='RecoveredPassword123!'
        result=self.post('/api/password/reset',payload)
        self.assertEqual(result[0],200);self.assertNotIn('Set-Cookie',result[1])
        self.assertEqual(self.post('/api/password/reset',payload)[0],400)

    def test_api_mail_failure_is_neutral_and_rolls_back(self):
        expected=self.post('/api/password/request',{'email':'absent@example.invalid'})
        with patch.object(mail,'enqueue',side_effect=mail.MailError('outbox_full')):
            actual=self.post('/api/password/request',{'email':'jan@cityreport.local'})
        self.assertEqual(actual[0],expected[0]);self.assertEqual(actual[2],expected[2])
        with closing(app.db()) as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM password_recovery').fetchone()[0],0)

    def test_localized_mail_and_neutral_responses(self):
        for index,language in enumerate(('pl','en','uk')):
            token,_=self.request_token(now=100+index*60,language=language)
            with closing(app.db()) as c:
                p=c.execute('SELECT payload FROM mail_outbox ORDER BY id DESC LIMIT 1').fetchone()[0]
            text=json.loads(mail.cipher().decrypt(p.encode()))
            self.assertEqual(text['subject'],app.localization.translate('recovery.title',language))
            self.assertEqual(text['subject'],{'pl':'Odzyskaj hasło','en':'Recover password','uk':'Відновити пароль'}[language])
            self.assertIn(token,text['text'])

    def test_repeated_registration_recovers_unverified_account_without_overwriting_password(self):
        with closing(app.db()) as c,c:
            c.execute('UPDATE users SET email_verified=0 WHERE id=2')
            before=c.execute('SELECT password_hash FROM users WHERE id=2').fetchone()[0]
        result=self.post('/api/register',{'name':'Replacement','email':'jan@cityreport.local','password':'DifferentPassword123!'})
        self.assertEqual(result[0],202)
        with closing(app.db()) as c:
            self.assertEqual(c.execute('SELECT password_hash FROM users WHERE id=2').fetchone()[0],before)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM mail_outbox WHERE kind='verification'").fetchone()[0],1)
        self.assertEqual(self.post('/api/verification/request',{'email':'jan@cityreport.local'})[0],202)
        with closing(app.db()) as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM mail_outbox WHERE kind='verification'").fetchone()[0],1)


if __name__=='__main__':unittest.main()
