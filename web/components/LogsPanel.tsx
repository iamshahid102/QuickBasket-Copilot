"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, getLogs } from "@/lib/api";
import type { StaffLogs } from "@/lib/types";

const labels: Record<keyof StaffLogs["summary"], string> = {
  messages_in: "Messages in",
  messages_out: "Messages out",
  tool_calls: "Tool calls",
  tool_errors: "Tool errors",
  blocked: "Blocked",
  refunds_approved: "Refunds approved",
  refunds_rejected: "Refunds rejected",
  errors: "Errors",
};

export default function LogsPanel({ onExpired }: { onExpired: () => void }) {
  const [logs, setLogs] = useState<StaffLogs | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const active = useRef<AbortController | null>(null);

  const refresh = useCallback(async () => {
    if (active.current) return;
    const request = new AbortController();
    active.current = request;
    setError("");
    setLoading(true);
    try {
      const data = await getLogs(20, request.signal);
      if (!request.signal.aborted) setLogs(data);
    } catch (caught) {
      if (request.signal.aborted) return;
      if (caught instanceof ApiError && caught.status === 401) return onExpired();
      setError(caught instanceof ApiError ? caught.detail : "Could not load logs. Try refreshing.");
    } finally {
      if (!request.signal.aborted) {
        active.current = null;
        setLoading(false);
      }
    }
  }, [onExpired]);

  useEffect(() => {
    void refresh();
    return () => {
      active.current?.abort();
      active.current = null;
    };
  }, [refresh]);

  return (
    <section className="staff-panel" aria-labelledby="logs-title">
      <header>
        <h1 id="logs-title">Activity logs</h1>
        <button className="secondary-button" onClick={refresh} disabled={loading}>
          {loading ? "Refreshing..." : "Refresh"}
        </button>
      </header>
      {error && <p role="alert" className="form-error">{error}</p>}
      {logs && (
        <>
          <dl className="log-stats">
            {Object.entries(labels).map(([key, label]) => (
              <div key={key}>
                <dt>{label}</dt>
                <dd>{logs.summary[key as keyof StaffLogs["summary"]]}</dd>
              </div>
            ))}
          </dl>
          <h2>Recent activity</h2>
          {logs.lines.length ? (
            <ol className="log-lines" aria-label="Last 20 log entries">
              {logs.lines.map((line, i) => <li key={i}>{line}</li>)}
            </ol>
          ) : <p role="status">No log yet.</p>}
        </>
      )}
    </section>
  );
}
