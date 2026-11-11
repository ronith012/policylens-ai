# PolicyLens AI — Database Schema

**Engine:** PostgreSQL + pgvector extension
**Companion to:** [TRD.md](./TRD.md)

Conventions: all tables have `id UUID PRIMARY KEY DEFAULT gen_random_uuid()`, `created_at TIMESTAMPTZ DEFAULT now()`, `updated_at TIMESTAMPTZ DEFAULT now()` unless noted. Soft-delete via `deleted_at TIMESTAMPTZ NULL` on user-owned tables (no hard deletes of records a user may want to recover; see AGENTS.md "trash > rm" principle applied to product data too).

**Terminology note:** TRD.md, APP_FLOW.md, and .cursorrules refer to a `source_ref` on any AI-derived fact. That is the logical/API-level concept, not a literal column — at the schema level it is always the composite of the row's own `policy_document_id` FK + `source_page` + `source_clause_excerpt` (and `confidence_label` alongside it). When building the API layer, serialize these three fields together under a `source_ref` key in response payloads so the frontend's `ClauseCitation` component has one consistent prop shape regardless of which table the fact came from.

## Core tables

### `users`
| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| phone_number | TEXT UNIQUE | OTP auth identity |
| email | TEXT UNIQUE NULL | optional |
| full_name | TEXT NULL | |
| preferred_language | TEXT DEFAULT 'en' | 'en', 'te', 'hi', ... |
| subscription_tier | TEXT DEFAULT 'free' | 'free' \| 'premium' (post-MVP) |
| created_at, updated_at, deleted_at | | |

### `policy_document`
| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| user_id | UUID FK → users | |
| original_file_url | TEXT | object storage path, not public |
| file_type | TEXT | 'pdf' \| 'image' |
| insurer_name | TEXT NULL | extracted |
| plan_name | TEXT NULL | extracted |
| policy_number | TEXT NULL | extracted, masked in logs |
| policy_type | TEXT | 'health' (only value at MVP) |
| policy_start_date | DATE NULL | |
| policy_end_date | DATE NULL | |
| status | TEXT | 'uploaded' \| 'processing' \| 'ready' \| 'failed' |
| extraction_confidence_overall | NUMERIC NULL | 0–1, aggregate signal for the "we had trouble reading this" banner |
| created_at, updated_at, deleted_at | | |

### `policy_field`
Structured, clause-traceable extracted facts (sum insured, deductible, co-pay, room rent limit, renewal terms, etc.) — one row per discrete fact, not a single JSON blob, so each fact can carry its own source and confidence.

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| policy_document_id | UUID FK → policy_document | |
| field_key | TEXT | e.g. 'sum_insured', 'deductible', 'co_pay_pct', 'room_rent_limit', 'premium_amount', 'free_look_period_days' |
| field_value | TEXT | raw value as string; app layer parses by `field_key`'s expected type |
| confidence_label | TEXT | 'confirmed' \| 'conditional' \| 'uncertain' |
| source_page | INT NULL | |
| source_clause_excerpt | TEXT NULL | the exact clause text this fact came from |
| created_at | | |

### `policy_coverage_item`
Covered treatments/conditions, exclusions, and waiting periods — one row per item.

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| policy_document_id | UUID FK → policy_document | |
| item_type | TEXT | 'covered' \| 'excluded' \| 'waiting_period' \| 'sub_limit' \| 'claim_condition' |
| category | TEXT | normalized treatment/condition category (controlled vocabulary — see `treatment_category` below). For 'claim_condition', a short label like "cashless claim intimation" rather than a treatment name. |
| description | TEXT | plain-English description |
| waiting_period_value | INT NULL | only for item_type='waiting_period'. The number **exactly as the source clause states it** — e.g. 24, not a day count. Extracted by the LLM; never converted by it (see docs/GROUND_TRUTH_DATASET.md for why). |
| waiting_period_unit | TEXT NULL | 'days' \| 'months' \| 'years' — the unit `waiting_period_value` is in, also taken verbatim from the clause. |
| waiting_period_days | INT NULL | **Derived**, not extracted: computed from `waiting_period_value`/`waiting_period_unit` by `app/services/unit_conversion.py`'s single documented rule (1 month = 30 days; 1 year = 12 months = 360 days — years convert through months, not independently, so "36 months" and "3 years" always land on the identical day count). A display/sort convenience only — a real claim-eligibility check (Milestone 3's simulator) must use calendar-month arithmetic against the policy's actual start date, not this field. |
| sub_limit_amount | NUMERIC NULL | only for item_type='sub_limit' |
| confidence_label | TEXT | 'confirmed' \| 'conditional' \| 'uncertain' |
| source_page | INT NULL | |
| source_clause_excerpt | TEXT NULL | |
| created_at | | |

### `treatment_category`
Controlled vocabulary so simulator and extraction use consistent keys (e.g. 'cardiac_surgery', 'knee_replacement', 'maternity', 'cataract').

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| key | TEXT UNIQUE | machine key |
| display_name | TEXT | shown in UI |
| display_name_i18n | JSONB | `{ "te": "...", "hi": "..." }` |

### `policy_clause_embedding`
Vector store for RAG, scoped per policy document.

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| policy_document_id | UUID FK → policy_document | indexed — all retrieval filters on this |
| chunk_text | TEXT | clause-bounded chunk |
| source_page | INT NULL | |
| embedding | VECTOR(1536) | dimension matches chosen embedding model; config, not hardcoded in schema docs beyond a placeholder |
| created_at | | |

Index: `CREATE INDEX ON policy_clause_embedding USING hnsw (embedding vector_cosine_ops);` plus a standard btree index on `policy_document_id`.

### `chat_session`
| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| user_id | UUID FK → users | |
| policy_document_id | UUID FK → policy_document | the single policy this chat is scoped to |
| created_at, updated_at | | |

### `chat_message`
| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| chat_session_id | UUID FK → chat_session | |
| role | TEXT | 'user' \| 'assistant' |
| content | TEXT | |
| cited_clause_ids | UUID[] NULL | references into `policy_clause_embedding` or `policy_field`/`policy_coverage_item` used to answer |
| confidence_label | TEXT NULL | only on assistant messages |
| created_at | | |

### `claim_simulation`
| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| user_id | UUID FK → users | |
| policy_document_id | UUID FK → policy_document | |
| treatment_category_id | UUID FK → treatment_category | |
| estimated_bill_amount | NUMERIC | user input |
| room_type | TEXT NULL | user input, optional |
| estimated_payable_amount | NUMERIC | engine output |
| estimated_out_of_pocket | NUMERIC | engine output |
| calculation_trace | JSONB | ordered list of {step, clause_ref, confidence_label, value_applied} — powers the "why this number" UI |
| created_at | | |

### `policy_comparison`
| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| user_id | UUID FK → users | |
| policy_document_ids | UUID[] | the 2–4 policies compared |
| gap_findings | JSONB | structured list of flagged gaps/overlaps |
| created_at | | |

## Relationships summary

```
users 1──* policy_document 1──* policy_field
                            1──* policy_coverage_item
                            1──* policy_clause_embedding
                            1──* claim_simulation
users 1──* chat_session 1──* chat_message
users 1──* policy_comparison (many-to-many via policy_document_ids array)
```

## Notes

- No `payment` / `transaction` tables at MVP — the product does not move money or process insurance payments. If a premium subscription billing table is added post-MVP, it is a separate concern integrated via a payment provider, not modeled here.
- `policy_field` and `policy_coverage_item` are deliberately denormalized-per-fact (not one JSON blob per policy) specifically to satisfy the TRD's traceability requirement — every fact needs its own source and confidence independent of its siblings.
