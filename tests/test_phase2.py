"""
tests/test_phase2.py — Automated Streamlit AppTest & Security Guard tests for Phase 2.

Covers:
  • Landing page rendering (Student Login, Register, Admin Login tabs)
  • Registration UI validation and successful account creation
  • Invalid credentials handling
  • Student vs Admin login role separation
  • Session-state authentication and Logout flow
  • Unauthorized page access & direct student access to admin-guarded pages
  • CSS theme checks (maroon #800000, no cf-error-box, mobile sidebar toggle preserved)
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import database


class Phase2StreamlitAuthTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.orig_db_path = database.DB_PATH
        self.orig_uploads_dir = database.UPLOADS_DIR

        database.DB_PATH = str(Path(self.tmpdir.name) / "test_phase2.db")
        database.UPLOADS_DIR = str(Path(self.tmpdir.name) / "uploads")
        database.init_db()

    def tearDown(self):
        database.DB_PATH = self.orig_db_path
        database.UPLOADS_DIR = self.orig_uploads_dir
        self.tmpdir.cleanup()

    def _run_app(self) -> AppTest:
        at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
        at.run()
        self.assertEqual(len(at.exception), 0, f"Unexpected exception: {at.exception}")
        return at

    def test_landing_page_tabs_and_css_fixes(self):
        at = self._run_app()
        tab_labels = [t.label for t in at.tabs]
        self.assertEqual(tab_labels, ["🎓 Student Login", "📝 Register", "🛡️ Admin Login"])

        all_html = "\n".join(m.value for m in at.markdown)
        self.assertIn("#800000", all_html)
        self.assertIn("collapsedControl", all_html)
        self.assertNotIn("cf-error-box", all_html)
        self.assertNotIn("#MainMenu, footer, header { visibility: hidden", all_html)

    def test_registration_validation_and_success_in_ui(self):
        at = self._run_app()

        # Invalid domain
        at.text_input(key="reg_full_name").set_value("Ayesha Noor")
        at.text_input(key="reg_student_id").set_value("2023-CS-777")
        at.text_input(key="reg_email").set_value("ayesha@gmail.com")
        at.text_input(key="reg_password").set_value("StrongPass1")
        at.text_input(key="reg_confirm_password").set_value("StrongPass1")
        at.button[1].click().run()

        self.assertEqual(len(at.exception), 0)
        self.assertTrue(any("@student.uol.edu.pk" in e.value for e in at.error))

        # Valid registration
        at.text_input(key="reg_full_name").set_value("Ayesha Noor")
        at.text_input(key="reg_student_id").set_value("2023-CS-777")
        at.text_input(key="reg_email").set_value("ayesha.noor@student.uol.edu.pk")
        at.text_input(key="reg_password").set_value("StrongPass1")
        at.text_input(key="reg_confirm_password").set_value("StrongPass1")
        at.button[1].click().run()

        self.assertEqual(len(at.exception), 0)
        self.assertTrue(any("Account created successfully" in s.value for s in at.success))
        created = database.get_user_by_email("ayesha.noor@student.uol.edu.pk")
        self.assertIsNotNone(created)

    def test_student_login_invalid_role_separation_and_logout(self):
        at = self._run_app()

        # Invalid password
        at.text_input(key="student_login_email").set_value("ahmed.hassan@student.uol.edu.pk")
        at.text_input(key="student_login_password").set_value("WrongPassword1")
        at.button[0].click().run()
        self.assertTrue(any("Invalid email or password" in e.value for e in at.error))
        self.assertNotIn("user", at.session_state)

        # Admin credentials rejected on Student Login tab
        admin_email = (os.getenv("ADMIN_EMAIL") or "admin@uol.edu.pk").strip().lower()
        admin_pass = (os.getenv("ADMIN_PASSWORD") or "Admin@CampusFind2024").strip()
        at.text_input(key="student_login_email").set_value(admin_email)
        at.text_input(key="student_login_password").set_value(admin_pass)
        at.button[0].click().run()
        self.assertTrue(any("Admin Login" in e.value for e in at.error))
        self.assertNotIn("user", at.session_state)

        # Valid student login
        at.text_input(key="student_login_email").set_value("ahmed.hassan@student.uol.edu.pk")
        at.text_input(key="student_login_password").set_value("Password@123")
        at.button[0].click().run()

        self.assertEqual(len(at.exception), 0)
        self.assertIn("user", at.session_state)
        self.assertNotIn("password_hash", at.session_state["user"])
        self.assertEqual(at.session_state["user"]["email"], "ahmed.hassan@student.uol.edu.pk")

        # Logout clears session and restores login tabs
        at.button(key="sidebar_logout_btn").click().run()
        self.assertEqual(len(at.exception), 0)
        self.assertNotIn("user", at.session_state)
        self.assertEqual(len(at.tabs), 3)

    def test_admin_login_and_student_rejection(self):
        at = self._run_app()

        # Student rejected on Admin Login tab
        at.text_input(key="admin_login_email").set_value("ahmed.hassan@student.uol.edu.pk")
        at.text_input(key="admin_login_password").set_value("Password@123")
        at.button[2].click().run()
        self.assertTrue(any("Access denied" in e.value for e in at.error))
        self.assertNotIn("user", at.session_state)

        # Valid Admin login
        admin_email = (os.getenv("ADMIN_EMAIL") or "admin@uol.edu.pk").strip().lower()
        admin_pass = (os.getenv("ADMIN_PASSWORD") or "Admin@CampusFind2024").strip()
        at.text_input(key="admin_login_email").set_value(admin_email)
        at.text_input(key="admin_login_password").set_value(admin_pass)
        at.button[2].click().run()

        self.assertEqual(len(at.exception), 0)
        self.assertIn("user", at.session_state)
        self.assertEqual(at.session_state["user"]["is_admin"], 1)
        all_html = "\n".join(m.value for m in at.markdown)
        self.assertIn("Administrator", all_html)

    def test_role_based_page_protection_blocks_unauthorized_direct_access(self):
        protected_student_script = f"""
import sys
sys.path.insert(0, r"{PROJECT_ROOT}")
import streamlit as st
from utils import require_login

user = require_login()
st.write("PROTECTED_STUDENT_CONTENT:" + user["email"])
"""
        protected_admin_script = f"""
import sys
sys.path.insert(0, r"{PROJECT_ROOT}")
import streamlit as st
from utils import require_admin

admin = require_admin()
st.write("ADMIN_SECRET_PANEL:" + admin["email"])
"""
        # 1) Unauthenticated user blocked on require_login()
        at_anon = AppTest.from_string(protected_student_script, default_timeout=15)
        at_anon.run()
        self.assertEqual(len(at_anon.exception), 0)
        self.assertFalse(any("PROTECTED_STUDENT_CONTENT" in m.value for m in at_anon.markdown))
        self.assertTrue(any("Authentication Required" in m.value for m in at_anon.markdown))

        # 2) Student blocked on require_admin() even if navigating directly
        student = database.get_user_by_email("ahmed.hassan@student.uol.edu.pk")
        at_student_admin = AppTest.from_string(protected_admin_script, default_timeout=15)
        at_student_admin.session_state["user"] = {"id": student["id"], "is_admin": 0}
        at_student_admin.run()
        self.assertEqual(len(at_student_admin.exception), 0)
        self.assertFalse(any("ADMIN_SECRET_PANEL" in m.value for m in at_student_admin.markdown))
        self.assertTrue(any("Access Denied" in m.value for m in at_student_admin.markdown))

        # 3) Admin allowed on require_admin()
        admin_email = (os.getenv("ADMIN_EMAIL") or "admin@uol.edu.pk").strip().lower()
        admin = database.get_user_by_email(admin_email)
        at_admin = AppTest.from_string(protected_admin_script, default_timeout=15)
        at_admin.session_state["user"] = {"id": admin["id"], "is_admin": 1}
        at_admin.run()
        self.assertEqual(len(at_admin.exception), 0)
        self.assertTrue(any("ADMIN_SECRET_PANEL:" in m.value for m in at_admin.markdown))

        # 4) Deactivated user invalidated mid-session by require_login()
        database.toggle_user_active(student["id"])
        at_deactivated = AppTest.from_string(protected_student_script, default_timeout=15)
        at_deactivated.session_state["user"] = {"id": student["id"], "is_admin": 0}
        at_deactivated.run()
        self.assertEqual(len(at_deactivated.exception), 0)
        self.assertFalse(any("PROTECTED_STUDENT_CONTENT" in m.value for m in at_deactivated.markdown))
        self.assertNotIn("user", at_deactivated.session_state)


if __name__ == "__main__":
    unittest.main(verbosity=2)
