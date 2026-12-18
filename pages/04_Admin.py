"""
pages/04_Admin.py — Phase 6 CampusFind AI Administrator Panel.

Access:
  • Administrator accounts only (is_admin = 1), enforced via require_admin().
  • Students attempting direct navigation are blocked immediately.

Privacy:
  • Admins manage users, public item listings, and claim moderation metadata.
  • Admins never view finder private identifying details or raw verification answers.
"""

import html
import streamlit as st

st.set_page_config(
    page_title="Admin Panel – CampusFind AI",
    page_icon="⚙️",
    layout="wide",
)

from database import (
    admin_delete_claim,
    admin_delete_user,
    delete_item,
    get_all_claims_admin,
    get_all_items_admin,
    get_all_users,
    get_stats,
    toggle_user_active,
    update_item_status,
)
from utils import (
    confidence_badge,
    fmt_date,
    fmt_datetime,
    page_header,
    render_sidebar_user,
    require_admin,
    score_color,
    status_badge,
)

admin_user = require_admin()
render_sidebar_user(admin_user)
page_header(
    "⚙️ Administrator Panel",
    "Platform moderation, statistics, and account management for University of Lahore.",
)

st.markdown(
    '<div class="cf-info">'
    '🔒 <strong>Privacy Policy Enforced:</strong> To protect item ownership security, '
    'finder private identifying details and raw verification answers are isolated from administrative views.'
    '</div>',
    unsafe_allow_html=True,
)

# ── Platform Statistics ───────────────────────────────────────────────────────
st.markdown("### 📊 Platform Statistics")
stats = get_stats()

cols = st.columns(6)
for col, (label, val) in zip(
    cols,
    [
        ("👥 Total Students", stats["total_users"]),
        ("📦 Active Listings", stats["active_listings"]),
        ("✅ Returned Items", stats["returned_items"]),
        ("⏳ Pending Claims", stats["pending_claims"]),
        ("📋 Total Listings", stats["total_items"]),
        ("🏷️ Total Claims", stats["total_claims"]),
    ],
):
    with col:
        st.metric(label, val)

st.markdown("---")

tab_users, tab_items, tab_claims = st.tabs([
    "👥 Users",
    "📦 Listings",
    "🏷️ Claims & Reports",
])


# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 — USER MANAGEMENT
# ══════════════════════════════════════════════════════════════════════════════
with tab_users:
    st.markdown("### User Management")
    u_search = st.text_input(
        "🔍 Search by name, student ID, or email",
        key="admin_u_search",
        placeholder="e.g. Ahmed, 2021-EE-123, @student.uol.edu.pk…",
    )
    users = get_all_users(include_admins=True)
    if u_search:
        kw = u_search.strip().lower()
        users = [
            u
            for u in users
            if kw in u["full_name"].lower()
            or kw in u["email"].lower()
            or kw in u["student_id"].lower()
        ]
    st.caption(f"Showing {len(users)} account(s)")

    for u in users:
        is_admin = bool(u["is_admin"])
        is_active = bool(u["is_active"])
        domain_badge = '<span class="cf-badge badge-maroon">Domain Validated</span>' if not is_admin else ""
        a_badge = '<span class="cf-badge badge-high" style="margin-left:.4rem">Admin</span>' if is_admin else ""
        s_badge = (
            '<span class="cf-badge badge-active">Active</span>'
            if is_active
            else '<span class="cf-badge badge-rejected">Inactive</span>'
        )

        info_col, act_col = st.columns([5, 1.4])
        with info_col:
            st.markdown(
                f'<div class="cf-card" style="margin-bottom:.4rem">'
                f'  <strong>{html.escape(u["full_name"])}</strong>{a_badge} &nbsp; {s_badge} &nbsp; {domain_badge}'
                f'  <div style="font-size:.83rem;color:#666;margin-top:.25rem">'
                f'    {html.escape(u["email"])} · ID: {html.escape(u["student_id"])}'
                f'  </div>'
                f'  <div style="font-size:.77rem;color:#999">Joined: {fmt_datetime(u["created_at"])}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with act_col:
            if not is_admin and u["id"] != admin_user["id"]:
                toggle_label = "🔒 Deactivate" if is_active else "✅ Activate"
                if st.button(toggle_label, key=f"adm_tog_{u['id']}", use_container_width=True):
                    toggle_user_active(u["id"])
                    st.rerun()
                if st.button("🗑️ Delete", key=f"adm_du_{u['id']}", use_container_width=True):
                    st.session_state[f"adm_du_confirm_{u['id']}"] = True

                if st.session_state.get(f"adm_du_confirm_{u['id']}"):
                    st.warning(f"Delete {u['full_name']}?")
                    y, n = st.columns(2)
                    with y:
                        if st.button("Yes", key=f"adm_du_yes_{u['id']}"):
                            admin_delete_user(u["id"])
                            st.session_state.pop(f"adm_du_confirm_{u['id']}", None)
                            st.rerun()
                    with n:
                        if st.button("No", key=f"adm_du_no_{u['id']}"):
                            st.session_state.pop(f"adm_du_confirm_{u['id']}", None)
                            st.rerun()
            else:
                st.caption("Protected Admin")

        st.markdown("---")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 — LISTING MANAGEMENT (PUBLIC FIELDS ONLY)
# ══════════════════════════════════════════════════════════════════════════════
with tab_items:
    st.markdown("### Found Item Listings")
    f_col1, f_col2 = st.columns([3, 1])
    with f_col1:
        i_search = st.text_input(
            "🔍 Search by item name, location, or finder",
            key="admin_i_search",
        )
    with f_col2:
        i_status = st.selectbox(
            "Status",
            ["All", "active", "claimed", "returned"],
            key="admin_i_status",
        )

    items = get_all_items_admin()
    if i_status != "All":
        items = [i for i in items if i["status"] == i_status]
    if i_search:
        kw = i_search.strip().lower()
        items = [
            i
            for i in items
            if kw in i["item_name"].lower()
            or kw in i["finder_name"].lower()
            or kw in i["location_found"].lower()
        ]
    st.caption(f"Showing {len(items)} listing(s)")

    for item in items:
        info_col, act_col = st.columns([5, 1.5])
        with info_col:
            st.markdown(
                f'<div class="cf-card" style="margin-bottom:.4rem">'
                f'  <strong>{html.escape(item["item_name"])}</strong> {status_badge(item["status"])}'
                f'  <div style="font-size:.83rem;color:#555;margin-top:.2rem">'
                f'    {html.escape(item["category"])} · {html.escape(item["colour"])} · {html.escape(item["location_found"])}'
                f'  </div>'
                f'  <div style="font-size:.84rem;color:#444;margin-top:.25rem">{html.escape(item["description"])}</div>'
                f'  <div style="font-size:.78rem;color:#999;margin-top:.25rem">'
                f'    Finder: {html.escape(item["finder_name"])} ({html.escape(item["finder_email"])}) · '
                f'    Found: {fmt_date(item["date_found"])} · Listed: {fmt_datetime(item["created_at"])}'
                f'  </div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with act_col:
            if item["status"] != "returned":
                if st.button("🏳 Mark Returned", key=f"adm_mr_{item['id']}", use_container_width=True):
                    update_item_status(item["id"], "returned")
                    st.rerun()
            if st.button("🗑️ Remove", key=f"adm_di_{item['id']}", use_container_width=True):
                st.session_state[f"adm_di_confirm_{item['id']}"] = True

            if st.session_state.get(f"adm_di_confirm_{item['id']}"):
                st.warning("Remove listing?")
                y, n = st.columns(2)
                with y:
                    if st.button("Yes", key=f"adm_di_yes_{item['id']}"):
                        delete_item(item["id"], is_admin=True)
                        st.session_state.pop(f"adm_di_confirm_{item['id']}", None)
                        st.rerun()
                with n:
                    if st.button("No", key=f"adm_di_no_{item['id']}"):
                        st.session_state.pop(f"adm_di_confirm_{item['id']}", None)
                        st.rerun()
        st.markdown("---")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 — CLAIM MODERATION (SCORES & STATUS METADATA ONLY)
# ══════════════════════════════════════════════════════════════════════════════
with tab_claims:
    st.markdown("### Claims Moderation")
    c_col1, c_col2 = st.columns([3, 1])
    with c_col1:
        c_search = st.text_input(
            "🔍 Search by item name or claimant",
            key="admin_c_search",
        )
    with c_col2:
        c_status = st.selectbox(
            "Status",
            ["All", "pending", "accepted", "paused", "rejected", "completed"],
            key="admin_c_status",
        )

    claims = get_all_claims_admin()
    if c_status != "All":
        claims = [c for c in claims if c["status"] == c_status]
    if c_search:
        kw = c_search.strip().lower()
        claims = [
            c
            for c in claims
            if kw in c["item_name"].lower()
            or kw in c["claimant_name"].lower()
            or kw in c["claimant_email"].lower()
        ]
    st.caption(f"Showing {len(claims)} claim(s)")

    for claim in claims:
        info_col, act_col = st.columns([5, 1.3])
        with info_col:
            st.markdown(
                f'<div class="cf-card" style="margin-bottom:.4rem">'
                f'  <strong>{html.escape(claim["claimant_name"])}</strong> → '
                f'  <strong>{html.escape(claim["item_name"])}</strong> '
                f'  {status_badge(claim["status"])}'
                f'  <div style="font-size:.83rem;color:#666;margin-top:.2rem">'
                f'    {html.escape(claim["claimant_email"])} · '
                f'    Consistency Score: <span style="color:{score_color(claim["overall_score"])};font-weight:700">'
                f'    {claim["overall_score"]:.1f}/100</span> · '
                f'    {confidence_badge(claim["confidence_level"])}'
                f'  </div>'
                f'  <div style="font-size:.78rem;color:#999">{fmt_datetime(claim["created_at"])}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with act_col:
            if st.button("🗑️ Delete", key=f"adm_dc_{claim['id']}", use_container_width=True):
                admin_delete_claim(claim["id"])
                st.rerun()
        st.markdown("---")
