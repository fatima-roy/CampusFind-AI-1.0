"""
tests/test_phase1.py — Automated tests for Phase 1 (Database & Authentication).

Covers:
  • SQLite schema creation (7 tables) & foreign-key enforcement / cascades
  • Idempotent seeding of .env admin account and sample student/item records
  • Domain validation (@student.uol.edu.pk) vs email verification status
  • Student ID, full name, and password-strength rules
  • bcrypt password hashing & verification (no plaintext stored)
  • Duplicate email / student ID rejection
  • Separate student and admin login enforcement + inactive account blocking
  • Parameterized query resistance against SQL injection strings
"""

import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import auth
import database


class Phase1DatabaseAndAuthTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.orig_db_path = database.DB_PATH
        self.orig_uploads_dir = database.UPLOADS_DIR

        database.DB_PATH = str(Path(self.tmpdir.name) / "test_campusfind.db")
        database.UPLOADS_DIR = str(Path(self.tmpdir.name) / "uploads")
        database.init_db()

    def tearDown(self):
        database.DB_PATH = self.orig_db_path
        database.UPLOADS_DIR = self.orig_uploads_dir
        self.tmpdir.cleanup()

    def test_tables_created_and_foreign_keys_enabled(self):
        conn = database.get_connection()
        try:
            fk = conn.execute("PRAGMA foreign_keys").fetchone()[0]
            self.assertEqual(fk, 1)

            tables = {
                row["name"]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            expected = {
                "users",
                "items",
                "private_details",
                "claims",
                "messages",
                "notifications",
                "return_confirmations",
            }
            self.assertTrue(expected.issubset(tables))
        finally:
            conn.close()

    def test_admin_and_sample_seeding_idempotent(self):
        admin_email = (os.getenv("ADMIN_EMAIL") or "admin@uol.edu.pk").strip().lower()
        admin = database.get_user_by_email(admin_email)
        self.assertIsNotNone(admin)
        self.assertEqual(admin["is_admin"], 1)

        stats_first = database.get_stats()
        self.assertEqual(stats_first["total_users"], 4)
        self.assertEqual(stats_first["active_listings"], 4)

        # Calling init_db() again must not duplicate seeded rows
        database.init_db()
        stats_second = database.get_stats()
        self.assertEqual(stats_first, stats_second)

    def test_registration_domain_and_input_validation(self):
        # Non-UOL domain rejected
        ok, msg = auth.register_user(
            "Test User", "2022-CS-100", "test@gmail.com", "StrongPass1", "StrongPass1"
        )
        self.assertFalse(ok)
        self.assertIn("@student.uol.edu.pk", msg)

        # Admin domain rejected on student registration
        ok, _ = auth.register_user(
            "Test User", "2022-CS-100", "test@uol.edu.pk", "StrongPass1", "StrongPass1"
        )
        self.assertFalse(ok)

        # Weak password rejected
        ok, _ = auth.register_user(
            "Test User", "2022-CS-100", "test.student@student.uol.edu.pk", "weak", "weak"
        )
        self.assertFalse(ok)

        # Password mismatch rejected
        ok, _ = auth.register_user(
            "Test User", "2022-CS-100", "test.student@student.uol.edu.pk", "StrongPass1", "StrongPass2"
        )
        self.assertFalse(ok)

        # Invalid student ID rejected
        ok, _ = auth.register_user(
            "Test User", "!!", "test.student@student.uol.edu.pk", "StrongPass1", "StrongPass1"
        )
        self.assertFalse(ok)

        # Valid registration (numeric SAP ID & uppercase email input normalized)
        ok, msg = auth.register_user(
            "Zainab Tariq", "70091234", "Zainab.Tariq@student.uol.edu.pk", "StrongPass1", "StrongPass1"
        )
        self.assertTrue(ok, msg)
        self.assertIn("domain", msg.lower())

        stored = database.get_user_by_email("zainab.tariq@student.uol.edu.pk")
        self.assertIsNotNone(stored)
        self.assertEqual(stored["student_id"], "70091234")
        self.assertEqual(stored["is_email_verified"], 0)
        self.assertFalse(auth.is_smtp_verification_enabled())
        self.assertNotEqual(stored["password_hash"], "StrongPass1")
        self.assertTrue(stored["password_hash"].startswith("$2"))
        self.assertTrue(auth.verify_password("StrongPass1", stored["password_hash"]))

        # Duplicate email rejected
        ok, _ = auth.register_user(
            "Another Name", "2023-CS-999", "zainab.tariq@student.uol.edu.pk", "StrongPass1", "StrongPass1"
        )
        self.assertFalse(ok)

    def test_separate_student_and_admin_login_and_sanitization(self):
        admin_email = (os.getenv("ADMIN_EMAIL") or "admin@uol.edu.pk").strip().lower()
        admin_pass = (os.getenv("ADMIN_PASSWORD") or "Admin@CampusFind2024").strip()

        # Student login succeeds and strips password_hash
        user, msg = auth.login_student("ahmed.hassan@student.uol.edu.pk", "Password@123")
        self.assertIsNotNone(user, msg)
        self.assertNotIn("password_hash", user)
        self.assertEqual(user["is_admin"], 0)

        # Student cannot log into admin portal
        bad_admin, _ = auth.login_admin("ahmed.hassan@student.uol.edu.pk", "Password@123")
        self.assertIsNone(bad_admin)

        # Admin login succeeds on admin portal, blocked on student portal
        admin_user, msg = auth.login_admin(admin_email, admin_pass)
        self.assertIsNotNone(admin_user, msg)
        self.assertNotIn("password_hash", admin_user)
        self.assertEqual(admin_user["is_admin"], 1)

        bad_student, _ = auth.login_student(admin_email, admin_pass)
        self.assertIsNone(bad_student)

        # Deactivated student blocked
        database.toggle_user_active(user["id"])
        deactivated, msg = auth.login_student("ahmed.hassan@student.uol.edu.pk", "Password@123")
        self.assertIsNone(deactivated)
        self.assertIn("deactivated", msg.lower())

    def test_sql_injection_resistance_and_foreign_key_cascade(self):
        # Injection payload in login email & item search must not bypass or crash
        user, _ = auth.login_student("' OR 1=1 --", "anything")
        self.assertIsNone(user)

        items = database.get_items(search="' OR 1=1; DROP TABLE users; --")
        self.assertEqual(items, [])
        self.assertGreater(database.get_stats()["total_users"], 0)

        # Invalid foreign key must raise IntegrityError
        conn = database.get_connection()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO items (finder_id, item_name, category, colour, location_found, date_found, description) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (999999, "Ghost Item", "Other", "Red", "Library", "2025-01-01", "Invalid FK test"),
                )
        finally:
            conn.close()

        # Deleting finder cascades to their items and private_details
        ahmed = database.get_user_by_email("ahmed.hassan@student.uol.edu.pk")
        ahmed_items = database.get_items_by_finder(ahmed["id"])
        self.assertGreater(len(ahmed_items), 0)
        first_item_id = ahmed_items[0]["id"]
        self.assertIsNotNone(database.get_private_details(first_item_id, requester_id=ahmed["id"]))

        database.admin_delete_user(ahmed["id"])
        self.assertIsNone(database.get_item_by_id(first_item_id))
        self.assertIsNone(database.get_private_details_for_ai(first_item_id))


if __name__ == "__main__":
    unittest.main(verbosity=2)
