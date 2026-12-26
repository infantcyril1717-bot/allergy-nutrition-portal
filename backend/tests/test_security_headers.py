"""Tests for CORS restrictions and HTTP security headers in backend/app/main.py."""
import importlib
import os
import unittest

from fastapi.testclient import TestClient

os.environ.setdefault("JWT_SECRET_KEY", "test-only-isolated-jwt-secret-key-for-unit-tests")
os.environ["SKIP_STARTUP_DB_INIT"] = "1"
os.environ["FRONTEND_ORIGINS"] = "https://portal.example.com, http://localhost:5173"

from app import main as app_main  # noqa: E402

importlib.reload(app_main)


class SecurityHeadersAndCorsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app_main.app)

    def test_security_headers_present_on_get(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(r.headers.get("x-frame-options"), "DENY")
        self.assertEqual(r.headers.get("referrer-policy"), "strict-origin-when-cross-origin")

    def test_configured_origin_and_allowed_headers_permitted(self):
        r = self.client.options(
            "/auth/me",
            headers={
                "Origin": "https://portal.example.com",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "Authorization, Content-Type",
            },
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("access-control-allow-origin"), "https://portal.example.com")
        self.assertEqual(r.headers.get("access-control-allow-credentials"), "true")
        allow_headers = (r.headers.get("access-control-allow-headers") or "").lower()
        self.assertIn("authorization", allow_headers)
        self.assertIn("content-type", allow_headers)
        self.assertIn("x-csrf-token", allow_headers)
        self.assertEqual(r.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(r.headers.get("x-frame-options"), "DENY")
        self.assertEqual(r.headers.get("referrer-policy"), "strict-origin-when-cross-origin")

    def test_unconfigured_origin_rejected(self):
        r = self.client.options(
            "/auth/me",
            headers={
                "Origin": "https://evil.example.net",
                "Access-Control-Request-Method": "GET",
            },
        )
        self.assertNotIn("access-control-allow-origin", {k.lower() for k in r.headers})

    def test_disallowed_method_and_header_rejected(self):
        r_method = self.client.options(
            "/auth/me",
            headers={
                "Origin": "https://portal.example.com",
                "Access-Control-Request-Method": "PATCH",
            },
        )
        self.assertEqual(r_method.status_code, 400)
        allow_methods = (r_method.headers.get("access-control-allow-methods") or "").upper()
        self.assertNotIn("PATCH", allow_methods)

        r_header = self.client.options(
            "/auth/me",
            headers={
                "Origin": "https://portal.example.com",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "X-Custom-Disallowed",
            },
        )
        self.assertEqual(r_header.status_code, 400)

    def test_wildcard_origin_rejected_at_startup(self):
        prev = os.environ.get("FRONTEND_ORIGINS")
        try:
            os.environ["FRONTEND_ORIGINS"] = "*"
            with self.assertRaises(RuntimeError):
                importlib.reload(app_main)
        finally:
            if prev is None:
                os.environ.pop("FRONTEND_ORIGINS", None)
            else:
                os.environ["FRONTEND_ORIGINS"] = prev
            importlib.reload(app_main)


if __name__ == "__main__":
    unittest.main()
