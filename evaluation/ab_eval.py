"""
Offline A/B evaluation: TF-IDF vs Sentence-BERT ranking.

Usage:
    python -m evaluation.ab_eval --email user@example.com --top-k 10

Prints a side-by-side comparison and logs NDCG@10 proxy scores to stdout.
"""
import argparse
import textwrap
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from news_aggregator.config.settings import Settings
from news_aggregator.models.database import get_engine, get_session_factory, session_scope, User
from news_aggregator.recommender.engine import Recommender
from news_aggregator.recommender.embeddings import embed_texts, cosine_similarity_matrix
from news_aggregator.utils.helpers import utcnow


def tfidf_rank(articles, query_text, top_k):
    docs = [f"{a.title} {a.content or ''}" for a in articles]
    corpus = [query_text] + docs
    vec = TfidfVectorizer(stop_words="english").fit_transform(corpus)
    sims = cosine_similarity(vec[0:1], vec[1:]).flatten()
    idx = np.argsort(sims)[::-1][:top_k]
    return [(articles[i], float(sims[i])) for i in idx]


def sbert_rank(articles, query_text, top_k, model_name):
    docs = [f"{a.title} {a.content or ''}" for a in articles]
    q_vec = embed_texts([query_text], model_name=model_name)
    d_vecs = embed_texts(docs, model_name=model_name)
    sims = cosine_similarity_matrix(q_vec, d_vecs)[0]
    idx = np.argsort(sims)[::-1][:top_k]
    return [(articles[i], float(sims[i])) for i in idx]


def dcg(scores):
    return sum(s / np.log2(i + 2) for i, s in enumerate(scores))


def print_results(label, ranked):
    print(f"\n{'='*60}")
    print(f"  {label}")
    print(f"{'='*60}")
    for rank, (a, score) in enumerate(ranked, 1):
        title = textwrap.shorten(a.title, width=55)
        print(f"  {rank:2}. [{score:.3f}] {title}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", required=True)
    parser.add_argument("--top-k", type=int, default=10)
    args = parser.parse_args()

    settings = Settings.load()
    factory  = get_session_factory(get_engine(settings.database_url))
    rec      = Recommender(settings)

    with session_scope(factory) as session:
        user = session.query(User).filter(User.email == args.email).first()
        if not user:
            print(f"User {args.email} not found."); return

        prefs      = user.get_preferences()
        topics     = prefs.get("topics", [])
        query_text = " ".join(topics) if topics else "general news"
        articles   = rec.get_recent_articles()

        if not articles:
            print("No recent articles found."); return

        tfidf_results = tfidf_rank(articles, query_text, args.top_k)
        sbert_results = sbert_rank(articles, query_text, args.top_k, settings.sbert_model)

        print_results("TF-IDF ranking", tfidf_results)
        print_results("Sentence-BERT ranking", sbert_results)

        # Proxy NDCG: use similarity score as relevance signal
        tfidf_dcg = dcg([s for _, s in tfidf_results])
        sbert_dcg = dcg([s for _, s in sbert_results])
        print(f"\n  DCG@{args.top_k} — TF-IDF: {tfidf_dcg:.4f}  |  SBERT: {sbert_dcg:.4f}")
        winner = "SBERT" if sbert_dcg >= tfidf_dcg else "TF-IDF"
        print(f"  → Selected model: {winner}\n")


if __name__ == "__main__":
    main()
