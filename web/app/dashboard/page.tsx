"use client";

import StaffDashboard from "@/components/StaffDashboard";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError, clearSession, currentRole, staffLogout, validateStaffSession } from "@/lib/api";

export default function DashboardPage() {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const [retry, setRetry] = useState(0);
  const [error, setError] = useState("");

  const expire = useCallback(() => {
    clearSession();
    setReady(false);
    sessionStorage.setItem("qb_login_notice", "Your session has expired. Please log in again.");
    router.replace("/");
  }, [router]);

  useEffect(() => {
    setReady(false);
    // A Back/Forward cache restore must revalidate before displaying private data.
    function hidePage() {
      setReady(false);
    }
    function restore(event: PageTransitionEvent) {
      if (event.persisted) window.location.reload();
    }
    window.addEventListener("pagehide", hidePage);
    window.addEventListener("pageshow", restore);
    return () => {
      window.removeEventListener("pagehide", hidePage);
      window.removeEventListener("pageshow", restore);
    };
  }, []);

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
        expire();
      } else {
        setError("Could not verify your session. Check your connection and try again.");
      }
    });
    return () => controller.abort();
  }, [expire, router, retry]);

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

  if (ready) return <StaffDashboard onLogout={signOut} onExpired={expire} />;

  return (
    <main className="login-page">
      <section className="login-card">
        <p className="login-brand">QuickBasket</p>
        {error && <p role="alert">{error}</p>}
        {error ? (
          <div className="chat-actions">
            <button className="secondary-button" onClick={() => {
              setError("");
              setRetry(count => count + 1);
            }}>Retry</button>
            <button className="secondary-button" onClick={signOut}>Log out</button>
          </div>
        ) : <p role="status">Checking session...</p>}
      </section>
    </main>
  );
}
