const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const TOKEN_KEY = "policylens_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  window.localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(options.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: response.statusText }));
    throw new ApiError(response.status, body.detail ?? "Request failed");
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export interface OTPRequestResponse {
  message: string;
  debug_code?: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface PolicyDocument {
  id: string;
  file_type: string;
  insurer_name: string | null;
  plan_name: string | null;
  policy_number: string | null;
  policy_type: string;
  policy_start_date: string | null;
  policy_end_date: string | null;
  status: "uploaded" | "processing" | "ready" | "failed";
  extraction_confidence_overall: number | null;
  created_at: string;
}

export type ConfidenceLabel = "confirmed" | "conditional" | "uncertain";

export interface PolicyField {
  id: string;
  field_key: string;
  field_value: string;
  confidence_label: ConfidenceLabel;
  source_page: number | null;
  source_clause_excerpt: string | null;
}

export type CoverageItemType = "covered" | "excluded" | "waiting_period" | "sub_limit" | "claim_condition";

export interface PolicyCoverageItem {
  id: string;
  item_type: CoverageItemType;
  category: string;
  description: string;
  // waiting_period_value/unit are what the source clause actually
  // says (e.g. 24 + "months") — prefer these for display. days is a
  // derived convenience computed deterministically by the backend
  // (app/services/unit_conversion.py), not from the LLM's own math.
  waiting_period_value: number | null;
  waiting_period_unit: "days" | "months" | "years" | null;
  waiting_period_days: number | null;
  sub_limit_amount: number | null;
  confidence_label: ConfidenceLabel;
  source_page: number | null;
  source_clause_excerpt: string | null;
}

export interface PolicyDecoded {
  fields: PolicyField[];
  coverage_items: PolicyCoverageItem[];
}

export interface ChatCitation {
  source_page: number | null;
  source_clause_excerpt: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  confidence_label: ConfidenceLabel | null;
  citations: ChatCitation[];
  created_at: string;
}

export interface SimulationRequest {
  scenario_text: string;
  bill_amount: string;
  sum_insured: string;
  deductible?: string;
  co_pay_pct?: string;
  policy_start_date?: string | null;
  room_rent_cap_pct?: string | null;
  room_rent_per_day?: string | null;
  room_type?: string | null;
}

export interface SimulationTraceStep {
  label: string;
  detail: string;
  confidence_label: ConfidenceLabel | null;
  source_page: number | null;
  source_clause_excerpt: string | null;
}

export interface SimulationResult {
  id: string;
  scenario_text: string;
  matched_category: string | null;
  estimated_bill_amount: string;
  estimated_payable_amount: string;
  estimated_out_of_pocket: string;
  has_unresolved_warning: boolean;
  calculation_trace: SimulationTraceStep[];
  created_at: string;
  feedback_matched_expectation: boolean | null;
  feedback_comment: string | null;
}

export interface SimulationFeedback {
  matched_expectation: boolean;
  comment?: string | null;
}

export const api = {
  requestOtp: (phoneNumber: string) =>
    request<OTPRequestResponse>("/auth/otp/request", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ phone_number: phoneNumber }),
    }),

  verifyOtp: (phoneNumber: string, code: string) =>
    request<TokenResponse>("/auth/otp/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ phone_number: phoneNumber, code }),
    }),

  listPolicies: () => request<PolicyDocument[]>("/policies"),

  getPolicy: (id: string) => request<PolicyDocument>(`/policies/${id}`),

  getDecodedPolicy: (id: string) => request<PolicyDecoded>(`/policies/${id}/decoded`),

  listChatMessages: (policyId: string) => request<ChatMessage[]>(`/policies/${policyId}/chat/messages`),

  askPolicyQuestion: (policyId: string, question: string) =>
    request<ChatMessage>(`/policies/${policyId}/chat/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    }),

  uploadPolicy: (file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return request<PolicyDocument>("/policies", { method: "POST", body: formData });
  },

  runSimulation: (policyId: string, payload: SimulationRequest) =>
    request<SimulationResult>(`/policies/${policyId}/simulate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  listSimulations: (policyId: string) => request<SimulationResult[]>(`/policies/${policyId}/simulate`),

  submitSimulationFeedback: (policyId: string, simulationId: string, feedback: SimulationFeedback) =>
    request<SimulationResult>(`/policies/${policyId}/simulate/${simulationId}/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(feedback),
    }),
};
