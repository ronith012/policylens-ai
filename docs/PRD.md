# PolicyLens AI — Product Requirements Document (PRD)

**Version:** 0.1 (MVP scope)
**Owner:** Ronith Bodepudi
**Status:** Draft for build
**Tagline:** Understand your insurance before you need it.

---

## 1. Problem Statement

Health insurance policyholders in India cannot translate policy documents into real financial outcomes. They don't know what's covered, what's excluded, when waiting periods apply, or how much they'd actually receive in a claim — until they're mid-crisis and it's too late to act. IRDAI's Customer Information Sheet mandate addresses disclosure, not comprehension or decision-support.

**Core insight:** The problem isn't reading comprehension — it's the inability to predict financial consequences of policy clauses before an emergency forces the question.

## 2. Product Vision

An AI-powered insurance intelligence platform that turns a policy PDF into:
1. **Understand** — plain-language coverage breakdown, clause-linked.
2. **Predict** — simulate real scenarios ("knee surgery, ₹4L bill") against the actual policy.
3. **Act** — claim readiness: checklists, deadlines, rejection-reason guidance.

## 3. Target Users (MVP)

| Segment | Primary need |
|---|---|
| Individual health policyholders (India) | Understand an existing policy |
| First-time insurance buyers | Compare/choose before purchase |
| Insurance advisors (secondary, Phase 2+) | Explain policies to clients faster |

MVP validation target: 50–100 real policyholders, health insurance only, India.

## 4. Non-Goals (MVP)

- Not a quoting/purchasing engine — no policy sales, no payment processing for insurance products.
- Not a guaranteed claims adjudicator — all simulator output is explicitly "illustrative, not a guarantee."
- No motor, life, or other insurance lines at MVP.
- No insurer-side (B2B2C white-label) integration at MVP — product-market fit comes first.
- No native mobile app at MVP — responsive web only.

## 5. Competitive Context

PolicyX (Pixie 2.0) already ships AI policy analysis, exclusion explanation, comparison, and claim-scenario help in India. A bare summarizer is not differentiated. PolicyLens AI's wedge:
- **Clause-traceable answers** — every statement links to the exact source clause (confirmed / conditional / uncertain labeling), which is a trust feature competitors don't foreground.
- **What-if Claim Simulator** as the flagship feature, modeling room-rent limits, sub-limits, waiting periods, and co-pay together, not just a single deductible calc.
- **Independent, not insurer-affiliated** positioning.

## 6. MVP Feature Scope

### Phase 1 (Essential — MVP)
1. **Policy Upload & Decoder** — PDF/photo upload → OCR/parse → structured policy record → plain-English summary (coverage, exclusions, waiting periods, premium, deductibles, co-pay, sub-limits, renewal terms).
2. **Coverage & Exclusion Extraction** — structured, clause-linked list of covered items, exclusions, waiting periods, sub-limits.
3. **Ask Your Policy AI** — RAG-based chat scoped to the user's own uploaded policy only, with clause citations and a confidence label (Confirmed / Conditional / Uncertain) on every answer.

### Phase 2 (High priority)
4. **What-If Claim Simulator** — user enters a scenario (treatment + estimated bill); engine checks sum insured, deductible, room-rent limit, disease sub-limits, waiting period status, co-pay, exclusions, and returns an illustrative payable estimate with the clauses used.
5. **Multi-Policy Comparison & Gap Analysis** — compare 2+ policies side by side; flag overlaps and coverage gaps.

### Phase 3 (Medium/high, post-validation)
6. **Claim Readiness Assistant** — document checklist, submission steps, notification deadlines, rejection-reason explainer.
7. **Renewal Alerts & Family Policy Management.**

## 7. Key Functional Requirements

### 7.1 Policy Decoder
- Accept PDF upload or photo capture; max 25MB; English + regional-language source documents (initially English-only OCR, i18n output follows).
- Extract and structure: insurer name, plan name, policy number, sum insured, premium, deductible, co-pay %, room rent limit, sub-limits (disease-wise), waiting periods (initial, specific-disease, pre-existing-condition), exclusions, renewal terms, free-look period.
- Every extracted field stores a reference to its source page/clause (bounding box or page+paragraph id) for traceability.
- Output a dashboard: Covered / Not Covered / Conditional / Waiting Period Active, in plain English and in the clause's original language context.
- Explicit confidence tagging: **Confirmed** (unambiguous clause match), **Conditional** (depends on stated condition), **Uncertain** (ambiguous/OCR-low-confidence — flagged for user to verify against the original document).

### 7.2 Ask Your Policy AI
- Chat scoped strictly to retrieval over the user's own parsed policy (RAG over pgvector embeddings of that policy's clauses) — never general insurance knowledge presented as if policy-specific.
- Every answer cites the source clause(s) it used.
- Must decline (not guess) when the policy text doesn't address the question, and say so explicitly.

### 7.3 What-If Claim Simulator
- Inputs: treatment/condition category, estimated hospital bill, (optional) room type.
- Engine applies, in order: exclusion check → waiting-period check → disease sub-limit → room-rent proportionate deduction clause (if applicable) → co-pay → deductible → sum-insured cap.
- Output: estimated payable amount, estimated out-of-pocket, and the list of clauses that drove the result — each flagged Confirmed/Conditional/Uncertain.
- Persistent, non-dismissible disclaimer: "Illustrative estimate only. Not a guaranteed insurer decision."

### 7.4 Policy Comparison
- Side-by-side table of 2–4 policies on normalized fields (sum insured, premium, room rent limit, key exclusions, waiting periods, co-pay).
- Gap flags: coverage present in one policy and absent/weaker in another.

## 8. Regulatory & Trust Requirements

- Clear, persistent disclaimer on every claim-simulation output: estimates are illustrative, not an insurer commitment, and do not replace the insurer's own Customer Information Sheet.
- No storage or display of unmasked payment, bank, or government-ID numbers found in uploaded documents — redact if detected.
- User consent required before storing a parsed policy; explicit data-deletion path.
- No feature may claim certainty where the underlying policy clause is ambiguous — the Confirmed/Conditional/Uncertain framework is mandatory on all AI output, not optional UI sugar.
- Independent-tool positioning: UI copy must not imply affiliation with, or endorsement by, any specific insurer.

## 9. Success Metrics (MVP validation)

| Metric | Target (first 90 days) |
|---|---|
| Policies uploaded & decoded | 100+ |
| "Ask Your Policy" sessions per active user | ≥ 3 |
| Simulator usage rate among decoded-policy users | ≥ 40% |
| User-reported "this matched what my insurer said" (post-claim follow-up, n small) | directional signal only |
| Decoder extraction accuracy (manual audit sample) | ≥ 90% field-level accuracy |

## 10. Business Model (post-MVP, informs but doesn't block MVP build)

Freemium consumer app → ₹99–₹299/month premium → broker SaaS → per-employee corporate pricing → insurer white-label. MVP ships the consumer freemium core only; paywall and broker/corporate tiers are explicitly out of scope until product-market fit is shown.

## 11. Open Questions

- OCR vendor choice for scanned/photographed policies (accuracy vs. cost) — see TRD.
- Regional-language output priority order (Telugu, Hindi first per founder intent) — confirm with early users.
- Legal review needed before public launch on simulator disclaimer language and data-retention policy.
