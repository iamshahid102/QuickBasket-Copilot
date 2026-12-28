"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError, approveRefundTicket, getStaffTickets, getTicket,
  rejectRefundTicket, replyTicket, setTicketStatus,
} from "@/lib/api";
import type { StaffTicket, TicketActionResult, TicketStatus } from "@/lib/types";

const moves: Record<TicketStatus, TicketStatus[]> = {
  open: ["in_progress", "waiting_on_customer", "resolved"],
  in_progress: ["waiting_on_customer", "resolved"],
  waiting_on_customer: ["in_progress", "resolved"],
  resolved: ["closed", "in_progress"],
  closed: [],
};

type Action = (signal: AbortSignal) => Promise<TicketActionResult>;

export default function TicketsPanel({ onExpired }: { onExpired: () => void }) {
  const [tickets, setTickets] = useState<StaffTicket[]>([]);
  const [selected, setSelected] = useState<StaffTicket | null>(null);
  const [lookup, setLookup] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const active = useRef<AbortController | null>(null);

  // Serialize actions and their refreshes so an old response cannot replace a new selection.
  const run = useCallback(async (id?: string, action?: Action) => {
    if (active.current) return;
    const controller = new AbortController();
    const { signal } = controller;
    active.current = controller;
    setBusy(true);
    setError("");
    setNotice("");
    if (!action) setSelected(null);
    try {
      if (action) {
        const result = await action(signal);
        if (signal.aborted) return;
        if (!result.ok) {
          setError(result.error);
          return;
        }
        setNotice("refund_id" in result
          ? "Refund " + result.refund_id + " paid: Rs " + result.amount.toLocaleString("en-US")
          : "status" in result ? id + " updated to " + result.status : id + " refund rejected.");
        setSelected(null);
      }
      if (!id || action) {
        if (action) setTickets([]);
        const data = await getStaffTickets(signal);
        if (signal.aborted) return;
        setTickets(data.tickets);
      }
      if (id) {
        const detail = await getTicket(id, signal);
        if (!signal.aborted) setSelected(detail);
      }
    } catch (caught) {
      if (signal.aborted) return;
      if (caught instanceof ApiError && caught.status === 401) return onExpired();
      setError(caught instanceof ApiError ? caught.detail : "Could not update the ticket desk.");
    } finally {
      if (!signal.aborted) {
        active.current = null;
        setBusy(false);
      }
    }
  }, [onExpired]);

  useEffect(() => {
    void run();
    return () => {
      active.current?.abort();
      active.current = null;
    };
  }, [run]);

  return (
    <section className="staff-panel desk" aria-labelledby="desk-heading">
      <header>
        <h1 id="desk-heading">Ticket desk</h1>
        <form onSubmit={(event) => {
          event.preventDefault();
          if (lookup.trim()) void run(lookup.trim().toUpperCase());
        }}>
          <input aria-label="Ticket ID" placeholder="T-0001" value={lookup}
            disabled={busy} onChange={(event) => setLookup(event.target.value)} />
          <button className="secondary-button" disabled={busy || !lookup.trim()}>Open</button>
        </form>
      </header>
      <div className="desk-layout">
        <aside aria-label="Open tickets">
          <div className="desk-heading">
            <h2>Open tickets ({tickets.length})</h2>
            <button className="secondary-button" disabled={busy}
              onClick={() => run()}>Refresh</button>
          </div>
          {!busy && !tickets.length && !error && <p>No open tickets.</p>}
          {tickets.map((item) => (
            <button className="desk-row" key={item.ticket_id} disabled={busy}
              aria-current={item.ticket_id === selected?.ticket_id ? "true" : undefined}
              onClick={() => run(item.ticket_id)}>
              <strong>{item.ticket_id}</strong>
              <span className={"priority " + item.priority}>{item.priority}</span>
              <span>{item.summary}</span>
              <small>{item.customer_id} &middot; {item.status.replaceAll("_", " ")}</small>
            </button>
          ))}
        </aside>
        <div className="desk-detail" key={selected?.ticket_id ?? "empty"}>
          {busy && <p role="status">Loading ticket data...</p>}
          {notice && <p role="status" className="desk-notice">{notice}</p>}
          {error && <p role="alert" className="form-error">{error}</p>}
          {selected ? (
            <TicketDetail key={selected.ticket_id} ticket={selected} busy={busy}
              change={(action) => run(selected.ticket_id, action)} />
          ) : !busy && !error && <p>Select an open ticket or enter its ID to view details.</p>}
        </div>
      </div>
    </section>
  );
}

type DetailProps = {
  ticket: StaffTicket;
  busy: boolean;
  change: (action: Action) => void;
};

function TicketDetail({ ticket, busy, change }: DetailProps) {
  const [reply, setReply] = useState("");
  const [status, setStatus] = useState<TicketStatus | "">("");
  const [reason, setReason] = useState("");
  const [rejecting, setRejecting] = useState(false);
  const id = ticket.ticket_id;
  const open = ticket.status !== "resolved" && ticket.status !== "closed";
  const fields = {
    Customer: ticket.customer_id, Order: ticket.order_id, Category: ticket.category,
    Priority: ticket.priority, Status: ticket.status, Reason: ticket.reason,
    Created: ticket.created_at, Updated: ticket.updated_at,
    "Chat summary": ticket.chat_summary, "Staff reply": ticket.staff_reply,
    "Internal note": ticket.internal_note,
  };

  return (
    <>
      <h2>{id} &middot; {ticket.summary}</h2>
      <dl className="desk-fields">
        {Object.entries(fields).map(([name, value]) => (
          <div key={name}><dt>{name}</dt><dd>{value || "None"}</dd></div>
        ))}
      </dl>
      {ticket.reason === "refund_review" && (
        <section className="desk-refund">
          <h3>Refund review</h3>
          <p>Item {ticket.sku} &middot; {ticket.refund_reason} &middot; Rs {ticket.amount?.toLocaleString("en-US")}</p>
          {open && (rejecting ? (
            <form onSubmit={(event) => {
              event.preventDefault();
              if (reason.trim()) change(signal => rejectRefundTicket(id, reason.trim(), signal));
            }}>
              <input aria-label="Reason for rejection" placeholder="Reason for rejection" required
                disabled={busy} value={reason} onChange={event => setReason(event.target.value)} />
              <button type="button" className="secondary-button" disabled={busy}
                onClick={() => setRejecting(false)}>Cancel</button>
              <button className="secondary-button reject" disabled={busy || !reason.trim()}>Confirm rejection</button>
            </form>
          ) : (
            <div className="refund-actions">
              <button className="secondary-button reject" disabled={busy}
                onClick={() => setRejecting(true)}>Reject refund</button>
              <button className="primary-button" disabled={busy}
                onClick={() => change(signal => approveRefundTicket(id, signal))}>Approve refund</button>
            </div>
          ))}
        </section>
      )}
      {moves[ticket.status].length > 0 && (
        <form onSubmit={event => {
          event.preventDefault();
          if (status) change(signal => setTicketStatus(id, status, signal));
        }}>
          <select aria-label="New status" disabled={busy} value={status}
            onChange={event => setStatus(event.target.value as TicketStatus)}>
            <option value="">Choose status</option>
            {moves[ticket.status].map(value => <option key={value} value={value}>{value.replaceAll("_", " ")}</option>)}
          </select>
          <button className="secondary-button" disabled={!status || busy}>Update status</button>
        </form>
      )}
      {open && (
        <form className="desk-reply" onSubmit={event => {
          event.preventDefault();
          if (reply.trim()) change(signal => replyTicket(id, reply.trim(), signal));
        }}>
          <label htmlFor="ticket-reply">Reply to customer</label>
          <textarea id="ticket-reply" rows={3} disabled={busy} value={reply}
            onChange={event => setReply(event.target.value)} />
          <button className="primary-button" disabled={!reply.trim() || busy}>Send reply</button>
        </form>
      )}
    </>
  );
}
