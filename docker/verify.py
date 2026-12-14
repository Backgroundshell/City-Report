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

    def snapshot(connection):
        tables = [row['table_name'] for row in connection.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema=current_schema() AND table_type='BASE TABLE' ORDER BY table_name")]
        return {name:sorted(json.dumps(dict(row),sort_keys=True,default=str)
                for row in connection.execute('SELECT * FROM '+name)) for name in tables}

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
                administrator = dict(connection.execute('SELECT * FROM users WHERE id=1').fetchone())
                case = app.city.create_case(connection,administrator,{'report_id':1,'department':'roads',
                    'subject':'Migration fixture','body':'Synthetic saved message'},app.now())
                app.city.add_message(connection,case['id'],administrator,
                    {'direction':'incoming','body':'Synthetic saved reply'},app.now())
                before = snapshot(connection)
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(lambda _:app.init_db(),range(4)))
            assert sum(result['applied'] == expected_versions for result in results) == 1
            with closing(connect()) as connection:
                after = snapshot(connection)
                assert len(after.pop('schema_migrations')) == len(plan)
                assert after == before, 'Legacy rows changed during the PostgreSQL upgrade'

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


if __name__ == "__main__":
    main()
    verify_registration()
    verify_proxy_origin_and_headers()
    verify_migrations()
