"""
database.py — SQLite database layer for CampusFind AI.

All queries use parameterised statements to prevent SQL injection.
Tables are created automatically on first run.
"""

import os
import sqlite3
from pathlib import Path
from dotenv import load_dotenv
from config import get_setting

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = Path(get_setting("CAMPUSFIND_DATA_DIR", str(BASE_DIR)))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = str(Path(get_setting("DATABASE_PATH", str(DATA_DIR / "campusfind.db"))))
Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR = str(Path(get_setting("UPLOADS_DIR", str(DATA_DIR / "uploads"))))


# ══════════════════════════════════════════════════════════════════════════════
# CONNECTION
# ══════════════════════════════════════════════════════════════════════════════

def get_connection() -> sqlite3.Connection:
    """Return a SQLite connection with Row factory, timeout, and FK support."""
    conn = sqlite3.connect(DB_PATH, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# ══════════════════════════════════════════════════════════════════════════════
# INITIALISATION
# ══════════════════════════════════════════════════════════════════════════════

def init_db() -> None:
    """Create all tables and seed default data if the database is fresh."""
    os.makedirs(UPLOADS_DIR, exist_ok=True)

    conn = get_connection()
    c    = conn.cursor()

    # ── users ──────────────────────────────────────────────────────────────────
    # Note: is_email_verified stays 0 when SMTP OTP verification is disabled;
    # registration currently performs @student.uol.edu.pk domain validation only.
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id                INTEGER  PRIMARY KEY AUTOINCREMENT,
            full_name         TEXT     NOT NULL,
            student_id        TEXT     UNIQUE NOT NULL,
            email             TEXT     UNIQUE NOT NULL,
            password_hash     TEXT     NOT NULL,
            is_admin          INTEGER  DEFAULT 0,
            is_active         INTEGER  DEFAULT 1,
            is_email_verified INTEGER  DEFAULT 0,
            created_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── items ──────────────────────────────────────────────────────────────────
    c.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id             INTEGER  PRIMARY KEY AUTOINCREMENT,
            finder_id      INTEGER  NOT NULL,
            item_name      TEXT     NOT NULL,
            category       TEXT     NOT NULL,
            colour         TEXT     NOT NULL,
            location_found TEXT     NOT NULL,
            date_found     DATE     NOT NULL,
            description    TEXT     NOT NULL,
            image_path     TEXT,
            status         TEXT     DEFAULT 'active',
            created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (finder_id) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    # ── private_details ────────────────────────────────────────────────────────
    c.execute("""
        CREATE TABLE IF NOT EXISTS private_details (
            id                 INTEGER  PRIMARY KEY AUTOINCREMENT,
            item_id            INTEGER  UNIQUE NOT NULL,
            marks_scratches    TEXT,
            contents           TEXT,
            unique_identifiers TEXT,
            additional_info    TEXT,
            FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
        )
    """)

    # ── claims ─────────────────────────────────────────────────────────────────
    c.execute("""
        CREATE TABLE IF NOT EXISTS claims (
            id               INTEGER  PRIMARY KEY AUTOINCREMENT,
            item_id          INTEGER  NOT NULL,
            claimant_id      INTEGER  NOT NULL,
            marks_answer     TEXT,
            contents_answer  TEXT,
            unique_answer    TEXT,
            score_marks      REAL     DEFAULT 0,
            score_contents   REAL     DEFAULT 0,
            score_unique     REAL     DEFAULT 0,
            overall_score    REAL     DEFAULT 0,
            confidence_level TEXT     DEFAULT 'Low',
            ai_explanation   TEXT,
            field_breakdown  TEXT,
            status           TEXT     DEFAULT 'pending',
            created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (item_id)     REFERENCES items(id)  ON DELETE CASCADE,
            FOREIGN KEY (claimant_id) REFERENCES users(id)  ON DELETE CASCADE
        )
    """)

    # Safe schema migration for pre-existing DBs missing field_breakdown
    claim_cols = {row["name"] for row in c.execute("PRAGMA table_info(claims)").fetchall()}
    if "field_breakdown" not in claim_cols:
        c.execute("ALTER TABLE claims ADD COLUMN field_breakdown TEXT")

    # ── messages ───────────────────────────────────────────────────────────────
    c.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id         INTEGER  PRIMARY KEY AUTOINCREMENT,
            claim_id   INTEGER  NOT NULL,
            sender_id  INTEGER  NOT NULL,
            content    TEXT     NOT NULL,
            is_read    INTEGER  DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (claim_id)  REFERENCES claims(id) ON DELETE CASCADE,
            FOREIGN KEY (sender_id) REFERENCES users(id)  ON DELETE CASCADE
        )
    """)

    # ── notifications ──────────────────────────────────────────────────────────
    c.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id         INTEGER  PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER  NOT NULL,
            message    TEXT     NOT NULL,
            notif_type TEXT     NOT NULL,
            is_read    INTEGER  DEFAULT 0,
            related_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    # ── return_confirmations ───────────────────────────────────────────────────
    c.execute("""
        CREATE TABLE IF NOT EXISTS return_confirmations (
            id                 INTEGER  PRIMARY KEY AUTOINCREMENT,
            claim_id           INTEGER  UNIQUE NOT NULL,
            finder_confirmed   INTEGER  DEFAULT 0,
            claimant_confirmed INTEGER  DEFAULT 0,
            confirmed_at       TIMESTAMP,
            FOREIGN KEY (claim_id) REFERENCES claims(id) ON DELETE CASCADE
        )
    """)

    conn.commit()
    conn.close()

    _seed_admin()
    _seed_sample_data()


# ── Seeding ────────────────────────────────────────────────────────────────────

def _seed_admin() -> None:
    """Create the admin account from .env if it does not already exist."""
    admin_email = (get_setting("ADMIN_EMAIL", "admin@uol.edu.pk") or "admin@uol.edu.pk").strip().lower()
    admin_pass = (get_setting("ADMIN_PASSWORD", "Admin@CampusFind2024") or "Admin@CampusFind2024").strip()
    admin_name = (get_setting("ADMIN_NAME", "System Administrator") or "System Administrator").strip()

    from auth import hash_password

    conn = get_connection()
    try:
        exists = conn.execute(
            "SELECT id FROM users WHERE email = ?", (admin_email,)
        ).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO users (full_name, student_id, email, password_hash, is_admin, is_email_verified) "
                "VALUES (?, ?, ?, ?, 1, 1)",
                (admin_name, "ADMIN-001", admin_email, hash_password(admin_pass))
            )
            conn.commit()
    finally:
        conn.close()


def _seed_sample_data() -> None:
    """Seed sample student accounts and found-item listings for demonstration."""
    from auth import hash_password

    conn = get_connection()
    student_count = conn.execute(
        "SELECT COUNT(*) FROM users WHERE is_admin = 0"
    ).fetchone()[0]
    if student_count > 0:
        conn.close()
        return

    # ── sample students ────────────────────────────────────────────────────────
    students = [
        ("Ahmed Hassan",  "2021-EE-123", "ahmed.hassan@student.uol.edu.pk",  "Password@123"),
        ("Fatima Ali",    "2022-CS-456", "fatima.ali@student.uol.edu.pk",     "Password@123"),
        ("Usman Malik",   "2020-ME-789", "usman.malik@student.uol.edu.pk",    "Password@123"),
        ("Sara Nawaz",    "2023-BS-321", "sara.nawaz@student.uol.edu.pk",     "Password@123"),
    ]
    user_ids = []
    for name, sid, email, pwd in students:
        conn.execute(
            "INSERT OR IGNORE INTO users (full_name, student_id, email, password_hash) "
            "VALUES (?, ?, ?, ?)",
            (name, sid, email, hash_password(pwd))
        )
        uid = conn.execute(
            "SELECT id FROM users WHERE email = ?", (email,)
        ).fetchone()["id"]
        user_ids.append(uid)
    conn.commit()

    # ── sample found items ─────────────────────────────────────────────────────
    sample_items = [
        {
            "finder_id":     user_ids[0],
            "item_name":     "Black Laptop Bag",
            "category":      "Bags & Accessories",
            "colour":        "Black",
            "location_found":"Library",
            "date_found":    "2024-11-20",
            "description":   "Found near the 2nd-floor study tables. Contains some books and documents.",
            "private": {
                "marks_scratches":    "Small red sticker on the front zipper pocket; slight tear on left strap",
                "contents":           "Two engineering textbooks, a blue water bottle, and a USB drive",
                "unique_identifiers": "Initials 'U.M.' written inside in black marker",
                "additional_info":    "Keychain with a miniature Eiffel Tower attached to the main zipper",
            },
        },
        {
            "finder_id":     user_ids[1],
            "item_name":     "Samsung Galaxy Phone",
            "category":      "Electronics",
            "colour":        "Blue",
            "location_found":"Cafeteria",
            "date_found":    "2024-11-22",
            "description":   "Samsung phone left on a cafeteria table, cracked screen protector.",
            "private": {
                "marks_scratches":    "Small crack at the top-right corner of the screen protector only",
                "contents":           "Wallpaper is a mountain photo; contact named 'Ammi' in favourites",
                "unique_identifiers": "Pink transparent case with a card slot on the back; IMEI ends in 4729",
                "additional_info":    "Holographic sticker on the back cover",
            },
        },
        {
            "finder_id":     user_ids[2],
            "item_name":     "Brown Leather Wallet",
            "category":      "Wallets & Purses",
            "colour":        "Brown",
            "location_found":"Main Block",
            "date_found":    "2024-11-23",
            "description":   "Brown leather wallet found near the main building entrance.",
            "private": {
                "marks_scratches":    "Scratch near the coin pouch; worn edges on both corners",
                "contents":           "University ID card, one Rs. 500 note, two debit cards, library card",
                "unique_identifiers": "Student ID inside reads 2022-CS-456; small photo in card slot",
                "additional_info":    "Faint initials burned into the back of the wallet",
            },
        },
        {
            "finder_id":     user_ids[0],
            "item_name":     "Casio Scientific Calculator",
            "category":      "Stationery & Books",
            "colour":        "Black",
            "location_found":"Engineering Block",
            "date_found":    "2024-11-21",
            "description":   "Casio FX-991EX left in Engineering Block Lab 3.",
            "private": {
                "marks_scratches":    "Name 'Sara N' written on the back in white-out corrector fluid",
                "contents":           "Battery compartment taped shut with black electrical tape",
                "unique_identifiers": "Model: Casio FX-991EX; custom star sticker on the front panel",
                "additional_info":    "Serial number scratched off from the back label",
            },
        },
    ]

    for item in sample_items:
        priv = item.pop("private")
        c = conn.cursor()
        c.execute(
            "INSERT INTO items (finder_id, item_name, category, colour, location_found, "
            "date_found, description, image_path, status) VALUES (?,?,?,?,?,?,?,?,?)",
            (item["finder_id"], item["item_name"], item["category"], item["colour"],
             item["location_found"], item["date_found"], item["description"], None, "active")
        )
        item_id = c.lastrowid
        conn.execute(
            "INSERT INTO private_details (item_id, marks_scratches, contents, "
            "unique_identifiers, additional_info) VALUES (?,?,?,?,?)",
            (item_id, priv["marks_scratches"], priv["contents"],
             priv["unique_identifiers"], priv["additional_info"])
        )

    conn.commit()
    conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# USER OPERATIONS
# ══════════════════════════════════════════════════════════════════════════════

def create_user(full_name: str, student_id: str, email: str, password_hash: str):
    """Insert a new user. Returns (success, message)."""
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO users (full_name, student_id, email, password_hash) VALUES (?,?,?,?)",
            (full_name, student_id, email, password_hash)
        )
        conn.commit()
        return True, "Account created successfully!"
    except sqlite3.IntegrityError as e:
        err = str(e)
        if "email" in err:
            return False, "An account with this email already exists."
        if "student_id" in err:
            return False, "An account with this Student ID already exists."
        return False, "Registration failed. Please try again."
    finally:
        conn.close()


def get_user_by_email(email: str):
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM users WHERE email = ?", (email,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_by_id(user_id: int):
    conn = get_connection()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_all_users(include_admins: bool = False):
    conn = get_connection()
    if include_admins:
        rows = conn.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM users WHERE is_admin = 0 ORDER BY created_at DESC"
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def toggle_user_active(user_id: int) -> None:
    conn = get_connection()
    conn.execute(
        "UPDATE users SET is_active = CASE WHEN is_active=1 THEN 0 ELSE 1 END WHERE id=?",
        (user_id,)
    )
    conn.commit()
    conn.close()


def _unlink_image(image_path: str | None) -> None:
    """Safely remove an uploaded image file strictly inside UPLOADS_DIR."""
    if not image_path:
        return
    uploads_root = Path(UPLOADS_DIR).resolve()
    filename = Path(image_path).name
    if not filename:
        return
    candidate = (uploads_root / filename).resolve()
    if candidate.parent == uploads_root and candidate.exists() and candidate.is_file():
        try:
            candidate.unlink()
        except OSError:
            pass


def admin_delete_user(user_id: int) -> None:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT image_path FROM items WHERE finder_id=?", (user_id,)
        ).fetchall()
        conn.execute("DELETE FROM users WHERE id=?", (user_id,))
        conn.commit()
        for r in rows:
            _unlink_image(r["image_path"])
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# ITEM OPERATIONS
# ══════════════════════════════════════════════════════════════════════════════

def create_item(finder_id, item_name, category, colour, location_found,
                date_found, description, image_path) -> int:
    conn = get_connection()
    try:
        c = conn.cursor()
        c.execute(
            "INSERT INTO items (finder_id, item_name, category, colour, location_found, "
            "date_found, description, image_path) VALUES (?,?,?,?,?,?,?,?)",
            (finder_id, item_name, category, colour, location_found, date_found, description, image_path)
        )
        item_id = c.lastrowid
        conn.commit()
        return item_id
    finally:
        conn.close()


def save_private_details(
    item_id: int,
    marks_scratches: str,
    contents: str,
    unique_identifiers: str,
    additional_info: str,
    finder_id: int | None = None,
) -> tuple[bool, str]:
    """
    Store or update private identifying details separately from public item data.
    When *finder_id* is provided, enforces ownership before writing.
    """
    conn = get_connection()
    try:
        if finder_id is not None:
            owner = conn.execute(
                "SELECT finder_id, status FROM items WHERE id = ?", (item_id,)
            ).fetchone()
            if not owner or owner["finder_id"] != finder_id:
                return False, "Unauthorized: you can only modify private details for your own listing."
            if owner["status"] != "active":
                return False, "Only active listings can be edited."

        conn.execute(
            "INSERT OR REPLACE INTO private_details "
            "(item_id, marks_scratches, contents, unique_identifiers, additional_info) "
            "VALUES (?,?,?,?,?)",
            (item_id, marks_scratches, contents, unique_identifiers, additional_info)
        )
        conn.commit()
        return True, "Private details saved."
    finally:
        conn.close()


def get_items(status: str = "active", search: str = "", category: str = "",
              colour: str = "", location: str = "", date_from: str = "", date_to: str = ""):
    """Fetch public item data with optional filters."""
    sql    = ("SELECT i.*, u.full_name AS finder_name "
              "FROM items i JOIN users u ON i.finder_id = u.id WHERE i.status = ?")
    params = [status]

    if search:
        sql += " AND (i.item_name LIKE ? OR i.description LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    if category:
        sql += " AND i.category = ?"
        params.append(category)
    if colour:
        sql += " AND i.colour LIKE ?"
        params.append(f"%{colour}%")
    if location:
        sql += " AND i.location_found = ?"
        params.append(location)
    if date_from:
        sql += " AND i.date_found >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND i.date_found <= ?"
        params.append(date_to)

    sql += " ORDER BY i.created_at DESC"

    conn = get_connection()
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_item_by_id(item_id: int):
    conn = get_connection()
    row = conn.execute(
        "SELECT i.*, u.full_name AS finder_name "
        "FROM items i JOIN users u ON i.finder_id = u.id WHERE i.id = ?",
        (item_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_items_by_finder(finder_id: int):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM items WHERE finder_id = ? ORDER BY created_at DESC", (finder_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_private_details(item_id: int, requester_id: int | None = None):
    """
    Retrieve private identifying details strictly for the authorized finder.
    Other students and administrators receive None so private details cannot
    leak through application UI or admin queries.
    """
    if requester_id is None:
        return None

    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT pd.* FROM private_details pd "
            "JOIN items i ON pd.item_id = i.id "
            "WHERE pd.item_id = ? AND i.finder_id = ?",
            (item_id, requester_id),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_private_details_for_ai(item_id: int):
    """
    Internal accessor exclusively for local AI claim verification.
    Must never be rendered in public search, claimant views, or admin views.
    """
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT marks_scratches, contents, unique_identifiers, additional_info "
            "FROM private_details WHERE item_id = ?",
            (item_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_item(
    item_id: int,
    item_name: str,
    category: str,
    colour: str,
    location_found: str,
    date_found: str,
    description: str,
    image_path: str | None = None,
    finder_id: int | None = None,
) -> tuple[bool, str]:
    """
    Update an item's public details.
    When *finder_id* is provided, enforces ownership and active status.
    Cleans up any replaced image file.
    """
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT finder_id, status, image_path FROM items WHERE id = ?", (item_id,)
        ).fetchone()
        if not existing:
            return False, "Listing not found."
        if finder_id is not None and existing["finder_id"] != finder_id:
            return False, "Unauthorized: you can only edit your own listings."
        if existing["status"] != "active":
            return False, "Only active listings can be edited."

        old_image = existing["image_path"]
        if image_path:
            conn.execute(
                "UPDATE items SET item_name=?,category=?,colour=?,location_found=?,"
                "date_found=?,description=?,image_path=? WHERE id=?",
                (item_name, category, colour, location_found, date_found, description, image_path, item_id),
            )
        else:
            conn.execute(
                "UPDATE items SET item_name=?,category=?,colour=?,location_found=?,"
                "date_found=?,description=? WHERE id=?",
                (item_name, category, colour, location_found, date_found, description, item_id),
            )
        conn.commit()

        if image_path and old_image and old_image != image_path:
            _unlink_image(old_image)
        return True, "Listing updated successfully."
    finally:
        conn.close()


def update_item_status(item_id: int, status: str) -> None:
    conn = get_connection()
    try:
        conn.execute("UPDATE items SET status=? WHERE id=?", (status, item_id))
        conn.commit()
    finally:
        conn.close()


def delete_item(
    item_id: int,
    finder_id: int | None = None,
    is_admin: bool = False,
) -> tuple[bool, str]:
    """
    Delete a listing and remove its uploaded image file.
    Non-admin callers must pass *finder_id* matching the item owner and the
    listing must still be active.
    """
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT finder_id, status, image_path FROM items WHERE id=?", (item_id,)
        ).fetchone()
        if not row:
            return False, "Listing not found."

        if not is_admin:
            if finder_id is None or row["finder_id"] != finder_id:
                return False, "Unauthorized: you can only delete your own listings."
            if row["status"] != "active":
                return False, "Only active listings can be deleted."

        conn.execute("DELETE FROM items WHERE id=?", (item_id,))
        conn.commit()
        _unlink_image(row["image_path"])
        return True, "Listing deleted."
    finally:
        conn.close()


def get_all_items_admin():
    conn = get_connection()
    rows = conn.execute(
        "SELECT i.*, u.full_name AS finder_name, u.email AS finder_email "
        "FROM items i JOIN users u ON i.finder_id = u.id ORDER BY i.created_at DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ══════════════════════════════════════════════════════════════════════════════
# CLAIM OPERATIONS
# ══════════════════════════════════════════════════════════════════════════════

def create_claim(
    item_id: int,
    claimant_id: int,
    marks_answer: str,
    contents_answer: str,
    unique_answer: str,
    score_marks: float,
    score_contents: float,
    score_unique: float,
    overall_score: float,
    confidence_level: str,
    ai_explanation: str,
    field_breakdown: str | None = None,
) -> int:
    conn = get_connection()
    try:
        item_row = conn.execute(
            "SELECT finder_id, status FROM items WHERE id = ?", (item_id,)
        ).fetchone()
        if not item_row:
            raise ValueError("Item not found.")
        if item_row["status"] != "active":
            raise ValueError("This item is no longer open for claims.")
        if item_row["finder_id"] == claimant_id:
            raise ValueError("You cannot claim an item you reported.")

        dup = conn.execute(
            "SELECT id FROM claims WHERE item_id=? AND claimant_id=? AND status NOT IN ('rejected')",
            (item_id, claimant_id),
        ).fetchone()
        if dup:
            raise ValueError("You already have an active or pending claim on this item.")

        c = conn.cursor()
        c.execute(
            "INSERT INTO claims (item_id, claimant_id, marks_answer, contents_answer, unique_answer, "
            "score_marks, score_contents, score_unique, overall_score, confidence_level, "
            "ai_explanation, field_breakdown) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                item_id,
                claimant_id,
                marks_answer,
                contents_answer,
                unique_answer,
                score_marks,
                score_contents,
                score_unique,
                overall_score,
                confidence_level,
                ai_explanation,
                field_breakdown,
            ),
        )
        claim_id = c.lastrowid
        conn.commit()
        return claim_id
    finally:
        conn.close()


def get_claims_on_item(item_id: int, finder_id: int | None = None):
    """Fetch claims on an item. If *finder_id* is given, enforces item ownership."""
    conn = get_connection()
    try:
        if finder_id is not None:
            item_row = conn.execute(
                "SELECT finder_id FROM items WHERE id = ?", (item_id,)
            ).fetchone()
            if not item_row or item_row["finder_id"] != finder_id:
                return []

        rows = conn.execute(
            "SELECT c.*, u.full_name AS claimant_name, u.email AS claimant_email, "
            "u.student_id AS claimant_student_id "
            "FROM claims c JOIN users u ON c.claimant_id = u.id "
            "WHERE c.item_id = ? ORDER BY c.created_at DESC",
            (item_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_claims_by_user(user_id: int):
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT c.id, c.item_id, c.claimant_id, c.marks_answer, c.contents_answer, "
            "c.unique_answer, c.status, c.created_at, "
            "i.item_name, i.category, i.colour, i.location_found, "
            "i.image_path, i.status AS item_status, i.finder_id AS item_finder_id, "
            "u.full_name AS finder_name "
            "FROM claims c "
            "JOIN items i ON c.item_id = i.id "
            "JOIN users u ON i.finder_id = u.id "
            "WHERE c.claimant_id = ? ORDER BY c.created_at DESC",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_claim_by_id(claim_id: int, requester_id: int | None = None):
    """Fetch a claim. If *requester_id* is given, enforces finder or claimant access."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT c.*, u.full_name AS claimant_name, u.email AS claimant_email, "
            "u.student_id AS claimant_student_id, i.item_name, i.finder_id "
            "FROM claims c JOIN users u ON c.claimant_id = u.id "
            "JOIN items i ON c.item_id = i.id WHERE c.id = ?",
            (claim_id,),
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        if requester_id is not None and requester_id not in (data["claimant_id"], data["finder_id"]):
            return None
        return data
    finally:
        conn.close()


def update_claim_status(claim_id: int, status: str) -> None:
    conn = get_connection()
    try:
        conn.execute("UPDATE claims SET status=? WHERE id=?", (status, claim_id))
        conn.commit()
    finally:
        conn.close()


def accept_claim(claim_id: int, finder_id: int) -> tuple[bool, str]:
    """
    Atomically accept a pending claim as the authorized finder:
      • Verify finder owns the item and item is active
      • Mark claim 'accepted' and item 'claimed'
      • Pause other 'pending' claims on the same item
      • Ensure return_confirmations record exists
      • Notify accepted claimant (and paused claimants)
    """
    conn = get_connection()
    try:
        with conn:
            row = conn.execute(
                "SELECT c.id, c.item_id, c.claimant_id, c.status, i.finder_id, i.status AS item_status, i.item_name "
                "FROM claims c JOIN items i ON c.item_id = i.id WHERE c.id = ?",
                (claim_id,),
            ).fetchone()
            if not row:
                return False, "Claim not found."
            if row["finder_id"] != finder_id:
                return False, "Unauthorized: only the finder can accept this claim."
            if row["status"] != "pending":
                return False, f"Cannot accept a claim with status '{row['status']}'."
            if row["item_status"] != "active":
                return False, "Another claim has already been accepted for this item."

            conn.execute("UPDATE claims SET status='accepted' WHERE id=?", (claim_id,))
            conn.execute("UPDATE items SET status='claimed' WHERE id=?", (row["item_id"],))

            paused_rows = conn.execute(
                "SELECT id, claimant_id FROM claims WHERE item_id=? AND id!=? AND status='pending'",
                (row["item_id"], claim_id),
            ).fetchall()
            conn.execute(
                "UPDATE claims SET status='paused' WHERE item_id=? AND id!=? AND status='pending'",
                (row["item_id"], claim_id),
            )
            conn.execute(
                "INSERT OR IGNORE INTO return_confirmations (claim_id) VALUES (?)",
                (claim_id,),
            )
            conn.execute(
                "INSERT INTO notifications (user_id, message, notif_type, related_id) VALUES (?,?,?,?)",
                (
                    row["claimant_id"],
                    f"🎉 Your claim for '{row['item_name']}' was accepted! Open the Chats tab to arrange handover.",
                    "claim_accepted",
                    claim_id,
                ),
            )
            for p_row in paused_rows:
                conn.execute(
                    "INSERT INTO notifications (user_id, message, notif_type, related_id) VALUES (?,?,?,?)",
                    (
                        p_row["claimant_id"],
                        f"⏸ Your claim for '{row['item_name']}' is paused while another claim is under review.",
                        "claim_paused",
                        p_row["id"],
                    ),
                )
        return True, "Claim accepted and private chat opened."
    finally:
        conn.close()


def reject_claim(claim_id: int, finder_id: int) -> tuple[bool, str]:
    """Reject a pending claim as the authorized finder and notify the claimant."""
    conn = get_connection()
    try:
        with conn:
            row = conn.execute(
                "SELECT c.id, c.claimant_id, c.status, i.finder_id, i.item_name "
                "FROM claims c JOIN items i ON c.item_id = i.id WHERE c.id = ?",
                (claim_id,),
            ).fetchone()
            if not row:
                return False, "Claim not found."
            if row["finder_id"] != finder_id:
                return False, "Unauthorized: only the finder can reject this claim."
            if row["status"] != "pending":
                return False, f"Cannot reject a claim with status '{row['status']}'."

            conn.execute("UPDATE claims SET status='rejected' WHERE id=?", (claim_id,))
            conn.execute(
                "INSERT INTO notifications (user_id, message, notif_type, related_id) VALUES (?,?,?,?)",
                (
                    row["claimant_id"],
                    f"❌ Your claim for '{row['item_name']}' was not accepted by the finder.",
                    "claim_rejected",
                    claim_id,
                ),
            )
        return True, "Claim rejected."
    finally:
        conn.close()


def has_existing_claim(item_id: int, claimant_id: int) -> bool:
    conn = get_connection()
    row = conn.execute(
        "SELECT id FROM claims WHERE item_id=? AND claimant_id=? AND status NOT IN ('rejected')",
        (item_id, claimant_id)
    ).fetchone()
    conn.close()
    return row is not None


def pause_other_claims(item_id: int, except_claim_id: int) -> None:
    conn = get_connection()
    conn.execute(
        "UPDATE claims SET status='paused' WHERE item_id=? AND id!=? AND status='pending'",
        (item_id, except_claim_id)
    )
    conn.commit()
    conn.close()


def get_all_claims_admin():
    """Return claim moderation metadata only (no private details or raw verification answers)."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT c.id, c.item_id, c.claimant_id, c.overall_score, c.confidence_level, "
            "c.status, c.created_at, i.item_name, u.full_name AS claimant_name, u.email AS claimant_email "
            "FROM claims c JOIN items i ON c.item_id = i.id "
            "JOIN users u ON c.claimant_id = u.id ORDER BY c.created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def admin_delete_claim(claim_id: int) -> None:
    conn = get_connection()
    conn.execute("DELETE FROM claims WHERE id=?", (claim_id,))
    conn.commit()
    conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# MESSAGE OPERATIONS
# ══════════════════════════════════════════════════════════════════════════════

def send_message(claim_id: int, sender_id: int, content: str) -> tuple[bool, str]:
    """Send a chat message strictly between authorized participants of an accepted claim."""
    text = (content or "").strip()
    if not text:
        return False, "Message cannot be empty."

    conn = get_connection()
    try:
        claim_row = conn.execute(
            "SELECT c.claimant_id, c.status, i.finder_id "
            "FROM claims c JOIN items i ON c.item_id = i.id WHERE c.id = ?",
            (claim_id,),
        ).fetchone()
        if not claim_row:
            return False, "Chat not found."
        if sender_id not in (claim_row["claimant_id"], claim_row["finder_id"]):
            return False, "Unauthorized: you are not a participant in this chat."
        if claim_row["status"] != "accepted":
            return False, "Chat is only open while the accepted claim is active."

        conn.execute(
            "INSERT INTO messages (claim_id, sender_id, content) VALUES (?,?,?)",
            (claim_id, sender_id, text),
        )
        conn.commit()
        return True, "Message sent."
    finally:
        conn.close()


def get_messages(claim_id: int, requester_id: int | None = None):
    """Fetch messages in a chat. If *requester_id* is given, enforces participant access."""
    conn = get_connection()
    try:
        if requester_id is not None:
            claim_row = conn.execute(
                "SELECT c.claimant_id, c.status, i.finder_id "
                "FROM claims c JOIN items i ON c.item_id = i.id WHERE c.id = ?",
                (claim_id,),
            ).fetchone()
            if not claim_row or requester_id not in (claim_row["claimant_id"], claim_row["finder_id"]):
                return []
            if claim_row["status"] not in ("accepted", "completed"):
                return []

        rows = conn.execute(
            "SELECT m.*, u.full_name AS sender_name "
            "FROM messages m JOIN users u ON m.sender_id = u.id "
            "WHERE m.claim_id = ? ORDER BY m.created_at ASC",
            (claim_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def mark_messages_read(claim_id: int, reader_id: int) -> None:
    """Mark all messages in a chat as read except those sent by the reader."""
    conn = get_connection()
    try:
        claim_row = conn.execute(
            "SELECT c.claimant_id, i.finder_id "
            "FROM claims c JOIN items i ON c.item_id = i.id WHERE c.id = ?",
            (claim_id,),
        ).fetchone()
        if not claim_row or reader_id not in (claim_row["claimant_id"], claim_row["finder_id"]):
            return
        conn.execute(
            "UPDATE messages SET is_read=1 WHERE claim_id=? AND sender_id!=? AND is_read=0",
            (claim_id, reader_id),
        )
        conn.commit()
    finally:
        conn.close()


def get_unread_message_count(user_id: int) -> int:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM messages m "
            "JOIN claims c ON m.claim_id = c.id "
            "JOIN items i ON c.item_id = i.id "
            "WHERE (c.claimant_id=? OR i.finder_id=?) "
            "AND m.sender_id!=? AND m.is_read=0 AND c.status='accepted'",
            (user_id, user_id, user_id),
        ).fetchone()
        return row["cnt"] if row else 0
    finally:
        conn.close()


def get_user_chats(user_id: int):
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT c.id AS claim_id, c.item_id, c.claimant_id, c.status, "
            "i.item_name, i.finder_id, "
            "u1.full_name AS claimant_name, u2.full_name AS finder_name "
            "FROM claims c "
            "JOIN items i ON c.item_id = i.id "
            "JOIN users u1 ON c.claimant_id = u1.id "
            "JOIN users u2 ON i.finder_id = u2.id "
            "WHERE (c.claimant_id=? OR i.finder_id=?) AND c.status IN ('accepted', 'completed') "
            "ORDER BY CASE WHEN c.status='accepted' THEN 0 ELSE 1 END, c.created_at DESC",
            (user_id, user_id),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# NOTIFICATION OPERATIONS
# ══════════════════════════════════════════════════════════════════════════════

def create_notification(user_id: int, message: str, notif_type: str, related_id=None) -> None:
    conn = get_connection()
    conn.execute(
        "INSERT INTO notifications (user_id, message, notif_type, related_id) VALUES (?,?,?,?)",
        (user_id, message, notif_type, related_id)
    )
    conn.commit()
    conn.close()


def get_notifications(user_id: int, limit: int = 50):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
        (user_id, limit)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_unread_notification_count(user_id: int) -> int:
    conn = get_connection()
    row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM notifications WHERE user_id=? AND is_read=0",
        (user_id,)
    ).fetchone()
    conn.close()
    return row["cnt"] if row else 0


def mark_notification_read(notif_id: int) -> None:
    conn = get_connection()
    conn.execute("UPDATE notifications SET is_read=1 WHERE id=?", (notif_id,))
    conn.commit()
    conn.close()


def mark_all_notifications_read(user_id: int) -> None:
    conn = get_connection()
    conn.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# RETURN CONFIRMATION OPERATIONS
# ══════════════════════════════════════════════════════════════════════════════

def get_or_create_return_confirmation(claim_id: int) -> dict:
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM return_confirmations WHERE claim_id=?", (claim_id,)
    ).fetchone()
    if not row:
        conn.execute(
            "INSERT INTO return_confirmations (claim_id) VALUES (?)", (claim_id,)
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM return_confirmations WHERE claim_id=?", (claim_id,)
        ).fetchone()
    conn.close()
    return dict(row) if row else {}


def confirm_return(claim_id: int, role: str, user_id: int | None = None):
    """
    Record one side's confirmation of return.
    role: 'finder' | 'claimant'
    When *user_id* is provided, verifies that the caller matches *role*.
    Returns (both_confirmed: bool, finder_confirmed: int, claimant_confirmed: int)
    """
    if role not in ("finder", "claimant"):
        raise ValueError("role must be 'finder' or 'claimant'")

    conn = get_connection()
    try:
        with conn:
            claim_info = conn.execute(
                "SELECT c.claimant_id, c.status, i.finder_id, i.id AS item_id "
                "FROM claims c JOIN items i ON c.item_id = i.id WHERE c.id=?",
                (claim_id,),
            ).fetchone()
            if not claim_info:
                raise ValueError("Claim not found.")
            if claim_info["status"] not in ("accepted", "completed"):
                raise ValueError("Return can only be confirmed for an accepted claim.")
            if user_id is not None:
                expected_id = claim_info["finder_id"] if role == "finder" else claim_info["claimant_id"]
                if user_id != expected_id:
                    raise PermissionError("Unauthorized return confirmation.")

            exists = conn.execute(
                "SELECT id FROM return_confirmations WHERE claim_id=?", (claim_id,)
            ).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO return_confirmations (claim_id) VALUES (?)", (claim_id,)
                )

            if role == "finder":
                conn.execute(
                    "UPDATE return_confirmations SET finder_confirmed=1 WHERE claim_id=?",
                    (claim_id,),
                )
            else:
                conn.execute(
                    "UPDATE return_confirmations SET claimant_confirmed=1 WHERE claim_id=?",
                    (claim_id,),
                )

            record = conn.execute(
                "SELECT * FROM return_confirmations WHERE claim_id=?", (claim_id,)
            ).fetchone()

            fc = record["finder_confirmed"]
            cc = record["claimant_confirmed"]

            if fc and cc:
                conn.execute(
                    "UPDATE return_confirmations SET confirmed_at=CURRENT_TIMESTAMP WHERE claim_id=?",
                    (claim_id,),
                )
                conn.execute(
                    "UPDATE items SET status='returned' WHERE id=?",
                    (claim_info["item_id"],),
                )
                conn.execute(
                    "UPDATE claims SET status='completed' WHERE id=?", (claim_id,)
                )
                return True, fc, cc

        return False, fc, cc
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# ADMIN STATISTICS
# ══════════════════════════════════════════════════════════════════════════════

def get_stats() -> dict:
    conn = get_connection()
    stats = {
        "total_users":     conn.execute("SELECT COUNT(*) FROM users WHERE is_admin=0").fetchone()[0],
        "active_listings": conn.execute("SELECT COUNT(*) FROM items WHERE status='active'").fetchone()[0],
        "returned_items":  conn.execute("SELECT COUNT(*) FROM items WHERE status='returned'").fetchone()[0],
        "pending_claims":  conn.execute("SELECT COUNT(*) FROM claims WHERE status='pending'").fetchone()[0],
        "total_items":     conn.execute("SELECT COUNT(*) FROM items").fetchone()[0],
        "total_claims":    conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0],
    }
    conn.close()
    return stats
