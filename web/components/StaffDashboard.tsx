"use client";

import { useEffect, useState } from "react";
import LogsPanel from "./LogsPanel";
import TriagePanel from "./TriagePanel";
import TicketsPanel from "./TicketsPanel";
import StaffChat from "./StaffChat";

const tabs = ["Chat", "Logs", "Triage", "Tickets"] as const;
type Tab = typeof tabs[number];

type Props = { onLogout: () => void; onExpired: () => void };

export default function StaffDashboard({ onLogout, onExpired }: Props) {
  const [tab, setTab] = useState<Tab>("Chat");
  const [online, setOnline] = useState(true);

  useEffect(() => {
    const update = () => setOnline(navigator.onLine);
    update();
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);

  return (
    <main className="staff-workspace">
      <header className="staff-header">
        <div className="staff-bar">
          <div className="login-brand">
            <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
              <rect width="32" height="32" rx="10" fill="currentColor" />
              <path d="M6 14h20M8 14l2 10h12l2-10M11 14l4-6M21 14l-4-6M14 18v2M18 18v2"
                fill="none" stroke="white" strokeWidth="2" strokeLinecap="round" />
            </svg>
            QuickBasket
          </div>
          <nav aria-label="Staff tools">
            {tabs.map((name) => (
              <button key={name}
                aria-current={tab === name ? "page" : undefined}
                onClick={() => setTab(name)}>
                {name}
              </button>
            ))}
          </nav>
          <div className="staff-account">
            <span>Support staff<small role="status" className={online ? "" : "offline"}>
              {online ? "Online" : "Offline"}
            </small></span>
            <button className="secondary-button" onClick={onLogout}>Log out</button>
          </div>
        </div>
      </header>
      <StaffChat visible={tab === "Chat"} onExpired={onExpired} />
      {tab === "Logs" && <LogsPanel onExpired={onExpired} />}
      {tab === "Tickets" && <TicketsPanel onExpired={onExpired} />}
      <TriagePanel visible={tab === "Triage"} onExpired={onExpired} />
    </main>
  );
}
