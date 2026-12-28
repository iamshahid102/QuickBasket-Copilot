"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, sendStaffDecision, sendStaffMessage } from "@/lib/api";
import ApprovalCard from "./ApprovalCard";
import type { StaffChatResponse, StaffDecisionRequest } from "@/lib/types";

type Props = { onExpired: () => void };
type Turn = { message: string; result?: StaffChatResponse; error?: string };

export default function StaffChat({ onExpired, visible }: Props & { visible: boolean }) {
  const [chatId, setChatId] = useState(() => crypto.randomUUID());

  return (
    <section hidden={!visible} className="staff-chat" aria-labelledby="copilot-title">
      <header>
        <h1 id="copilot-title">Support copilot</h1>
        <button className="secondary-button" onClick={() => setChatId(crypto.randomUUID())}>
          <span aria-hidden="true">+ </span>New chat
        </button>
      </header>
      <Conversation key={chatId} chatId={chatId} onExpired={onExpired} />
    </section>
  );
}

/** A new chat unmounts this conversation and cancels its pending request. */
function Conversation({ chatId, onExpired }: Props & { chatId: string }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [deciding, setDeciding] = useState(false);
  const active = useRef<AbortController | null>(null);
  const history = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const last = turns.at(-1);
  const sending = !!last && !last.result && !last.error;
  const waiting = !!last?.result?.pending_approval;

  useEffect(() => () => active.current?.abort(), []);

  useEffect(() => {
    const list = history.current;
    if (list) list.scrollTop = list.scrollHeight;
    if (!sending && !waiting) input.current?.focus();
  }, [turns, sending, waiting]);

  async function decide(decision: StaffDecisionRequest["decision"], reason: string) {
    if (!last?.result?.pending_approval || active.current) return;
    const previous = last.result;
    const controller = new AbortController();
    active.current = controller;
    setDeciding(true);
    const earlier = turns.slice(0, -1);
    setTurns([...earlier, { ...last, error: undefined }]);
    try {
      const next = await sendStaffDecision(chatId, decision, reason, controller.signal);
      if (controller.signal.aborted) return;
      if (next.chat_id !== chatId) throw new Error("Unexpected chat");
      const result = { ...next, tool_steps: [...previous.tool_steps, ...next.tool_steps] };
      setTurns([...earlier, { message: last.message, result }]);
    } catch (caught) {
      if (controller.signal.aborted) return;
      if (caught instanceof ApiError && caught.status === 401) {
        onExpired();
        return;
      }
      const conflict = caught instanceof ApiError && caught.status === 409;
      const result = conflict ? { ...previous, pending_approval: null } : previous;
      const error = caught instanceof ApiError ? caught.detail : "Could not confirm the decision.";
      setTurns([...earlier, { message: last.message, result, error }]);
    } finally {
      active.current = null;
      if (!controller.signal.aborted) setDeciding(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const message = draft.trim();
    if (!message || active.current || waiting) return;
    const controller = new AbortController();
    active.current = controller;
    setDraft("");
    setTurns([...turns, { message }]);
    try {
      const result = await sendStaffMessage(chatId, message, controller.signal);
      if (controller.signal.aborted) return;
      if (result.chat_id !== chatId) throw new Error("Unexpected chat");
      setTurns([...turns, { message, result }]);
    } catch (caught) {
      if (controller.signal.aborted) return;
      if (caught instanceof ApiError && caught.status === 401) {
        onExpired();
        return;
      }
      const error = caught instanceof ApiError ? caught.detail : "Could not send. Please try again.";
      setTurns([...turns, { message, error }]);
      setDraft(message);
    } finally {
      active.current = null;
    }
  }

  return (
    <>
      <div ref={history} role="log" aria-label="Conversation" className="staff-history">
        {!turns.length && (
          <div className="staff-intro">
            <svg width="56" height="56" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M6 5h12a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3h-8l-5 3v-3a3 3 0 0 1-2-3V8a3 3 0 0 1 3-3Z M8 10h8M8 13h5"
                fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" strokeLinecap="round" />
            </svg>
            <h2>How can I help?</h2>
            <p>Look up an order, check a product or review a refund.</p>
          </div>
        )}
        {turns.map(({ message, result, error }, index) => (
          <article className="staff-turn" key={index}>
            <div className="message-bubble message-bubble-user">{message}</div>
            {error && <p role="alert" className="form-error">{error}</p>}
            {!!result?.tool_steps.length && (
              <ol className="staff-steps" aria-label="Tool steps">
                {result.tool_steps.map((step, i) => <li key={i}><code>{step}</code></li>)}
              </ol>
            )}
            {result?.pending_approval ? (
              <ApprovalCard
                key={result.pending_approval.order_id + ":" + result.pending_approval.sku}
                approval={result.pending_approval}
                busy={deciding}
                onDecision={decide}
              />
            ) : result && !error && (
              <div className="message-bubble message-bubble-assistant">
                {result.reply.trim() || "No reply received. Please try again."}
              </div>
            )}
          </article>
        ))}
        {sending && <p className="typing-note" role="status">Copilot is working...</p>}
      </div>
      <form className="chat-composer" onSubmit={submit}>
        <input ref={input} aria-label="Message copilot" placeholder="Ask about an order, product or refund"
          value={draft} onChange={(event) => setDraft(event.target.value)}
          disabled={sending || waiting} autoComplete="off" />
        <button className="primary-button send-button" disabled={sending || waiting}>Send</button>
      </form>
    </>
  );
}
