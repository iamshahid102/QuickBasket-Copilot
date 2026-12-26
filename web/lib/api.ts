/** The only module in the web app that calls the QuickBasket backend. */

import type {
  ApiErrorBody,
  ChatRequest,
  ChatResponse,
  LoginRequest,
  LoginResponse,
  LogoutResponse,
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
