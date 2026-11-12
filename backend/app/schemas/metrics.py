from pydantic import BaseModel


class UploadFunnelOut(BaseModel):
    total_uploads: int
    by_status: dict[str, int]
    success_rate: float | None
    avg_minutes_to_ready: float | None
    stuck_in_processing: int


class ChatEngagementOut(BaseModel):
    total_sessions: int
    distinct_users: int
    avg_assistant_replies_per_session: float | None
    policies_with_at_least_one_chat: int
    chat_adoption_rate: float | None


class SimulatorEngagementOut(BaseModel):
    total_simulations: int
    distinct_users: int
    policies_with_at_least_one_simulation: int
    simulator_adoption_rate: float | None
    unresolved_warning_rate: float | None
    feedback_submission_rate: float | None
    feedback_matched_expectation_rate: float | None


class ConfidenceBreakdownOut(BaseModel):
    counts: dict[str, int]
    uncertain_rate: float | None


class ConfidenceDistributionOut(BaseModel):
    fields: ConfidenceBreakdownOut
    coverage_items: ConfidenceBreakdownOut


class MetricsOut(BaseModel):
    upload_to_decode_funnel: UploadFunnelOut
    chat_engagement: ChatEngagementOut
    simulator_engagement: SimulatorEngagementOut
    confidence_distribution: ConfidenceDistributionOut
