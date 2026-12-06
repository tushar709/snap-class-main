import streamlit as st
from src.database.db import create_attendance


def render_attendance_review(df, logs, key_prefix="review"):
    """Render editable attendance review table with Discard and Confirm & Save actions."""
    st.write('Please review attendance before confirming. You can toggle Present checkboxes if needed.')

    editable_df = df.copy()
    if "Present" not in editable_df.columns and "Status" in editable_df.columns:
        editable_df["Present"] = editable_df["Status"].astype(str).str.contains("Present")

    display_cols = [c for c in ["Name", "ID", "Source", "Present"] if c in editable_df.columns]
    edited_df = st.data_editor(
        editable_df[display_cols],
        hide_index=True,
        width='stretch',
        disabled=[c for c in display_cols if c != "Present"],
        key=f"{key_prefix}_editor",
    )

    present_count = int(edited_df["Present"].sum()) if "Present" in edited_df.columns else 0
    total_count = len(edited_df)
    st.caption(f"Summary: **{present_count} / {total_count}** students marked Present")

    present_map = dict(zip(edited_df["ID"], edited_df["Present"])) if "ID" in edited_df.columns else {}
    updated_logs = []
    for entry in logs:
        updated_entry = dict(entry)
        sid = updated_entry.get("student_id")
        if sid in present_map:
            updated_entry["is_present"] = bool(present_map[sid])
        updated_logs.append(updated_entry)

    col1, col2 = st.columns(2)

    with col1:
        if st.button('Discard', width='stretch', key=f"{key_prefix}_discard"):
            st.session_state.voice_attendance_results = None
            st.session_state.face_attendance_results = None
            st.session_state.attendance_images = []
            st.rerun()

    with col2:
        if st.button('Confirm & Save', type='primary', width='stretch', key=f"{key_prefix}_save"):
            try:
                create_attendance(updated_logs)
                st.toast("Attendance Saved!")
                st.session_state.attendance_images = []
                st.session_state.voice_attendance_results = None
                st.session_state.face_attendance_results = None
                st.rerun()
            except Exception as e:
                st.error(f'Sync failed: {e}')


@st.dialog("Attendance report")
def show_attendance_results(df, logs):
    render_attendance_review(df, logs, key_prefix="face_dialog")


def attendance_result_dialog(df, logs):
    show_attendance_results(df, logs)
