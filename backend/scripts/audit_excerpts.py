"""One-off helper for the manual ground-truth audit (docs/ACCURACY_AUDIT.md).

For a given PDF, prints short excerpts around keyword hits for each of
the 9 ground-truth categories from the PRD, so a human can read a
condensed view instead of the whole document. Not part of the product
pipeline — a throwaway audit tool.
"""

import re
import sys

sys.path.insert(0, "..")
from app.services.text_extraction import extract_pdf_pages  # noqa: E402

CATEGORIES = {
    "SUM INSURED": [r"sum insured", r"sum assured"],
    "WAITING PERIOD": [r"waiting period"],
    "PRE-EXISTING": [r"pre-existing", r"pre existing", r"ped\b"],
    "ROOM RENT": [r"room rent", r"room category", r"single private"],
    "CO-PAYMENT": [r"co-payment", r"co payment", r"copayment"],
    "DEDUCTIBLE": [r"deductible"],
    "SUB-LIMIT": [r"sub-limit", r"sub limit"],
    "PERMANENT EXCLUSION": [r"permanent exclusion", r"standard exclusion", r"excl0[1-9]|excl1[0-9]"],
    "CLAIM CONDITIONS": [r"claim.{0,20}(notif|intimat)", r"documents? required", r"claim procedure"],
}


def main(path: str, context_chars: int = 220, max_hits_per_category: int = 6):
    with open(path, "rb") as f:
        data = f.read()
    pages = extract_pdf_pages(data)

    for category, patterns in CATEGORIES.items():
        print(f"\n{'='*20} {category} {'='*20}")
        hits = 0
        seen = set()
        for page in pages:
            text = page.text
            for pat in patterns:
                for m in re.finditer(pat, text, re.IGNORECASE):
                    start = max(0, m.start() - context_chars // 2)
                    end = min(len(text), m.end() + context_chars)
                    excerpt = " ".join(text[start:end].split())
                    key = excerpt[:60]
                    if key in seen:
                        continue
                    seen.add(key)
                    print(f"[p{page.page_number}] ...{excerpt}...")
                    hits += 1
                    if hits >= max_hits_per_category:
                        break
                if hits >= max_hits_per_category:
                    break
            if hits >= max_hits_per_category:
                break
        if hits == 0:
            print("(no keyword hits found)")


if __name__ == "__main__":
    main(sys.argv[1])
