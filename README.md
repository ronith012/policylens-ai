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

Milestone 0 and Milestone 1 (Policy Decoder, docs/BUILD_ORDER.md numbering) are functionally complete: repo/frontend/backend scaffolds, full database schema, OTP-based auth, file upload/list/get with per-user isolation, the full ingestion pipeline (async Celery+Redis native-text extraction with a local Tesseract OCR fallback, heuristic clause/section segmentation, local offline embeddings into pgvector, an Anthropic-backed LLM structuring pass), and a Policy Decoder page (`/dashboard/policies/[id]`) showing coverage/exclusions/waiting periods/sub-limits with confidence-colored badges and expandable source-clause citations. Verified end-to-end through the real worker and a live browser run — not mocks — on native-text, scanned, and realistic multi-section test PDFs.

The accuracy audit ran against 8 real policy documents from 8 different Indian insurers (not synthetic fixtures), found and fixed a critical extraction bug plus two consistency issues, and re-verified clean — see docs/ACCURACY_AUDIT.md, docs/GROUND_TRUTH_DATASET.md, and docs/BUILD_ORDER.md.

Milestone 2 (Ask Your Policy AI) is also done: a chat endpoint hard-scoped to one policy at a time (`app/services/rag.py`), with citation rendering and a genuine "not addressed in your policy" state — verified live in-browser to correctly refuse off-topic questions and to never leak one policy's clauses into another's answer. A small eval set lives in `backend/tests/eval/`.

Not yet built: the What-If Claim Simulator (Milestone 3).

### Demo accounts

No seed users — sign in with any phone number via `/login`; in development the OTP code is returned directly in the API response (`debug_code`) since no SMS provider is configured.
