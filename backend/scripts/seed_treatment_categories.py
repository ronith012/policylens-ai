"""Seed the treatment_category controlled vocabulary.

Deliberately NOT exhaustive — it covers the real-world claim scenarios
a user would actually ask the What-If Simulator about (surgeries,
treatments, deliveries), not the full universe of permanent-exclusion
line items ("breach of law", "dietary supplements", etc.) that nobody
simulates a claim for. Chosen from categories actually observed across
the 8 real ground-truth documents (docs/GROUND_TRUTH_DATASET.md),
several of which independently phrase the same real-world category in
different words — e.g. "joint replacement (degenerative)" / "knee/hip
joint replacement" / "Joint Replacement due to Degenerative condition"
all mean the same thing, which is exactly the normalization problem
this table exists to solve (docs/TRD.md §5).

Run: python scripts/seed_treatment_categories.py
"""

import sys

sys.path.insert(0, "..")

from app.core.database import SessionLocal  # noqa: E402
from app.models.policy import TreatmentCategory  # noqa: E402

CATEGORIES = [
    ("knee_hip_joint_replacement", "Knee/hip joint replacement"),
    ("cataract", "Cataract surgery"),
    ("hernia_hydrocele", "Hernia / hydrocele surgery"),
    ("piles_fistula", "Piles, fissure, or fistula-in-ano"),
    ("hysterectomy", "Hysterectomy"),
    ("cardiac_angioplasty", "Cardiac angioplasty / PTCA"),
    ("maternity_normal_delivery", "Maternity — normal delivery"),
    ("maternity_c_section", "Maternity — C-section delivery"),
    ("bariatric_surgery", "Bariatric (weight-loss) surgery"),
    ("cancer_chemotherapy", "Cancer treatment / chemotherapy"),
    ("dialysis_renal_failure", "Dialysis / renal failure treatment"),
    ("gallbladder_biliary_stones", "Gallbladder / biliary stone surgery"),
    ("benign_ent_disorders", "Benign ENT disorders (tonsillectomy, sinusitis, etc.)"),
    ("spine_disc_disorders", "Spine / disc disorders"),
    ("cosmetic_plastic_surgery", "Cosmetic or plastic surgery"),
    ("dental_treatment", "Dental treatment"),
    ("assisted_reproduction_ivf", "Assisted reproduction / IVF"),
    ("ambulance_charges", "Ambulance charges"),
]


def main():
    db = SessionLocal()
    added = 0
    for key, display_name in CATEGORIES:
        existing = db.query(TreatmentCategory).filter_by(key=key).first()
        if existing:
            continue
        db.add(TreatmentCategory(key=key, display_name=display_name))
        added += 1
    db.commit()
    db.close()
    print(f"Added {added} new categories ({len(CATEGORIES)} total in list).")


if __name__ == "__main__":
    main()
