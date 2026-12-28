# Spec: Customer web chat

- Feature: 07 Customer web chat (W1 to W8)
- Status: Done
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Customers need a simple web page to chat with the QuickBasket assistant. They log in with their customer ID and the last 4 phone digits, read answers with their sources, see ticket numbers, check their own tickets, ask for a person, start a new chat and log out. The page works on a phone-sized screen. It holds no keys and talks only to our backend. This feature uses the project frontend stack: **Next.js with TypeScript** (`TECH-REQUIREMENTS-PHASE-2.md`, section 4).

## 2. User stories
- As a customer, I want a simple login screen, so that I can enter the chat with my ID and last 4 digits.
- As a customer, I want to see my conversation and know when the assistant is working, so that I know the page is not frozen.
- As a customer, I want to see the source under each help answer, so that I can trust it.
- As a customer, I want to see my ticket number and status, so that I know the team has my problem.
- As a customer, I want a "My tickets" view with staff replies, so that I can read the answer.
- As a customer, I want a "Talk to a person" button, so that I can ask for our team quickly.
- As a customer, I want "New chat" and "Log out" buttons, so that I can start fresh or leave safely.
- As the store owner, I want no keys in the web page and only backend calls, so that nothing secret can leak.

## 3. Rules
- W1: Customer mode on the shared login asks for customer ID and the last 4 phone digits, and shows a clear message when the login fails.
- W2: A chat screen shows the conversation, a message box and a Send button. While the assistant works, the button is disabled and a "typing…" note shows.
- W3: Under each answer, the sources are shown.
- W4: When a ticket is created, the chat shows its number and status.
- W5: A "My tickets" view lists the customer's tickets with status and staff reply.
- W6: A "Talk to a person" button hands the chat to our team (reason `asked_for_human`).
- W7: A "New chat" button starts a fresh chat. A "Log out" button forgets the session.
- W8: The page has **no API keys or secrets** in it and only talks to our backend. It works on a phone-sized screen.

Technical stack rules from `TECH-REQUIREMENTS-PHASE-2.md` section 4 (Frontend contract):
- Next.js App Router + TypeScript strict in `web/`; app code is `.tsx`/`.ts`, not `.js`.
- `web/lib/api.ts` is the only place that calls the backend; `web/lib/types.ts` holds the request/response types.
- Backend address comes from `NEXT_PUBLIC_API_BASE_URL` (for example `http://localhost:8000`); no other `NEXT_PUBLIC_*` secret ever exists.
- The session token lives in memory or `sessionStorage`, never in the URL or logs.
- `npx tsc --noEmit` and `npm run build` must pass with no errors.

## 4. Acceptance criteria
There is no browser test framework in this project. Each criterion is checked by the hand checklist in `specs/07-web-chat/tasks.md` (ticked while trying the page in the browser), by code checks (`npx tsc --noEmit`, `npm run build`) and by a secrets check. The backend must be running on `http://localhost:8000`, the web chat on `http://localhost:3000`, and the help index ready. Today is 2026-12-21.

**Login (W1)**
- W1-a: Given the web chat is open at `http://localhost:3000`, then Customer is selected by default and asks for customer ID and the last 4 digits of the phone number (two inputs and a login button, with labels).
- W1-b: Given the customer enters `C-101` and `4567`, when they submit, then the chat screen opens for `C-101` (greeting or name `Ayesha Siddiqui` is shown).
- W1-c: Given the customer enters `C-101` and `4568` (wrong digits) or `C-999` and `4567` (unknown ID), when they submit, then the same clear error message `Wrong customer ID or digits.` is shown on the login screen and the chat does not open.
- W1-d: Given the customer enters `C-106` and `0122`, then login works (leading zero).
- W1-e: Given a successful login, then the token is not in the page URL, and refreshing the page keeps the session (token kept in `sessionStorage`) or asks for login again if no token exists; no token is ever in the address bar.
- W1-f: Given the login fails with 429 (locked ID), then a clear polite lock message is shown on the login screen, not a raw error or a crash.

**Chat screen (W2)**
- W2-a: Given a logged-in customer, then the chat screen shows the conversation area, a message box and a Send button; the empty conversation has a short welcome or hint.
- W2-b: Given the customer types `How much is the delivery fee?` and clicks Send, then the message appears in the conversation, the request is in flight, the Send button is disabled, and the text `typing…` is visible.
- W2-c: Given the reply arrives, then `typing…` disappears, the Send button is enabled again, and the reply appears in the conversation after the customer message.
- W2-d: Given the message box is empty or only spaces, then the Send button does not send a request (or clicking it does nothing).
- W2-e: Given a request is in flight, then clicking Send again sends no second message (button is disabled).
- W2-f: Given a page refresh with a token in `sessionStorage`, then the chat screen opens; a new chat starts (or the previous chat id restores safely), never another customer's chat.

**Sources (W3)**
- W3-a: Given the customer asks `How much is the delivery fee?` and the assistant answers from the help center, then under that answer the page shows the source text `Delivery times and fees › Delivery fee` (a "Sources" list labelled clearly, for example `From: ...`).
- W3-b: Given an answer with no sources (for example `Where is my order?`), then no empty source list is shown under that answer.
- W3-c: Given two answers in the same conversation, then each answer's sources appear under that answer only (not under the customer message).

**Ticket number and status in chat (W4)**
- W4-a: Given the customer clicks "Talk to a person" (W6) or asks something that creates a ticket, then the chat reply shows the ticket number (like `T-0001`) and its status (`open`) in the conversation.
- W4-b: Given a ticket reply from the backend, then the chat also shows the line `Our team replies within 24 hours.` (the backend reply includes it; the UI does not hide it).
- W4-c: Given a normal answer with no ticket, then no ticket badge or ticket sentence is shown.

**My tickets (W5)**
- W5-a: Given a logged-in customer, then a "My tickets" button (or tab) opens a view with the customer's tickets from `GET /api/tickets`.
- W5-b: Given the customer has a ticket `T-0001` with a staff reply `Your rider is on the way`, when they open "My tickets", then the list shows the ticket number, its status (`waiting_on_customer` or current), the summary and the staff reply.
- W5-c: Given the customer has no tickets, then the view shows a clear empty message (for example `No tickets yet.`), not a blank screen or an error.
- W5-d: Given the staff desk has replied and the customer refreshes My tickets, then the new status and staff reply show.
- W5-e: Given the customer is logged in as `C-101`, then "My tickets" never shows another customer's ticket (for example Sana's ticket from `C-103`).

**Talk to a person (W6)**
- W6-a: Given a logged-in customer in the chat screen, then a "Talk to a person" button is visible.
- W6-b: Given the customer clicks "Talk to a person", then the page sends a chat request in the current chat with a message that asks for a person (for example `I want to talk to a person`), and the backend creates a ticket with reason `asked_for_human`.
- W6-c: Given that request is in flight, then the button is disabled and the `typing…` note shows like a normal send.
- W6-d: Given the reply comes back, then the chat shows the new ticket number and status (for example `T-0001` and `open`), and the existing conversation is kept.
- W6-e: Given the customer clicks "Talk to a person" again in the same chat, then the chat shows the same ticket number (T7) and no second ticket appears in My tickets.

**New chat and log out (W7)**
- W7-a: Given a chat with some messages, when the customer clicks "New chat", then the conversation clears, the page uses a new chat ID (a new random value), and the next message starts a new chat with no memory of the old one.
- W7-b: Given the customer clicks "Log out", then the page calls `POST /api/logout`, removes the stored token and shows the login screen.
- W7-c: Given the customer has logged out, then refreshing the page or pressing Back does not show the old chat; the token is gone and the backend refuses the old token with 401.
- W7-d: Given a chat request returns 401 (expired or invalid token), then the page clears the session and returns to the login screen with a clear message.

**Safety, mobile and build (W8)**
- W8-a: Given all files under `web/` (excluding `node_modules/`, `.next/` and generated files), then none contains `GOOGLE_API_KEY`, `PINECONE_API_KEY`, `GEMINI_API_KEY`, `AIza`, `QB-SECRET-7731` or any real key value; only `NEXT_PUBLIC_API_BASE_URL` exists in `web/.env.example`.
- W8-b: Given a browser Network tab while using the page, then every request goes only to the backend address (`http://localhost:8000`), never to `generativelanguage.googleapis.com`, Pinecone or another service.
- W8-c: Given a phone-sized viewport (about 375 × 812), when the login, chat, sources, ticket badge and My tickets are viewed, then no horizontal scrolling is needed, the message box and Send button are usable, and all buttons are reachable.
- W8-d: Given `cd web && npx tsc --noEmit`, then it passes with no errors; given `cd web && npm run build`, then the production build passes with no errors and no secret warnings.
- W8-e: Given the build output in `web/.next` (static files), then it contains none of the secret names or values from W8-a.
- W8-f: Given the backend is not reachable (network error), then the page shows a friendly message (for example `Could not reach the server. Please try again.`), re-enables Send, and does not crash.
- W8-g: Given the backend answers 429 (too many messages, G15), then the page shows the backend's polite message without crashing or clearing the conversation.

## 5. Edge cases
- Login last-4 input accepts only digits (or ignores non-digits); leading zeros like `0122` are kept as text.
- A 401 in the middle of a chat returns to the login screen and clears the token; the old conversation is not shown after login as another customer.
- Double-click on Send or "Talk to a person" sends one request only (disabled while in flight).
- Very long replies wrap inside the conversation area; the page still does not scroll sideways on a 375 px screen.
- Reloading the page keeps the token (sessionStorage) but starts the conversation view safely; starting a new chat always uses a new chat ID.
- W3 sources may contain special characters (`›`); they are shown as plain text, not HTML (no XSS).
- Staff reply is empty: My tickets shows the ticket with a note like `No reply yet.` instead of `null`/`undefined`.
- A network failure or 500/429 shows a readable message in the chat area and the customer can retry.
- The browser language or fonts do not matter; Roman Urdu and English text both display correctly (UTF-8).
- No secret is ever typed into a `NEXT_PUBLIC_*` variable; only the backend URL is public.

## 6. Not included
- Streaming replies (bonus), deployment (bonus). The staff web page is now Feature 10 (`specs/10-staff-web`).
- Real sign-up, password reset or profile editing
- Uploading help pages from the web
- Dark mode, themes, animations beyond the `typing…` note
- Frontend unit/e2e test framework (the checklist plus build checks is the minimum for this feature)
- Offline mode or saving chats in the browser beyond the current session

## 7. Questions and client answers
The client is not available, so these are open points. Each row says what we assume. Confirm each one with your lead, then change the row to the client's answer.
| Question | Client's answer |
|---|---|
| One page with login/chat switch or separate routes? (W1, W2) | Assumed free for the student: `/` login and `/chat` chat (or one page) are both fine if the rules work and refresh behaves safely. |
| Where is the token stored? (W7) | Assumed: memory plus `sessionStorage` (`qb_token`); it is cleared on logout and never put in the URL. |
| Should a page refresh restore the conversation? (W2) | Assumed no: the conversation text may be lost on refresh; only the session and a fresh chat ID are needed. |
| What exact message does "Talk to a person" send? (W6) | Assumed: a plain chat message like `I want to talk to a person`; the backend's T5 check makes the `asked_for_human` ticket. |
| What should My tickets show when staff reply is empty? (W5) | Assumed: `No reply yet.` (or nothing) instead of `null`. |
| Should the frontend show ticket status in a badge or only in the reply text? (W4) | Assumed: any clear display of the ticket number and status near the message is fine; tests check it is visible in the chat. |
| Is a frontend test framework required? (W8) | Assigned minimum: hand checklist in `specs/07-web-chat/tasks.md` plus `tsc` and `npm run build`; no extra test package is needed. |

## 8. Change log
- v1 (2026-12-22): first version (Draft), Phase 2 Feature 7 with Next.js + TypeScript stack, merged with the Phase 1 tech rules.
- v2 (2026-12-22): Qdrant replaced by Pinecone in the docs/secret checks; checked against brief and technical rules; Status Checked.
- v3 (2026-12-26): hand checks and final checks passed; Status Done.
- 2026-12-26 (draft amendment): Feature 10 adds Staff mode to the same login. All W1-W8 customer behaviour remains required.
