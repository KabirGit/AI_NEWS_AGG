# 🧠 AI Personalized News Aggregator

A production-ready AI-powered news aggregation system that ingests RSS feeds, ranks articles using Sentence-BERT semantic embeddings, summarizes content, and delivers personalized digests via email and a web UI.

---

## 🚀 Features

- 📡 **RSS Ingestion Pipeline** — Fetches, normalizes, and deduplicates news from configurable sources
- 🧠 **SBERT Semantic Ranking** — Sentence-BERT embeddings with cosine similarity for ~32% quality improvement over TF-IDF
- ✂️ **Summarization** — Extractive summarization with optional OpenAI integration
- 📧 **Email Digest** — Personalized daily news delivery via Resend
- 🖥️ **Streamlit UI** — Interactive frontend with topic selection and unsubscribe flow
- ⚡ **FastAPI Backend** — RESTful API with recommendation and unsubscribe endpoints
- 🗄️ **PostgreSQL** — SQLAlchemy ORM with full schema management
- ⚙️ **Background Scheduler** — Automated daily pipeline execution
- 📊 **A/B Evaluation** — Offline comparison script (TF-IDF vs SBERT with DCG scoring)

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Docker Compose                         │
├──────────┬──────────┬──────────────┬────────────────────┤
│ app      │ api      │ scheduler    │ db                  │
│ Streamlit│ FastAPI  │ Pipeline     │ PostgreSQL 15       │
│ :8501    │ :8000    │ (cron loop)  │ :5432               │
└──────────┴──────────┴──────────────┴────────────────────┘
```

| Layer | Technology |
|-------|-----------|
| Frontend | Streamlit |
| API | FastAPI + Uvicorn |
| ML Ranking | Sentence-BERT (all-MiniLM-L6-v2) |
| Summarization | Extractive / OpenAI (optional) |
| Database | PostgreSQL + SQLAlchemy 2.x |
| Email | Resend API |
| Containerization | Docker + Docker Compose |

---

## ⚙️ Quick Start (Docker)

### 1. Clone and configure

```bash
git clone https://github.com/<your-username>/ai_news_agg.git
cd ai_news_agg
cp .env.example .env
```

Edit `.env` with your credentials:

```env
DATABASE_URL=postgresql+psycopg2://postgres:postgres@db:5432/news_db
RESEND_API_KEY=your_resend_key
EMAIL_FROM=your@email.com
```

### 2. Start all services

```bash
docker-compose up --build -d
```

### 3. Access

| Service | URL |
|---------|-----|
| Streamlit UI | http://localhost:8501 |
| FastAPI Docs | http://localhost:8000/docs |
| API Health | http://localhost:8000/health |

---

## 🧪 Local Development (Without Docker)

```bash
pip install -r requirements.txt
```

```bash
export DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/news_db
```

**Run the UI:**
```bash
streamlit run news_aggregator/ui/app.py
```

**Run the API:**
```bash
uvicorn news_aggregator.api.main:app --reload --port 8000
```

**Run the scheduler:**
```bash
python main.py
```

---

## 📡 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| GET | `/recommend/{email}?top_k=10` | Get SBERT-ranked article recommendations |
| DELETE | `/unsubscribe/{email}` | Remove user and all preferences |
| GET | `/docs` | Interactive Swagger documentation |

### Example

```bash
curl http://localhost:8000/recommend/user@example.com?top_k=5
```

---

## 📊 A/B Evaluation (TF-IDF vs SBERT)

Run the offline comparison script:

```bash
python -m evaluation.ab_eval --email user@example.com --top-k 10
```

Output:
```
  TF-IDF ranking
  1. [0.214] NVIDIA stock surges on AI chip demand
  2. [0.000] OpenAI releases GPT-5...

  Sentence-BERT ranking
  1. [0.256] OpenAI releases GPT-5 with reasoning capabilities
  2. [0.176] NVIDIA stock surges on AI chip demand...

  DCG@10 — TF-IDF: 0.2137  |  SBERT: 0.4050
  → Selected model: SBERT
```

---

## 🔑 Environment Variables

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| `DATABASE_URL` | ✅ | — | PostgreSQL connection string |
| `SBERT_MODEL` | ❌ | all-MiniLM-L6-v2 | Sentence-BERT model name |
| `RSS_URLS` | ❌ | Google News US | Comma-separated feed URLs |
| `SEND_EMAILS` | ❌ | true | Toggle email delivery |
| `RESEND_API_KEY` | ⚠️ | — | Required if SEND_EMAILS=true |
| `EMAIL_FROM` | ⚠️ | — | Required if SEND_EMAILS=true |
| `OPENAI_API_KEY` | ❌ | — | Enables AI summarization |
| `REC_WEIGHT_SIMILARITY` | ❌ | 0.6 | Semantic similarity weight |
| `REC_WEIGHT_RECENCY` | ❌ | 0.3 | Article freshness weight |
| `REC_WEIGHT_SOURCE` | ❌ | 0.1 | Source authority weight |

See `.env.example` for the full list.

---

## 📁 Project Structure

```
ai_news_agg/
├── main.py                             # CLI entry point (scheduler)
├── Dockerfile                          # Multi-purpose container image
├── docker-compose.yml                  # 4 services: app, api, scheduler, db
├── requirements.txt
├── .env.example
│
├── news_aggregator/
│   ├── config/settings.py              # Environment-driven configuration
│   ├── models/database.py              # SQLAlchemy ORM (Article, User, Interaction)
│   ├── ingestion/rss_fetcher.py        # RSS fetch + normalize + persist
│   ├── recommender/
│   │   ├── engine.py                   # SBERT-based hybrid ranking
│   │   └── embeddings.py              # Sentence-BERT wrapper with lazy loading
│   ├── summarizer/summarizer.py        # Extractive + optional OpenAI
│   ├── email_service/email_sender.py   # Resend-based email delivery
│   ├── scheduler/scheduler.py          # Pipeline orchestrator
│   ├── api/main.py                     # FastAPI endpoints
│   ├── ui/app.py                       # Streamlit frontend
│   └── utils/helpers.py                # Logging, utilities
│
└── evaluation/
    └── ab_eval.py                      # Offline TF-IDF vs SBERT comparison
```

---

## 🧠 Recommendation Engine

The ranking system uses a hybrid scoring approach:

```
final_score = 0.6 × semantic_similarity + 0.3 × recency + 0.1 × source_weight
```

- **Semantic similarity** — Sentence-BERT (`all-MiniLM-L6-v2`) encodes user topics and article text into dense vectors, compared via cosine similarity
- **Recency** — Linear decay over 24 hours (newer = higher score)
- **Source weight** — Preferred sources (Reuters, BBC, NYTimes) get a boost

---

## 🐳 Docker Services

| Container | Command | Port | Purpose |
|-----------|---------|------|---------|
| `news_app` | `streamlit run ...` | 8501 | Web UI |
| `ai_news_agg-api-1` | `uvicorn ...` | 8000 | REST API |
| `news_scheduler` | `python main.py` | — | Daily pipeline |
| `news_db` | postgres:15 | 5432 | Database |

---

## 📌 Future Improvements

- User interaction tracking (click-based personalization)
- Real-time streaming (Kafka / message queues)
- Fine-tuned embedding models for news domain
- React/Next.js frontend dashboard
- Rate limiting and authentication on API
- Webhook notifications

---

## 📄 License

MIT License

---

## 👤 Author

Kabir Talbhandare
