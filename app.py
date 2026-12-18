"""
app.py — CampusFind AI entry point.

Phase 2 Scope:
  • Maroon (#800000) and white (#ffffff) University of Lahore branding
  • Separate Student Login, Student Registration, and Admin Login tabs
  • Session-state authentication and role-aware landing/routing
"""

from pathlib import Path
import streamlit as st
from dotenv import load_dotenv
from config import get_setting

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

from auth import login_admin, login_student, register_user  # noqa: E402
from database import init_db  # noqa: E402
from utils import (  # noqa: E402
    inject_css,
    page_header,
    render_sidebar_user,
    require_login,
)

# ── Page Configuration ────────────────────────────────────────────────────────
st.set_page_config(
    page_title="CampusFind AI – University of Lahore",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="auto",
)

# Initialise database tables and default seed records on first run
init_db()


def _render_authenticated_home(user: dict) -> None:
    """Route to role dashboard if built, otherwise show Phase 2 authenticated home."""
    is_admin = bool(user.get("is_admin"))
    dashboard_page = BASE_DIR / "pages" / "01_Dashboard.py"
    admin_page = BASE_DIR / "pages" / "04_Admin.py"

    if is_admin and admin_page.exists():
        st.switch_page("pages/04_Admin.py")
    if not is_admin and dashboard_page.exists():
        st.switch_page("pages/01_Dashboard.py")

    render_sidebar_user(user)

    role_label = "Administrator" if is_admin else "UOL Student"
    page_header(
        f"Welcome, {user['full_name']}",
        f"Signed in as {role_label} ({user['email']})",
    )

    st.markdown(
        f"""
<div class="cf-card">
  <div class="cf-card-header">🔐 Active Session Summary</div>
  <p style="margin:0.35rem 0;color:#333;">
    <strong>Role:</strong>
    <span class="cf-badge badge-maroon">{role_label}</span>
  </p>
  <p style="margin:0.35rem 0;color:#333;"><strong>University ID:</strong> {user['student_id']}</p>
  <p style="margin:0.35rem 0;color:#333;"><strong>Email:</strong> {user['email']}</p>
  <p style="margin:0.65rem 0 0;color:#666;font-size:0.9rem;">
    Authentication and role-based session protection are active. Feature pages
    (Report Found Item, Search Items, Dashboard, and Admin Panel) are enabled in Phases 3–6.
  </p>
</div>
""",
        unsafe_allow_html=True,
    )

    if st.button("🚪 Sign Out", key="main_logout_btn"):
        st.session_state.clear()
        st.rerun()


# ── Authenticated Session Check ───────────────────────────────────────────────
if st.session_state.get("user"):
    active_user = require_login()
    _render_authenticated_home(active_user)
    st.stop()

inject_css(hide_admin_nav=True)


# ── Public Sidebar Branding ───────────────────────────────────────────────────
with st.sidebar:
    st.markdown(
        """
<div style="text-align:center;padding:1.6rem 0 1rem">
  <div style="font-size:3rem">🎓</div>
  <div style="font-size:1.35rem;font-weight:800;letter-spacing:.03em;color:#fff">CampusFind AI</div>
  <div style="font-size:.82rem;opacity:.85;margin-top:.2rem;color:#fff">University of Lahore</div>
  <div style="font-size:.75rem;opacity:.68;color:#fff">Lost &amp; Found Platform</div>
</div>
<hr>
<div style="font-size:.84rem;opacity:.92;line-height:1.95;padding:.4rem 0;color:#fff">
  🔍 Search found items<br>
  📦 Report found items<br>
  🤖 Local AI claim verification<br>
  💬 Private 1-to-1 chat<br>
  🔒 UOL students &amp; admins only
</div>
""",
        unsafe_allow_html=True,
    )


# ── Hero + Separate Student / Register / Admin Portals ────────────────────────
col_hero, col_auth = st.columns([1.08, 1], gap="large")

with col_hero:
    st.markdown(
        """
<div style="padding:1.4rem 0.25rem 0.8rem">
  <span class="cf-badge badge-maroon">University of Lahore · Official Campus Portal</span>
  <div class="cf-hero-title">
    Campus<span style="color:#1a1a1a">Find</span>
    <span style="font-size:1.3rem;color:#800000;font-weight:800;vertical-align:super">AI</span>
  </div>

  <p style="font-size:0.98rem;color:#4a4a4a;margin-top:0.9rem;line-height:1.6;max-width:440px">
    A secure lost and found platform exclusively for
    <strong style="color:#800000">University of Lahore</strong> students.
    Private ownership details stay hidden and are verified locally using AI semantic matching.
  </p>

  <div style="display:flex;gap:0.7rem;margin-top:1.4rem;flex-wrap:wrap;max-width:100%">
    <div class="cf-feature-tile">
      <div style="font-size:1.4rem">🤖</div>
      <div style="font-size:0.84rem;font-weight:700;color:#800000;margin-top:0.2rem">Local AI Check</div>
      <div style="font-size:0.74rem;color:#666">Private details stay offline</div>
    </div>
    <div class="cf-feature-tile">
      <div style="font-size:1.4rem">🔒</div>
      <div style="font-size:0.84rem;font-weight:700;color:#800000;margin-top:0.2rem">UOL Verified</div>
      <div style="font-size:0.74rem;color:#666">@student.uol.edu.pk only</div>
    </div>
    <div class="cf-feature-tile">
      <div style="font-size:1.4rem">💬</div>
      <div style="font-size:0.84rem;font-weight:700;color:#800000;margin-top:0.2rem">Private Chat</div>
      <div style="font-size:0.74rem;color:#666">Coordinate safe handover</div>
    </div>
  </div>
</div>
""",
        unsafe_allow_html=True,
    )

with col_auth:
    with st.container(border=True):
        tab_student, tab_register, tab_admin = st.tabs([
            "🎓 Student Login",
            "📝 Register",
            "🛡️ Admin Login",
        ])

        # ── STUDENT LOGIN TAB ─────────────────────────────────────────────────
        with tab_student:
            st.markdown("#### Student Sign In")
            st.caption("Sign in with your University of Lahore student account.")
            with st.form("student_login_form"):
                s_email = st.text_input(
                    "Student Email",
                    placeholder="yourname@student.uol.edu.pk",
                    key="student_login_email",
                )
                s_password = st.text_input(
                    "Password",
                    type="password",
                    placeholder="Enter your password",
                    key="student_login_password",
                )
                s_submit = st.form_submit_button("Sign In as Student →", use_container_width=True)

            if s_submit:
                user, msg = login_student(s_email, s_password)
                if user:
                    st.session_state["user"] = user
                    st.success(f"Welcome, {user['full_name']}!")
                    st.rerun()
                else:
                    st.error(f"❌ {msg}")

            st.markdown(
                """
<div class="cf-info">
  <strong>Demo Student Accounts</strong><br>
  <code>ahmed.hassan@student.uol.edu.pk</code> ·
  <code>fatima.ali@student.uol.edu.pk</code><br>
  Password: <code>Password@123</code>
</div>
""",
                unsafe_allow_html=True,
            )

        # ── REGISTRATION TAB ──────────────────────────────────────────────────
        with tab_register:
            st.markdown("#### Create Student Account")
            st.caption(
                "Only @student.uol.edu.pk emails are accepted (domain validation enabled; "
                "SMTP OTP email verification is optional/disabled)."
            )
            with st.form("register_form"):
                r_name = st.text_input(
                    "Full Name",
                    placeholder="Muhammad Ali Khan",
                    key="reg_full_name",
                )
                r_sid = st.text_input(
                    "Student ID",
                    placeholder="2021-CS-123 or 70091234",
                    key="reg_student_id",
                )
                r_email = st.text_input(
                    "University Email",
                    placeholder="yourname@student.uol.edu.pk",
                    key="reg_email",
                )
                r_pass = st.text_input(
                    "Password",
                    type="password",
                    placeholder="Min 8 chars, upper + lower + digit",
                    key="reg_password",
                )
                r_confirm = st.text_input(
                    "Confirm Password",
                    type="password",
                    placeholder="Re-enter your password",
                    key="reg_confirm_password",
                )
                reg_btn = st.form_submit_button("Create Student Account", use_container_width=True)

            if reg_btn:
                ok, msg = register_user(r_name, r_sid, r_email, r_pass, r_confirm)
                if ok:
                    st.success(f"✅ {msg} You can now sign in on the Student Login tab.")
                else:
                    st.error(f"❌ {msg}")

        # ── SEPARATE ADMIN LOGIN TAB ──────────────────────────────────────────
        with tab_admin:
            st.markdown("#### Administrator Portal")
            st.caption("Restricted to authorized CampusFind AI administrators.")
            with st.form("admin_login_form"):
                a_email = st.text_input(
                    "Admin Email",
                    placeholder="admin@uol.edu.pk",
                    key="admin_login_email",
                )
                a_password = st.text_input(
                    "Admin Password",
                    type="password",
                    placeholder="Enter administrator password",
                    key="admin_login_password",
                )
                a_submit = st.form_submit_button("Sign In as Admin →", use_container_width=True)

            if a_submit:
                admin_user, msg = login_admin(a_email, a_password)
                if admin_user:
                    st.session_state["user"] = admin_user
                    st.success(f"Welcome, {admin_user['full_name']}!")
                    st.rerun()
                else:
                    st.error(f"❌ {msg}")

            st.markdown(
                """
<div class="cf-info">
  🛡️ Administrator credentials are seeded on first run from your backend
  Streamlit Secrets or local <code>.env</code> configuration (<code>ADMIN_EMAIL</code> / <code>ADMIN_PASSWORD</code>).
</div>
""",
                unsafe_allow_html=True,
            )
