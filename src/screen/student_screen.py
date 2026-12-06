import time
import streamlit as st

from src.ui.base_layout import style_background_dashboard, style_base_layout
from src.components.header import header_dashboard
from src.components.dialogue_enroll import enroll_dialogue
from src.components.subject_card import subject_card
from src.utils.image_utils import load_rgb_numpy
from src.piplines.face_pipline import (
    predict_attendance,
    get_face_embedding,
    find_duplicate_student,
    train_classifier,
)
from src.piplines.voice_pipline import get_voice_embeddings
from src.database.db import (
    get_all_students,
    create_student,
    update_student_biometrics,
    get_student_subjects,
    get_student_attendance,
    unenroll_student_to_subject,
)


def _login_student_session(student):
    st.session_state.is_logged_in = True
    st.session_state.user_role = 'student'
    st.session_state.student_data = student
    st.session_state.pop('duplicate_student_match', None)


@st.dialog("Update Face & Voice Profile")
def update_biometrics_dialog(student):
    st.write("Refresh your face scan in better lighting or add/update your voice sample.")

    new_face_photo = st.camera_input(
        "Capture updated face photo (optional)",
        key="update_student_face_cam",
    )
    new_voice_audio = st.audio_input(
        "Record updated voice sample (optional)",
        key="update_student_voice_audio",
    )

    if st.button("Save Biometric Updates", type="primary", width="stretch"):
        face_emd = None
        voice_emd = None

        if new_face_photo is not None:
            img = load_rgb_numpy(new_face_photo)
            encodings = get_face_embedding(img, num_jitters=3)
            if not encodings:
                st.error("No face detected in the photo. Please try again.")
                return
            if len(encodings) > 1:
                st.warning("Multiple faces detected. Ensure only your face is in frame.")
                return
            face_emd = encodings[0].tolist()

        if new_voice_audio is not None:
            voice_emd = get_voice_embeddings(new_voice_audio.getvalue())
            if voice_emd is None:
                return

        if face_emd is None and voice_emd is None:
            st.warning("Please capture a new face photo or record a voice sample first.")
            return

        updated = update_student_biometrics(
            student['student_id'],
            face_embedding=face_emd,
            voice_embedding=voice_emd,
        )
        if updated:
            st.session_state.student_data = updated[0]
            train_classifier()
            st.toast("Biometric profile updated!")
            time.sleep(0.5)
            st.rerun()
        else:
            st.error("Could not update profile. Please try again.")


def student_dashboard():
    student_data = st.session_state.student_data
    student_id = student_data['student_id']
    c1, c2 = st.columns(2, vertical_alignment='center', gap='xxlarge')

    with c1:
        header_dashboard()

    with c2:
        st.subheader(f"Welcome, {student_data['name']}")
        btn_col1, btn_col2 = st.columns(2)
        with btn_col1:
            if st.button("Update Biometrics", type='primary', width='stretch'):
                update_biometrics_dialog(student_data)
        with btn_col2:
            if st.button("Logout", type='secondary', key='loginbackbtn', shortcut="control+backspace", width='stretch'):
                st.session_state['is_logged_in'] = False
                st.session_state.pop('student_data', None)
                st.session_state.pop('duplicate_student_match', None)
                st.rerun()

    st.space()

    c1, c2 = st.columns(2, vertical_alignment='center')

    with c1:
        st.header("Your enrolled subjects")

    with c2:
        if st.button("Enroll in Subject", type='primary', width='stretch'):
            enroll_dialogue()

    st.divider()

    with st.spinner('Loading your enrolled subjects...'):
        subjects = get_student_subjects(student_id)
        logs = get_student_attendance(student_id)

        stats_map = {}
        for log in logs:
            sid = log['subject_id']
            if sid not in stats_map:
                stats_map[sid] = {"total": 0, "attended": 0}
            stats_map[sid]['total'] += 1
            if log.get('is_present'):
                stats_map[sid]['attended'] += 1

        if not subjects:
            st.info("You are not enrolled in any subjects yet. Click 'Enroll in Subject' above to join one.")
            return

        cols = st.columns(2)
        for i, sub_node in enumerate(subjects):
            sub = sub_node['subjects']
            sid = sub_node['subject_id']
            stats = stats_map.get(sid, {"total": 0, "attended": 0})
            pct = round((stats['attended'] / stats['total']) * 100) if stats['total'] > 0 else 0

            def unenroll_button(subject_id=sid):
                if st.button(
                    "Unenroll from this course",
                    type='tertiary',
                    width='stretch',
                    key=f"unenroll_{subject_id}",
                ):
                    unenroll_student_to_subject(student_id, subject_id)
                    st.toast("Unenrolled from subject")
                    st.rerun()

            with cols[i % 2]:
                subject_card(
                    name=sub['name'],
                    code=sub['subject_code'],
                    section=sub['section'],
                    stats=[
                        ('🕰️', 'Total', stats['total']),
                        ('✅', 'Attended', stats['attended']),
                        ('📊', 'Rate', f"{pct}%"),
                    ],
                    footer_callback=unenroll_button,
                )


def _render_student_face_login():
    st.header('Login using Face ID', text_alignment='center')
    st.caption("Position only your face clearly in the center under good lighting.")

    login_photo = st.camera_input(
        "Position your face in the center",
        key="student_login_camera",
    )

    if login_photo is not None:
        try:
            img = load_rgb_numpy(login_photo)

            with st.spinner('AI is scanning your face...'):
                all_students = get_all_students()
                detected, _, num_faces = predict_attendance(
                    img,
                    students_data=all_students,
                    num_jitters=2,
                )

                if num_faces == 0:
                    st.warning('No face detected. Ensure good lighting and look directly at the camera.')
                elif num_faces > 1:
                    st.warning('Multiple faces detected. Please make sure only you are in the frame.')
                elif detected:
                    student_id = list(detected.keys())[0]
                    student = next(
                        (s for s in all_students if s['student_id'] == student_id),
                        None,
                    )
                    if student:
                        _login_student_session(student)
                        st.toast(f"Welcome back, {student['name']}!")
                        time.sleep(0.5)
                        st.rerun()
                else:
                    st.info('Face not recognized! If you are a new student, switch to "Register New Profile".')

        except Exception as e:
            st.error(f"Image processing failed: {e}")


def _render_student_registration():
    st.header('Register New Profile', text_alignment='center')

    with st.container(border=True):
        new_name = st.text_input(
            "Enter your name",
            placeholder="E.g. Tushar Sen",
            key="student_reg_name",
        )

        st.subheader("Face Registration")
        reg_photo = st.camera_input(
            "Capture your face",
            key="student_face_camera",
        )

        if reg_photo is not None:
            st.success("Face captured successfully!")
            st.image(reg_photo, caption="Captured Face", width=250)
        else:
            st.warning("Please capture your face before registration.")

        st.subheader('Optional: Voice Enroll Input')
        st.info("Enroll your voice for voice-based attendance.")

        audio_data = None
        try:
            audio_data = st.audio_input(
                "Record a short phrase like 'I am present, my name is Akash.'",
                key="student_reg_voice",
            )
        except Exception:
            st.error('Audio input failed!')

        if st.button('Create account', type='primary', key='create_student_account', width='stretch'):
            clean_name = new_name.strip()
            if not clean_name:
                st.warning('Please enter your name.')
            elif reg_photo is None:
                st.warning('Please capture your face before creating your account.')
            else:
                try:
                    with st.spinner('Checking profile & creating account...'):
                        img = load_rgb_numpy(reg_photo)
                        encodings = get_face_embedding(img, num_jitters=3)

                        if not encodings:
                            st.error("Couldn't detect a face. Please retake the photo in good lighting.")
                        elif len(encodings) > 1:
                            st.warning("Multiple faces detected. Only one person should be in the camera frame.")
                        else:
                            fresh_students = get_all_students()
                            existing_student, match_dist = find_duplicate_student(
                                encodings[0],
                                students_data=fresh_students,
                            )

                            if existing_student is not None:
                                st.session_state.duplicate_student_match = existing_student
                            else:
                                st.session_state.pop('duplicate_student_match', None)
                                face_emd = encodings[0].tolist()
                                voice_emd = None

                                if audio_data is not None:
                                    voice_bytes = audio_data.getvalue()
                                    voice_emd = get_voice_embeddings(voice_bytes)
                                    if voice_emd is None:
                                        st.warning("Voice sample could not be processed; please re-record or clear it to skip voice.")
                                        return

                                response_data = create_student(
                                    clean_name,
                                    face_embedding=face_emd,
                                    voice_embedding=voice_emd,
                                )

                                if response_data:
                                    train_classifier()
                                    _login_student_session(response_data[0])
                                    st.toast(f"Profile created! Hi {clean_name}")
                                    time.sleep(0.5)
                                    st.rerun()
                                else:
                                    st.error('Student registration failed. Please try again.')

                except Exception as e:
                    st.error(f"Registration failed: {e}")

        dup_student = st.session_state.get('duplicate_student_match')
        if dup_student:
            st.error(
                f"You are already registered as **{dup_student['name']}** "
                f"(ID: {dup_student['student_id']})! Duplicate profiles are not allowed."
            )
            if st.button(
                f"Login as {dup_student['name']}",
                type='secondary',
                key='login_existing_duplicate_student',
                width='stretch',
            ):
                _login_student_session(dup_student)
                st.toast(f"Welcome back, {dup_student['name']}!")
                time.sleep(0.5)
                st.rerun()


def student_screen():
    style_background_dashboard()
    style_base_layout()

    if "student_data" in st.session_state:
        student_dashboard()
        return

    c1, c2 = st.columns(2, vertical_alignment='center', gap='xxlarge')

    with c1:
        header_dashboard()

    with c2:
        if st.button(
            "Go back to home",
            type='secondary',
            key='loginbackbtn',
            shortcut="control+backspace",
        ):
            st.session_state['login_type'] = None
            st.session_state.pop('duplicate_student_match', None)
            st.rerun()

    if 'student_auth_mode' not in st.session_state:
        st.session_state.student_auth_mode = 'login'

    st.space()
    mode_c1, mode_c2 = st.columns(2)
    with mode_c1:
        login_btn_type = 'primary' if st.session_state.student_auth_mode == 'login' else 'tertiary'
        if st.button("Login with Face ID", type=login_btn_type, width='stretch', key='mode_face_login'):
            st.session_state.student_auth_mode = 'login'
            st.session_state.pop('duplicate_student_match', None)
            st.rerun()
    with mode_c2:
        reg_btn_type = 'primary' if st.session_state.student_auth_mode == 'register' else 'tertiary'
        if st.button("Register New Profile", type=reg_btn_type, width='stretch', key='mode_face_register'):
            st.session_state.student_auth_mode = 'register'
            st.rerun()

    st.divider()

    if st.session_state.student_auth_mode == 'login':
        _render_student_face_login()
    else:
        _render_student_registration()
