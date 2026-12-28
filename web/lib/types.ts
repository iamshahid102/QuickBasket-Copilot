/** Request and response types for the QuickBasket backend contract. */

export type LoginRequest = {
  customer_id: string;
  last4: string;
};

export type LoginResponse = {
  token: string;
  customer_id: string;
  name: string;
};

export type LogoutResponse = {
  ok: true;
};

export type ChatTicket = {
  ticket_id: string;
  status: string;
};

export type ChatRequest = {
  chat_id: string;
  message: string;
};

export type ChatResponse = {
  chat_id: string;
  reply: string;
  sources: string[];
  ticket: ChatTicket | null;
};

export type TicketSummary = {
  ticket_id: string;
  status: string;
  summary: string;
  order_id: string | null;
  staff_reply: string;
};

export type TicketsResponse = {
  tickets: TicketSummary[];
};

export type ApiErrorBody = {
  detail?: string;
};

export type UiMessage = {
  role: "user" | "assistant";
  text: string;
  sources: string[];
  ticket: ChatTicket | null;
};

export type LoginFormProps = {
  submitting: boolean;
  setSubmitting: (value: boolean) => void;
};

export type StaffLoginRequest = { password: string };
export type StaffLoginResponse = { token: string; name: "Support staff" };

export type StaffApproval = {
  tool: "issue_refund";
  order_id: string;
  sku: string;
  reason: string;
  amount: number;
  description: string;
};

export type StaffChatResponse = {
  chat_id: string;
  reply: string;
  tool_steps: string[];
  pending_approval: StaffApproval | null;
};

export type StaffDecisionRequest = {
  chat_id: string;
  decision: "approve" | "reject";
  reason: string;
};

export type StaffLogs = {
  summary: {
    messages_in: number;
    messages_out: number;
    tool_calls: number;
    tool_errors: number;
    blocked: number;
    refunds_approved: number;
    refunds_rejected: number;
    errors: number;
  };
  lines: string[];
};

export type TriageRequest = { message: string };

export type TriageResult = {
  category: string;
  priority: "low" | "normal" | "high" | "urgent";
  language: string;
  order_id: string | null;
  summary: string;
  needs_human: boolean;
};

export type TicketStatus = "open" | "in_progress" | "waiting_on_customer" | "resolved" | "closed";

export type StaffTicket = TicketSummary & {
  customer_id: string;
  category: string;
  priority: TriageResult["priority"];
  status: TicketStatus;
  reason: string;
  chat_summary: string;
  internal_note: string;
  created_at: string;
  updated_at: string;
  sku: string | null;
  amount: number | null;
  refund_reason: string | null;
};

export type TicketActionResult =
  | { ok: false; error: string }
  | { ok: true; ticket_id: string; status: TicketStatus }
  | { ok: true; refund_id: string; amount: number }
  | { ok: true };
