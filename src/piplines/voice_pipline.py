import io
import librosa
import numpy as np
import streamlit as st
from resemblyzer import VoiceEncoder, preprocess_wav

VOICE_SIMILARITY_THRESHOLD = 0.68
MIN_VOICE_SAMPLES = 1600  # 0.1s at 16 kHz


@st.cache_resource
def load_voice_encoder():
    return VoiceEncoder()


def _normalize_vector(vec):
    if vec is None:
        return None
    try:
        arr = np.asarray(vec, dtype=np.float64)
        if arr.ndim != 1 or arr.size == 0 or not np.all(np.isfinite(arr)):
            return None
        norm = float(np.linalg.norm(arr))
        if norm <= 1e-12:
            return None
        return arr / norm
    except (TypeError, ValueError):
        return None


def get_voice_embeddings(audio_bytes):
    if not audio_bytes:
        return None
    try:
        encoder = load_voice_encoder()
        audio, _ = librosa.load(io.BytesIO(audio_bytes), sr=16000)
        wav = preprocess_wav(audio)
        if wav is None or len(wav) < MIN_VOICE_SAMPLES:
            st.warning("Voice recording was too short or silent. Please speak clearly.")
            return None
        embeddings = encoder.embed_utterance(wav)
        normalized = _normalize_vector(embeddings)
        return normalized.tolist() if normalized is not None else None
    except Exception as e:
        st.error(f"Voice recognition error: {e}")
        return None


def identify_speaker(new_embeddings, candidate_dict, threshold=VOICE_SIMILARITY_THRESHOLD):
    query = _normalize_vector(new_embeddings)
    if query is None or not candidate_dict:
        return None, 0.0

    best_sid = None
    best_score = -1.0

    for sid, stored_embedding in candidate_dict.items():
        ref = _normalize_vector(stored_embedding)
        if ref is None or ref.shape != query.shape:
            continue
        similarity = float(np.dot(query, ref))
        if similarity > best_score:
            best_score = similarity
            best_sid = sid

    if best_sid is not None and best_score >= threshold:
        return best_sid, best_score

    return None, max(0.0, best_score)


def process_bulk_audio(audio_bytes, candidate_dict, threshold=VOICE_SIMILARITY_THRESHOLD):
    if not audio_bytes or not candidate_dict:
        return {}

    try:
        encoder = load_voice_encoder()
        audio, sr = librosa.load(io.BytesIO(audio_bytes), sr=16000)
        segments = librosa.effects.split(audio, top_db=30)

        identified_results = {}

        for start, end in segments:
            if (end - start) < sr * 0.5:
                continue
            segmented_audio = audio[start:end]
            wav = preprocess_wav(segmented_audio)
            if wav is None or len(wav) < MIN_VOICE_SAMPLES:
                continue
            embedding = encoder.embed_utterance(wav)

            sid, score = identify_speaker(embedding, candidate_dict, threshold)

            if sid is not None:
                if sid not in identified_results or score > identified_results[sid]:
                    identified_results[sid] = float(score)

        return identified_results

    except Exception as e:
        st.error(f"Bulk voice processing error: {e}")
        return {}
