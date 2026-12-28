"use client";

import { useState } from "react";
import type { StaffApproval, StaffDecisionRequest } from "@/lib/types";

type Props = {
  approval: StaffApproval;
  busy: boolean;
  onDecision: (decision: StaffDecisionRequest["decision"], reason: string) => void;
};

/** A pending refund stays visible until the backend returns a decision. */
export default function ApprovalCard({ approval, busy, onDecision }: Props) {
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");

  return (
    <section className="refund-card" aria-label="Refund approval" aria-busy={busy}>
      <header>
        <h2>Review refund</h2>
        <strong>Rs {approval.amount.toLocaleString("en-US")}</strong>
      </header>
      <dl>
        <div><dt>Order</dt><dd>{approval.order_id}</dd></div>
        <div><dt>Item</dt><dd>{approval.sku}</dd></div>
        <div><dt>Reason</dt><dd>{approval.reason}</dd></div>
      </dl>
      {rejecting ? (
        <form onSubmit={(event) => {
          event.preventDefault();
          onDecision("reject", reason.trim() || "No reason given");
        }}>
          <div className="field">
            <label htmlFor="refund-reason">Reason for rejection (optional)</label>
            <input id="refund-reason" autoFocus value={reason} disabled={busy}
              onChange={(event) => setReason(event.target.value)} />
          </div>
          <div className="refund-actions">
            <button className="secondary-button" type="button" disabled={busy}
              onClick={() => setRejecting(false)}>Cancel</button>
            <button className="primary-button" type="submit" disabled={busy}>Confirm rejection</button>
          </div>
        </form>
      ) : (
        <div className="refund-actions">
          <button className="secondary-button" disabled={busy}
            onClick={() => setRejecting(true)}>Reject</button>
          <button className="primary-button" disabled={busy}
            onClick={() => onDecision("approve", "")}>Approve</button>
        </div>
      )}
      {busy && <p role="status" className="typing-note">Submitting decision...</p>}
    </section>
  );
}
