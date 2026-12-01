"""Seed the treatment_category controlled vocabulary.

Kept for manual/local use. In deployed environments this now also runs
automatically on app startup (app/main.py's lifespan) — see
app/core/seed_data.py, the single source of truth for the category list.

Run from the backend/ directory: python scripts/seed_treatment_categories.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import SessionLocal  # noqa: E402
from app.core.seed_data import seed_treatment_categories  # noqa: E402


def main():
    db = SessionLocal()
    try:
        added = seed_treatment_categories(db)
    finally:
        db.close()
    print(f"Added {added} new categories.")


if __name__ == "__main__":
    main()
