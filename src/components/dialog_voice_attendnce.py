from datetime import datetime
import pandas as pd
import streamlit as st

from src.piplines.voice_pipline import process_bulk_audio
from src.database.db import get_enrolled_students_for_subject
from src.components.dialog_attendance_results import render_attendance_review


@st.dialog('Voice Attendance')
def voice_attendace_dialog(selected_subject_id):
    st.write('Record audio of students saying "I am present", then analyze to mark attendance.')

    audio_data = st.audio_input("Record classroom audio", key="voice_attendance_audio")

    if st.button('Analyze Audio', width='stretch', type='primary', key="analyze_voice_btn"):
        if audio_data is None:
            st.warning("Please record classroom audio first.")
            return

        with st.spinner('Processing audio data...'):
            enrolled_students = get_enrolled_students_for_subject(selected_subject_id)

            if not enrolled_students:
                st.warning("No students enrolled in this course.")
                return

            candidate_dict = {
                s['students']['student_id']: s['students']['voice_embedding']
                for s in enrolled_students
                if s.get('students') and s['students'].get('voice_embedding')
            }

            if not candidate_dict:
                st.error('No enrolled students have voice profiles registered.')
                return

            audio_bytes = audio_data.getvalue()
            detected_scores = process_bulk_audio(audio_bytes, candidate_dict)

            result, attendance_to_log = [], []
            current_timestamp = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

            for node in enrolled_students:
                student = node['students']
                score = float(detected_scores.get(student['student_id'], 0.0))
                is_present = score > 0.0

                result.append({
                    "Name": student['name'],
                    "ID": student['student_id'],
                    "Source": f"Voice ({score:.0%})" if is_present else "-",
                    "Present": bool(is_present),
                })

                attendance_to_log.append({
                    'student_id': student['student_id'],
                    'subject_id': selected_subject_id,
                    'timestamp': current_timestamp,
                    'is_present': bool(is_present),
                })

            st.session_state.voice_attendance_results = (pd.DataFrame(result), attendance_to_log)

    if st.session_state.get('voice_attendance_results'):
        st.divider()
        df_results, logs = st.session_state.voice_attendance_results
        render_attendance_review(df_results, logs, key_prefix="voice_dialog")
