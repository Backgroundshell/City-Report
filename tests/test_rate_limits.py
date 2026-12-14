"""Issue #13: abuse controls, resource bounds, persistence and recovery."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import http.client
from http.server import BaseHTTPRequestHandler
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import app
import security

PHOTO='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNoaGgAAAMEAYFL09IQAAAAAElFTkSuQmCC'


class RateLimitTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        database=patch.object(app,'DB_PATH',Path(temporary.name)/'synthetic.db')
        database.start(); self.addCleanup(database.stop)
        app.init_db()
        self.server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)

    def stop_server(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(timeout=10)
        self.assertFalse(self.thread.is_alive())

    def request(self,path,payload=None,cookie=None,headers=None):
        connection=http.client.HTTPConnection(*self.server.server_address,timeout=10)
        sent={'Content-Type':'application/json',**(headers or {})}
        if cookie: sent['Cookie']=cookie
        try:
            connection.request('POST' if payload is not None else 'GET',path,
                               json.dumps(payload) if payload is not None else None,sent)
            response=connection.getresponse()
            return response.status,dict(response.getheaders()),json.loads(response.read())
        finally:
            connection.close()

    def login(self):
        status,headers,_=self.request('/api/login',{'email':'jan@cityreport.local','password':'CityReport123!'})
        self.assertEqual(status,200)
        return headers['Set-Cookie'].split(';',1)[0]

    def test_login_limit_prevents_hashing_and_returns_retry_after(self):
        with patch.dict(os.environ,{'CITYREPORT_RATE_LOGIN':'2'}),patch.object(app,'verify_password',wraps=app.verify_password) as verify:
            payload={'email':'jan@cityreport.local','password':'wrong'}
            self.assertEqual(self.request('/api/login',payload)[0],401)
            self.assertEqual(self.request('/api/login',payload)[0],401)
            status,headers,body=self.request('/api/login',payload)
            self.assertEqual(status,429)
            self.assertGreaterEqual(int(headers['Retry-After']),1)
            self.assertNotIn('wrong',body['error'])
            self.assertEqual(verify.call_count,2)

    def test_account_limit_survives_client_rotation_and_email_case_changes(self):
        with patch.dict(os.environ,{'CITYREPORT_RATE_LOGIN':'2','CITYREPORT_TRUSTED_PROXIES':'127.0.0.1/32'}):
            for index in range(3):
                status,_,_=self.request('/api/login',{'email':' JAN@CITYREPORT.LOCAL ' if index%2 else 'jan@cityreport.local','password':'wrong'},
                                        headers={'X-Forwarded-For':f'192.0.2.{index+1}'})
                self.assertEqual(status,401 if index<2 else 429)

    def test_forwarded_address_is_ignored_without_an_explicit_trusted_proxy(self):
        with patch.dict(os.environ,{'CITYREPORT_TRUSTED_PROXIES':''}):
            self.assertEqual(security.client_address('127.0.0.1','192.0.2.1'),'127.0.0.1')
        with patch.dict(os.environ,{'CITYREPORT_TRUSTED_PROXIES':'127.0.0.1/32,172.16.0.0/12'}):
            self.assertEqual(security.client_address('127.0.0.1','203.0.113.1,192.0.2.1,172.17.0.2'),'192.0.2.1')
            with self.assertRaises(security.RateLimited):
                security.client_address('127.0.0.1','not-an-address')

    def test_fixed_window_is_atomic_across_connections_and_expires(self):
        def attempt(_):
            try:
                with closing(app.db()) as connection,connection:
                    security.consume(connection,'LOGIN','synthetic',timestamp=120,limit=3,window=60)
                return True
            except security.RateLimited:
                return False
        with ThreadPoolExecutor(max_workers=8) as executor:
            self.assertEqual(sum(executor.map(attempt,range(16))),3)
        with closing(app.db()) as connection,connection:
            security.consume(connection,'LOGIN','synthetic',timestamp=181,limit=3,window=60)
        self.assertEqual(len(app.rows('SELECT key FROM security_counters')),1)

    def test_restart_preserves_limits_accounts_and_reports(self):
        accounts=app.rows('SELECT * FROM users ORDER BY id')
        reports=app.rows('SELECT * FROM reports ORDER BY id')
        with closing(app.db()) as connection,connection:
            security.consume(connection,'LOGIN','persisted',timestamp=120,limit=1,window=60)
        app.init_db()
        with closing(app.db()) as connection,connection:
            with self.assertRaises(security.RateLimited):
                security.consume(connection,'LOGIN','persisted',timestamp=121,limit=1,window=60)
        self.assertEqual(app.rows('SELECT * FROM users ORDER BY id'),accounts)
        self.assertEqual(app.rows('SELECT * FROM reports ORDER BY id'),reports)

    def test_counter_cardinality_is_bounded_and_recovers_after_expiry(self):
        with closing(app.db()) as connection,connection:
            connection.executemany('INSERT INTO security_counters(key,hits,expires_at) VALUES(?,1,1000)',
                                   [(str(index),) for index in range(10000)])
        with self.assertRaises(security.RateLimited),closing(app.db()) as connection,connection:
            security.consume(connection,'LOGIN','new-account',timestamp=100,limit=2)
        self.assertEqual(app.rows('SELECT COUNT(*) count FROM security_counters')[0]['count'],10000)
        with closing(app.db()) as connection,connection:
            security.consume(connection,'LOGIN','new-account',timestamp=1001,limit=2)
        self.assertLessEqual(app.rows('SELECT COUNT(*) count FROM security_counters')[0]['count'],10000)

    def test_global_provider_leases_bound_concurrency_and_release_on_failure(self):
        with security.expensive_operation(app.db,maximum=2):
            with security.expensive_operation(app.db,maximum=2):
                with self.assertRaises(security.RateLimited):
                    with security.expensive_operation(app.db,maximum=2):
                        self.fail('Provider concurrency exceeded')
                self.assertEqual(len(app.rows('SELECT token FROM security_leases')),2)
        self.assertEqual(app.rows('SELECT token FROM security_leases'),[])
        with self.assertRaises(RuntimeError):
            with security.expensive_operation(app.db):
                raise RuntimeError('synthetic provider failure')
        self.assertEqual(app.rows('SELECT token FROM security_leases'),[])
        with closing(app.db()) as connection,connection:
            connection.execute("INSERT INTO security_leases(token,resource,expires_at) VALUES('abandoned','gemini',1)")
        with security.expensive_operation(app.db,maximum=1,timestamp=2):
            self.assertEqual(len(app.rows('SELECT token FROM security_leases')),1)

    def test_standalone_provider_guard_initializes_only_its_own_tables(self):
        with patch.object(app,'DB_PATH',app.DB_PATH.parent/'provider-only.db'):
            with security.expensive_operation(app.db):
                self.assertEqual(len(app.rows('SELECT token FROM security_leases')),1)
            self.assertEqual(app.rows('SELECT token FROM security_leases'),[])
            self.assertEqual(app.rows("SELECT name FROM sqlite_master WHERE type='table' AND name='users'"),[])

    def test_automatic_photo_descriptions_cannot_bypass_ai_quota(self):
        cookie=self.login()
        with patch.dict(os.environ,{'CITYREPORT_RATE_AI':'1'}),patch.object(app,'gemini_chat',return_value='Synthetic description') as provider:
            self.assertEqual(self.request('/api/ai/describe',{'image_data':PHOTO},cookie)[0],200)
            before=app.rows('SELECT id FROM reports')
            payload={'title':'Synthetic report','address':'Synthetic address','category_id':1,'photo_data':PHOTO,'description':''}
            self.assertEqual(self.request('/api/reports',payload,cookie)[0],429)
            self.assertEqual(provider.call_count,1)
            self.assertEqual(app.rows('SELECT id FROM reports'),before)

    def test_upload_and_read_limits_preserve_normal_manual_submission(self):
        cookie=self.login()
        payload={'title':'Synthetic photo','address':'Synthetic address','category_id':1,'photo_data':PHOTO,'description':'Manual description'}
        with patch.dict(os.environ,{'CITYREPORT_RATE_UPLOAD':'1','CITYREPORT_RATE_READ':'1'}):
            self.assertEqual(self.request('/api/reports',payload,cookie)[0],200)
            self.assertEqual(self.request('/api/reports',payload,cookie)[0],429)
            self.assertEqual(self.request('/api/reports',{**payload,'photo_data':None},cookie)[0],200)
            self.assertEqual(self.request('/api/overview',cookie=cookie)[0],200)
            self.assertEqual(self.request('/api/overview',cookie=cookie)[0],429)

    def test_overload_does_not_spawn_unbounded_threads_and_recovers(self):
        entered=threading.Condition(); released=threading.Event(); count=[0]; finished=[0]
        class SlowHandler(BaseHTTPRequestHandler):
            def do_GET(handler):
                with entered:
                    count[0]+=1; entered.notify_all()
                released.wait(10)
                handler.send_response(200);handler.send_header('Content-Length','0');handler.end_headers()
            def log_message(self,*args): pass
        class ObservedServer(security.BoundedHTTPServer):
            def process_request_thread(self,*args):
                try:
                    super().process_request_thread(*args)
                finally:
                    with entered:
                        finished[0]+=1; entered.notify_all()
        with patch.dict(os.environ,{'CITYREPORT_HTTP_THREADS':'2'}):
            server=ObservedServer(('127.0.0.1',0),SlowHandler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        def fetch(_):
            client=http.client.HTTPConnection(*server.server_address,timeout=10)
            try:
                client.request('GET','/');response=client.getresponse();response.read();return response.status
            finally: client.close()
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                active=[pool.submit(fetch,index) for index in range(2)]
                with entered:
                    self.assertTrue(entered.wait_for(lambda:count[0]==2,timeout=5))
                self.assertEqual(fetch(3),503)
                self.assertEqual(count[0],2)
                released.set()
                self.assertEqual([future.result() for future in active],[200,200])
                with entered:
                    self.assertTrue(entered.wait_for(lambda:finished[0]==2,timeout=5))
                self.assertEqual(fetch(4),200)
        finally:
            released.set();server.shutdown();server.server_close();thread.join(timeout=10)
