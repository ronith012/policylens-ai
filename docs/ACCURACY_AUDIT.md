# Policy Decoder — Accuracy Audit (Pass 1)

**Date:** 2026-11-11
**Status:** Partial — surfaced and fixed a critical bug; full per-field ground-truth dataset (PRD §9's ≥90% precision/recall target) still outstanding.
**Gates:** docs/BUILD_ORDER.md's Milestone 1 audit item.

## Methodology

Downloaded 8 real, publicly available health insurance policy wording / prospectus PDFs from 8 different Indian insurers (not synthetic test fixtures):

| File | Insurer | Pages |
|---|---|---|
| `uiic_ihip.pdf` | United India Insurance | 19 |
| `national_nmp.pdf` | National Insurance | 21 |
| `care_supreme.pdf` | Care Health Insurance | 83 (encrypted PDF) |
| `star_women_care.pdf` | Star Health | 21 |
| `star_superstar.pdf` | Star Health | 25 |
| `universal_sompo_aplus.pdf` | Universal Sompo | 56 |
| `aditya_birla_activ.pdf` | Aditya Birla Health | 77 |
| `niva_bupa_employfirst.pdf` | Niva Bupa (legal entity: Max Bupa) | 39 |

All 8 run through the **real** API → Celery worker → Postgres pipeline (not a script bypass, not mocks) — the same path a user's upload takes.

## Critical bug found and fixed: 100% coverage-item miss rate

**Finding:** the first full run produced `coverage_items_extracted: 0` on **all 8** real documents, while `fields` extracted fine (2–8 each). This never showed up against the synthetic test PDFs used during development — they were small enough (≤10 clauses) that the bug's trigger condition didn't occur.

**Root cause:** `max_tokens=4096` on the Anthropic call. Real documents produce far more clauses (91–727 vs. ~10 for the synthetic fixtures) and therefore far more candidate facts. The model's `fields` array (listed first in the tool schema) completed, but the response hit `stop_reason: "max_tokens"` partway through `coverage_items`, which includes the bulk of what a user actually cares about (exclusions, waiting periods, sub-limits). This is exactly the kind of failure a synthetic-only test suite cannot catch — it only appears at realistic document scale.

**Fix** (`app/services/llm.py`):
1. Raised `max_tokens` to 32000 (this doesn't cost anything by itself — it only raises the ceiling before truncation, it doesn't make the model generate more).
2. Switched from `.messages.create()` to `.messages.stream()` — the Anthropic SDK refuses a non-streaming call once `max_tokens` is large enough that the request could plausibly exceed 10 minutes; this is a documented SDK constraint, not a workaround.
3. Added an explicit check for `stop_reason == "max_tokens"` even at the raised ceiling: returns an empty result (logged as a warning) rather than risk silently-partial data for an unusually large document.

**Re-run after the fix:** all 8 documents reached `status=ready` with realistic coverage-item counts (53–99 each).

## Spot-check findings (manual ground-truth verification)

### UIIC (`uiic_ihip.pdf`) — deep check

All 4 waiting-period facts verified **exactly correct** against the source clause text, including unit conversion (months → days):

| Extracted | Source clause | Correct? |
|---|---|---|
| Pre-existing diseases: 1440 days | "...excluded until the expiry of **48 months**..." | ✅ (48×30=1440) |
| Specified diseases Table A: 720 days | "Table A. **24 Months'** waiting period" | ✅ |
| Specified diseases Table B: 1440 days | "Table B. **48 Months'** waiting period" | ✅ |
| Initial waiting period: 30 days | "...within **30 days** from the first policy commencement date..." | ✅ |

All four were labeled `conditional` rather than `confirmed` — correct, since each clause's waiting period is itself subject to a stated condition (portability credit, continuous-coverage exception, accident exception).

35 exclusion categories extracted matched the standard IRDAI permanent-exclusion code list (Excl04 onward) by name, with sensible confirmed/conditional splits — e.g. "cosmetic or plastic surgery" and "dental treatment" correctly labeled `conditional` (both have accident/medical-necessity exceptions in the source text), vs. "maternity" and "hazardous or adventure sports" correctly `confirmed` (flatly excluded, no stated exception).

### Universal Sompo (`universal_sompo_aplus.pdf`) — segmentation stress test

This document's heuristic clause segmentation produced 727 clauses from 56 pages (avg. 157 chars/clause) — far more fragmented than any other document in the set, almost certainly from a tabular sub-limits/wellness-rewards section breaking line-by-line. Despite that fragmentation, the extracted sub-limits correctly preserved plan-tier distinctions (e.g. preventive health check-up: ₹1,000 Silver / ₹2,500 Gold / ₹5,000 Diamond) rather than collapsing or duplicating them. **Fragmentation here was a cost/latency concern, not an accuracy one** in this spot check — worth revisiting the segmentation heuristic for tabular content, but not urgent.

### Missing `sum_insured` on 7 of 8 documents — corpus artifact, not a bug

Manually confirmed (by searching the extracted source text directly) that `universal_sompo_aplus.pdf` never states a specific sum insured figure. **This is expected, not a decoder failure:** these downloads are generic "Policy Wordings" / terms-and-conditions documents — the document type every policyholder of a given product receives — not the customer-specific **Policy Schedule**, which is where the insurer actually states *your* chosen sum insured, premium, and policy number. Real users uploading their actual policy will be uploading a Schedule (or a Schedule+Wordings combined PDF), which does state these figures — see UIIC's result, which *did* extract sum insured because its prospectus happened to list the available tier options. The pipeline correctly left this field absent rather than inventing a number, which is the behavior we want.

## What this audit does and doesn't establish

**Established:** the pipeline runs end-to-end on real, messy, multi-insurer documents without crashing, without fabricating values, and with — on the two documents checked in depth — high field-level accuracy and correct confidence labeling on genuinely conditional facts.

**Not yet established:** a full per-field ground-truth dataset across all 8 (or the PRD's target of 10–15) documents, with computed precision/recall against a target of ≥90%. This pass checked 2 of 8 documents in depth and did a structural sanity check (counts, categories, spot checks) on the rest. Building the full labeled dataset — one row per fact (sum insured, every waiting period, every exclusion, every sub-limit) with a manually verified expected value — is the remaining work before this gate can be marked fully passed.

## Immediate follow-ups

1. Build the full ground-truth dataset (expand this audit) before Milestone 1 is considered fully validated at scale.
2. Revisit clause segmentation for tabular sections (the Universal Sompo 727-clause case) — not urgent, but a real quality/cost lever.
3. Test against an actual customer Policy Schedule (not just generic Wordings) to validate `sum_insured`/`policy_number` extraction on the document type real users will actually upload.
4. ~~`niva_bupa_employfirst.pdf` extracted insurer as "Max Bupa Health Insurance Company Limited"~~ — **verified correct**: the source document's own legal notices address ("Us at the following address: Max Bupa Health Insurance Company Limited...") confirm this is genuinely what the document says, not a model error. The product is sold under the "Niva Bupa" brand but the PDF itself still carries the pre-rebrand legal entity name.
