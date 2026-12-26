"use client";

import { useCallback, useRef, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { ApiError, logout, sendChat } from "@/lib/api";
import type { UiMessage } from "@/lib/types";
import MessageList from "./MessageList";
import MyTickets from "./MyTickets";

const TOKEN_KEY = "qb_token";
const NAME_KEY = "qb_name";
const NOTICE_KEY = "qb_login_notice";
const SESSION_EXPIRED_MESSAGE =
  "Your session has expired. Please log in again.";
const HANDOVER_MESSAGE = "I want to talk to a person";

type ChatWindowProps = {
  token: string;
  customerName: string;
};

type ChatView = "chat" | "tickets";

/** Conversation, composer and My tickets view for the customer (W2-W7). */
export default function ChatWindow({ token, customerName }: ChatWindowProps) {
  const router = useRouter();
  const [chatId, setChatId] = useState(() => crypto.randomUUID());
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [view, setView] = useState<ChatView>("chat");
  const [loggingOut, setLoggingOut] = useState(false);
  const sendingRef = useRef(false);

  const handleUnauthorized = useCallback(() => {
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(NAME_KEY);
    sessionStorage.setItem(NOTICE_KEY, SESSION_EXPIRED_MESSAGE);
    setMessages([]);
    setDraft("");
    setError("");
    setView("chat");
    router.replace("/");
  }, [router]);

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
        if (caught.status === 401) {
          handleUnauthorized();
          return;
        }
        if (caught.status === 429) {
          setError(
            caught.detail ||
              "Too many messages. Please wait a few minutes and try again.",
          );
        } else if (caught.status === 0) {
          setError("Could not reach the server. Please try again.");
        } else if (caught.status >= 500) {
          setError("Something went wrong on our side. Please try again.");
        } else {
          setError(caught.detail || "Something went wrong. Please try again.");
        }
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

  function handleTalkToPerson() {
    void sendMessage(HANDOVER_MESSAGE);
  }

  function handleNewChat() {
    setMessages([]);
    setDraft("");
    setError("");
    setChatId(crypto.randomUUID());
    setView("chat");
  }

  async function handleLogout() {
    if (loggingOut) {
      return;
    }
    setLoggingOut(true);
    try {
      await logout(token);
    } catch {
      // The local session is still cleared when the server call fails (W7).
    } finally {
      sessionStorage.removeItem(TOKEN_KEY);
      sessionStorage.removeItem(NAME_KEY);
      sessionStorage.removeItem(NOTICE_KEY);
      setMessages([]);
      setDraft("");
      setError("");
      setView("chat");
      setLoggingOut(false);
      router.replace("/");
    }
  }

  const greeting = customerName
    ? `Welcome, ${customerName}!`
    : "Welcome to QuickBasket Support!";

  return (
    <main className="chat-page">
      <header className="chat-header">
        <div className="chat-header-row">
          <div>
            <p className="chat-brand">QuickBasket</p>
            <h1 className="chat-title">
              {view === "tickets" ? "My tickets" : "Customer support"}
            </h1>
            {customerName ? (
              <p className="chat-customer">{customerName}</p>
            ) : null}
          </div>
          <div className="chat-actions">
            {view === "chat" ? (
              <button
                type="button"
                className="secondary-button"
                onClick={() => setView("tickets")}
              >
                My tickets
              </button>
            ) : null}
            <button
              type="button"
              className="secondary-button"
              onClick={handleNewChat}
              disabled={sending}
            >
              New chat
            </button>
            <button
              type="button"
              className="secondary-button"
              onClick={() => void handleLogout()}
              disabled={loggingOut}
            >
              {loggingOut ? "Logging out..." : "Log out"}
            </button>
          </div>
        </div>
      </header>

      {view === "tickets" ? (
        <MyTickets
          token={token}
          onBack={() => setView("chat")}
          onUnauthorized={handleUnauthorized}
        />
      ) : (
        <>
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

          <div className="chat-footer">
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
            <button
              type="button"
              className="secondary-button talk-button"
              onClick={handleTalkToPerson}
              disabled={sending}
            >
              Talk to a person
            </button>
          </div>
        </>
      )}
    </main>
  );
}
