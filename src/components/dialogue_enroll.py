import time
import streamlit as st
from src.database.config import supabase
from src.database.db import enroll_student_to_subject, get_subject_by_code


@st.dialog('Enroll in Subject')
def enroll_dialogue():
    st.write("Enter the subject code provided by your teacher to enroll")
    join_code = st.text_input('Subject code', placeholder='Eg. CSE1001')

    if st.button('Enroll now', type='primary', width='stretch'):
        clean_code = (join_code or "").strip()
        if not clean_code:
            st.warning('Please enter the subject code.')
            return

        subject = get_subject_by_code(clean_code)
        if not subject:
            st.error(f"Subject code '{clean_code}' not found. Please check with your teacher.")
            return

        student_id = st.session_state.student_data['student_id']
        check = (
            supabase.table('subjects_student')
            .select('*')
            .eq('student_id', student_id)
            .eq('subject_id', subject['subject_id'])
            .execute()
        )

        if check.data:
            st.warning("You are already enrolled in this subject.")
        else:
            enroll_student_to_subject(student_id, subject['subject_id'])
            st.success(f"Successfully enrolled in {subject['name']}!")
            time.sleep(0.5)
            st.rerun()
