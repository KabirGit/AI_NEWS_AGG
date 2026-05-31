"""Recommendation engine (Sentence-BERT semantic ranking)."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import List

import numpy as np
from sqlalchemy import select

from news_aggregator.models.database import Article, User, get_engine, get_session_factory, session_scope
from news_aggregator.config.settings import Settings
from news_aggregator.utils.helpers import utcnow

logger = logging.getLogger(__name__)


class Recommender:
    def __init__(self, settings: Settings) -> None:
        self._engine = get_engine(settings.database_url)
        self._session_factory = get_session_factory(self._engine)
        self.settings = settings

    def get_recent_articles(self, hours: int = 168) -> List[Article]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)

        with session_scope(self._session_factory) as session:
            # Try published_at first, fall back to created_at for articles with old/missing dates
            stmt = select(Article).where(
                (Article.published_at >= cutoff) | (Article.created_at >= cutoff)
            )
            return list(session.scalars(stmt).all())

    def rank(self, user, top_k: int = 10):
        from .embeddings import embed_texts, cosine_similarity_matrix

        articles = self.get_recent_articles()
        if not articles:
            return []

        prefs = user.get_preferences()
        topics = prefs.get("topics", [])
        query_text = " ".join(topics) if topics else "general news"

        doc_texts = [
            f"{a.title} {a.content or ''}" for a in articles
        ]

        # Embed query and documents
        query_vec = embed_texts([query_text], model_name=self.settings.sbert_model)   # (1, D)
        doc_vecs  = embed_texts(doc_texts,  model_name=self.settings.sbert_model)     # (N, D)

        sim_scores = cosine_similarity_matrix(query_vec, doc_vecs)[0]                 # (N,)

        now = utcnow()
        scored = []
        for i, article in enumerate(articles):
            sim     = float(sim_scores[i])
            recency = self._recency_score(article.published_at)
            source  = self._source_weight(article.source)
            score   = (
                self.settings.weight_similarity * sim
                + self.settings.weight_recency  * recency
                + self.settings.weight_source   * source
            )
            scored.append((score, article))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [article for _, article in scored[:top_k]]

    def _recency_score(self, published_at):
        if not published_at:
            return 0.0

        # FIX: make datetime timezone-aware if naive
        if published_at.tzinfo is None:
            published_at = published_at.replace(tzinfo=timezone.utc)

        age_hours = (datetime.now(timezone.utc) - published_at).total_seconds() / 3600
        return max(0.0, 1 - age_hours / 24)

    def _source_weight(self, source):
        if not source:
            return 0.5

        preferred_sources = ["Reuters", "BBC", "NYTimes"]
        return 1.0 if source in preferred_sources else 0.6