"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { ApiError, staffLogin } from "@/lib/api";
import type { LoginFormProps } from "@/lib/types";

export default function StaffLogin({ submitting, setSubmitting }: LoginFormProps) {
  const router = useRouter();
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) return;
    const form = event.currentTarget;
    const password = String(new FormData(form).get("password") ?? "");
    setSubmitting(true);
    setError("");
    try {
      await staffLogin(password);
      form.reset();
      router.replace("/dashboard");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Login failed. Please try again.");
      setSubmitting(false);
    }
  }

  return (
    <form className="login-form" onSubmit={submit}>
      <div className="field">
        <label htmlFor="staff-password">Staff password</label>
        <input id="staff-password" name="password" type="password"
          autoComplete="current-password" required disabled={submitting} />
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}
      <button className="primary-button" type="submit" disabled={submitting}>
        {submitting ? "Logging in..." : "Log in"}
      </button>
    </form>
  );
}
