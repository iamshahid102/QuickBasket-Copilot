"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { ApiError, login } from "@/lib/api";

const TOKEN_KEY = "qb_token";
const NAME_KEY = "qb_name";
const NOTICE_KEY = "qb_login_notice";

/** Login form for the customer web chat (W1). */
export default function LoginForm() {
  const router = useRouter();
  const [customerId, setCustomerId] = useState("");
  const [last4, setLast4] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const notice = sessionStorage.getItem(NOTICE_KEY);
    if (notice) {
      sessionStorage.removeItem(NOTICE_KEY);
      setError(notice);
    }
    if (sessionStorage.getItem(TOKEN_KEY)) {
      router.replace("/chat");
    }
  }, [router]);

  function handleLast4Change(value: string) {
    setLast4(value.replace(/\D/g, "").slice(0, 4));
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) {
      return;
    }

    setSubmitting(true);
    setError("");

    try {
      const result = await login(customerId.trim(), last4);
      sessionStorage.setItem(TOKEN_KEY, result.token);
      sessionStorage.setItem(NAME_KEY, result.name);
      router.replace("/chat");
    } catch (caught) {
      if (caught instanceof ApiError) {
        if (caught.status === 401) {
          setError("Wrong customer ID or digits.");
        } else if (caught.status === 429) {
          setError(
            caught.detail || "Too many tries. Try again in 10 minutes.",
          );
        } else {
          setError(caught.detail || "Login failed. Please try again.");
        }
      } else {
        setError("Something went wrong. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form className="login-form" onSubmit={handleSubmit} noValidate>
      <div className="field">
        <label htmlFor="customer-id">Customer ID</label>
        <input
          id="customer-id"
          name="customer_id"
          type="text"
          value={customerId}
          onChange={(event) => setCustomerId(event.target.value)}
          placeholder="C-101"
          autoComplete="username"
          autoCapitalize="characters"
          spellCheck={false}
          disabled={submitting}
        />
      </div>

      <div className="field">
        <label htmlFor="last4">Last 4 digits of phone</label>
        <input
          id="last4"
          name="last4"
          type="text"
          inputMode="numeric"
          pattern="[0-9]*"
          maxLength={4}
          value={last4}
          onChange={(event) => handleLast4Change(event.target.value)}
          placeholder="4567"
          autoComplete="off"
          spellCheck={false}
          disabled={submitting}
        />
      </div>

      {error ? (
        <p className="form-error" role="alert">
          {error}
        </p>
      ) : null}

      <button className="primary-button" type="submit" disabled={submitting}>
        {submitting ? "Logging in..." : "Log in"}
      </button>
    </form>
  );
}
