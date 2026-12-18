"""
tests/test_phase4_5_6.py — Comprehensive Tests for Phases 4, 5, and 6.

Covers:
  • Local SentenceTransformer ('all-MiniLM-L6-v2') embeddings & cosine similarity
  • Dynamic weight normalization over populated private fields only
  • Matching / Inconsistent / Missing information classification & local explanations
  • Zero external AI API dependencies
  • Search filters, private-details hiding, claim submission & duplicate prevention
  • Claim accept/reject, auto-pausing competing claims, notifications
  • Participant-restricted private messaging after claim acceptance
  • Dual Return Confirmation removing returned item from active search while preserving DB history
  • Admin Panel role protection, moderation actions, and privacy isolation
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import ai_matcher
import database
import utils


class Phase456Tests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.orig_db_path = database.DB_PATH
        self.orig_db_uploads = database.UPLOADS_DIR
        self.orig_utils_uploads = utils.UPLOADS_DIR

        database.DB_PATH = str(Path(self.tmpdir.name) / "test_phase456.db")
        uploads = str(Path(self.tmpdir.name) / "uploads")
        database.UPLOADS_DIR = uploads
        utils.UPLOADS_DIR = uploads
        database.init_db()

    def tearDown(self):
        database.DB_PATH = self.orig_db_path
        database.UPLOADS_DIR = self.orig_db_uploads
        utils.UPLOADS_DIR = self.orig_utils_uploads
        self.tmpdir.cleanup()

    def test_local_ai_matcher_embeddings_classification_and_weight_normalization(self):
        # Verify no OpenRouter/requests dependency remains in ai_matcher
        source = (PROJECT_ROOT / "ai_matcher.py").read_text(encoding="utf-8")
        self.assertNotIn("openrouter", source.lower())
        self.assertNotIn("import requests", source)

        private = {
            "marks_scratches": "Small red sticker on the front zipper pocket and slight tear on left strap",
            "contents": "Two engineering textbooks, a blue water bottle, and a USB drive",
            "unique_identifiers": "Initials U.M. written inside in black marker",
            "additional_info": "",
        }

        # 1) Strong matching answers -> High consistency & Matching information
        good_claim = ai_matcher.evaluate_claim(
            private,
            {
                "marks_answer": "There is a red sticker on the front zip pocket and a tear on the left strap",
                "contents_answer": "Contains two engineering books, blue bottle, and a flash drive",
                "unique_answer": "Initials U.M. written inside with black marker",
            },
        )
        self.assertTrue(good_claim["used_embeddings"], "Expected local all-MiniLM-L6-v2 embeddings to run")
        self.assertEqual(good_claim["confidence_level"], "High")
        self.assertGreaterEqual(good_claim["overall_score"], 65.0)
        self.assertEqual(
            good_claim["field_breakdown"]["marks_scratches"]["status"],
            "Matching information",
        )
        self.assertEqual(
            good_claim["field_breakdown"]["unique_identifiers"]["status"],
            "Matching information",
        )

        # 2) Unrelated + missing answers -> Inconsistent + Missing classification
        bad_claim = ai_matcher.evaluate_claim(
            private,
            {
                "marks_answer": "Brand new condition with golden buckle and zero scratches",
                "contents_answer": "N/A",
                "unique_answer": "Apple MacBook Air serial XYZ999",
            },
        )
        self.assertEqual(bad_claim["confidence_level"], "Low")
        self.assertLess(bad_claim["overall_score"], 35.0)
        self.assertEqual(
            bad_claim["field_breakdown"]["marks_scratches"]["status"],
            "Inconsistent information",
        )
        self.assertEqual(
            bad_claim["field_breakdown"]["contents"]["status"],
            "Missing information",
        )

        # 3) Weight normalization when 'contents' was not recorded by finder
        partial_private = {
            "marks_scratches": "Cracked top right corner on screen protector",
            "contents": "",
            "unique_identifiers": "Pink transparent case with card slot",
            "additional_info": "",
        }
        norm_res = ai_matcher.evaluate_claim(
            partial_private,
            {
                "marks_answer": "Cracked top right corner of the screen protector",
                "contents_answer": "Some apps",
                "unique_answer": "Pink clear case with a card holder slot",
            },
        )
        self.assertEqual(
            norm_res["field_breakdown"]["contents"]["status"],
            "Not recorded by finder",
        )
        self.assertIsNone(norm_res["field_breakdown"]["contents"]["score"])
        expected_overall = round(
            norm_res["score_marks"] * (0.30 / 0.70) + norm_res["score_unique"] * (0.40 / 0.70),
            1,
        )
        self.assertAlmostEqual(norm_res["overall_score"], expected_overall, places=1)

    def test_search_filters_claim_review_private_chat_and_dual_return(self):
        ahmed = database.get_user_by_email("ahmed.hassan@student.uol.edu.pk")
        fatima = database.get_user_by_email("fatima.ali@student.uol.edu.pk")
        usman = database.get_user_by_email("usman.malik@student.uol.edu.pk")
        sara = database.get_user_by_email("sara.nawaz@student.uol.edu.pk")

        # Search filters find Ahmed's "Black Laptop Bag"
        found = database.get_items(
            status="active",
            search="Laptop Bag",
            category="Bags & Accessories",
            colour="Black",
            location="Library",
        )
        self.assertEqual(len(found), 1)
        item = found[0]
        self.assertEqual(item["finder_id"], ahmed["id"])

        # Two claimants (Usman = real owner, Sara = mismatched claimant) submit claims
        priv = database.get_private_details_for_ai(item["id"])
        usman_eval = ai_matcher.evaluate_claim(
            priv,
            {
                "marks_answer": "Red sticker on front zip pocket and small tear on left strap",
                "contents_answer": "Engineering textbooks, blue water bottle, USB drive",
                "unique_answer": "Initials U.M. written inside in black marker and Eiffel Tower keychain",
            },
        )
        sara_eval = ai_matcher.evaluate_claim(
            priv,
            {
                "marks_answer": "Green polka dots on the back",
                "contents_answer": "",
                "unique_answer": "My name Sara is stitched on it",
            },
        )

        usman_claim_id = database.create_claim(
            item["id"], usman["id"],
            "Red sticker on front zip pocket", "Engineering textbooks and USB", "Initials U.M.",
            usman_eval["score_marks"], usman_eval["score_contents"], usman_eval["score_unique"],
            usman_eval["overall_score"], usman_eval["confidence_level"],
            usman_eval["ai_explanation"], usman_eval["field_breakdown_json"],
        )
        sara_claim_id = database.create_claim(
            item["id"], sara["id"],
            "Green polka dots", "", "Name Sara stitched",
            sara_eval["score_marks"], sara_eval["score_contents"], sara_eval["score_unique"],
            sara_eval["overall_score"], sara_eval["confidence_level"],
            sara_eval["ai_explanation"], sara_eval["field_breakdown_json"],
        )

        # Duplicate claim by Usman blocked
        with self.assertRaises(ValueError):
            database.create_claim(
                item["id"], usman["id"], "a", "b", "c", 10, 10, 10, 10, "Low", "dup"
            )

        # Unauthorized third party (Fatima) cannot accept or reject
        ok_unauth, _ = database.accept_claim(usman_claim_id, finder_id=fatima["id"])
        self.assertFalse(ok_unauth)

        # Finder (Ahmed) accepts Usman's claim -> item becomes 'claimed', Sara's claim becomes 'paused'
        ok_acc, _ = database.accept_claim(usman_claim_id, finder_id=ahmed["id"])
        self.assertTrue(ok_acc)
        self.assertEqual(database.get_item_by_id(item["id"])["status"], "claimed")
        self.assertEqual(database.get_claim_by_id(sara_claim_id)["status"], "paused")
        self.assertGreaterEqual(database.get_unread_notification_count(usman["id"]), 1)

        # Private messaging restricted strictly to Ahmed and Usman
        ok_fatima_msg, _ = database.send_message(usman_claim_id, fatima["id"], "Let me in")
        self.assertFalse(ok_fatima_msg)
        self.assertEqual(database.get_messages(usman_claim_id, requester_id=fatima["id"]), [])

        ok_msg1, _ = database.send_message(usman_claim_id, usman["id"], "Hi Ahmed, I can meet at Library desk.")
        self.assertTrue(ok_msg1)
        self.assertEqual(database.get_unread_message_count(ahmed["id"]), 1)
        database.mark_messages_read(usman_claim_id, ahmed["id"])
        self.assertEqual(database.get_unread_message_count(ahmed["id"]), 0)

        ok_msg2, _ = database.send_message(usman_claim_id, ahmed["id"], "Sure, see you at 2 PM!")
        self.assertTrue(ok_msg2)
        msgs = database.get_messages(usman_claim_id, requester_id=usman["id"])
        self.assertEqual(len(msgs), 2)

        # Dual return confirmation
        both1, fc1, cc1 = database.confirm_return(usman_claim_id, "finder", user_id=ahmed["id"])
        self.assertFalse(both1)
        self.assertEqual((fc1, cc1), (1, 0))
        self.assertEqual(database.get_item_by_id(item["id"])["status"], "claimed")

        both2, fc2, cc2 = database.confirm_return(usman_claim_id, "claimant", user_id=usman["id"])
        self.assertTrue(both2)
        self.assertEqual((fc2, cc2), (1, 1))

        # Returned item removed from active search, preserved in admin/DB history
        self.assertEqual(database.get_item_by_id(item["id"])["status"], "returned")
        self.assertEqual(database.get_claim_by_id(usman_claim_id)["status"], "completed")
        active_search = database.get_items(status="active", search="Black Laptop Bag")
        self.assertEqual(active_search, [])
        self.assertGreaterEqual(database.get_stats()["returned_items"], 1)

        # Chat becomes archived (read-only) after completion
        ok_after, _ = database.send_message(usman_claim_id, ahmed["id"], "After return")
        self.assertFalse(ok_after)
        self.assertEqual(len(database.get_messages(usman_claim_id, requester_id=ahmed["id"])), 2)

    def test_search_dashboard_and_admin_pages_ui_and_privacy(self):
        ahmed = database.get_user_by_email("ahmed.hassan@student.uol.edu.pk")
        fatima = database.get_user_by_email("fatima.ali@student.uol.edu.pk")
        admin_email = (os.getenv("ADMIN_EMAIL") or "admin@uol.edu.pk").strip().lower()
        admin = database.get_user_by_email(admin_email)

        # 1) Search page hides finder's private details & submits claim cleanly
        at_search = AppTest.from_file(str(PROJECT_ROOT / "pages" / "03_Search_Items.py"), default_timeout=30)
        at_search.session_state["user"] = {k: v for k, v in fatima.items() if k != "password_hash"}
        at_search.run()
        self.assertEqual(len(at_search.exception), 0)
        rendered_search = "\n".join(m.value for m in at_search.markdown)
        self.assertNotIn("Initials 'U.M.'", rendered_search)
        self.assertNotIn("Holographic sticker", rendered_search)

        # 2) Student Dashboard renders all 5 tabs cleanly
        at_dash = AppTest.from_file(str(PROJECT_ROOT / "pages" / "01_Dashboard.py"), default_timeout=20)
        at_dash.session_state["user"] = {k: v for k, v in ahmed.items() if k != "password_hash"}
        at_dash.run()
        self.assertEqual(len(at_dash.exception), 0)
        self.assertEqual(len(at_dash.tabs), 5)

        # 3) Admin page blocks students even on direct load
        at_adm_blocked = AppTest.from_file(str(PROJECT_ROOT / "pages" / "04_Admin.py"), default_timeout=15)
        at_adm_blocked.session_state["user"] = {k: v for k, v in ahmed.items() if k != "password_hash"}
        at_adm_blocked.run()
        self.assertEqual(len(at_adm_blocked.exception), 0)
        self.assertTrue(any("Access Denied" in m.value for m in at_adm_blocked.markdown))

        # 4) Admin page loads for admin and NEVER exposes private identifying details
        at_adm = AppTest.from_file(str(PROJECT_ROOT / "pages" / "04_Admin.py"), default_timeout=20)
        at_adm.session_state["user"] = {k: v for k, v in admin.items() if k != "password_hash"}
        at_adm.run()
        self.assertEqual(len(at_adm.exception), 0)
        adm_html = "\n".join(m.value for m in at_adm.markdown)
        self.assertIn("Platform Statistics", adm_html)
        self.assertNotIn("Initials 'U.M.'", adm_html)
        self.assertNotIn("4729", adm_html)

        # Also verify admin DB query excludes raw private answers
        for c_row in database.get_all_claims_admin():
            self.assertNotIn("marks_answer", c_row)
            self.assertNotIn("contents_answer", c_row)
            self.assertNotIn("unique_answer", c_row)


if __name__ == "__main__":
    unittest.main(verbosity=2)
