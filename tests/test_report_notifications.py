from contextlib import closing
import json,os,unittest,uuid
from unittest.mock import patch
from cryptography.fernet import Fernet
import app,mail_delivery as mail,report_notifications as notices
import test_auth as fixtures

class ReportNotificationTests(unittest.TestCase):
    close_server=fixtures.AuditIdentityTests.close_server
    request=fixtures.AuditIdentityTests.request
    login=fixtures.AuditIdentityTests.login
    def setUp(self):
        fixtures.AuditIdentityTests.setUp(self)
        self.admin=self.login();self.resident=self.login('jan@cityreport.local','CityReport123!')
        environment=patch.dict(os.environ,{'CITYREPORT_MAIL_TRANSPORT':'smtp','CITYREPORT_MAIL_KEY':Fernet.generate_key().decode(),'CITYREPORT_PUBLIC_URL':'https://city.example.invalid'})
        environment.start();self.addCleanup(environment.stop)
    def payloads(self):
        return [json.loads(mail.cipher().decrypt(row['payload'].encode())) for row in app.rows('SELECT payload FROM mail_outbox ORDER BY id')]
    def test_localized_plain_responses_deduplication_and_html_escaping(self):
        for language in ('pl','en','uk'):
            with closing(app.db()) as c,c:
                c.execute('UPDATE users SET locale=? WHERE id=2',(language,))
                c.execute('UPDATE reports SET title=? WHERE id=1',('<script>literal title</script>',))
            payload={'body':'Private body stays in the application','request_id':str(uuid.uuid4())}
            first=self.request('POST','/api/reports/1/messages',payload,self.admin)
            self.assertEqual(first[0],201,first[2]);before=len(self.payloads())
            self.assertEqual(self.request('POST','/api/reports/1/messages',payload,self.admin)[0],200)
            self.assertEqual(len(self.payloads()),before)
            message=self.payloads()[-1]
            self.assertIn(notices.TEXT[language]['response'],message['subject'])
            self.assertIn('&lt;script&gt;',message['html']);self.assertNotIn('<script>',message['html'])
            self.assertIn('/#/reports/1/history',message['text']);self.assertNotIn('Private body',message['text'])
    def test_five_event_types_and_combined_status_produce_one_logical_email(self):
        for data in ({'body':'Response'}, {'body':'Information','type':'information_request'},
                     {'body':'Progress','status':'new'}, {'body':'Done','status':'resolved'},
                     {'body':'Rejected','status':'rejected','reason':'Outside remit'}):
            before=len(self.payloads())
            result=self.request('POST','/api/reports/1/messages',{**data,'request_id':str(uuid.uuid4())},self.admin)
            self.assertEqual(result[0],201,result[2]);self.assertEqual(len(self.payloads()),before+1)
        self.assertIn(notices.TEXT['pl']['rejected'],self.payloads()[-1]['subject'])
        before=len(self.payloads());self.assertEqual(self.request('POST','/api/reports/1/status',{'status':'new'},self.admin)[0],200)
        self.assertEqual(len(self.payloads()),before+1)
    def test_resident_messages_do_not_notify_and_rollback_cannot_enqueue(self):
        self.assertEqual(self.request('POST','/api/reports/1/messages',{'body':'Reply','request_id':str(uuid.uuid4())},self.resident)[0],201)
        self.assertEqual(self.payloads(),[])
        with patch.object(mail,'enqueue',side_effect=mail.MailError('outbox_full')):
            self.assertEqual(self.request('POST','/api/reports/1/status',{'status':'resolved'},self.admin)[0],503)
        self.assertEqual(app.rows('SELECT status FROM reports WHERE id=1')[0]['status'],'W toku')
        self.assertEqual(self.payloads(),[])
    def test_public_link_rejects_untrusted_configuration(self):
        for value in ('javascript:alert(1)','http://external.example','https://user:password@example.invalid','https://example.invalid/?redirect=elsewhere'):
            with patch.dict(os.environ,{'CITYREPORT_PUBLIC_URL':value}):
                with self.assertRaises(mail.MailError):notices.public_url()
    def test_operator_recovery_and_unverified_owners(self):
        result=self.request('POST','/api/reports/1/messages',{'body':'Reply','request_id':str(uuid.uuid4())},self.admin)
        event=result[2]['id']
        with closing(app.db()) as c,c:
            notices.enqueue_event(c,1,event,recovery_key='operator-1')
            notices.enqueue_event(c,1,event,recovery_key='operator-1')
        self.assertEqual(len(self.payloads()),2)
        with closing(app.db()) as c,c:c.execute('UPDATE users SET email_verified=0 WHERE id=2')
        self.assertEqual(self.request('POST','/api/reports/1/messages',{'body':'Skip','request_id':str(uuid.uuid4())},self.admin)[0],201)
        self.assertEqual(len(self.payloads()),2)
