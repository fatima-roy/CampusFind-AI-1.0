"""
pages/03_Search_Items.py — Phase 4 Loser Flow (Search & Local AI Claim Submission).

Features:
  • Search active found-item listings by keyword, category, colour, location, and date range
  • Display public item cards and photos only (private identifying details never shown)
  • Item-specific natural-language verification questions
  • Local AI evaluation (all-MiniLM-L6-v2 + cosine similarity) stored for finder review
  • Duplicate claim prevention & finder notifications
"""

import streamlit as st

st.set_page_config(
    page_title="Search Items – CampusFind AI",
    page_icon="🔍",
    layout="wide",
)

from ai_matcher import evaluate_claim
from database import (
    create_claim,
    create_notification,
    get_items,
    get_private_details_for_ai,
    has_existing_claim,
)
from utils import (
    CATEGORIES,
    LOCATIONS,
    fmt_date,
    page_header,
    render_sidebar_user,
    require_login,
    resolve_image_path,
    status_badge,
)


def _category_prompts(category: str, item_name: str) -> tuple[str, str, str]:
    """Return natural-language, item-appropriate verification prompts without exposing private details."""
    if category == "Electronics":
        return (
            f"Describe any scratches, cracks, stickers, or wear on '{item_name}':",
            "Describe the case, accessories, lock-screen wallpaper, or saved favourites/apps:",
            "Provide any unique identifier (model variant, last 4 digits of serial/IMEI, or written label):",
        )
    if category in ("Bags & Accessories", "Wallets & Purses"):
        return (
            f"Describe any wear, stains, stickers, tears, or zipper damage on '{item_name}':",
            "List the exact contents inside (books, cards, cash, water bottle, keychain, etc.):",
            "Describe any name, initials, student ID, or unique tag attached/written inside:",
        )
    return (
        f"Describe any physical marks, scratches, stains, or stickers on '{item_name}':",
        "Describe anything attached to or stored inside the item:",
        "Provide any unique identifiers (written name, initials, serial/model number, custom tag):",
    )


user = require_login()
render_sidebar_user(user)
page_header(
    "🔍 Search Found Items",
    "Browse active campus listings and submit an ownership verification claim.",
)

if user.get("is_admin"):
    st.info(
        "🛡️ Administrator accounts moderate listings via the Admin Panel rather than "
        "submitting student ownership claims."
    )
    st.stop()

# ── Sidebar Search Filters ────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("---")
    st.markdown("### 🔍 Search Filters")
    q_name = st.text_input("Keyword / Item Name", placeholder="e.g. Laptop, Wallet, Casio…", key="s_keyword")
    q_cat = st.selectbox("Category", ["All"] + CATEGORIES, key="s_category")
    q_col = st.text_input("Colour", placeholder="e.g. Black, Blue…", key="s_colour")
    q_loc = st.selectbox("Location Found", ["All"] + LOCATIONS, key="s_location")
    st.markdown("**Date Found Range**")
    q_from = st.date_input("Found From", value=None, key="s_date_from")
    q_to = st.date_input("Found Until", value=None, key="s_date_to")
    if st.button("🔄 Reset Filters", key="s_reset_btn", use_container_width=True):
        for k in ("s_keyword", "s_category", "s_colour", "s_location", "s_date_from", "s_date_to"):
            st.session_state.pop(k, None)
        st.rerun()

# ── Fetch Active Items Only (Returned & Claimed items hidden from active search) ──
items = get_items(
    status="active",
    search=(q_name or "").strip(),
    category=q_cat if q_cat != "All" else "",
    colour=(q_col or "").strip(),
    location=q_loc if q_loc != "All" else "",
    date_from=str(q_from) if q_from else "",
    date_to=str(q_to) if q_to else "",
)
# Exclude the logged-in finder's own listings from claim search
items = [i for i in items if i["finder_id"] != user["id"]]

st.markdown(
    f"<div style='color:#666;font-size:.9rem;margin-bottom:1rem'>"
    f"Showing <strong>{len(items)}</strong> active found item(s) matching your filters.</div>",
    unsafe_allow_html=True,
)

if not items:
    st.markdown(
        '<div class="cf-info">No active listings match your current filters. '
        'Try clearing filters or check back later.</div>',
        unsafe_allow_html=True,
    )
else:
    for item in items:
        st.markdown(
            f'<div class="cf-card">'
            f'  <div class="cf-card-header">'
            f'    📦 {item["item_name"]} <span style="float:right">{status_badge(item["status"])}</span>'
            f'  </div>'
            f'  <div style="display:flex;gap:1.4rem;flex-wrap:wrap;font-size:.87rem;color:#555;margin-bottom:.5rem">'
            f'    <span>🏷️ {item["category"]}</span>'
            f'    <span>🎨 {item["colour"]}</span>'
            f'    <span>📍 {item["location_found"]}</span>'
            f'    <span>📅 {fmt_date(item["date_found"])}</span>'
            f'  </div>'
            f'  <p style="font-size:.9rem;color:#444;margin-bottom:.4rem">{item["description"]}</p>'
            f'  <div style="font-size:.78rem;color:#999">Reported by: {item["finder_name"]}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        img_col, action_col = st.columns([1, 2])
        with img_col:
            resolved_img = resolve_image_path(item.get("image_path"))
            if resolved_img:
                st.image(resolved_img, width=190)
            else:
                st.markdown(
                    '<div style="width:190px;height:120px;background:#f7f7f7;border:1px solid #e5e5e5;'
                    'border-radius:10px;display:flex;align-items:center;justify-content:center;'
                    'font-size:2.4rem">📦</div>',
                    unsafe_allow_html=True,
                )

        with action_col:
            already = has_existing_claim(item["id"], user["id"])
            if already:
                st.markdown(
                    '<div class="cf-success">✅ You already have a pending or accepted claim for this item. '
                    'Track its status in <strong>Dashboard → My Claims</strong>.</div>',
                    unsafe_allow_html=True,
                )
            else:
                if st.button("🏷️ Claim This Item", key=f"open_claim_{item['id']}"):
                    st.session_state[f"show_claim_{item['id']}"] = True

        if st.session_state.get(f"show_claim_{item['id']}") and not already:
            q1, q2, q3 = _category_prompts(item["category"], item["item_name"])
            with st.expander(f"📝 Ownership Verification — {item['item_name']}", expanded=True):
                st.markdown(
                    '<div class="cf-info">'
                    '🤖 Answer these verification questions from memory in natural language. '
                    'Our local AI model compares your answers against the finder\'s hidden notes. '
                    '<strong>Private details are never revealed to claimants</strong>, and the finder '
                    'reviews the AI comparison before making any decision.'
                    '</div>',
                    unsafe_allow_html=True,
                )

                with st.form(f"claim_form_{item['id']}"):
                    marks_ans = st.text_area(
                        f"🔍 {q1}",
                        placeholder="Be specific about locations, colours, or wear…",
                        height=80,
                        key=f"claim_m_{item['id']}",
                    )
                    contents_ans = st.text_area(
                        f"📦 {q2}",
                        placeholder="Describe exact contents, attachments, or accessories…",
                        height=80,
                        key=f"claim_c_{item['id']}",
                    )
                    unique_ans = st.text_area(
                        f"🔑 {q3}",
                        placeholder="Any written name, initials, serial/IMEI suffix, or sticker…",
                        height=80,
                        key=f"claim_u_{item['id']}",
                    )
                    submit_claim = st.form_submit_button(
                        "📤 Submit Ownership Claim", use_container_width=True
                    )

                if submit_claim:
                    if not (marks_ans.strip() or contents_ans.strip() or unique_ans.strip()):
                        st.error("❌ Please answer at least one verification question before submitting.")
                    else:
                        private = get_private_details_for_ai(item["id"])
                        if not private:
                            st.error("❌ Item verification details are unavailable. Please contact support.")
                        else:
                            try:
                                with st.spinner("🤖 Running local AI verification…"):
                                    result = evaluate_claim(
                                        private_details=private,
                                        claim_answers={
                                            "marks_answer": marks_ans.strip(),
                                            "contents_answer": contents_ans.strip(),
                                            "unique_answer": unique_ans.strip(),
                                        },
                                    )

                                claim_id = create_claim(
                                    item_id=item["id"],
                                    claimant_id=user["id"],
                                    marks_answer=marks_ans.strip(),
                                    contents_answer=contents_ans.strip(),
                                    unique_answer=unique_ans.strip(),
                                    score_marks=result["score_marks"],
                                    score_contents=result["score_contents"],
                                    score_unique=result["score_unique"],
                                    overall_score=result["overall_score"],
                                    confidence_level=result["confidence_level"],
                                    ai_explanation=result["ai_explanation"],
                                    field_breakdown=result["field_breakdown_json"],
                                )
                                create_notification(
                                    item["finder_id"],
                                    f"🏷️ {user['full_name']} submitted an ownership claim for "
                                    f"'{item['item_name']}'. Review it in Dashboard → Claims on My Items.",
                                    "new_claim",
                                    claim_id,
                                )
                                st.session_state[f"show_claim_{item['id']}"] = False
                                st.success(
                                    "✅ Your ownership claim has been submitted for finder review! "
                                    "Track updates in Dashboard → My Claims."
                                )
                            except ValueError as err:
                                st.error(f"❌ {err}")

        st.markdown("---")
