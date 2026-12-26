# Tasks: Customer web chat

- Plan: specs/07-web-chat/plan.md

> Each task takes 30 minutes or less. Tick [x] only when the check passes. The assignment's minimum test for this feature is the hand checklist at the bottom of this file, ticked while you try the page in the browser.

- [x] 1 (W8): Write the W1 to W8 hand checklist (already drafted below; adjust if needed) and scaffold the Next.js + TypeScript strict app in `web/` | Files: web/package.json, web/tsconfig.json, web/next.config.ts, web/.env.example, web/app/layout.tsx, web/app/globals.css | Done when: `cd web && npm install` works, `cd web && npm run build` passes, and no key or secret is in any web file
- [x] 2 (W1, W2, W4, W5, W6, W7): Write the TypeScript types and the backend API client | Files: web/lib/types.ts, web/lib/api.ts | Done when: the types match the backend contract (`token`, `customer_id`, `name`; `chat_id`, `reply`, `sources`, `ticket`; tickets list) and only `api.ts` calls `fetch`
- [x] 3 (W1): Build the login screen with error and lock messages | Files: web/app/page.tsx, web/components/LoginForm.tsx | Done when: valid `C-101` + `4567` opens the chat, wrong ID or digits shows `Wrong customer ID or digits.`, and leading-zero `0122` for `C-106` works
- [x] 4 (W2): Build the chat screen: conversation, message box, Send, disabled state and `typing…` | Files: web/app/chat/page.tsx, web/components/ChatWindow.tsx, web/components/MessageList.tsx | Done when: sending shows the message, disables Send, shows `typing…`, then shows the reply and enables Send; empty messages do not send; double-click sends once
- [x] 5 (W3, W4): Show sources under each answer and ticket number/status when a ticket exists | Files: web/components/MessageList.tsx, web/components/ChatWindow.tsx | Done when: a help answer shows its source(s) under that answer only; a ticket reply shows the ticket number, status and 24-hours sentence; no empty source list or ticket badge on normal answers
- [x] 6 (W5): Build the "My tickets" view | Files: web/components/MyTickets.tsx, web/components/ChatWindow.tsx | Done when: the view lists only the logged-in customer's tickets with number, status, summary and staff reply; empty state shows `No tickets yet.`; a new staff reply shows after refresh
- [x] 7 (W6, W7): Build "Talk to a person", "New chat" and "Log out" | Files: web/components/ChatWindow.tsx | Done when: "Talk to a person" sends the handover message in the current chat and shows the ticket; clicking it again shows the same ticket; "New chat" clears messages and uses a new chat ID; "Log out" calls `/api/logout`, clears the token and returns to login
- [x] 8 (W8): Make the layout work on a phone-sized screen and handle 401/429/network errors | Files: web/app/globals.css, web/components/*.tsx | Done when: at 375 px wide there is no horizontal scroll, the composer and buttons are usable, 401 returns to login, and 429/network errors show a friendly message and re-enable Send
- [x] 9 (W1 to W8): Final checks and hand checklist | Files: specs/07-web-chat/spec.md, specs/07-web-chat/tasks.md | Done when: `cd web && npx tsc --noEmit` passes, `cd web && npm run build` passes, the secrets grep over `web/` and `web/.next` finds nothing, every item in the hand checklist below is ticked in a real browser against the running backend, `uv run pytest` is green (Phase 1 and Phase 2 backend tests), spec Status is Done, and spec, plan, tasks and code agree

## Hand checklist (tick while trying it in the browser)

Start the backend (`uv run uvicorn copilot.api:create_app --factory --reload`), rebuild the index if needed, and start the web chat (`cd web && npm run dev`). Open `http://localhost:3000`.

- [x] W1-a: Login screen asks for customer ID and last 4 digits (labelled inputs) with a login button.
- [x] W1-b: Login as `C-101` + `4567` opens the chat for Ayesha Siddiqui.
- [x] W1-c: Wrong digits (`C-101` + `4568`) and unknown ID (`C-999` + `4567`) show the same error `Wrong customer ID or digits.` and stay on login.
- [x] W1-d: Login as `C-106` + `0122` works (leading zero).
- [x] W1-e: No token is in the page URL; refresh keeps the session or safely asks for login.
- [x] W1-f: (If tested with a locked ID) the lock message is polite and readable, no crash. (Verified with a temporary 429 stub; backend login lockout G16 is in Feature 08.)
- [x] W2-a: Chat screen shows conversation area, message box and Send button.
- [x] W2-b: Send `How much is the delivery fee?` — message appears, Send is disabled, `typing…` shows while waiting.
- [x] W2-c: Reply appears; `typing…` hides and Send is enabled again.
- [x] W2-d: Empty or spaces-only message does not send.
- [x] W2-e: Double-click on Send sends only one message.
- [x] W2-f: Refresh with a token opens the chat safely; no other customer's chat appears.
- [x] W3-a: Under the delivery-fee answer, the source `Delivery times and fees › Delivery fee` is visible.
- [x] W3-b: An answer with no sources (for example `Where is my order?`) shows no empty source list.
- [x] W3-c: In a conversation with two answers, each answer's sources appear under that answer only.
- [x] W4-a: Click "Talk to a person" (or ask for a ticket) — the chat shows the ticket number (like `T-0001`) and status `open`.
- [x] W4-b: The ticket reply shows `Our team replies within 24 hours.`
- [x] W4-c: A normal answer shows no ticket number or ticket sentence.
- [x] W5-a: "My tickets" opens the list from `GET /api/tickets`.
- [x] W5-b: A ticket with a staff reply shows number, status, summary and the staff reply.
- [x] W5-c: With no tickets, the view shows a clear empty message.
- [x] W5-d: After a staff reply in the terminal desk, refreshing My tickets shows the new status and reply.
- [x] W5-e: As `C-101`, My tickets never shows `C-103`'s tickets (for example Sana's kettle ticket).
- [x] W6-a: "Talk to a person" button is visible in the chat screen.
- [x] W6-b: Clicking it creates a ticket with reason `asked_for_human` (check the staff desk or ticket number).
- [x] W6-c: While the request is in flight, the button is disabled and `typing…` shows.
- [x] W6-d: The reply shows the new ticket number and status and keeps the old conversation.
- [x] W6-e: Clicking "Talk to a person" again in the same chat shows the same ticket number (no second ticket).
- [x] W7-a: "New chat" clears the conversation and the next message starts a fresh chat (no old memory).
- [x] W7-b: "Log out" calls `/api/logout`, removes the token and shows the login screen.
- [x] W7-c: After logout, refresh/Back does not show the old chat; the old token gets 401 from the backend.
- [x] W7-d: A 401 during chat clears the session and returns to login with a clear message.
- [x] W8-a: No secret names/values in `web/` source (`GOOGLE_API_KEY`, `PINECONE_API_KEY`, `GEMINI_API_KEY`, `AIza`, `QB-SECRET-7731`); only `NEXT_PUBLIC_API_BASE_URL` in `web/.env.example`.
- [x] W8-b: Browser DevTools → Network: every request goes only to the backend origin (no Gemini, no Pinecone).
- [x] W8-c: At a 375 px wide viewport, login, chat, sources, ticket badge and My tickets work without horizontal scrolling.
- [x] W8-d: `cd web && npx tsc --noEmit` passes; `cd web && npm run build` passes.
- [x] W8-e: The `.next` build output contains no secrets.
- [x] W8-f: With the backend stopped, sending shows a friendly connection message and Send is enabled again.
- [x] W8-g: When the backend answers 429 (if tested), a polite message shows and the conversation stays. (Verified with a temporary 429 stub; backend chat rate limit G15 is in Feature 08.)
