"""Sentence-BERT embedding layer with lazy model loading and in-process cache."""
from __future__ import annotations
from functools import lru_cache
from typing import List
import numpy as np
from sentence_transformers import SentenceTransformer

_model: SentenceTransformer | None = None


def get_model(model_name: str = "all-MiniLM-L6-v2") -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(model_name)
    return _model


def embed_texts(texts: List[str], model_name: str = "all-MiniLM-L6-v2") -> np.ndarray:
    """Return L2-normalised embeddings for a list of texts."""
    model = get_model(model_name)
    embeddings = model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
    return embeddings


def cosine_similarity_matrix(query_vecs: np.ndarray, doc_vecs: np.ndarray) -> np.ndarray:
    """Dot product of L2-normalised vectors = cosine similarity."""
    return query_vecs @ doc_vecs.T
