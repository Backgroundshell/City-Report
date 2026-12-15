"""Attributable rejection, concurrency and legacy-data contracts."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
import database
import test_auth as fixtures


class ReportStatusTests(unittest.TestCase):
    close_server=fixtures.AuditIdentityTests.close_server
    request=fixtures.AuditIdentityTests.request
    login=fixtures.AuditIdentityTests.login

    def setUp(self):
        environment=patch.dict(app.os.environ,{'DATABASE_URL':''});environment.start();self.addCleanup(environment.stop)
        fixtures.AuditIdentityTests.setUp(self)
        self.admin=self.login();self.resident=self.login('jan@cityreport.local','CityReport123!')

    def snapshot(self):
        return {name:app.rows('SELECT * FROM '+name+' ORDER BY id') for name in ('reports','report_events','audit_log','city_cases','city_messages')}

    def change(self,**payload):
        return self.request('POST','/api/reports/1/status',payload,self.admin)

    def test_rejection_reason_boundaries_authorship_privacy_and_all_labels(self):
        before=self.snapshot()
        for reason in (None,'','  \n\t','x'*2001,False,{},[]):
            self.assertEqual(self.change(status='rejected',reason=reason)[0],400)
            self.assertEqual(self.snapshot(),before)
        self.assertEqual(self.request('POST','/api/reports/1/status',{'status':'rejected','reason':'Denied','actor_id':1},self.resident)[0],403)
        text='<b>Outside city remit</b>\nContact the building owner.'
        self.assertEqual(self.change(status='rejected',reason=text,actor_ref=2,created_at='1900-01-01')[0],200)
        event=app.rows("SELECT * FROM report_events WHERE event_type='status_changed' ORDER BY id DESC")[0]
        self.assertEqual((event['old_status'],event['new_status'],event['body']),('in_progress','rejected',text))
        self.assertEqual((event['actor_id'],event['actor_ref'],event['actor_role']),(1,1,'administrator'))
        self.assertTrue(event['created_at'].endswith('+00:00'))
        self.assertNotIn(text,json.dumps(app.rows('SELECT * FROM audit_log')))
        detail=self.request('GET','/api/reports/1',cookie=self.resident)[2]
        self.assertEqual((detail['status_code'],detail['status_version']),('rejected',1))
        self.assertEqual(self.request('GET','/api/overview',cookie=self.resident)[2]['metrics']['rejected'],1)
        self.assertEqual(self.request('GET','/api/reports?status=rejected',cookie=self.resident)[2]['reports'][0]['id'],1)
        self.assertEqual(self.change(status='new',reason='x'*2000)[0],200)

    def test_all_transitions_noops_and_stale_editor_versions_are_defined(self):
        for status in ('new','resolved','rejected','in_progress','rejected','new'):
            version=app.rows('SELECT status_version FROM reports WHERE id=1')[0]['status_version']
            result=self.change(status=status,reason='Preserved reason',expected_status_version=version)
            self.assertEqual(result[0],200,result[2]);self.assertEqual(result[2]['status_version'],version+1)
            before=self.snapshot()
            self.assertEqual(self.change(status=status,reason='Repeat reason',expected_status_version=version+1)[2]['changed'],False)
            self.assertEqual(self.snapshot(),before)
            self.assertEqual(self.change(status='resolved',expected_status_version=version)[0],409)
            self.assertEqual(self.snapshot(),before)
        for version in (-1,True,'0',1.5):self.assertEqual(self.change(status='new',expected_status_version=version)[0],400)

    def test_simultaneous_expected_version_changes_have_one_winner_and_one_history(self):
        before=len(app.rows("SELECT id FROM report_events WHERE event_type='status_changed'"))
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(lambda reason:self.change(status='rejected',reason=reason,expected_status_version=0),('Reason A','Reason B')))
        self.assertEqual(sorted(result[0] for result in outcomes),[200,409])
        self.assertEqual(len(app.rows("SELECT id FROM report_events WHERE event_type='status_changed'")),before+1)
        self.assertEqual(app.rows('SELECT status_version FROM reports WHERE id=1')[0]['status_version'],1)

    def test_combined_message_rejection_is_atomic_and_retry_safe(self):
        path='/api/reports/1/messages';payload={'body':'A message','status':'rejected','type':'rejection_explanation','reason':'Specific explanation','request_id':str(uuid.uuid4()),'expected_status_version':0}
        before=self.snapshot()
        self.assertEqual(self.request('POST',path,{**payload,'reason':'  '},self.admin)[0],400)
        self.assertEqual(self.snapshot(),before)
        with patch.object(database,'append_report_audit_event',side_effect=RuntimeError('Controlled failure')):
            self.assertEqual(self.request('POST',path,payload,self.admin)[0],503)
        self.assertEqual(self.snapshot(),before)
        first=self.request('POST',path,payload,self.admin)
        self.assertEqual(first[0],201,first[2]);after=self.snapshot()
        self.assertEqual(self.request('POST',path,payload,self.admin)[0],200)
        self.assertEqual(self.snapshot(),after)
        history=self.request('GET','/api/reports/1/history',cookie=self.resident)[2]['events']
        changed=next(row for row in history if row['event_type']=='status_changed')
        self.assertEqual(changed['related_event_id'],first[2]['id']);self.assertEqual(changed['body'],'Specific explanation')
        self.assertEqual(self.request('POST',path,{**payload,'reason':'Other explanation'},self.admin)[0],409)

    def test_city_correspondence_cannot_reopen_rejected_reports(self):
        case=self.request('POST','/api/city/cases',{'report_id':1,'department':'roads','subject':'Case','body':'Original correspondence'},self.admin)[2]
        self.change(status='rejected',reason='Outside remit')
        path='/api/city/cases/'+str(case['id'])+'/settings'
        before=self.snapshot()
        self.assertEqual(self.request('POST',path,{'department':'roads','status':'resolved'},self.admin)[0],409)
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(self.request('POST',path,{'department':'lighting','status':case['status']},self.admin)[0],200)
        self.assertEqual(app.rows('SELECT status_code FROM reports WHERE id=1')[0]['status_code'],'rejected')
        self.change(status='new')
        self.assertEqual(self.request('POST',path,{'department':'roads','status':'resolved'},self.admin)[0],200)
        self.assertEqual(app.rows('SELECT status_code FROM reports WHERE id=1')[0]['status_code'],'resolved')
        self.assertEqual(self.change(status='rejected',reason='Rejected second report')[0],200)
        self.assertEqual(self.change(status='rejected',reason='Repeat')[2]['changed'],False)
        self.assertEqual(self.request('POST','/api/reports/2/status',{'status':'rejected','reason':'No case'},self.admin)[0],200)
        self.assertEqual(self.request('POST','/api/city/cases',{'report_id':2,'department':'roads','subject':'Denied','body':'Denied'},self.admin)[0],409)

    def test_existing_rows_history_and_migration_checksums_survive_upgrade(self):
        with tempfile.TemporaryDirectory() as directory,patch.object(app,'DB_PATH',Path(directory)/'legacy.db'):
            plan=app.migration_registry()
            with patch.object(app,'migration_registry',return_value=plan[:4]):app.init_db()
            before=self.snapshot()
            checksums=app.rows('SELECT version,checksum FROM schema_migrations ORDER BY version')
            self.assertEqual(app.init_db()['applied'],[migration.version for migration in plan if migration.version>4])
            after=self.snapshot()
            for name in before:
                self.assertEqual([{key:row[key] for key in before[name][0]} for row in after[name]] if before[name] else after[name],before[name])
            self.assertEqual(app.rows('SELECT version,checksum FROM schema_migrations WHERE version<5 ORDER BY version'),checksums)
            with closing(app.db()) as connection:
                with self.assertRaises(database.MigrationError):database.migration_status(connection,plan[:4])
            self.assertEqual(app.init_db()['applied'],[])


if __name__=='__main__':unittest.main()
