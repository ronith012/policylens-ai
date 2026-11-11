# PolicyLens AI — Design System

**Companion to:** [APP_FLOW.md](./APP_FLOW.md)

## 1. Design Principles

1. **Trust over polish.** Every AI-derived number or statement must visibly show where it came from. Clean visuals never substitute for traceability.
2. **Calm, not clinical.** Insurance is stressful; the UI should read as reassuring and plain-spoken, not legalistic or alarming.
3. **Plain English (or chosen language) first, jargon second.** Technical/clause terms are always available but never the primary label.
4. **No false certainty.** Confidence labeling is a first-class visual element, not a tooltip.

## 2. Color System

| Token | Light | Dark | Usage |
|---|---|---|---|
| `--color-bg` | #FFFFFF | #0F1115 | page background |
| `--color-surface` | #F7F8FA | #171A20 | cards, panels |
| `--color-text-primary` | #14181F | #EDEFF2 | body text |
| `--color-text-secondary` | #5B6472 | #9AA3B2 | captions, metadata |
| `--color-border` | #E3E6EB | #272B33 | dividers, card borders |
| `--color-brand` | #1A5F7A (deep teal) | #4FA7C9 | primary actions, links |
| `--color-brand-contrast` | #FFFFFF | #0F1115 | text on brand-filled elements |
| `--color-success` | #1E7F4D | #4ADE80 | "Covered" status |
| `--color-warning` | #B4790A | #FBBF24 | "Conditional" status, waiting period |
| `--color-danger` | #B3261E | #F87171 | "Excluded" / "Not Covered" status |
| `--color-uncertain` | #6B5FB3 | #A99BFF | "Uncertain — verify" status (distinct from danger; this is not "bad news", it's "unverified") |

Status colors map 1:1 to the Confirmed/Conditional/Uncertain and Covered/Excluded/Waiting-Period semantics defined in the TRD — never reuse `--color-danger` for "uncertain" and never reuse `--color-warning` for "excluded." The distinction between "this is bad for you" (danger) and "we're not sure" (uncertain) must stay visually separate.

## 3. Typography

| Token | Font | Size/Weight | Usage |
|---|---|---|---|
| `--font-sans` | Inter (or system-ui fallback) | — | UI and body text |
| `--font-display` | Inter, 600 weight | 28–36px | page headers |
| `--text-body` | 16px / 1.5 | 400 | default body |
| `--text-caption` | 13px / 1.4 | 400 | source citations, metadata |
| `--text-numeric` | tabular-nums variant | 500–700 | money amounts in the simulator — must use tabular figures so numbers align in comparisons |

Regional-language (Telugu, Hindi) rendering must use a font stack that covers those scripts without a layout shift; test CJK/Indic line-height against the Latin baseline before shipping i18n.

## 4. Core Components

### 4.1 `ClauseCitation`
Every AI-generated statement component (decoder field, chat answer, simulator step) renders through this shared primitive. Required props: `text`, `confidenceLabel` (`confirmed|conditional|uncertain`), `sourceRef` (document id, page, excerpt). Renders: the statement, a small confidence chip, and a "view source clause" affordance (expands the original excerpt inline — never just a page number with no text).

This is an architectural requirement, not just a style guide entry: no page may render AI-derived text without going through `ClauseCitation` (see TRD §6 and the AI Guardrails doc).

### 4.2 `CoverageStatusBadge`
Pill component: Covered (success) / Excluded (danger) / Conditional (warning) / Waiting Period Active (warning, showing the duration **in the unit the source document used** — e.g. "24 months", never a derived day count presented as if it were the source's own words) / Sub-limit (warning, with the limit amount) / Claim Condition (neutral/muted — not a coverage determination at all, so none of success/danger/warning's semantics apply) / Uncertain (uncertain color). Icon + label, never color-only (accessibility).

Priority order when more than one applies: `confidence_label='uncertain'` always wins and forces the uncertain color, regardless of `item_type` — never let a sub-limit or exclusion render in danger/success color when the extraction itself is unverified. Below that, `item_type` sets the base color (covered=success, excluded=danger, waiting_period/sub_limit=warning, claim_condition=neutral), and `confidence_label='conditional'` forces warning on a covered/excluded item specifically (waiting_period/sub_limit are already warning by default; claim_condition stays neutral even when conditional, since it's informational rather than a coverage outcome).

### 4.3 `PolicyDashboardCard`
Summary card per policy: insurer, plan, sum insured, premium, renewal date, overall extraction-confidence indicator (if low, shows the "verify highlighted sections" banner from TRD §3).

### 4.4 `SimulatorResultPanel`
Large numeric display (`--text-numeric`) for "Estimated payable amount," secondary numeric for "Your estimated out-of-pocket," and a collapsible **"Why this number"** trace list — each line a `ClauseCitation`. Persistent disclaimer strip, non-dismissible, pinned above the numbers: "Illustrative estimate only. Not a guaranteed insurer decision." Must render even if the user scrolls past it once (sticky within the panel) — this is a regulatory/trust requirement, not a style preference.

### 4.5 `PolicyComparisonTable`
Responsive table, 2–4 policy columns, row-per-field. Gap rows (a field present/strong in one column and absent/weak in another) get a subtle highlighted left-border in `--color-warning`.

### 4.6 `AskYourPolicyChat`
Standard chat UI; every assistant message renders via `ClauseCitation` logic for its citations, plus an explicit "Not addressed in your policy" empty-state message style (not a generic "I don't know") when retrieval finds nothing relevant — this must look intentional, not like an error.

## 5. Layout & Responsiveness

- Mobile-first: primary user base is mobile web in India. All core flows (upload, dashboard, chat, simulator) must work at 360px width before desktop polish.
- Dashboard uses a single-column stacked layout on mobile; two-column (summary + detail) on ≥1024px.
- Touch targets ≥44px; forms avoid dense multi-field rows on mobile.

## 6. Tone of Voice (UI copy)

- Plain, warm, never alarmist. "This treatment has a 2-year waiting period" not "WARNING: EXCLUDED."
- Never state a number without its disclaimer when AI-derived.
- Error states explain what happened in plain terms ("We couldn't read page 4 clearly — here's what we found elsewhere") rather than technical errors.

## 7. Accessibility

- WCAG AA contrast minimum for all text/background pairs above.
- Status never conveyed by color alone (icon + text label required, per §4.2).
- All interactive elements keyboard-navigable; chat and simulator forms fully operable without a mouse.
