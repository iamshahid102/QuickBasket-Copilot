"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, triageMessage } from "@/lib/api";
import type { TriageResult } from "@/lib/types";

type Props = { visible: boolean; onExpired: () => void };

export default function TriagePanel({ visible, onExpired }: Props) {
  const [message, setMessage] = useState("");
  const [result, setResult] = useState<TriageResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const active = useRef<AbortController | null>(null);

  useEffect(() => () => active.current?.abort(), []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!message.trim() || active.current) return;
    const request = new AbortController();
    active.current = request;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const data = await triageMessage(message.trim(), request.signal);
      if (!request.signal.aborted) setResult(data);
    } catch (caught) {
      if (request.signal.aborted) return;
      if (caught instanceof ApiError && caught.status === 401) return onExpired();
      setError(caught instanceof ApiError ? caught.detail : "Triage failed. Please try again.");
    } finally {
      active.current = null;
      if (!request.signal.aborted) setBusy(false);
    }
  }

  return (
    <section className="staff-panel" hidden={!visible} aria-labelledby="triage-title">
      <header><h1 id="triage-title">Message triage</h1></header>
      <div className="triage-layout">
        <form className="field" onSubmit={submit}>
          <label htmlFor="triage-message">Customer message</label>
          <textarea id="triage-message" rows={7} disabled={busy} value={message}
            placeholder="Paste a customer message here"
            onChange={(event) => {
              setMessage(event.target.value);
              setResult(null);
              setError("");
            }} />
          <small>This check does not create a ticket.</small>
          <button className="primary-button" disabled={busy || !message.trim()}>
            {busy ? "Checking..." : "Triage"}
          </button>
          {error && <p className="form-error" role="alert">{error}</p>}
        </form>
        <div className="triage-results" aria-live="polite">
          <h2>Triage result</h2>
          {result ? (
            <dl>
              <div><dt>Category</dt><dd>{result.category.replaceAll("_", " ")}</dd></div>
              <div><dt>Priority</dt><dd>{result.priority}</dd></div>
              <div><dt>Language</dt><dd>{result.language.replaceAll("_", " ")}</dd></div>
              <div><dt>Order ID</dt><dd>{result.order_id ?? "none"}</dd></div>
              <div><dt>Needs human</dt><dd>{result.needs_human ? "Yes" : "No"}</dd></div>
              <div><dt>Summary</dt><dd>{result.summary}</dd></div>
            </dl>
          ) : <p>{busy ? "Checking the message..." : "Submit a message to see its priority and routing details."}</p>}
        </div>
      </div>
    </section>
  );
}
