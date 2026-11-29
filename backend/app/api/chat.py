import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.policies import _get_owned_policy_or_404
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.chat import ChatMessage, ChatSession
from app.models.policy import PolicyClauseEmbedding
from app.models.user import User
from app.schemas.chat import ChatCitationOut, ChatMessageOut, ChatQuestionIn
from app.services.llm import get_llm_client
from app.services.rag import retrieve_relevant_clauses

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/policies/{policy_id}/chat", tags=["chat"])


def _get_or_create_session(db: Session, *, user_id: uuid.UUID, policy_id: uuid.UUID) -> ChatSession:
    session = (
        db.execute(
            select(ChatSession).where(
                ChatSession.user_id == user_id, ChatSession.policy_document_id == policy_id
            )
        )
        .scalars()
        .first()
    )
    if session is None:
        session = ChatSession(user_id=user_id, policy_document_id=policy_id)
        db.add(session)
        db.flush()
    return session


def _resolve_citations(db: Session, cited_clause_ids: list[uuid.UUID] | None) -> list[ChatCitationOut]:
    if not cited_clause_ids:
        return []
    clauses = (
        db.execute(select(PolicyClauseEmbedding).where(PolicyClauseEmbedding.id.in_(cited_clause_ids)))
        .scalars()
        .all()
    )
    by_id = {c.id: c for c in clauses}
    # Preserve the original citation order rather than whatever order the IN-list query returns.
    return [
        ChatCitationOut(source_page=by_id[cid].source_page, source_clause_excerpt=by_id[cid].chunk_text)
        for cid in cited_clause_ids
        if cid in by_id
    ]


def _to_message_out(db: Session, message: ChatMessage) -> ChatMessageOut:
    return ChatMessageOut(
        id=message.id,
        role=message.role,
        content=message.content,
        confidence_label=message.confidence_label,
        citations=_resolve_citations(db, message.cited_clause_ids),
        created_at=message.created_at,
    )


@router.get("/messages", response_model=list[ChatMessageOut])
def list_chat_messages(
    policy_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ChatMessageOut]:
    _get_owned_policy_or_404(policy_id, db, current_user)
    session = _get_or_create_session(db, user_id=current_user.id, policy_id=policy_id)
    db.commit()

    messages = (
        db.execute(
            select(ChatMessage)
            .where(ChatMessage.chat_session_id == session.id)
            .order_by(ChatMessage.created_at)
        )
        .scalars()
        .all()
    )
    return [_to_message_out(db, m) for m in messages]


@router.post("/messages", response_model=ChatMessageOut)
def ask_policy_question(
    policy_id: uuid.UUID,
    payload: ChatQuestionIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ChatMessageOut:
    policy_document = _get_owned_policy_or_404(policy_id, db, current_user)
    session = _get_or_create_session(db, user_id=current_user.id, policy_id=policy_id)

    db.add(ChatMessage(chat_session_id=session.id, role="user", content=payload.question))
    db.commit()

    # Hard-scoped retrieval per .cursorrules §3 — see app/services/rag.py.
    # If the document hasn't finished processing, there may be no
    # embeddings yet; answer_policy_question handles an empty list
    # honestly rather than pretending to have searched anything.
    clauses = (
        retrieve_relevant_clauses(db, policy_document_id=policy_document.id, question=payload.question)
        if policy_document.status in ("processing", "ready")
        else []
    )

    try:
        llm_client = get_llm_client()
        answer = llm_client.answer_policy_question(payload.question, clauses)
    except Exception:
        # An LLM/config failure here shouldn't surface as an unhandled 500
        # (which strips CORS headers and looks like a browser CORS error —
        # see backend/app/api/auth.py's request_otp for the same class of
        # bug). Most likely cause: LLM_API_KEY unset/invalid on the host.
        logger.exception("ask_policy_question: LLM call failed for policy %s", policy_id)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail="Couldn't get an answer right now. Please try again."
        )

    assistant_message = ChatMessage(
        chat_session_id=session.id,
        role="assistant",
        content=answer.answer,
        confidence_label=answer.confidence_label,
        cited_clause_ids=[c.clause_embedding_id for c in answer.citations] or None,
    )
    db.add(assistant_message)
    db.commit()
    db.refresh(assistant_message)

    return _to_message_out(db, assistant_message)
