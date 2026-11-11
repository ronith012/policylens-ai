"""Clause retrieval for Ask Your Policy AI (docs/TRD.md §4).

Hard-scoped to one policy, always — see .cursorrules §3: retrieval
must never broaden to "similar policies" or any other user's
documents. The WHERE clause below is the enforcement point; nothing
downstream can widen it.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.policy import PolicyClauseEmbedding
from app.services.embeddings import embed_texts

DEFAULT_TOP_K = 8


def retrieve_relevant_clauses(
    db: Session, *, policy_document_id, question: str, top_k: int = DEFAULT_TOP_K
) -> list[PolicyClauseEmbedding]:
    query_embedding = embed_texts([question])[0]
    return (
        db.execute(
            select(PolicyClauseEmbedding)
            .where(PolicyClauseEmbedding.policy_document_id == policy_document_id)
            .order_by(PolicyClauseEmbedding.embedding.cosine_distance(query_embedding))
            .limit(top_k)
        )
        .scalars()
        .all()
    )
