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

  uploadPolicy: (file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return request<PolicyDocument>("/policies", { method: "POST", body: formData });
  },
};
