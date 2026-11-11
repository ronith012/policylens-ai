# PolicyLens AI — Build Order / Roadmap

**Companion to:** [PRD.md](./PRD.md), [TRD.md](./TRD.md)

Principle: build the trust/traceability infrastructure before any feature that depends on it. The `ClauseCitation` contract and the `policy_field` / `policy_coverage_item` data model are foundational — nothing else works correctly without them, so they come first even though they're not a "visible feature."

## Milestone 0 — Foundations (Week 1–2)
- [x] Repo scaffold: Next.js frontend, FastAPI backend, Postgres+pgvector. (Object storage is a local-filesystem stand-in for now — see `backend/app/services/storage.py` — swap for S3 when `OBJECT_STORAGE_BUCKET` is set; not yet needed at MVP scale.)
- [x] Auth: OTP login (phone number), JWT session issuance. (No real SMS provider wired up yet — dev mode returns the code directly in the API response; must be replaced before any non-local deployment.)
- [x] Database migrations for `users`, `policy_document`, `policy_field`, `policy_coverage_item`, `treatment_category`, plus the rest of the schema and `otp_challenge`. Seeding the `treatment_category` controlled vocabulary is still pending (needed for Milestone 5, not blocking Milestone 1).
- [x] `.cursorrules` / AI guardrails in place before any feature code was written.

## Milestone 1 — Policy Decoder (Week 3–5)
- [x] File upload endpoint → local storage → `policy_document` row (`status=uploaded`). List/get endpoints done; ownership enforced (verified: cross-user isolation, unauthenticated-request rejection, wrong-file-type rejection).
- [x] Background job (Celery+Redis): native text extraction → OCR fallback (local Tesseract) → clause/section segmentation. Verified end-to-end on both a native-text and a scanned-only test PDF, through the real async worker, not a mock.
- [x] Clause embedding → pgvector, via a local offline model (`all-MiniLM-L6-v2`, no API key needed) — see docs/TRD.md stack table.
- [x] LLM structuring pass against a forced-tool JSON schema (Anthropic, `claude-sonnet-5-5`) → populates `policy_field` and `policy_coverage_item`. Every row's source is resolved from our own clause data (page + exact excerpt), never from the model's own text, and `confidence_label` is validated against the closed enum — see `app/services/llm.py`. Verified on a realistic multi-section test policy: correctly extracted sum insured/deductible/co-pay/room-rent, and correctly distinguished `confirmed` vs. `conditional` facts (e.g. the 61+-age co-pay and the accident-exception exclusion were both labeled conditional, not confirmed).
- [x] Frontend: upload flow, processing state, Policy Decoder page using `ClauseCitation` and `CoverageStatusBadge` components. New `GET /policies/{id}/decoded` endpoint exposes `policy_field`/`policy_coverage_item` (as `fields`/`coverage_items`); clicking a "Ready" policy on the dashboard opens it. The structuring pass now also populates `policy_document.insurer_name`/`plan_name`/`policy_number` directly (no confidence_label on these three — they're document identity/metadata, not coverage/financial facts, matching the schema's original design). Verified live in-browser against real extracted data: correct confidence-colored badges, correct "Excluded (conditional)" vs. plain "Excluded" distinction, source-clause expand/collapse working.
- [x] **Accuracy audit — conditionally passed, both follow-ups fixed.** Two passes against 8 real policy documents (8 different insurers, publicly downloaded) — see [docs/ACCURACY_AUDIT.md](./ACCURACY_AUDIT.md) (Pass 1: found and fixed a critical `max_tokens` truncation bug) and [docs/GROUND_TRUTH_DATASET.md](./GROUND_TRUTH_DATASET.md) (Pass 2: source-verified ~30 facts across all 9 PRD categories and all 8 documents — zero factual errors, zero fabrications found). Both follow-ups Pass 2 identified are now fixed: (1) month→day waiting-period conversion is standardized (`app/services/unit_conversion.py`, unit-tested) — the LLM extracts the raw value+unit only, never converts; (2) `claim_condition` added as a `policy_coverage_item.item_type`, re-verified extracting real claims-procedure facts (e.g. National Insurance's 72-hour cashless notification window, confirmed against source text). Re-verification initially ran out of API credit balance after 6 of 8 documents (the other 2 correctly stayed at `processing` rather than showing stale/fake `ready` data — the designed failure behavior, not a bug); all 8 completed successfully once credits were topped up and they were re-queued. Remaining, non-blocking: a computed precision/recall percentage against the full ~700 facts extracted (only a verified sample exists, not a census), and testing against a real customer Policy Schedule rather than only generic Policy Wordings documents.

## Milestone 2 — Ask Your Policy AI (Week 5–7)
- [x] Embedding job: chunk clauses → pgvector, scoped per `policy_document_id`. (Done as part of Milestone 1's ingestion pipeline.)
- [x] RAG retrieval + generation endpoint, hard-scoped to one policy. `app/services/rag.py` queries `policy_clause_embedding` with a `WHERE policy_document_id = :this_policy` that nothing downstream can widen. Verified live: a cross-user request for someone else's policy 404s before retrieval ever runs, and two policies with similar-sounding clauses (UIIC vs. Universal Sompo, both asked about PED waiting periods) returned citations from only their own document — zero cross-policy leakage observed.
- [x] Chat UI (`AskYourPolicyChat`), citation rendering, "not addressed" empty state. Live in-browser: a genuinely unrelated question ("What is the capital of France?") correctly produced zero citations, `uncertain` confidence, and a plain refusal naming what the retrieved clauses actually covered — never an answer from general knowledge.
- [x] Build the eval set (TRD §9) from real user questions gathered during internal testing — `backend/tests/eval/` (4 cases; run manually with `python tests/eval/run_policy_qa_eval.py`, not CI/pytest, since it calls the real LLM). One case tracks a known retrieval-recall limitation (top-k=8 missed a document's specific clause once) where the model's honest "can't fully answer" response is itself the correct, passing behavior — not something to silently fix by loosening the test.

## Milestone 3 — What-If Claim Simulator (Week 7–10)
- [x] Rules engine implementation (pure functions, no LLM in the hot path) per TRD §5 — `app/services/simulator.py`. The one LLM touchpoint (mapping free text like "knee surgery" to a category) lives entirely outside the engine and never influences the payout math.
- [x] Table-driven unit tests against real policy scenarios — 16 tests covering confirmed vs. conditional exclusions (a conditional exclusion can never be auto-resolved either way — the engine can't evaluate a natural-language condition like "unless necessitated by an accident"), calendar-month waiting-period arithmetic against the real policy start date (not the approximate `waiting_period_days` field), sub-limit capping, room-rent proportionate deduction, deductible/co-pay ordering, and a regression guard proving "36 months" and "3 years" land on the identical result.
- [x] Simulator UI: `SimulatorResultPanel` (large payable amount, collapsible "Why this number" trace with per-step source citations and confidence badges, persistent disclaimer, a distinct unresolved-warning banner) and the scenario-input page, linked from the Policy Decoder.
- [x] `claim_simulation` persistence + history view (`GET /policies/{id}/simulate` lists past scenarios on the same page).
- [x] Added `treatment_category_id` to `policy_coverage_item` (nullable) and seeded 18 real, evidence-based categories from the ground-truth corpus so the simulator can look up a policy's own exclusions/waiting-periods/sub-limits without string-matching inconsistent clause wording across insurers.
- [x] Internal dogfooding against a real document (UIIC, re-extracted to backfill category tagging): a confirmed maternity exclusion correctly zeroes the payout; a cataract claim on an old-enough policy correctly clears its waiting period with the calendar-accurate date shown; a cataract claim on a recent policy correctly flags the waiting period as still possibly active (conditional, since it only applies to certain plan tiers). Dogfooding caught and fixed a real gap: conditional sub-limits were being silently dropped instead of surfaced as a warning — see the simulator's own git history for the fix and regression test.
- [~] Expanded dogfooding to all 8 documents — see [docs/SIMULATOR_DOGFOODING.md](./SIMULATOR_DOGFOODING.md). Category tagging backfilled and spot-checked across all 8 insurers (20–35% of relevant items tagged, as expected — the 18 seeded categories target common claim scenarios, not every exclusion line item). Real scenarios run against 6 of 8 documents, including the first test of a category with multiple simultaneous waiting-period and sub-limit facts (Star SuperStar's maternity cover), which resolved correctly without conflation. **Still open:** no one has yet run their *own* real policy (outside this project's 8-document test corpus) through the simulator end-to-end — the PRD's literal dogfooding ask — and Universal Sompo's/Aditya Birla's exact waiting-period figures weren't independently re-derived from source text the way the other documents' were.

## Milestone 4 — Validation Launch (Week 10–12)
- [ ] Ship to the 50–100 policyholder validation cohort (PRD §9).
- [ ] Instrumentation: track upload→decode success rate, chat sessions/user, simulator usage rate, extraction accuracy spot-checks.
- [ ] Collect structured feedback (in-app prompt after simulator use: "did this match what you expected?").

## Milestone 5 — Comparison + Claim Readiness (post-validation, if signal is positive)
- [ ] Multi-policy comparison table + gap analysis.
- [ ] Claim Readiness Assistant (checklists, deadlines, rejection-reason guidance).
- [ ] Regional language output (Telugu, Hindi) for decoder and chat.

## Explicitly deferred (do not build until there's a reason to)
- Broker/corporate SaaS tiers, insurer white-label.
- Motor/life/other insurance lines.
- Native mobile apps.
- Payment/subscription billing infrastructure.
- Renewal alerts, family policy grouping.

## Gate criteria between milestones
Do not start Milestone N+1 until Milestone N's core trust property holds: decoder accuracy ≥ 90% on the audit sample before shipping chat; chat eval set passing before expanding chat usage; simulator unit tests green and dogfooded against real policies before any external user touches it. Speed is not worth shipping a wrong number in the one feature (the simulator) that most resembles financial advice.
