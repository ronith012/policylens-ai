import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.schemas.metrics import MetricsOut
from app.services.metrics import compute_all_metrics

router = APIRouter(prefix="/admin", tags=["admin"])


def require_admin(x_admin_api_key: str | None = Header(default=None)) -> None:
    # secrets.compare_digest rather than != — a plain string comparison
    # short-circuits on the first mismatched byte, which leaks how many
    # leading characters a guess got right via response timing.
    if x_admin_api_key is None or not secrets.compare_digest(x_admin_api_key, settings.admin_api_key):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid admin key")


@router.get("/metrics", response_model=MetricsOut, dependencies=[Depends(require_admin)])
def get_metrics(db: Session = Depends(get_db)) -> dict:
    return compute_all_metrics(db)


# TEMPORARY — to remove the handful of test policies stuck mid-pipeline from
# the OOM/LLM-key debugging session, since the free Render plan has no Shell
# or One-Off Jobs. Delete this endpoint once that cleanup is done; it's not
# meant to be a permanent part of the admin surface.
_CLEANUP_ID_PREFIXES = (
    "ace1b38c",
    "0e867b32",
    "76914523",
    "2b02019d",
    "f95727fe",
    "04897870",
    "cf8618b3",
)


@router.post("/cleanup-test-policies", dependencies=[Depends(require_admin)])
def cleanup_test_policies(db: Session = Depends(get_db)) -> dict:
    like_clauses = " OR ".join(f"id::text LIKE '{p}%'" for p in _CLEANUP_ID_PREFIXES)
    ids = [row[0] for row in db.execute(text(f"SELECT id FROM policy_document WHERE {like_clauses}")).fetchall()]
    if not ids:
        return {"deleted": []}

    id_list = "(" + ",".join(f"'{i}'" for i in ids) + ")"
    db.execute(
        text(
            f"DELETE FROM chat_message WHERE chat_session_id IN "
            f"(SELECT id FROM chat_session WHERE policy_document_id IN {id_list})"
        )
    )
    db.execute(text(f"DELETE FROM chat_session WHERE policy_document_id IN {id_list}"))
    db.execute(text(f"DELETE FROM claim_simulation WHERE policy_document_id IN {id_list}"))
    db.execute(text(f"DELETE FROM policy_clause_embedding WHERE policy_document_id IN {id_list}"))
    db.execute(text(f"DELETE FROM policy_field WHERE policy_document_id IN {id_list}"))
    db.execute(text(f"DELETE FROM policy_coverage_item WHERE policy_document_id IN {id_list}"))
    db.execute(text(f"DELETE FROM policy_document WHERE id IN {id_list}"))
    db.commit()
    return {"deleted": [str(i) for i in ids]}
