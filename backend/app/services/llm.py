"""The LLM structuring pass (docs/TRD.md §3 step 3, §6 traceability).

Hard rules this module must never violate (.cursorrules §1, §4):
  - Every extracted fact must trace back to one of the clauses we gave
    the model — we never trust the model to reproduce a source excerpt
    itself. It references a clause by index; we pull source_page and
    source_clause_excerpt from our own data, not from the model's output.
  - confidence_label is a closed set (confirmed/conditional/uncertain).
    A model output outside that set, or referencing a clause index that
    doesn't exist, is dropped rather than coerced into looking valid.
  - If the model finds nothing, that's a legitimate, empty result — we
    never pad it out to look more complete.

Wrapped behind the LLMClient protocol so a provider swap (OpenAI, etc.)
never touches the ingestion task that calls it.
"""

import logging
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.models.policy import CONFIDENCE_LABELS
from app.services.clause_segmentation import Clause
from app.services.unit_conversion import WAITING_PERIOD_UNITS, waiting_period_to_days

logger = logging.getLogger(__name__)

STRUCTURING_TOOL_NAME = "record_policy_facts"

# Kept intentionally small for Milestone 2 — the full field vocabulary
# can grow as real policy wordings reveal what's worth extracting.
FIELD_KEYS = (
    "sum_insured",
    "deductible",
    "co_pay_pct",
    "room_rent_limit",
    "premium_amount",
    "free_look_period_days",
)

COVERAGE_ITEM_TYPES = ("covered", "excluded", "waiting_period", "sub_limit", "claim_condition")

STRUCTURING_TOOL_SCHEMA = {
    "name": STRUCTURING_TOOL_NAME,
    "description": (
        "Record discrete facts extracted from the given insurance policy clauses. "
        "Only record a fact if it is explicitly stated in one of the clauses — "
        "never infer, estimate, or use outside knowledge of typical policies."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            # These three map directly onto policy_document columns
            # (docs/DATABASE_SCHEMA.md), not policy_field rows — they're
            # document identity/metadata, lower-stakes than a coverage or
            # financial fact, so (matching the schema's own design) they
            # don't carry a confidence_label or clause citation.
            "insurer_name": {"type": "string", "description": "The insurer's name, if stated."},
            "plan_name": {"type": "string", "description": "The policy/plan's name, if stated."},
            "policy_number": {"type": "string", "description": "The policy number, if stated."},
            "fields": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "field_key": {"type": "string", "enum": list(FIELD_KEYS)},
                        "field_value": {
                            "type": "string",
                            "description": "The raw value as stated (e.g. '500000', '10%', '30').",
                        },
                        "confidence_label": {"type": "string", "enum": list(CONFIDENCE_LABELS)},
                        "clause_index": {
                            "type": "integer",
                            "description": "Index (from the numbered clause list given) that this fact came from.",
                        },
                    },
                    "required": ["field_key", "field_value", "confidence_label", "clause_index"],
                },
            },
            "coverage_items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "item_type": {"type": "string", "enum": list(COVERAGE_ITEM_TYPES)},
                        "category": {
                            "type": "string",
                            "description": "The treatment/condition this item concerns, e.g. 'cataract', 'maternity'.",
                        },
                        "description": {"type": "string", "description": "Plain-English summary of the clause."},
                        "waiting_period_value": {
                            "type": "integer",
                            "description": (
                                "Only for item_type='waiting_period'. The number EXACTLY as stated in the "
                                "clause — e.g. if the clause says '24 months', this is 24, not a day count. "
                                "Never convert units yourself; that happens in our own code afterward."
                            ),
                        },
                        "waiting_period_unit": {
                            "type": "string",
                            "enum": list(WAITING_PERIOD_UNITS),
                            "description": "The unit the clause actually uses for waiting_period_value.",
                        },
                        "sub_limit_amount": {
                            "type": "number",
                            "description": "Only for item_type='sub_limit'.",
                        },
                        "confidence_label": {"type": "string", "enum": list(CONFIDENCE_LABELS)},
                        "clause_index": {"type": "integer"},
                    },
                    "required": ["item_type", "category", "description", "confidence_label", "clause_index"],
                },
            },
        },
        "required": ["fields", "coverage_items"],
    },
}


class FieldExtraction(BaseModel):
    field_key: str
    field_value: str
    confidence_label: str
    clause_index: int


class CoverageItemExtraction(BaseModel):
    item_type: str
    category: str
    description: str
    waiting_period_value: int | None = None
    waiting_period_unit: str | None = None
    sub_limit_amount: float | None = None
    confidence_label: str
    clause_index: int


class StructuringToolOutput(BaseModel):
    insurer_name: str | None = None
    plan_name: str | None = None
    policy_number: str | None = None
    fields: list[FieldExtraction] = []
    coverage_items: list[CoverageItemExtraction] = []


@dataclass
class ExtractedField:
    field_key: str
    field_value: str
    confidence_label: str
    source_page: int
    source_clause_excerpt: str


@dataclass
class ExtractedCoverageItem:
    item_type: str
    category: str
    description: str
    confidence_label: str
    source_page: int
    source_clause_excerpt: str
    waiting_period_value: int | None = None
    waiting_period_unit: str | None = None
    waiting_period_days: int | None = None
    sub_limit_amount: float | None = None


@dataclass
class StructuringResult:
    fields: list[ExtractedField]
    coverage_items: list[ExtractedCoverageItem]
    # Share of returned facts that passed validation and had a valid
    # clause reference — feeds policy_document.extraction_confidence_overall.
    valid_fraction: float
    insurer_name: str | None = None
    plan_name: str | None = None
    policy_number: str | None = None


class LLMClient(Protocol):
    def structure_policy_facts(self, clauses: list[Clause]) -> StructuringResult: ...


def _build_clause_prompt(clauses: list[Clause]) -> str:
    lines = ["Here are numbered clauses extracted from a health insurance policy:\n"]
    for i, clause in enumerate(clauses):
        section = clause.section or "UNLABELED"
        lines.append(f"[{i}] (page {clause.page_number}, section: {section}) {clause.text}")
    lines.append(
        "\nYou MUST call the record_policy_facts tool exactly once to record every discrete "
        "fact you can find: insurer_name/plan_name/policy_number if stated anywhere, plus "
        "sum insured, deductible, co-payment, room rent limit, premium, free-look period, "
        "covered items, exclusions, waiting periods, sub-limits, and claim conditions (claim "
        "notification deadlines, required documents, claim procedure steps — use "
        "item_type='claim_condition' for these) — do not reply with plain text instead of "
        "calling the tool, even if you find nothing (call it with empty lists and omitted "
        "identity fields in that case). Reference the clause index each fact came from. If a "
        "fact is conditional on something stated in the clause, use confidence_label='conditional' "
        "and say so in the description. If the clause is unclear or ambiguous, use 'uncertain'. "
        "Do not invent facts not present in the clauses. For waiting_period_value/unit, record "
        "the number and unit EXACTLY as the clause states them (e.g. '24 months' -> value=24, "
        "unit='months') — never convert to days yourself."
    )
    return "\n".join(lines)


def _validate_and_resolve(raw: dict, clauses: list[Clause]) -> StructuringResult:
    try:
        parsed = StructuringToolOutput.model_validate(raw)
    except ValidationError:
        return StructuringResult(fields=[], coverage_items=[], valid_fraction=0.0)

    total = len(parsed.fields) + len(parsed.coverage_items)
    fields: list[ExtractedField] = []
    coverage_items: list[ExtractedCoverageItem] = []

    for f in parsed.fields:
        if f.confidence_label not in CONFIDENCE_LABELS:
            continue
        if not (0 <= f.clause_index < len(clauses)):
            continue
        clause = clauses[f.clause_index]
        fields.append(
            ExtractedField(
                field_key=f.field_key,
                field_value=f.field_value,
                confidence_label=f.confidence_label,
                source_page=clause.page_number,
                source_clause_excerpt=clause.text,
            )
        )

    for c in parsed.coverage_items:
        if c.confidence_label not in CONFIDENCE_LABELS:
            continue
        if not (0 <= c.clause_index < len(clauses)):
            continue
        if c.item_type not in COVERAGE_ITEM_TYPES:
            continue

        # Deterministic conversion in our own code, never the model's
        # arithmetic — see app/services/unit_conversion.py. A value
        # without a recognized unit is dropped rather than guessed at;
        # waiting_period_days simply stays unset for that item.
        waiting_period_days = None
        if c.waiting_period_value is not None and c.waiting_period_unit in WAITING_PERIOD_UNITS:
            waiting_period_days = waiting_period_to_days(c.waiting_period_value, c.waiting_period_unit)

        clause = clauses[c.clause_index]
        coverage_items.append(
            ExtractedCoverageItem(
                item_type=c.item_type,
                category=c.category,
                description=c.description,
                confidence_label=c.confidence_label,
                source_page=clause.page_number,
                source_clause_excerpt=clause.text,
                waiting_period_value=c.waiting_period_value,
                waiting_period_unit=c.waiting_period_unit,
                waiting_period_days=waiting_period_days,
                sub_limit_amount=c.sub_limit_amount,
            )
        )

    valid_fraction = (len(fields) + len(coverage_items)) / total if total else 1.0
    return StructuringResult(
        fields=fields,
        coverage_items=coverage_items,
        valid_fraction=valid_fraction,
        insurer_name=parsed.insurer_name,
        plan_name=parsed.plan_name,
        policy_number=parsed.policy_number,
    )


class AnthropicLLMClient:
    def __init__(self) -> None:
        import anthropic

        self._client = anthropic.Anthropic(api_key=settings.llm_api_key)

    def structure_policy_facts(self, clauses: list[Clause]) -> StructuringResult:
        if not clauses:
            return StructuringResult(fields=[], coverage_items=[], valid_fraction=1.0)

        # This model doesn't support forcing tool_choice to a specific
        # tool — the prompt itself instructs it to always call the tool,
        # and _validate_and_resolve treats a missing tool_use block as an
        # empty (not fabricated) result rather than erroring.
        #
        # max_tokens is set high (not a cost lever — raising the ceiling
        # doesn't make the model generate more, it just stops it being
        # truncated mid-output). Found via the accuracy audit: with the
        # old 4096 limit, every real policy document hit stop_reason=
        # "max_tokens" partway through `coverage_items`, silently
        # producing 0 coverage items across all 8 real test documents
        # while `fields` (which the schema lists first) came through fine.
        #
        # Streaming (not .create()) is required here: the SDK refuses a
        # non-streaming call whose max_tokens is large enough that the
        # request could plausibly run past 10 minutes — found by this
        # same audit, right after raising max_tokens above.
        with self._client.messages.stream(
            model=settings.llm_model,
            max_tokens=32000,
            tools=[STRUCTURING_TOOL_SCHEMA],
            tool_choice={"type": "auto"},
            messages=[{"role": "user", "content": _build_clause_prompt(clauses)}],
        ) as stream:
            response = stream.get_final_message()

        if response.stop_reason == "max_tokens":
            logger.warning(
                "LLM structuring response was truncated at max_tokens even at the raised "
                "ceiling — this document likely has far more clauses than usual. Returning "
                "an empty result rather than risk silently-partial data (see docs/BUILD_ORDER.md "
                "accuracy audit notes)."
            )
            return StructuringResult(fields=[], coverage_items=[], valid_fraction=0.0)

        for block in response.content:
            if block.type == "tool_use" and block.name == STRUCTURING_TOOL_NAME:
                return _validate_and_resolve(block.input, clauses)

        return StructuringResult(fields=[], coverage_items=[], valid_fraction=0.0)


def get_llm_client() -> LLMClient:
    if settings.llm_provider == "anthropic":
        return AnthropicLLMClient()
    raise NotImplementedError(f"No LLMClient implementation for provider: {settings.llm_provider!r}")
