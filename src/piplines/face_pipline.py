import cv2
import dlib
import numpy as np
import face_recognition_models
import streamlit as st

from src.database.db import get_all_students

FACE_RECOGNITION_THRESHOLD = 0.50
DUPLICATE_FACE_THRESHOLD = 0.54
MIN_DETECTION_SCORE = 0.0
MIN_FACE_SIZE = 24
MAX_IMAGE_DIM = 1600


@st.cache_resource
def load_dlib_models():
    detector = dlib.get_frontal_face_detector()
    sp = dlib.shape_predictor(
        face_recognition_models.pose_predictor_model_location()
    )
    facerec = dlib.face_recognition_model_v1(
        face_recognition_models.face_recognition_model_location()
    )
    return detector, sp, facerec


@st.cache_data(ttl=60, show_spinner=False)
def get_cached_students():
    return get_all_students()


def _prepare_image(image_np, max_dim=MAX_IMAGE_DIM):
    """Validate and resize an RGB image so detection is fast and memory-safe."""
    img = np.asarray(image_np)

    if img.dtype != np.uint8:
        img = np.clip(img, 0, 255).astype(np.uint8)

    if img.ndim != 3 or img.shape[2] != 3:
        raise ValueError("Invalid image format. Expected RGB image.")

    height, width = img.shape[:2]
    largest_side = max(height, width)
    if largest_side > max_dim:
        scale = max_dim / float(largest_side)
        new_size = (max(1, int(round(width * scale))), max(1, int(round(height * scale))))
        img = cv2.resize(img, new_size, interpolation=cv2.INTER_AREA)

    return np.ascontiguousarray(img)


def _parse_embedding(raw_embedding):
    """Parse a stored 128-d face embedding into a validated float64 vector."""
    if raw_embedding is None:
        return None
    try:
        arr = np.asarray(raw_embedding, dtype=np.float64)
        if arr.shape != (128,) or not np.all(np.isfinite(arr)):
            return None
        return arr
    except (TypeError, ValueError):
        return None


def get_face_embedding(image_np, num_jitters=1, max_dim=MAX_IMAGE_DIM):
    """Detect faces in an RGB image and return 128-d embeddings ordered largest-first."""
    detector, sp, facerec = load_dlib_models()
    prepared = _prepare_image(image_np, max_dim=max_dim)

    gray = cv2.cvtColor(prepared, cv2.COLOR_RGB2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced_gray = clahe.apply(gray)

    height, width = enhanced_gray.shape[:2]
    upsample = 1 if max(height, width) >= 1000 else 2

    faces, scores, _ = detector.run(enhanced_gray, upsample, MIN_DETECTION_SCORE)

    valid_faces = []
    for face, score in zip(faces, scores):
        if score < MIN_DETECTION_SCORE:
            continue
        if face.width() < MIN_FACE_SIZE or face.height() < MIN_FACE_SIZE:
            continue
        area = face.width() * face.height()
        valid_faces.append((area, face))

    valid_faces.sort(key=lambda item: item[0], reverse=True)

    encodings = []
    for _, face in valid_faces:
        shape = sp(prepared, face)
        face_descriptor = facerec.compute_face_descriptor(
            prepared,
            shape,
            num_jitters,
        )
        encodings.append(np.array(face_descriptor, dtype=np.float64))

    return encodings


def get_student_face_bank(students_data=None, allowed_student_ids=None):
    """Build validated (student_id, embedding, student_dict) records from DB."""
    if students_data is None:
        students_data = get_cached_students()

    if not students_data:
        return []

    allowed_set = set(allowed_student_ids) if allowed_student_ids is not None else None
    bank = []
    for student in students_data:
        sid = student.get('student_id')
        if sid is None:
            continue
        if allowed_set is not None and sid not in allowed_set:
            continue
        emb = _parse_embedding(student.get('face_embedding'))
        if emb is None:
            continue
        bank.append((sid, emb, student))

    return bank


def train_classifier():
    """Refresh the cached student embedding bank without unloading dlib models."""
    get_cached_students.clear()
    return bool(get_student_face_bank())


def match_faces_to_students(encodings, student_bank, threshold=FACE_RECOGNITION_THRESHOLD):
    """Match detected face encodings 1-to-1 to the nearest students within threshold."""
    if not encodings or not student_bank:
        return {}

    pair_distances = []
    for face_idx, raw_enc in enumerate(encodings):
        enc = _parse_embedding(raw_enc)
        if enc is None:
            continue

        best_per_student = {}
        for sid, stored_emb, _ in student_bank:
            dist = float(np.linalg.norm(stored_emb - enc))
            if sid not in best_per_student or dist < best_per_student[sid]:
                best_per_student[sid] = dist

        for sid, dist in best_per_student.items():
            if dist <= threshold:
                pair_distances.append((dist, face_idx, sid))

    pair_distances.sort(key=lambda item: item[0])

    detected_students = {}
    used_faces = set()
    used_students = set()

    for dist, face_idx, sid in pair_distances:
        if face_idx in used_faces or sid in used_students:
            continue
        used_faces.add(face_idx)
        used_students.add(sid)
        confidence = max(0.0, min(1.0, 1.0 - (dist / 1.0)))
        detected_students[sid] = {
            'distance': round(dist, 4),
            'confidence': round(confidence, 4),
        }

    return detected_students


def find_duplicate_student(face_embedding, students_data=None, threshold=DUPLICATE_FACE_THRESHOLD):
    """Check whether a face embedding already matches an existing registered student."""
    query = _parse_embedding(face_embedding)
    if query is None:
        return None, None

    student_bank = get_student_face_bank(students_data=students_data)
    if not student_bank:
        return None, None

    best_student = None
    best_dist = float("inf")
    for _, stored_emb, student in student_bank:
        dist = float(np.linalg.norm(stored_emb - query))
        if dist < best_dist:
            best_dist = dist
            best_student = student

    if best_student is not None and best_dist <= threshold:
        return best_student, round(best_dist, 4)

    return None, round(best_dist, 4) if np.isfinite(best_dist) else None


def predict_attendance(
    class_image_np,
    allowed_student_ids=None,
    students_data=None,
    threshold=FACE_RECOGNITION_THRESHOLD,
    num_jitters=1,
):
    """Detect faces in an image and match them to registered (or enrolled) students."""
    encodings = get_face_embedding(class_image_np, num_jitters=num_jitters)
    student_bank = get_student_face_bank(
        students_data=students_data,
        allowed_student_ids=allowed_student_ids,
    )
    all_students = list(dict.fromkeys(sid for sid, _, _ in student_bank))

    if not encodings or not student_bank:
        return {}, all_students, len(encodings)

    detected_students = match_faces_to_students(
        encodings,
        student_bank,
        threshold=threshold,
    )
    return detected_students, all_students, len(encodings)
