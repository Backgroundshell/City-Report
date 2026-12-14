"""Composer-facing API contracts with authenticated synthetic actors."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
import database
import test_auth as fixtures


class ConversationControlsTests(unittest.TestCase):
    close_server=fixtures.AuditIdentityTests.close_server
    request=fixtures.AuditIdentityTests.request
    login=fixtures.AuditIdentityTests.login

    def setUp(self):
        environment=patch.dict(app.os.environ,{'DATABASE_URL':''});environment.start();self.addCleanup(environment.stop)
        fixtures.AuditIdentityTests.setUp(self)
        self.admin=self.login();self.resident=self.login('jan@cityreport.local','CityReport123!')

    def test_all_administrative_update_types_are_attributed_audited_and_do_not_change_status(self):
        original=app.rows('SELECT status,status_version FROM reports WHERE id=1')
        ids=[]
        for kind in database.MESSAGE_TYPES:
            payload={'body':'Literal <b>'+kind+'</b>','type':kind,'request_id':str(uuid.uuid4()),'actor_ref':2,'role':'resident'}
            status,_,result=self.request('POST','/api/reports/1/messages',payload,self.admin)
            self.assertEqual(status,201,result);ids.append(result['id'])
            if kind!='message':self.assertEqual(self.request('POST','/api/reports/1/messages',payload,self.resident)[0],403)
        self.assertEqual(app.rows('SELECT status,status_version FROM reports WHERE id=1'),original)
        events=self.request('GET','/api/reports/1/history',cookie=self.resident)[2]['events']
        messages=[event for event in events if event['event_type']=='message']
        self.assertEqual([event['id'] for event in messages],ids)
        self.assertEqual([event['message_type'] for event in messages],list(database.MESSAGE_TYPES))
        self.assertTrue(all(event['actor_ref']==1 and event['actor_role']=='administrator' for event in messages))
        audit=app.rows("SELECT * FROM audit_log WHERE event_code='report.message_created' ORDER BY id")
        self.assertEqual(len(audit),len(ids));self.assertTrue(all(event['actor_id']==1 for event in audit))


if __name__=='__main__':unittest.main()
