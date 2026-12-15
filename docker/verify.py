"""Verify the running three-service stack. Run inside the backend container."""
import http.cookiejar
import json
import os
import urllib.error
import urllib.request
import uuid

import app


def main():
    client = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
    )

    def request(path, data=None):
        body = json.dumps(data).encode() if data is not None else None
        response = client.open(urllib.request.Request(
            "http://frontend" + path, data=body,
            headers={"Content-Type": "application/json"},
        ), timeout=10)
        return response.read(), response

    body, response = request("/")
    assert response.url.endswith("/login") and b"login-form" in body
    assert b"function" in request("/app.js")[0]
    request("/api/login", {
        "email": "anna@cityreport.local",
        "password": os.getenv("CITYREPORT_ADMIN_PASSWORD", "CityReportAdmin123!"),
    })
    assert b'id="logout"' in request("/")[0]
    overview = json.loads(request("/api/overview")[0])
    report_id = None
    try:
        result = json.loads(request("/api/reports", {
            "title": "Docker integration check",
            "description": "Temporary integration test report",
            "address": "Krakow",
            "category_id": overview["categories"][0]["id"],
            "latitude": 50.061812345,
            "longitude": 19.938312345,
        })[0])
        report_id = result["id"]
        request(f"/api/reports/{report_id}/priority", {"priority": "high"})
        detail = json.loads(request(f"/api/reports/{report_id}")[0])
        assert detail["priority"] == "high"
        assert abs(detail["latitude"] - 50.061812345) < 1e-9
        case = json.loads(request("/api/city/cases", {
            "report_id": report_id, "department": "roads",
            "subject": "Docker integration", "body": "Test message",
        })[0])
        request(f"/api/city/cases/{case['id']}/messages", {
            "direction": "incoming", "body": "Test response",
        })
        assert len(json.loads(request(f"/api/city/cases/{case['id']}")[0])["messages"]) == 2
        marker = "rollback-" + uuid.uuid4().hex
        try:
            with app.db() as connection:
                connection.execute("INSERT INTO categories(name,color) VALUES(?,?)", (marker, "#123456"))
                raise ValueError("Check transaction rollback")
        except ValueError:
            pass
        assert not app.rows("SELECT id FROM categories WHERE name=?", (marker,))
        request("/api/logout", {})
        try:
            request("/api/overview")
        except urllib.error.HTTPError as error:
            assert error.code == 401
        else:
            raise AssertionError("Logout did not revoke session")
        print("PASS frontend, authentication, PostgreSQL CRUD, priorities, city messages, rollback, logout")
    finally:
        if report_id is not None:
            with app.db() as connection:
                case_ids = [row[0] for row in connection.execute(
                    "SELECT id FROM city_cases WHERE report_id=?", (report_id,)
                )]
                for case_id in case_ids:
                    connection.execute(
                        "DELETE FROM audit_log WHERE entity='city_message' AND entity_id IN "
                        "(SELECT id FROM city_messages WHERE case_id=?)", (case_id,),
                    )
                    connection.execute("DELETE FROM audit_log WHERE entity='city_case' AND entity_id=?", (case_id,))
                connection.execute("DELETE FROM reports WHERE id=?", (report_id,))
                connection.execute("DELETE FROM audit_log WHERE entity='report' AND entity_id=?", (report_id,))


def verify_registration():
    from concurrent.futures import ThreadPoolExecutor
    client = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
    )
    email = "ci-" + uuid.uuid4().hex + "@example.com"
    race_email = "ci-race-" + uuid.uuid4().hex + "@example.com"
    payload = {"name": "CI Resident", "email": email, "password": "CI-resident-password-123!",
               "role": "Administrator"}

    def request(path, data=None):
        body = json.dumps(data).encode() if data is not None else None
        response = client.open(urllib.request.Request(
            "http://frontend" + path, data=body,
            headers={"Content-Type": "application/json"},
        ), timeout=10)
        return response.status, json.loads(response.read()), response.headers

    try:
        status, result, headers = request("/api/register", payload)
        assert status == 202 and set(result) == {'message'}
        assert 'Set-Cookie' not in headers and 'Location' not in headers
        try:
            request('/api/session')
        except urllib.error.HTTPError as error:
            assert error.code == 401
        else:
            raise AssertionError('Registration unexpectedly authenticated the client')
        duplicate_status, duplicate_body, duplicate_headers = request("/api/register", {**payload, "email": email.upper()})
        assert duplicate_status == status and duplicate_body == result
        assert 'Set-Cookie' not in duplicate_headers and 'Location' not in duplicate_headers
        for header in ('Content-Type','Content-Length','Cache-Control'):
            assert duplicate_headers[header] == headers[header]
        try:
            request("/api/login", {"email": email, "password": payload["password"]})
        except urllib.error.HTTPError as error:
            assert error.code==401 and json.loads(error.read())['verification_required']
        else:raise AssertionError('Unverified registration logged in')
        import verification
        from unittest.mock import patch
        from cryptography.fernet import Fernet
        with patch.dict(os.environ,{'CITYREPORT_MAIL_KEY':Fernet.generate_key().decode()}):
            with app.db() as connection:
                verification.issue(connection,email,generator=lambda:'000042')
            with ThreadPoolExecutor(max_workers=4) as executor:
                def consume(_):
                    with app.db() as connection:return verification.consume(connection,email,'000042')
                assert sum(executor.map(consume,range(4)))==1
        request("/api/login", {"email": email, "password": payload["password"]})
        user = request("/api/session")[1]["user"]
        assert user['email'] == email and user['role'] == 'Mieszkaniec'
        assert 'password_hash' not in user
        assert request("/api/overview")[1]["reports"] == []
        request("/api/logout", {})
        def register_variant(value):
            body=json.dumps({**payload,'email':value}).encode()
            with urllib.request.urlopen(urllib.request.Request('http://frontend/api/register',data=body,
                    headers={'Content-Type':'application/json'}),timeout=15) as response:
                return response.status,json.loads(response.read()),response.headers
        variants=(race_email,race_email.upper(),' '+race_email+' ',race_email.title())
        with ThreadPoolExecutor(max_workers=4) as executor:
            outcomes=list(executor.map(register_variant,variants))
        assert all(outcome[0] == 202 and outcome[1] == result and 'Set-Cookie' not in outcome[2] for outcome in outcomes)
        assert len(app.rows('SELECT id FROM users WHERE lower(email)=?',(race_email,))) == 1
        print("PASS PostgreSQL neutral registration, no automatic session, explicit resident login and normalized duplicate races")
    finally:
        with app.db() as connection:
            users = connection.execute("SELECT id FROM users WHERE lower(email) IN (?,?)", (email,race_email)).fetchall()
            for user in users:
                connection.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
                connection.execute("DELETE FROM audit_log WHERE entity='user' AND entity_id=?", (user["id"],))
                connection.execute("DELETE FROM users WHERE id=?", (user["id"],))


def verify_proxy_origin_and_headers():
    request = urllib.request.Request('http://frontend/api/login',
        data=json.dumps({'email':'anna@cityreport.local',
                         'password':os.getenv('CITYREPORT_ADMIN_PASSWORD','CityReportAdmin123!')}).encode(),
        headers={'Content-Type':'application/json','Host':'frontend:8080','Origin':'http://frontend:8080'})
    with urllib.request.urlopen(request,timeout=10) as response:
        assert response.status == 200
        assert response.headers['X-Content-Type-Options'] == 'nosniff'
        cookie = response.headers['Set-Cookie'].split(';',1)[0]
    for report_id in (0,2147483648,9223372036854775808):
        try:
            urllib.request.urlopen(urllib.request.Request('http://frontend/api/reports/'+str(report_id),
                headers={'Cookie':cookie}),timeout=10)
        except urllib.error.HTTPError as error:
            assert error.code == 404
        else:
            raise AssertionError('An invalid or nonexistent report ID was accepted')
    for path in ('/.env','/server.key','/snapshot.db','/_pages/index.html'):
        try:
            urllib.request.urlopen('http://frontend'+path,timeout=10)
        except urllib.error.HTTPError as error:
            assert error.code == 404
        else:
            raise AssertionError('Sensitive or internal resource was exposed')
    print('PASS forwarded host port, same-origin login, response headers, sensitive resource denial')


def verify_migrations():
    """Use a separate synthetic schema, never the application's existing rows."""
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import closing
    from unittest.mock import patch
    import hashlib
    import database

    schema = 'migration_fixture_' + uuid.uuid4().hex
    assert schema.startswith('migration_fixture_') and schema.replace('_','').isalnum()
    with closing(app.db()) as connection, connection:
        connection.execute('CREATE SCHEMA '+schema)

    def connect():
        connection = database.Connection(os.environ['DATABASE_URL'])
        connection.execute('SET search_path TO '+schema)
        connection.commit()
        return connection

    def snapshot(connection, columns=None):
        tables = [row['table_name'] for row in connection.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema=current_schema() AND table_type='BASE TABLE' ORDER BY table_name")]
        return {name:sorted(json.dumps(dict(row),sort_keys=True,default=str)
                for row in connection.execute('SELECT '+(','.join(columns[name]) if columns and name in columns else '*')+' FROM '+name)) for name in tables}

    try:
        with patch.object(app,'db',side_effect=connect):
            plan = app.migration_registry()
            expected_versions = [migration.version for migration in plan]
            future_version = len(plan)+1
            # A populated pre-ledger application, including real image bytes in
            # the data URL field, sessions and city correspondence.
            with closing(connect()) as connection, connection:
                app._initialize_data(connection)
                photo = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNoaGgAAAMEAYFL09IQAAAAAElFTkSuQmCC'
                connection.execute('UPDATE reports SET photo_data=?,photo_name=? WHERE id=1',(photo,'fixture.png'))
                connection.execute("INSERT INTO sessions VALUES('synthetic-migration-session',2,2000000000)")
                # Construct genuinely pre-feature correspondence, without calling
                # newer writers that require columns absent from the legacy DB.
                case_id = connection.execute('''INSERT INTO city_cases(report_id,department,subject,status,created_by,created_at,updated_at)
                    VALUES(1,'roads','Migration fixture','in_progress',1,?,?)''', (app.now(),app.now())).lastrowid
                for direction, body in (('outgoing','Synthetic saved message'),('incoming','Synthetic saved reply')):
                    connection.execute('''INSERT INTO city_messages(case_id,author_id,department,direction,body,created_at)
                        VALUES(?,1,'roads',?,?,?)''', (case_id,direction,body,app.now()))
                app.log_event(connection,'CREATE','city_case',case_id,'Original legacy case')
                before = snapshot(connection)
                original_columns = {name:[row[1] for row in connection.execute('PRAGMA table_info('+name+')')] for name in before}
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(lambda _:app.init_db(),range(4)))
            assert sum(result['applied'] == expected_versions for result in results) == 1
            with closing(connect()) as connection:
                after = snapshot(connection,original_columns)
                assert len(after.pop('schema_migrations')) == len(plan)
                assert set(after)==set(before)|{'report_events','attachments','attachment_capacity','report_read_receipts','mail_state','mail_outbox','email_verifications','external_identities','oauth_states','password_recovery'}, 'Unexpected table inventory after feature migration'
                assert connection.execute('SELECT COUNT(*) FROM attachments').fetchone()[0]==0
                assert connection.execute('SELECT COUNT(*) FROM attachment_capacity').fetchone()[0]==1
                assert {name:after[name] for name in before} == before, 'Legacy rows changed during the PostgreSQL upgrade'
                assert all(row['locale']=='pl' and row['locale_explicit']==0
                           for row in connection.execute('SELECT locale,locale_explicit FROM users'))
                assert connection.execute('SELECT status_code FROM reports WHERE id=1').fetchone()['status_code']=='in_progress'
                connection.execute("UPDATE reports SET status='Rozwiązane' WHERE id=1")
                assert connection.execute('SELECT status_code FROM reports WHERE id=1').fetchone()['status_code']=='resolved'
                connection.rollback()
                baselines = list(connection.execute('SELECT * FROM report_events'))
                assert len(baselines)==2
                assert all(event['event_type']=='baseline' and event['actor_role']=='legacy'
                           and event['actor_ref'] is None for event in baselines)
                for event in connection.execute('SELECT * FROM audit_log'):
                    assert event['actor_kind']=='legacy' and event['actor_id'] is None and event['actor_ref'] is None
                    assert event['event_code']=='legacy' and event['context_json']=='{}'

                def failure(session):
                    session.execute('CREATE TABLE unfinished(id INTEGER PRIMARY KEY)')
                    session.execute("UPDATE reports SET title='should roll back'")
                    raise ValueError('Synthetic controlled failure')

                before = snapshot(connection)
                connection.commit()
                try:
                    database.migrate(connection,plan+(database.Migration(future_version,'controlled-failure',failure,1,
                        checksum=hashlib.sha256(b'postgres-rollback-fixture-v1').hexdigest()),))
                except database.MigrationError:
                    pass
                else:
                    raise AssertionError('The controlled PostgreSQL migration did not fail')
                assert snapshot(connection) == before
                connection.commit()

                def expand(session):
                    session.execute('CREATE TABLE future_fixture(id INTEGER PRIMARY KEY, report_id INTEGER REFERENCES reports(id), content TEXT)')
                    session.execute("INSERT INTO future_fixture VALUES(1,1,'future synthetic data')")

                expanded = plan+(database.Migration(future_version,'future-fixture',expand,1,
                    checksum=hashlib.sha256(b'postgres-expand-fixture-v1').hexdigest()),)
                assert database.migrate(connection,expanded)['applied'] == [future_version]
                assert app.init_db()['version'] == future_version
                assert database.migrate(connection,plan)['applied'] == []

                def contract(session):
                    session.execute('ALTER TABLE future_fixture ADD COLUMN detail TEXT')

                database.migrate(connection,expanded+(database.Migration(future_version+1,'contract-fixture',contract,future_version+1,
                    checksum=hashlib.sha256(b'postgres-contract-fixture-v1').hexdigest()),))
                before = snapshot(connection)
                connection.commit()
                try:
                    app.init_db()
                except database.MigrationError:
                    pass
                else:
                    raise AssertionError('An incompatible old application was allowed to start')
                assert snapshot(connection) == before
        print('PASS PostgreSQL legacy/repeated/concurrent migrations, data and DDL rollback, expand/contract compatibility')
    finally:
        with closing(database.Connection(os.environ['DATABASE_URL'])) as connection, connection:
            connection.execute('DROP SCHEMA '+schema+' CASCADE')


def verify_audit_identity():
    """HTTP mutations against a private PostgreSQL schema with synthetic actors."""
    from contextlib import closing
    from datetime import datetime
    import http.client
    import threading
    from unittest.mock import patch
    import database

    schema = 'audit_fixture_' + uuid.uuid4().hex
    with closing(app.db()) as connection, connection:
        connection.execute('CREATE SCHEMA '+schema)

    def connect():
        connection = database.Connection(os.environ['DATABASE_URL'])
        connection.execute('SET search_path TO '+schema)
        connection.commit()
        return connection

    def request(method, path, data=None, cookie=None, language=None):
        headers = {'Content-Type':'application/json'}
        if language:
            headers['X-CityReport-Language'] = language
        if cookie:
            headers['Cookie'] = cookie
        connection = http.client.HTTPConnection(*server.server_address,timeout=10)
        try:
            connection.request(method,path,json.dumps(data) if data is not None else None,headers)
            response = connection.getresponse()
            return response.status,dict(response.getheaders()),json.loads(response.read())
        finally:
            connection.close()

    def login(email, password):
        status, headers, body = request('POST','/api/login',{'email':email,'password':password})
        assert status==200, body
        return headers['Set-Cookie'].split(';',1)[0]

    try:
        with patch.object(app,'db',side_effect=connect):
            app.init_db()
            with closing(connect()) as connection, connection:
                second_id = connection.execute('''INSERT INTO users(name,email,role,password_hash)
                    SELECT 'Synthetic second admin','second@example.invalid','Administrator',password_hash FROM users WHERE id=1''').lastrowid
            server = app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
            thread = threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                first = login('anna@cityreport.local',os.getenv('CITYREPORT_ADMIN_PASSWORD','CityReportAdmin123!'))
                second = login('second@example.invalid',os.getenv('CITYREPORT_ADMIN_PASSWORD','CityReportAdmin123!'))
                resident = login('jan@cityreport.local',os.getenv('CITYREPORT_RESIDENT_PASSWORD','CityReport123!'))
                before_time = datetime.fromisoformat(app.now())
                assert request('POST','/api/reports/1/status',{'status':'Nowe','actor_id':2,'created_at':'1900-01-01'},first)[0]==200
                status, _, case = request('POST','/api/city/cases',{
                    'report_id':1,'department':'roads','subject':'Private fixture subject','body':'Private fixture message'},first)
                assert status==201
                path = '/api/city/cases/'+str(case['id'])
                assert request('POST',path+'/messages',{'direction':'incoming','body':'Private fixture response','actor_id':1},second)[0]==201
                assert request('POST',path+'/settings',{'department':'lighting','status':'resolved'},second)[0]==200
                assert request('POST','/api/reports/1/priority',{'priority':'high'},second)[0]==200
                events = request('GET','/api/overview',cookie=second)[2]['events']
                for code, actor in (('city.case_created',1),('city.message_created',second_id),('report.status_changed',second_id),('report.priority_changed',second_id)):
                    event = next(event for event in events if event['event_code']==code)
                    assert event['actor_id']==actor and event['actor_ref']==actor and event['actor_kind']=='user'
                    assert event['context']['report_id']==1
                    timestamp = datetime.fromisoformat(event['created_at'])
                    assert timestamp.utcoffset().total_seconds()==0 and before_time<=timestamp<=datetime.fromisoformat(app.now())
                assert 'Private fixture' not in json.dumps(events)
                assert any(event['actor_kind']=='system' for event in events)
                assert request('GET','/api/overview',cookie=resident)[2]['events']==[]
                assert request('POST','/api/reports/1/status',{'status':'Nowe'},resident)[0]==403
                assert request('POST',path+'/messages',{'direction':'incoming','body':'Denied'},resident)[0]==403
                # A database failure after the business write must undo both
                # that write and any earlier event in the same transaction.
                tables = ('reports','city_cases','city_messages','audit_log')
                before = {name:app.rows('SELECT * FROM '+name+' ORDER BY id') for name in tables}
                with closing(connect()) as connection, connection:
                    connection.execute("CREATE FUNCTION reject_audit_fixture() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'synthetic audit failure'; END; $$")
                    connection.execute('CREATE TRIGGER reject_audit_fixture BEFORE INSERT ON audit_log FOR EACH ROW EXECUTE FUNCTION reject_audit_fixture()')
                for route, data in (('/api/reports/1/status',{'status':'W toku'}),
                                    (path+'/messages',{'direction':'outgoing','body':'Rollback fixture'}),
                                    ('/api/reports/1/priority',{'priority':'critical'})):
                    assert request('POST',route,data,first)[0]==400
                    assert {name:app.rows('SELECT * FROM '+name+' ORDER BY id') for name in tables}==before
                with closing(connect()) as connection, connection:
                    connection.execute('DROP TRIGGER reject_audit_fixture ON audit_log')
                app.init_db()
                assert request('GET','/api/overview',cookie=first)[2]['events']==events
                # Both reads and explicit diagnostics keep the provider private;
                # navigation reads never cause a network request.
                import io
                with patch.dict(os.environ,{'GEMINI_API_KEY':'synthetic-status-key'}), patch.object(app,'_gemini_status',{}), patch.object(
                        app.urllib.request,'urlopen',return_value=io.BytesIO(b'{"choices":[{"message":{"content":"OK"}}]}')) as provider:
                    assert request('GET','/api/ai/status',cookie=first)[2]['availability']=='unchecked'
                    assert request('POST','/api/ai/check',{},resident)[0]==403
                    checked = request('POST','/api/ai/check',{},first)[2]
                    assert checked['availability']=='available' and checked['checked_at'].endswith('+00:00')
                    assert 'synthetic-status-key' not in json.dumps(checked)
                    assert provider.call_args.kwargs['timeout']==10
                    for _ in range(3):
                        assert request('GET','/api/ai/status',cookie=second)[2]==checked
                    provider.assert_called_once()
                with patch.dict(os.environ,{'GEMINI_API_KEY':''}), patch.object(app.urllib.request,'urlopen') as provider:
                    assert request('POST','/api/ai/check',{},first)[2]['availability']=='unconfigured'
                    provider.assert_not_called()


                # The resident conversation is a separate, ownership-scoped
                # timeline; all author fields come from these authenticated users.
                from concurrent.futures import ThreadPoolExecutor
                with closing(connect()) as connection, connection:
                    connection.execute('''INSERT INTO users(name,email,role,password_hash)
                        SELECT 'Synthetic other resident','other@example.invalid','Mieszkaniec',password_hash FROM users WHERE id=2''')
                other = login('other@example.invalid',os.getenv('CITYREPORT_RESIDENT_PASSWORD','CityReport123!'))
                history_path, message_path = '/api/reports/1/history','/api/reports/1/messages'
                assert request('GET',history_path)[0]==401
                assert request('GET',history_path,cookie=other)[0]==404
                assert request('POST',message_path,{'body':'denied','request_id':str(uuid.uuid4())},other)[0]==404
                assert request('POST',message_path,{'body':'forged','request_id':str(uuid.uuid4()),'status':'new'},resident)[0]==403
                status_before = app.rows('SELECT status FROM reports WHERE id=1')[0]['status']
                result = request('POST',message_path,{'body':'<b>Private resident fixture</b>',
                    'request_id':str(uuid.uuid4()),'actor_ref':1,'role':'Administrator','created_at':'1900-01-01'},resident)
                assert result[0]==201
                assert app.rows('SELECT status FROM reports WHERE id=1')[0]['status']==status_before
                message_id = result[2]['id']
                combined = request('POST',message_path,{'body':'Private administrator fixture','type':'progress',
                    'status':'in_progress','request_id':str(uuid.uuid4())},first)
                assert combined[0]==201
                assert app.rows('SELECT status FROM reports WHERE id=1')[0]['status']=='W toku'
                assert request('GET',path,cookie=first)[2]['status']=='in_progress'
                retry_payload = {'body':'Private idempotent fixture','request_id':str(uuid.uuid4())}
                with ThreadPoolExecutor(max_workers=4) as pool:
                    retried = list(pool.map(lambda _:request('POST',message_path,retry_payload,first),range(4)))
                assert sorted(result[0] for result in retried)==[200,200,200,201]
                assert len({result[2]['id'] for result in retried})==1
                assert request('POST',message_path,{**retry_payload,'body':'changed'},first)[0]==409
                history, cursor = [], None
                while True:
                    page = request('GET',history_path+'?limit=2'+('&after='+str(cursor) if cursor else ''),cookie=resident)[2]
                    history.extend(page['events'])
                    cursor = page['next_cursor']
                    if cursor is None:
                        break
                assert [(event['created_at'],event['id']) for event in history]==sorted((event['created_at'],event['id']) for event in history)
                assert len({event['id'] for event in history})==len(history)
                authored = next(event for event in history if event['id']==message_id)
                assert authored['actor_ref']==2 and authored['actor_role']=='resident'
                assert authored['body']=='<b>Private resident fixture</b>' and authored['attachments']==[]
                changed = next(event for event in history if event['related_event_id']==combined[2]['id'])
                assert changed['new_status']=='in_progress' and changed['actor_role']=='administrator'
                assert 'Private resident fixture' not in json.dumps(app.rows('SELECT * FROM audit_log'))
                tables = ('reports','report_events','audit_log','city_cases','city_messages')
                before_history = {name:app.rows('SELECT * FROM '+name+' ORDER BY id') for name in tables}
                with closing(connect()) as connection, connection:
                    connection.execute("""CREATE FUNCTION reject_report_history() RETURNS trigger LANGUAGE plpgsql AS $$
                        BEGIN IF NEW.event_type='status_changed' THEN RAISE EXCEPTION 'synthetic history failure'; END IF; RETURN NEW; END; $$""")
                    connection.execute('CREATE TRIGGER reject_report_history BEFORE INSERT ON report_events FOR EACH ROW EXECUTE FUNCTION reject_report_history()')
                assert request('POST',message_path,{'body':'Rollback combined fixture',
                    'request_id':str(uuid.uuid4()),'status':'resolved'},first)[0]==400
                assert {name:app.rows('SELECT * FROM '+name+' ORDER BY id') for name in tables}==before_history
                with closing(connect()) as connection, connection:
                    connection.execute('DROP TRIGGER reject_report_history ON report_events')
                app.init_db()
                assert request('GET',history_path,cookie=resident)[2]['events']==history
                # Account preferences are owned, atomic and visible to another
                # session; localized labels never replace user-authored fields.
                resident_again = login('jan@cityreport.local',os.getenv('CITYREPORT_RESIDENT_PASSWORD','CityReport123!'))
                original_content = app.rows('SELECT id,user_id,title,description,photo_data,status FROM reports ORDER BY id')
                roles = app.rows('SELECT id,role FROM users ORDER BY id')
                assert request('POST','/api/preferences/language',{'locale':'en'})[0]==401
                assert request('POST','/api/preferences/language',{'locale':'de'},resident)[0]==400
                assert request('POST','/api/preferences/language',{'locale':'uk','user_id':1},resident)[0]==200
                assert request('GET','/api/session',cookie=resident_again)[2]['user']['locale']=='uk'
                assert app.rows('SELECT locale FROM users WHERE id=1')[0]['locale']=='pl'
                localized = request('GET','/api/overview',cookie=resident_again)[2]
                assert localized['locale']=='uk' and localized['reports'][0]['status_label']
                english = request('GET','/api/reports/1',cookie=resident,language='en')[2]
                assert english['status_code']=='in_progress' and english['status_label']=='In progress'
                app.init_db()
                assert request('GET','/api/session',cookie=resident_again)[2]['user']['locale']=='uk'
                assert app.rows('SELECT id,user_id,title,description,photo_data,status FROM reports ORDER BY id')==original_content
                assert app.rows('SELECT id,role FROM users ORDER BY id')==roles
                with closing(connect()) as connection, connection:
                    connection.execute('CREATE TRIGGER reject_locale_audit BEFORE INSERT ON audit_log FOR EACH ROW EXECUTE FUNCTION reject_audit_fixture()')
                assert request('POST','/api/preferences/language',{'locale':'en'},resident)[0]==400
                assert request('GET','/api/session',cookie=resident_again)[2]['user']['locale']=='uk'
                with closing(connect()) as connection, connection:
                    connection.execute('DROP TRIGGER reject_locale_audit ON audit_log')
                assert request('POST','/api/preferences/language',{'locale':'en'},resident)[0]==200
                own_list=request('GET','/api/reports?sort=activity',cookie=resident)[2]
                assert own_list['total']==2 and all(row['user_id']==2 for row in own_list['reports'])
                assert own_list['reports'][0]['id']==1
                assert not any('photo_data' in row for row in own_list['reports'])
                assert request('GET','/api/reports?q=Private%20resident%20fixture',cookie=other)[2]['total']==0
                assert request('GET','/api/reports/1/thumbnail',cookie=other)[0]==404
                assert request('GET','/api/reports?user_id=2',cookie=other)[0]==400
                version=app.rows('SELECT status_version FROM reports WHERE id=1')[0]['status_version']
                assert request('POST','/api/reports/1/status',{'status':'rejected','reason':'  '},first)[0]==400
                reason='<b>Outside city remit</b>'
                payload={'status':'rejected','reason':reason,'expected_status_version':version}
                with ThreadPoolExecutor(max_workers=2) as pool:
                    rejected=list(pool.map(lambda _:request('POST','/api/reports/1/status',payload,first),range(2)))
                assert sorted(result[0] for result in rejected)==[200,409]
                detail=request('GET','/api/reports/1',cookie=resident)[2]
                assert detail['status_code']=='rejected' and detail['status_version']==version+1
                saved_reason=request('GET',history_path,cookie=resident)[2]['events'][-1]
                assert saved_reason['body']==reason and saved_reason['actor_ref']==1 and saved_reason['new_status']=='rejected'
                assert reason not in json.dumps(app.rows('SELECT * FROM audit_log'))
                assert request('POST',path+'/settings',{'department':'roads','status':'resolved'},first)[0]==409
                assert request('POST','/api/reports/1/status',{'status':'in_progress'},first)[0]==200
                before_rejection={name:app.rows('SELECT * FROM '+name+' ORDER BY id') for name in tables}
                with closing(connect()) as connection,connection:
                    connection.execute('CREATE TRIGGER reject_status_fixture BEFORE INSERT ON report_events FOR EACH ROW EXECUTE FUNCTION reject_report_history()')
                assert request('POST','/api/reports/1/status',{'status':'rejected','reason':'Rollback'},first)[0]==400
                assert {name:app.rows('SELECT * FROM '+name+' ORDER BY id') for name in tables}==before_rejection
                with closing(connect()) as connection,connection:
                    connection.execute('DROP TRIGGER reject_status_fixture ON report_events')
                with closing(connect()) as connection:
                    try:database.migration_status(connection,app.migration_registry()[:4])
                    except database.MigrationError:pass
                    else:raise AssertionError('An older writer bypassed rejection-policy preflight')
                import attachment_store
                import tempfile
                from pathlib import Path
                with tempfile.TemporaryDirectory() as directory:
                    clock=[100]
                    store=attachment_store.Store(Path(directory)/'objects',app_quota=100,user_quota=100,
                        max_file=100,min_free=0,free_space=lambda:10000,ttl=10,clock=lambda:clock[0])
                    actor={'id':2,'role':'Mieszkaniec'}
                    blob=b'private synthetic evidence'
                    staged=store.stage(connect,actor,1,io.BytesIO(blob),len(blob),'fixture.txt','text/plain',validator=lambda *args:None)
                    message=request('POST',message_path,{'body':'Synthetic evidence message','request_id':str(uuid.uuid4())},resident)
                    assert message[0]==201
                    with closing(connect()) as connection,connection:
                        store.link(connection,[staged['id']],actor,1,message[2]['id'])
                    def reserve(actor_id):
                        try:
                            with closing(connect()) as connection,connection:
                                return store.reserve(connection,{'id':actor_id,'role':'Administrator' if actor_id==1 else 'Mieszkaniec'},1,70,'quota.txt','text/plain')
                        except attachment_store.StorageError as error:return error.status
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        reserved=list(pool.map(reserve,(1,2)))
                    assert sum(isinstance(value,str) for value in reserved)==1 and 507 in reserved
                    clock[0]=111
                    assert store.cleanup(connect)==1
                    assert store.metadata(connect,staged['id'])['status']=='linked'
                    with store.open(staged['id']) as source:assert source.read()==blob
                with closing(connect()) as connection:
                    try:
                        database.migration_status(connection,app.migration_registry()[:2])
                    except database.MigrationError:
                        pass
                    else:
                        raise AssertionError('An older history-free writer passed compatibility preflight')
                with closing(connect()) as connection:
                    try:
                        database.migration_status(connection,app.migration_registry()[:1])
                    except database.MigrationError:
                        pass
                    else:
                        raise AssertionError('An older unattributed audit writer passed compatibility preflight')
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
        print('PASS PostgreSQL audit actors, UTC/context, privacy, resident denial, atomic failure, restart persistence and older-writer gate')
        print('PASS PostgreSQL owned report history, immutable roles, pagination, concurrent idempotency, combined status/city/audit rollback and restart')
        print('PASS PostgreSQL generated status codes, owned cross-session languages, localized labels, content preservation and atomic preference rollback')
        print('PASS PostgreSQL owned resident list, activity sorting, private search, preview authorization and image-free payloads')
        print('PASS PostgreSQL rejection reasons, concurrent status versions, private history, city-policy guard and atomic rollback')
        print('PASS PostgreSQL private blob staging, atomic ownership links, cross-user quota races, expiry and linked-file preservation')
    finally:
        with closing(database.Connection(os.environ['DATABASE_URL'])) as connection, connection:
            connection.execute('DROP SCHEMA '+schema+' CASCADE')


def verify_mail_outbox():
    from concurrent.futures import ThreadPoolExecutor
    from unittest.mock import patch
    from cryptography.fernet import Fernet
    import mail_delivery as mail
    marker='integration-mail:'+uuid.uuid4().hex
    class Collector:
        messages=[]
        def deliver(self,payload,message_id):self.messages.append((payload,message_id))
    collector=Collector()
    with patch.dict(os.environ,{'CITYREPORT_MAIL_KEY':Fernet.generate_key().decode()}):
        try:
            def enqueue(_):
                with app.db() as connection:
                    return mail.enqueue(connection,marker,'synthetic@example.invalid','Fixture','Synthetic only')
            with ThreadPoolExecutor(max_workers=4) as executor:
                assert len(set(executor.map(enqueue,range(4))))==1
            # Only this test process has the key; no SMTP transport is constructed.
            with ThreadPoolExecutor(max_workers=3) as executor:
                list(executor.map(lambda _:mail.run_batch(app.db,transport=collector,limit=20),range(3)))
            assert len([item for item in collector.messages if item[0]['subject']=='Fixture'])==1
            row=app.rows('SELECT status,payload FROM mail_outbox WHERE dedupe_key=?',(marker,))[0]
            assert row['status']=='delivered' and row['payload'] is None
            print('PASS PostgreSQL concurrent encrypted outbox deduplication, worker lease and payload erasure')
        finally:
            with app.db() as connection:connection.execute('DELETE FROM mail_outbox WHERE dedupe_key=?',(marker,))


def verify_password_recovery():
    import re
    from contextlib import closing
    from unittest.mock import patch
    from cryptography.fernet import Fernet
    import credentials, mail_delivery
    with patch.dict(os.environ,{'CITYREPORT_MAIL_KEY':Fernet.generate_key().decode()}):
        with closing(app.db()) as connection:
            try:
                account=connection.execute('SELECT email,password_hash FROM users WHERE id=2').fetchone()
                credentials.request_recovery(connection,account['email'],'en')
                payload=connection.execute("SELECT payload FROM mail_outbox WHERE kind='security' ORDER BY id DESC LIMIT 1").fetchone()[0]
                token=re.search(r'[A-Za-z0-9_-]{43}',json.loads(mail_delivery.cipher().decrypt(payload.encode()))['text']).group()
                assert credentials.recover(connection,account['email'],token,'SyntheticRecovery123!',hash_password=app.hash_password)
                assert not credentials.recover(connection,account['email'],token,'SyntheticRecovery456!',hash_password=app.hash_password)
                assert connection.execute('SELECT COUNT(*) FROM sessions WHERE user_id=2').fetchone()[0]==0
            finally:connection.rollback()
    print('PASS PostgreSQL encrypted recovery, single use and session revocation; fixture transaction rolled back')


if __name__ == "__main__":
    main()
    verify_registration()
    verify_proxy_origin_and_headers()
    verify_migrations()
    verify_audit_identity()
    verify_mail_outbox()
    verify_password_recovery()
    # Exercise the actual narrowly scoped Nginx upload path and PG link transaction.
    client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def attachment_request(path,data=None,headers=None):
        response=client.open(urllib.request.Request('http://frontend'+path,data=data,headers=headers or {}),timeout=15)
        with response:return response.status,response.headers,response.read()
    attachment_request('/api/login',json.dumps({'email':'anna@cityreport.local',
        'password':os.getenv('CITYREPORT_ADMIN_PASSWORD','CityReportAdmin123!')}).encode(),{'Content-Type':'application/json'})
    report=None
    try:
        categories=json.loads(attachment_request('/api/overview')[2])['categories']
        report=json.loads(attachment_request('/api/reports',json.dumps({'title':'Attachment transport fixture',
            'description':'Synthetic evidence','address':'Fixture','category_id':categories[0]['id']}).encode(),{'Content-Type':'application/json'})[2])['id']
        item=json.loads(attachment_request(f'/api/reports/{report}/attachments',b'private integration evidence',
            {'Content-Type':'text/plain','X-Filename':'fixture.txt'})[2])
        attachment_request(f'/api/reports/{report}/messages',json.dumps({'body':'Evidence caption',
            'request_id':str(uuid.uuid4()),'attachments':[item['id']]}).encode(),{'Content-Type':'application/json'})
        code,headers,body=attachment_request('/api/attachments/'+item['id'],headers={'Range':'bytes=0-6'})
        assert code==206 and body==b'private' and headers['X-Content-Type-Options']=='nosniff'
        assert json.loads(attachment_request(f'/api/reports/{report}/history')[2])['events'][-1]['attachments']==[item]
        print('PASS Nginx binary attachment upload, PostgreSQL atomic link, private range delivery and history metadata')
    finally:
        if report is not None:
            with app.db() as connection:
                connection.execute("DELETE FROM audit_log WHERE entity='report' AND entity_id=?",(report,))
                connection.execute('DELETE FROM reports WHERE id=?',(report,))
            app.attachment_storage().cleanup(app.db)
    def receipt_json(path,data=None):
        return json.loads(attachment_request(path,json.dumps(data).encode() if data is not None else None,
            {'Content-Type':'application/json'})[2])
    def receipt_login(admin):
        receipt_json('/api/login',{'email':'anna@cityreport.local' if admin else 'jan@cityreport.local',
            'password':os.getenv('CITYREPORT_ADMIN_PASSWORD','CityReportAdmin123!') if admin else os.getenv('CITYREPORT_RESIDENT_PASSWORD','CityReport123!')})
    receipt_report=None
    try:
        receipt_login(False)
        categories=receipt_json('/api/overview')['categories']
        receipt_report=receipt_json('/api/reports',{'title':'Unread dashboard fixture','description':'Synthetic',
            'address':'Fixture','category_id':categories[0]['id']})['id']
        receipt_login(True)
        message=receipt_json(f'/api/reports/{receipt_report}/messages',{'body':'Synthetic admin reply','request_id':str(uuid.uuid4())})
        receipt_login(False)
        summary=receipt_json('/api/resident/dashboard')
        assert next(row['unread_count'] for row in summary['unread_reports'] if row['id']==receipt_report)==1
        receipt_json(f'/api/reports/{receipt_report}/read',{'event_ids':[message['id']]})
        assert all(row['id']!=receipt_report for row in receipt_json('/api/resident/dashboard')['unread_reports'])
        print('PASS PostgreSQL persisted exact-ID receipts and bounded private resident dashboard')
    finally:
        if receipt_report is not None:
            with app.db() as connection:
                connection.execute("DELETE FROM audit_log WHERE entity='report' AND entity_id=?",(receipt_report,))
                connection.execute('DELETE FROM reports WHERE id=?',(receipt_report,))
