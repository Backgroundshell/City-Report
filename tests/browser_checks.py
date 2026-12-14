"""UI regression suite using a temporary SQLite database and mocked Gemini.

Run separately with Python and Playwright installed. No production services change.
"""
import gc
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app
from playwright.sync_api import sync_playwright


def image_fixture():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    pixels = b"".join(b"\0" + bytes((130, 140, 150)) * 80 for _ in range(60))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 80, 60, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))


class InterfaceChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.environment = patch.dict(os.environ, {
            "DATABASE_URL":"", "CITYREPORT_FRONTEND":"", "GEMINI_API_KEY":"browser-only-fake-key",
            "CITYREPORT_ADMIN_PASSWORD":"CityReportAdmin123!", "CITYREPORT_RESIDENT_PASSWORD":"CityReport123!",
        })
        cls.environment.start()
        cls.database = patch.object(app, "DB_PATH", Path(cls.temp.name) / "browser.db")
        cls.database.start()
        app.init_db()
        cls.images = []
        cls.vision_error = False
        def provider(request, **kwargs):
            if not request.full_url.startswith(app.GEMINI_BASE_URL):
                raise AssertionError("Unexpected upstream request")
            data = json.loads(request.data)
            for message in data["messages"]:
                if isinstance(message["content"], list):
                    cls.images.extend(part["image_url"]["url"] for part in message["content"] if part["type"] == "image_url")
            if cls.vision_error:
                raise urllib.error.HTTPError(request.full_url, 429, "private provider detail", {}, io.BytesIO(b"private"))
            return io.BytesIO(json.dumps({"choices":[{"message":{"content":"Uszkodzona nawierzchnia wymaga naprawy."},
                                                     "finish_reason":"stop"}]}).encode())
        cls.upstream = patch.object(app.urllib.request, "urlopen", side_effect=provider)
        cls.upstream.start()
        cls.locations = patch.object(app, "lookup_location", return_value=[
            {"address":"Test location", "latitude":50.07, "longitude":19.95}
        ])
        cls.locations.start()
        cls.server = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:" + str(cls.server.server_port)
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.locations.stop()
        cls.upstream.stop()
        cls.database.stop()
        cls.environment.stop()
        gc.collect()
        cls.temp.cleanup()

    def setUp(self):
        self.contexts = []
        self.errors = []
        self.screenshots = set()

    def tearDown(self):
        for context in self.contexts:
            context.close()
        self.assertEqual(self.errors, [])

    def login(self, role="admin", width=1440, route=""):
        mobile = width < 650
        context = self.browser.new_context(viewport={"width":width,"height":900},
                                           is_mobile=mobile, has_touch=mobile)
        self.contexts.append(context)
        context.route("**/tile.openstreetmap.org/**", lambda route: route.fulfill(
            body=image_fixture(), content_type="image/png"))
        page = context.new_page()
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.goto(self.base + "/login" + route)
        page.locator("#email").fill("anna@cityreport.local" if role == "admin" else "jan@cityreport.local")
        page.locator("#password").fill("CityReportAdmin123!" if role == "admin" else "CityReport123!")
        page.locator("#login-submit").click()
        page.wait_for_function("document.body.dataset.view && !document.body.classList.contains('auth-pending')")
        return page

    def navigate(self, page, name):
        toggle = page.locator("#navigation-toggle")
        if toggle.is_visible() and toggle.get_attribute("aria-expanded") != "true":
            toggle.click()
        page.locator('nav[data-role="Administrator"] [data-view="' + name + '"]').click()
        page.wait_for_function("(name) => document.body.dataset.view === name", arg=name)

    def assert_section(self, page, name):
        self.assertEqual(page.locator(".view:not(.hidden)").count(), 1)
        self.assertTrue(page.locator("#view-" + name).is_visible())
        self.assertEqual(page.title(), {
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
                    page.wait_for_function("(name) => document.body.dataset.view === name", arg=name)
                    self.assert_section(page, name)
                page.go_back()
                page.wait_for_function("document.body.dataset.view === 'admin-map'")
                self.assert_section(page, "admin-map")
                self.assertGreater(page.locator("#admin-map").bounding_box()["width"], 200)
                page.go_back()
                page.wait_for_function("document.body.dataset.view === 'admin-reports'")
                self.assert_section(page, "admin-reports")
                page.go_forward()
                page.wait_for_function("document.body.dataset.view === 'admin-map'")
                self.assert_section(page, "admin-map")
                self.navigate(page, "admin")
                page.locator('#view-admin [data-view="admin-reports"]').click()
                page.wait_for_function("document.body.dataset.view === 'admin-reports'")
                self.assert_section(page, "admin-reports")

    def test_login_preserves_administrator_deep_link(self):
        page = self.login(route="#/admin/audit")
        self.assert_section(page, "admin-audit")

    def test_resident_cannot_open_administrator_views(self):
        page = self.login(role="resident", width=390)
        for route in ("/admin", "/admin/reports", "/admin/map", "/admin/audit", "/city", "/ai"):
            page.goto(self.base + "/#" + route)
            page.wait_for_function("document.body.dataset.view === 'home'")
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
                point = card.locator("p").bounding_box()
                if width == 390:
                    page.touchscreen.tap(point["x"] + 10, point["y"] + 5)
                else:
                    page.mouse.click(point["x"] + 10, point["y"] + 5)
                page.wait_for_selector("#detail-description")
                self.assertEqual(page.evaluate("location.hash"), href)
                page.go_back()
                page.wait_for_function("document.body.dataset.view === 'home'")
                card.locator(".report-card-link").focus()
                page.keyboard.press("Enter")
                page.wait_for_selector("#detail-description")
                self.assertEqual(page.evaluate("location.hash"), href)
                page.go_back()
                page.wait_for_function("document.body.dataset.view === 'home'")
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

    def test_photo_upload_suggestion_and_submission(self):
        for width in (390, 1440):
            with self.subTest(width=width):
                page = self.login(role="resident", width=width)
                page.locator("#my-report-button").click()
                page.locator('input[name="title"]').fill("Browser photo regression")
                page.locator("#photo").set_input_files({"name":"fixture.png", "mimeType":"image/png",
                                                       "buffer":image_fixture()})
                page.wait_for_function("document.querySelector('[name=photo_data]').value.length > 0")
                encoded = page.locator('[name="photo_data"]').input_value()
                page.locator("#describe").click()
                page.wait_for_function("document.querySelector('#description').value.length > 0")
                self.assertEqual(page.locator("#description").input_value(), "Uszkodzona nawierzchnia wymaga naprawy.")
                self.assertEqual(self.images[-1], encoded)
                page.locator("#location-map").click(position={"x":100,"y":100})
                page.wait_for_function("document.querySelector('#location-address').value.length > 0")
                page.locator("#modal .submit").click()
                page.wait_for_selector("#detail-description")
                self.assertEqual(page.locator("#detail-description").inner_text(), "Uszkodzona nawierzchnia wymaga naprawy.")
                self.assertEqual(page.locator("#detail-image").get_attribute("src"), encoded)
                self.assertGreater(page.locator("#detail-image").evaluate("(image) => image.naturalWidth"), 0)
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)

    def test_failed_photo_analysis_keeps_draft_and_displays_error(self):
        page = self.login(role="resident", width=390)
        page.locator("#my-report-button").click()
        page.locator("#description").fill("Preserve my description")
        page.locator("#photo").set_input_files({"name":"fixture.png", "mimeType":"image/png",
                                               "buffer":image_fixture()})
        page.wait_for_function("document.querySelector('[name=photo_data]').value.length > 0")
        type(self).vision_error = True
        try:
            page.locator("#describe").click()
            page.wait_for_function("document.querySelector('#photo-ai-feedback').textContent.includes('Gemini')")
            self.assertEqual(page.locator("#description").input_value(), "Preserve my description")
            self.assertTrue(page.locator("#photo-preview").is_visible())
            self.assertTrue(page.locator("#modal").is_visible())
        finally:
            type(self).vision_error = False


if __name__ == "__main__":
    unittest.main(verbosity=2)
