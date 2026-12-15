"""Localization contracts preserve stored content and match browser plural rules."""
from copy import deepcopy
from contextlib import closing
import http.client
import json
import re
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import localization as language
import test_auth as auth_fixtures
import app


class CatalogTests(unittest.TestCase):
    def test_literal_frontend_bindings_and_api_error_keys_exist(self):
        root=Path(__file__).resolve().parents[1]
        keys=set(language.catalog('pl'))
        references=set(language.API_MESSAGE_KEYS.values())
        for path in (root/'static').iterdir():
            if path.suffix not in ('.js','.html'): continue
            source=path.read_text(encoding='utf-8')
            references.update(re.findall(r'''data-i18n(?:-(?:placeholder|label|title|alt|prompt))?=["']([^"']+)["']''',source))
            references.update(re.findall(r'''(?:I18n|CityReportI18n)\.t\(["']([^"']+)["']\s*[,)]''',source))
        self.assertEqual(sorted(references-keys),[])

    def test_static_labels_do_not_require_unprovided_template_parameters(self):
        root=Path(__file__).resolve().parents[1]
        catalog=language.catalog('pl')
        for path in (root/'static').glob('*.html'):
            for key in re.findall(r'data-i18n="([^"]+)"',path.read_text(encoding='utf-8')):
                value=catalog[key]
                if isinstance(value,str):
                    self.assertFalse(re.search(r'\{\w+\}',value),(path.name,key))

    def test_all_catalogs_have_matching_keys_placeholders_and_plural_forms(self):
        self.assertTrue(language.validate_catalogs())
        self.assertEqual(language.locale(None), 'pl')
        self.assertEqual(language.locale('en-US'), 'pl')
        for value in (None, '', 'en-US', '../en', 'EN', True, [], {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                language.locale(value, strict=True)

    def test_missing_selected_key_falls_back_to_polish_with_polish_plurals(self):
        catalogs = {key: deepcopy(language.catalog(key)) for key in language.LOCALES}
        del catalogs['en']['reports.count']
        with patch.object(language, 'catalog', side_effect=lambda key: catalogs[key]):
            self.assertEqual(language.translate('reports.count', 'en', count=5), '5 zgłoszeń')
            with self.assertRaises(ValueError): language.validate_catalogs()

    def test_plural_rules_include_ukrainian_21_and_fractional_counts(self):
        examples = {'pl': {1:'one',2:'few',5:'many',12:'many',21:'many',22:'few',1.5:'other'},
                    'en': {1:'one',2:'other',21:'other',1.5:'other'},
                    'uk': {1:'one',2:'few',5:'many',11:'many',21:'one',22:'few',1.5:'other'}}
        for locale, values in examples.items():
            for count, expected in values.items():
                with self.subTest(locale=locale,count=count):
                    self.assertEqual(language.plural(locale,count),expected)
                    self.assertEqual(language.plural(locale,-count),expected)
        for value in (None,'1',True,float('inf'),float('nan')):
            with self.assertRaises(ValueError): language.plural('pl',value)

    def test_catalog_placeholder_changes_are_test_failures(self):
        catalogs = {key: deepcopy(language.catalog(key)) for key in language.LOCALES}
        catalogs['uk']['reports.count']['one'] = '{other} fixture'
        with patch.object(language,'catalog',side_effect=lambda key:catalogs[key]),self.assertRaises(ValueError):
            language.validate_catalogs()

    def test_domain_labels_preserve_custom_and_unknown_content(self):
        self.assertEqual(language.status_code('W toku'),'in_progress')
        self.assertEqual(language.status_code('resolved'),'resolved')
        self.assertIsNone(language.status_code(['new']))
        self.assertEqual(language.status_label('Nowe','en'),'New')
        self.assertEqual(language.status_label('Legacy user wording','uk'),'Legacy user wording')
        self.assertEqual(language.category_label({'name':'Droga','translation_key':'roads'},'en'),'Road')
        self.assertEqual(language.category_label({'name':'My custom street','translation_key':'roads'},'uk'),'My custom street')
        self.assertEqual(language.category_label({'name':'Custom','translation_key':None},'en'),'Custom')

    def test_explicit_account_preference_wins_and_guest_can_configure_default(self):
        self.assertEqual(language.reconcile('uk',True,'en',True),('uk',False))
        self.assertEqual(language.reconcile('pl',False,'en',True),('en',True))
        self.assertEqual(language.reconcile('pl',False,'uk',False),('pl',False))

    def test_gemini_photo_prompt_is_in_the_selected_supported_language(self):
        self.assertIn('in English',language.translate('photo.prompt','en'))
        self.assertIn('українською',language.translate('photo.prompt','uk'))
        self.assertIn('po polsku',language.translate('photo.prompt','unsupported'))


class LocaleMigrationTests(unittest.TestCase):
    def test_domain_codes_can_be_filled_after_fresh_startup_seeding(self):
        with closing(sqlite3.connect(':memory:')) as connection, connection:
            connection.executescript('''CREATE TABLE users(id INTEGER PRIMARY KEY);
                CREATE TABLE categories(id INTEGER PRIMARY KEY,name TEXT,color TEXT);
                CREATE TABLE reports(id INTEGER PRIMARY KEY,status TEXT);''')
            language.migrate(connection)
            connection.execute('INSERT INTO categories(id,name,color) VALUES(?,?,?)',(12,'Droga','#2f80ed'))
            connection.execute('INSERT INTO reports(id,status) VALUES(?,?)',(41,'Nowe'))
            language.fill_domain_codes(connection)
            self.assertEqual(connection.execute('SELECT translation_key FROM categories').fetchone(),('roads',))
            self.assertEqual(connection.execute('SELECT status_code FROM reports').fetchone(),('new',))

    def test_generated_status_codes_follow_compatible_old_writers_without_text_rewrites(self):
        with closing(sqlite3.connect(':memory:')) as connection, connection:
            connection.executescript('''CREATE TABLE users(id INTEGER PRIMARY KEY);
                CREATE TABLE categories(id INTEGER PRIMARY KEY,name TEXT,color TEXT);
                CREATE TABLE reports(id INTEGER PRIMARY KEY,status TEXT);''')
            language.migrate(connection)
            connection.execute('INSERT INTO reports(id,status) VALUES(?,?)',(41,'Nowe'))
            connection.execute('UPDATE reports SET status=? WHERE id=?',('Rozwiązane',41))
            self.assertEqual(connection.execute('SELECT status,status_code FROM reports').fetchone(),('Rozwiązane','resolved'))
            connection.execute('UPDATE reports SET status=? WHERE id=?',('Preserved custom text',41))
            self.assertEqual(connection.execute('SELECT status,status_code FROM reports').fetchone(),('Preserved custom text',None))
            language.migrate(connection)

    def test_legacy_rows_ids_hashes_photos_and_unknown_values_survive_repeated_upgrade(self):
        with closing(sqlite3.connect(':memory:')) as connection, connection:
            connection.executescript('''CREATE TABLE users(id INTEGER PRIMARY KEY,name TEXT,password_hash TEXT,role TEXT);
                CREATE TABLE categories(id INTEGER PRIMARY KEY,name TEXT,color TEXT);
                CREATE TABLE reports(id INTEGER PRIMARY KEY,user_id INTEGER,category_id INTEGER,status TEXT,photo_data TEXT);''')
            connection.execute('INSERT INTO users VALUES(7,?,?,?)',('Synthetic resident','synthetic-hash','Mieszkaniec'))
            connection.executemany('INSERT INTO categories VALUES(?,?,?)',[(12,'Droga','#2f80ed'),(19,'Custom label','#123456')])
            connection.executemany('INSERT INTO reports VALUES(?,?,?,?,?)',[(41,7,12,'W toku','SYNTHETIC_PHOTO'),(53,7,19,'Legacy custom state','OTHER_PHOTO')])
            snapshots = {table:connection.execute('SELECT * FROM '+table+' ORDER BY id').fetchall() for table in ('users','categories','reports')}
            language.migrate(connection)
            self.assertEqual(connection.execute('SELECT locale,locale_explicit FROM users').fetchone(),('pl',0))
            self.assertEqual(connection.execute('SELECT status_code FROM reports WHERE id=41').fetchone(),('in_progress',))
            self.assertEqual(connection.execute('SELECT status_code FROM reports WHERE id=53').fetchone(),(None,))
            self.assertEqual(connection.execute('SELECT translation_key FROM categories WHERE id=12').fetchone(),('roads',))
            self.assertEqual(connection.execute('SELECT translation_key FROM categories WHERE id=19').fetchone(),(None,))
            connection.execute("UPDATE users SET locale='uk',locale_explicit=1 WHERE id=7")
            language.migrate(connection)
            self.assertEqual(connection.execute('SELECT locale,locale_explicit FROM users').fetchone(),('uk',1))
            for table, columns in {'users':'id,name,password_hash,role','categories':'id,name,color','reports':'id,user_id,category_id,status,photo_data'}.items():
                self.assertEqual(connection.execute('SELECT '+columns+' FROM '+table+' ORDER BY id').fetchall(),snapshots[table])


class LocaleAPITests(unittest.TestCase):
    close_server = auth_fixtures.AuditIdentityTests.close_server
    login = auth_fixtures.AuditIdentityTests.login

    def setUp(self):
        environment=patch.dict(app.os.environ,{'DATABASE_URL':''});environment.start();self.addCleanup(environment.stop)
        auth_fixtures.AuditIdentityTests.setUp(self)
        self.admin=self.login()
        self.resident=self.login('jan@cityreport.local','CityReport123!')

    def request(self,method,path,data=None,cookie=None,language_code=None):
        headers={'Content-Type':'application/json'}
        if cookie:headers['Cookie']=cookie
        if language_code:headers['X-CityReport-Language']=language_code
        connection=http.client.HTTPConnection(*self.server.server_address,timeout=10)
        try:
            connection.request(method,path,json.dumps(data) if data is not None else None,headers)
            response=connection.getresponse();body=response.read()
            return response.status,dict(response.getheaders()),json.loads(body)
        finally:connection.close()

    def test_preference_is_authenticated_owned_validated_and_audited_without_role_changes(self):
        before=app.rows('SELECT id,name,email,role,password_hash FROM users ORDER BY id')
        reports=app.rows('SELECT * FROM reports ORDER BY id')
        self.assertEqual(self.request('POST','/api/preferences/language',{'locale':'en'})[0],401)
        for value in (None,'','EN','en-US','../pl',True,[],{}):
            self.assertEqual(self.request('POST','/api/preferences/language',{'locale':value},self.resident)[0],400)
        status,_,result=self.request('POST','/api/preferences/language',{'locale':'en','user_id':1,'role':'Administrator','password':'not stored'},self.resident)
        self.assertEqual(status,200);self.assertEqual(result,{'locale':'en','locale_explicit':True})
        self.assertEqual(app.rows('SELECT id,name,email,role,password_hash FROM users ORDER BY id'),before)
        self.assertEqual(app.rows('SELECT * FROM reports ORDER BY id'),reports)
        self.assertEqual(app.rows('SELECT locale FROM users WHERE id=1')[0]['locale'],'pl')
        event=app.rows("SELECT * FROM audit_log WHERE event_code='account.language_changed'")[0]
        self.assertEqual(event['actor_id'],2)
        self.assertEqual(json.loads(event['context_json']),{'account_id':2,'locale':'en'})
        self.assertNotIn('not stored',json.dumps(event))
        self.assertEqual(self.request('POST','/api/preferences/language',{'locale':'en'},self.resident)[0],200)
        self.assertEqual(len(app.rows("SELECT id FROM audit_log WHERE event_code='account.language_changed'")),1)

    def test_auth_validation_and_private_provider_errors_use_stable_localized_keys(self):
        for code in ('pl','en','uk'):
            with self.subTest(locale=code):
                failed=self.request('POST','/api/login',{'email':'invalid@example.invalid','password':'wrong'},language_code=code)
                self.assertEqual(failed[0],401)
                data=failed[2];self.assertEqual(data['error'],language.translate(data['error_code'],code))
                self.assertEqual(data['error_code'],'resident.invalid_email_address_or_password')
                invalid=self.request('POST','/api/reports',{'title':'','address':'Test','category_id':1},self.resident,code)
                self.assertEqual(invalid[0],400)
                self.assertEqual(invalid[2]['error_code'],'validation.text_length')
                self.assertEqual(invalid[2]['error_params'],{'field':language.translate('validation.title',code),'min':1,'max':160})
                with patch.object(app,'describe_photo',side_effect=RuntimeError('Private GEMINI_API_KEY configuration')):
                    result=self.request('POST','/api/ai/describe',{'image_data':auth_fixtures.PHOTO_FIXTURE},self.resident,code)
                self.assertEqual(result[0],503)
                self.assertEqual(result[2]['error_code'],'photo.unavailable')
                self.assertEqual(result[2]['error'],language.translate('photo.unavailable',code))
                self.assertNotIn('GEMINI_API_KEY',result[2]['error'])
                self.assertEqual(self.request('GET','/api/session',cookie=self.resident)[2]['user']['role'],'Mieszkaniec')

    def test_admin_city_validation_and_provider_feedback_are_localized_without_data_rewrites(self):
        original=app.rows('SELECT id,title,description,address,status FROM reports ORDER BY id')
        for code in ('pl','en','uk'):
            with self.subTest(locale=code):
                invalid=self.request('POST','/api/city/cases',{'report_id':1,'department':'roads','subject':'','body':'Synthetic body'},self.admin,code)
                self.assertEqual(invalid[0],400)
                self.assertEqual(invalid[2]['error_code'],'validation.text_length')
                self.assertEqual(invalid[2]['error_params']['field'],language.translate('admin.case_subject',code))
                quota='Gemini API: przekroczono limit zapytań lub tokenów. Sprawdź dostępny limit i spróbuj ponownie.'
                with patch.object(app,'gemini_chat',side_effect=app.GeminiFailure('quota',quota)):
                    result=self.request('POST','/api/ai/chat',{'message':'Synthetic question'},self.admin,code)
                self.assertEqual(result[0],503)
                self.assertEqual(result[2]['error'],language.translate(result[2]['error_code'],code))
                self.assertNotEqual(result[2]['error_code'],'resident.could_not_complete_the_action_try_again')
                with patch.object(app,'describe_photo',side_effect=app.GeminiFailure('quota',quota)):
                    resident=self.request('POST','/api/ai/describe',{'image_data':auth_fixtures.PHOTO_FIXTURE},self.resident,code)
                self.assertEqual(resident[2]['error_code'],'photo.unavailable')
        self.assertEqual(app.rows('SELECT id,title,description,address,status FROM reports ORDER BY id'),original)

    def test_selected_admin_language_reaches_chat_and_ukrainian_map_commands_stay_local(self):
        for code in ('pl','en','uk'):
            with patch.object(app,'gemini_chat',return_value='Original AI answer') as provider:
                result=self.request('POST','/api/ai/chat',{'message':'Synthetic question'},self.admin,code)
            self.assertEqual(result[0],200)
            self.assertEqual(result[2]['answer'],'Original AI answer')
            if code!='pl':
                self.assertIn(language.translate('admin.ai_language_instruction',code),provider.call_args.args[0][0]['content'])
        with patch.object(app,'gemini_chat') as provider:
            result=self.request('POST','/api/ai/chat',{'message':'Покажи звернення №1 на карті'},self.admin,'uk')
        self.assertEqual(result[0],200)
        self.assertEqual(result[2]['mode'],'map')
        self.assertEqual([report['id'] for report in result[2]['map_reports']],[1])
        self.assertEqual(result[2]['answer'],language.translate('admin.map_intro','uk'))
        provider.assert_not_called()

    def test_second_authenticated_session_and_restart_retain_account_language(self):
        self.assertEqual(self.request('POST','/api/preferences/language',{'locale':'uk'},self.resident)[0],200)
        another=self.login('jan@cityreport.local','CityReport123!')
        app.init_db()
        for cookie in (self.resident,another):
            user=self.request('GET','/api/session',cookie=cookie)[2]['user']
            self.assertEqual(user['locale'],'uk');self.assertTrue(user['locale_explicit'])
        self.assertEqual(self.request('GET','/api/session',cookie=self.admin)[2]['user']['locale'],'pl')

    def test_localized_labels_use_stable_codes_and_leave_stored_user_content_unchanged(self):
        self.request('POST','/api/preferences/language',{'locale':'en'},self.resident)
        overview=self.request('GET','/api/overview',cookie=self.resident)[2]
        self.assertEqual(overview['locale'],'en')
        report=next(row for row in overview['reports'] if row['id']==1)
        self.assertEqual((report['status'],report['status_code'],report['status_label']),('W toku','in_progress','In progress'))
        self.assertEqual((report['category_name'],report['category_label']),('Droga','Road'))
        original=app.rows('SELECT title,description,address,status FROM reports WHERE id=1')[0]
        with closing(app.db()) as connection,connection:
            connection.execute('UPDATE categories SET name=? WHERE id=1',('My <b>custom</b> label',))
        for code in ('pl','en','uk'):
            data=self.request('GET','/api/reports/1',cookie=self.resident,language_code=code)[2]
            self.assertEqual(data['category_label'],'My <b>custom</b> label')
            for key,value in original.items():self.assertEqual(data[key],value)
        self.assertEqual(self.request('GET','/api/session',cookie=self.resident)[2]['user']['locale'],'en')

    def test_neutral_registration_stores_only_new_account_preference(self):
        self.request('POST','/api/preferences/language',{'locale':'uk'},self.resident)
        before=app.rows('SELECT * FROM users WHERE id=2')
        known={'name':'Ignored duplicate','email':'jan@cityreport.local','password':'New-local-123!','locale':'en','locale_explicit':True}
        fresh={**known,'email':'locale@example.invalid'}
        existing=self.request('POST','/api/register',known)
        created=self.request('POST','/api/register',fresh)
        self.assertEqual(existing[0],202);self.assertEqual(created[0],202)
        self.assertEqual(existing[2],created[2]);self.assertNotIn('Set-Cookie',created[1])
        self.assertEqual(app.rows('SELECT * FROM users WHERE id=2'),before)
        user=app.rows('SELECT role,locale,locale_explicit FROM users WHERE email=?',('locale@example.invalid',))[0]
        self.assertEqual(user,{'role':'Mieszkaniec','locale':'en','locale_explicit':1})

    def test_selected_photo_language_reaches_mocked_gemini_and_invalid_header_falls_back(self):
        for code,expected in [('en','in English'),('uk','українською'),('unsupported','po polsku')]:
            with patch.object(app,'gemini_chat',return_value='Synthetic localized description') as provider:
                result=self.request('POST','/api/ai/describe',{'image_data':auth_fixtures.PHOTO_FIXTURE},self.resident,code)
            self.assertEqual(result[0],200,result)
            content=provider.call_args.args[0][0]['content']
            self.assertIn(expected,content[0]['text'])
            self.assertEqual(content[1]['image_url']['url'],auth_fixtures.PHOTO_FIXTURE)

    def test_locale_preference_and_audit_failure_rollback_together(self):
        before=app.rows('SELECT locale,locale_explicit FROM users WHERE id=2')
        with closing(app.db()) as connection,connection:
            connection.execute("CREATE TRIGGER reject_locale BEFORE INSERT ON audit_log WHEN NEW.event_code='account.language_changed' BEGIN SELECT RAISE(ABORT,'synthetic locale failure'); END")
        self.assertEqual(self.request('POST','/api/preferences/language',{'locale':'uk'},self.resident)[0],400)
        self.assertEqual(app.rows('SELECT locale,locale_explicit FROM users WHERE id=2'),before)
        self.assertEqual(app.rows("SELECT id FROM audit_log WHERE event_code='account.language_changed'"),[])

    def test_static_catalogs_are_public_without_enabling_arbitrary_json_files(self):
        for code in ('pl','en','uk'):
            with patch.dict(app.os.environ,{'GEMINI_API_KEY':'synthetic-api-secret-never-exported'}):
                status,_,data=self.request('GET','/locales/'+code+'.json')
            self.assertEqual(status,200);self.assertIn('language.label',data)
            self.assertNotIn('synthetic-api-secret-never-exported',json.dumps(data))
        self.assertEqual(self.request('GET','/locales/unsupported.json')[0],404)

    def test_language_neutral_status_input_keeps_legacy_writers_compatible(self):
        self.assertEqual(self.request('POST','/api/reports/1/status',{'status':'resolved'},self.admin)[0],200)
        report=app.rows('SELECT status,status_code FROM reports WHERE id=1')[0]
        self.assertEqual(report,{'status':'Rozwiązane','status_code':'resolved'})


class BrowserFormattingTests(unittest.TestCase):
    def test_runtime_guest_account_two_device_choice_and_save_failure(self):
        root=Path(__file__).resolve().parents[1]
        script=r'''
const fs=require('fs'),vm=require('vm');
const source=fs.readFileSync('./static/localization.js','utf8');
const catalogs=Object.fromEntries(['pl','en','uk'].map(locale=>[locale,JSON.parse(fs.readFileSync('./static/locales/'+locale+'.json','utf8'))]));
let account={id:7,role:'Mieszkaniec',locale:'pl',locale_explicit:false},writes=0,fail=false;
async function device(storage={}) {
 const label={dataset:{i18n:'language.label'}};Object.defineProperty(label,'innerHTML',{set(){throw Error('HTML interpolation is forbidden')}});
 const select={value:'pl'},error={hidden:true,textContent:''},document={documentElement:{lang:'pl'},
  querySelectorAll:selector=>selector==='[data-i18n]'?[label]:selector==='[data-language-select]'?[select]:[],
  querySelector:selector=>selector==='[data-language-error]'?error:null,
  addEventListener(){},dispatchEvent(){}};
 const context={window:{},document,navigator:{language:'en-US'},Intl,
  localStorage:{getItem:key=>storage[key]??null,setItem:(key,value)=>{storage[key]=value}},
  CustomEvent:class{constructor(type,options){this.type=type;this.detail=options.detail}},
  fetch:async(url,options)=>{
   const match=url.match(/^\/locales\/(pl|en|uk)\.json/);
   if(match)return {ok:true,json:async()=>catalogs[match[1]]};
   if(url!=='/api/preferences/language')throw Error('Unexpected request');
   if(fail)return {ok:false};
   const value=JSON.parse(options.body);writes++;account={...account,locale:value.locale,locale_explicit:true};
   return {ok:true,json:async()=>({locale:account.locale,locale_explicit:true})};
  }};
 vm.runInNewContext(source,context);const api=context.window.CityReportI18n;await api.ready;
 return {api,document,storage,label,error};
}
(async()=>{
 const output={};const guest=await device();output.default=guest.api.locale();
 await guest.api.setLanguage('en');output.guest={locale:guest.api.locale(),lang:guest.document.documentElement.lang,label:guest.label.textContent,writes};
 const refresh=await device(guest.storage);output.refresh=refresh.api.locale();
 await refresh.api.syncUser({...account});output.firstLogin={...account};
 const second=await device();await second.api.syncUser({...account});output.secondDevice={locale:second.api.locale(),lang:second.document.documentElement.lang};
 await second.api.setLanguage('uk');output.accountAfterChange={...account};
 const conflicted=await device({'cityreport.language':JSON.stringify({locale:'en',explicit:true})});
 await conflicted.api.syncUser({...account});output.accountWins=conflicted.api.locale();
 fail=true;try{await conflicted.api.setLanguage('pl')}catch(error){output.failure=error.message}
 output.afterFailure=conflicted.api.locale();
 try{await conflicted.api.setLanguage('unsupported')}catch(error){output.invalid=error.name}
 account={id:7,role:'Mieszkaniec',locale:'pl',locale_explicit:false};
 const failedSync=await device({'cityreport.language':JSON.stringify({locale:'en',explicit:true})});
 await failedSync.api.syncUser({...account});
 output.optionalSyncFailure={locale:failedSync.api.locale(),errorVisible:!failedSync.error.hidden,accountLocale:account.locale};
 console.log(JSON.stringify(output));
})().catch(error=>{console.error(error);process.exit(1)});'''
        executable=shutil.which('node');self.assertIsNotNone(executable)
        data=json.loads(subprocess.check_output([executable,'-e',script],cwd=root,encoding='utf-8'))
        self.assertEqual(data['default'],'pl')
        self.assertEqual(data['guest'],{'locale':'en','lang':'en','label':'Language','writes':0})
        self.assertEqual(data['refresh'],'en')
        self.assertEqual(data['firstLogin']['locale'],'en')
        self.assertTrue(data['firstLogin']['locale_explicit'])
        self.assertEqual(data['secondDevice'],{'locale':'en','lang':'en'})
        self.assertEqual(data['accountAfterChange']['role'],'Mieszkaniec')
        self.assertEqual(data['accountAfterChange']['id'],7)
        self.assertEqual(data['accountWins'],'uk')
        self.assertEqual(data['afterFailure'],'uk')
        self.assertTrue(data['failure']);self.assertEqual(data['invalid'],'RangeError')
        self.assertEqual(data['optionalSyncFailure'],{'locale':'en','errorVisible':True,'accountLocale':'pl'})

    def test_real_intl_plural_number_date_and_plain_interpolation_contracts(self):
        executable = shutil.which('node')
        self.assertIsNotNone(executable,'Node.js is required by the frontend regression environment')
        root = Path(__file__).resolve().parents[1]
        script = r'''
const fs=require('fs');const i=require('./static/localization.js');
const catalogs=Object.fromEntries(['pl','en','uk'].map(locale=>[locale,JSON.parse(fs.readFileSync('./static/locales/'+locale+'.json','utf8'))]));
const output={};for(const locale of ['pl','en','uk']){
 output[locale]={counts:[1,2,5,12,21,22,1.5].map(count=>i.translate(catalogs,locale,'reports.count',{},count)),
 number:i.formatNumber(12345.6,locale),date:i.formatDate('2026-12-14T12:00:00Z',locale,{timeZone:'UTC'})};
}catalogs.pl['test.interpolation']='Value {value}';
output.interpolation=i.translate(catalogs,'pl','test.interpolation',{value:'<img src=x onerror=alert(1)>'});
delete catalogs.en['reports.count'];output.fallback=i.translate(catalogs,'en','reports.count',{},5);
console.log(JSON.stringify(output));'''
        data=json.loads(subprocess.check_output([executable,'-e',script],cwd=root,encoding='utf-8'))
        for locale in language.LOCALES:
            for index,count in enumerate((1,2,5,12,21,22,1.5)):
                value=language.catalog(locale)['reports.count'][language.plural(locale,count)]
                self.assertTrue(data[locale]['counts'][index].endswith(value.split('}',1)[1]))
        self.assertEqual(data['en']['number'],'12,345.6')
        self.assertIn(',',data['pl']['number']);self.assertIn(',',data['uk']['number'])
        self.assertEqual(data['en']['date'],'14/12/2026')
        self.assertEqual(data['pl']['date'],'14.12.2026')
        self.assertEqual(data['uk']['date'],'14.12.2026')
        self.assertEqual(data['fallback'],'5 zgłoszeń')
        self.assertEqual(data['interpolation'],'Value <img src=x onerror=alert(1)>')
