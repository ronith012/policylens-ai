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

Redis backs OTP request/verify rate limiting (`app/core/rate_limit.py`); Tesseract is the local OCR engine for scanned/photographed policies (`eng` language data only — `brew install tesseract-lang` for others). The ingestion pipeline itself runs in-process via FastAPI's `BackgroundTasks` (not a separate Celery worker — see docs/BUILD_ORDER.md Milestone 4 for why), so there's no separate worker process to start.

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

No separate worker process to start — OCR/extraction/embedding/LLM structuring run in-process via FastAPI's `BackgroundTasks` after the upload request returns (see docs/BUILD_ORDER.md Milestone 4).

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Opens at `http://localhost:3000`.

## Current status

Milestone 0 and Milestone 1 (Policy Decoder, docs/BUILD_ORDER.md numbering) are functionally complete: repo/frontend/backend scaffolds, full database schema, email-based OTP auth (dev mode by default; real delivery via Brevo's HTTP API behind `EMAIL_PROVIDER`, see docs/BUILD_ORDER.md), file upload/list/get with per-user isolation, the full ingestion pipeline (async-via-BackgroundTasks native-text extraction with a local Tesseract OCR fallback, heuristic clause/section segmentation, local offline embeddings into pgvector, an Anthropic-backed LLM structuring pass), and a Policy Decoder page (`/dashboard/policies/[id]`) showing coverage/exclusions/waiting periods/sub-limits with confidence-colored badges and expandable source-clause citations. Verified end-to-end through a live browser run and real uploads — not mocks — on native-text, scanned, and realistic multi-section test PDFs.

The accuracy audit ran against 8 real policy documents from 8 different Indian insurers (not synthetic fixtures), found and fixed a critical extraction bug plus two consistency issues, and re-verified clean — see docs/ACCURACY_AUDIT.md, docs/GROUND_TRUTH_DATASET.md, and docs/BUILD_ORDER.md.

Milestone 2 (Ask Your Policy AI) is also done: a chat endpoint hard-scoped to one policy at a time (`app/services/rag.py`), with citation rendering and a genuine "not addressed in your policy" state — verified live in-browser to correctly refuse off-topic questions and to never leak one policy's clauses into another's answer. A small eval set lives in `backend/tests/eval/`.

Milestone 3 (What-If Claim Simulator) is also done: a deterministic rules engine (`app/services/simulator.py`, zero LLM in the payout math, 16 passing unit tests) with a results page showing the estimated payable amount, a collapsible calculation trace with source citations, and the required disclaimer. Dogfooded against a real document (UIIC) — correctly zeroed a confirmed maternity exclusion, correctly computed calendar-accurate waiting-period clearance, and correctly flagged a conditional sub-limit as a warning rather than silently dropping it (a real bug dogfooding caught and fixed).

All three core MVP milestones (Policy Decoder, Ask Your Policy AI, What-If Simulator) now have a working vertical slice. What's left before a real beta: the full ground-truth precision/recall computation across all extracted facts (only a verified sample exists), dogfooding the simulator against more than one document, and the controlled beta launch itself (Phase 5 of the roadmap).

### Demo accounts

No seed users — sign in with any email via `/login`; in development the OTP code is returned directly in the API response (`debug_code`) since no email provider is configured.
