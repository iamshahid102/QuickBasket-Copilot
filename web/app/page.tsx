"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import LoginForm from "@/components/LoginForm";
import StaffLogin from "@/components/StaffLogin";
import { currentRole } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [staff, setStaff] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const role = currentRole();
    if (role) router.replace(role === "staff" ? "/dashboard" : "/chat");
  }, [router]);

  return (
    <main className="login-page">
      <section className="login-card" aria-labelledby="login-title">
        <p className="login-brand">
          <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
            <rect width="32" height="32" rx="10" fill="currentColor" />
            <g fill="none" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M6 14h20M8 14l2 10h12l2-10M11 14l4-6M21 14l-4-6M14 18v2M18 18v2" />
            </g>
          </svg>
          QuickBasket
        </p>
        <div className="login-modes" role="group" aria-label="Log in as">
          <button type="button" aria-pressed={!staff} disabled={busy} onClick={() => setStaff(false)}>
            Customer
          </button>
          <button type="button" aria-pressed={staff} disabled={busy} onClick={() => setStaff(true)}>
            Staff
          </button>
        </div>
        <h1 className="login-title" id="login-title">
          {staff ? "Staff copilot" : "Customer support chat"}
        </h1>
        <p className="login-hint">
          {staff
            ? "Enter your staff password to open the support dashboard."
            : "Log in with your customer ID and the last 4 digits of your phone number."}
        </p>
        {staff ? (
          <StaffLogin submitting={busy} setSubmitting={setBusy} />
        ) : (
          <LoginForm submitting={busy} setSubmitting={setBusy} />
        )}
      </section>
    </main>
  );
}
