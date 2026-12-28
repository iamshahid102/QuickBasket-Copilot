"use client";

import StaffChat from "./StaffChat";

type Props = { onLogout: () => void; onExpired: () => void };

export default function StaffDashboard({ onLogout, onExpired }: Props) {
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
            <button aria-current="page">Chat</button>
            {["Logs", "Triage", "Tickets"].map((name) => (
              <button key={name} disabled>{name}</button>
            ))}
          </nav>
          <div className="staff-account">
            <span>Support staff<small>Connected</small></span>
            <button className="secondary-button" onClick={onLogout}>Log out</button>
          </div>
        </div>
      </header>
      <StaffChat onExpired={onExpired} />
    </main>
  );
}
