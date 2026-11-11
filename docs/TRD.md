# PolicyLens AI — Technical Requirements Document (TRD)

**Version:** 0.1
**Companion to:** [PRD.md](./PRD.md), [DATABASE_SCHEMA.md](./DATABASE_SCHEMA.md), [APP_FLOW.md](./APP_FLOW.md)

---

## 1. Architecture Overview

```
┌──────────────┐      ┌──────────────────┐      ┌─────────────────────┐
│  Next.js Web │ ───▶ │  FastAPI Backend  │ ───▶ │  PostgreSQL+pgvector │
│  (React)     │ ◀─── │  (Python)         │ ◀─── │                      │
└──────────────┘      └─────────┬─────────┘      └─────────────────────┘
                                 │
                 ┌───────────────┼────────────────┐
                 ▼               ▼                ▼
          ┌────────────┐  ┌────────────┐   ┌───────────────┐
          │ OCR/Parse  │  │ LLM (RAG)  │   │ Claim Simulator │
          │ Pipeline   │  │ Provider   │   │ Rules Engine    │
          └────────────┘  └────────────┘   └───────────────┘
```

- **Monolith-first**: a single FastAPI service for MVP. Split into services (ingestion worker, chat API, simulator API) only once load or team size demands it — do not pre-build microservices.
- **Async ingestion**: PDF/photo parsing is a background job (queue), not a request/response call. The upload endpoint returns immediately with a `processing` status.

## 2. Technology Stack

| Layer | Choice | Rationale |
|---|---|---|
| Frontend | Next.js (App Router) + React + TypeScript | SSR for SEO on marketing pages, SPA-like app for the dashboard |
| UI | Tailwind CSS + shadcn/ui primitives | Fast to build, consistent with Design System doc |
| Backend | Python + FastAPI | Best ecosystem for OCR/LLM/RAG tooling |
| Background jobs | Celery or RQ + Redis | Async OCR/parse/embedding pipeline |
| Database | PostgreSQL | Relational integrity for policies, users, claims |
| Vector store | pgvector (same Postgres instance) | Avoid a second datastore at MVP scale |
| Document parsing | OCR (e.g., cloud OCR API) + PDF text extraction (fallback order: native text layer → OCR) | Policies are often native-text PDFs; OCR only when scanned/photographed |
| LLM (structuring + chat) | RAG over an LLM provider (model-agnostic interface; pin version in config, not hardcoded in business logic). **Not yet configured** — Milestone 2's structuring pass is implemented up to this boundary and stops there rather than fabricating output. | Avoid vendor lock-in; wrap behind an internal `LLMClient` interface |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` (local, offline, 384-dim), via `app/services/embeddings.py` | No API key needed at MVP scale/cost; swap to a hosted embedding API behind the same interface later only if retrieval quality demands it |
| Auth | OTP-based phone/email login (no passwords) | Matches recommended stack; lower friction for first-time users |
| File storage | Object storage (S3-compatible) for original PDFs/images | Never store originals in Postgres |
| Hosting | Containerized backend + managed Postgres; frontend on a static/edge host | Standard, swappable |

## 3. Ingestion Pipeline (Policy Decoder)

1. **Upload** → file stored in object storage, `policy_document` row created with status `uploaded`.
2. **Extraction job** (background):
   a. Try native PDF text extraction.
   b. If text density below threshold (scanned/photo), run OCR.
   c. Run layout/section segmentation to find clause boundaries (page, paragraph index).
3. **Structuring job**: LLM extraction pass against a fixed JSON schema (see `policy_field` table) — every extracted field must carry a `source_ref` (document_id, page, paragraph/bbox) and a `confidence_label` (`confirmed` | `conditional` | `uncertain`).
4. **Embedding job**: chunk clause text (by paragraph/clause, not fixed token windows — must preserve clause boundaries) → embed → store in pgvector, scoped to `policy_document_id`.
5. **Status** flips to `ready`; user notified in-app.

Failure handling: if extraction confidence is low across most fields, surface a banner — "We had trouble reading parts of this document, please verify highlighted sections" — rather than silently guessing.

## 4. Ask Your Policy AI (RAG)

- Retrieval is **hard-scoped** to `WHERE policy_document_id = :this_user_policy` — never cross-policy, never general web knowledge presented as the policy's own words.
- Pipeline: query → embed → top-k retrieval from that policy's chunks → LLM answer generation constrained to "answer only from the provided clauses; if not present, say so."
- Every response includes: answer text, cited clause excerpts with `source_ref`, and a confidence label.
- Log every Q&A pair (for quality review and abuse monitoring) — see Database Schema `chat_message`.

## 5. What-If Claim Simulator — Rules Engine

Deterministic rules engine, **not** an LLM guess, for the numeric calculation. LLM may be used only to map a free-text scenario ("knee replacement") to a structured `treatment_category`, after which the engine runs pure logic:

```
exclusion_check(treatment_category, policy) → if excluded: return 0, reason
waiting_period_check(treatment_category, policy, policy_start_date) → if active: return 0, reason
sub_limit = lookup(treatment_category, policy.sub_limits)
room_rent_adjustment = proportionate_deduction(bill, policy.room_rent_limit) if applicable
payable = min(bill, sub_limit or sum_insured) 
payable = apply_room_rent_proportionate(payable, room_rent_adjustment)
payable = payable - deductible
payable = payable * (1 - co_pay_pct)
payable = min(payable, remaining_sum_insured)
```

- Every step that consumes a clause must attach that clause's `source_ref` and `confidence_label` to the result trace, surfaced in the UI.
- The engine must be independently unit-testable against a table of real policy scenarios (test fixtures live in `tests/simulator/`) — this is the highest-trust-risk component in the product and needs the heaviest test coverage.
- **`waiting_period_check` must use calendar-month arithmetic against the real `policy_start_date`** (e.g. "48 months" → add 48 calendar months to the start date, then compare to today), reading `policy_coverage_item.waiting_period_value`/`waiting_period_unit` — never the derived `waiting_period_days` field. That field exists for display/sorting only and is computed by a fixed, approximate rule (docs/DATABASE_SCHEMA.md); using it for an actual eligibility boundary could be off by several days near a cutoff, which matters when the simulator's answer is "is this claim payable yet."

## 6. Data Traceability Requirement (cross-cutting)

Any AI-generated statement shown to a user — decoder output, chat answer, simulator result — must be traceable to a specific source clause or explicitly marked as not derivable from the document. This is a hard constraint, not a nice-to-have: UI components that render AI text must receive and render `source_ref` + `confidence_label` as part of their prop contract (enforced in Design System components, not left to page-level code).

## 7. Security & Privacy

- PII/financial identifiers (Aadhaar, PAN, bank account numbers) detected in uploaded documents are masked in storage and in any LLM prompt payload sent to a third-party provider.
- Policy documents and extracted data are scoped per-user; no cross-user data sharing in MVP (comparison feature operates only on the requesting user's own uploaded policies).
- Encrypt object storage at rest; encrypt Postgres at rest (managed provider default).
- OTP auth; no password storage.
- Rate-limit chat and simulator endpoints per user to control LLM cost and abuse.

## 8. Non-Functional Requirements

| Requirement | Target |
|---|---|
| Policy decode turnaround | < 60s for a native-text PDF; < 3 min for scanned/OCR path |
| Chat response latency | < 5s p95 |
| Simulator response latency | < 2s p95 (pure rules engine, no LLM in the hot path) |
| Uptime (MVP) | Best-effort; no formal SLA pre-PMF |

## 9. Testing Strategy

- **Unit tests**: simulator rules engine (primary focus — table-driven tests against real anonymized policy scenarios).
- **Integration tests**: ingestion pipeline on a fixture set of representative Indian health policy PDFs (different insurers, scanned vs. native).
- **Eval set**: a held-out set of Q&A pairs with known-correct answers to track RAG accuracy/regression over time (do not ship a prompt change without running the eval set).
- **Manual accuracy audits**: sample decoded policies against source documents; track field-level extraction accuracy (PRD target ≥ 90%).
