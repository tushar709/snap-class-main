import io
import sys
import types
import unittest
from unittest.mock import MagicMock
import numpy as np
from PIL import Image

# Stub src.database.config so unit tests run offline without reading user-level secrets.toml
_mock_config = types.ModuleType("src.database.config")
_mock_config.supabase = MagicMock()
sys.modules.setdefault("src.database.config", _mock_config)

from src.utils.image_utils import load_rgb_pil_image, load_rgb_numpy
from src.piplines.face_pipline import (
    FACE_RECOGNITION_THRESHOLD,
    DUPLICATE_FACE_THRESHOLD,
    match_faces_to_students,
    find_duplicate_student,
    get_student_face_bank,
    predict_attendance,
    _prepare_image,
)
from src.piplines.voice_pipline import identify_speaker


class TestImageUtils(unittest.TestCase):
    def test_exif_orientation_transpose(self):
        # 20x10 landscape image tagged with EXIF Orientation=6 (rotate 90 CW -> 10x20 portrait)
        img = Image.new("RGB", (20, 10), color=(255, 0, 0))
        exif = img.getexif()
        exif[274] = 6  # Orientation: Rotate 90 CW
        buf = io.BytesIO()
        img.save(buf, format="JPEG", exif=exif.tobytes())

        loaded = load_rgb_pil_image(buf.getvalue())
        self.assertEqual(loaded.size, (10, 20))
        arr = load_rgb_numpy(buf.getvalue())
        self.assertEqual(arr.shape, (20, 10, 3))
        self.assertEqual(arr.dtype, np.uint8)


class TestFaceMatching(unittest.TestCase):
    def _unit_vec(self, idx, scale=1.0):
        v = np.zeros(128, dtype=np.float64)
        v[idx] = scale
        return v

    def test_rejects_wrong_face_above_threshold(self):
        alice_emb = self._unit_vec(0, 1.0)
        bob_emb = self._unit_vec(1, 1.0)
        students = [
            {"student_id": 1, "name": "Alice", "face_embedding": alice_emb.tolist()},
            {"student_id": 2, "name": "Bob", "face_embedding": bob_emb.tolist()},
        ]
        bank = get_student_face_bank(students_data=students)

        # Stranger far from both Alice and Bob (distance ~1.0 > 0.50)
        stranger_emb = self._unit_vec(2, 1.0)
        matched = match_faces_to_students([stranger_emb], bank, threshold=FACE_RECOGNITION_THRESHOLD)
        self.assertEqual(matched, {})

    def test_nearest_neighbor_and_one_to_one_assignment(self):
        alice_emb = self._unit_vec(0, 1.0)
        bob_emb = self._unit_vec(1, 1.0)
        students = [
            {"student_id": 1, "name": "Alice", "face_embedding": alice_emb.tolist()},
            {"student_id": 2, "name": "Bob", "face_embedding": bob_emb.tolist()},
        ]
        bank = get_student_face_bank(students_data=students)

        # Face 0 is close to Alice (dist 0.1), Face 1 is slightly noisier Alice (dist 0.3)
        # Only one face should be assigned to Alice (the closer one: Face 0)
        f0 = self._unit_vec(0, 0.9)
        f1 = self._unit_vec(0, 0.7)
        matched = match_faces_to_students([f0, f1], bank)
        self.assertIn(1, matched)
        self.assertNotIn(2, matched)
        self.assertAlmostEqual(matched[1]["distance"], 0.1, places=3)

    def test_allowed_student_ids_filters_unenrolled(self):
        alice_emb = self._unit_vec(0, 1.0)
        bob_emb = self._unit_vec(1, 1.0)
        students = [
            {"student_id": 1, "name": "Alice", "face_embedding": alice_emb.tolist()},
            {"student_id": 2, "name": "Bob", "face_embedding": bob_emb.tolist()},
        ]
        # Only student 2 is enrolled
        bank = get_student_face_bank(students_data=students, allowed_student_ids=[2])
        self.assertEqual(len(bank), 1)
        self.assertEqual(bank[0][0], 2)

        # Alice's face must NOT match Bob
        matched = match_faces_to_students([alice_emb], bank)
        self.assertEqual(matched, {})

    def test_duplicate_student_detection(self):
        alice_emb = self._unit_vec(0, 1.0)
        students = [
            {"student_id": 1, "name": "Alice", "face_embedding": alice_emb.tolist()},
        ]

        # Same person registering again with slight variation (distance 0.25 <= DUPLICATE_FACE_THRESHOLD)
        alice_again = self._unit_vec(0, 1.0)
        alice_again[5] = 0.25
        dup, dist = find_duplicate_student(alice_again, students_data=students)
        self.assertIsNotNone(dup)
        self.assertEqual(dup["student_id"], 1)
        self.assertLessEqual(dist, DUPLICATE_FACE_THRESHOLD)

        # New person (distance ~1.41 > DUPLICATE_FACE_THRESHOLD)
        charlie = self._unit_vec(3, 1.0)
        dup2, _ = find_duplicate_student(charlie, students_data=students)
        self.assertIsNone(dup2)

    def test_prepare_image_resizes_oversized_image(self):
        big_img = np.zeros((3200, 2400, 3), dtype=np.uint8)
        prepared = _prepare_image(big_img, max_dim=1600)
        self.assertEqual(max(prepared.shape[:2]), 1600)
        self.assertEqual(prepared.shape, (1600, 1200, 3))

    def test_predict_attendance_empty_image_returns_no_faces(self):
        blank = np.zeros((200, 200, 3), dtype=np.uint8)
        students = [{"student_id": 1, "name": "Alice", "face_embedding": [0.0] * 128}]
        detected, all_ids, num_faces = predict_attendance(blank, students_data=students)
        self.assertEqual(detected, {})
        self.assertEqual(all_ids, [1])
        self.assertEqual(num_faces, 0)


class TestVoiceMatching(unittest.TestCase):
    def test_identify_speaker_cosine_similarity(self):
        v1 = np.zeros(256, dtype=np.float64)
        v1[0] = 5.0  # Unnormalized input
        v2 = np.zeros(256, dtype=np.float64)
        v2[1] = 5.0

        candidates = {10: v1.tolist(), 20: v2.tolist()}
        sid, score = identify_speaker(v1, candidates, threshold=0.68)
        self.assertEqual(sid, 10)
        self.assertAlmostEqual(score, 1.0, places=5)

        v_other = np.zeros(256, dtype=np.float64)
        v_other[2] = 1.0
        sid_none, _ = identify_speaker(v_other, candidates, threshold=0.68)
        self.assertIsNone(sid_none)


class TestModuleImports(unittest.TestCase):
    def test_all_ui_and_component_modules_import(self):
        import src.screen.home_screen
        import src.screen.student_screen
        import src.screen.teacher_screen
        import src.components.dialog_add_photos
        import src.components.dialog_attendance_results
        import src.components.dialog_voice_attendnce
        import src.components.dialogue_auto_enroll
        import src.components.dialogue_create_subject
        import src.components.dialogue_enroll
        import src.components.dialogue_share_subject
        import src.components.header
        import src.components.subject_card
        import src.ui.base_layout


if __name__ == "__main__":
    unittest.main()
