"""Validation-cohort instrumentation (docs/BUILD_ORDER.md Milestone 4).

Every metric here is computed from data the product already persists —
policy_document status/timestamps, chat_session/chat_message, claim_simulation,
and policy_field/policy_coverage_item confidence labels. No separate event-
logging table: at validation-cohort scale (50-100 users), these aggregate
queries are the whole answer, and a dedicated events pipeline would be
infrastructure the product doesn't need yet.

Extraction accuracy itself isn't something this module can measure — that's
the manual ground-truth audit (docs/GROUND_TRUTH_DATASET.md). The confidence-
label distribution here is a proxy for drift: if the 'uncertain' share creeps
up as real cohort documents arrive, that's a signal to re-run the audit, not
a replacement for it.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.chat import ChatMessage, ChatSession
from app.models.policy import PolicyCoverageItem, PolicyDocument, PolicyField
from app.models.simulation import ClaimSimulation

STUCK_PROCESSING_AFTER_HOURS = 24


def upload_to_decode_funnel(db: Session) -> dict:
    status_counts = dict(
        db.execute(
            select(PolicyDocument.status, func.count()).group_by(PolicyDocument.status)
        ).all()
    )
    total = sum(status_counts.values())
    decided = status_counts.get("ready", 0) + status_counts.get("failed", 0)

    avg_seconds_to_ready = db.execute(
        select(func.avg(PolicyDocument.updated_at - PolicyDocument.created_at)).where(
            PolicyDocument.status == "ready"
        )
    ).scalar_one()

    stuck_cutoff = datetime.now(timezone.utc) - timedelta(hours=STUCK_PROCESSING_AFTER_HOURS)
    stuck_processing = db.execute(
        select(func.count()).where(
            PolicyDocument.status == "processing", PolicyDocument.created_at < stuck_cutoff
        )
    ).scalar_one()

    return {
        "total_uploads": total,
        "by_status": status_counts,
        # Of documents that reached a terminal state, the fraction that succeeded.
        "success_rate": (status_counts.get("ready", 0) / decided) if decided else None,
        "avg_minutes_to_ready": (
            avg_seconds_to_ready.total_seconds() / 60 if avg_seconds_to_ready else None
        ),
        "stuck_in_processing": stuck_processing,
    }


def chat_engagement(db: Session) -> dict:
    total_sessions = db.execute(select(func.count()).select_from(ChatSession)).scalar_one()
    distinct_users = db.execute(
        select(func.count(func.distinct(ChatSession.user_id)))
    ).scalar_one()

    avg_messages_per_session = db.execute(
        select(func.count())
        .select_from(ChatMessage)
        .where(ChatMessage.role == "assistant")
    ).scalar_one()
    avg_messages_per_session = (avg_messages_per_session / total_sessions) if total_sessions else None

    ready_policies = db.execute(
        select(func.count()).where(PolicyDocument.status == "ready")
    ).scalar_one()
    policies_with_chat = db.execute(
        select(func.count(func.distinct(ChatSession.policy_document_id)))
    ).scalar_one()

    return {
        "total_sessions": total_sessions,
        "distinct_users": distinct_users,
        "avg_assistant_replies_per_session": avg_messages_per_session,
        "policies_with_at_least_one_chat": policies_with_chat,
        "chat_adoption_rate": (policies_with_chat / ready_policies) if ready_policies else None,
    }


def simulator_engagement(db: Session) -> dict:
    total_simulations = db.execute(select(func.count()).select_from(ClaimSimulation)).scalar_one()
    distinct_users = db.execute(
        select(func.count(func.distinct(ClaimSimulation.user_id)))
    ).scalar_one()

    ready_policies = db.execute(
        select(func.count()).where(PolicyDocument.status == "ready")
    ).scalar_one()
    policies_simulated = db.execute(
        select(func.count(func.distinct(ClaimSimulation.policy_document_id)))
    ).scalar_one()

    unresolved_warning_count = db.execute(
        select(func.count()).where(ClaimSimulation.has_unresolved_warning.is_(True))
    ).scalar_one()

    feedback_submitted = db.execute(
        select(func.count()).where(ClaimSimulation.feedback_submitted_at.is_not(None))
    ).scalar_one()
    feedback_matched = db.execute(
        select(func.count()).where(ClaimSimulation.feedback_matched_expectation.is_(True))
    ).scalar_one()

    return {
        "total_simulations": total_simulations,
        "distinct_users": distinct_users,
        "policies_with_at_least_one_simulation": policies_simulated,
        "simulator_adoption_rate": (policies_simulated / ready_policies) if ready_policies else None,
        "unresolved_warning_rate": (
            unresolved_warning_count / total_simulations if total_simulations else None
        ),
        "feedback_submission_rate": (feedback_submitted / total_simulations) if total_simulations else None,
        "feedback_matched_expectation_rate": (feedback_matched / feedback_submitted) if feedback_submitted else None,
    }


def confidence_distribution(db: Session) -> dict:
    def _by_label(model) -> dict:
        rows = dict(
            db.execute(select(model.confidence_label, func.count()).group_by(model.confidence_label)).all()
        )
        total = sum(rows.values())
        return {
            "counts": rows,
            "uncertain_rate": (rows.get("uncertain", 0) / total) if total else None,
        }

    return {
        "fields": _by_label(PolicyField),
        "coverage_items": _by_label(PolicyCoverageItem),
    }


def compute_all_metrics(db: Session) -> dict:
    return {
        "upload_to_decode_funnel": upload_to_decode_funnel(db),
        "chat_engagement": chat_engagement(db),
        "simulator_engagement": simulator_engagement(db),
        "confidence_distribution": confidence_distribution(db),
    }
