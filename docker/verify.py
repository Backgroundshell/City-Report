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


if __name__ == "__main__":
    main()
