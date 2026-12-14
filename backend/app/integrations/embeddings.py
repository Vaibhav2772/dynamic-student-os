"""Semantic Similarity via Gemini Embeddings with Automatic Local scikit-learn TF-IDF Fallback."""

from __future__ import annotations

import logging
import math
import re
from typing import Sequence

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.config import get_settings

logger = logging.getLogger("student_os.embeddings")


def _tokenize(text: str) -> set[str]:
    return {tok for tok in re.findall(r"[a-z0-9]+", text.lower()) if len(tok) >= 2}


def _cosine_vectors(a: Sequence[float], b: Sequence[float]) -> float:
    va = np.asarray(a, dtype=np.float64)
    vb = np.asarray(b, dtype=np.float64)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom <= 1e-12:
        return 0.0
    return float(max(0.0, min(1.0, float(np.dot(va, vb)) / denom)))


def _local_tfidf_cosine(query_text: str, candidate_text: str) -> float:
    """Offline-safe deterministic cosine similarity combining TF-IDF + normalized token overlap."""
    q = (query_text or "").strip()
    c = (candidate_text or "").strip()
    if not q or not c:
        return 0.0

    tfidf_score = 0.0
    try:
        vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        mat = vec.fit_transform([q, c])
        tfidf_score = float(cosine_similarity(mat[0:1], mat[1:2])[0][0])
    except ValueError:
        tfidf_score = 0.0

    q_toks = _tokenize(q)
    c_toks = _tokenize(c)
    overlap = len(q_toks & c_toks) / max(1, min(len(q_toks), 6)) if (q_toks and c_toks) else 0.0
    blended = 0.65 * tfidf_score + 0.35 * min(1.0, overlap)
    # Smoothly map into intuitive [0, 1] match scale
    return float(max(0.0, min(1.0, math.sqrt(max(0.0, blended)))))


def compute_domain_similarity(
    user_domains: list[str],
    hackathon_text: str,
    use_remote_embeddings: bool = True,
) -> tuple[float, str]:
    """
    Compute cosine similarity in [0.0, 1.0] between user domain preferences and a hackathon description.
    Tries Gemini `gemini-embedding-001` when GOOGLE_API_KEY is configured and online; automatically
    falls back to local scikit-learn TF-IDF cosine similarity offline or on any API error.
    Returns `(score, backend_used)`.
    """
    query_text = ", ".join(d.strip() for d in user_domains if d.strip())
    if not query_text or not hackathon_text.strip():
        return 0.0, "empty"

    settings = get_settings()
    if use_remote_embeddings and settings.google_api_key:
        try:
            from google import genai

            client = genai.Client(api_key=settings.google_api_key)
            resp = client.models.embed_content(
                model=settings.gemini_embedding_model_id,
                contents=[query_text, hackathon_text[:4000]],
            )
            if resp.embeddings and len(resp.embeddings) == 2:
                v1 = resp.embeddings[0].values
                v2 = resp.embeddings[1].values
                if v1 and v2:
                    sim = _cosine_vectors(v1, v2)
                    return sim, f"gemini:{settings.gemini_embedding_model_id}"
        except Exception as exc:
            logger.debug("Gemini embedding unavailable (%s); falling back to local TF-IDF.", exc)

    return _local_tfidf_cosine(query_text, hackathon_text), "local_tfidf"
