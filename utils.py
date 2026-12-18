"""
utils.py — Shared utilities for CampusFind AI.

Provides:
  • Full CSS theme injection (maroon #800000 / white #ffffff / light grey borders)
  • Responsive layout & mobile-friendly sidebar toggle
  • Session-state authentication and role-based page protection (require_login, require_admin)
  • Image validation (extension, size, Pillow integrity check) & safe saving
  • Formatting helpers and reusable UI widgets
"""

import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

import streamlit as st
from PIL import Image, UnidentifiedImageError

from auth import sanitize_user
from database import (
    BASE_DIR,
    UPLOADS_DIR,
    get_unread_message_count,
    get_unread_notification_count,
    get_user_by_id,
)

MAX_IMAGE_SIZE_MB = 5
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png"}

CATEGORIES = [
    "Electronics",
    "Bags & Accessories",
    "Wallets & Purses",
    "Clothing & Footwear",
    "Stationery & Books",
    "Keys & ID Cards",
    "Jewellery & Accessories",
    "Sports & Fitness",
    "Other",
]

LOCATIONS = [
    "Library",
    "Cafeteria",
    "Main Block",
    "Engineering Block",
    "Computer Science Block",
    "Sports Complex",
    "Parking Area",
    "Administration Block",
    "Auditorium",
    "Lab (specify in description)",
    "Other",
]


# ══════════════════════════════════════════════════════════════════════════════
# CSS THEME (Maroon #800000 + White #FFFFFF + Light Grey Borders)
# ══════════════════════════════════════════════════════════════════════════════

def inject_css(hide_admin_nav: bool = False) -> None:
    """Inject the CampusFind AI maroon/white responsive CSS theme."""
    admin_nav_css = ""
    if hide_admin_nav:
        admin_nav_css = """
[data-testid="stSidebarNav"] a[href*="Admin"] {
    display: none !important;
}
"""

    st.markdown(f"""
<style>
/* ── Typography & Base ───────────────────────────────────────────────────── */
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"] {{
    font-family: 'Inter', sans-serif !important;
    color: #1a1a1a;
}}

.stApp,
[data-testid="stAppViewContainer"],
[data-testid="stMain"] {{
    background-color: #ffffff;
    overflow-x: hidden !important;
    max-width: 100vw !important;
}}

.main .block-container,
[data-testid="stMainBlockContainer"] {{
    padding-top: 1.4rem;
    padding-bottom: 2.5rem;
    max-width: 1140px;
    box-sizing: border-box !important;
}}

/* ── Header & Mobile Sidebar Toggle (keep hamburger accessible!) ─────────── */
[data-testid="stHeader"] {{
    background: transparent !important;
}}
[data-testid="stHeader"] button {{
    visibility: visible !important;
}}
[data-testid="stAppDeployButton"],
[data-testid="stMainMenu"],
#MainMenu,
footer {{
    display: none !important;
}}
[data-testid="collapsedControl"],
[data-testid="collapsedControl"] *,
[data-testid="stExpandSidebarButton"],
[data-testid="stExpandSidebarButton"] * {{
    visibility: visible !important;
    color: #800000 !important;
    fill: #800000 !important;
}}

/* ── Sidebar ─────────────────────────────────────────────────────────────── */
[data-testid="stSidebar"] {{
    background: linear-gradient(175deg, #800000 0%, #5c0000 100%) !important;
    border-right: 1px solid #6b0000;
}}
[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3,
[data-testid="stSidebar"] p,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] small,
[data-testid="stSidebar"] .stMarkdown {{
    color: #ffffff !important;
}}
[data-testid="stSidebar"] input,
[data-testid="stSidebar"] textarea,
[data-testid="stSidebar"] [data-baseweb="select"] * {{
    color: #1a1a1a !important;
}}
[data-testid="stSidebar"] hr {{
    border-color: rgba(255, 255, 255, 0.22) !important;
}}
[data-testid="stSidebarNav"] a {{
    color: rgba(255, 255, 255, 0.88) !important;
    border-radius: 8px;
    padding: 0.45rem 0.8rem !important;
    transition: background 0.2s;
}}
[data-testid="stSidebarNav"] a span {{
    color: #ffffff !important;
}}
[data-testid="stSidebarNav"] a:hover,
[data-testid="stSidebarNav"] [aria-current="page"] {{
    background: rgba(255, 255, 255, 0.18) !important;
    color: #ffffff !important;
}}
[data-testid="stSidebarCollapseButton"],
[data-testid="stSidebarCollapseButton"] *,
[data-testid="stSidebar"] button[kind="header"],
[data-testid="stSidebar"] button[kind="header"] * {{
    color: #ffffff !important;
    fill: #ffffff !important;
}}
{admin_nav_css}

/* ── Primary & Form Buttons ──────────────────────────────────────────────── */
.stButton > button,
.stFormSubmitButton > button {{
    background: #800000 !important;
    color: #ffffff !important;
    border: 1px solid #800000 !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
    font-size: 0.9rem !important;
    padding: 0.55rem 1.3rem !important;
    transition: background 0.18s ease, transform 0.1s ease, box-shadow 0.18s ease !important;
    box-shadow: 0 2px 8px rgba(128, 0, 0, 0.22) !important;
}}
.stButton > button:hover,
.stFormSubmitButton > button:hover {{
    background: #9c0000 !important;
    border-color: #9c0000 !important;
    transform: translateY(-1px) !important;
    box-shadow: 0 4px 14px rgba(128, 0, 0, 0.32) !important;
}}
.stButton > button:active,
.stFormSubmitButton > button:active {{
    transform: translateY(0) !important;
}}
[data-testid="stSidebar"] .stButton > button {{
    background: rgba(255, 255, 255, 0.16) !important;
    border: 1px solid rgba(255, 255, 255, 0.45) !important;
    color: #ffffff !important;
    box-shadow: none !important;
}}
[data-testid="stSidebar"] .stButton > button:hover {{
    background: rgba(255, 255, 255, 0.26) !important;
}}

/* ── Inputs & Selectboxes ────────────────────────────────────────────────── */
.stTextInput input,
.stTextArea textarea,
.stDateInput input {{
    background-color: #ffffff !important;
    color: #1a1a1a !important;
    border: 1.5px solid #d9d9d9 !important;
    border-radius: 10px !important;
    font-family: 'Inter', sans-serif !important;
    transition: border-color 0.18s, box-shadow 0.18s !important;
}}
.stTextInput input:focus,
.stTextArea textarea:focus {{
    border-color: #800000 !important;
    box-shadow: 0 0 0 3px rgba(128, 0, 0, 0.12) !important;
    outline: none !important;
}}
.stSelectbox > div > div {{
    border-radius: 10px !important;
    border: 1.5px solid #d9d9d9 !important;
    background-color: #ffffff !important;
}}

/* ── Cards ───────────────────────────────────────────────────────────────── */
.cf-card {{
    background: #ffffff;
    border: 1px solid #e2e2e2;
    border-radius: 14px;
    padding: 1.25rem 1.5rem;
    margin-bottom: 1rem;
    box-shadow: 0 2px 10px rgba(0, 0, 0, 0.045);
    transition: box-shadow 0.2s, transform 0.2s;
}}
.cf-card:hover {{
    box-shadow: 0 6px 22px rgba(128, 0, 0, 0.10);
    transform: translateY(-2px);
}}
.cf-card-header {{
    font-size: 1.08rem;
    font-weight: 700;
    color: #800000;
    padding-bottom: 0.55rem;
    margin-bottom: 0.65rem;
    border-bottom: 2px solid #f2e4e4;
}}
.cf-auth-card,
[data-testid="stVerticalBlockBorderWrapper"] {{
    background: #ffffff;
    border: 1px solid #e2e2e2 !important;
    border-radius: 16px !important;
    box-shadow: 0 4px 18px rgba(0, 0, 0, 0.055);
}}
.cf-hero-title {{
    font-size: 3.1rem;
    font-weight: 900;
    color: #800000;
    line-height: 1.08;
    margin-top: 0.8rem;
}}
.cf-feature-tile {{
    background: #ffffff;
    border: 1px solid #e5e5e5;
    border-radius: 12px;
    padding: 0.85rem 0.9rem;
    min-width: 105px;
    flex: 1 1 105px;
    box-sizing: border-box;
    box-shadow: 0 1px 6px rgba(0, 0, 0, 0.035);
}}

/* ── Page Header Banner ──────────────────────────────────────────────────── */
.cf-page-header {{
    background: linear-gradient(135deg, #800000 0%, #a00000 100%);
    color: #ffffff;
    padding: 1.4rem 1.8rem;
    border-radius: 14px;
    margin-bottom: 1.4rem;
    box-shadow: 0 4px 18px rgba(128, 0, 0, 0.24);
}}
.cf-page-header h1 {{
    margin: 0;
    font-size: 1.65rem;
    font-weight: 800;
    color: #ffffff !important;
}}
.cf-page-header p {{
    margin: 0.3rem 0 0;
    opacity: 0.9;
    font-size: 0.93rem;
    color: #ffffff !important;
}}

/* ── Tabs ────────────────────────────────────────────────────────────────── */
.stTabs [data-baseweb="tab-list"] {{
    gap: 6px;
    background: #f5f5f5;
    border: 1px solid #e5e5e5;
    padding: 5px;
    border-radius: 11px;
    flex-wrap: wrap;
}}
.stTabs [data-baseweb="tab"] {{
    border-radius: 8px !important;
    font-weight: 600 !important;
    color: #555555 !important;
    padding: 0.45rem 0.9rem !important;
    white-space: nowrap !important;
}}
.stTabs [aria-selected="true"] {{
    background: #800000 !important;
    color: #ffffff !important;
}}

/* ── Badges ──────────────────────────────────────────────────────────────── */
.cf-badge {{
    display: inline-block;
    padding: 0.2rem 0.65rem;
    border-radius: 20px;
    font-size: 0.74rem;
    font-weight: 700;
    letter-spacing: 0.03em;
}}
.badge-active    {{ background: #e8f5e9; color: #2e7d32; }}
.badge-returned  {{ background: #f3e5f5; color: #6a1b9a; }}
.badge-claimed   {{ background: #e3f2fd; color: #1565c0; }}
.badge-pending   {{ background: #fff3e0; color: #e65100; }}
.badge-accepted  {{ background: #e3f2fd; color: #1565c0; }}
.badge-rejected  {{ background: #fce4ec; color: #880e4f; }}
.badge-paused    {{ background: #f5f5f5; color: #616161; }}
.badge-completed {{ background: #e8f5e9; color: #1b5e20; }}
.badge-high      {{ background: #e8f5e9; color: #2e7d32; }}
.badge-medium    {{ background: #fff3e0; color: #e65100; }}
.badge-low       {{ background: #fce4ec; color: #880e4f; }}
.badge-maroon    {{ background: #fdecec; color: #800000; border: 1px solid #f2c6c6; }}

/* ── Score Bars ──────────────────────────────────────────────────────────── */
.score-wrap  {{ margin: 0.4rem 0; }}
.score-label {{
    font-size: 0.84rem;
    color: #555555;
    display: flex;
    justify-content: space-between;
}}
.score-track {{
    height: 8px;
    border-radius: 4px;
    background: #efefef;
    margin-top: 4px;
    overflow: hidden;
}}
.score-fill {{
    height: 100%;
    border-radius: 4px;
    transition: width 0.5s ease;
}}

/* ── Chat Bubbles ────────────────────────────────────────────────────────── */
.bubble-right {{
    background: #800000;
    color: #ffffff;
    border-radius: 18px 18px 4px 18px;
    padding: 0.6rem 1rem;
    margin: 0.3rem 0;
    margin-left: 15%;
    max-width: 85%;
    word-break: break-word;
    display: inline-block;
}}
.bubble-left {{
    background: #f5f5f5;
    color: #1a1a1a;
    border: 1px solid #e5e5e5;
    border-radius: 18px 18px 18px 4px;
    padding: 0.6rem 1rem;
    margin: 0.3rem 0;
    margin-right: 15%;
    max-width: 85%;
    word-break: break-word;
    display: inline-block;
}}
.bubble-meta {{
    font-size: 0.72rem;
    color: #999999;
    margin-top: 2px;
}}

/* ── Alert Boxes ─────────────────────────────────────────────────────────── */
.cf-info {{
    background: #fffaf0;
    border: 1px solid #f0e1c0;
    border-left: 4px solid #d97706;
    padding: 0.8rem 1rem;
    border-radius: 8px;
    font-size: 0.88rem;
    color: #5c4314;
    margin: 0.6rem 0;
}}
.cf-success {{
    background: #f0faf2;
    border: 1px solid #cbead1;
    border-left: 4px solid #2e7d32;
    padding: 0.8rem 1rem;
    border-radius: 8px;
    font-size: 0.88rem;
    color: #1b5e20;
    margin: 0.6rem 0;
}}
.cf-error {{
    background: #fdf2f4;
    border: 1px solid #f4cad3;
    border-left: 4px solid #800000;
    padding: 0.85rem 1rem;
    border-radius: 8px;
    font-size: 0.9rem;
    color: #6b0000;
    margin: 0.6rem 0;
}}

/* ── Metric Values ───────────────────────────────────────────────────────── */
[data-testid="stMetricValue"] {{
    color: #800000 !important;
    font-weight: 800 !important;
}}

/* ── Responsive Adjustments ──────────────────────────────────────────────── */
@media (max-width: 768px) {{
    .main .block-container,
    [data-testid="stMainBlockContainer"] {{
        padding: 0.75rem 0.85rem 2rem !important;
        max-width: 100% !important;
        width: 100% !important;
    }}
    [data-testid="stHorizontalBlock"] {{
        flex-direction: column !important;
        flex-wrap: wrap !important;
    }}
    [data-testid="stColumn"] {{
        width: 100% !important;
        flex: 1 1 100% !important;
        min-width: 0 !important;
        max-width: 100% !important;
    }}
    [data-testid="stVerticalBlock"],
    [data-testid="stVerticalBlockBorderWrapper"],
    [data-testid="stElementContainer"],
    [data-testid="stMarkdownContainer"] {{
        min-width: 0 !important;
        max-width: calc(100vw - 1.7rem) !important;
        box-sizing: border-box !important;
    }}
    .cf-feature-tile {{
        flex: 1 1 100% !important;
        width: 100% !important;
    }}
    .cf-hero-title {{
        font-size: 2.2rem !important;
    }}
    .stTabs [data-baseweb="tab"] {{
        font-size: 0.76rem !important;
        padding: 0.38rem 0.55rem !important;
    }}
    .cf-page-header {{
        padding: 1rem 1.2rem;
    }}
    .cf-page-header h1 {{
        font-size: 1.3rem;
    }}
    .cf-auth-card {{
        padding: 1.1rem;
    }}
    .bubble-right, .bubble-left {{
        margin-left: 0;
        margin-right: 0;
        max-width: 95%;
    }}
}}
</style>
""", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# AUTHENTICATION & ROLE-BASED PAGE PROTECTION
# ══════════════════════════════════════════════════════════════════════════════

def require_login() -> dict:
    """
    Protect a page so only active, logged-in users can view it.
    Re-validates the session against SQLite and stops execution if unauthorized.
    """
    session_user = st.session_state.get("user")
    inject_css(hide_admin_nav=not bool(session_user and session_user.get("is_admin")))

    if not session_user or "id" not in session_user:
        st.markdown(
            '<div class="cf-error" style="margin-top:1.5rem">'
            '🔒 <strong>Authentication Required:</strong> Please sign in to access this page.'
            '</div>',
            unsafe_allow_html=True,
        )
        if st.button("🔑 Go to Login Page", key="guard_go_login"):
            st.switch_page("app.py")
        st.stop()

    db_user = get_user_by_id(session_user["id"])
    if not db_user or not db_user.get("is_active", 1):
        st.session_state.clear()
        st.markdown(
            '<div class="cf-error" style="margin-top:1.5rem">'
            '🔒 <strong>Session Ended:</strong> Your account is inactive or no longer exists.'
            '</div>',
            unsafe_allow_html=True,
        )
        if st.button("🔑 Return to Login", key="guard_session_ended"):
            st.switch_page("app.py")
        st.stop()

    clean_user = sanitize_user(db_user)
    st.session_state["user"] = clean_user
    return clean_user


def require_admin() -> dict:
    """
    Protect administrator pages so students cannot access them,
    even via direct URL navigation.
    """
    user = require_login()
    if not user.get("is_admin"):
        st.markdown(
            '<div class="cf-error" style="margin-top:1.5rem">'
            '⛔ <strong>Access Denied:</strong> Administrator privileges are required for this page.'
            '</div>',
            unsafe_allow_html=True,
        )
        if (BASE_DIR / "pages" / "01_Dashboard.py").exists():
            if st.button("🏠 Return to Student Dashboard", key="guard_back_dash"):
                st.switch_page("pages/01_Dashboard.py")
        elif st.button("🏠 Return Home", key="guard_back_home"):
            st.switch_page("app.py")
        st.stop()
    return user


# ══════════════════════════════════════════════════════════════════════════════
# IMAGE HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def validate_image(uploaded_file) -> tuple[bool, str]:
    """
    Validate uploaded image extension, size limit (5 MB), actual image
    integrity, and real Pillow format (JPEG/PNG only) to block spoofed files.
    """
    if uploaded_file is None:
        return True, ""

    raw_name = os.path.basename(uploaded_file.name or "")
    ext = Path(raw_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return False, f"Only JPG and PNG files are allowed (got {ext or 'unknown'})."

    size = getattr(uploaded_file, "size", None)
    if size is None:
        uploaded_file.seek(0, os.SEEK_END)
        size = uploaded_file.tell()
        uploaded_file.seek(0)

    mb = size / (1024 * 1024)
    if mb > MAX_IMAGE_SIZE_MB:
        return False, f"Image exceeds {MAX_IMAGE_SIZE_MB} MB limit ({mb:.1f} MB)."

    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as img:
            actual_format = (img.format or "").upper()
            img.verify()
        if actual_format not in {"JPEG", "PNG"}:
            return False, f"Invalid image format ({actual_format or 'unknown'}). Only real JPG and PNG images are allowed."

        # Re-open and decode pixel data to ensure file is not truncated/corrupted
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as img:
            img.load()
        uploaded_file.seek(0)
    except (UnidentifiedImageError, OSError, SyntaxError, Exception):
        return False, "The uploaded file is corrupted or not a valid JPG/PNG image."

    return True, ""


def save_image(uploaded_file) -> Optional[str]:
    """
    Re-encode and save a validated uploaded image using a safe UUID filename
    inside UPLOADS_DIR, preventing path traversal and stripping embedded payloads.
    """
    if uploaded_file is None:
        return None

    valid, err = validate_image(uploaded_file)
    if not valid:
        raise ValueError(err)

    uploads_root = Path(UPLOADS_DIR).resolve()
    uploads_root.mkdir(parents=True, exist_ok=True)

    uploaded_file.seek(0)
    with Image.open(uploaded_file) as img:
        fmt = (img.format or "").upper()
        ext = ".png" if fmt == "PNG" else ".jpg"
        filename = f"{uuid.uuid4().hex}{ext}"
        dest_path = (uploads_root / filename).resolve()

        # Defense-in-depth path traversal guard
        if dest_path.parent != uploads_root:
            raise ValueError("Invalid upload destination path.")

        if fmt == "PNG":
            clean_img = img.convert("RGBA") if img.mode in ("RGBA", "LA", "P") else img.convert("RGB")
            clean_img.save(dest_path, format="PNG", optimize=True)
        else:
            clean_img = img.convert("RGB")
            clean_img.save(dest_path, format="JPEG", quality=90, optimize=True)

    uploaded_file.seek(0)
    return str(Path("uploads") / filename)


def resolve_image_path(image_path: Optional[str]) -> Optional[str]:
    """Resolve a stored upload path to an existing file strictly inside UPLOADS_DIR."""
    if not image_path:
        return None
    uploads_root = Path(UPLOADS_DIR).resolve()
    filename = Path(image_path).name
    if not filename:
        return None
    p = (uploads_root / filename).resolve()
    return str(p) if p.parent == uploads_root and p.exists() and p.is_file() else None


# ══════════════════════════════════════════════════════════════════════════════
# FORMATTING
# ══════════════════════════════════════════════════════════════════════════════

def fmt_datetime(dt_str: str) -> str:
    try:
        return datetime.strptime(dt_str[:19], "%Y-%m-%d %H:%M:%S").strftime("%d %b %Y, %I:%M %p")
    except Exception:
        return dt_str or ""


def fmt_date(d_str: str) -> str:
    try:
        return datetime.strptime(d_str, "%Y-%m-%d").strftime("%d %b %Y")
    except Exception:
        return d_str or ""


def score_color(score: float) -> str:
    if score >= 65:
        return "#2e7d32"
    if score >= 35:
        return "#e65100"
    return "#c62828"


# ══════════════════════════════════════════════════════════════════════════════
# UI WIDGETS
# ══════════════════════════════════════════════════════════════════════════════

def page_header(title: str, subtitle: str = "") -> None:
    sub = f"<p>{subtitle}</p>" if subtitle else ""
    st.markdown(
        f'<div class="cf-page-header"><h1>{title}</h1>{sub}</div>',
        unsafe_allow_html=True,
    )


def status_badge(status: str) -> str:
    mapping = {
        "active": ("Active", "badge-active"),
        "returned": ("Returned", "badge-returned"),
        "claimed": ("Claimed", "badge-claimed"),
        "pending": ("Pending", "badge-pending"),
        "accepted": ("Accepted", "badge-accepted"),
        "rejected": ("Rejected", "badge-rejected"),
        "paused": ("Paused", "badge-paused"),
        "completed": ("Completed", "badge-completed"),
    }
    label, css = mapping.get(status, (status.capitalize(), "badge-pending"))
    return f'<span class="cf-badge {css}">{label}</span>'


def confidence_badge(level: str) -> str:
    css = {"High": "badge-high", "Medium": "badge-medium", "Low": "badge-low"}.get(
        level, "badge-low"
    )
    return f'<span class="cf-badge {css}">✦ {level} Consistency</span>'


def field_status_badge(status: str) -> str:
    mapping = {
        "Matching information": ("✓ Matching information", "badge-active"),
        "Inconsistent information": ("⚠ Inconsistent information", "badge-rejected"),
        "Missing information": ("○ Missing information", "badge-pending"),
        "Not recorded by finder": ("— Not recorded by finder", "badge-paused"),
    }
    label, css = mapping.get(status, (status, "badge-paused"))
    return f'<span class="cf-badge {css}">{label}</span>'


def render_score_bar(label: str, score: float) -> None:
    color = score_color(score)
    st.markdown(
        f"""<div class="score-wrap">
          <div class="score-label"><span>{label}</span>
            <span style="font-weight:700;color:{color}">{score:.1f}/100</span></div>
          <div class="score-track">
            <div class="score-fill" style="width:{score}%;background:{color}"></div>
          </div></div>""",
        unsafe_allow_html=True,
    )


def render_sidebar_user(user: dict) -> None:
    """Render the logged-in user card, unread counts, and logout button in sidebar."""
    role_label = "Administrator" if user.get("is_admin") else "UOL Student"

    with st.sidebar:
        st.markdown(
            f"""<div style="text-align:center;padding:1.1rem 0 0.6rem">
              <div style="font-size:2.6rem">{"🛡️" if user.get("is_admin") else "🎓"}</div>
              <div style="font-weight:800;font-size:1.02rem;margin-top:.25rem;color:#fff">{user['full_name']}</div>
              <div style="font-size:.76rem;background:rgba(255,255,255,0.18);display:inline-block;
                          padding:.15rem .6rem;border-radius:12px;margin:.3rem 0;color:#fff">{role_label}</div>
              <div style="font-size:.8rem;opacity:.85;color:#fff">{user['student_id']}</div>
              <div style="font-size:.73rem;opacity:.7;color:#fff">{user['email']}</div>
            </div>
            <hr style="border-color:rgba(255,255,255,0.22);margin:.4rem 0">""",
            unsafe_allow_html=True,
        )

        if not user.get("is_admin"):
            n_notif = get_unread_notification_count(user["id"])
            n_msg = get_unread_message_count(user["id"])
            alerts = []
            if n_notif:
                alerts.append(f"🔔 {n_notif} notification{'s' if n_notif > 1 else ''}")
            if n_msg:
                alerts.append(f"💬 {n_msg} new message{'s' if n_msg > 1 else ''}")
            if alerts:
                st.markdown(
                    "<div style='background:rgba(255,255,255,0.14);border-radius:8px;"
                    "padding:.5rem .8rem;font-size:.82rem;margin-bottom:.6rem;color:#fff'>"
                    + "<br>".join(alerts)
                    + "</div>",
                    unsafe_allow_html=True,
                )

        if st.button("🚪 Logout", key="sidebar_logout_btn", use_container_width=True):
            st.session_state.clear()
            st.switch_page("app.py")
