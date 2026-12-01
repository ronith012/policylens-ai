import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, status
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
