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
import uuid
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.models.policy import CONFIDENCE_LABELS, PolicyClauseEmbedding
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

def _build_structuring_tool_schema(treatment_category_keys: list[str]) -> dict:
    return {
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
                            "treatment_category_key": {
                                "type": "string",
                                "enum": treatment_category_keys,
                                "description": (
                                    "Only set this if the item clearly matches one of these normalized categories "
                                    "(the What-If Claim Simulator looks facts up by this key, not by the free-text "
                                    "`category` above, since different documents phrase the same real-world "
                                    "treatment differently). Omit entirely if no listed category is a clear match — "
                                    "never force-fit an unrelated one."
                                ),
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
    treatment_category_key: str | None = None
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
    treatment_category_key: str | None = None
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
    def structure_policy_facts(self, clauses: list[Clause], treatment_category_keys: list[str]) -> StructuringResult: ...
    def answer_policy_question(self, question: str, clauses: list[PolicyClauseEmbedding]) -> "ChatAnswer": ...
    def map_scenario_to_category(self, scenario_text: str, category_keys: list[str]) -> str | None: ...


def _build_clause_prompt(clauses: list[Clause], treatment_category_keys: list[str]) -> str:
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
    if treatment_category_keys:
        lines.append(
            f"\nFor excluded/waiting_period/sub_limit items, also set treatment_category_key to one of: "
            f"{', '.join(treatment_category_keys)} — but only when it's a clear match for that specific item. "
            "Leave it unset for items that don't clearly match any of these (e.g. general permanent exclusions "
            "like 'breach of law' or 'dietary supplements')."
        )
    return "\n".join(lines)


def _validate_and_resolve(raw: dict, clauses: list[Clause], treatment_category_keys: list[str]) -> StructuringResult:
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

        # A key outside our seeded vocabulary is dropped (left unset)
        # rather than trusted — the model shouldn't be able to invent
        # a category that isn't in treatment_category.
        treatment_category_key = (
            c.treatment_category_key if c.treatment_category_key in treatment_category_keys else None
        )

        clause = clauses[c.clause_index]
        coverage_items.append(
            ExtractedCoverageItem(
                item_type=c.item_type,
                category=c.category,
                description=c.description,
                confidence_label=c.confidence_label,
                source_page=clause.page_number,
                source_clause_excerpt=clause.text,
                treatment_category_key=treatment_category_key,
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

    def answer_policy_question(self, question: str, clauses: list[PolicyClauseEmbedding]) -> "ChatAnswer":
        if not clauses:
            return ChatAnswer(
                answer="This policy hasn't finished processing yet, so there's nothing to answer from.",
                addressed=False,
                confidence_label="uncertain",
                citations=[],
            )

        with self._client.messages.stream(
            model=settings.llm_model,
            max_tokens=4096,
            tools=[ANSWER_TOOL_SCHEMA],
            tool_choice={"type": "auto"},
            messages=[{"role": "user", "content": _build_qa_prompt(question, clauses)}],
        ) as stream:
            response = stream.get_final_message()

        for block in response.content:
            if block.type == "tool_use" and block.name == ANSWER_TOOL_NAME:
                return _validate_and_resolve_answer(block.input, clauses)

        return ChatAnswer(
            answer="Something went wrong answering this question. Please try rephrasing it.",
            addressed=False,
            confidence_label="uncertain",
            citations=[],
        )

    def map_scenario_to_category(self, scenario_text: str, category_keys: list[str]) -> str | None:
        """The one LLM touchpoint in the whole What-If Simulator
        (docs/TRD.md §5) — pure classification, never a number. If
        nothing fits, returns None; the caller must not force a match."""
        if not category_keys:
            return None

        response = self._client.messages.create(
            model=settings.llm_model,
            max_tokens=256,
            tools=[_build_category_mapping_tool_schema(category_keys)],
            tool_choice={"type": "auto"},
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"The user described this treatment/medical scenario: {scenario_text!r}\n\n"
                        "Call the map_scenario_to_category tool. Only set matched_key if one of the "
                        "listed categories is clearly what they mean — omit it entirely if none fit "
                        "well, rather than forcing the closest-sounding one."
                    ),
                }
            ],
        )

        for block in response.content:
            if block.type == "tool_use" and block.name == CATEGORY_MAPPING_TOOL_NAME:
                key = block.input.get("matched_key")
                return key if key in category_keys else None
        return None

    def structure_policy_facts(self, clauses: list[Clause], treatment_category_keys: list[str]) -> StructuringResult:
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
            tools=[_build_structuring_tool_schema(treatment_category_keys)],
            tool_choice={"type": "auto"},
            messages=[{"role": "user", "content": _build_clause_prompt(clauses, treatment_category_keys)}],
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
                return _validate_and_resolve(block.input, clauses, treatment_category_keys)

        return StructuringResult(fields=[], coverage_items=[], valid_fraction=0.0)


def get_llm_client() -> LLMClient:
    if settings.llm_provider == "anthropic":
        return AnthropicLLMClient()
    raise NotImplementedError(f"No LLMClient implementation for provider: {settings.llm_provider!r}")


# ---------------------------------------------------------------------------
# Ask Your Policy AI (docs/TRD.md §4)
#
# Same hard rules as the structuring pass above: the model never
# reproduces source text itself (we resolve citations from our own
# clause rows by index), confidence_label is validated against the
# closed set, and "not addressed in your policy" is a legitimate,
# first-class answer — never silently upgraded to a guess.
# ---------------------------------------------------------------------------

CATEGORY_MAPPING_TOOL_NAME = "map_scenario_to_category"


def _build_category_mapping_tool_schema(category_keys: list[str]) -> dict:
    return {
        "name": CATEGORY_MAPPING_TOOL_NAME,
        "description": "Map a free-text treatment/medical scenario to the single best-matching category.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matched_key": {
                    "type": "string",
                    "enum": category_keys,
                    "description": "Omit entirely if none of these categories clearly match.",
                }
            },
        },
    }


ANSWER_TOOL_NAME = "answer_policy_question"

ANSWER_TOOL_SCHEMA = {
    "name": ANSWER_TOOL_NAME,
    "description": (
        "Answer the user's question about their insurance policy using ONLY the given "
        "clauses retrieved from their own policy document. Never use outside knowledge "
        "of typical insurance policies or other insurers' products."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "addressed": {
                "type": "boolean",
                "description": "True only if the given clauses actually contain information relevant to the question.",
            },
            "answer": {
                "type": "string",
                "description": (
                    "Plain-English answer grounded only in the given clauses. If addressed=false, "
                    "say plainly that the policy doesn't address this rather than guessing or using "
                    "general insurance knowledge."
                ),
            },
            "confidence_label": {
                "type": "string",
                "enum": list(CONFIDENCE_LABELS),
                "description": "How directly the clauses answer the question. Use 'uncertain' if addressed=false.",
            },
            "cited_clause_indices": {
                "type": "array",
                "items": {"type": "integer"},
                "description": "Indices of the clauses (from the numbered list given) that support the answer. Empty if addressed=false.",
            },
        },
        "required": ["addressed", "answer", "confidence_label", "cited_clause_indices"],
    },
}


class AnswerToolOutput(BaseModel):
    addressed: bool
    answer: str
    confidence_label: str
    cited_clause_indices: list[int] = []


@dataclass
class ChatCitation:
    clause_embedding_id: uuid.UUID
    source_page: int | None
    source_clause_excerpt: str


@dataclass
class ChatAnswer:
    answer: str
    addressed: bool
    confidence_label: str
    citations: list[ChatCitation]


def _build_qa_prompt(question: str, clauses: list[PolicyClauseEmbedding]) -> str:
    lines = ["Here are clauses retrieved from the user's own insurance policy:\n"]
    for i, clause in enumerate(clauses):
        lines.append(f"[{i}] (page {clause.source_page}) {clause.chunk_text}")
    lines.append(
        f"\nThe user's question: {question}\n"
        "\nYou MUST call the answer_policy_question tool exactly once. Set addressed=false "
        "if none of the clauses above actually bear on this question — do not stretch an "
        "unrelated clause to look relevant, and do not answer from general insurance "
        "knowledge instead of these clauses."
    )
    return "\n".join(lines)


def _validate_and_resolve_answer(raw: dict, clauses: list[PolicyClauseEmbedding]) -> ChatAnswer:
    try:
        parsed = AnswerToolOutput.model_validate(raw)
    except ValidationError:
        return ChatAnswer(
            answer="Something went wrong answering this question. Please try rephrasing it.",
            addressed=False,
            confidence_label="uncertain",
            citations=[],
        )

    confidence_label = parsed.confidence_label if parsed.confidence_label in CONFIDENCE_LABELS else "uncertain"

    citations: list[ChatCitation] = []
    for idx in parsed.cited_clause_indices:
        if 0 <= idx < len(clauses):
            clause = clauses[idx]
            citations.append(
                ChatCitation(
                    clause_embedding_id=clause.id,
                    source_page=clause.source_page,
                    source_clause_excerpt=clause.chunk_text,
                )
            )

    return ChatAnswer(
        answer=parsed.answer,
        addressed=parsed.addressed,
        confidence_label=confidence_label,
        citations=citations,
    )


