"""Controlled-vocabulary seed data that must exist for the app to work —
not sample/test data. Idempotent: safe to run on every process start.

TREATMENT_CATEGORIES used to live only in scripts/seed_treatment_categories.py,
a standalone script meant to be run once by hand. That never happened in
production (Render's free plan has no Shell/One-Off Jobs to run it from),
so the table stayed empty and the What-If Simulator could never match a
scenario to a category — every simulation silently fell through to the
"no matching category" fallback. Seeding it from the app's own startup
removes the dependency on a manual step entirely.
"""

from sqlalchemy.orm import Session

from app.models.policy import TreatmentCategory

# Deliberately NOT exhaustive — covers the real-world claim scenarios a
# user would actually ask the What-If Simulator about (surgeries,
# treatments, deliveries), not the full universe of permanent-exclusion
# line items. Chosen from categories actually observed across the 8 real
# ground-truth documents (docs/GROUND_TRUTH_DATASET.md).
TREATMENT_CATEGORIES = [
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


def seed_treatment_categories(db: Session) -> int:
    """Inserts any TREATMENT_CATEGORIES rows missing from the DB. Returns
    the number newly added."""
    existing_keys = {row[0] for row in db.query(TreatmentCategory.key).all()}
    added = 0
    for key, display_name in TREATMENT_CATEGORIES:
        if key in existing_keys:
            continue
        db.add(TreatmentCategory(key=key, display_name=display_name))
        added += 1
    db.commit()
    return added
