"""FastAPI backend — exposes recommendation and unsubscribe endpoints."""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List

from news_aggregator.config.settings import Settings
from news_aggregator.models.database import get_engine, get_session_factory, session_scope
from news_aggregator.models.database import User, Article
from news_aggregator.recommender.engine import Recommender
from news_aggregator.summarizer.summarizer import Summarizer

app = FastAPI(title="AI News Aggregator API", version="1.0.0")
settings = Settings.load()
session_factory = get_session_factory(get_engine(settings.database_url))
recommender = Recommender(settings)
summarizer  = Summarizer()


class RecommendResponse(BaseModel):
    title: str
    link: str
    summary: str
    score_note: str = "SBERT-ranked"


@app.get("/recommend/{email}", response_model=List[RecommendResponse])
def recommend(email: str, top_k: int = 10):
    with session_scope(session_factory) as session:
        user = session.query(User).filter(User.email == email).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        articles = recommender.rank(user, top_k=top_k)
        return [
            RecommendResponse(
                title=a.title,
                link=a.link,
                summary=summarizer.summarize(a.content or a.title),
            )
            for a in articles
        ]


@app.delete("/unsubscribe/{email}", status_code=200)
def unsubscribe(email: str):
    with session_scope(session_factory) as session:
        user = session.query(User).filter(User.email == email).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        session.delete(user)
    return {"message": f"{email} unsubscribed and removed."}


@app.get("/health")
def health():
    return {"status": "ok"}
