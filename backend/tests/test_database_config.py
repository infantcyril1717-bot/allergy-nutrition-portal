"""Unit tests for backend/app/database.py URL resolution and validation.

Uses synthetic in-memory env dicts only; never prints secrets or modifies PostgreSQL.
"""
import unittest

from app.database import build_database_url


class DatabaseConfigTests(unittest.TestCase):
    def test_postgres_scheme_normalized_and_query_preserved(self):
        url = build_database_url({
            "DATABASE_URL": "postgres://sample_user:sample_secret@db.host.example:5432/appdb?sslmode=require&connect_timeout=10"
        })
        self.assertEqual(url.drivername, "postgresql+psycopg")
        self.assertEqual(url.host, "db.host.example")
        self.assertEqual(url.port, 5432)
        self.assertEqual(url.database, "appdb")
        self.assertEqual(url.query.get("sslmode"), "require")
        self.assertEqual(url.query.get("connect_timeout"), "10")

    def test_postgresql_scheme_normalized_with_db_sslmode(self):
        url = build_database_url({
            "DATABASE_URL": "postgresql://sample_user:sample_secret@db.host.example/appdb?application_name=nutrisafe",
            "DB_SSLMODE": "require",
        })
        self.assertEqual(url.drivername, "postgresql+psycopg")
        self.assertEqual(url.query.get("application_name"), "nutrisafe")
        self.assertEqual(url.query.get("sslmode"), "require")

    def test_existing_url_sslmode_is_preserved_over_default(self):
        url = build_database_url({
            "DATABASE_URL": "postgresql://sample_user:sample_secret@db.host.example/appdb?sslmode=verify-full",
            "DB_SSLMODE": "require",
        })
        self.assertEqual(url.query.get("sslmode"), "verify-full")

    def test_database_url_takes_precedence_over_db_vars(self):
        url = build_database_url({
            "DATABASE_URL": "postgresql://hosted_user:hosted_secret@hosted.example/hosted_db",
            "DB_HOST": "localhost",
            "DB_PORT": "5432",
            "DB_NAME": "local_db",
            "DB_USER": "local_user",
            "DB_PASSWORD": "local_secret",
        })
        self.assertEqual(url.host, "hosted.example")
        self.assertEqual(url.database, "hosted_db")

    def test_local_db_vars_and_optional_sslmode(self):
        url = build_database_url({
            "DB_HOST": "localhost",
            "DB_PORT": "",
            "DB_NAME": "local_db",
            "DB_USER": "local_user",
            "DB_PASSWORD": "local_secret",
            "DB_SSLMODE": "prefer",
        })
        self.assertEqual(url.drivername, "postgresql+psycopg")
        self.assertEqual(url.host, "localhost")
        self.assertEqual(url.port, 5432)
        self.assertEqual(url.database, "local_db")
        self.assertEqual(url.query.get("sslmode"), "prefer")

    def test_missing_configuration_error_is_safe(self):
        with self.assertRaises(RuntimeError) as ctx:
            build_database_url({"DB_PASSWORD": "TOP_SECRET_VALUE_SHOULD_NOT_APPEAR"})
        msg = str(ctx.exception)
        self.assertNotIn("TOP_SECRET_VALUE_SHOULD_NOT_APPEAR", msg)
        self.assertIn("DB_USER", msg)
        self.assertIn("DB_HOST", msg)
        self.assertIn("DB_NAME", msg)

    def test_invalid_database_url_never_exposes_password(self):
        with self.assertRaises(RuntimeError) as ctx:
            build_database_url({"DATABASE_URL": "mysql://u:SUPER_SECRET_PWD@host/db"})
        self.assertNotIn("SUPER_SECRET_PWD", str(ctx.exception))

        with self.assertRaises(RuntimeError) as ctx2:
            build_database_url({"DATABASE_URL": "postgres://u:SUPER_SECRET_PWD@host:notaport/db"})
        self.assertNotIn("SUPER_SECRET_PWD", str(ctx2.exception))

        with self.assertRaises(RuntimeError) as ctx3:
            build_database_url({"DATABASE_URL": "postgres://u:SUPER_SECRET_PWD@"})
        self.assertNotIn("SUPER_SECRET_PWD", str(ctx3.exception))

    def test_invalid_port_and_sslmode_rejected(self):
        with self.assertRaises(RuntimeError):
            build_database_url({
                "DB_HOST": "localhost",
                "DB_PORT": "abc",
                "DB_NAME": "local_db",
                "DB_USER": "local_user",
                "DB_PASSWORD": "local_secret",
            })
        with self.assertRaises(RuntimeError):
            build_database_url({
                "DB_HOST": "localhost",
                "DB_PORT": "5432",
                "DB_NAME": "local_db",
                "DB_USER": "local_user",
                "DB_PASSWORD": "local_secret",
                "DB_SSLMODE": "invalid_mode",
            })


if __name__ == "__main__":
    unittest.main()
