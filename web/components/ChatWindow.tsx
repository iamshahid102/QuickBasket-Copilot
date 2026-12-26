"use client";

import { useRef, useState, type FormEvent } from "react";
import { ApiError, sendChat } from "@/lib/api";
import type { UiMessage } from "@/lib/types";
import MessageList from "./MessageList";

type ChatWindowProps = {
  token: string;
  customerName: string;
};

/** Conversation and composer for the logged-in customer (W2). */
export default function ChatWindow({ token, customerName }: ChatWindowProps) {
  const [chatId] = useState(() => crypto.randomUUID());
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const sendingRef = useRef(false);

  async function sendMessage(text: string) {
    const trimmed = text.trim();
    if (!trimmed || sendingRef.current) {
      return;
    }

    sendingRef.current = true;
    setSending(true);
    setError("");
    setDraft("");
    setMessages((current) => [
      ...current,
      { role: "user", text: trimmed, sources: [], ticket: null },
    ]);

    try {
      const response = await sendChat(token, chatId, trimmed);
      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          text: response.reply,
          sources: response.sources,
          ticket: response.ticket,
        },
      ]);
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(caught.detail || "Something went wrong. Please try again.");
      } else {
        setError("Something went wrong. Please try again.");
      }
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void sendMessage(draft);
  }

  const greeting = customerName
    ? `Welcome, ${customerName}!`
    : "Welcome to QuickBasket Support!";

  return (
    <main className="chat-page">
      <header className="chat-header">
        <p className="chat-brand">QuickBasket</p>
        <h1 className="chat-title">Customer support</h1>
      </header>

      <section
        className="chat-conversation"
        aria-label="Conversation"
        aria-live="polite"
      >
        {messages.length === 0 ? (
          <div className="chat-empty">
            <p className="chat-greeting">{greeting}</p>
            <p className="chat-hint">
              Ask about orders, delivery, products or refunds.
            </p>
          </div>
        ) : (
          <MessageList messages={messages} />
        )}
        {sending ? (
          <p className="typing-note" role="status">
            typing…
          </p>
        ) : null}
      </section>

      {error ? (
        <p className="chat-error" role="alert">
          {error}
        </p>
      ) : null}

      <form className="chat-composer" onSubmit={handleSubmit}>
        <label className="sr-only" htmlFor="chat-message">
          Message
        </label>
        <input
          id="chat-message"
          name="message"
          type="text"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          placeholder="Type your message..."
          autoComplete="off"
        />
        <button
          className="primary-button send-button"
          type="submit"
          disabled={sending}
        >
          Send
        </button>
      </form>
    </main>
  );
}
