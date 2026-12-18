"""
pages/01_Dashboard.py — Phase 5 Student Dashboard, Claims Review, Private Chat & Returns.

Features:
  • Student activity metrics (Found Items, Submitted Claims, Pending Reviews, Active Chats, Unread Alerts)
  • 5 Tabs:
      1. My Found Items     – manage own listings (edit/delete active only)
      2. My Claims          – track submitted claims and confirm item receipt
      3. Claims on My Items – review AI field-by-field comparison (Matching / Inconsistent /
                              Missing information), consistency assessment, accept/reject, confirm return
      4. Chats              – private 1-to-1 SQLite messaging open only after claim acceptance
      5. Notifications      – unread alert counter & feed
"""

from datetime import date, datetime
import html
import streamlit as st

st.set_page_config(
    page_title="Dashboard – CampusFind AI",
    page_icon="🏠",
    layout="wide",
)

from ai_matcher import parse_field_breakdown
from database import (
    accept_claim,
    confirm_return,
    create_notification,
    delete_item,
    get_claims_by_user,
    get_claims_on_item,
    get_items_by_finder,
    get_messages,
    get_notifications,
    get_or_create_return_confirmation,
    get_private_details,
    get_unread_message_count,
    get_unread_notification_count,
    get_user_chats,
    mark_all_notifications_read,
    mark_messages_read,
    mark_notification_read,
    reject_claim,
    save_private_details,
    send_message,
    update_item,
)
from utils import (
    CATEGORIES,
    LOCATIONS,
    confidence_badge,
    field_status_badge,
    fmt_date,
    fmt_datetime,
    page_header,
    render_score_bar,
    render_sidebar_user,
    require_login,
    resolve_image_path,
    save_image,
    score_color,
    status_badge,
    validate_image,
)

user = require_login()
render_sidebar_user(user)

if user.get("is_admin"):
    st.switch_page("pages/04_Admin.py")

page_header("🏠 Student Dashboard", f"Welcome back, {user['full_name']} ({user['student_id']})")

# ── Load Dashboard Summary Data ───────────────────────────────────────────────
my_items = get_items_by_finder(user["id"])
my_claims = get_claims_by_user(user["id"])
all_incoming = []
for it in my_items:
    for cl in get_claims_on_item(it["id"], finder_id=user["id"]):
        cl["_item_name"] = it["item_name"]
        cl["_item_status"] = it["status"]
        all_incoming.append(cl)

chats = get_user_chats(user["id"])
active_chats_count = sum(1 for ch in chats if ch["status"] == "accepted")
notif_count = get_unread_notification_count(user["id"])
unread_msg_count = get_unread_message_count(user["id"])
pending_incoming = sum(1 for c in all_incoming if c["status"] == "pending")

# ── Activity Statistics ───────────────────────────────────────────────────────
m1, m2, m3, m4, m5 = st.columns(5)
with m1:
    st.metric("📦 My Found Items", len(my_items))
with m2:
    st.metric("🏷️ My Claims", len(my_claims))
with m3:
    st.metric("⏳ Pending Reviews", pending_incoming)
with m4:
    st.metric("💬 Active Chats", active_chats_count)
with m5:
    st.metric("🔔 Unread Alerts", notif_count + unread_msg_count)

st.markdown("---")

notif_label = f"🔔 Notifications ({notif_count})" if notif_count else "🔔 Notifications"
chat_label = f"💬 Chats ({unread_msg_count})" if unread_msg_count else "💬 Chats"

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📦 My Found Items",
    "🏷️ My Claims",
    "📋 Claims on My Items",
    chat_label,
    notif_label,
])


# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 — MY FOUND ITEMS
# ══════════════════════════════════════════════════════════════════════════════
with tab1:
    st.markdown("### Items I Have Reported")
    st.markdown(
        '<div class="cf-info">'
        'Manage items you reported. You can <strong>Edit</strong> or <strong>Delete</strong> '
        'your active listings at any time.'
        '</div>',
        unsafe_allow_html=True,
    )

    if not my_items:
        st.markdown(
            '<div class="cf-info">You have not reported any found items yet. '
            'Open <strong>Report Found</strong> from the sidebar to submit one.</div>',
            unsafe_allow_html=True,
        )
    else:
        for item in my_items:
            claims_on = get_claims_on_item(item["id"], finder_id=user["id"])
            pending_n = sum(1 for c in claims_on if c["status"] == "pending")
            pending_html = (
                f' <span style="color:#e65100;font-weight:700">· ⚠ {pending_n} pending claim(s)</span>'
                if pending_n
                else ""
            )

            st.markdown(
                f'<div class="cf-card">'
                f'  <div class="cf-card-header">📦 {html.escape(item["item_name"])} '
                f'    <span style="float:right">{status_badge(item["status"])}</span>'
                f'  </div>'
                f'  <div style="font-size:.88rem;color:#555;margin-bottom:.4rem">'
                f'    🏷️ {html.escape(item["category"])} &nbsp;|&nbsp; 🎨 {html.escape(item["colour"])} &nbsp;|&nbsp; '
                f'    📍 {html.escape(item["location_found"])} &nbsp;|&nbsp; 📅 {fmt_date(item["date_found"])}{pending_html}'
                f'  </div>'
                f'  <p style="font-size:.9rem;color:#444;margin:0">{html.escape(item["description"])}</p>'
                f'</div>',
                unsafe_allow_html=True,
            )

            resolved_img = resolve_image_path(item.get("image_path"))
            if resolved_img:
                st.image(resolved_img, width=160)

            if item["status"] == "active":
                col_edit, col_del, _sp = st.columns([1, 1, 3])
                with col_edit:
                    if st.button("✏️ Edit", key=f"dash_edit_{item['id']}"):
                        st.session_state[f"dash_editing_{item['id']}"] = True
                with col_del:
                    if st.button("🗑️ Delete", key=f"dash_del_{item['id']}"):
                        st.session_state[f"dash_del_confirm_{item['id']}"] = True

                if st.session_state.get(f"dash_editing_{item['id']}"):
                    priv = get_private_details(item["id"], requester_id=user["id"]) or {}
                    with st.expander(f"✏️ Edit {item['item_name']}", expanded=True):
                        with st.form(f"dash_edit_form_{item['id']}"):
                            e_name = st.text_input("Item Name *", value=item["item_name"])
                            c1, c2 = st.columns(2)
                            with c1:
                                cat_idx = CATEGORIES.index(item["category"]) if item["category"] in CATEGORIES else 0
                                e_cat = st.selectbox("Category *", CATEGORIES, index=cat_idx)
                            with c2:
                                e_col = st.text_input("Colour *", value=item["colour"])
                            c3, c4 = st.columns(2)
                            with c3:
                                loc_idx = LOCATIONS.index(item["location_found"]) if item["location_found"] in LOCATIONS else 0
                                e_loc = st.selectbox("Location Found *", LOCATIONS, index=loc_idx)
                            with c4:
                                e_date = st.date_input(
                                    "Date Found *",
                                    value=datetime.strptime(item["date_found"], "%Y-%m-%d").date(),
                                    max_value=date.today(),
                                )
                            e_desc = st.text_area("Public Description *", value=item["description"])
                            e_img = st.file_uploader(
                                "Replace Photo (optional — JPG/PNG, max 5 MB)",
                                type=["jpg", "jpeg", "png"],
                                key=f"dash_eimg_{item['id']}",
                            )
                            st.markdown("**Private Identifying Details (Hidden)**")
                            e_marks = st.text_area("Marks / Scratches", value=priv.get("marks_scratches", ""))
                            e_cont = st.text_area("Contents / Attached Items", value=priv.get("contents", ""))
                            e_uniq = st.text_area("Unique Identifiers", value=priv.get("unique_identifiers", ""))
                            e_add = st.text_area("Additional Notes", value=priv.get("additional_info", ""))
                            save_btn = st.form_submit_button("💾 Save Changes", use_container_width=True)
                            cancel_btn = st.form_submit_button("Cancel")

                        if cancel_btn:
                            st.session_state.pop(f"dash_editing_{item['id']}", None)
                            st.rerun()

                        if save_btn:
                            errs = []
                            if not e_name.strip():
                                errs.append("Item name is required.")
                            if not e_col.strip():
                                errs.append("Colour is required.")
                            if not e_desc.strip():
                                errs.append("Public description is required.")
                            if not (e_marks.strip() or e_cont.strip() or e_uniq.strip()):
                                errs.append("At least one private identifying detail is required.")
                            img_ok, img_msg = validate_image(e_img)
                            if not img_ok:
                                errs.append(img_msg)

                            if errs:
                                for err in errs:
                                    st.error(f"❌ {err}")
                            else:
                                img_path = save_image(e_img) if e_img else None
                                ok, msg = update_item(
                                    item["id"],
                                    e_name.strip(),
                                    e_cat,
                                    e_col.strip(),
                                    e_loc,
                                    str(e_date),
                                    e_desc.strip(),
                                    img_path,
                                    finder_id=user["id"],
                                )
                                if ok:
                                    save_private_details(
                                        item["id"],
                                        e_marks.strip(),
                                        e_cont.strip(),
                                        e_uniq.strip(),
                                        e_add.strip(),
                                        finder_id=user["id"],
                                    )
                                    st.session_state.pop(f"dash_editing_{item['id']}", None)
                                    st.success(f"✅ {msg}")
                                    st.rerun()
                                else:
                                    st.error(f"❌ {msg}")

                if st.session_state.get(f"dash_del_confirm_{item['id']}"):
                    st.warning(f"⚠️ Delete **{item['item_name']}** permanently? This also removes its image.")
                    y, n = st.columns(2)
                    with y:
                        if st.button("✅ Yes, Delete", key=f"dash_yes_del_{item['id']}"):
                            ok, msg = delete_item(item["id"], finder_id=user["id"])
                            st.session_state.pop(f"dash_del_confirm_{item['id']}", None)
                            if ok:
                                st.success(f"✅ {msg}")
                                st.rerun()
                            else:
                                st.error(f"❌ {msg}")
                    with n:
                        if st.button("❌ Cancel", key=f"dash_no_del_{item['id']}"):
                            st.session_state.pop(f"dash_del_confirm_{item['id']}", None)
                            st.rerun()

            st.markdown("---")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 — MY CLAIMS (CLAIMANT VIEW — PRIVATE DETAILS & INTERNAL SCORES HIDDEN)
# ══════════════════════════════════════════════════════════════════════════════
with tab2:
    st.markdown("### Claims I Have Submitted")

    if not my_claims:
        st.markdown(
            '<div class="cf-info">No claims submitted yet. Use <strong>Search Items</strong> to find your item.</div>',
            unsafe_allow_html=True,
        )
    else:
        for claim in my_claims:
            st.markdown(
                f'<div class="cf-card">'
                f'  <div class="cf-card-header">'
                f'    🏷️ {html.escape(claim["item_name"])} '
                f'    <span style="float:right">{status_badge(claim["status"])}</span>'
                f'  </div>'
                f'  <div style="font-size:.87rem;color:#555;margin-bottom:.3rem">'
                f'    🏷️ {html.escape(claim["category"])} · 📍 {html.escape(claim["location_found"])} · '
                f'    👤 Finder: {html.escape(claim["finder_name"])} · 📅 {fmt_datetime(claim["created_at"])}'
                f'  </div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            if claim["status"] == "pending":
                st.markdown(
                    '<div class="cf-info">⏳ Under review by the finder. You will be notified once decided.</div>',
                    unsafe_allow_html=True,
                )
            elif claim["status"] == "accepted":
                st.markdown(
                    '<div class="cf-success">'
                    '✅ Your claim was <strong>accepted</strong>! Use the <strong>Chats</strong> tab '
                    'to coordinate handover, then click <strong>Confirm Return</strong> below once you receive your item.'
                    '</div>',
                    unsafe_allow_html=True,
                )
                conf = get_or_create_return_confirmation(claim["id"])
                if conf and not conf.get("claimant_confirmed"):
                    if st.button("✅ Confirm Return (I Received My Item)", key=f"claimant_ret_{claim['id']}"):
                        both, _fc, _cc = confirm_return(claim["id"], "claimant", user_id=user["id"])
                        finder_id = claim.get("item_finder_id")
                        if both:
                            if finder_id:
                                create_notification(
                                    finder_id,
                                    f"🎉 Return of '{claim['item_name']}' confirmed by both parties! Item marked Returned.",
                                    "return_confirmed",
                                    claim["id"],
                                )
                            st.success("🎉 Return completed! Both parties have confirmed.")
                        else:
                            if finder_id:
                                create_notification(
                                    finder_id,
                                    f"✅ Claimant confirmed receiving '{claim['item_name']}'. Please confirm on your end.",
                                    "return_partial",
                                    claim["id"],
                                )
                            st.success("✅ Your confirmation is recorded. Waiting for the finder to confirm.")
                        st.rerun()
                elif conf and conf.get("claimant_confirmed"):
                    st.markdown(
                        '<div class="cf-success">✅ You confirmed receipt. Waiting for the finder to confirm return.</div>',
                        unsafe_allow_html=True,
                    )
            elif claim["status"] == "completed":
                st.markdown(
                    '<div class="cf-success">🎉 Return completed and confirmed by both parties.</div>',
                    unsafe_allow_html=True,
                )
            elif claim["status"] == "rejected":
                st.markdown(
                    '<div class="cf-error">❌ This claim was not accepted by the finder.</div>',
                    unsafe_allow_html=True,
                )
            elif claim["status"] == "paused":
                st.markdown(
                    '<div class="cf-info">⏸ This claim is paused while another accepted claim is being completed.</div>',
                    unsafe_allow_html=True,
                )

            st.markdown("---")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 — CLAIMS ON MY ITEMS (FINDER AI REVIEW & ACCEPT/REJECT)
# ══════════════════════════════════════════════════════════════════════════════
with tab3:
    st.markdown("### Incoming Claims on My Found Items")
    st.markdown(
        '<div class="cf-info">'
        'Local AI compares each claimant\'s answers against your private identifying details '
        'using <code>all-MiniLM-L6-v2</code> cosine similarity. Review the per-field breakdown '
        '(Matching / Inconsistent / Missing information) and decide whether to accept or reject.'
        '</div>',
        unsafe_allow_html=True,
    )

    if not all_incoming:
        st.markdown('<div class="cf-info">No claims received on your items yet.</div>', unsafe_allow_html=True)
    else:
        for claim in all_incoming:
            st.markdown(
                f'<div class="cf-card">'
                f'  <div class="cf-card-header">'
                f'    👤 {html.escape(claim["claimant_name"])} → {html.escape(claim["_item_name"])} '
                f'    <span style="float:right">{status_badge(claim["status"])}</span>'
                f'  </div>'
                f'  <div style="font-size:.85rem;color:#666;margin-bottom:.5rem">'
                f'    📧 {html.escape(claim["claimant_email"])} · 🎓 {html.escape(claim["claimant_student_id"])} · '
                f'    📅 {fmt_datetime(claim["created_at"])}'
                f'  </div>'
                f'  <div>Consistency Assessment: {confidence_badge(claim["confidence_level"])} &nbsp; '
                f'    Overall Consistency: <strong style="color:{score_color(claim["overall_score"])}">'
                f'    {claim["overall_score"]:.1f}/100</strong>'
                f'  </div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            with st.expander(f"📊 Review Claim Details — {claim['claimant_name']}", expanded=(claim["status"] == "pending")):
                breakdown = parse_field_breakdown(claim)

                st.markdown("**Field-by-Field AI Comparison**")
                for field_key in ("marks_scratches", "contents", "unique_identifiers"):
                    info = breakdown.get(field_key, {})
                    label = info.get("label", field_key)
                    status_text = info.get("status", "Inconsistent information")
                    sc = info.get("score")
                    st.markdown(
                        f'<div style="display:flex;justify-content:space-between;align-items:center;margin:.35rem 0">'
                        f'  <strong>{html.escape(label)}</strong>'
                        f'  {field_status_badge(status_text)}'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                    if sc is not None:
                        render_score_bar(f"{label} Similarity", float(sc))

                render_score_bar("Overall Consistency Score", float(claim["overall_score"]))

                expl = claim.get("ai_explanation") or "No summary generated."
                st.markdown(
                    f'<div style="background:#f9f9f9;border:1px solid #e5e5e5;border-radius:8px;'
                    f'padding:.75rem 1rem;font-size:.87rem;color:#333;margin:.7rem 0">'
                    f'💡 <strong>Local AI Assessment:</strong> {html.escape(expl)}</div>',
                    unsafe_allow_html=True,
                )

                st.markdown("**Claimant's Submitted Answers**")
                st.markdown(f"- **Marks / Scratches:** {claim.get('marks_answer') or '—'}")
                st.markdown(f"- **Contents / Attachments:** {claim.get('contents_answer') or '—'}")
                st.markdown(f"- **Unique Identifiers:** {claim.get('unique_answer') or '—'}")

                if claim["status"] == "pending":
                    acc_col, rej_col = st.columns(2)
                    with acc_col:
                        if st.button("✅ Accept Claim", key=f"acc_{claim['id']}", use_container_width=True):
                            ok, msg = accept_claim(claim["id"], finder_id=user["id"])
                            if ok:
                                st.success(f"✅ {msg}")
                                st.rerun()
                            else:
                                st.error(f"❌ {msg}")
                    with rej_col:
                        if st.button("❌ Reject Claim", key=f"rej_{claim['id']}", use_container_width=True):
                            ok, msg = reject_claim(claim["id"], finder_id=user["id"])
                            if ok:
                                st.success(msg)
                                st.rerun()
                            else:
                                st.error(f"❌ {msg}")

                elif claim["status"] == "accepted":
                    conf = get_or_create_return_confirmation(claim["id"])
                    if conf and not conf.get("finder_confirmed"):
                        if st.button("✅ Confirm Return (I Handed Over Item)", key=f"fin_ret_{claim['id']}"):
                            both, _fc, _cc = confirm_return(claim["id"], "finder", user_id=user["id"])
                            if both:
                                create_notification(
                                    claim["claimant_id"],
                                    f"🎉 Return of '{claim['_item_name']}' confirmed by both parties! Item marked Returned.",
                                    "return_confirmed",
                                    claim["id"],
                                )
                                st.success("🎉 Return confirmed by both parties! Item marked as Returned.")
                            else:
                                create_notification(
                                    claim["claimant_id"],
                                    f"✅ Finder marked '{claim['_item_name']}' as returned. Please confirm receipt in My Claims.",
                                    "return_partial",
                                    claim["id"],
                                )
                                st.success("✅ Your confirmation recorded. Waiting for the claimant to confirm receipt.")
                            st.rerun()
                    elif conf and conf.get("finder_confirmed"):
                        st.markdown(
                            '<div class="cf-success">✅ You confirmed return. Waiting for claimant confirmation.</div>',
                            unsafe_allow_html=True,
                        )
                elif claim["status"] == "completed":
                    st.markdown(
                        '<div class="cf-success">🎉 Return completed! Both finder and claimant confirmed.</div>',
                        unsafe_allow_html=True,
                    )

            st.markdown("---")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 4 — PRIVATE CHATS (ACCEPTED CLAIMS ONLY, PARTICIPANT-RESTRICTED)
# ══════════════════════════════════════════════════════════════════════════════
with tab4:
    st.markdown("### Private 1-to-1 Chats")
    if not chats:
        st.markdown(
            '<div class="cf-info">No chats yet. A private chat opens automatically between the '
            'finder and claimant once a claim is accepted.</div>',
            unsafe_allow_html=True,
        )
    else:
        chat_labels = {}
        for ch in chats:
            other = ch["finder_name"] if ch["claimant_id"] == user["id"] else ch["claimant_name"]
            role_tag = "Finder" if ch["claimant_id"] == user["id"] else "Claimant"
            state_tag = "Returned" if ch["status"] == "completed" else "Open"
            chat_labels[f"{ch['item_name']} ↔ {other} ({role_tag}) [{state_tag}]"] = ch["claim_id"]

        selected_label = st.selectbox("Select conversation:", list(chat_labels.keys()), key="chat_select")
        selected_claim_id = chat_labels[selected_label]
        selected_chat = next(ch for ch in chats if ch["claim_id"] == selected_claim_id)

        mark_messages_read(selected_claim_id, user["id"])

        other_name = (
            selected_chat["finder_name"]
            if selected_chat["claimant_id"] == user["id"]
            else selected_chat["claimant_name"]
        )
        other_id = (
            selected_chat["finder_id"]
            if selected_chat["claimant_id"] == user["id"]
            else selected_chat["claimant_id"]
        )

        head_col, ref_col = st.columns([4, 1])
        with head_col:
            st.markdown(
                f'<div style="background:#fafafa;border:1px solid #e5e5e5;border-radius:10px;'
                f'padding:.7rem 1rem;font-size:.9rem;color:#444;margin-bottom:.6rem">'
                f'💬 <strong style="color:#800000">{html.escape(selected_chat["item_name"])}</strong> · '
                f'Private chat with <strong>{html.escape(other_name)}</strong></div>',
                unsafe_allow_html=True,
            )
        with ref_col:
            if st.button("🔄 Refresh", key=f"chat_refresh_{selected_claim_id}", use_container_width=True):
                st.rerun()

        messages = get_messages(selected_claim_id, requester_id=user["id"])
        if not messages:
            st.markdown('<div class="cf-info">No messages yet — coordinate a campus meetup location!</div>', unsafe_allow_html=True)
        else:
            chat_html = ""
            for msg in messages:
                is_mine = msg["sender_id"] == user["id"]
                safe_text = html.escape(msg["content"]).replace("\n", "<br>")
                safe_sender = html.escape(msg["sender_name"])
                if is_mine:
                    chat_html += (
                        f'<div style="text-align:right;margin-bottom:.55rem">'
                        f'  <span class="bubble-right">{safe_text}</span><br>'
                        f'  <span class="bubble-meta" style="float:right;clear:both">'
                        f'You · {fmt_datetime(msg["created_at"])}</span>'
                        f'  <div style="clear:both"></div>'
                        f'</div>'
                    )
                else:
                    chat_html += (
                        f'<div style="text-align:left;margin-bottom:.55rem">'
                        f'  <span class="bubble-left">{safe_text}</span><br>'
                        f'  <span class="bubble-meta">{safe_sender} · {fmt_datetime(msg["created_at"])}</span>'
                        f'</div>'
                    )
            st.markdown(
                f'<div style="max-height:380px;overflow-y:auto;padding:.75rem;'
                f'border:1px solid #e5e5e5;border-radius:12px;background:#fafafa">{chat_html}</div>',
                unsafe_allow_html=True,
            )

        if selected_chat["status"] == "accepted":
            with st.form(f"chat_input_{selected_claim_id}", clear_on_submit=True):
                msg_text = st.text_area(
                    "Message:",
                    height=75,
                    placeholder="Type a message (e.g. Let's meet at Main Block Security Desk at 2 PM)…",
                    key=f"chat_msg_box_{selected_claim_id}",
                )
                send_btn = st.form_submit_button("📤 Send Message", use_container_width=True)

            if send_btn:
                if not msg_text.strip():
                    st.error("❌ Please enter a message before sending.")
                else:
                    ok, err = send_message(selected_claim_id, user["id"], msg_text.strip())
                    if ok:
                        create_notification(
                            other_id,
                            f"💬 New message from {user['full_name']} about '{selected_chat['item_name']}'.",
                            "new_message",
                            selected_claim_id,
                        )
                        st.rerun()
                    else:
                        st.error(f"❌ {err}")
        else:
            st.markdown(
                '<div class="cf-success">✅ This item has been returned and confirmed by both parties. Chat is archived.</div>',
                unsafe_allow_html=True,
            )


# ══════════════════════════════════════════════════════════════════════════════
# TAB 5 — NOTIFICATIONS
# ══════════════════════════════════════════════════════════════════════════════
with tab5:
    st.markdown("### Notifications")
    hd_col, btn_col = st.columns([3, 1])
    with hd_col:
        st.markdown(f"**{notif_count} unread notification(s)**" if notif_count else "All caught up!")
    with btn_col:
        if st.button("✅ Mark All Read", key="mark_all_read", use_container_width=True):
            mark_all_notifications_read(user["id"])
            st.rerun()

    notifs = get_notifications(user["id"])
    if not notifs:
        st.markdown('<div class="cf-info">No notifications yet.</div>', unsafe_allow_html=True)
    else:
        for notif in notifs:
            is_unread = not notif["is_read"]
            bg = "#fff8f8" if is_unread else "#ffffff"
            border = "#f2c6c6" if is_unread else "#e5e5e5"
            dot = "🔴 " if is_unread else ""

            n_col, r_col = st.columns([6, 1])
            with n_col:
                st.markdown(
                    f'<div style="background:{bg};border:1px solid {border};'
                    f'border-radius:10px;padding:.7rem 1rem;margin-bottom:.4rem">'
                    f'  <div style="font-size:.9rem;color:#222">{dot}{html.escape(notif["message"])}</div>'
                    f'  <div style="font-size:.73rem;color:#999;margin-top:.2rem">{fmt_datetime(notif["created_at"])}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            with r_col:
                if is_unread:
                    if st.button("✓", key=f"notif_read_{notif['id']}", help="Mark as read"):
                        mark_notification_read(notif["id"])
                        st.rerun()
