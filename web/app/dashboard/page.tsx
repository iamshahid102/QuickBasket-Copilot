"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError, clearSession, currentRole, staffLogout, validateStaffSession } from "@/lib/api";

export default function DashboardPage() {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (currentRole() !== "staff") {
      router.replace("/");
      return;
    }
    const controller = new AbortController();
    validateStaffSession(controller.signal).then(() => {
      if (!controller.signal.aborted) setReady(true);
    }).catch((caught) => {
      if (controller.signal.aborted) return;
      if (caught instanceof ApiError && caught.status === 401) {
        clearSession();
        router.replace("/");
      } else {
        setError("Could not verify your session. Refresh to try again.");
      }
    });
    return () => controller.abort();
  }, [router]);

  async function signOut() {
    setReady(false);
    setError("");
    try {
      await staffLogout();
    } catch {
      sessionStorage.setItem("qb_login_notice", "Signed out locally. The server could not confirm logout.");
    }
    router.replace("/");
  }

  return (
    <main className="login-page">
      <section className="login-card">
        <p className="login-brand">QuickBasket</p>
        {ready && <h1 className="login-title">Support staff</h1>}
        {error && <p role="alert">{error}</p>}
        {ready || error ? (
          <button className="secondary-button" onClick={signOut}>Log out</button>
        ) : <p role="status">Checking session...</p>}
      </section>
    </main>
  );
}
