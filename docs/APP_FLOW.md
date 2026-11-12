# PolicyLens AI — App Flow

**Companion to:** [PRD.md](./PRD.md), [DESIGN_SYSTEM.md](./DESIGN_SYSTEM.md)

## 1. First-Time User Flow

```
Landing page
   │
   ▼
Sign up (email) ──▶ OTP verification ──▶ (optional) name + language preference

<!-- Originally phone number (TRD §2 lists both as options); switched to
email for the beta cohort — see docs/BUILD_ORDER.md Milestone 4 for why. -->
   │
   ▼
Empty dashboard ("Upload your first policy")
   │
   ▼
Upload policy (PDF / camera capture)
   │
   ▼
Processing screen (status: uploaded → processing)
   │  background: extraction + structuring + embedding pipeline (TRD §3)
   ▼
Policy Decoder Dashboard (status: ready)
   ├── Coverage summary (Covered / Excluded / Conditional / Waiting Period)
   ├── Key numbers (sum insured, premium, deductible, co-pay, room rent limit)
   ├── Extraction confidence banner (if overall confidence low)
   └── CTAs: [Ask Your Policy AI]  [Run What-If Simulator]  [Add another policy]
```

## 2. Returning User Flow

```
Login (OTP) ──▶ Policy list (if 2+ policies) or direct to single-policy dashboard
   │
   ├──▶ Select a policy ──▶ Policy Decoder Dashboard
   ├──▶ Compare policies ──▶ Policy Comparison Table (select 2–4) 
   └──▶ Account settings (language, data deletion, subscription — post-MVP)
```

## 3. Policy Decoder Flow (detail)

```
Upload (file/photo)
   │
   ▼
[Backend] Native text extraction attempt
   │
   ├─ sufficient text density ──▶ clause segmentation
   └─ insufficient (scanned/photo) ──▶ OCR ──▶ clause segmentation
   │
   ▼
LLM structuring pass (fixed schema, per-field source_ref + confidence_label)
   │
   ▼
Embedding pass (clause-bounded chunks → pgvector, scoped to this policy_document_id)
   │
   ▼
status = ready, user notified
   │
   ▼
Dashboard render:
   - Each field/coverage item rendered via ClauseCitation (Design System §4.1)
   - Low-confidence fields visually flagged, with "view source" expand
```

Failure path: if extraction fails entirely (corrupt file, unsupported format) → status `failed`, user sees a plain-language retry prompt, not a stack trace.

## 4. Ask Your Policy AI Flow

```
User opens chat from a specific policy's dashboard
   │
   ▼
chat_session created, scoped to that policy_document_id
   │
   ▼
User asks a question (free text)
   │
   ▼
[Backend] embed query ──▶ retrieve top-k chunks WHERE policy_document_id = this policy
   │
   ▼
LLM generates answer constrained to retrieved chunks only
   │
   ├─ relevant clauses found ──▶ answer + citations + confidence_label
   └─ nothing relevant found ──▶ explicit "Not addressed in your policy" response (Design System §4.6)
   │
   ▼
chat_message logged (both turns) for audit/eval
```

## 5. What-If Claim Simulator Flow

```
User opens Simulator from a policy's dashboard
   │
   ▼
Step 1: Select treatment/condition category (searchable list, controlled vocabulary)
   │
   ▼
Step 2: Enter estimated hospital bill (and optional room type)
   │
   ▼
[Backend] Deterministic rules engine (TRD §5):
   exclusion_check → waiting_period_check → sub_limit lookup → room_rent adjustment
   → deductible → co_pay → sum_insured cap
   │
   ▼
Result screen (SimulatorResultPanel):
   - Estimated payable amount (large numeric)
   - Estimated out-of-pocket
   - "Why this number" trace, each line a ClauseCitation
   - Persistent illustrative-estimate disclaimer (non-dismissible, sticky)
   │
   ▼
claim_simulation row saved; user can revisit past simulations from the dashboard
```

If `exclusion_check` or `waiting_period_check` short-circuits the calculation (treatment excluded or waiting period active), the flow skips straight to a result screen explaining why in plain language, with the relevant clause cited — never a bare "₹0."

## 6. Policy Comparison Flow

```
User selects "Compare" with 2+ ready policies
   │
   ▼
Select 2–4 policies from list
   │
   ▼
[Backend] normalize fields across selected policy_document_ids
   │
   ▼
PolicyComparisonTable rendered
   │
   ▼
Gap findings highlighted (warning-bordered rows)
   │
   ▼
policy_comparison row saved (revisitable)
```

## 7. Error & Edge States (must be designed, not afterthoughts)

| Situation | Behavior |
|---|---|
| Upload fails (bad file/too large) | Inline error, retry CTA, no silent drop |
| OCR confidence very low across the doc | Dashboard banner: "We had trouble reading parts of this document" + highlighted low-confidence fields |
| Chat question unrelated to policy | "Not addressed in your policy" — distinct styling from a system error |
| Simulator: treatment category not found in policy's sub-limit list | Treated as "not explicitly limited" — shown as Conditional, not Confirmed-covered, with explanation |
| User has zero policies | Empty-state dashboard with a single clear upload CTA, no clutter |
| Comparison requested with <2 ready policies | Disabled state with explanation, not a dead click |
