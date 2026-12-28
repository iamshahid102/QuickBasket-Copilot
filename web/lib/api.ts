/** The only module in the web app that calls the QuickBasket backend. */

import type {
  ApiErrorBody,
  ChatRequest,
  ChatResponse,
  LoginRequest,
  LoginResponse,
  LogoutResponse,
  StaffChatResponse,
  StaffDecisionRequest,
  StaffLogs,
  StaffTicket,
  TicketActionResult,
  TicketStatus,
  TriageRequest,
  TriageResult,
  StaffLoginRequest,
  StaffLoginResponse,
  TicketsResponse,
} from "./types";

const DEFAULT_API_BASE_URL = "http://localhost:8000";

const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL || DEFAULT_API_BASE_URL
).replace(/\/+$/, "");

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

function authHeaders(token: string): Record<string, string> {
  return { Authorization: `Bearer ${token}` };
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "Could not reach the server. Please try again.");
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status}).`;
    try {
      const body = (await response.json()) as ApiErrorBody;
      if (typeof body.detail === "string" && body.detail.trim() !== "") {
        detail = body.detail;
      }
    } catch {
      // Keep the generic message when the error body is not JSON.
    }
    throw new ApiError(response.status, detail);
  }

  return (await response.json()) as T;
}

/** Log in with the customer ID and the last 4 phone digits (W1). */
export async function login(
  customerId: string,
  last4: string,
): Promise<LoginResponse> {
  const body: LoginRequest = { customer_id: customerId, last4 };
  return request<LoginResponse>("/api/login", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** End the current session token on the backend (W7). */
export async function logout(token: string): Promise<LogoutResponse> {
  return request<LogoutResponse>("/api/logout", {
    method: "POST",
    headers: authHeaders(token),
  });
}

/** Send one customer message in a chat (W2, W3, W4, W6). */
export async function sendChat(
  token: string,
  chatId: string,
  message: string,
): Promise<ChatResponse> {
  const body: ChatRequest = { chat_id: chatId, message };
  return request<ChatResponse>("/api/chat", {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(body),
  });
}

/** Load only the logged-in customer's tickets (W5). */
export async function getTickets(token: string): Promise<TicketsResponse> {
  return request<TicketsResponse>("/api/tickets", {
    method: "GET",
    headers: authHeaders(token),
  });
}

/** Storage selects a landing page only. FastAPI authorizes every request. */
export function currentRole(): "staff" | "customer" | null {
  const staff = sessionStorage.getItem("qb_staff_token");
  const customer = sessionStorage.getItem("qb_token");
  if (staff && customer) {
    clearSession();
    return null;
  }
  return staff ? "staff" : customer ? "customer" : null;
}

export function clearSession(): void {
  for (const key of ["qb_token", "qb_name", "qb_staff_token", "qb_staff_name"]) {
    sessionStorage.removeItem(key);
  }
}

export async function staffLogin(password: string): Promise<void> {
  const body: StaffLoginRequest = { password };
  const result = await request<StaffLoginResponse>("/api/staff/login", {
    method: "POST",
    body: JSON.stringify(body),
  });
  clearSession();
  sessionStorage.setItem("qb_staff_token", result.token);
  sessionStorage.setItem("qb_staff_name", result.name);
}

async function staffRequest<T>(path: string, init: RequestInit): Promise<T> {
  const token = sessionStorage.getItem("qb_staff_token");
  if (!token || currentRole() !== "staff") throw new ApiError(401, "Please log in.");
  return request<T>(path, { ...init, headers: authHeaders(token), cache: "no-store" });
}

export async function validateStaffSession(signal: AbortSignal): Promise<void> {
  await getStaffTickets(signal);
}

export function sendStaffMessage(
  chatId: string, message: string, signal: AbortSignal,
): Promise<StaffChatResponse> {
  const body: ChatRequest = { chat_id: chatId, message };
  return staffRequest("/api/staff/chat", {
    method: "POST",
    body: JSON.stringify(body),
    signal,
  });
}

export async function staffLogout(): Promise<void> {
  const token = sessionStorage.getItem("qb_staff_token");
  try {
    if (token) {
      await request<LogoutResponse>("/api/staff/logout", {
        method: "POST",
        headers: authHeaders(token),
      });
    }
  } finally {
    clearSession();
  }
}

export function sendStaffDecision(
  chatId: string,
  decision: StaffDecisionRequest["decision"],
  reason: string,
  signal: AbortSignal,
): Promise<StaffChatResponse> {
  const body: StaffDecisionRequest = { chat_id: chatId, decision, reason };
  return staffRequest("/api/staff/chat/approval", {
    method: "POST",
    body: JSON.stringify(body),
    signal,
  });
}

export function getLogs(last: number, signal: AbortSignal): Promise<StaffLogs> {
  return staffRequest(`/api/staff/logs?last=${last}`, { signal });
}

export function triageMessage(message: string, signal: AbortSignal): Promise<TriageResult> {
  const body: TriageRequest = { message };
  return staffRequest("/api/staff/triage", {
    method: "POST",
    body: JSON.stringify(body),
    signal,
  });
}

const staffTicketsPath = "/api/staff/tickets";

export function getStaffTickets(signal: AbortSignal): Promise<{ tickets: StaffTicket[] }> {
  return staffRequest(staffTicketsPath, { signal });
}

function ticketPath(id: string): string {
  return staffTicketsPath + "/" + encodeURIComponent(id);
}

export function getTicket(id: string, signal: AbortSignal): Promise<StaffTicket> {
  return staffRequest(ticketPath(id), { signal });
}

function changeTicket(
  id: string, action: string, signal: AbortSignal,
  body?: { text: string } | { status: TicketStatus } | { reason: string },
): Promise<TicketActionResult> {
  return staffRequest(ticketPath(id) + "/" + action, {
    method: "POST", body: JSON.stringify(body), signal,
  });
}

export function replyTicket(id: string, text: string, signal: AbortSignal) {
  return changeTicket(id, "reply", signal, { text });
}

export function setTicketStatus(id: string, status: TicketStatus, signal: AbortSignal) {
  return changeTicket(id, "status", signal, { status });
}

export function approveRefundTicket(id: string, signal: AbortSignal) {
  return changeTicket(id, "approve-refund", signal);
}

export function rejectRefundTicket(id: string, reason: string, signal: AbortSignal) {
  return changeTicket(id, "reject-refund", signal, { reason });
}
