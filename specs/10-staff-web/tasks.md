# Tasks: Staff web page

- Plan: `specs/10-staff-web/plan.md`

> Each task takes 30 minutes or less. There is no browser test framework: use the hand checklist, `tsc`, `npm run build` and the secret scan. Tick [x] only when the check passes.

- [x] 1 (SW1): Extend `web/app/page.tsx` with Customer and Staff modes. Add `web/components/StaffLogin.tsx` and extend `web/lib/api.ts` and `web/lib/types.ts`. | Done when: switching clears fields, each form calls only its login route, errors stay visible, staff success stores `qb_staff_token` and customer login still works.
- [x] 2 (SW2, SW7): Guard direct navigation, validate restored sessions, discard stale replies and clear both roles on logout or expiry. Add the dashboard shell, Chat tab, tool-step list, working note, Send disabled state, New chat, logout and 401 redirect. | Files: `web/app/dashboard/page.tsx`, `web/components/StaffDashboard.tsx`, `web/components/StaffChat.tsx`, `web/lib/api.ts` | Done when: a fake or real staff chat shows tool steps and a reply; New chat clears the chat; logout returns to login.
- [x] 3 (SW3): Add the refund approval card with order, item, reason, amount, Approve, Reject and the reject reason box. | Files: `web/components/ApprovalCard.tsx`, `web/components/StaffChat.tsx` | Done when: a refund request shows details; approve sends `approve`; reject sends the reason or `No reason given`; buttons disable while in flight.
- [x] 4 (SW4, SW5): Add the Logs tab and the Triage tab. | Files: `web/components/LogsPanel.tsx`, `web/components/TriagePanel.tsx`, `web/lib/api.ts` | Done when: summary counts and 20 lines load; Refresh works; triage shows all 6 fields; empty message is not sent.
- [x] 5 (SW6): Add the Tickets tab with open list, details, reply, status, approve refund and reject refund. | Files: `web/components/TicketsPanel.tsx`, `web/lib/api.ts`, `web/lib/types.ts` | Done when: urgent ticket is first; each action shows success or the backend error; the list refreshes after an action.
- [x] 6 (SW7, SW8): Finish the layout, empty and error states, `web/.env.example`, and run the hand checklist below. | Files: `web/app/globals.css`, all staff components, `specs/10-staff-web/tasks.md` | Done when: every checklist item passes, the secret scan is clean, and `npx tsc --noEmit` passes.
- [x] Last: Run `cd web && npm run build`, check the spec, plan, tasks and code agree, and set Status Done with a change-log date. | Files: `specs/10-staff-web/spec.md` | Done when: the build passes, the build secret scan is clean, the checklist is ticked and the spec is Done.

## Hand checklist

SW1 verified on 2026-12-28 in headless Chrome at 375px. The production build used an isolated FastAPI test app for both logins, wrong password, refresh and logout. The browser used a simulated 503 for the missing setting, covered separately by the backend test. The initial dashboard landing page establishes the session before Task 2 adds chat.
SW2 and SW7 checked on 2026-12-28 in Chrome at 1280 x 800 using isolated FastAPI and a scripted model. Verified ordered tool steps before the reply, duplicate send prevention, network recovery, New chat and session isolation. Delay, offline and expired-session cases used simulated responses. The API returns tool steps together with the final response.

SW3 verified on 2026-12-28 with Chrome, isolated FastAPI, an in-memory store and scripted model replies. Checked the pending state with a delayed request, consecutive refunds and a 409 from a chat without a pending refund.

SW4 and SW5 verified on 2026-12-28 with Chrome and isolated FastAPI. Used temporary log records and scripted triage replies to check empty and populated logs, refresh, phone masking, six result fields, missing order ID, blank submission, duplicate clicks, 503 and expired access.

SW6 verified on 2026-12-28 in Chrome with isolated FastAPI, an in-memory ticket desk and test orders. Checked urgent ordering, details, ID lookup, reply, duplicate clicks, valid and rejected transitions, approval, duplicate refund refusal, required rejection reason and list refresh.

SW7 and SW8 checked on 2026-12-28. Chrome mapped localhost:3000 and localhost:8000 to isolated production and FastAPI instances. Verified two role-specific tabs, customer handover and staff reply, mobile customer layout, all four desktop panels, retry and empty states. Used scripted responses for citations, offline and rate-limit cases. The scan compared source and build files against secret markers and configured values, excluding dependencies and the active dev lock.

Run the backend at `http://localhost:8000` with `STAFF_PASSWORD` set, then `cd web && npm run dev` and open `http://localhost:3000`.

- [x] Login: Customer is selected initially. Switch to Staff and back. Only the active fields appear, stale credentials disappear and only the matching endpoint receives them. (SW1-a)
- [x] Login: correct password opens the dashboard and shows `Support staff`; the token is in `sessionStorage`, not the URL. (SW1-b, SW1-e)
- [x] Login: wrong password shows `Wrong staff password.` and does not open the dashboard. (SW1-c)
- [x] Login: missing backend password setting shows the not-configured message. (SW1-d)
- [x] Chat: send a message; the message appears, Send is disabled and a working note is visible. (SW2-b)
- [x] Chat: a tool call such as `get_order` appears in the tool-step list before the reply. (SW2-c)
- [x] Chat: the reply appears; Send is enabled; an empty message does not send. (SW2-d, SW2-e)
- [x] Chat: a refund request shows order, item, reason and amount with Approve and Reject. (SW3-a)
- [x] Approval: Approve shows the final reply and removes the card. No payment claim or refund ID appears before the reply. (SW3-b, SW3-f)
- [x] Approval: Reject asks for a reason; empty becomes `No reason given`; buttons disable while in flight. (SW3-c, SW3-d)
- [x] Approval: a 409 shows a clear message and keeps the conversation. (SW3-e)
- [x] Logs: 8 summary counts and the last 20 readable lines are visible; Refresh updates them. (SW4-a to SW4-d)
- [x] Logs: a phone number in a line is masked. (SW4-e)
- [x] Triage: a message shows category, priority, language, order ID, summary and needs-human; empty does not send. (SW5-a to SW5-c)
- [x] Tickets: open tickets show urgent first; a ticket opens with all details. (SW6-a, SW6-b)
- [x] Tickets: reply saves and changes the status to `waiting_on_customer`; a valid status change is saved; an invalid one shows an error. (SW6-c, SW6-d)
- [x] Tickets: approve refund pays and shows the refund number and amount; a failed approval pays nothing and shows the error. (SW6-e)
- [x] Tickets: reject refund needs a reason and resolves the ticket. (SW6-f)
- [x] Session: New chat clears the conversation; Log out removes the token and returns to login; a 401 returns to login. (SW7-a to SW7-c)
- [x] Access: verify direct dashboard navigation, refresh, forged role, conflicting tokens, logout, Back and delayed replies after switching roles. No private state crosses sessions. (SW7-d to SW7-f)
- [x] Regression: repeat the Feature 7 checklist on the shared build. Use two tabs on port 3000 with different roles and verify token isolation. (SW8-f)
- [x] Layout: Chat, Logs, Triage and Tickets work at about 1280 × 800 with no horizontal scrolling. (SW8-c)
- [x] Secrets: `web/` has no secret names or values; only `NEXT_PUBLIC_API_BASE_URL` is public. (SW8-a)
- [x] Network: staff requests go only to the backend staff routes, never to Gemini or Pinecone. (SW8-b)
- [x] Build: `npx tsc --noEmit` and `npm run build` pass; `web/.next` has no secret. (SW8-d, SW8-e)
