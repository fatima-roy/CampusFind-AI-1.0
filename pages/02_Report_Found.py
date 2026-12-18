"""
pages/02_Report_Found.py — Phase 3 Finder Flow.

Features:
  • Report Found Item form (public metadata + photo + isolated private identifying details)
  • Pillow-validated JPG/PNG uploads (max 5 MB, safe UUID filenames)
  • Manage My Active Listings (view, edit, and delete own active listings only)
  • Strict private-details isolation (only the finder owns/sees private details)
"""

from datetime import date, datetime
import streamlit as st

st.set_page_config(
    page_title="Report Found Item – CampusFind AI",
    page_icon="📦",
    layout="wide",
)

from database import (
    create_item,
    delete_item,
    get_claims_on_item,
    get_items_by_finder,
    get_private_details,
    save_private_details,
    update_item,
)
from utils import (
    CATEGORIES,
    LOCATIONS,
    fmt_date,
    page_header,
    render_sidebar_user,
    require_login,
    resolve_image_path,
    save_image,
    status_badge,
    validate_image,
)

user = require_login()
render_sidebar_user(user)
page_header(
    "📦 Report Found Item",
    "Log a found campus item and securely record private verification details.",
)

if user.get("is_admin"):
    st.info(
        "🛡️ You are signed in as an Administrator. Student accounts are used for "
        "reporting and claiming items; administrators moderate via the Admin Panel."
    )
    st.stop()

st.markdown(
    '<div class="cf-info">'
    '🔒 <strong>Privacy Guarantee:</strong> Public details appear in campus search results. '
    'Private identifying details are stored separately, <em>never shown publicly or to claimants</em>, '
    'and are accessed only by you and the local AI claim verification process.'
    '</div>',
    unsafe_allow_html=True,
)

tab_report, tab_manage = st.tabs([
    "➕ Report Found Item",
    "🛠️ Manage My Found Listings",
])


# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 — REPORT FOUND ITEM FORM
# ══════════════════════════════════════════════════════════════════════════════
with tab_report:
    col_form, col_guide = st.columns([2, 1], gap="large")

    with col_form:
        with st.form("report_found_form", clear_on_submit=True):
            st.markdown(
                '<div class="cf-card-header">📢 Public Details (Searchable)</div>',
                unsafe_allow_html=True,
            )
            st.caption("Visible to University of Lahore students searching for lost belongings.")

            item_name = st.text_input(
                "Item Name *",
                placeholder="e.g. Black Laptop Bag, Samsung Galaxy Phone, Leather Wallet",
                key="rf_item_name",
            )

            c1, c2 = st.columns(2)
            with c1:
                category = st.selectbox("Category *", CATEGORIES, key="rf_category")
            with c2:
                colour = st.text_input("Colour *", placeholder="e.g. Black, Navy Blue", key="rf_colour")

            c3, c4 = st.columns(2)
            with c3:
                location = st.selectbox("Location Found *", LOCATIONS, key="rf_location")
            with c4:
                date_found = st.date_input(
                    "Date Found *",
                    value=date.today(),
                    max_value=date.today(),
                    key="rf_date_found",
                )

            description = st.text_area(
                "Public Description *",
                placeholder="General description only. Do NOT reveal hidden serials, marks, or contents here.",
                height=100,
                key="rf_description",
            )
            image = st.file_uploader(
                "Item Photograph (optional — real JPG/PNG only, max 5 MB)",
                type=["jpg", "jpeg", "png"],
                key="rf_image",
            )

            st.markdown("<br>", unsafe_allow_html=True)
            st.markdown(
                '<div class="cf-card-header">🔒 Private Identifying Details (Hidden)</div>',
                unsafe_allow_html=True,
            )
            st.caption(
                "Stored in a separate table and never displayed to searchers, claimants, or admins. "
                "Provide at least one private identifying detail."
            )

            marks = st.text_area(
                "Marks, Scratches or Physical Damage",
                placeholder="Scratches, dents, stickers, tears — exact location and colour.",
                height=80,
                key="rf_marks",
            )
            contents = st.text_area(
                "Contents / Attached Items",
                placeholder="Items inside a bag/wallet, keychain, phone lock-screen wallpaper…",
                height=80,
                key="rf_contents",
            )
            unique_ids = st.text_area(
                "Unique Identifiers",
                placeholder="Name written inside, last 4 digits of IMEI/serial, student ID printed…",
                height=80,
                key="rf_unique",
            )
            additional = st.text_area(
                "Additional Private Notes (optional)",
                placeholder="Any extra hidden detail only the real owner would know.",
                height=65,
                key="rf_additional",
            )

            submitted = st.form_submit_button("📤 Submit Found Item", use_container_width=True)

        if submitted:
            errors = []
            if not item_name.strip() or len(item_name.strip()) < 2:
                errors.append("Item name is required (at least 2 characters).")
            if not colour.strip():
                errors.append("Colour is required.")
            if not description.strip() or len(description.strip()) < 5:
                errors.append("Public description is required (at least 5 characters).")
            if not (marks.strip() or contents.strip() or unique_ids.strip()):
                errors.append(
                    "Please enter at least one private identifying detail "
                    "(marks/scratches, contents, or unique identifiers)."
                )

            img_ok, img_msg = validate_image(image)
            if not img_ok:
                errors.append(img_msg)

            if errors:
                for err in errors:
                    st.error(f"❌ {err}")
            else:
                try:
                    img_path = save_image(image)
                    item_id = create_item(
                        finder_id=user["id"],
                        item_name=item_name.strip(),
                        category=category,
                        colour=colour.strip(),
                        location_found=location,
                        date_found=str(date_found),
                        description=description.strip(),
                        image_path=img_path,
                    )
                    save_private_details(
                        item_id=item_id,
                        marks_scratches=marks.strip(),
                        contents=contents.strip(),
                        unique_identifiers=unique_ids.strip(),
                        additional_info=additional.strip(),
                        finder_id=user["id"],
                    )
                    st.success(
                        f"✅ '{item_name.strip()}' has been listed! "
                        "Your private identifying details are stored separately and protected."
                    )
                except Exception as exc:
                    st.error(f"❌ Could not save listing: {exc}")

    with col_guide:
        st.markdown(
            '<div class="cf-card">'
            '<div class="cf-card-header">📖 How Verification Works</div>'
            '<div style="font-size:.88rem;color:#444;line-height:1.75">'
            '<strong>1. Public Listing</strong><br>'
            'Students searching for lost items see only the photo, name, category, colour, location, date, and public description.<br><br>'
            '<strong>2. Hidden Private Details</strong><br>'
            'Your private details stay isolated and are compared locally by AI when someone submits an ownership claim.<br><br>'
            '<strong>3. You Decide</strong><br>'
            'Review AI comparison results and approve only the real owner.'
            '</div></div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="cf-card">'
            '<div class="cf-card-header">🛡️ Upload &amp; Privacy Rules</div>'
            '<div style="font-size:.85rem;color:#444;line-height:1.7">'
            '• Images must be genuine <strong>JPG</strong> or <strong>PNG</strong> (max 5 MB)<br>'
            '• Never write serial numbers or bag contents in the public description<br>'
            '• Only you can edit or delete your active listings'
            '</div></div>',
            unsafe_allow_html=True,
        )


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 — MANAGE MY REPORTED LISTINGS (EDIT & DELETE OWN ACTIVE LISTINGS)
# ══════════════════════════════════════════════════════════════════════════════
with tab_manage:
    st.markdown("### My Reported Found Items")
    my_items = get_items_by_finder(user["id"])

    if not my_items:
        st.markdown(
            '<div class="cf-info">You have not reported any found items yet. '
            'Use the <strong>Report Found Item</strong> tab to add one.</div>',
            unsafe_allow_html=True,
        )
    else:
        for item in my_items:
            claims_on = get_claims_on_item(item["id"])
            pending_n = sum(1 for c in claims_on if c["status"] == "pending")
            pending_html = (
                f' <span style="color:#e65100;font-weight:700">· ⚠ {pending_n} pending claim(s)</span>'
                if pending_n
                else ""
            )

            st.markdown(
                f'<div class="cf-card">'
                f'  <div class="cf-card-header">📦 {item["item_name"]} '
                f'    <span style="float:right">{status_badge(item["status"])}</span>'
                f'  </div>'
                f'  <div style="font-size:.88rem;color:#555;margin-bottom:.4rem">'
                f'    🏷️ {item["category"]} &nbsp;|&nbsp; 🎨 {item["colour"]} &nbsp;|&nbsp; '
                f'    📍 {item["location_found"]} &nbsp;|&nbsp; 📅 {fmt_date(item["date_found"])}{pending_html}'
                f'  </div>'
                f'  <p style="font-size:.9rem;color:#444;margin:0">{item["description"]}</p>'
                f'</div>',
                unsafe_allow_html=True,
            )

            resolved_img = resolve_image_path(item.get("image_path"))
            if resolved_img:
                st.image(resolved_img, width=180)

            if item["status"] == "active":
                c_edit, c_del, _sp = st.columns([1, 1, 4])
                with c_edit:
                    if st.button("✏️ Edit", key=f"rf_edit_btn_{item['id']}"):
                        st.session_state[f"rf_editing_{item['id']}"] = True
                with c_del:
                    if st.button("🗑️ Delete", key=f"rf_del_btn_{item['id']}"):
                        st.session_state[f"rf_del_confirm_{item['id']}"] = True

                if st.session_state.get(f"rf_editing_{item['id']}"):
                    priv = get_private_details(item["id"], requester_id=user["id"]) or {}
                    with st.expander(f"✏️ Edit '{item['item_name']}'", expanded=True):
                        with st.form(f"rf_edit_form_{item['id']}"):
                            e_name = st.text_input("Item Name *", value=item["item_name"])
                            ec1, ec2 = st.columns(2)
                            with ec1:
                                cat_idx = CATEGORIES.index(item["category"]) if item["category"] in CATEGORIES else 0
                                e_cat = st.selectbox("Category *", CATEGORIES, index=cat_idx)
                            with ec2:
                                e_col = st.text_input("Colour *", value=item["colour"])
                            ec3, ec4 = st.columns(2)
                            with ec3:
                                loc_idx = LOCATIONS.index(item["location_found"]) if item["location_found"] in LOCATIONS else 0
                                e_loc = st.selectbox("Location Found *", LOCATIONS, index=loc_idx)
                            with ec4:
                                e_date = st.date_input(
                                    "Date Found *",
                                    value=datetime.strptime(item["date_found"], "%Y-%m-%d").date(),
                                    max_value=date.today(),
                                )
                            e_desc = st.text_area("Public Description *", value=item["description"])
                            e_img = st.file_uploader(
                                "Replace Photo (optional — JPG/PNG, max 5 MB)",
                                type=["jpg", "jpeg", "png"],
                                key=f"rf_eimg_{item['id']}",
                            )
                            st.markdown("**Private Identifying Details (Hidden)**")
                            e_marks = st.text_area("Marks / Scratches", value=priv.get("marks_scratches", ""))
                            e_cont = st.text_area("Contents / Attached Items", value=priv.get("contents", ""))
                            e_uniq = st.text_area("Unique Identifiers", value=priv.get("unique_identifiers", ""))
                            e_add = st.text_area("Additional Notes", value=priv.get("additional_info", ""))

                            save_btn = st.form_submit_button("💾 Save Changes", use_container_width=True)
                            cancel_btn = st.form_submit_button("Cancel")

                        if cancel_btn:
                            st.session_state.pop(f"rf_editing_{item['id']}", None)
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
                                new_img = save_image(e_img) if e_img else None
                                ok, msg = update_item(
                                    item["id"],
                                    e_name.strip(),
                                    e_cat,
                                    e_col.strip(),
                                    e_loc,
                                    str(e_date),
                                    e_desc.strip(),
                                    new_img,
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
                                    st.session_state.pop(f"rf_editing_{item['id']}", None)
                                    st.success(f"✅ {msg}")
                                    st.rerun()
                                else:
                                    st.error(f"❌ {msg}")

                if st.session_state.get(f"rf_del_confirm_{item['id']}"):
                    st.warning(f"⚠️ Delete **{item['item_name']}** and its uploaded image permanently?")
                    cy, cn = st.columns(2)
                    with cy:
                        if st.button("✅ Yes, Delete", key=f"rf_yes_del_{item['id']}"):
                            ok, msg = delete_item(item["id"], finder_id=user["id"])
                            st.session_state.pop(f"rf_del_confirm_{item['id']}", None)
                            if ok:
                                st.success(f"✅ {msg}")
                                st.rerun()
                            else:
                                st.error(f"❌ {msg}")
                    with cn:
                        if st.button("❌ Cancel", key=f"rf_no_del_{item['id']}"):
                            st.session_state.pop(f"rf_del_confirm_{item['id']}", None)
                            st.rerun()
            else:
                st.caption("Editing and deleting are locked because this item is no longer active.")

            st.markdown("---")
