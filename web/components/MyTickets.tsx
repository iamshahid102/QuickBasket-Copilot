"use client";

import { useEffect, useState } from "react";
import { ApiError, getTickets } from "@/lib/api";
import type { TicketSummary } from "@/lib/types";

type MyTicketsProps = {
  token: string;
  onBack: () => void;
  onUnauthorized: () => void;
};

/** List the logged-in customer's tickets with status and staff reply (W5). */
export default function MyTickets({
  token,
  onBack,
  onUnauthorized,
}: MyTicketsProps) {
  const [tickets, setTickets] = useState<TicketSummary[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refreshCount, setRefreshCount] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");

    getTickets(token)
      .then((response) => {
        if (!active) {
          return;
        }
        setTickets(response.tickets);
      })
      .catch((caught) => {
        if (!active) {
          return;
        }
        if (caught instanceof ApiError) {
          if (caught.status === 401) {
            onUnauthorized();
            return;
          }
          if (caught.status === 0) {
            setError("Could not reach the server. Please try again.");
          } else {
            setError(
              caught.detail || "Could not load tickets. Please try again.",
            );
          }
        } else {
          setError("Could not load tickets. Please try again.");
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [token, refreshCount, onUnauthorized]);

  return (
    <section className="tickets-panel" aria-label="My tickets">
      <div className="tickets-toolbar">
        <button type="button" className="secondary-button" onClick={onBack}>
          Back to chat
        </button>
        <button
          type="button"
          className="secondary-button"
          onClick={() => setRefreshCount((count) => count + 1)}
          disabled={loading}
        >
          Refresh
        </button>
      </div>

      {error ? (
        <p className="tickets-error" role="alert">
          {error}
        </p>
      ) : null}

      {loading && tickets === null ? (
        <p className="tickets-loading">Loading tickets...</p>
      ) : null}

      {!loading && !error && tickets !== null && tickets.length === 0 ? (
        <p className="tickets-empty">No tickets yet.</p>
      ) : null}

      {tickets !== null && tickets.length > 0 ? (
        <ul className="tickets-list">
          {tickets.map((ticket) => (
            <li key={ticket.ticket_id} className="ticket-card">
              <div className="ticket-head">
                <span className="ticket-id">{ticket.ticket_id}</span>
                <span className="ticket-status">{ticket.status}</span>
              </div>
              <p className="ticket-summary">{ticket.summary}</p>
              <div className="ticket-reply">
                <p className="ticket-reply-label">Staff reply</p>
                <p className="ticket-reply-text">
                  {ticket.staff_reply.trim()
                    ? ticket.staff_reply
                    : "No reply yet."}
                </p>
              </div>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
