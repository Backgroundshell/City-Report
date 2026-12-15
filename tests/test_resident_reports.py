"""Resident-list contracts through real HTTP with synthetic SQLite fixtures."""
import base64
from contextlib import closing
import http.client
import io
import json
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from PIL import Image, PngImagePlugin

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
import test_auth as fixtures


class ResidentReportTests(unittest.TestCase):
    close_server=fixtures.AuditIdentityTests.close_server
    login=fixtures.AuditIdentityTests.login

    def setUp(self):
        environment=patch.dict(app.os.environ,{'DATABASE_URL':''});environment.start();self.addCleanup(environment.stop)
        fixtures.AuditIdentityTests.setUp(self)
        self.resident=self.login('jan@cityreport.local','CityReport123!');self.admin=self.login()
        with closing(app.db()) as connection,connection:
            self.other_id=connection.execute("INSERT INTO users(name,email,role,password_hash) SELECT 'Other resident','other@example.invalid','Mieszkaniec',password_hash FROM users WHERE id=2").lastrowid
            for report_id,date in ((1,'2026-01-01T10:00:00+00:00'),(2,'2026-02-01T10:00:00+00:00')):
                connection.execute('UPDATE reports SET created_at=?,updated_at=? WHERE id=?',(date,date,report_id))
            self.new_id=connection.execute('''INSERT INTO reports(user_id,category_id,title,description,address,status,created_at,updated_at)
                VALUES(2,1,'Third report','Own description','Own address',?,?,?)''',('Rozwiązane','2026-03-01T10:00:00+00:00','2026-03-01T10:00:00+00:00')).lastrowid
            self.private_id=connection.execute('''INSERT INTO reports(user_id,category_id,title,description,address,status,created_at,updated_at)
                VALUES(?,1,'Private needle','Private content','Private address','Nowe',?,?)''',(self.other_id,app.now(),app.now())).lastrowid

    def request(self,method,path,data=None,cookie=None):
        headers={'Content-Type':'application/json'}
        if cookie:headers['Cookie']=cookie
        connection=http.client.HTTPConnection(*self.server.server_address,timeout=10)
        try:
            connection.request(method,path,json.dumps(data) if data is not None else None,headers)
            response=connection.getresponse();raw=response.read()
            return response.status,dict(response.getheaders()),json.loads(raw) if response.getheader('Content-Type','').startswith('application/json') else raw
        finally:connection.close()

    def listing(self,**params):
        response=self.request('GET','/api/reports?'+urlencode(params),cookie=self.resident)
        self.assertEqual(response[0],200,response[2]);return response[2]

    def test_list_search_filters_and_all_sorts_are_owned_and_stable(self):
        self.assertEqual(self.request('GET','/api/reports')[0],401)
        self.assertEqual([r['id'] for r in self.listing()['reports']],[self.new_id,2,1])
        self.assertEqual([r['id'] for r in self.listing(sort='status')['reports']],[2,1,self.new_id])
        self.assertEqual([r['id'] for r in self.listing(status='in_progress')['reports']],[1])
        self.assertEqual([r['id'] for r in self.listing(q='THIRD')['reports']],[self.new_id])
        self.assertEqual(self.listing(q='Private needle')['total'],0)
        self.assertEqual(self.listing(q=str(self.private_id))['total'],0)
        self.assertEqual(self.listing(q='Own address')['total'],1)
        self.assertNotIn('photo_data',json.dumps(self.listing()))

    def test_activity_uses_messages_and_status_events_without_baseline_reordering(self):
        self.assertEqual([r['id'] for r in self.listing(sort='activity')['reports']],[self.new_id,2,1])
        self.assertEqual(self.request('POST','/api/reports/1/messages',{'body':'Latest activity','request_id':'bca09382-d1e0-4b90-ac68-3fc876e0911c'},self.admin)[0],201)
        self.assertEqual(self.listing(sort='activity')['reports'][0]['id'],1)
        self.assertEqual(self.request('POST',f'/api/reports/{self.new_id}/status',{'status':'new'},self.admin)[0],200)
        self.assertEqual(self.listing(sort='activity')['reports'][0]['id'],self.new_id)

    def test_invalid_queries_cannot_change_scope_or_execute_sql(self):
        for query in ('user_id=1','status=Nowe','sort=title','q='+('x'*201),'page=0','page=-1','page=1&page=2','sort=created&sort=status'):
            self.assertEqual(self.request('GET','/api/reports?'+query,cookie=self.resident)[0],400,query)
        self.assertEqual(self.listing(q="' OR 1=1 --")['reports'],[])
        self.assertEqual(self.listing(q='<b>literal</b>')['reports'],[])

    def test_pagination_never_embeds_evidence_and_does_not_skip_equal_dates(self):
        with closing(app.db()) as connection,connection:
            for index in range(52):
                connection.execute('''INSERT INTO reports(user_id,category_id,title,description,address,status,created_at,updated_at)
                    VALUES(2,1,?,'Text','Address','Nowe',?,?)''',(f'Paged {index}',app.now(),app.now()))
        first=self.listing();second=self.listing(page=2)
        self.assertEqual(len(first['reports']),50);self.assertEqual(len(second['reports']),5)
        self.assertTrue(first['has_more']);self.assertFalse(second['has_more'])
        ids=[r['id'] for page in (first,second) for r in page['reports']]
        self.assertEqual(len(set(ids)),55);self.assertNotIn(self.private_id,ids)

    def test_thumbnails_are_owned_resized_metadata_free_and_revoked_with_session(self):
        metadata=PngImagePlugin.PngInfo();metadata.add_text('Private metadata','Do not retain')
        with Image.new('RGB',(800,600),'red') as image:
            output=io.BytesIO();image.save(output,format='PNG',pnginfo=metadata)
        photo='data:image/png;base64,'+base64.b64encode(output.getvalue()).decode()
        with closing(app.db()) as connection,connection:
            connection.execute('UPDATE reports SET photo_data=?,photo_name=? WHERE id IN (1,?)',(photo,'fixture.png',self.private_id))
        url='/api/reports/1/thumbnail'
        self.assertEqual(self.request('GET',url)[0],401)
        self.assertEqual(self.request('GET',f'/api/reports/{self.private_id}/thumbnail',cookie=self.resident)[0],404)
        self.assertEqual(self.request('GET','/api/reports/2/thumbnail',cookie=self.resident)[0],404)
        status,headers,raw=self.request('GET',url,cookie=self.resident)
        self.assertEqual(status,200);self.assertEqual(headers['Content-Type'],'image/jpeg')
        self.assertIn('no-store',headers['Cache-Control']);self.assertNotIn(b'Do not retain',raw)
        with Image.open(io.BytesIO(raw)) as preview:self.assertEqual(preview.size,(320,240))
        self.assertEqual(app.rows('SELECT photo_data FROM reports WHERE id=1')[0]['photo_data'],photo)
        self.assertEqual(next(r for r in self.listing()['reports'] if r['id']==1)['thumbnail_url'],url)
        self.assertEqual(self.request('GET',f'/api/reports/{self.private_id}/thumbnail',cookie=self.admin)[0],200)
        self.request('POST','/api/logout',{},self.resident)
        self.assertEqual(self.request('GET',url,cookie=self.resident)[0],401)

    def test_malformed_legacy_photos_fail_safely_without_changing_original(self):
        with closing(app.db()) as connection,connection:
            connection.execute("UPDATE reports SET photo_data='data:image/svg+xml;base64,cHJpdmF0ZQ==' WHERE id=1")
        self.assertEqual(self.request('GET','/api/reports/1/thumbnail',cookie=self.resident)[0],404)
        self.assertEqual(app.rows('SELECT photo_data FROM reports WHERE id=1')[0]['photo_data'],'data:image/svg+xml;base64,cHJpdmF0ZQ==')

    def test_pagination_bound_keeps_new_insertions_out_of_existing_pages(self):
        with closing(app.db()) as connection,connection:
            for index in range(60):
                connection.execute("INSERT INTO reports(user_id,category_id,title,description,address,status,created_at,updated_at) VALUES(2,1,?,'Body','Address','Nowe',?,?)",(f'Bounded {index}',app.now(),app.now()))
        first=self.listing()
        with closing(app.db()) as connection,connection:
            added=connection.execute("INSERT INTO reports(user_id,category_id,title,description,address,status,created_at,updated_at) VALUES(2,1,'New arrival','Body','Address','Nowe',?,?)",(app.now(),app.now())).lastrowid
        second=self.listing(page=2,until=first['until'])
        ids=[item['id'] for data in (first,second) for item in data['reports']]
        self.assertEqual(len(ids),len(set(ids)));self.assertEqual(len(ids),first['total'])
        self.assertNotIn(added,ids);self.assertNotIn(self.private_id,ids)
        self.assertEqual(self.request('POST','/api/reports/1/priority',{'priority':'critical'},self.admin)[0],200)
        changed=self.request('GET',f"/api/reports?page=2&until={first['until']}&revision={first['revision']}",cookie=self.resident)
        self.assertEqual(changed[0],409)
        first=self.listing()
        self.assertEqual(self.request('POST','/api/reports/1/status',{'status':'resolved'},self.admin)[0],200)
        changed=self.request('GET',f"/api/reports?page=2&until={first['until']}&revision={first['revision']}",cookie=self.resident)
        self.assertEqual(changed[0],409)

    def test_admin_overview_and_search_are_bounded_and_summary_remains_global(self):
        with closing(app.db()) as connection,connection:
            for index in range(161):
                connection.execute("INSERT INTO reports(user_id,category_id,title,description,address,status,created_at,updated_at) VALUES(2,1,?,?,'Address','Nowe',?,?)",(f'Budget {index}','x'*6000,app.now(),app.now()))
        data=self.request('GET','/api/overview',cookie=self.admin)[2]
        self.assertEqual(len(data['reports']),50)
        self.assertGreater(data['metrics']['reports'],50)
        self.assertEqual(len(data['admin_summary']['latest']),5)
        self.assertTrue(all(len(item['description'])<=320 for item in data['reports']))
        self.assertNotIn('photo_data',json.dumps(data))
        search=self.request('GET','/api/reports/search?q=Budget',cookie=self.admin)[2]
        self.assertEqual(len(search['reports']),8)
        private=self.request('GET','/api/reports/search?q=Private',cookie=self.resident)[2]
        self.assertEqual(private['reports'],[])
        with patch.object(app,'gemini_chat',return_value='Synthetic bounded answer') as provider:
            response=self.request('POST','/api/ai/chat',{'message':'Summarise reports'},self.admin)
        self.assertEqual(response[0],200)
        self.assertEqual(response[2]['report_count'],100)
        self.assertTrue(response[2]['context_limited'])
        with patch.object(app,'gemini_chat',return_value='Synthetic focused answer') as provider:
            response=self.request('POST','/api/ai/chat',{'message':'Explain report #1'},self.admin)
        snapshot=json.loads(provider.call_args.args[0][1]['content'].split('\n',1)[1])
        self.assertIn(1,[item['id'] for item in snapshot['reports']])


if __name__=='__main__':unittest.main()
