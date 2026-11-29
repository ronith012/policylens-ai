"""The ingestion pipeline (docs/TRD.md §3): upload -> extraction ->
clause segmentation -> embedding -> LLM structuring.

Runs via FastAPI's BackgroundTasks (in-process, after the upload response
is sent) rather than a separate Celery worker — Render's free compute plan
doesn't offer a free Background Worker service type, only free Web
Services/Postgres/Key Value, and this app's beta deploy stays on the free
tier throughout. The tradeoff: a free web service can be restarted by Render
at any time, which would kill an in-flight ingestion job (rare, and the
document just stays at `status="processing"` — the user re-uploads, same
as the documented credit-exhaustion failure mode already handled below).

If no LLM provider is configured, the task stops after embedding rather
than fabricating policy_field/policy_coverage_item rows — see the
`status` handling below.
"""

import gc
import logging

from sqlalchemy import select

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.policy import PolicyClauseEmbedding, PolicyCoverageItem, PolicyDocument, PolicyField, TreatmentCategory
from app.services.clause_segmentation import segment_pages_into_clauses
from app.services.embeddings import embed_texts
from app.services.llm import get_llm_client
from app.services.storage import StorageReadError, get_storage_client
from app.services.text_extraction import extract_image_page, extract_pdf_pages

logger = logging.getLogger(__name__)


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
            file_bytes = get_storage_client().read(policy_document.original_file_url)
        except (OSError, StorageReadError):
            policy_document.status = "failed"
            db.commit()
            logger.exception("process_policy_document: could not read stored file for %s", policy_document_id)
            return {"status": "failed", "reason": "file_read_error"}

        if policy_document.file_type == "pdf":
            pages = extract_pdf_pages(file_bytes)
        else:
            pages = extract_image_page(file_bytes)

        clauses = segment_pages_into_clauses(pages)

        # Drop the raw file bytes/page buffers before loading the embedding
        # model — on Render's free-tier 512MB web service, this process is
        # already close to the limit, and the model load below is the
        # tightest point in the pipeline (see app/services/embeddings.py).
        del file_bytes, pages
        gc.collect()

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
        # confidence-labeled facts. Leaving status at "processing" (never
        # "ready") is the honest state when it can't run: extraction/
        # segmentation/embedding succeeded, but the document isn't decoded.
        if settings.llm_provider == "unset":
            logger.info(
                "process_policy_document: %s — clauses extracted and embedded "
                "(%d clauses), but LLM_PROVIDER is unset so structured fact "
                "extraction was skipped. Status left at 'processing'.",
                policy_document_id,
                len(clauses),
            )
            return {"status": "processing", "clauses_extracted": len(clauses), "structuring": "skipped_no_llm_provider"}

        treatment_categories = {tc.key: tc.id for tc in db.execute(select(TreatmentCategory)).scalars().all()}

        try:
            llm_client = get_llm_client()
            result = llm_client.structure_policy_facts(clauses, list(treatment_categories.keys()))
        except Exception:
            # An LLM/network failure is not the same as "nothing to extract" —
            # leave status at processing so a retry (Milestone 3+) can pick
            # this back up, rather than silently marking it ready with
            # nothing in it, or failed as if the document itself were bad.
            logger.exception("process_policy_document: structuring pass failed for %s", policy_document_id)
            return {"status": "processing", "clauses_extracted": len(clauses), "structuring": "error"}

        for field in result.fields:
            db.add(
                PolicyField(
                    policy_document_id=policy_document.id,
                    field_key=field.field_key,
                    field_value=field.field_value,
                    confidence_label=field.confidence_label,
                    source_page=field.source_page,
                    source_clause_excerpt=field.source_clause_excerpt,
                )
            )

        for item in result.coverage_items:
            db.add(
                PolicyCoverageItem(
                    policy_document_id=policy_document.id,
                    item_type=item.item_type,
                    category=item.category,
                    treatment_category_id=treatment_categories.get(item.treatment_category_key),
                    description=item.description,
                    waiting_period_value=item.waiting_period_value,
                    waiting_period_unit=item.waiting_period_unit,
                    waiting_period_days=item.waiting_period_days,
                    sub_limit_amount=item.sub_limit_amount,
                    confidence_label=item.confidence_label,
                    source_page=item.source_page,
                    source_clause_excerpt=item.source_clause_excerpt,
                )
            )

        if result.insurer_name:
            policy_document.insurer_name = result.insurer_name
        if result.plan_name:
            policy_document.plan_name = result.plan_name
        if result.policy_number:
            policy_document.policy_number = result.policy_number

        policy_document.status = "ready"
        policy_document.extraction_confidence_overall = result.valid_fraction
        db.commit()

        return {
            "status": "ready",
            "clauses_extracted": len(clauses),
            "fields_extracted": len(result.fields),
            "coverage_items_extracted": len(result.coverage_items),
        }

    finally:
        db.close()
