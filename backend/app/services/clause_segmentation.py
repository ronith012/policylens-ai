"""Policy section/clause segmentation (docs/TRD.md §3 step 2c, "policy
section identification").

This is deliberately heuristic, not ML-based: Indian health insurance
policy wordings are highly formulaic (numbered clauses, all-caps section
headers, a closed set of recurring section names). A regex-based pass
is cheap, auditable, and good enough to hand bounded, clause-sized chunks
to the LLM structuring pass and the embedding pass — both of which need
clause boundaries preserved, not arbitrary token windows (TRD §4).
"""

import re
from dataclasses import dataclass

from app.services.text_extraction import PageText

# A closed, extend-as-needed vocabulary of section headers seen across
# Indian health insurance policy wordings. Matched case-insensitively
# against a line that is short (a heading, not body text) and either
# ALL CAPS or Title Case on its own line.
KNOWN_SECTION_HEADERS = [
    "DEFINITIONS",
    "SCOPE OF COVER",
    "BENEFITS COVERED",
    "COVERAGE",
    "EXCLUSIONS",
    "PERMANENT EXCLUSIONS",
    "SPECIFIC EXCLUSIONS",
    "WAITING PERIOD",
    "WAITING PERIODS",
    "PRE-EXISTING DISEASE",
    "PRE-EXISTING DISEASES",
    "SUM INSURED",
    "DEDUCTIBLE",
    "CO-PAYMENT",
    "CO PAYMENT",
    "ROOM RENT",
    "SUB-LIMITS",
    "SUB LIMITS",
    "CLAIM PROCEDURE",
    "CLAIM CONDITIONS",
    "CONDITIONS",
    "RENEWAL",
    "FREE LOOK PERIOD",
    "GRACE PERIOD",
    "CANCELLATION",
]

_HEADER_PATTERN = re.compile(
    r"^\s*(?:\d+[.)]\s*)?(" + "|".join(re.escape(h) for h in KNOWN_SECTION_HEADERS) + r")\s*:?\s*$",
    re.IGNORECASE,
)

# A numbered clause like "4.2 Room rent shall not exceed..." — the
# leading number is the clause boundary signal in most policy wordings.
_CLAUSE_START_PATTERN = re.compile(r"^\s*(\d+(?:\.\d+)*)[.)]\s+\S")


@dataclass
class Clause:
    page_number: int
    section: str | None
    text: str


def segment_pages_into_clauses(pages: list[PageText]) -> list[Clause]:
    clauses: list[Clause] = []
    current_section: str | None = None
    current_lines: list[str] = []
    current_page: int | None = None

    def flush():
        if current_lines:
            text = "\n".join(current_lines).strip()
            if text:
                clauses.append(Clause(page_number=current_page or 1, section=current_section, text=text))

    for page in pages:
        for raw_line in page.text.splitlines():
            line = raw_line.strip()
            if not line:
                continue

            header_match = _HEADER_PATTERN.match(line)
            if header_match:
                flush()
                current_section = header_match.group(1).upper()
                current_lines = []
                current_page = page.page_number
                continue

            if _CLAUSE_START_PATTERN.match(line) and current_lines:
                flush()
                current_lines = []

            if current_page is None:
                current_page = page.page_number
            current_lines.append(line)

    flush()
    return clauses
