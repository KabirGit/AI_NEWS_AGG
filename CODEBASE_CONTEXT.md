# AI News Aggregator — Full Codebase Context

> This document provides a complete architectural and implementation summary for an AI coding agent to understand the entire project without reading every file.

---

## 1. Project Overview

**What it does:** An AI-powered news aggregation system that ingests RSS feeds, ranks articles using TF-IDF similarity against user preferences, optionally summarizes them, and delivers personalized email digests.

**Runtime modes:**
- **Streamlit UI** (`news_aggregator/ui/app.py`) — interactive web app on port 8501
- **Scheduler/Worker** (`main.py` → `scheduler.scheduler.run_daily_pipeline()`) — batch pipeline that runs every 24 hours

**Tech stack:**
- Python 3.11
- SQLAlchemy 2.x ORM (PostgreSQL via psycopg2)
- feedparser (RSS ingestion)
- scikit-learn (TF-IDF vectorization + cosine similarity)
- Streamlit (UI)
- Resend (transactional email)
- OpenAI SDK (optional summarization)
- Docker + Docker Compose (containerization)

---

## 2. Directory Structure

```
ai_news_agg/
├── main.py                          # CLI entry point → runs daily pipeline
├── Dockerfile                       # Python 3.11-slim, exposes 8501
├── docker-compose.yml               # 3 services: app, scheduler, db
├── requirements.txt                 # All Python dependencies
├── .env.example                     # All env vars documented
├── news.db                          # Local SQLite fallback (dev only)
│
└── news_aggregator/                 # Main package
    ├── __init__.py                  # Package docstring only
    ├── config/
    │   ├── __init__.py
    │   └── settings.py              # Dataclass-based env config loader
    ├── models/
    │   ├── __init__.py
    │   └── database.py              # ORM models + session management
    ├── utils/
    │   ├── __init__.py
    │   └── helpers.py               # Logging setup, utcnow(), smtp check
    ├── ingestion/
    │   ├── __init__.py
    │   └── rss_fetcher.py           # RSS fetch + normalize + persist
    ├── recommender/
    │   ├── __init__.py
    │   └── engine.py                # TF-IDF ranking engine
    ├── summarizer/
    │   ├── __init__.py
    │   └── summarizer.py            # Extractive + optional OpenAI
    ├── email_service/
    │   ├── __init__.py
    │   └── email_sender.py          # Resend-based email delivery
    ├── scheduler/
    │   ├── __init__.py
    │   └── scheduler.py             # Pipeline orchestrator
    └── ui/
        ├── __init__.py
        └── app.py                   # Streamlit frontend
```

---

## 3. Dependency Graph (Module Imports)

```
config.settings          ← foundation, no internal deps
    ↑
models.database          ← depends on config
    ↑
┌───┼───────────────────────────────────┐
│   │                                   │
utils.helpers    ingestion.rss_fetcher   recommender.engine
(config)         (config, models)        (config, models)
│
│   summarizer.summarizer  ← NO internal deps (standalone)
│
│   email_service.email_sender ← depends on models (Article, User types)
│
└──→ scheduler.scheduler ← ORCHESTRATOR: imports config, models,
                            ingestion, recommender, summarizer, email_service

ui.app ← imports config, models, recommender, summarizer
```

**Import direction rule:** arrows point from consumer → dependency. No circular imports exist.

---

## 4. Database Schema (SQLAlchemy ORM)

### Article
| Column       | Type              | Constraints                    |
|-------------|-------------------|--------------------------------|
| id          | Integer (PK)      | autoincrement                  |
| title       | String(500)       | NOT NULL                       |
| content     | Text              | nullable                       |
| published_at| DateTime(tz)      | nullable, indexed              |
| source      | String(200)       | nullable, indexed              |
| link        | String(2048)      | unique, indexed (dedup key)    |
| summary     | Text              | nullable                       |
| created_at  | DateTime(tz)      | server_default=now(), indexed  |

### User
| Column      | Type              | Constraints                    |
|------------|-------------------|--------------------------------|
| id         | Integer (PK)      | autoincrement                  |
| email      | String(320)       | unique, NOT NULL, indexed      |
| preferences| Text              | JSON string, default="{}"      |
| created_at | DateTime(tz)      | server_default=now(), indexed  |

**Preferences format:** `{"topics": ["ai", "technology", "finance"]}`

### Interaction
| Column     | Type              | Constraints                    |
|-----------|-------------------|--------------------------------|
| id        | Integer (PK)      | autoincrement                  |
| user_id   | FK → users.id     | CASCADE delete, indexed        |
| article_id| FK → articles.id  | CASCADE delete, indexed        |
| timestamp | DateTime(tz)      | server_default=now(), indexed  |

**Unique constraint:** `(user_id, article_id)` — one interaction per user-article pair.

---

## 5. Module Details

### 5.1 config/settings.py

- `Settings` is a frozen dataclass loaded from environment variables via `Settings.load()`
- Uses `python-dotenv` to load `.env` at import time
- Helper functions: `_get_env()`, `_get_env_int()`, `_get_env_float()`, `_get_env_bool()`, `_get_env_csv()`, `_get_env_json()`, `_require_env()`
- `DATABASE_URL` is **required** (raises RuntimeError if missing)
- Default RSS feed: Google News US

**Key settings fields:**
```python
app_env, log_level, database_url, rss_urls,
weight_similarity (0.6), weight_recency (0.3), weight_source (0.1),
smtp_host/port/user/password/use_tls, email_from, email_reply_to,
openai_api_key, openai_model, openai_base_url, dry_run_email
```

### 5.2 models/database.py

- Declarative Base with 3 models: `Article`, `User`, `Interaction`
- Session management: `get_engine()`, `get_session_factory()`, `session_scope()` (context manager with commit/rollback)
- `init_db(settings)` → creates all tables via `Base.metadata.create_all()`
- `User.get_preferences()` / `User.set_preferences()` — JSON serialization helpers

### 5.3 ingestion/rss_fetcher.py

- `RSSFetcher` — fetches RSS URLs, normalizes entries into `NormalizedArticle` dataclass
- `RSSIngestor` — persists to DB, deduplicates by `link` column
- `fetch_and_ingest(settings)` — convenience function combining both (returns count of new articles)
- Retry logic: 3 attempts with exponential backoff (1s, 2s, 4s)
- HTML stripping from summaries via regex
- Date parsing via `python-dateutil` with UTC normalization

### 5.4 recommender/engine.py

- `Recommender(settings)` — creates its own DB engine/session
- `get_recent_articles(hours=24)` — fetches articles from last 24h
- `rank(user, top_k=10)` — hybrid scoring:
  - 60% TF-IDF cosine similarity (article text vs user topic preferences)
  - 30% recency score (linear decay over 24h)
  - 10% source weight (placeholder, returns 0.5 for all)
- Falls back to `"general news"` if user has no topic preferences

### 5.5 summarizer/summarizer.py

- `Summarizer(use_openai=False)` — two modes:
  - **Extractive** (default): takes first N sentences (split on `. `)
  - **OpenAI** (if `OPENAI_API_KEY` set and `use_openai=True`): calls `gpt-4.1-mini`
- `clean_html()` strips HTML tags
- Returns `"No summary available."` for empty input

### 5.6 email_service/email_sender.py

- Uses `resend` library (not SMTP)
- Requires `RESEND_API_KEY` and `EMAIL_FROM` env vars
- `send_digest(user, articles)` — formats HTML email, sends with 3 retries
- HTML template: `<h2>` header + `<ul>` of article links with summaries

### 5.7 scheduler/scheduler.py

- `run_daily_pipeline()` — the main orchestration function:
  1. Load settings
  2. `fetch_and_ingest(settings)` — pull new articles
  3. For each user in DB:
     - `recommender.rank(user)` — get top articles
     - `summarizer.summarize()` — summarize each article
     - `email_sender.send_digest()` — send email (if `SEND_EMAILS=true`)
- When run as `__main__`, loops forever with 24h sleep
- Controlled by `SEND_EMAILS` env var toggle

### 5.8 ui/app.py

- Streamlit app with sidebar for user preferences
- User flow:
  1. Enter email + select topics → save preferences to DB
  2. Click "Generate Today's News" → rank + summarize → display cards
- Uses `@st.cache_resource` for DB session factory
- Imports recommender and summarizer directly

### 5.9 utils/helpers.py

- `utcnow()` — timezone-aware UTC datetime
- `setup_logging(settings)` — configures root logger with format string, avoids duplicate handlers
- `is_smtp_configured(settings)` — checks if SMTP settings are complete

---

## 6. Docker Architecture

```yaml
services:
  app:        # Streamlit UI on port 8501
  scheduler:  # python main.py (daily pipeline loop)
  db:         # postgres:15 with healthcheck
```

- Both `app` and `scheduler` use the same Dockerfile (different CMD)
- `db` has a healthcheck; other services use `depends_on: condition: service_healthy`
- Named volume `postgres_data` for persistence

---

## 7. Data Flow (Pipeline Execution)

```
RSS Feeds → [rss_fetcher] → articles table
                                    ↓
users table → [recommender.rank()] → ranked articles
                                    ↓
              [summarizer.summarize()] → summarized articles
                                    ↓
              [email_sender.send_digest()] → user inbox
```

---

## 8. Environment Variables (Complete)

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| DATABASE_URL | ✅ | — | PostgreSQL connection string |
| APP_ENV | ❌ | local | Environment name |
| LOG_LEVEL | ❌ | INFO | Logging verbosity |
| RSS_URLS | ❌ | Google News US | Comma-separated feed URLs |
| REC_WEIGHT_SIMILARITY | ❌ | 0.6 | Recommender: topic relevance weight |
| REC_WEIGHT_RECENCY | ❌ | 0.3 | Recommender: freshness weight |
| REC_WEIGHT_SOURCE | ❌ | 0.1 | Recommender: source authority weight |
| SEND_EMAILS | ❌ | true | Toggle email delivery in scheduler |
| RESEND_API_KEY | ⚠️ | — | Required if SEND_EMAILS=true |
| EMAIL_FROM | ⚠️ | — | Required if SEND_EMAILS=true |
| OPENAI_API_KEY | ❌ | — | Enables AI summarization |
| OPENAI_MODEL | ❌ | gpt-4o-mini | Model for summarization |
| DRY_RUN_EMAIL | ❌ | false | Skip actual email send |

---

## 9. Key Design Patterns

1. **Environment-driven config** — All behavior controlled via env vars, no hardcoded values
2. **Session scope context manager** — Automatic commit/rollback/close for all DB operations
3. **Deduplication by link** — Idempotent ingestion (safe to re-run)
4. **Retry with backoff** — RSS fetching and email sending both retry 3x
5. **Separation of concerns** — Each module has a single responsibility
6. **Two entry points, shared core** — UI and scheduler reuse the same modules
7. **Frozen dataclass settings** — Immutable config prevents accidental mutation
8. **Hybrid scoring** — Combines content similarity, recency, and source quality

---

## 10. Known Limitations & TODOs

- `Interaction` model exists but is **never written to** — click tracking not implemented
- `_source_weight()` in recommender always returns 0.5 (placeholder)
- Scheduler uses `time.sleep(86400)` — no cron, no graceful shutdown
- No authentication on the Streamlit UI
- No pagination for articles in UI or email
- `news.db` SQLite file exists but production uses PostgreSQL
- No test suite exists
- `ui/app.py` uses `sys.path.append` hack for imports

---

## 11. External Dependencies

| Package | Version | Used By | Purpose |
|---------|---------|---------|---------|
| SQLAlchemy | ≥2.0 | models, ingestion, recommender, scheduler | ORM + DB sessions |
| feedparser | ≥6.0 | ingestion | RSS/Atom feed parsing |
| scikit-learn | ≥1.4 | recommender | TF-IDF + cosine similarity |
| numpy | ≥1.26 | recommender | Array operations for scoring |
| python-dateutil | ≥2.9 | ingestion | Flexible date parsing |
| python-dotenv | ≥1.0 | config | Load .env files |
| streamlit | ≥1.33 | ui | Web UI framework |
| openai | ≥1.0 | summarizer | Optional LLM summarization |
| psycopg2-binary | — | models | PostgreSQL driver |
| resend | — | email_service | Transactional email API |
