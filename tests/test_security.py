"""Defensive boundary tests against a temporary database and loopback server."""
import base64
from contextlib import closing
import http.client
import io
import json
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from PIL import Image

import app
import validation


class ReleaseAuthorizationMatrix(unittest.TestCase):
    """Use ordinary requests and synthetic identities to check role boundaries."""
    def test_protected_reads_require_a_session_and_keep_other_residents_private(self):
        import test_auth as fixtures
        fixture=fixtures.AuditIdentityTests('test_system_and_registration_events_do_not_invent_authenticated_authors')
        fixture.setUp()
        try:
            owner=fixture.login('jan@cityreport.local','CityReport123!')
            admin=fixture.login()
            with closing(app.db()) as connection,connection:
                identity=connection.execute("INSERT INTO users(name,email,role,password_hash) SELECT 'Matrix resident','matrix@example.invalid','Mieszkaniec',password_hash FROM users WHERE id=2").lastrowid
                report=connection.execute("INSERT INTO reports(user_id,category_id,title,description,address,status,created_at,updated_at) VALUES(?,1,'Private matrix report','Private matrix body','Private address','Nowe',?,?)",(identity,app.now(),app.now())).lastrowid
            for path in ('/api/overview','/api/account','/api/preferences','/api/reports','/api/resident/dashboard','/api/resident/unread','/api/reports/1/history'):
                self.assertEqual(fixture.request('GET',path)[0],401,path)
            for path in (f'/api/reports/{report}',f'/api/reports/{report}/history',f'/api/reports/{report}/thumbnail'):
                self.assertEqual(fixture.request('GET',path,cookie=owner)[0],404,path)
            for path in ('/api/ai/status','/api/city/cases'):
                self.assertEqual(fixture.request('GET',path,cookie=owner)[0],403,path)
            self.assertEqual(fixture.request('GET',f'/api/reports/{report}',cookie=admin)[0],200)
            self.assertNotIn('Private matrix body',json.dumps(fixture.request('GET','/api/overview',cookie=owner)[2]))
        finally:
            fixture.doCleanups()


def photograph(format='PNG'):
    output = io.BytesIO()
    Image.new('RGB', (12, 12), '#808080').save(output, format=format)
    mime = {'PNG':'png', 'JPEG':'jpeg', 'WEBP':'webp', 'GIF':'gif'}[format]
    return 'data:image/' + mime + ';base64,' + base64.b64encode(output.getvalue()).decode()


class SecurityBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.seed = cls.root / 'seed.db'
        cls.env = patch.dict(app.os.environ, {'DATABASE_URL':'', 'CITYREPORT_SECURE_COOKIES':'',
            'CITYREPORT_ADMIN_PASSWORD':'CityReportAdmin123!', 'CITYREPORT_RESIDENT_PASSWORD':'CityReport123!'})
        cls.env.start()
        with patch.object(app, 'DB_PATH', cls.seed):
            app.init_db()
        cls.server = app.ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.env.stop()
        cls.temp.cleanup()

    def setUp(self):
        self.path = self.root / (self._testMethodName + '.db')
        shutil.copyfile(self.seed, self.path)
        database = patch.object(app, 'DB_PATH', self.path)
        database.start()
        self.addCleanup(database.stop)

    def request(self, method, path, data=None, cookie=None, headers=None, raw=None):
        request_headers = {'Content-Type':'application/json'}
        if cookie:
            request_headers['Cookie'] = cookie
        request_headers.update(headers or {})
        connection = http.client.HTTPConnection(*self.server.server_address, timeout=5)
        body = raw if raw is not None else json.dumps(data or {})
        connection.request(method, path, body if method == 'POST' else None, request_headers)
        response = connection.getresponse()
        result = response.status, dict(response.getheaders()), response.read()
        connection.close()
        return result

    def login(self, admin=False):
        status, headers, body = self.request('POST','/api/login', {
            'email':'anna@cityreport.local' if admin else 'jan@cityreport.local',
            'password':'CityReportAdmin123!' if admin else 'CityReport123!'})
        self.assertEqual(status,200,body)
        return headers['Set-Cookie'].split(';',1)[0]

    def test_request_length_and_json_boundaries(self):
        for headers, raw, expected in (
            ({'Content-Length':str(app.MAX_REQUEST_BYTES + 1)}, b'{}', 413),
            ({'Content-Length':'-1'}, b'', 400),
            ({'Content-Length':'invalid'}, b'', 400),
            ({'Transfer-Encoding':'chunked'}, b'', 400),
            ({}, b'not-json', 400), ({}, b'[]', 400),
        ):
            with self.subTest(headers=headers, raw=raw):
                self.assertEqual(self.request('POST','/api/login',headers=headers,raw=raw)[0],expected)

    def test_browser_origin_checks_and_json_content_type(self):
        cookie = self.login()
        for headers in ({'Origin':'https://different.example'}, {'Origin':'null'},
                        {'Sec-Fetch-Site':'cross-site'}, {'Sec-Fetch-Site':'same-site'}):
            self.assertEqual(self.request('POST','/api/logout',cookie=cookie,headers=headers)[0],403)
            self.assertEqual(self.request('GET','/api/session',cookie=cookie)[0],200)
        self.assertEqual(self.request('POST','/api/logout',cookie=cookie,
            headers={'Content-Type':'text/plain'})[0],415)
        host = 'http://127.0.0.1:' + str(self.server.server_port)
        self.assertEqual(self.request('POST','/api/logout',cookie=cookie,headers={'Origin':host})[0],200)

    def test_secure_cookie_login_and_logout_keep_local_http_usable(self):
        self.assertNotIn('; Secure', self.request('POST','/api/login',{
            'email':'jan@cityreport.local','password':'CityReport123!'})[1]['Set-Cookie'])
        with patch.dict(app.os.environ, {'CITYREPORT_SECURE_COOKIES':'1'}):
            _, headers, _ = self.request('POST','/api/login',{
                'email':'jan@cityreport.local','password':'CityReport123!'})
            cookie = headers['Set-Cookie']
            for flag in ('HttpOnly','SameSite=Strict','Secure'):
                self.assertIn(flag,cookie)
            logout = self.request('POST','/api/logout',cookie=cookie.split(';',1)[0])
            self.assertIn('; Secure',logout[1]['Set-Cookie'])
            self.assertIn('Max-Age=0',logout[1]['Set-Cookie'])

    def test_expired_and_revoked_sessions_fail(self):
        cookie = self.login()
        with closing(app.db()) as connection, connection:
            connection.execute('UPDATE sessions SET expires_at=0')
        self.assertEqual(self.request('GET','/api/overview',cookie=cookie)[0],401)
        cookie = self.login()
        self.assertEqual(self.request('POST','/api/logout',cookie=cookie)[0],200)
        self.assertEqual(self.request('GET','/api/overview',cookie=cookie)[0],401)

    def test_login_rejects_unbounded_or_nontext_credentials(self):
        for change in ({'email':[]}, {'password':{}}, {'email':'a'*255}, {'password':'a'*129}):
            status, _, _ = self.request('POST','/api/login',{
                'email':'jan@cityreport.local','password':'CityReport123!', **change})
            self.assertEqual(status,401)

    def test_report_field_types_limits_and_category_existence(self):
        cookie = self.login()
        report = {'title':'Report','description':'Details','address':'Address','category_id':1}
        before = app.rows('SELECT * FROM reports ORDER BY id')
        for change in ({'title':[]},{'description':{}},{'address':True},{'category_id':True},
                       {'title':' '},{'title':'a'*161},{'description':'a'*6001},
                       {'address':'a'*251},{'category_id':999999},{'photo_name':[]}):
            with self.subTest(change=change):
                self.assertEqual(self.request('POST','/api/reports',{**report,**change},cookie)[0],400)
        self.assertEqual(app.rows('SELECT * FROM reports ORDER BY id'),before)
        for report_id in (0,2147483648,9223372036854775808):
            self.assertEqual(self.request('GET','/api/reports/'+str(report_id),cookie=cookie)[0],404)

    def test_quoted_text_round_trips_as_literal_data(self):
        cookie = self.login()
        report = {'title':"St John's road", 'description':"Resident's report: <em>literal text</em>",
                  'address':"O'Reilly street", 'category_id':'1'}
        status, _, body = self.request('POST','/api/reports',report,cookie)
        self.assertEqual(status,200,body)
        detail = json.loads(self.request('GET','/api/reports/'+str(json.loads(body)['id']),cookie=cookie)[2])
        for name in ('title','description','address'):
            self.assertEqual(detail[name],report[name])
        self.assertEqual(len(app.rows('SELECT id FROM users')),2)

    def test_status_changes_validate_values_ids_and_permissions(self):
        admin, resident = self.login(True), self.login()
        before = app.rows('SELECT id,status FROM reports ORDER BY id')
        for status in ('unexpected',{},None):
            self.assertEqual(self.request('POST','/api/reports/1/status',{'status':status},admin)[0],400)
        self.assertEqual(self.request('POST','/api/reports/1/status',{'status':'Nowe'},resident)[0],403)
        self.assertEqual(self.request('POST','/api/reports/999999/status',{'status':'Nowe'},admin)[0],404)
        self.assertEqual(self.request('POST','/api/reports/1/extra/status',{'status':'Nowe'},admin)[0],404)
        self.assertEqual(app.rows('SELECT id,status FROM reports ORDER BY id'),before)

    def test_categories_accept_only_hex_colors_and_bounded_text(self):
        admin = self.login(True)
        for change in ({'name':[]},{'name':' '},{'name':'a'*81}, {'color':'"unexpected'},
                       {'color':{}},{'color':'red'}):
            self.assertEqual(self.request('POST','/api/categories',{
                'name':'Fixture category','color':'#123456',**change},admin)[0],400)
        self.assertEqual(self.request('POST','/api/categories',{'name':'Droga'},admin)[0],409)

    def test_photo_formats_and_bytes_are_verified_without_rewriting(self):
        for format in ('PNG','JPEG','WEBP','GIF'):
            value = photograph(format)
            self.assertEqual(validation.photo(value),value)
        cookie = self.login()
        for value in ('https://example.com/image.png', 'data:image/svg+xml;base64,cGhvdG8=',
                      'data:image/png;base64,cGhvdG8=',photograph().replace('image/png','image/jpeg'),
                      [], 'data:image/png;base64,invalid==='):
            self.assertEqual(self.request('POST','/api/reports',{
                'title':'Report','description':'Details','address':'Address','category_id':1,'photo_data':value},cookie)[0],400)
            with patch.object(app, 'gemini_chat') as upstream:
                self.assertEqual(self.request('POST','/api/ai/describe',{'image_data':value},cookie)[0],400)
                upstream.assert_not_called()

    def test_photo_size_and_pixel_limits(self):
        with patch.object(validation,'MAX_PHOTO_BYTES',10):
            with self.assertRaises(ValueError):
                validation.photo(photograph())
        with patch.object(validation,'MAX_IMAGE_PIXELS',10):
            with self.assertRaises(ValueError):
                validation.photo(photograph())

    def test_sensitive_static_files_are_unavailable_and_headers_are_set(self):
        public = self.root / 'public'
        public.mkdir(exist_ok=True)
        for name in ('.env','server.key','snapshot.db','internal.py','safe.txt'):
            (public/name).write_text('Synthetic fixture')
        with patch.object(app,'STATIC',public):
            for name in ('.env','server.key','snapshot.db','internal.py'):
                self.assertEqual(self.request('GET','/'+name)[0],404)
            status, headers, _ = self.request('GET','/safe.txt')
            self.assertEqual(status,200)
            self.assertEqual(headers['X-Content-Type-Options'],'nosniff')
            self.assertEqual(headers['X-Frame-Options'],'DENY')
            self.assertIn("script-src 'self'",headers['Content-Security-Policy'])

    def test_static_client_disconnect_is_handled_without_a_server_exception(self):
        fixture = self.root/'disconnect.txt'
        fixture.write_text('Synthetic static fixture')
        handler = object.__new__(app.Handler)
        handler.command = 'GET'
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        handler.wfile = Mock()
        handler.wfile.write.side_effect = BrokenPipeError()
        handler.send_static_file(fixture)
        handler.send_header.assert_any_call('Content-Type','text/plain')
