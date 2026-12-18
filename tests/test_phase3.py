"""
tests/test_phase3.py — Phase 3 Finder Flow, Image Security & Private Details Isolation Tests.
"""

import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import database
import utils


class FakeUpload(io.BytesIO):
    def __init__(self, data: bytes, name: str):
        super().__init__(data)
        self.name = name
        self.size = len(data)


def make_png_bytes(color=(128, 0, 0), size=(64, 64)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color=color).save(buf, format="PNG")
    return buf.getvalue()


def make_jpg_bytes(color=(0, 80, 160), size=(64, 64)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color=color).save(buf, format="JPEG")
    return buf.getvalue()


class Phase3FinderFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.orig_db_path = database.DB_PATH
        self.orig_db_uploads = database.UPLOADS_DIR
        self.orig_utils_uploads = utils.UPLOADS_DIR

        database.DB_PATH = str(Path(self.tmpdir.name) / "test_phase3.db")
        uploads = str(Path(self.tmpdir.name) / "uploads")
        database.UPLOADS_DIR = uploads
        utils.UPLOADS_DIR = uploads
        database.init_db()

    def tearDown(self):
        database.DB_PATH = self.orig_db_path
        database.UPLOADS_DIR = self.orig_db_uploads
        utils.UPLOADS_DIR = self.orig_utils_uploads
        self.tmpdir.cleanup()

    def test_image_validation_integrity_and_path_traversal_prevention(self):
        # 1) Valid PNG and JPG pass and re-encode cleanly with UUID filename
        png_upload = FakeUpload(make_png_bytes(), "../../evil_name.png")
        ok, msg = utils.validate_image(png_upload)
        self.assertTrue(ok, msg)
        saved_rel = utils.save_image(png_upload)
        self.assertIsNotNone(saved_rel)
        saved_abs = (Path(utils.UPLOADS_DIR) / Path(saved_rel).name).resolve()
        self.assertTrue(saved_abs.exists())
        self.assertEqual(saved_abs.parent, Path(utils.UPLOADS_DIR).resolve())
        self.assertNotIn("evil_name", saved_abs.name)

        jpg_upload = FakeUpload(make_jpg_bytes(), "photo.jpg")
        ok, msg = utils.validate_image(jpg_upload)
        self.assertTrue(ok, msg)

        # 2) Spoofed .png containing non-image bytes rejected
        spoofed = FakeUpload(b"MZ_FAKE_EXE_PAYLOAD_NOT_AN_IMAGE", "payload.png")
        ok, msg = utils.validate_image(spoofed)
        self.assertFalse(ok)
        self.assertIn("corrupted", msg.lower())

        # 3) Wrong format disguised with .jpg extension (e.g., GIF bytes) rejected
        gif_buf = io.BytesIO()
        Image.new("RGB", (10, 10)).save(gif_buf, format="GIF")
        disguised_gif = FakeUpload(gif_buf.getvalue(), "trick.jpg")
        ok, msg = utils.validate_image(disguised_gif)
        self.assertFalse(ok)

        # 4) Bad extension rejected
        bad_ext = FakeUpload(b"hello", "notes.txt")
        ok, msg = utils.validate_image(bad_ext)
        self.assertFalse(ok)

        # 5) Over 5 MB rejected
        oversized = FakeUpload(b"\x89PNG\r\n\x1a\n" + b"0" * (5 * 1024 * 1024 + 100), "huge.png")
        ok, msg = utils.validate_image(oversized)
        self.assertFalse(ok)
        self.assertIn("5 mb", msg.lower())

    def test_private_details_isolation_and_ownership_restrictions(self):
        ahmed = database.get_user_by_email("ahmed.hassan@student.uol.edu.pk")
        fatima = database.get_user_by_email("fatima.ali@student.uol.edu.pk")
        admin = database.get_user_by_email((os.getenv("ADMIN_EMAIL") or "admin@uol.edu.pk").strip().lower())

        img_rel = utils.save_image(FakeUpload(make_png_bytes(), "bag.png"))
        item_id = database.create_item(
            finder_id=ahmed["id"],
            item_name="Maroon Hoodie",
            category="Clothing & Footwear",
            colour="Maroon",
            location_found="Sports Complex",
            date_found="2026-12-10",
            description="Found near cricket ground bleachers.",
            image_path=img_rel,
        )
        database.save_private_details(
            item_id=item_id,
            marks_scratches="Coffee stain on left cuff",
            contents="Locker key #14 inside front pocket",
            unique_identifiers="Name tag 'A.H.' inside collar",
            additional_info="",
            finder_id=ahmed["id"],
        )

        # Public queries must never contain private_details fields
        public_list = database.get_items(search="Maroon Hoodie")
        self.assertEqual(len(public_list), 1)
        for hidden_key in ("marks_scratches", "contents", "unique_identifiers", "additional_info"):
            self.assertNotIn(hidden_key, public_list[0])

        # Only finder gets private details; other student & admin receive None
        self.assertIsNotNone(database.get_private_details(item_id, requester_id=ahmed["id"]))
        self.assertIsNone(database.get_private_details(item_id, requester_id=fatima["id"]))
        self.assertIsNone(database.get_private_details(item_id, requester_id=admin["id"]))
        self.assertIsNone(database.get_private_details(item_id, requester_id=None))

        # Another student cannot edit or delete Ahmed's listing
        ok_edit, _ = database.update_item(
            item_id, "Stolen Edit", "Other", "Red", "Library", "2026-12-10", "Hijack",
            finder_id=fatima["id"],
        )
        self.assertFalse(ok_edit)

        ok_priv, _ = database.save_private_details(
            item_id, "hacked", "hacked", "hacked", "", finder_id=fatima["id"]
        )
        self.assertFalse(ok_priv)

        ok_del, _ = database.delete_item(item_id, finder_id=fatima["id"])
        self.assertFalse(ok_del)

        # Finder can edit active listing & replace image (cleaning up old image)
        old_abs = Path(utils.UPLOADS_DIR) / Path(img_rel).name
        self.assertTrue(old_abs.exists())
        new_img_rel = utils.save_image(FakeUpload(make_jpg_bytes(), "new_bag.jpg"))
        new_abs = Path(utils.UPLOADS_DIR) / Path(new_img_rel).name

        ok_edit, _ = database.update_item(
            item_id, "Maroon Zip Hoodie", "Clothing & Footwear", "Maroon",
            "Sports Complex", "2026-12-10", "Updated public description.",
            image_path=new_img_rel, finder_id=ahmed["id"],
        )
        self.assertTrue(ok_edit)
        self.assertFalse(old_abs.exists())
        self.assertTrue(new_abs.exists())

        # Finder can delete own active listing and associated image is removed
        ok_del, _ = database.delete_item(item_id, finder_id=ahmed["id"])
        self.assertTrue(ok_del)
        self.assertFalse(new_abs.exists())
        self.assertIsNone(database.get_item_by_id(item_id))

    def test_report_found_page_auth_and_validation_ui(self):
        # 1) Unauthenticated user blocked on Report Found page
        at_anon = AppTest.from_file(str(PROJECT_ROOT / "pages" / "02_Report_Found.py"), default_timeout=15)
        at_anon.run()
        self.assertEqual(len(at_anon.exception), 0)
        self.assertTrue(any("Authentication Required" in m.value for m in at_anon.markdown))
        self.assertEqual(len(at_anon.text_input), 0)

        # 2) Logged-in student sees missing-field validation, then succeeds
        ahmed = database.get_user_by_email("ahmed.hassan@student.uol.edu.pk")
        at = AppTest.from_file(str(PROJECT_ROOT / "pages" / "02_Report_Found.py"), default_timeout=15)
        at.session_state["user"] = {k: v for k, v in ahmed.items() if k != "password_hash"}
        at.run()
        self.assertEqual(len(at.exception), 0)

        # Submit empty form -> validation errors
        at.button[0].click().run()
        self.assertGreaterEqual(len(at.error), 3)

        # Submit valid item
        at.text_input(key="rf_item_name").set_value("Silver Dell Charger")
        at.text_input(key="rf_colour").set_value("Black & Silver")
        at.text_area(key="rf_description").set_value("Found plugged in near Lab 2 desk.")
        at.text_area(key="rf_marks").set_value("White paint scuff on the adapter corner")
        at.text_area(key="rf_unique").set_value("Blue velcro cable tie with initials A.K.")
        at.button[0].click().run()

        self.assertEqual(len(at.exception), 0)
        self.assertTrue(any("has been listed" in s.value for s in at.success))
        created = database.get_items(search="Silver Dell Charger")
        self.assertEqual(len(created), 1)
        priv = database.get_private_details(created[0]["id"], requester_id=ahmed["id"])
        self.assertIn("Blue velcro", priv["unique_identifiers"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
