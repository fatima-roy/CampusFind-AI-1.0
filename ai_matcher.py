"""
ai_matcher.py — 100% Local AI Claim Verification for CampusFind AI.

Design:
  1. Loads SentenceTransformer('all-MiniLM-L6-v2') locally (cached once via @st.cache_resource).
  2. Never sends private details or claim data to any external or paid API.
  3. Compares claimant answers against finder private details via cosine similarity.
  4. Normalizes weights dynamically over populated private fields only.
  5. Classifies each field as:
       • Matching information
       • Inconsistent information
       • Missing information
       • Not recorded by finder (excluded from weighted average)
  6. Produces a consistency assessment (Low / Medium / High) and a clear local
     Python explanation without inventing ownership probabilities or auto-deciding.
"""

import json
import os
import re
import sys
import numpy as np
import streamlit as st

_BASE_WEIGHTS = {
    "marks_scratches": 0.30,
    "contents": 0.30,
    "unique_identifiers": 0.40,
}

_FIELD_LABELS = {
    "marks_scratches": "Marks / Scratches",
    "contents": "Contents / Attached Items",
    "unique_identifiers": "Unique Identifiers",
}

_ANSWER_KEYS = {
    "marks_scratches": "marks_answer",
    "contents": "contents_answer",
    "unique_identifiers": "unique_answer",
}

_EMPTY_ANSWERS = {"", "none", "n/a", "na", "nil", "nothing", "idk", "dont know", "don't know", "-"}
MATCH_THRESHOLD = 55.0


@st.cache_resource(show_spinner="Loading local AI verification model (first run only)…")
def load_model():
    """Load and cache all-MiniLM-L6-v2 locally without external inference APIs."""
    try:
        os.environ["TOKENIZERS_PARALLELISM"] = "false"
        if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
            for dll_dir in (sys.prefix, os.path.join(sys.prefix, "Scripts")):
                if os.path.isdir(dll_dir):
                    os.add_dll_directory(dll_dir)
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer("all-MiniLM-L6-v2")
    except Exception:
        return None


def _cosine(v1: np.ndarray, v2: np.ndarray) -> float:
    denom = float(np.linalg.norm(v1) * np.linalg.norm(v2))
    return float(np.dot(v1, v2) / denom) if denom > 1e-9 else 0.0


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def _keyword_overlap(text1: str, text2: str) -> float:
    """Fallback Jaccard similarity used only if SentenceTransformer cannot load."""
    w1 = _tokenize(text1)
    w2 = _tokenize(text2)
    if not w1 or not w2:
        return 0.0
    return len(w1 & w2) / len(w1 | w2)


def compute_similarity(text1: str, text2: str, model=None) -> float:
    """
    Compute semantic similarity in [0.0, 1.0] using local all-MiniLM-L6-v2
    embeddings and cosine similarity.
    """
    t1 = (text1 or "").strip()
    t2 = (text2 or "").strip()
    if not t1 or not t2:
        return 0.0

    if model is None:
        model = load_model()

    if model is not None:
        try:
            embeddings = model.encode([t1, t2], normalize_embeddings=True)
            score = float(np.dot(embeddings[0], embeddings[1]))
            return max(0.0, min(1.0, score))
        except Exception:
            pass

    return _keyword_overlap(t1, t2)


def _is_missing_answer(answer: str) -> bool:
    cleaned = re.sub(r"\s+", " ", (answer or "").strip().lower())
    return cleaned in _EMPTY_ANSWERS


def _local_explanation(breakdown: dict, overall: float, confidence: str, used_embeddings: bool) -> str:
    """Generate a deterministic, transparent 2-sentence consistency summary locally."""
    matching = [v["label"] for v in breakdown.values() if v["status"] == "Matching information"]
    inconsistent = [v["label"] for v in breakdown.values() if v["status"] == "Inconsistent information"]
    missing = [v["label"] for v in breakdown.values() if v["status"] == "Missing information"]

    parts = []
    if matching:
        parts.append(f"matching information in {', '.join(matching)}")
    if inconsistent:
        parts.append(f"inconsistent details in {', '.join(inconsistent)}")
    if missing:
        parts.append(f"missing claimant input for {', '.join(missing)}")

    summary_clause = "; ".join(parts) if parts else "no comparable private details recorded"
    method_note = "local semantic embeddings" if used_embeddings else "local keyword comparison"

    sentence_1 = (
        f"Using {method_note}, the claim achieved an overall consistency score of "
        f"{overall:.1f}/100 ({confidence} consistency) with {summary_clause}."
    )
    if confidence == "High":
        sentence_2 = (
            "The answers align closely with the hidden details, though the finder "
            "should still review the raw responses before deciding whether to accept or reject."
        )
    elif confidence == "Medium":
        sentence_2 = (
            "Some details align while others are inconsistent or missing, so the finder "
            "should review each response carefully before accepting or rejecting."
        )
    else:
        sentence_2 = (
            "The responses show low consistency with the recorded private details; "
            "the finder should verify carefully or reject if the mismatch cannot be explained."
        )
    return f"{sentence_1} {sentence_2}"


def evaluate_claim(private_details: dict, claim_answers: dict) -> dict:
    """
    Compare *claim_answers* against *private_details* strictly locally.

    Returns
    -------
    dict:
      score_marks, score_contents, score_unique (0–100; 0 if unrecorded)
      overall_score (0–100 normalized over populated private fields)
      confidence_level ('Low' | 'Medium' | 'High')
      ai_explanation (local 2-sentence summary)
      field_breakdown (dict per field with status, score, populated, label)
      field_breakdown_json (JSON string for DB storage)
    """
    model = load_model()
    used_embeddings = model is not None

    # Fold optional additional_info into unique_identifiers comparison context if present
    extra_note = (private_details.get("additional_info") or "").strip()

    breakdown = {}
    populated_weights = {}

    for field, base_weight in _BASE_WEIGHTS.items():
        priv_text = (private_details.get(field) or "").strip()
        if field == "unique_identifiers" and extra_note:
            priv_text = f"{priv_text}. {extra_note}".strip(". ")

        ans_text = (claim_answers.get(_ANSWER_KEYS[field]) or "").strip()

        if not priv_text:
            breakdown[field] = {
                "label": _FIELD_LABELS[field],
                "populated": False,
                "score": None,
                "status": "Not recorded by finder",
            }
            continue

        populated_weights[field] = base_weight

        if _is_missing_answer(ans_text):
            breakdown[field] = {
                "label": _FIELD_LABELS[field],
                "populated": True,
                "score": 0.0,
                "status": "Missing information",
            }
        else:
            sim_score = round(compute_similarity(priv_text, ans_text, model=model) * 100.0, 1)
            status = (
                "Matching information"
                if sim_score >= MATCH_THRESHOLD
                else "Inconsistent information"
            )
            breakdown[field] = {
                "label": _FIELD_LABELS[field],
                "populated": True,
                "score": sim_score,
                "status": status,
            }

    total_weight = sum(populated_weights.values())
    if total_weight > 0:
        overall = sum(
            breakdown[f]["score"] * (w / total_weight)
            for f, w in populated_weights.items()
        )
        overall = round(min(100.0, max(0.0, overall)), 1)
    else:
        overall = 0.0

    if overall >= 65.0:
        confidence = "High"
    elif overall >= 35.0:
        confidence = "Medium"
    else:
        confidence = "Low"

    explanation = _local_explanation(breakdown, overall, confidence, used_embeddings)

    return {
        "score_marks": breakdown["marks_scratches"]["score"] or 0.0,
        "score_contents": breakdown["contents"]["score"] or 0.0,
        "score_unique": breakdown["unique_identifiers"]["score"] or 0.0,
        "overall_score": overall,
        "confidence_level": confidence,
        "ai_explanation": explanation,
        "field_breakdown": breakdown,
        "field_breakdown_json": json.dumps(breakdown),
        "used_embeddings": used_embeddings,
    }


def parse_field_breakdown(claim: dict) -> dict:
    """Safely parse stored field_breakdown JSON or reconstruct fallback statuses."""
    raw = claim.get("field_breakdown")
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

    fallback = {}
    score_map = {
        "marks_scratches": (claim.get("score_marks", 0.0), claim.get("marks_answer", "")),
        "contents": (claim.get("score_contents", 0.0), claim.get("contents_answer", "")),
        "unique_identifiers": (claim.get("score_unique", 0.0), claim.get("unique_answer", "")),
    }
    for field, (sc, ans) in score_map.items():
        if _is_missing_answer(ans):
            status = "Missing information"
        elif (sc or 0.0) >= MATCH_THRESHOLD:
            status = "Matching information"
        else:
            status = "Inconsistent information"
        fallback[field] = {
            "label": _FIELD_LABELS[field],
            "populated": True,
            "score": round(float(sc or 0.0), 1),
            "status": status,
        }
    return fallback
