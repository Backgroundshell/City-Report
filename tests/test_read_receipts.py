from contextlib import closing
import json
import unittest
import uuid
import app
import database
import test_auth as fixtures


class ReadReceiptTests(unittest.TestCase):
    close_server=fixtures.AuditIdentityTests.close_server
    request=fixtures.AuditIdentityTests.request
    login=fixtures.AuditIdentityTests.login

    def setUp(self):
        fixtures.AuditIdentityTests.setUp(self)
        self.admin=self.login();self.resident=self.login('jan@cityreport.local','CityReport123!')
        self.ids=[self.message() for _ in range(2)]

    def message(self,report=1,cookie=None):
        status,_,result=self.request('POST',f'/api/reports/{report}/messages',
            {'body':'Synthetic receipt fixture','request_id':str(uuid.uuid4())},cookie or self.admin)
        self.assertEqual(status,201,result);return result['id']

    def counts(self):
        result=self.request('GET','/api/reports',cookie=self.resident)[2]
        return next(report for report in result['reports'] if report['id']==1)

    def test_exact_displayed_ids_leave_concurrent_new_messages_unread(self):
        self.assertEqual(self.counts()['unread_count'],2)
        later=self.message()
        self.assertEqual(self.request('POST','/api/reports/1/read',{'event_ids':[self.ids[0]],'user_id':1},self.resident)[0],200)
        self.assertEqual(self.counts()['unread_count'],2)
        self.assertEqual(self.request('POST','/api/reports/1/read',{'event_ids':[self.ids[0]]},self.resident)[0],200)
        self.assertEqual(self.counts()['unread_count'],2)
        self.assertEqual(self.request('POST','/api/reports/1/read',{'event_ids':[self.ids[1],later]},self.resident)[0],200)
        app.init_db();self.assertEqual(self.counts()['unread_count'],0)
        self.message();self.assertEqual(self.counts()['unread_count'],1)

    def test_list_history_and_self_replies_never_imply_a_read(self):
        self.request('GET','/api/reports/1/history?limit=1',cookie=self.resident)
        self.message(cookie=self.resident)
        self.assertEqual(self.counts()['unread_count'],2)

    def test_global_summary_and_unread_filter_are_private_and_read_only(self):
        summary=self.request('GET','/api/resident/unread',cookie=self.resident)[2]
        self.assertEqual((summary['unread_count'],summary['unread_reports']),(2,1))
        self.assertEqual(self.request('GET','/api/resident/unread')[0],401)
        self.assertEqual(self.request('GET','/api/resident/unread',cookie=self.admin)[0],403)
        reports=self.request('GET','/api/reports?unread=1',cookie=self.resident)[2]['reports']
        self.assertEqual([report['id'] for report in reports],[1])
        self.assertEqual(app.rows('SELECT * FROM report_read_receipts'),[])
        self.assertEqual(self.request('GET','/api/reports?unread=bad',cookie=self.resident)[0],400)
        self.request('POST','/api/reports/1/read',{'event_ids':self.ids},self.resident)
        self.assertEqual(self.request('GET','/api/reports?unread=1',cookie=self.resident)[2]['reports'],[])
        updated=self.request('GET','/api/resident/unread',cookie=self.resident)[2]
        self.assertEqual(updated['unread_count'],0);self.assertNotEqual(updated['version'],summary['version'])

    def test_forged_ids_roles_and_foreign_reports_are_denied(self):
        foreign=self.message(report=2)
        self.assertEqual(self.request('POST','/api/reports/1/read',{'event_ids':self.ids})[0],401)
        self.assertEqual(self.request('POST','/api/reports/1/read',{'event_ids':self.ids},self.admin)[0],403)
        for ids in ([],[True],[foreign],[999999],self.ids+self.ids,list(range(101))):
            self.assertIn(self.request('POST','/api/reports/1/read',{'event_ids':ids},self.resident)[0],(400,404))
        with closing(app.db()) as connection,connection:
            other=connection.execute("INSERT INTO users(name,email,role,password_hash) SELECT 'Other','other@example.invalid','Mieszkaniec',password_hash FROM users WHERE id=2").lastrowid
        cookie=self.login('other@example.invalid','CityReport123!')
        self.assertEqual(self.request('POST','/api/reports/1/read',{'event_ids':self.ids},cookie)[0],404)
        self.assertEqual(app.rows('SELECT * FROM report_read_receipts'),[])

    def test_unread_attachment_flag_and_receipt_cascade(self):
        with closing(app.db()) as connection,connection:
            connection.execute("""INSERT INTO attachments(id,owner_id,owner_ref,report_id,message_id,filename,media_type,size,status,created_at,expires_at)
                VALUES(?,1,1,1,?,'fixture.txt','text/plain',3,'linked',0,0)""",(uuid.uuid4().hex,self.ids[0]))
        self.assertTrue(self.counts()['unread_attachments'])
        self.request('POST','/api/reports/1/read',{'event_ids':[self.ids[0]]},self.resident)
        self.assertFalse(self.counts()['unread_attachments'])
        with closing(app.db()) as connection,connection:connection.execute('DELETE FROM report_events WHERE id=?',(self.ids[0],))
        self.assertEqual(app.rows('SELECT * FROM report_read_receipts'),[])

    def test_dashboard_counts_activity_unread_and_ownership(self):
        with closing(app.db()) as connection,connection:
            for label in ('Rozwiązane','Odrzucone'):
                connection.execute("""INSERT INTO reports(user_id,category_id,title,description,address,status,created_at,updated_at)
                    VALUES(2,1,'Summary fixture','Synthetic','Fixture',?,?,?)""",(label,app.now(),app.now()))
        status,_,data=self.request('GET','/api/resident/dashboard',cookie=self.resident)
        self.assertEqual(status,200)
        self.assertEqual(data['metrics'],{'total':4,'new':1,'in_progress':1,'resolved':1,'rejected':1})
        self.assertEqual(data['unread_count'],2)
        self.assertTrue(all(event['report_id'] in (1,2) for event in data['activity']))
        self.assertLessEqual(len(data['recent_reports']),6);self.assertLessEqual(len(data['activity']),8)
        self.assertNotIn('priority',json.dumps(data))
        self.assertEqual(self.request('GET','/api/resident/dashboard')[0],401)
        self.assertEqual(self.request('GET','/api/resident/dashboard',cookie=self.admin)[0],403)
        with closing(app.db()) as connection,connection:
            connection.execute("INSERT INTO users(name,email,role,password_hash) SELECT 'Other','other@example.invalid','Mieszkaniec',password_hash FROM users WHERE id=2")
        other=self.login('other@example.invalid','CityReport123!')
        data=self.request('GET','/api/resident/dashboard',cookie=other)[2]
        self.assertEqual(data['metrics']['total'],0);self.assertEqual(data['unread_count'],0)
        self.assertEqual(data['activity'],[])
