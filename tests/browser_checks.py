"""UI regression suite using a temporary SQLite database and mocked Gemini.

Run separately with Python and Playwright installed. No production services change.
"""
import gc
import io
import json
import os
import re
from contextlib import closing
from pathlib import Path
import struct
import sys
import tempfile
import threading
import traceback
import unittest
from unittest.mock import patch
import urllib.error
from urllib.parse import urlsplit
import warnings
import zlib
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app
import database
from playwright.sync_api import expect, sync_playwright


def image_fixture():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    pixels = b"".join(b"\0" + bytes((130, 140, 150)) * 80 for _ in range(60))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 80, 60, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))


class InterfaceChecks(unittest.TestCase):
    def test_google_signin_and_signup_handoff_to_configured_origin(self):
        from cryptography.fernet import Fernet
        from urllib.parse import parse_qs
        canonical='http://localhost:'+str(self.server.server_port)
        config={'CITYREPORT_GOOGLE_CLIENT_ID':'fixture.apps.googleusercontent.com','CITYREPORT_GOOGLE_CLIENT_SECRET':'synthetic-only','CITYREPORT_GOOGLE_REDIRECT_URI':canonical+'/api/auth/google/callback','CITYREPORT_OAUTH_KEY':Fernet.generate_key().decode()}
        claims={'sub':'canonical-google-subject','email':'canonical-google@example.invalid','email_verified':True,'name':'Canonical Google Resident'}
        with patch.dict(os.environ,config),patch.object(app.google_auth,'exchange',return_value=claims):
            for registering in (False,True):
                page=self.open_page(width=390)
                if registering:page.locator('#auth-switch').click()
                def consent(route):
                    state=parse_qs(urlsplit(route.request.url).query)['state'][0]
                    destination=canonical+'/api/auth/google/callback?state='+state+'&code=synthetic-code'
                    route.fulfill(status=200,content_type='text/html',body='<a id="provider-continue" href="'+destination+'">Continue</a>')
                page.route('https://accounts.google.com/o/oauth2/v2/auth?*',consent)
                expect(page.locator('#google-signin')).to_be_enabled()
                page.locator('#google-signin').click()
                expect(page.locator('#provider-continue')).to_be_visible()
                page.locator('#provider-continue').click()
                expect(page.locator('body')).to_have_attribute('data-view','home')
                self.assertEqual(urlsplit(page.url).hostname,'localhost')
                account=page.request.get(canonical+'/api/account').json()
                self.assertFalse(account['password_available']);self.assertTrue(account['email_verified'])
            self.assertEqual(len(app.rows("SELECT id FROM users WHERE email='canonical-google@example.invalid'")),1)

    def test_city_composer_open_survives_same_route_refresh(self):
        page=self.login(route='#/reports/2',width=390)
        expect(page.locator('#detail-body')).to_be_visible()
        data=page.request.get(self.base+'/api/city/cases').json()
        pending=[]
        page.route('**/api/city/cases',lambda route:pending.append(route))
        with page.expect_request('**/api/city/cases'):
            page.locator('#detail-city-link').click()
        page.evaluate('renderRoute()')
        pending[0].fulfill(status=200,json=data)
        expect(page.locator('#city-compose-dialog')).to_be_visible()
        page.unroute('**/api/city/cases')

    def test_password_recovery_form_and_single_use_reset(self):
        import credentials, mail_delivery
        from cryptography.fernet import Fernet
        page=self.open_page(width=390)
        page.goto(self.base+'/login')
        for language in ('pl','en','uk'):
            page.locator('[data-language-select]').select_option(language)
            page.locator('#recovery-open').click()
            expect(page.locator('#recovery-panel h2')).to_have_text(page.evaluate("CityReportI18n.t('recovery.title')"))
            page.locator('#recovery-request input').fill('absent@example.invalid')
            page.locator('#recovery-request button').click()
            expect(page.locator('#recovery-feedback')).to_have_text(page.evaluate("CityReportI18n.t('recovery.sent')"))
            page.locator('#recovery-back').click()
        with patch.dict(os.environ,{'CITYREPORT_MAIL_KEY':Fernet.generate_key().decode()}):
            with closing(app.db()) as connection,connection:
                credentials.request_recovery(connection,'jan@cityreport.local','en')
                payload=connection.execute("SELECT payload FROM mail_outbox WHERE kind='security' ORDER BY id DESC LIMIT 1").fetchone()[0]
            token=re.search(r'[A-Za-z0-9_-]{43}',json.loads(mail_delivery.cipher().decrypt(payload.encode()))['text']).group()
            page.locator('#recovery-open').click()
            page.locator('#recovery-request input').fill('jan@cityreport.local')
            page.locator('#recovery-reset [name=token]').fill(token)
            page.locator('#recovery-reset [name=new_password]').fill('RecoveredPassword123!')
            page.locator('#recovery-reset button').click()
            expect(page.locator('#recovery-feedback')).to_have_text(page.evaluate("CityReportI18n.t('recovery.success')"))
            expect(page.locator('#recovery-reset [name=token]')).to_have_value('')
            page.locator('#recovery-back').click()
            page.locator('#password').fill('RecoveredPassword123!')
            page.locator('#login-submit').click()
            page.wait_for_url(re.compile('/#'))

    def test_release_viewport_language_theme_accessibility_matrix(self):
        for role in ('resident','admin'):
            page=self.login(role=role,width=390)
            for language in ('pl','en','uk'):
                page.locator('[data-language-select]').select_option(language)
                expect(page.locator('body')).to_have_attribute('data-locale',language)
                for theme in ('light','dark','system'):
                    page.locator('[data-theme-select]').first.select_option(theme)
                    expect(page.locator('html')).to_have_attribute('data-theme-mode',theme)
                    if theme=='system':
                        page.emulate_media(color_scheme='dark')
                        expect(page.locator('html')).to_have_attribute('data-theme','dark')
                    for width in (320,390,768,1440):
                        with self.subTest(role=role,language=language,theme=theme,width=width):
                            page.set_viewport_size({'width':width,'height':900})
                            self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                            self.assertEqual(page.evaluate('''() => [...document.querySelectorAll('button,input,select,textarea')]
                                .filter(e=>e.getClientRects().length && !e.closest('[hidden],.hidden') && e.type!=='hidden')
                                .filter(e=>!e.getAttribute('aria-label') && !e.getAttribute('aria-labelledby') && !e.labels?.length && !e.textContent.trim())
                                .map(e=>e.id || e.tagName)'''),[])
                            page.locator('a.brand').first.focus()
                            page.keyboard.press('Tab')
                            self.assertTrue(page.evaluate("document.activeElement!==document.body"))
                            self.assertTrue(page.evaluate("parseFloat(getComputedStyle(document.activeElement).outlineWidth)>=2"))
                            ratios=page.evaluate('''() => {
                                const s=getComputedStyle(document.documentElement);
                                const lum=name=>{const h=s.getPropertyValue(name).trim().replace('#','');const rgb=h.length===3?[...h].map(c=>parseInt(c+c,16)):[0,2,4].map(i=>parseInt(h.slice(i,i+2),16));return rgb.map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);};
                                return [['--text','--surface'],['--text-muted','--surface'],['--on-action','--action'],['--accent','--accent-soft'],['--danger','--danger-soft'],['--warning','--warning-soft'],['--success','--success-soft']].map(([a,b])=>(Math.max(lum(a),lum(b))+.05)/(Math.min(lum(a),lum(b))+.05));
                            }''')
                            self.assertTrue(all(ratio>=4.5 for ratio in ratios),ratios)
                            small=page.evaluate('''() => [...document.querySelectorAll('button,input,select,textarea')].filter(e=>e.getClientRects().length && !e.closest('[hidden],.hidden') && !e.classList.contains('sr-only') && e.type!=='hidden').filter(e=>{const r=((e.type==='checkbox' || e.type==='radio') && e.labels?.[0] ? e.labels[0] : e).getBoundingClientRect();return r.width<24 || r.height<24;}).map(e=>e.id || e.tagName)''')
                            self.assertEqual(small,[])
    def test_bounded_lists_preserve_search_and_restart_changed_pages(self):
        with closing(app.db()) as connection,connection:
            for index in range(65):
                connection.execute("INSERT INTO reports(user_id,category_id,title,description,address,status,created_at,updated_at) VALUES(2,1,?,'Body','Address','Nowe',?,?)",('Paged fixture '+str(index),app.now(),app.now()))
        resident=self.login(role='resident',width=390,route='#/my-reports')
        expect(resident.locator('#resident-report-results .report-card')).to_have_count(50)
        resident.locator('#resident-report-pagination button').last.click()
        expect(resident.locator('#resident-report-results .report-card')).to_have_count(17)
        with closing(app.db()) as connection,connection:
            connection.execute("UPDATE reports SET status='Rozwiązane',status_version=status_version+1 WHERE id=1")
        resident.locator('#resident-report-pagination button').first.click()
        expect(resident.locator('#resident-report-feedback')).to_have_text(resident.evaluate("CityReportI18n.t('performance.changed')"))
        resident.locator('#resident-report-retry').click()
        expect(resident.locator('#resident-report-results .report-card')).to_have_count(50)
        administrator=self.login(width=1440)
        administrator.locator('#workspace-search').fill('Duża dziura')
        expect(administrator.locator('#workspace-search-results a')).to_have_count(1)
        expect(administrator.locator('#workspace-search-results a')).to_have_attribute('href','#/reports/1')

    @classmethod
    def setUpClass(cls):
        cls.environment = patch.dict(os.environ, {
            "DATABASE_URL":"", "CITYREPORT_FRONTEND":"", "GEMINI_API_KEY":"browser-only-fake-key",
            "CITYREPORT_ADMIN_PASSWORD":"CityReportAdmin123!", "CITYREPORT_RESIDENT_PASSWORD":"CityReport123!",
        })
        cls.environment.start()
        cls.addClassCleanup(cls.environment.stop)
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        cls.browser = cls.playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.contexts = []
        self.errors = []
        self.console = []
        self.network_errors = []
        self.server_errors = []
        self.diagnostic_errors = []
        self.screenshots = set()
        warning_guard = warnings.catch_warnings(record=True)
        self.resource_warnings = warning_guard.__enter__()
        warnings.simplefilter('always',ResourceWarning)
        self.addCleanup(warning_guard.__exit__,None,None,None)
        self.addCleanup(self.finish_test)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        database = patch.object(app,'DB_PATH',Path(self.temp.name)/'browser.db')
        database.start()
        self.addCleanup(database.stop)
        app.init_db()
        self.images = []
        self.vision_error = False
        def provider(request, **kwargs):
            if not request.full_url.startswith(app.GEMINI_BASE_URL):
                raise AssertionError("Unexpected upstream request")
            data = json.loads(request.data)
            for message in data["messages"]:
                if isinstance(message["content"], list):
                    self.images.extend(part["image_url"]["url"] for part in message["content"] if part["type"] == "image_url")
            if self.vision_error:
                raise urllib.error.HTTPError(request.full_url, 429, "private provider detail", {}, io.BytesIO(b"private"))
            return io.BytesIO(json.dumps({"choices":[{"message":{"content":"Uszkodzona nawierzchnia wymaga naprawy."},
                                                     "finish_reason":"stop"}]}).encode())
        upstream = patch.object(app.urllib.request, "urlopen", side_effect=provider)
        upstream.start()
        self.addCleanup(upstream.stop)
        locations = patch.object(app, "lookup_location", return_value=[
            {"address":"Test location", "latitude":50.07, "longitude":19.95}
        ])
        locations.start()
        self.addCleanup(locations.stop)
        owner = self
        class FixtureServer(app.ThreadingHTTPServer):
            daemon_threads = False
            def handle_error(self,request,client_address):
                owner.server_errors.append(traceback.format_exc())
        self.server = FixtureServer(('127.0.0.1',0),app.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)
        self.base = 'http://127.0.0.1:' + str(self.server.server_port)

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=10)
        self.assertFalse(self.thread.is_alive(),'Fixture HTTP server did not stop')

    def close_context(self,context,index):
        directory = os.getenv('CITYREPORT_BROWSER_ARTIFACTS')
        try:
            if directory:
                path = Path(directory)
                path.mkdir(parents=True, exist_ok=True)
                stem = self._testMethodName + '-' + str(index)
                if context.pages:
                    try:
                        context.pages[-1].screenshot(path=str(path / (stem + '.png')),full_page=True,timeout=5000)
                    except Exception as error:
                        self.diagnostic_errors.append('Screenshot: '+str(error))
                try:
                    context.tracing.stop(path=str(path / (stem + '.zip')))
                except Exception as error:
                    self.diagnostic_errors.append('Trace: '+str(error))
        finally:
            context.close()

    def finish_test(self):
        gc.collect()
        leaks = [str(item.message) for item in self.resource_warnings if item.category is ResourceWarning]
        directory = os.getenv('CITYREPORT_BROWSER_ARTIFACTS')
        if directory:
            path = Path(directory)
            path.mkdir(parents=True,exist_ok=True)
            (path/(self._testMethodName+'-errors.json')).write_text(json.dumps({
                'page_errors':self.errors,'console':self.console,'unexpected_network':self.network_errors,
                'server_errors':self.server_errors,'diagnostic_errors':self.diagnostic_errors,
                'resource_warnings':leaks},indent=2),encoding='utf-8')
        self.assertEqual(self.errors, [])
        self.assertEqual(self.network_errors, [])
        self.assertEqual(self.server_errors, [])
        self.assertEqual(self.diagnostic_errors, [])
        self.assertEqual(leaks, [])

    def route_request(self,route):
        url = urlsplit(route.request.url)
        if url.hostname in ('127.0.0.1','localhost') and url.port == self.server.server_port:
            route.continue_()
        elif url.hostname == 'tile.openstreetmap.org' or (url.hostname or '').endswith('.tile.openstreetmap.org'):
            route.fulfill(body=image_fixture(),content_type='image/png')
        else:
            self.network_errors.append(url.scheme+'://'+url.netloc)
            route.abort()

    def capture_console(self,message):
        text=message.text
        for secret in ('CityReportAdmin123!','CityReport123!','BrowserResident123!','browser-only-fake-key'):
            text=text.replace(secret,'[fixture credential]')
        self.console.append({'type':message.type,'text':text})
        if text.startswith('[unhandledrejection]'):
            self.errors.append(text)

    def open_page(self, width=1440, route='', locale=None):
        mobile = width < 650
        context = self.browser.new_context(viewport={"width":width,"height":900},
                                           is_mobile=mobile, has_touch=mobile, locale=locale)
        self.contexts.append(context)
        self.addCleanup(self.close_context,context,len(self.contexts)-1)
        if os.getenv('CITYREPORT_BROWSER_ARTIFACTS'):
            context.tracing.start(screenshots=True, snapshots=True)
        context.route('**/*',self.route_request)
        page = context.new_page()
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.on('console',self.capture_console)
        page.add_init_script("window.addEventListener('unhandledrejection', event => console.error('[unhandledrejection] ' + String(event.reason)));")
        page.goto(self.base + "/login" + route)
        return page

    def login(self, role="admin", width=1440, route=""):
        page = self.open_page(width=width,route=route)
        page.locator("#email").fill("anna@cityreport.local" if role == "admin" else "jan@cityreport.local")
        page.locator("#password").fill("CityReportAdmin123!" if role == "admin" else "CityReport123!")
        page.locator("#login-submit").click()
        expect(page.locator('body')).to_have_attribute('data-view', re.compile('.+'))
        expect(page.locator('body')).not_to_have_class(re.compile(r'\bauth-pending\b'))
        return page

    def test_explicit_language_survives_login_logout_refresh_and_second_device(self):
        page=self.open_page(width=320,locale='en-US')
        expect(page.locator('html')).to_have_attribute('lang','pl')
        selector=page.locator('[data-language-select]')
        page.locator('#email').fill('jan@cityreport.local')
        page.locator('#password').fill('CityReport123!')
        selector.select_option('uk')
        expect(page.locator('html')).to_have_attribute('lang','uk')
        expect(page.locator('#email')).to_have_value('jan@cityreport.local')
        expect(page.locator('#password')).to_have_value('CityReport123!')
        selector.select_option('en')
        expect(page.locator('html')).to_have_attribute('lang','en')
        page.locator('#login-submit').click()
        expect(page.locator('body')).to_have_attribute('data-locale','en')
        expect(page.locator('[data-language-select]')).to_have_value('en')
        self.assertEqual(page.request.get(self.base+'/api/session').json()['user']['locale'],'en')
        expect(page.locator('.report-card').first).to_contain_text('New')
        page.reload();expect(page.locator('body')).to_have_attribute('data-locale','en')
        toggle=page.locator('#navigation-toggle')
        if toggle.is_visible() and toggle.get_attribute('aria-expanded')!='true':toggle.click()
        page.locator('#logout').click();expect(page.locator('#login-form')).to_be_visible()
        expect(page.locator('html')).to_have_attribute('lang','en')
        other=self.open_page(width=390,locale='pl-PL')
        expect(other.locator('html')).to_have_attribute('lang','pl')
        other.locator('#email').fill('jan@cityreport.local');other.locator('#password').fill('CityReport123!')
        other.locator('#login-submit').click()
        expect(other.locator('body')).to_have_attribute('data-locale','en')
        self.assertLessEqual(other.evaluate('document.documentElement.scrollWidth'),390)

    def test_language_save_error_is_visible_and_retry_does_not_change_report_content(self):
        page=self.login(role='resident',width=320,route='#/reports/1')
        original=page.locator('#detail-description').inner_text()
        pattern='**/api/preferences/language'
        page.route(pattern,lambda route:route.fulfill(status=503,content_type='application/json',body='{}'))
        page.locator('[data-language-select]').select_option('uk')
        expect(page.locator('[data-language-error]')).to_be_visible()
        expect(page.locator('[data-language-select]')).to_have_value('pl')
        expect(page.locator('html')).to_have_attribute('lang','pl')
        expect(page.locator('#detail-description')).to_have_text(original)
        page.unroute(pattern)
        page.locator('[data-language-select]').select_option('uk')
        expect(page.locator('body')).to_have_attribute('data-locale','uk')
        expect(page.locator('#detail-status-value')).to_have_text('У роботі')
        expect(page.locator('#detail-description')).to_have_text(original)
        expect(page.locator('[data-language-error]')).to_be_hidden()
        self.assertEqual(page.request.get(self.base+'/api/session').json()['user']['role'],'Mieszkaniec')

    def test_runtime_language_change_preserves_unsent_report_draft_and_localizes_dates(self):
        page=self.login(role='resident',width=390)
        before=app.rows('SELECT id,title,description,user_id FROM reports ORDER BY id')
        page.locator('#my-report-button').click()
        title=page.locator('#modal [name=title]');description=page.locator('#modal [name=description]')
        title.fill('Original <b>title</b>');description.fill('Nie zmieniaj mojej treści. Preserve my draft.')
        page.evaluate("CityReportI18n.setLanguage('en')")
        expect(page.locator('body')).to_have_attribute('data-locale','en')
        expect(page.locator('#modal')).to_be_visible()
        expect(title).to_have_value('Original <b>title</b>')
        expect(description).to_have_value('Nie zmieniaj mojej treści. Preserve my draft.')
        page.locator('#modal .close').click()
        expected=page.evaluate("CityReportI18n.date(new Date(),{day:'numeric',month:'long',year:'numeric'})")
        expect(page.locator('#workspace-date')).to_have_text(expected)
        self.assertEqual(app.rows('SELECT id,title,description,user_id FROM reports ORDER BY id'),before)

    def test_resident_and_auth_locale_matrix(self):
        for code in ('pl','en','uk'):
            for width in (320,390,768,1440):
                with self.subTest(locale=code,width=width):
                    page=self.open_page(width=width)
                    page.locator('[data-language-select]').select_option(code)
                    expect(page.locator('html')).to_have_attribute('lang',code)
                    page.locator('#auth-switch').click()
                    page.locator('#register-name').fill('Synthetic draft')
                    page.locator('#register-password').fill('KeepDraft123!')
                    page.locator('#toggle-register-password').click()
                    other='en' if code!='en' else 'uk'
                    page.locator('[data-language-select]').select_option(other)
                    expect(page.locator('html')).to_have_attribute('lang',other)
                    expect(page.locator('#register-password')).to_have_value('KeepDraft123!')
                    expect(page.locator('#register-password')).to_have_attribute('type','text')
                    expect(page.locator('#register-name')).to_have_value('Synthetic draft')
                    page.locator('[data-language-select]').select_option(code)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                    if width==390:
                        page.locator('#register-email').fill('matrix-'+code+'@example.invalid')
                        page.locator('#register-confirm').fill('KeepDraft123!')
                        page.locator('#register-submit').click()
                        expect(page.locator('#registration-feedback')).to_be_visible()
                        expect(page.locator('#registration-feedback')).to_have_text(page.evaluate("CityReportI18n.t('resident.registration_confirmation')"))
                    else:
                        page.locator('#auth-switch').click()
                    page.locator('#email').fill('jan@cityreport.local')
                    page.locator('#password').fill('CityReport123!')
                    page.locator('#login-submit').click()
                    expect(page.locator('body')).to_have_attribute('data-view','home')
                    page.locator('[data-language-select]').select_option(code)
                    expect(page.locator('body')).to_have_attribute('data-locale',code)
                    expect(page.locator('#resident-dashboard-feedback')).to_be_empty()
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                    page.evaluate("location.hash='/my-reports'")
                    expect(page.locator('#resident-report-results .report-card').first).to_be_visible()
                    expected=page.evaluate("CityReportI18n.t('resident.my_reports')")
                    expect(page.locator('#title')).to_have_text(expected)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                    page.evaluate("location.hash='/reports/1/history'")
                    expect(page.locator('#detail-body')).to_be_visible()
                    original=app.rows('SELECT description FROM reports WHERE id=1')[0]['description']
                    expect(page.locator('#detail-description')).to_have_text(original)
                    expect(page.locator('#report-history-list li').first).to_be_visible()
                    self.assertTrue(page.evaluate('''() => {
                        const edge=document.querySelector('.detail-copy').getBoundingClientRect().right;
                        return [...document.querySelectorAll('#report-message-form textarea,.attachment-controls p,.attachment-controls button')]
                            .filter(e=>e.getClientRects().length).every(e=>e.getBoundingClientRect().right<=edge+1);
                    }'''),'Translated reply controls must fit inside the detail panel')
                    draft='Original message <b>Текст без перекладу</b> '+code+' '+str(width)
                    page.locator('#report-message-body').fill(draft)
                    page.locator('#report-message-send').click()
                    expect(page.locator('.report-history-body').last).to_have_text(draft)
                    self.assertEqual(page.locator('.report-history-body').last.locator('b').count(),0)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                    page.evaluate("location.hash='/home'")
                    page.locator('#my-report-button').click()
                    expect(page.locator('#modal-title')).to_have_text(page.evaluate("CityReportI18n.t('resident.report_a_city_problem')"))
                    page.locator('#modal [name=title]').fill('Original report '+code+' '+str(width))
                    page.locator('#description').fill('Незмінний опис. Original description.')
                    page.locator('#location-address').fill('Synthetic place')
                    page.locator('#location-search').click()
                    expect(page.locator('#location-address')).to_have_value('Test location')
                    if width==390:
                        page.locator('#photo').set_input_files({'name':'fixture.png','mimeType':'image/png','buffer':image_fixture()})
                        expect(page.locator('[name=photo_data]')).to_have_value(re.compile('.+'))
                        self.vision_error=True
                        page.locator('#describe').click()
                        expect(page.locator('#photo-ai-feedback')).to_have_text(page.evaluate("CityReportI18n.t('photo.unavailable')"))
                        expect(page.locator('#description')).to_have_value('Незмінний опис. Original description.')
                        self.vision_error=False
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                    page.locator('#modal .submit').click()
                    expect(page.locator('#detail-description')).to_have_text('Незмінний опис. Original description.')
                    self.assertEqual(page.request.get(self.base+'/api/session').json()['user']['locale'],code)
                    mismatches=page.evaluate('''() => [...document.querySelectorAll('[data-i18n]')].filter(e=>e.getClientRects().length && e.textContent!==CityReportI18n.t(e.dataset.i18n,JSON.parse(e.dataset.i18nParams||'{}'))).map(e=>e.dataset.i18n)''')
                    self.assertEqual(mismatches,[])
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)

    def test_administrator_locale_matrix_routes_editors_city_and_ai(self):
        original=app.rows('SELECT id,title,description,address FROM reports ORDER BY id')
        with closing(app.db()) as connection,connection:
            app.log_event(connection,'UPDATE','report',1,'Original audit <b>body</b>')
        case_id=None
        for code in ('pl','en','uk'):
            for width in (320,390,768,1440):
                with self.subTest(locale=code,width=width):
                    page=self.login(width=width)
                    page.locator('[data-language-select]').select_option(code)
                    expect(page.locator('body')).to_have_attribute('data-locale',code)
                    if case_id is None:
                        response=page.request.post(self.base+'/api/city/cases',data={'report_id':1,'department':'roads',
                            'subject':'Original city subject','body':'Original city <b>message</b>'})
                        self.assertEqual(response.status,201);case_id=response.json()['id']
                    for route,name in [('/admin','admin'),('/admin/reports','admin-reports'),('/admin/map','admin-map'),
                                       ('/admin/audit','admin-audit'),('/city/'+str(case_id),'city'),('/ai','ai')]:
                        page.evaluate('(route)=>{location.hash=route;}',route)
                        expect(page.locator('body')).to_have_attribute('data-view',name)
                        if name=='admin-map':expect(page.locator('#admin-map .leaflet-marker-icon').first).to_be_visible()
                        if name=='admin-reports' and code=='en':
                            page.locator('#admin-sort').select_option('category_name-asc')
                            self.assertEqual(page.locator('#admin-table tbody td:nth-child(2)').all_text_contents(),['Lighting','Road'])
                        if name=='admin-audit':
                            expect(page.locator('#audit-list')).to_contain_text('Original audit <b>body</b>')
                            self.assertEqual(page.locator('#audit-list b').filter(has_text='body').count(),0)
                        if name=='city':
                            expect(page.locator('#city-case-title')).to_have_text('Original city subject')
                            expect(page.locator('#city-messages')).to_contain_text('Original city <b>message</b>')
                            expected=page.evaluate("CityReportI18n.t('department.roads')")
                            expect(page.locator('#city-case-department option:checked')).to_have_text(expected)
                        if width==390:
                            page.reload();expect(page.locator('body')).to_have_attribute('data-view',name)
                            expect(page.locator('body')).to_have_attribute('data-locale',code)
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width,(code,width,name))
                        self.assertEqual(page.evaluate('''() => [...document.querySelectorAll('[data-i18n]')]
                            .filter(e=>e.getClientRects().length && e.textContent!==CityReportI18n.t(e.dataset.i18n,JSON.parse(e.dataset.i18nParams||'{}')))
                            .map(e=>e.dataset.i18n)'''),[])
                    page.locator('[data-chat-mode="map"]').click()
                    expect(page.locator('.chat-map-card')).to_be_visible()
                    expect(page.locator('.chat-map-card .map-report-list li')).to_have_count(2)
                    if width==390:
                        page.evaluate("location.hash='/admin/reports'")
                        editor=page.locator('#admin-table select.status').first
                        expect(editor).to_be_visible()
                        next_status='W toku' if editor.input_value()=='Rozwiązane' else 'Rozwiązane'
                        editor.select_option(next_status)
                        expect(page.locator('#admin-table select.status').first).to_have_value(next_status)
                        page.evaluate("location.hash='/reports/2'")
                        expect(page.locator('#detail-body')).to_be_visible()
                        page.locator('#detail-city-link').click()
                        expect(page.locator('#city-compose-dialog')).to_be_visible()
                        page.locator('#city-compose-subject').fill('Original unsent subject')
                        page.locator('#city-compose-body').fill('Original unsent city body')
                        other='uk' if code!='uk' else 'en'
                        page.evaluate('(code)=>CityReportI18n.setLanguage(code)',other)
                        expect(page.locator('body')).to_have_attribute('data-locale',other)
                        expect(page.locator('#city-compose-dialog')).to_be_visible()
                        expect(page.locator('#city-compose-subject')).to_have_value('Original unsent subject')
                        expect(page.locator('#city-compose-body')).to_have_value('Original unsent city body')
                        page.locator('#city-compose-close').click()
                        page.locator('[data-language-select]').select_option(code)
                        expect(page.locator('body')).to_have_attribute('data-locale',code)
                        page.go_back();page.go_forward()
                        expect(page.locator('body')).to_have_attribute('data-view','detail')
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
        self.assertEqual(app.rows('SELECT id,title,description,address FROM reports ORDER BY id'),original)

    def test_priority_review_language_change_preserves_choices_links_and_ai_content(self):
        page=self.login(width=390,route='#/ai')
        proposal={'mode':'prioritize','model':'Synthetic model','summary':'Original AI summary','proposal_token':'synthetic-ui-only-token',
                  'report_count':2,'context_updated_at':app.now(),'reports':[
            {'id':1,'priority':'high','current_priority':'medium','reason':'Original AI reason one','title':'Original title one',
             'category':'Droga','status':'W toku','address':'Original address one','similar_to':[2]},
            {'id':2,'priority':'low','current_priority':'medium','reason':'Original AI reason two','title':'Original title two',
             'category':'Oświetlenie','status':'Nowe','address':'Original address two','similar_to':[1]}]}
        page.route('**/api/ai/chat',lambda route:route.fulfill(status=200,content_type='application/json',body=json.dumps(proposal)))
        page.locator('#chat-input').fill('Synthetic priority request')
        page.locator('#chat-form button').click()
        expect(page.locator('.analysis-report')).to_have_count(2)
        page.locator('.priority-choice').first.uncheck()
        for code in ('uk','en','pl'):
            page.locator('[data-language-select]').select_option(code)
            expect(page.locator('body')).to_have_attribute('data-locale',code)
            expect(page.locator('.priority-choice').first).not_to_be_checked()
            expect(page.locator('.priority-apply')).to_have_text(page.evaluate("CityReportI18n.t('admin.save_selected',{count:1})"))
            expect(page.locator('.analysis-summary')).to_have_text('Original AI summary')
            expect(page.locator('.analysis-reason').first).to_have_text('Original AI reason one')
            expect(page.locator('.analysis-related a')).to_have_count(2)
            expected=page.evaluate("CityReportI18n.t('status.in_progress')")
            expect(page.locator('.analysis-report').first.locator('.analysis-details')).to_contain_text(expected)
            for width in (320,390,768,1440):
                page.set_viewport_size({'width':width,'height':900})
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width,(code,width))
        with closing(app.db()) as connection,connection:
            connection.execute('UPDATE reports SET latitude=50.07,longitude=19.95')
        page.unroute('**/api/ai/chat')
        page.locator('#chat-reset').click()
        page.locator('[data-chat-mode="map"]').click()
        marker=page.locator('.chat-map-card .leaflet-marker-icon')
        expect(marker).to_have_count(1)
        for code in ('en','uk','pl'):
            page.locator('[data-language-select]').select_option(code)
            expect(page.locator('body')).to_have_attribute('data-locale',code)
            label=page.evaluate("CityReportI18n.t('admin.map_group',{count:CityReportI18n.number(2)})")
            expect(marker).to_have_attribute('title',label)
            expect(marker).to_have_attribute('aria-label',label)
            expect(page.locator('.chat-report-map')).to_have_attribute('aria-label',page.evaluate("CityReportI18n.t('admin.report_map_in_conversation')"))

    def navigate(self, page, name):
        toggle = page.locator("#navigation-toggle")
        if toggle.is_visible() and toggle.get_attribute("aria-expanded") != "true":
            toggle.click()
        page.locator('nav[data-role="Administrator"] [data-view="' + name + '"]').click()
        expect(page.locator('body')).to_have_attribute('data-view', name)

    def test_resident_report_route_filters_refresh_history_and_card_accessibility(self):
        for width in (320,390,768,1440):
            with self.subTest(width=width):
                page=self.login(role='resident',width=width,route='#/my-reports?status=new&sort=status')
                expect(page.locator('body')).to_have_attribute('data-view','resident-reports')
                results=page.locator('#resident-report-results')
                expect(results.locator('.report-card')).to_have_count(1)
                self.assertEqual(page.locator('.view:not(.hidden)').count(),1)
                expect(page.locator('#resident-report-filters [name=status]')).to_have_value('new')
                card=results.locator('.report-card').first
                href=card.locator('.report-card-link').get_attribute('href')
                self.activate_card_body(page,card)
                expect(page.locator('body')).to_have_attribute('data-view','detail')
                expect(page.locator('#detail-back')).to_have_attribute('href','#/my-reports?status=new&sort=status')
                page.go_back()
                expect(results.locator('.report-card')).to_have_count(1)
                card.locator('.report-card-link').focus();page.keyboard.press('Enter')
                expect(page.locator('body')).to_have_attribute('data-view','detail')
                page.go_back();expect(results.locator('.report-card')).to_have_count(1)
                page.reload();expect(results.locator('.report-card')).to_have_count(1)
                form=page.locator('#resident-report-filters')
                form.locator('[name=status]').select_option('all')
                expect(results.locator('.report-card')).to_have_count(2)
                page.go_back();expect(form.locator('[name=status]')).to_have_value('new')
                expect(results.locator('.report-card')).to_have_count(1)
                page.go_forward();expect(results.locator('.report-card')).to_have_count(2)
                form.locator('[name=q]').fill('No such report')
                form.locator('[type=submit]').click()
                expect(results.locator('.report-card')).to_have_count(0)
                expect(page.locator('#resident-report-feedback')).to_contain_text('Brak zgłoszeń')
                page.reload();expect(form.locator('[name=q]')).to_have_value('No such report')
                expect(page.locator('#resident-report-feedback')).to_contain_text('Brak zgłoszeń')
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)

    def test_resident_report_loading_retry_and_dashboard_remain_independent(self):
        page=self.login(role='resident',width=390)
        pattern='**/api/reports?*'
        page.route(pattern,lambda route:route.fulfill(status=503,content_type='application/json',body='{}'))
        page.goto(self.base+'/#/my-reports?sort=activity')
        expect(page.locator('body')).to_have_attribute('data-view','resident-reports')
        expect(page.locator('#resident-report-retry')).to_be_visible()
        expect(page.locator('#resident-report-results')).to_have_attribute('aria-busy','false')
        page.unroute(pattern);page.locator('#resident-report-retry').click()
        expect(page.locator('#resident-report-results .report-card')).to_have_count(2)
        expect(page.locator('#resident-report-retry')).to_be_hidden()
        self.assertIn('sort=activity',page.evaluate('location.hash'))
        page.goto(self.base+'/#/home')
        expect(page.locator('body')).to_have_attribute('data-view','home')
        expect(page.locator('#recent .report-card')).to_have_count(2)
        self.assertEqual(page.locator('.view:not(.hidden)').count(),1)

    def test_rejection_requires_reason_and_is_visible_as_literal_resident_history(self):
        for width in (320,768,1440):
            with self.subTest(width=width):
                admin=self.login(width=width,route='#/reports/1')
                editor=admin.locator('#detail-status-value select')
                # Reset between viewports with the same authorized editor.
                if editor.input_value()!='W toku':editor.select_option('W toku')
                expect(editor).to_have_value('W toku')
                editor.select_option('Odrzucone')
                expect(admin.locator('#modal')).to_be_visible()
                admin.locator('#rejection-save').click()
                expect(admin.locator('#modal')).to_be_visible()
                self.assertEqual(app.rows('SELECT status_code FROM reports WHERE id=1')[0]['status_code'],'in_progress')
                reason='<b>Outside city remit</b> — contact the owner.'
                admin.locator('#rejection-reason').fill(reason)
                admin.locator('#rejection-save').click()
                expect(admin.locator('#modal')).not_to_be_visible()
                expect(editor).to_have_value('Odrzucone')
                resident=self.login(role='resident',width=width,route='#/reports/1')
                expect(resident.locator('#detail-status-value')).to_have_text('Odrzucone')
                history=resident.locator('#report-history-list')
                expect(history.locator('.report-history-body').last).to_have_text(reason)
                expect(history.locator('.report-history-body b')).to_have_count(0)
                resident.goto(self.base+'/#/my-reports?status=rejected')
                expect(resident.locator('#resident-report-results .report-card')).to_have_count(1)
                expect(resident.locator('#resident-report-results .badge')).to_have_text('Odrzucone')
                self.assertLessEqual(resident.evaluate('document.documentElement.scrollWidth'),width)

    def test_administrator_composer_preserves_drafts_retries_lost_responses_and_changes_status(self):
        for width in (320,390,1440):
            with self.subTest(width=width):
                page=self.login(width=width,route='#/reports/1')
                form=page.locator('#report-message-form');body=form.locator('[name=body]')
                body.fill('Draft kept while navigating')
                self.navigate(page,'admin-map')
                page.evaluate("location.hash='/reports/1'")
                expect(body).to_have_value('Draft kept while navigating')
                before=len(app.rows("SELECT id FROM report_events WHERE event_type='message'"))
                status_before=app.rows('SELECT status FROM reports WHERE id=1')
                pattern='**/api/reports/1/messages'
                def lost_response(route):
                    result=route.fetch()
                    self.assertEqual(result.status,201)
                    route.fulfill(status=503,content_type='application/json',body='{}')
                page.route(pattern,lost_response)
                form.locator('[name=type]').select_option('information_request')
                message='<b>Please provide more details</b> '+str(width)
                body.fill(message);form.locator('[type=submit]').click()
                expect(page.locator('#report-message-feedback')).to_contain_text('Nie udało')
                expect(body).to_have_value(message)
                self.assertEqual(len(app.rows("SELECT id FROM report_events WHERE event_type='message'")),before+1)
                page.unroute(pattern);form.locator('[type=submit]').click()
                expect(page.locator('#report-message-feedback')).to_have_text('Wiadomość wysłana.')
                expect(body).to_have_value('')
                self.assertEqual(len(app.rows("SELECT id FROM report_events WHERE event_type='message'")),before+1)
                self.assertEqual(app.rows('SELECT status FROM reports WHERE id=1'),status_before)
                history=page.locator('#report-history-list [data-event-type=message]')
                expect(history.last.locator('.report-history-body')).to_have_text(message)
                expect(history.last.locator('.report-history-body b')).to_have_count(0)
                expect(history.last.locator('strong')).to_have_text('Prośba o dodatkowe informacje')
                form.locator('[name=type]').select_option('work_completed')
                body.fill('Work completed '+str(width));form.locator('[name=status]').select_option('resolved')
                form.locator('[type=submit]').click()
                expect(page.locator('#report-message-feedback')).to_have_text('Wiadomość wysłana.')
                expect(page.locator('#detail-status-value select')).to_have_value('Rozwiązane')
                body.fill('Rejection explanation '+str(width));form.locator('[name=status]').select_option('rejected')
                form.locator('[name=reason]').fill('Reason '+str(width));form.locator('[type=submit]').click()
                expect(page.locator('#detail-status-value select')).to_have_value('Odrzucone')
                expect(page.locator('#report-history-list .report-history-body').last).to_have_text('Reason '+str(width))
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)

    def test_resident_composer_replies_in_report_and_preserves_filters_draft_and_retry_uuid(self):
        for width in (320,768,1440):
            with self.subTest(width=width):
                admin=self.login(width=width,route='#/reports/1')
                admin.locator('#report-message-type').select_option('information_request')
                admin.locator('#report-message-body').fill('Please provide more details '+str(width))
                admin.locator('#report-message-send').click()
                expect(admin.locator('#report-message-feedback')).to_have_text('Wiadomość wysłana.')
                resident=self.login(role='resident',width=width,route='#/my-reports?status=in_progress&sort=activity')
                cards=resident.locator('#resident-report-results .report-card');expect(cards).to_have_count(1)
                self.activate_card_body(resident,cards.first)
                form=resident.locator('#report-message-form');body=form.locator('[name=body]')
                expect(form.locator('[name=status],[name=type],[name=reason]')).to_have_count(0)
                expect(resident.locator('#detail-back')).to_have_attribute('href','#/my-reports?status=in_progress&sort=activity')
                original=app.rows('SELECT status,status_version FROM reports WHERE id=1')
                pattern='**/api/reports/1/messages'
                def lost_response(route):
                    result=route.fetch();self.assertEqual(result.status,201)
                    route.fulfill(status=503,content_type='application/json',body='{}')
                resident.route(pattern,lost_response)
                text='<b>Resident evidence details</b> '+str(width);body.fill(text)
                resident.locator('#report-message-send').click()
                expect(resident.locator('#report-message-feedback')).to_contain_text('Nie udało')
                expect(body).to_have_value(text)
                before=len(app.rows("SELECT id FROM report_events WHERE actor_role='resident'"))
                resident.go_back();expect(cards).to_have_count(1)
                resident.go_forward();expect(body).to_have_value(text)
                resident.unroute(pattern);resident.locator('#report-message-send').click()
                expect(resident.locator('#report-message-feedback')).to_have_text('Wiadomość wysłana.')
                expect(body).to_have_value('')
                self.assertEqual(len(app.rows("SELECT id FROM report_events WHERE actor_role='resident'")),before)
                self.assertEqual(app.rows('SELECT status,status_version FROM reports WHERE id=1'),original)
                resident.reload()
                history=resident.locator('#report-history-list [data-event-type=message]')
                expect(history.last.locator('.report-history-body')).to_have_text(text)
                expect(history.last.locator('.report-history-actor')).to_contain_text('Mieszkaniec')
                expect(history.last.locator('.report-history-body b')).to_have_count(0)
                admin.reload()
                expect(admin.locator('#report-history-list .report-history-body').last).to_have_text(text)
                self.assertLessEqual(resident.evaluate('document.documentElement.scrollWidth'),width)

    def assert_section(self, page, name):
        expect(page.locator('#view-'+name)).to_be_visible()
        self.assertEqual(page.locator(".view:not(.hidden)").count(), 1)
        self.assertTrue(page.locator("#view-" + name).is_visible())
        expect(page).to_have_title({
            "admin":"Pulpit", "admin-reports":"Zgłoszenia",
            "admin-map":"Mapa miasta", "admin-audit":"Dziennik operacji",
        }[name] + " — CityReport")
        for other in ("admin", "admin-reports", "admin-map", "admin-audit"):
            self.assertEqual(page.locator("#view-" + other).is_visible(), other == name)
        self.assertEqual(page.locator('nav [aria-current="page"]').get_attribute("data-view"), name)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), page.viewport_size["width"])
        directory = os.getenv("CITYREPORT_SCREENSHOT_DIR")
        key = (name, page.viewport_size["width"])
        if directory and key not in self.screenshots:
            path = Path(directory)
            path.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(path / (name + "-" + str(key[1]) + ".png")), full_page=True)
            self.screenshots.add(key)

    def test_admin_views_history_refresh_and_map_layout(self):
        for width in (320, 390, 1440):
            with self.subTest(width=width):
                page = self.login(width=width)
                for name, route in (("admin","/admin"), ("admin-reports","/admin/reports"),
                                    ("admin-map","/admin/map"), ("admin-audit","/admin/audit")):
                    self.navigate(page, name)
                    self.assert_section(page, name)
                    self.assertEqual(page.evaluate("location.hash"), "#" + route)
                    page.reload()
                    expect(page.locator('body')).to_have_attribute('data-view', name)
                    self.assert_section(page, name)
                page.go_back()
                expect(page.locator('body')).to_have_attribute('data-view', 'admin-map')
                self.assert_section(page, "admin-map")
                self.assertGreater(page.locator("#admin-map").bounding_box()["width"], 200)
                page.go_back()
                expect(page.locator('body')).to_have_attribute('data-view', 'admin-reports')
                self.assert_section(page, "admin-reports")
                page.go_forward()
                expect(page.locator('body')).to_have_attribute('data-view', 'admin-map')
                self.assert_section(page, "admin-map")
                self.navigate(page, "admin")
                page.locator('#view-admin [data-view="admin-reports"]').click()
                expect(page.locator('body')).to_have_attribute('data-view', 'admin-reports')
                self.assert_section(page, "admin-reports")

    def test_mixed_attachments_in_resident_and_administrator_messages(self):
        with patch.dict(os.environ,{'CITYREPORT_ATTACHMENT_MIN_FREE_BYTES':'1'}):
            sent=0
            for width in (320,390,768,1440):
                for role in ('resident','admin'):
                    with self.subTest(width=width,role=role):
                        page=self.login(role=role,width=width,route='#/reports/1')
                        body=page.locator('#report-message-body');body.fill('Mixed evidence fixture')
                        page.locator('#report-evidence-controls input[type=file]').set_input_files([
                            {'name':'fixture.png','mimeType':'image/png','buffer':image_fixture()},
                            {'name':'fixture.txt','mimeType':'text/plain','buffer':b'Private test evidence'}])
                        page.locator('#report-message-send').click()
                        expect(page.locator('#report-message-feedback')).to_contain_text(re.compile('zapis|sent|wysł',re.I))
                        expect(body).to_have_value('')
                        downloads=page.locator('.attachment-download a')
                        sent+=2
                        expect(downloads).to_have_count(sent)
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)

    def test_attachment_preview_remove_cancel_and_retry_release_resources(self):
        with patch.dict(os.environ,{'CITYREPORT_ATTACHMENT_MIN_FREE_BYTES':'1'}):
            page=self.login(role='resident',width=390,route='#/reports/1')
            page.evaluate("""() => {
                window.revoked=[];const revoke=URL.revokeObjectURL.bind(URL);
                URL.revokeObjectURL=url=>{revoked.push(url);revoke(url);};
                window.originalXHR=XMLHttpRequest;
                window.XMLHttpRequest=class {
                    constructor(){this.upload={};}open(){}setRequestHeader(){}
                    send(){this.upload.onprogress?.({lengthComputable:true,loaded:1,total:10});}
                    abort(){this.onabort?.();}
                };
            }""")
            page.locator('#report-message-body').fill('Keep cancelled evidence')
            page.locator('#report-evidence-controls input[type=file]').set_input_files([
                {'name':'fixture.png','mimeType':'image/png','buffer':image_fixture()},
                {'name':'fixture.txt','mimeType':'text/plain','buffer':b'fixture'}])
            row=page.locator('#report-evidence-controls li').first
            row.get_by_role('button',name='Podgląd',exact=True).click()
            expect(row.locator('img')).to_be_visible()
            row.get_by_role('button',name='Usuń',exact=True).click()
            self.assertGreater(page.evaluate('revoked.length'),0)
            expect(page.locator('#report-evidence-controls li')).to_have_count(1)
            page.locator('#report-message-send').click()
            page.get_by_role('button',name='Anuluj przesyłanie',exact=True).click()
            expect(page.locator('#report-message-feedback')).to_contain_text('anulowane')
            expect(page.locator('#report-message-body')).to_have_value('Keep cancelled evidence')
            page.evaluate('() => {window.XMLHttpRequest=window.originalXHR;}')
            page.locator('#report-message-send').click()
            expect(page.locator('#report-message-body')).to_have_value('')
            expect(page.locator('.attachment-download a')).to_have_count(1)

    def test_attachment_quota_retry_preserves_text_and_selection(self):
        with patch.dict(os.environ,{'CITYREPORT_ATTACHMENT_MIN_FREE_BYTES':'1'}):
            page=self.login(role='resident',width=390,route='#/reports/1')
            attempts=[]
            def upload(route):
                attempts.append(1)
                if len(attempts)==1:route.fulfill(status=507,content_type='application/json',body='{}')
                else:route.continue_()
            page.route('**/api/reports/1/attachments',upload)
            page.locator('#report-message-body').fill('Keep this draft')
            page.locator('#report-evidence-controls input[type=file]').set_input_files({'name':'fixture.txt','mimeType':'text/plain','buffer':b'fixture'})
            page.locator('#report-message-send').click()
            expect(page.locator('#report-message-feedback')).to_contain_text('Brak miejsca')
            expect(page.locator('#report-message-body')).to_have_value('Keep this draft')
            expect(page.locator('#report-evidence-controls li')).to_have_count(1)
            page.locator('#report-message-send').click()
            expect(page.locator('#report-message-body')).to_have_value('')
            self.assertEqual(len(attempts),2)

    def test_hidden_history_keeps_messages_unread_until_visible(self):
        with closing(app.db()) as connection,connection:
            administrator=dict(connection.execute('SELECT * FROM users WHERE id=1').fetchone())
            database.add_report_message(connection,1,administrator,{'body':'Hidden receipt fixture','request_id':str(uuid.uuid4())})
        page=self.login(role='resident',width=390)
        page.evaluate("""() => {
            window.fixtureVisibility='hidden';
            Object.defineProperty(document,'visibilityState',{get:()=>window.fixtureVisibility,configurable:true});
        }""")
        page.goto(self.base+'/#/reports/1/history')
        expect(page.locator('.report-history-body')).to_have_text('Hidden receipt fixture')
        # A browser frame/IO delivery has completed, but visibility still denies acknowledgement.
        page.evaluate('() => new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
        reports=page.request.get(self.base+'/api/reports').json()['reports']
        self.assertEqual(next(report['unread_count'] for report in reports if report['id']==1),1)
        with page.expect_response(lambda response:'/api/reports/1/read' in response.url):
            page.evaluate("() => {window.fixtureVisibility='visible';document.dispatchEvent(new Event('visibilitychange'));}")
        reports=page.request.get(self.base+'/api/reports').json()['reports']
        self.assertEqual(next(report['unread_count'] for report in reports if report['id']==1),0)

    def test_resident_dashboard_links_and_visible_read_receipts(self):
        with closing(app.db()) as connection,connection:
            administrator=dict(connection.execute('SELECT * FROM users WHERE id=1').fetchone())
            for index in range(2):
                database.add_report_message(connection,1,administrator,{'body':'Unread fixture '+str(index),'request_id':str(uuid.uuid4())})
        for width in (320,390,768,1440):
            with self.subTest(width=width):
                page=self.login(role='resident',width=width)
                expect(page.locator('#stats a')).to_have_count(5)
                for code in ('total','new','in_progress','resolved','rejected'):
                    href='#/my-reports'+('' if code=='total' else '?status='+code)
                    page.locator('#stats a[href="'+href+'"]').click()
                    expect(page.locator('body')).to_have_attribute('data-view','resident-reports')
                    page.go_back()
                    expect(page.locator('body')).to_have_attribute('data-view','home')
                    expect(page.locator('#stats a')).to_have_count(5)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
        page=self.login(role='resident',width=390,route='#/my-reports')
        expect(page.locator('.report-unread:not([hidden])')).to_have_count(1)
        reports=page.request.get(self.base+'/api/reports').json()['reports']
        self.assertEqual(next(report['unread_count'] for report in reports if report['id']==1),2)
        with page.expect_response(lambda response:'/api/reports/1/read' in response.url):
            page.locator('.report-history-link[href="#/reports/1/history"]').click()
        expect(page.locator('#report-history-list')).to_be_visible()
        unread=page.request.get(self.base+'/api/reports').json()['reports']
        self.assertEqual(next(report['unread_count'] for report in unread if report['id']==1),0)

    def test_unread_badge_filter_poll_pause_and_logout(self):
        def message():
            with closing(app.db()) as connection,connection:
                admin=dict(connection.execute('SELECT * FROM users WHERE id=1').fetchone())
                database.add_report_message(connection,1,admin,{'body':'Polling fixture','request_id':str(uuid.uuid4())})
        message();message()
        page=self.open_page(width=390,route='#/my-reports?unread=1');page.clock.install()
        # The isolated Chromium container has no external network interface.
        page.add_init_script("Object.defineProperty(navigator,'onLine',{get:()=>window.fixtureOnline!==false,configurable:true})")
        requests=[];page.on('request',lambda request:requests.append(request.url) if '/api/resident/unread' in request.url else None)
        page.locator('#email').fill('jan@cityreport.local');page.locator('#password').fill('CityReport123!');page.locator('#login-submit').click()
        expect(page.locator('#resident-unread-badge')).to_have_text('2')
        expect(page.locator('#resident-report-results .report-card')).to_have_count(1)
        expect(page.locator('[name=unread]')).to_be_checked()
        message()
        with page.expect_response(lambda response:'/api/resident/unread' in response.url):page.clock.fast_forward(60001)
        expect(page.locator('#resident-unread-badge')).to_have_text('3')
        expect(page.locator('.report-unread')).to_contain_text('3')
        page.reload();expect(page.locator('[name=unread]')).to_be_checked()
        expect(page.locator('#resident-unread-badge')).to_have_text('3')
        page.evaluate("() => {Object.defineProperty(document,'visibilityState',{get:()=>window.fixtureVisible,configurable:true});window.fixtureVisible='hidden';document.dispatchEvent(new Event('visibilitychange'));}")
        before=len(requests);page.clock.fast_forward(180000);self.assertEqual(len(requests),before)
        with page.expect_response(lambda response:'/api/resident/unread' in response.url):
            page.evaluate("() => {window.fixtureVisible='visible';document.dispatchEvent(new Event('visibilitychange'));}")
            page.clock.run_for(1)
        page.evaluate("() => {window.fixtureOnline=false;window.dispatchEvent(new Event('offline'));}")
        before=len(requests);page.clock.fast_forward(180000);self.assertEqual(len(requests),before)
        with page.expect_response(lambda response:'/api/resident/unread' in response.url):
            page.evaluate("() => {window.fixtureOnline=true;window.dispatchEvent(new Event('online'));}")
            page.clock.run_for(1)
        page.route('**/api/resident/unread',lambda route:route.fulfill(status=503,content_type='application/json',body='{}'))
        with page.expect_response(lambda response:'/api/resident/unread' in response.url):page.clock.fast_forward(60001)
        before=len(requests);page.clock.fast_forward(60000);self.assertEqual(len(requests),before)
        with page.expect_response(lambda response:'/api/resident/unread' in response.url):page.clock.fast_forward(60001)
        page.evaluate("() => document.querySelector('#logout').click()")
        page.wait_for_url('**/login')
        before=len(requests);page.clock.fast_forward(300000);self.assertEqual(len(requests),before)

    def test_camera_capture_confirm_retake_cleanup_and_gemini(self):
        page=self.login(role='resident',width=390)
        page.evaluate("""() => {
            window.stoppedTracks=0;window.cameraRequests=[];
            navigator.mediaDevices.getUserMedia=async constraints=>{
                cameraRequests.push(constraints);const canvas=document.createElement('canvas');canvas.width=80;canvas.height=60;
                canvas.getContext('2d').fillRect(0,0,80,60);const stream=canvas.captureStream(10);
                stream.getTracks().forEach(track=>{const stop=track.stop.bind(track);track.stop=()=>{stoppedTracks++;stop();};});
                return stream;
            };
        }""")
        page.locator('#my-report-button').click()
        page.locator('.capture-actions').get_by_role('button',name='Zrób zdjęcie',exact=True).click()
        dialog=page.locator('.photo-capture')
        expect(dialog.locator('video')).to_be_visible()
        expect(dialog.get_by_role('button',name='Zrób zdjęcie',exact=True)).to_be_enabled()
        dialog.get_by_role('button',name='Zrób zdjęcie',exact=True).click()
        expect(dialog.locator('img')).to_be_visible()
        self.assertGreaterEqual(page.evaluate('stoppedTracks'),1)
        dialog.get_by_role('button',name='Zrób ponownie',exact=True).click()
        expect(dialog.get_by_role('button',name='Zrób zdjęcie',exact=True)).to_be_enabled()
        dialog.get_by_role('button',name='Zrób zdjęcie',exact=True).click()
        dialog.get_by_role('button',name='Użyj zdjęcia',exact=True).click()
        expect(dialog).to_have_count(0)
        expect(page.locator('#photo-preview')).to_be_visible()
        expect(page.locator('[name=photo_data]')).to_have_value(re.compile('data:image/jpeg;base64,.+'))
        page.locator('#describe').click()
        expect(page.locator('#description')).not_to_have_value('')
        self.assertTrue(self.images)
        self.assertTrue(page.evaluate("cameraRequests.every(value=>value.audio===false&&value.video.facingMode.ideal==='environment')"))
        self.assertGreaterEqual(page.evaluate('stoppedTracks'),2)
        description=page.locator('#description').input_value()
        page.locator('.capture-actions').get_by_role('button',name='Usuń zdjęcie',exact=True).click()
        expect(page.locator('[name=photo_data]')).to_have_value('')
        expect(page.locator('#photo-preview')).to_be_hidden()
        expect(page.locator('#description')).to_have_value(description)

    def test_camera_denial_gallery_fallback_and_navigation_cleanup(self):
        page=self.login(role='resident',width=390,route='#/reports/1')
        page.evaluate("() => {navigator.mediaDevices.getUserMedia=async()=>{throw new DOMException('Denied','NotAllowedError')};}")
        page.locator('#report-evidence-controls').get_by_role('button',name='Zrób zdjęcie',exact=True).click()
        dialog=page.locator('.photo-capture');expect(dialog).to_contain_text('Aparat niedostępny')
        from PIL import Image
        oriented=io.BytesIO()
        with Image.new('RGB',(80,40)) as fixture:
            exif=fixture.getexif();exif[274]=6;fixture.save(oriented,format='JPEG',exif=exif)
        dialog.locator('input[type=file]').set_input_files({'name':'gallery.jpg','mimeType':'image/jpeg','buffer':oriented.getvalue()})
        dialog.get_by_role('button',name='Użyj zdjęcia',exact=True).click()
        expect(dialog).to_have_count(0);expect(page.locator('#report-evidence-controls li')).to_have_count(1)
        row=page.locator('#report-evidence-controls li')
        row.get_by_role('button',name='Podgląd',exact=True).click()
        expect(row.locator('img')).to_be_visible()
        dimensions=row.locator('img').evaluate('image => [image.naturalWidth,image.naturalHeight]')
        self.assertEqual(dimensions,[40,80])
        page.evaluate("""() => {window.releaseCamera=null;window.lateStops=0;
            navigator.mediaDevices.getUserMedia=()=>new Promise(resolve=>window.releaseCamera=()=>{
                const canvas=document.createElement('canvas');const stream=canvas.captureStream();
                stream.getTracks().forEach(track=>{const stop=track.stop.bind(track);track.stop=()=>{lateStops++;stop();};});resolve(stream);
            });} """)
        page.locator('#report-evidence-controls').get_by_role('button',name='Zrób zdjęcie',exact=True).click()
        page.goto(self.base+'/#/home')
        expect(page.locator('.photo-capture')).to_have_count(0)
        page.evaluate('() => {releaseCamera();}')
        expect(page.locator('body')).to_have_attribute('data-view','home')
        self.assertGreater(page.evaluate('lateStops'),0)

    def test_login_preserves_administrator_deep_link(self):
        page = self.login(route="#/admin/audit")
        self.assert_section(page, "admin-audit")

    def test_report_history_is_scoped_paginated_and_renders_messages_as_text(self):
        literal = '<img src=x onerror=alert(1)> & resident message'
        with closing(app.db()) as connection, connection:
            user = dict(connection.execute('SELECT * FROM users WHERE id=2').fetchone())
            for index in range(52):
                database.add_report_message(connection,1,user,{'body':literal if index==0 else f'History fixture {index}',
                    'request_id':str(uuid.uuid4())})
        for width in (320,390,768,1440):
            with self.subTest(width=width):
                page = self.login(role='resident',width=width,route='#/reports/1')
                events = page.locator('#report-history-list .report-history-event')
                expect(events).to_have_count(50)
                expect(page.locator('.report-history-body').first).to_have_text(literal)
                self.assertEqual(page.locator('#report-history-list img').count(),0)
                expect(page.locator('.report-history-actor').nth(1)).to_contain_text('Mieszkaniec')
                page.locator('#report-history-more').click()
                expect(events).to_have_count(53)
                expect(page.locator('#report-history-more')).to_be_hidden()
                ids = events.evaluate_all('items => items.map(item => item.dataset.eventId)')
                self.assertEqual(len(ids),len(set(ids)))
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                page.reload()
                expect(events).to_have_count(50)
                # Another resident cannot discover this report's history.
                with closing(app.db()) as connection, connection:
                    connection.execute('UPDATE reports SET user_id=1 WHERE id=2')
                self.assertEqual(page.request.get(self.base+'/api/reports/2/history').status,404)

    def test_history_loading_failure_retry_and_empty_states_keep_report_details(self):
        page = self.login(role='resident',width=390)
        pending = []
        pattern = '**/api/reports/1/history?*'
        page.route(pattern,lambda route:pending.append(route))
        with page.expect_request(lambda request:'/api/reports/1/history?' in request.url):
            page.goto(self.base+'/#/reports/1')
        expect(page.locator('#detail-description')).to_be_visible()
        expect(page.locator('#report-history-feedback')).to_have_text('Wczytywanie historii…')
        self.assertEqual(len(pending),1)
        pending.pop().fulfill(status=500,content_type='application/json',body='{}')
        expect(page.locator('#report-history-feedback')).to_contain_text('Nie udało się wczytać historii')
        expect(page.locator('#detail-description')).to_be_visible()
        page.unroute(pattern)
        page.locator('#report-history-more').click()
        expect(page.locator('#report-history-list .report-history-event')).to_have_count(1)
        page.route(pattern,lambda route:route.fulfill(status=200,content_type='application/json',
            body=json.dumps({'events':[],'next_cursor':None})))
        page.reload()
        expect(page.locator('#report-history-feedback')).to_have_text('Brak wpisów w historii zgłoszenia.')
        expect(page.locator('#report-history-more')).to_be_hidden()

    def test_audit_shows_safe_actor_context_time_and_legacy_on_all_layouts(self):
        name = '<img src=x onerror=alert(1)> Administrator'
        with closing(app.db()) as connection, connection:
            connection.execute('UPDATE users SET name=? WHERE id=1', (name,))
            app.log_event(connection, 'UPDATE', 'report', 1, '<b>Original legacy detail</b>')
            database.write_audit(connection, 'report.status_changed', 1, actor={'id':1},
                context={'report_status':'resolved','previous_report_status':'in_progress'})
        for width in (320,390,1440):
            with self.subTest(width=width):
                page = self.login(width=width, route='#/admin/audit')
                self.assert_section(page, 'admin-audit')
                row = page.locator('.audit-row[data-event-code="report.status_changed"]')
                expect(row.locator('.audit-actor')).to_have_text(name+' (#1)')
                expect(row.locator('.audit-context')).to_contain_text('Status: Rozwiązane')
                self.assertEqual(row.locator('img').count(), 0)
                timestamp = row.locator('time').get_attribute('datetime')
                self.assertTrue(timestamp.endswith('+00:00'))
                expect(row.locator('time')).to_have_attribute('title', timestamp+' (UTC)')
                legacy = page.locator('.audit-row[data-event-code="legacy"]')
                expect(legacy.locator('.audit-actor')).to_have_text('Archiwum — autor nieznany')
                expect(legacy.locator('.audit-content > span').first).to_contain_text('<b>Original legacy detail</b>')
                self.assertEqual(legacy.locator('b').count(), 1)
                expect(page.locator('.audit-row[data-event-code="system.initialized"] .audit-actor')).to_have_text('System')
                row.get_by_role('link', name='Zgłoszenie #1', exact=True).click()
                expect(page.locator('#detail-description')).to_be_visible()
                self.assertEqual(page.evaluate('location.hash'), '#/reports/1')
                page.go_back()
                expect(page.locator('body')).to_have_attribute('data-view', 'admin-audit')
                page.reload()
                self.assert_section(page, 'admin-audit')
        resident = self.login(role='resident', width=390, route='#/admin/audit')
        expect(resident.locator('body')).to_have_attribute('data-view', 'home')
        self.assertEqual(resident.request.get(self.base+'/api/overview').json()['events'], [])
        self.assertEqual(resident.locator('#audit-list .audit-row').count(), 0)

    def test_resident_cannot_open_administrator_views(self):
        page = self.login(role="resident", width=390)
        for route in ("/admin", "/admin/reports", "/admin/map", "/admin/audit", "/city", "/ai"):
            page.goto(self.base + "/#" + route)
            expect(page.locator('body')).to_have_attribute('data-view', 'home')
            self.assertEqual(page.locator(".view:not(.hidden)").count(), 1)
            self.assertEqual(page.evaluate("location.hash"), "#/home")
            self.assertTrue(page.locator('nav[data-role="Administrator"]').is_hidden())
        self.assertEqual(page.request.get(self.base + "/api/ai/status").status, 403)

    def test_report_card_mouse_touch_keyboard_and_independent_button(self):
        for width in (390, 1440):
            with self.subTest(width=width):
                page = self.login(role="resident", width=width)
                card = page.locator("#recent .report-card").first
                href = card.locator(".report-card-link").get_attribute("href")
                self.activate_card_body(page,card)
                page.wait_for_selector("#detail-description")
                self.assertEqual(page.evaluate("location.hash"), href)
                page.go_back()
                expect(page.locator('body')).to_have_attribute('data-view', 'home')
                expect(page.locator('#resident-dashboard-feedback')).to_be_empty()
                card.locator(".report-card-link").focus()
                page.keyboard.press("Enter")
                page.wait_for_selector("#detail-description")
                self.assertEqual(page.evaluate("location.hash"), href)
                page.go_back()
                expect(page.locator('body')).to_have_attribute('data-view', 'home')
                expect(page.locator('#resident-dashboard-feedback')).to_be_empty()
                card.evaluate("""card => {
                    const button = document.createElement('button');
                    button.textContent = 'Independent action';
                    button.onclick = () => window.independentClicks = (window.independentClicks || 0) + 1;
                    card.append(button);
                }""")
                card.get_by_role("button", name="Independent action").click()
                self.assertEqual(page.evaluate("window.independentClicks"), 1)
                self.assertEqual(page.evaluate("location.hash"), "#/home")
                card.get_by_role("button", name="Independent action").focus()
                page.keyboard.press("Enter")
                self.assertEqual(page.evaluate("window.independentClicks"), 2)
                self.assertEqual(page.evaluate("location.hash"), "#/home")

    def activate_card_body(self,page,card):
        page.evaluate('() => document.fonts.ready')
        description=card.locator('p')
        description.scroll_into_view_if_needed()
        point=description.bounding_box()
        bounds=card.bounding_box()
        position={'x':point['x']-bounds['x']+min(10,point['width']/2),
                  'y':point['y']-bounds['y']+point['height']/2}
        if page.viewport_size['width'] < 650:
            card.tap(position=position)
        else:
            card.click(position=position)

    def test_report_card_body_activation_when_initially_below_viewport(self):
        for width in (390,1440):
            with self.subTest(width=width):
                page=self.login(role='resident',width=width)
                page.set_viewport_size({'width':width,'height':300})
                card=page.locator('#recent .report-card').last
                href=card.locator('.report-card-link').get_attribute('href')
                self.assertGreater(card.locator('p').bounding_box()['y'],300)
                self.activate_card_body(page,card)
                expect(page.locator('#detail-description')).to_be_visible()
                self.assertEqual(page.evaluate('location.hash'),href)

    def test_keyboard_link_focus_survives_route_settle(self):
        page=self.login(role='resident',width=1440)
        href=page.locator('#recent .report-card-link').first.get_attribute('href')
        page.goto(self.base+'/'+href)
        expect(page.locator('#detail-description')).to_be_visible()
        # Hold the dashboard refresh until after focus moves to a report link.
        # The response must not detach the keyboard user's activation target.
        pending=[]
        page.route('**/api/resident/dashboard',lambda route:pending.append(route))
        focus=page.evaluate("""() => new Promise(resolve => {
            window.addEventListener('hashchange', () => {
                const link=document.querySelector('#recent .report-card-link');
                link.focus();
                requestAnimationFrame(() => resolve({
                    retained:document.activeElement===link,
                    active:document.activeElement.id || document.activeElement.tagName
                }));
            }, {once:true});
            location.hash='/home';
        })""")
        self.assertTrue(focus['retained'],f"Route callback stole link focus: {focus['active']}")
        page.wait_for_function("document.body.dataset.view==='home'")
        self.assertEqual(len(pending),1)
        response=pending[0].fetch()
        refreshed=response.json()
        refreshed['recent_reports'][0]['title']+=' refreshed'
        pending[0].fulfill(response=response,json=refreshed)
        expect(page.locator('#resident-dashboard-feedback')).to_have_text('')
        expect(page.locator('#recent .report-card-link').first).to_be_focused()
        page.unroute('**/api/resident/dashboard')
        page.keyboard.press('Enter')
        expect(page.locator('#detail-description')).to_be_visible()
        self.assertEqual(page.evaluate('location.hash'),href)

    def test_photo_upload_suggestion_and_submission(self):
        for width in (390, 1440):
            with self.subTest(width=width):
                page = self.login(role="resident", width=width)
                page.locator("#my-report-button").click()
                page.locator('input[name="title"]').fill("Browser photo regression")
                page.locator("#photo").set_input_files({"name":"fixture.png", "mimeType":"image/png",
                                                       "buffer":image_fixture()})
                expect(page.locator('[name=photo_data]')).to_have_value(re.compile('.+'))
                encoded = page.locator('[name="photo_data"]').input_value()
                page.locator("#describe").click()
                expect(page.locator('#description')).to_have_value(re.compile('.+'))
                self.assertEqual(page.locator("#description").input_value(), "Uszkodzona nawierzchnia wymaga naprawy.")
                self.assertEqual(self.images[-1], encoded)
                page.locator("#location-map").click(position={"x":100,"y":100})
                expect(page.locator('#location-address')).to_have_value(re.compile('.+'))
                page.locator("#modal .submit").click()
                page.wait_for_selector("#detail-description")
                self.assertEqual(page.locator("#detail-description").inner_text(), "Uszkodzona nawierzchnia wymaga naprawy.")
                self.assertEqual(page.locator("#detail-image").get_attribute("src"), encoded)
                expect(page.locator('#detail-image')).to_have_js_property('complete', True)
                self.assertGreater(page.locator("#detail-image").evaluate("(image) => image.naturalWidth"), 0)
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)

    def test_report_submission_error_remains_visible(self):
        page = self.login(role="resident", width=390)
        page.locator("#my-report-button").click()
        page.locator('input[name="title"]').fill("Submission error fixture")
        page.locator("#description").fill("Preserve this report draft")
        page.locator("#location-map").click(position={"x":100,"y":100})
        expect(page.locator('#location-address')).to_have_value(re.compile('.+'))
        page.route("**/api/reports", lambda route: route.fulfill(
            status=400, content_type="application/json", body='{"error":"Submission rejected fixture"}'))
        page.locator("#modal .submit").click()
        expect(page.locator("#photo-ai-feedback")).to_have_text("Submission rejected fixture")
        expect(page.locator("#photo-ai-feedback")).to_have_attribute("role", "alert")
        expect(page.locator("#modal")).to_be_visible()
        expect(page.locator("#description")).to_have_value("Preserve this report draft")

    def test_failed_photo_analysis_keeps_draft_and_displays_error(self):
        page = self.login(role="resident", width=390)
        page.locator("#my-report-button").click()
        page.locator("#description").fill("Preserve my description")
        page.locator("#photo").set_input_files({"name":"fixture.png", "mimeType":"image/png",
                                               "buffer":image_fixture()})
        expect(page.locator('[name=photo_data]')).to_have_value(re.compile('.+'))
        self.vision_error = True
        try:
            page.locator("#describe").click()
            expect(page.locator('#photo-ai-feedback')).to_have_text(page.evaluate("CityReportI18n.t('photo.unavailable')"))
            self.assertEqual(page.locator("#description").input_value(), "Preserve my description")
            self.assertTrue(page.locator("#photo-preview").is_visible())
            self.assertTrue(page.locator("#modal").is_visible())
        finally:
            self.vision_error = False

    def test_registration_on_phone_and_desktop(self):
        for width in (320,390,1440):
            with self.subTest(width=width):
                page = self.open_page(width=width)
                page.locator('#auth-switch').click()
                page.locator('#register-name').fill("O'Reilly Test Resident")
                page.locator('#register-email').fill('browser-'+str(width)+'@example.com')
                page.locator('#register-password').fill('BrowserResident123!')
                page.locator('#register-confirm').fill('BrowserResident123!')
                for field_id, toggle_id in (('register-password','toggle-register-password'),
                                             ('register-confirm','toggle-register-confirm')):
                    field = page.locator('#' + field_id)
                    button = page.locator('#' + toggle_id)
                    expect(field).to_have_attribute('type','password')
                    if width < 650:
                        button.tap()
                    else:
                        field.focus()
                        page.keyboard.press('Tab')
                        expect(button).to_be_focused()
                        page.keyboard.press('Enter')
                    expect(field).to_have_attribute('type','text')
                    expect(field).to_have_value('BrowserResident123!')
                    expect(button).to_have_attribute('aria-pressed','true')
                    expect(button).to_have_text('Ukryj')
                    other_id = 'register-confirm' if field_id == 'register-password' else 'register-password'
                    expect(page.locator('#' + other_id)).to_have_attribute('type','password')
                    # Keep touch interactions together; verify native keyboard activation on desktop.
                    if width < 650:
                        button.tap()
                    else:
                        expect(button).to_be_focused()
                        page.keyboard.press('Space')
                    expect(field).to_have_attribute('type','password')
                    expect(button).to_have_attribute('aria-pressed','false')
                    expect(button).to_have_text('Pokaż')
                    if width >= 650:
                        button.click()
                        expect(field).to_have_attribute('type','text')
                        button.click()
                        expect(field).to_have_attribute('type','password')
                # Leaving registration must clear both fields and restore hidden input on return.
                page.locator('#toggle-register-password').click()
                page.locator('#toggle-register-confirm').click()
                page.locator('#auth-switch').click()
                page.locator('#toggle-password').click()
                expect(page.locator('#password')).to_have_attribute('type','text')
                page.locator('#auth-switch').click()
                for field_id in ('password','register-password','register-confirm'):
                    expect(page.locator('#' + field_id)).to_have_attribute('type','password')
                    expect(page.locator('#' + field_id)).to_have_value('')
                page.locator('#register-password').fill('BrowserResident123!')
                page.locator('#register-confirm').fill('BrowserResident123!')
                self.assertEqual(page.locator('[data-password-rule].met').count(),5)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                login_requests = []
                page.on('request', lambda request: login_requests.append(request.url)
                        if urlsplit(request.url).path == '/api/login' else None)
                page.locator('#register-submit').click()
                expect(page.locator('#login-form')).to_be_visible()
                expect(page.locator('#register-form')).to_be_hidden()
                expect(page.locator('#registration-feedback')).to_be_visible()
                expect(page.locator('#registration-feedback')).to_contain_text('Jeśli rejestracja była możliwa')
                expect(page.locator('#email')).to_have_value('browser-'+str(width)+'@example.com')
                for field_id in ('password','register-password','register-confirm'):
                    expect(page.locator('#'+field_id)).to_have_value('')
                    expect(page.locator('#'+field_id)).to_have_attribute('type','password')
                self.assertEqual(login_requests, [])
                self.assertEqual(page.request.get(self.base+'/api/session').status,401)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                from cryptography.fernet import Fernet
                with patch.dict(os.environ,{'CITYREPORT_MAIL_KEY':Fernet.generate_key().decode()}):
                    with closing(app.db()) as connection,connection:
                        app.verification.issue(connection,'browser-'+str(width)+'@example.com',generator=lambda:'000042')
                    panel=page.locator('#verification-form')
                    expect(panel).to_be_visible()
                    panel.locator('[name=code]').fill('000042')
                    panel.locator('[type=submit]').click()
                    expect(page.locator('#verification-feedback')).to_have_text(page.evaluate("CityReportI18n.t('verification.success')"))
                page.locator('#password').fill('BrowserResident123!')
                page.locator('#login-submit').click()
                expect(page.locator('body')).to_have_attribute('data-view','home')
                expect(page.locator('#recent')).to_contain_text('Nie masz jeszcze zgłoszeń')
                self.assertTrue(page.locator('nav[data-role="Administrator"]').is_hidden())
                toggle = page.locator('#navigation-toggle')
                if toggle.is_visible() and toggle.get_attribute('aria-expanded') != 'true':
                    toggle.click()
                page.locator('#logout').click()
                expect(page.locator('#login-form')).to_be_visible()

    def test_existing_email_registration_is_neutral_and_keeps_report_deep_link(self):
        for width in (320,390,1440):
            with self.subTest(width=width):
                page = self.open_page(width=width,route='#/reports/1')
                page.locator('#auth-switch').click()
                page.locator('#register-name').fill('Untrusted replacement')
                page.locator('#register-email').fill('JAN@CITYREPORT.LOCAL')
                page.locator('#register-password').fill('Replacement123!')
                page.locator('#register-confirm').fill('Replacement123!')
                original = app.rows("SELECT * FROM users WHERE email='jan@cityreport.local'")
                with page.expect_response('**/api/register') as pending:
                    page.locator('#register-submit').click()
                self.assertEqual(pending.value.status,202)
                self.assertEqual(set(pending.value.json()),{'message'})
                self.assertNotIn('set-cookie',pending.value.headers)
                expect(page.locator('#registration-feedback')).to_have_text(pending.value.json()['message'])
                expect(page.locator('#email')).to_have_value('JAN@CITYREPORT.LOCAL')
                self.assertEqual(page.evaluate('location.hash'),'#/reports/1')
                self.assertEqual(page.request.get(self.base+'/api/session').status,401)
                self.assertEqual(app.rows("SELECT * FROM users WHERE email='jan@cityreport.local'"),original)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                page.locator('#password').fill('Replacement123!')
                page.locator('#login-submit').click()
                expect(page.locator('#login-error')).to_contain_text('Nieprawidłowy adres e-mail lub hasło')
                page.locator('#password').fill('CityReport123!')
                page.locator('#login-submit').click()
                expect(page.locator('#detail-description')).to_be_visible()
                self.assertEqual(page.evaluate('location.hash'),'#/reports/1')

    def test_registration_failure_keeps_draft_and_allows_neutral_retry(self):
        page=self.open_page(width=390)
        page.locator('#auth-switch').click()
        page.locator('#register-name').fill('Retry resident')
        page.locator('#register-email').fill('retry@example.com')
        page.locator('#register-password').fill('RetryResident123!')
        page.locator('#register-confirm').fill('RetryResident123!')
        page.route('**/api/register',lambda route:route.fulfill(status=503,content_type='application/json',
                   body=json.dumps({'error':'Synthetic registration failure'})))
        page.locator('#register-submit').click()
        expect(page.locator('#register-error')).to_have_text('Synthetic registration failure')
        expect(page.locator('#register-submit')).to_be_enabled()
        expect(page.locator('#register-name')).to_have_value('Retry resident')
        expect(page.locator('#register-email')).to_have_value('retry@example.com')
        expect(page.locator('#register-password')).to_have_value('RetryResident123!')
        expect(page.locator('#register-confirm')).to_have_value('RetryResident123!')
        self.assertEqual(len(app.rows("SELECT id FROM users WHERE email='retry@example.com'")),0)
        page.unroute('**/api/register')
        page.locator('#register-submit').click()
        expect(page.locator('#registration-feedback')).to_be_visible()
        expect(page.locator('#login-form')).to_be_visible()
        self.assertEqual(page.request.get(self.base+'/api/session').status,401)
        self.assertEqual(len(app.rows("SELECT id FROM users WHERE email='retry@example.com'")),1)

    def test_report_text_and_invalid_category_colors_render_as_data(self):
        page = self.login(role='resident',width=390)
        def overview(route):
            response = route.fetch()
            data = response.json()
            for report in data.get('reports',data.get('recent_reports',[])):
                report['title'] = "Resident's <em>literal title</em>"
                report['description'] = '<em>Literal description</em>'
                report['category_color'] = 'invalid-color'
            for category in data.get('categories',[]):
                category['color'] = 'invalid-color'
            route.fulfill(response=response,json=data)
        page.route('**/api/overview',overview)
        page.route('**/api/resident/dashboard',overview)
        page.reload()
        expect(page.locator('body')).to_have_attribute('data-view','home')
        card = page.locator('#recent .report-card').first
        expect(card.locator('h3')).to_have_text("Resident's <em>literal title</em>")
        self.assertEqual(card.locator('em').count(),0)
        self.assertEqual(card.locator('.category-dot').get_attribute('style'),'background:#2f80ed')
        page.unroute_all(behavior='wait')

    def test_invalid_upload_is_rejected_without_losing_description(self):
        page = self.login(role='resident',width=390)
        page.locator('#my-report-button').click()
        page.locator('#description').fill('Preserve this draft')
        page.locator('#photo').set_input_files({'name':'text.svg','mimeType':'image/svg+xml',
                                               'buffer':b'<svg xmlns="http://www.w3.org/2000/svg"/>'})
        expect(page.locator('#photo-ai-feedback')).to_contain_text('JPEG, PNG, WebP lub GIF')
        expect(page.locator('#photo-preview')).to_be_hidden()
        expect(page.locator('#description')).to_have_value('Preserve this draft')
        expect(page.locator('#describe')).to_be_disabled()

    def test_missing_gemini_key_is_visible_and_photo_failure_preserves_draft(self):
        with patch.dict(os.environ,{'GEMINI_API_KEY':''}):
            admin = self.login()
            expect(admin.locator('#gemini-config-status')).to_contain_text('Brak klucza Gemini')
            expect(admin.locator('#gemini-availability-status')).to_have_attribute('data-state','unconfigured')
            expect(admin.locator('#gemini-check')).to_be_disabled()
            resident = self.login(role='resident',width=390)
            resident.locator('#my-report-button').click()
            resident.locator('#description').fill('Draft with missing key')
            resident.locator('#photo').set_input_files({'name':'fixture.png','mimeType':'image/png',
                                                       'buffer':image_fixture()})
            expect(resident.locator('[name=photo_data]')).to_have_value(re.compile('.+'))
            before = len(self.images)
            resident.locator('#describe').click()
            expect(resident.locator('#photo-ai-feedback')).to_have_text(resident.evaluate("CityReportI18n.t('photo.unavailable')"))
            self.assertNotIn('GEMINI_API_KEY',resident.locator('#photo-ai-feedback').inner_text())
            expect(resident.locator('#description')).to_have_value('Draft with missing key')
            expect(resident.locator('#photo-preview')).to_be_visible()
            self.assertEqual(len(self.images),before)

    def test_gemini_explicit_availability_check_and_navigation_do_not_poll_provider(self):
        calls = []
        def provider(request,**kwargs):
            calls.append(kwargs)
            return io.BytesIO(b'{"choices":[{"message":{"content":"OK"},"finish_reason":"stop"}]}')
        with patch.object(app,'_gemini_status',{}), patch.object(app.urllib.request,'urlopen',side_effect=provider):
            for width in (320,390,1440):
                with self.subTest(width=width):
                    page = self.login(width=width)
                    expect(page.locator('#gemini-config-status')).to_contain_text('Sama konfiguracja nie potwierdza dostępności')
                    status = page.locator('#gemini-availability-status')
                    expect(status).to_have_attribute('data-state','unchecked' if not calls else 'available')
                    before = len(calls)
                    for _ in range(2):
                        self.navigate(page,'admin-reports')
                        self.navigate(page,'admin')
                    self.assertEqual(len(calls),before)
                    with page.expect_response(lambda response: response.url.endswith('/api/ai/check')
                            and response.request.method == 'POST') as checked_response:
                        page.locator('#gemini-check').click()
                    self.assertEqual(checked_response.value.status,200)
                    expect(page.locator('#gemini-check')).to_be_enabled()
                    expect(status).to_have_attribute('data-state','available')
                    expect(page.locator('#gemini-last-check')).to_be_visible()
                    timestamp = page.locator('#gemini-last-check').get_attribute('datetime')
                    self.assertTrue(timestamp.endswith('+00:00'))
                    self.assertEqual(len(calls),before+1)
                    self.assertEqual(calls[-1]['timeout'],10)
                    page.reload()
                    expect(status).to_have_attribute('data-state','available')
                    expect(page.locator('#gemini-last-check')).to_have_attribute('datetime',timestamp)
                    self.assertEqual(len(calls),before+1)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)

    def test_gemini_availability_failures_are_safe_and_recover_on_phone(self):
        outcome = [None]
        def provider(request,**kwargs):
            if outcome[0] is not None:
                if isinstance(outcome[0],bytes):
                    return io.BytesIO(outcome[0])
                raise outcome[0]
            return io.BytesIO(b'{"choices":[{"message":{"content":"OK"},"finish_reason":"stop"}]}')
        with patch.object(app,'_gemini_status',{}), patch.object(app.urllib.request,'urlopen',side_effect=provider):
            page = self.login(width=390)
            cases = [(urllib.error.HTTPError(app.GEMINI_BASE_URL,code,'private provider detail',{},
                       io.BytesIO(b'{"error":{"message":"invalid API key; private provider detail"}}')),reason)
                     for code,reason in ((400,'klucz'),(401,'autoryzację'),(403,'autoryzację'),
                                         (404,'model'),(429,'limit'),(500,'HTTP 500'))]
            cases += [(TimeoutError('private provider detail'),'czas oczekiwania'),
                      (urllib.error.URLError('private provider detail'),'połączyć'),
                      (b'private provider detail','nieprawidłową')]
            for failure, message in cases:
                with self.subTest(message=message):
                    outcome[0] = failure
                    page.locator('#gemini-check').click()
                    status = page.locator('#gemini-availability-status')
                    expect(status).to_have_attribute('data-state','unavailable')
                    expect(status).to_contain_text(message)
                    expect(page.locator('#gemini-last-check')).to_be_visible()
                    expect(page.locator('#gemini-check')).to_be_enabled()
                    self.assertNotIn('private provider detail',status.inner_text())
                    self.assertNotIn('browser-only-fake-key',status.inner_text())
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),390)
            outcome[0] = None
            page.locator('#gemini-check').click()
            expect(page.locator('#gemini-availability-status')).to_have_attribute('data-state','available')

    def test_assistant_map_mouse_touch_keyboard_popups_and_reset(self):
        with closing(app.db()) as connection, connection:
            connection.execute("UPDATE reports SET latitude=50.07,longitude=19.95")
            connection.execute("UPDATE reports SET title='<em>Literal report title</em>' WHERE id=1")
            connection.execute("""INSERT INTO reports
                (user_id,category_id,title,description,address,status,created_at,updated_at)
                VALUES(2,1,'Missing location','No saved coordinates','Unknown address','Nowe',?,?)""",
                (app.now(), app.now()))
        with patch.dict(os.environ, {'GEMINI_API_KEY':''}), patch.object(app, 'gemini_chat') as provider:
            for width in (320,390,1440):
                with self.subTest(width=width):
                    page = self.login(width=width,route='#/ai')
                    page.locator('[data-chat-mode="map"]').click()
                    card = page.locator('.chat-map-card')
                    expect(card.locator('.chat-map-summary')).to_have_text(page.evaluate("CityReportI18n.t('admin.map_summary',{mapped:2,total:3})"))
                    expect(card.locator('details, summary')).to_have_count(0)
                    expect(card.locator('.chat-map-located .map-report-list > li')).to_have_count(2)
                    expect(card.locator('.chat-map-located .map-report-list')).to_be_visible()
                    expect(card.locator('.chat-map-missing .map-report-list > li')).to_have_count(1)
                    expect(card.locator('.chat-map-missing .map-report-list')).to_be_visible()
                    container = card.locator('.chat-report-map')
                    expect(container).to_have_class(re.compile(r'\bleaflet-container\b'))
                    expect(container.locator('.leaflet-marker-icon')).to_have_count(1)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                    self.assertGreater(container.bounding_box()['width'],150)
                    self.assertGreaterEqual(container.bounding_box()['height'],340)
                    bounds = container.bounding_box()
                    log = page.locator('#chat-messages').bounding_box()
                    self.assertGreaterEqual(bounds['y'] + 1,log['y'])
                    self.assertLessEqual(bounds['y'] + bounds['height'],log['y'] + log['height'] + 1)
                    marker = container.locator('.leaflet-marker-icon')
                    if width < 650:
                        marker.tap()
                    else:
                        marker.focus()
                        page.keyboard.press('Enter')
                    expect(container.locator('.leaflet-popup-content a')).to_have_count(2)
                    expect(container.locator('.leaflet-popup-content')).to_contain_text('<em>Literal report title</em>')
                    expect(container.locator('.leaflet-popup-content em')).to_have_count(0)
                    container.locator('.leaflet-popup-content a[href="#/reports/1"]').click()
                    expect(page.locator('body')).to_have_attribute('data-view','detail')
                    page.locator('#detail-back').click()
                    expect(page.locator('body')).to_have_attribute('data-view','ai')
                    card.get_by_role('button',name='Dopasuj widok').click()
                    expect(container.locator('.leaflet-map-pane')).to_have_count(1)
                    expect(container.locator('.leaflet-marker-icon')).to_have_count(1)
                    directory = os.getenv('CITYREPORT_SCREENSHOT_DIR')
                    if directory:
                        path = Path(directory)
                        path.mkdir(parents=True,exist_ok=True)
                        page.screenshot(path=str(path / ('assistant-map-' + str(width) + '.png')),full_page=True)
                    card.locator('.chat-map-toolbar a[href="#/admin/map"]').click()
                    expect(page.locator('body')).to_have_attribute('data-view','admin-map')
                    page.go_back()
                    expect(page.locator('body')).to_have_attribute('data-view','ai')
                    page.evaluate('() => { window.previousChatMapElement = document.querySelector(".chat-report-map"); }')
                    page.locator('#chat-reset').click()
                    expect(page.locator('.chat-map-card')).to_have_count(0)
                    self.assertTrue(page.evaluate('() => window.previousChatMapElement._leaflet_id === undefined'))
            provider.assert_not_called()

    def test_assistant_map_missing_coordinates_and_empty_reports(self):
        with closing(app.db()) as connection, connection:
            connection.execute('UPDATE reports SET latitude=NULL,longitude=NULL')
        page = self.login(width=390,route='#/ai')
        page.locator('#chat-input').fill('Pokaż zgłoszenie #1 na mapie')
        page.locator('#chat-form button').click()
        card = page.locator('.chat-map-card')
        expect(card.locator('.chat-map-summary')).to_have_text(page.evaluate("CityReportI18n.t('admin.map_summary',{mapped:0,total:1})"))
        expect(card).to_contain_text('nie mają zapisanych współrzędnych')
        expect(card.locator('.chat-report-map, details, summary')).to_have_count(0)
        expect(card.locator('a[href="#/reports/1"]')).to_be_visible()
        page.locator('#chat-reset').click()
        with closing(app.db()) as connection, connection:
            connection.execute('DELETE FROM reports')
        page.locator('[data-chat-mode="map"]').click()
        expect(page.locator('.chat-map-summary')).to_have_text(page.evaluate("CityReportI18n.t('admin.map_summary',{mapped:0,total:0})"))
        expect(page.locator('#chat-messages')).to_contain_text('Brak zgłoszeń do pokazania na mapie.')
        expect(page.locator('.chat-report-map, .chat-map-card details')).to_have_count(0)
        expect(page.locator('.priority-apply')).to_have_count(0)

    def test_assistant_map_tile_failure_preserves_accessible_report_list(self):
        page = self.login(width=390,route='#/ai')
        page.route('https://tile.openstreetmap.org/**',lambda route: route.fulfill(status=503,body='Unavailable'))
        page.locator('[data-chat-mode="map"]').click()
        card = page.locator('.chat-map-card')
        expect(card.locator('.chat-map-error')).to_be_visible()
        expect(card.locator('.chat-map-located .map-report-list a')).to_have_count(2)
        expect(card.locator('.chat-map-located .map-report-list a').first).to_be_visible()

    def test_account_settings_direct_link_preferences_and_history(self):
        page=self.login(role='resident',width=390,route='#/settings')
        expect(page.locator('body')).to_have_attribute('data-view','settings')
        panel=page.locator('#view-settings');expect(panel.locator('#settings-email')).to_have_text('jan@cityreport.local')
        panel.locator('[data-theme-select]').select_option('dark')
        expect(page.locator('html')).to_have_attribute('data-theme','dark')
        panel.locator('[data-language-select]').select_option('en')
        expect(page.locator('html')).to_have_attribute('lang','en')
        checkbox=panel.locator('[name=response]');expect(checkbox).to_be_enabled();checkbox.uncheck()
        panel.locator('.email-preferences-form [type=submit]').click()
        expect(panel.locator('.email-preferences-form [role=status]')).to_have_text('Email preferences saved.')
        page.reload();expect(panel.locator('#settings-email')).to_have_text('jan@cityreport.local');expect(checkbox).not_to_be_checked()
        page.evaluate("location.hash='/my-reports?status=new'");expect(page.locator('body')).to_have_attribute('data-view','resident-reports')
        page.go_back();expect(page.locator('body')).to_have_attribute('data-view','settings')
        panel.locator('#settings-logout').click();expect(page.locator('#login-form')).to_be_visible()

    def test_mocked_google_login_callback_uses_browser_binding(self):
        from cryptography.fernet import Fernet
        from urllib.parse import parse_qs
        config={'CITYREPORT_GOOGLE_CLIENT_ID':'fixture.apps.googleusercontent.com','CITYREPORT_GOOGLE_CLIENT_SECRET':'synthetic-only','CITYREPORT_GOOGLE_REDIRECT_URI':self.base+'/api/auth/google/callback','CITYREPORT_OAUTH_KEY':Fernet.generate_key().decode()}
        claims={'sub':'browser-google-subject','email':'browser-google@example.invalid','email_verified':True,'name':'Browser Google Resident'}
        with patch.dict(os.environ,config),patch.object(app.google_auth,'exchange',return_value=claims):
            page=self.open_page(width=390)
            def consent(route):
                state=parse_qs(urlsplit(route.request.url).query)['state'][0]
                # Commit a provider-origin document before the cross-site return;
                # a chain of redirects alone misses Strict-cookie behavior.
                destination=self.base+'/api/auth/google/callback?state='+state+'&code=synthetic-code'
                route.fulfill(status=200,content_type='text/html',body='<a id="provider-continue" href="'+destination+'">Continue</a>')
            page.route('https://accounts.google.com/o/oauth2/v2/auth?*',consent)
            expect(page.locator('#google-signin')).to_be_enabled();page.locator('#google-signin').click()
            expect(page.locator('#provider-continue')).to_be_visible()
            page.locator('#provider-continue').click()
            expect(page.locator('body')).to_have_attribute('data-view','home')
            expect(page.locator('#profile-name')).to_have_text('Browser Google Resident')
            self.assertTrue(page.request.get(self.base+'/api/session').json()['user']['email_verified'])
            self.assertNotIn('code=',page.url)
            page.evaluate("location.hash='/settings'")
            page.locator('#settings-logout').click()
            expect(page.locator('#google-signin')).to_be_enabled();page.locator('#google-signin').click()
            page.locator('#provider-continue').click()
            expect(page.locator('body')).to_have_attribute('data-view','home')
            expect(page.locator('#profile-name')).to_have_text('Browser Google Resident')
            self.assertEqual(len(app.rows("SELECT id FROM users WHERE email='browser-google@example.invalid'")),1)

    def test_google_cross_site_account_link_and_subsequent_sign_in(self):
        from cryptography.fernet import Fernet
        from urllib.parse import parse_qs
        config={'CITYREPORT_GOOGLE_CLIENT_ID':'fixture.apps.googleusercontent.com','CITYREPORT_GOOGLE_CLIENT_SECRET':'synthetic-only','CITYREPORT_GOOGLE_REDIRECT_URI':self.base+'/api/auth/google/callback','CITYREPORT_OAUTH_KEY':Fernet.generate_key().decode()}
        claims={'sub':'browser-linked-subject','email':'jan@cityreport.local','email_verified':True,'name':'Linked Fixture'}
        with patch.dict(os.environ,config),patch.object(app.google_auth,'exchange',return_value=claims):
            page=self.login(role='resident',route='#/settings')
            def consent(route):
                state=parse_qs(urlsplit(route.request.url).query)['state'][0]
                destination=self.base+'/api/auth/google/callback?state='+state+'&code=synthetic-code'
                route.fulfill(status=200,content_type='text/html',body='<a id="provider-continue" href="'+destination+'">Continue</a>')
            page.route('https://accounts.google.com/o/oauth2/v2/auth?*',consent)
            panel=page.locator('#settings-google')
            panel.locator('input').fill('CityReport123!')
            expect(panel.locator('button')).to_be_enabled();panel.locator('button').click()
            page.locator('#provider-continue').click()
            expect(page.locator('body')).to_have_attribute('data-view','settings')
            expect(page.locator('#settings-google')).to_contain_text(page.evaluate("CityReportI18n.t('google.linked')"))
            page.locator('#logout').click()
            expect(page.locator('#google-signin')).to_be_enabled();page.locator('#google-signin').click()
            page.locator('#provider-continue').click()
            expect(page.locator('body')).to_have_attribute('data-view','home')
            expect(page.locator('#profile-name')).to_have_text('Jan Nowak')


if __name__ == "__main__":
    unittest.main(verbosity=2)
