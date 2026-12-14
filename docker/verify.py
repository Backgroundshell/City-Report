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


if __name__ == "__main__":
    main()
    verify_registration()
    verify_proxy_origin_and_headers()
