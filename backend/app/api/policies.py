import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.policy import PolicyCoverageItem, PolicyDocument, PolicyField
from app.models.user import User
from app.schemas.policy import PolicyDecodedOut, PolicyDocumentOut
from app.services.storage import StorageClient, get_storage_client
from app.workers.ingestion import process_policy_document

router = APIRouter(prefix="/policies", tags=["policies"])

ALLOWED_CONTENT_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/heic"}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25MB, per docs/PRD.md §7.1


@router.post("", response_model=PolicyDocumentOut, status_code=status.HTTP_201_CREATED)
def upload_policy(
    file: UploadFile,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    storage: StorageClient = Depends(get_storage_client),
) -> PolicyDocument:
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported file type: {file.content_type}",
        )

    contents = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="File exceeds 25MB limit")

    from io import BytesIO

    stored_path = storage.save(owner_id=current_user.id, filename=file.filename or "upload", content=BytesIO(contents))

    policy_document = PolicyDocument(
        user_id=current_user.id,
        original_file_url=stored_path,
        file_type="pdf" if file.content_type == "application/pdf" else "image",
        status="uploaded",
    )
    db.add(policy_document)
    db.commit()
    db.refresh(policy_document)

    # Async per docs/TRD.md §3 — this request returns immediately with
    # status="uploaded"; the actual work runs in-process after the
    # response is sent (see app/workers/ingestion.py's module docstring
    # for why this isn't a separate Celery worker).
    background_tasks.add_task(process_policy_document, str(policy_document.id))

    return policy_document


@router.get("", response_model=list[PolicyDocumentOut])
def list_policies(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[PolicyDocument]:
    return (
        db.execute(
            select(PolicyDocument)
            .where(PolicyDocument.user_id == current_user.id, PolicyDocument.deleted_at.is_(None))
            .order_by(PolicyDocument.created_at.desc())
        )
        .scalars()
        .all()
    )


def _get_owned_policy_or_404(policy_id: uuid.UUID, db: Session, current_user: User) -> PolicyDocument:
    policy_document = db.get(PolicyDocument, policy_id)
    if (
        policy_document is None
        or policy_document.deleted_at is not None
        or policy_document.user_id != current_user.id
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")
    return policy_document


@router.get("/{policy_id}", response_model=PolicyDocumentOut)
def get_policy(
    policy_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PolicyDocument:
    return _get_owned_policy_or_404(policy_id, db, current_user)


@router.get("/{policy_id}/decoded", response_model=PolicyDecodedOut)
def get_decoded_policy(
    policy_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PolicyDecodedOut:
    # Ownership check only — the 404 is deliberately the same as get_policy's,
    # so this endpoint can't be used to probe which policy IDs exist.
    _get_owned_policy_or_404(policy_id, db, current_user)

    fields = (
        db.execute(select(PolicyField).where(PolicyField.policy_document_id == policy_id))
        .scalars()
        .all()
    )
    coverage_items = (
        db.execute(select(PolicyCoverageItem).where(PolicyCoverageItem.policy_document_id == policy_id))
        .scalars()
        .all()
    )
    return PolicyDecodedOut(fields=fields, coverage_items=coverage_items)
