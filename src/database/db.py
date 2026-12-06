#create the function to store teachers data in the database

import bcrypt
from src.database.config import supabase
import streamlit as st

#now create the hashpass fucntion for hased the password

def hash_pass(pwd):
    return bcrypt.hashpw(pwd.encode() , bcrypt.gensalt()).decode()

def check_pass(pwd , hashed):
    return bcrypt.checkpw(pwd.encode() , hashed.encode())


def check_teacher_exists(username):
    # check for unique username, return True when username is already taken
    clean_username = (username or "").strip()
    response = supabase.table("teachers").select("username").eq("username", clean_username).execute()
    return len(response.data) > 0

def create_teacher(username, password, name):
    data = {
        "username": (username or "").strip(),
        "password": hash_pass(password),
        "name": (name or "").strip(),
    }
    response = supabase.table("teachers").insert(data).execute()
    return response.data

def teacher_login(username, password):
    clean_username = (username or "").strip()
    response = supabase.table("teachers").select("*").eq("username", clean_username).execute()

    if response.data:
        teacher = response.data[0]
        if check_pass(password, teacher['password']):
            return teacher
    return None

def get_all_students():
    response = supabase.table('students').select("*").execute()
    return response.data

def create_student(new_name, face_embedding=None, voice_embedding=None):
    data = {
        'name': (new_name or "").strip(),
        'face_embedding': face_embedding,
        'voice_embedding': voice_embedding,
    }
    response = supabase.table('students').insert(data).execute()
    return response.data

def update_student_biometrics(student_id, face_embedding=None, voice_embedding=None):
    """Update face and/or voice embedding for an existing student profile."""
    updates = {}
    if face_embedding is not None:
        updates['face_embedding'] = face_embedding
    if voice_embedding is not None:
        updates['voice_embedding'] = voice_embedding
    if not updates:
        return None
    response = supabase.table('students').update(updates).eq('student_id', student_id).execute()
    return response.data

def create_subject(subject_code, name, section, teacher_id):
    data = {
        "subject_code": (subject_code or "").strip(),
        "name": (name or "").strip(),
        "section": (section or "").strip(),
        "teacher_id": teacher_id,
    }
    response = supabase.table("subjects").insert(data).execute()
    return response.data

def get_subject_by_code(subject_code):
    clean_code = (subject_code or "").strip()
    if not clean_code:
        return None
    response = supabase.table('subjects').select('subject_id, name, subject_code, section').eq('subject_code', clean_code).execute()
    if response.data:
        return response.data[0]
    response = supabase.table('subjects').select('subject_id, name, subject_code, section').ilike('subject_code', clean_code).execute()
    return response.data[0] if response.data else None

def get_enrolled_students_for_subject(subject_id):
    response = supabase.table('subjects_student').select("* , students(*)").eq('subject_id', subject_id).execute()
    return response.data

def get_teacher_subjects(teacher_id):
    response = supabase.table('subjects').select("* , subjects_student(count) , attendance_log(timestamp)").eq("teacher_id", teacher_id).execute()
    subjects = response.data

    for sub in subjects:
        sub['total_students'] = sub.get("subjects_student", [{}])[0].get('count', 0) if sub.get('subjects_student') else 0
        attendance = sub.get('attendance_log', [])
        unique_sessions = len(set(
            log['timestamp'].split('.')[0] for log in attendance if log.get('timestamp')
        ))
        sub['total_classes'] = unique_sessions

        sub.pop('subjects_student', None)
        sub.pop('attendance_log', None)

    return subjects    
 
def enroll_student_to_subject(student_id , subject_id ):
    data = {'student_id' :  student_id , 'subject_id' : subject_id}
    response = supabase.table('subjects_student').insert(data).execute()
    return response.data

def unenroll_student_to_subject( student_id , subject_id ):
    response = supabase.table('subjects_student').delete().eq('student_id' , student_id).eq('subject_id' , subject_id).execute()
    return response.data

def get_student_subjects(student_id):
    response = supabase.table('subjects_student').select('* , subjects(*)').eq('student_id' , student_id).execute()
    return response.data

def get_student_attendance(student_id):
    response = supabase.table('attendance_log').select('* , subjects(*)').eq('student_id' , student_id).execute()
    return response.data

def create_attendance(log):
    response = supabase.table('attendance_log').insert(log).execute()
    return response.data

def get_attendance_for_teacher(teacher_id):
    response = supabase.table('attendance_log').select("* , subjects!inner(*)").eq('subjects.teacher_id' , teacher_id).execute()
    return response.data


    