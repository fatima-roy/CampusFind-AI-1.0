"""
auth.py — Authentication and input-validation helpers for CampusFind AI.

Responsibilities:
  • bcrypt password hashing and verification
  • UOL student email-domain validation (@student.uol.edu.pk)
    (Note: validates domain format only; live SMTP OTP email verification is
     disabled by default and reserved as an optional future feature.)
  • Student ID, full name, and password-strength validation
  • Separate student and admin login helpers with sanitized user dicts
"""

import os
import re
from typing import Optional
import bcrypt
from config import get_setting

STUDENT_DOMAIN = "@student.uol.edu.pk"


# ── Configuration Helpers ──────────────────────────────────────────────────────

def is_smtp_verification_enabled() -> bool:
    """
    Return True only if optional SMTP email OTP verification is explicitly enabled.
    Currently kept optional/disabled by default; registration relies on domain validation.
    """
    return (get_setting("SMTP_ENABLED", "false") or "false").strip().lower() == "true"


def sanitize_user(user_row: dict) -> dict:
    """Return a copy of the user record without sensitive fields like password_hash."""
    return {k: v for k, v in user_row.items() if k != "password_hash"}


# ── Password Helpers ───────────────────────────────────────────────────────────

def hash_password(password: str) -> str:
    """Return a salted bcrypt hash of *password*."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    """Return True if *password* matches the stored bcrypt *hashed* value."""
    if not password or not hashed:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


# ── Validators ─────────────────────────────────────────────────────────────────

def validate_full_name(full_name: str) -> tuple[bool, str]:
    """Ensure full name has at least 3 non-whitespace characters."""
    cleaned = (full_name or "").strip()
    if len(cleaned) < 3:
        return False, "Full name must be at least 3 characters."
    if len(cleaned) > 100:
        return False, "Full name must be 100 characters or fewer."
    return True, ""


def validate_email(email: str) -> tuple[bool, str]:
    """
    Enforce UOL student email-domain format (@student.uol.edu.pk).

    Important: This validates the email format and university domain only;
    it does not send an SMTP verification code unless SMTP is enabled later.
    """
    cleaned = (email or "").strip().lower()
    if not cleaned:
        return False, "Email is required."
    if not cleaned.endswith(STUDENT_DOMAIN):
        return False, f"Only UOL student emails are accepted (must end in {STUDENT_DOMAIN})."
    if not re.match(r"^[a-z0-9._%+\-]+@student\.uol\.edu\.pk$", cleaned):
        return False, "Invalid email format."
    return True, ""


def validate_password(password: str) -> tuple[bool, str]:
    """Enforce minimum password strength (8+ chars, upper, lower, digit)."""
    pwd = password or ""
    if len(pwd) < 8:
        return False, "Password must be at least 8 characters."
    if not re.search(r"[A-Z]", pwd):
        return False, "Password must contain at least one uppercase letter."
    if not re.search(r"[a-z]", pwd):
        return False, "Password must contain at least one lowercase letter."
    if not re.search(r"\d", pwd):
        return False, "Password must contain at least one digit."
    return True, ""


def validate_student_id(student_id: str) -> tuple[bool, str]:
    """
    Validate UOL student ID formats such as:
      • 2021-CS-123
      • 70091234 (numeric SAP ID)
      • L1F21BSCS001
    """
    sid = (student_id or "").strip().upper()
    if not re.match(r"^[A-Z0-9][A-Z0-9\-]{4,19}$", sid):
        return (
            False,
            "Student ID must be 5–20 letters/digits/hyphens (e.g. 2021-CS-123 or 70091234).",
        )
    return True, ""


# ── High-Level Auth Functions ──────────────────────────────────────────────────

def register_user(
    full_name: str,
    student_id: str,
    email: str,
    password: str,
    confirm_password: str,
) -> tuple[bool, str]:
    """
    Validate registration inputs, enforce @student.uol.edu.pk domain check,
    hash password with bcrypt, and insert the student into SQLite.
    Returns (success, message).
    """
    from database import create_user

    ok, msg = validate_full_name(full_name)
    if not ok:
        return False, msg

    ok, msg = validate_student_id(student_id)
    if not ok:
        return False, msg

    ok, msg = validate_email(email)
    if not ok:
        return False, msg

    ok, msg = validate_password(password)
    if not ok:
        return False, msg

    if password != confirm_password:
        return False, "Passwords do not match."

    created, create_msg = create_user(
        full_name.strip(),
        student_id.strip().upper(),
        email.strip().lower(),
        hash_password(password),
    )
    if created and not is_smtp_verification_enabled():
        return True, (
            f"{create_msg} Email domain ({STUDENT_DOMAIN}) validated "
            "(live email OTP verification is currently optional/off)."
        )
    return created, create_msg


def login_user(
    email: str,
    password: str,
    expected_role: Optional[str] = None,
) -> tuple[Optional[dict], str]:
    """
    Authenticate a user (student or admin) and return (sanitized_user_dict | None, message).

    expected_role:
      • None      – allow either student or admin
      • 'student' – allow only non-admin student accounts
      • 'admin'   – allow only admin accounts (is_admin == 1)
    """
    from database import get_user_by_email

    cleaned_email = (email or "").strip().lower()
    if not cleaned_email or not password:
        return None, "Please enter your email and password."

    user = get_user_by_email(cleaned_email)
    if not user:
        return None, "Invalid email or password."

    if not user.get("is_active", 1):
        return None, "Your account has been deactivated. Please contact the administrator."

    if not verify_password(password, user["password_hash"]):
        return None, "Invalid email or password."

    is_admin = bool(user.get("is_admin", 0))
    if expected_role == "admin" and not is_admin:
        return None, "Access denied. Administrator account required."
    if expected_role == "student" and is_admin:
        return None, "Please sign in using the Admin Login tab."

    return sanitize_user(user), "Login successful!"


def login_student(email: str, password: str) -> tuple[Optional[dict], str]:
    """Authenticate a student account."""
    return login_user(email, password, expected_role="student")


def login_admin(email: str, password: str) -> tuple[Optional[dict], str]:
    """Authenticate an administrator account."""
    return login_user(email, password, expected_role="admin")
