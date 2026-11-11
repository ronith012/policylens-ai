# PolicyLens AI

> Understand your insurance before you need it.

Foundation docs live in [docs/](docs/): [PRD](docs/PRD.md), [TRD](docs/TRD.md), [Database Schema](docs/DATABASE_SCHEMA.md), [Design System](docs/DESIGN_SYSTEM.md), [App Flow](docs/APP_FLOW.md), [Build Order](docs/BUILD_ORDER.md). AI coding guardrails are in [.cursorrules](.cursorrules) — read it before touching anything related to the claim simulator or AI-generated UI text.

## Repo layout

```
docs/        Foundation documentation (read first)
frontend/    Next.js + React + TypeScript + Tailwind + shadcn/ui
backend/     FastAPI + SQLAlchemy + Alembic, Python 3.11
docker-compose.yml   Optional containerized Postgres+pgvector/Redis (not required locally — see below)
```

## Local development setup

This machine runs Postgres natively via Homebrew rather than Docker (Docker Desktop isn't installed here); `docker-compose.yml` is provided for contributors/CI who do have Docker.

### Database (native Homebrew path, matches this machine's current setup)

```bash
brew install postgresql@17 pgvector redis tesseract
brew services start postgresql@17
brew services start redis
createdb policylens_dev
psql policylens_dev -c "CREATE EXTENSION IF NOT EXISTS vector;"
psql policylens_dev -c "CREATE EXTENSION IF NOT EXISTS pgcrypto;"
```

pgvector's Homebrew bottle is built against Postgres 17/18, not 16 — if you have `postgresql@16` running, stop it first (`brew services stop postgresql@16`) or the `vector` extension won't load.

Redis is the Celery broker for the ingestion pipeline (Milestone 2); Tesseract is the local OCR engine for scanned/photographed policies (`eng` language data only — `brew install tesseract-lang` for others).

### Database (Docker path, alternative)

```bash
docker compose up -d
```

### Backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # adjust DATABASE_URL if not using the default
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Health check: `curl http://localhost:8000/health`

In a second terminal, start the ingestion worker (OCR/extraction/embedding runs here, not in the API process):

```bash
cd backend && source .venv/bin/activate
celery -A app.workers.celery_app worker --loglevel=info -Q ingestion
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Opens at `http://localhost:3000`.

## Current status

Milestone 0 (Foundations) and most of Milestone 1 are done: repo, frontend/backend scaffolds, full database schema, OTP-based auth (JWT, no SMS provider wired up yet — dev mode returns the code in the API response), file upload/list/get with per-user isolation, and the first half of the ingestion pipeline — async (Celery+Redis) native-text extraction with a local Tesseract OCR fallback, heuristic clause/section segmentation, and local offline embeddings (sentence-transformers) into pgvector. Verified end-to-end through the real worker on both a native-text and a scanned-only test PDF, plus a live browser run of the OTP → dashboard flow.

**Blocked on a decision:** the pipeline intentionally stops before the LLM structuring pass (the step that would populate `policy_field`/`policy_coverage_item` with sum insured, exclusions, waiting periods, etc.) because no `LLM_PROVIDER`/`LLM_API_KEY` is configured — see `app/workers/ingestion.py`. Nothing fabricates extracted facts in the meantime; uploaded policies sit at `status=processing`. See [docs/BUILD_ORDER.md](docs/BUILD_ORDER.md) for what's next.

### Demo accounts

No seed users — sign in with any phone number via `/login`; in development the OTP code is returned directly in the API response (`debug_code`) since no SMS provider is configured.
