"""The async ingestion pipeline (docs/TRD.md §3): upload -> extraction ->
clause segmentation -> embedding -> (LLM structuring, not yet wired up).

Deliberately stops short of the LLM structuring pass: there is no
LLM_PROVIDER/LLM_API_KEY configured yet (app/core/config.py), and this
task must never fabricate policy_field/policy_coverage_item rows to
make the pipeline look complete. See the `status` handling below.
"""

import logging

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.policy import PolicyClauseEmbedding, PolicyDocument
from app.services.clause_segmentation import segment_pages_into_clauses
from app.services.embeddings import embed_texts
from app.services.text_extraction import extract_image_page, extract_pdf_pages
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.workers.ingestion.process_policy_document")
def process_policy_document(policy_document_id: str) -> dict:
    db = SessionLocal()
    try:
        policy_document = db.get(PolicyDocument, policy_document_id)
        if policy_document is None:
            logger.warning("process_policy_document: %s not found", policy_document_id)
            return {"status": "not_found"}

        policy_document.status = "processing"
        db.commit()

        try:
            with open(policy_document.original_file_url, "rb") as f:
                file_bytes = f.read()
        except OSError:
            policy_document.status = "failed"
            db.commit()
            logger.exception("process_policy_document: could not read stored file for %s", policy_document_id)
            return {"status": "failed", "reason": "file_read_error"}

        if policy_document.file_type == "pdf":
            pages = extract_pdf_pages(file_bytes)
        else:
            pages = extract_image_page(file_bytes)

        clauses = segment_pages_into_clauses(pages)

        if clauses:
            vectors = embed_texts([c.text for c in clauses])
            for clause, vector in zip(clauses, vectors):
                db.add(
                    PolicyClauseEmbedding(
                        policy_document_id=policy_document.id,
                        chunk_text=clause.text,
                        source_page=clause.page_number,
                        embedding=vector,
                    )
                )
            db.commit()

        # The LLM structuring pass (docs/TRD.md §3 step 3) populates
        # policy_field / policy_coverage_item with source-cited,
        # confidence-labeled facts. It needs a real LLM provider — see
        # app/services/llm.py — which is not configured in this
        # environment. Leaving status at "processing" is the honest
        # state: extraction/segmentation/embedding succeeded, but the
        # document is not yet decoded, and the UI must not claim it is.
        if settings.llm_provider == "unset":
            logger.info(
                "process_policy_document: %s — clauses extracted and embedded "
                "(%d clauses), but LLM_PROVIDER is unset so structured fact "
                "extraction was skipped. Status left at 'processing'.",
                policy_document_id,
                len(clauses),
            )
            return {"status": "processing", "clauses_extracted": len(clauses), "structuring": "skipped_no_llm_provider"}

        # TODO (Milestone 2, pending LLM provider decision): run the
        # structuring pass here, populate policy_field/policy_coverage_item
        # with source_page/source_clause_excerpt/confidence_label on every
        # row, then set policy_document.status = "ready".
        raise NotImplementedError("LLM structuring pass not yet implemented")

    finally:
        db.close()
