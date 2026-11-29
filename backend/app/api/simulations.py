import logging
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.policies import _get_owned_policy_or_404
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.policy import PolicyCoverageItem, TreatmentCategory
from app.models.simulation import ClaimSimulation
from app.models.user import User
from app.schemas.simulation import SimulationFeedbackIn, SimulationRequestIn, SimulationResultOut
from app.services.llm import get_llm_client
from app.services.simulator import CoverageFact, SimulationInput, TraceStep, simulate_claim

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/policies/{policy_id}/simulate", tags=["simulator"])


def _to_fact(item: PolicyCoverageItem) -> CoverageFact:
    return CoverageFact(
        category=item.category,
        description=item.description,
        confidence_label=item.confidence_label,
        source_page=item.source_page,
        source_clause_excerpt=item.source_clause_excerpt,
        waiting_period_value=item.waiting_period_value,
        waiting_period_unit=item.waiting_period_unit,
        sub_limit_amount=item.sub_limit_amount,
    )


@router.post("", response_model=SimulationResultOut)
def simulate(
    policy_id: uuid.UUID,
    payload: SimulationRequestIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SimulationResultOut:
    _get_owned_policy_or_404(policy_id, db, current_user)

    category_keys = [tc.key for tc in db.execute(select(TreatmentCategory)).scalars().all()]

    # The one LLM touchpoint in this whole feature — pure classification,
    # never touches the payout math. See .cursorrules §2 and
    # app/services/simulator.py's module docstring.
    try:
        llm_client = get_llm_client()
        matched_key = llm_client.map_scenario_to_category(payload.scenario_text, category_keys)
    except Exception:
        # Same class of bug as request_otp/ask_policy_question: an
        # unhandled exception here strips CORS headers and looks like a
        # browser CORS error. Most likely cause: LLM_API_KEY unset/invalid.
        logger.exception("simulate: LLM scenario classification failed for policy %s", policy_id)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Couldn't run this scenario right now. Please try again.",
        )

    matched_category = None
    exclusions: list[CoverageFact] = []
    waiting_periods: list[CoverageFact] = []
    sub_limits: list[CoverageFact] = []

    if matched_key:
        matched_category = db.execute(
            select(TreatmentCategory).where(TreatmentCategory.key == matched_key)
        ).scalar_one()
        items = (
            db.execute(
                select(PolicyCoverageItem).where(
                    PolicyCoverageItem.policy_document_id == policy_id,
                    PolicyCoverageItem.treatment_category_id == matched_category.id,
                )
            )
            .scalars()
            .all()
        )
        for item in items:
            if item.item_type == "excluded":
                exclusions.append(_to_fact(item))
            elif item.item_type == "waiting_period":
                waiting_periods.append(_to_fact(item))
            elif item.item_type == "sub_limit":
                sub_limits.append(_to_fact(item))

    sim_input = SimulationInput(
        bill_amount=payload.bill_amount,
        sum_insured=payload.sum_insured,
        deductible=payload.deductible,
        co_pay_pct=payload.co_pay_pct,
        policy_start_date=payload.policy_start_date,
        as_of_date=payload.as_of_date or date.today(),
        remaining_sum_insured=payload.remaining_sum_insured,
        room_rent_cap_pct=payload.room_rent_cap_pct,
        room_rent_per_day=payload.room_rent_per_day,
        exclusions=exclusions,
        waiting_periods=waiting_periods,
        sub_limits=sub_limits,
    )

    result = simulate_claim(sim_input)

    if matched_key is None:
        # Deterministic engine still ran — it just had no category-
        # specific facts to check. The trace must say so explicitly,
        # never silently proceed as if everything were confirmed-clear.
        result.has_unresolved_warning = True
        result.trace.insert(
            0,
            TraceStep(
                label="No matching category found",
                detail=(
                    f"We couldn't match {payload.scenario_text!r} to a specific coverage category for this "
                    "policy, so exclusions, waiting periods, and sub-limits for this treatment could not be "
                    "checked. This estimate only reflects your sum insured, deductible, and co-payment."
                ),
            ),
        )

    simulation = ClaimSimulation(
        user_id=current_user.id,
        policy_document_id=policy_id,
        treatment_category_id=matched_category.id if matched_category else None,
        scenario_text=payload.scenario_text,
        estimated_bill_amount=payload.bill_amount,
        room_type=payload.room_type,
        estimated_payable_amount=result.payable_amount,
        estimated_out_of_pocket=result.out_of_pocket,
        has_unresolved_warning=result.has_unresolved_warning,
        calculation_trace=[
            {
                "label": step.label,
                "detail": step.detail,
                "confidence_label": step.confidence_label,
                "source_page": step.source_page,
                "source_clause_excerpt": step.source_clause_excerpt,
            }
            for step in result.trace
        ],
    )
    db.add(simulation)
    db.commit()
    db.refresh(simulation)

    return SimulationResultOut(
        id=simulation.id,
        scenario_text=simulation.scenario_text,
        matched_category=matched_category.display_name if matched_category else None,
        estimated_bill_amount=simulation.estimated_bill_amount,
        estimated_payable_amount=simulation.estimated_payable_amount,
        estimated_out_of_pocket=simulation.estimated_out_of_pocket,
        has_unresolved_warning=simulation.has_unresolved_warning,
        calculation_trace=simulation.calculation_trace,
        created_at=simulation.created_at,
        feedback_matched_expectation=simulation.feedback_matched_expectation,
        feedback_comment=simulation.feedback_comment,
    )


def _get_owned_simulation_or_404(policy_id: uuid.UUID, simulation_id: uuid.UUID, db: Session, user: User) -> ClaimSimulation:
    simulation = db.execute(
        select(ClaimSimulation).where(
            ClaimSimulation.id == simulation_id,
            ClaimSimulation.policy_document_id == policy_id,
            ClaimSimulation.user_id == user.id,
        )
    ).scalar_one_or_none()
    if simulation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Simulation not found")
    return simulation


@router.post("/{simulation_id}/feedback", response_model=SimulationResultOut)
def submit_simulation_feedback(
    policy_id: uuid.UUID,
    simulation_id: uuid.UUID,
    payload: SimulationFeedbackIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SimulationResultOut:
    _get_owned_policy_or_404(policy_id, db, current_user)
    simulation = _get_owned_simulation_or_404(policy_id, simulation_id, db, current_user)

    simulation.feedback_matched_expectation = payload.matched_expectation
    simulation.feedback_comment = payload.comment
    simulation.feedback_submitted_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(simulation)

    category = (
        db.get(TreatmentCategory, simulation.treatment_category_id) if simulation.treatment_category_id else None
    )
    return SimulationResultOut(
        id=simulation.id,
        scenario_text=simulation.scenario_text,
        matched_category=category.display_name if category else None,
        estimated_bill_amount=simulation.estimated_bill_amount,
        estimated_payable_amount=simulation.estimated_payable_amount,
        estimated_out_of_pocket=simulation.estimated_out_of_pocket,
        has_unresolved_warning=simulation.has_unresolved_warning,
        calculation_trace=simulation.calculation_trace,
        created_at=simulation.created_at,
        feedback_matched_expectation=simulation.feedback_matched_expectation,
        feedback_comment=simulation.feedback_comment,
    )


@router.get("", response_model=list[SimulationResultOut])
def list_simulations(
    policy_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[SimulationResultOut]:
    _get_owned_policy_or_404(policy_id, db, current_user)
    simulations = (
        db.execute(
            select(ClaimSimulation)
            .where(ClaimSimulation.policy_document_id == policy_id, ClaimSimulation.user_id == current_user.id)
            .order_by(ClaimSimulation.created_at.desc())
        )
        .scalars()
        .all()
    )
    out = []
    for sim in simulations:
        category = db.get(TreatmentCategory, sim.treatment_category_id) if sim.treatment_category_id else None
        out.append(
            SimulationResultOut(
                id=sim.id,
                scenario_text=sim.scenario_text,
                matched_category=category.display_name if category else None,
                estimated_bill_amount=sim.estimated_bill_amount,
                estimated_payable_amount=sim.estimated_payable_amount,
                estimated_out_of_pocket=sim.estimated_out_of_pocket,
                has_unresolved_warning=sim.has_unresolved_warning,
                calculation_trace=sim.calculation_trace,
                created_at=sim.created_at,
                feedback_matched_expectation=sim.feedback_matched_expectation,
                feedback_comment=sim.feedback_comment,
            )
        )
    return out
