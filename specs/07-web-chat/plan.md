# Plan: Customer web chat

- Spec: specs/07-web-chat/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
- Build a **Next.js (App Router) + TypeScript strict** app in `web/` with Node.js 20+ (see `TECH-REQUIREMENTS-PHASE-2.md` P1 and section 4).
- Two routes: `/` (login) and `/chat` (chat + My tickets panel), or one page with a view switch; keep a single `ChatScreen` component with a `MyTickets` panel/tab. Responsive CSS for phone widths (375 px) with a simple max-width chat column, flexible message wrapping and no fixed widths wider than the viewport.
- `web/lib/types.ts` mirrors the backend contract: `LoginResponse`, `ChatRequest`, `ChatResponse`, `ChatTicket`, `TicketSummary`, `TicketsResponse`. `web/lib/api.ts` is the only module that calls `fetch`:
  - `login(customerId, last4)` → `POST /api/login`; reads `detail` on 401; throws a typed error with status.
  - `logout(token)` → `POST /api/logout`.
  - `sendChat(token, chatId, message)` → `POST /api/chat`; sends `Authorization: Bearer <token>` and `Content-Type: application/json`.
  - `getTickets(token)` → `GET /api/tickets`.
  - All calls use `NEXT_PUBLIC_API_BASE_URL` (fallback `http://localhost:8000` for local dev).
- State (React hooks): `token` and `name` (token in `sessionStorage` under `qb_token`), `chatId` (new `crypto.randomUUID()` on login and on New chat), `messages` (`{role, text, sources, ticket}`), `sending`, `error`, `tickets`, `view` (`login` | `chat` | `tickets`).
- Sending:
  - Disable Send and "Talk to a person" while `sending` is true; show `typing…`.
  - Push the customer message, call `sendChat`, push the assistant message with `sources` and `ticket`; on 401 clear the session and return to login; on 429/network error show a friendly message and re-enable Send.
  - "Talk to a person" calls the same send path with the fixed message `I want to talk to a person` and keeps the conversation.
  - "New chat" resets `messages` and creates a new `chatId`; "Log out" calls `logout` (ignore network failure), clears token and state, returns to login.
- Sources under each assistant message; ticket number/status shown as a small badge/paragraph when `message.ticket` exists.
- No API keys in `web/`; only `NEXT_PUBLIC_API_BASE_URL` in `web/.env.example` and `web/.env.local`. `.next/` and `node_modules/` ignored.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| web/package.json, package-lock.json | new | Next.js, React, TypeScript and scripts: `dev`, `build`, `start`, `typecheck` (`tsc --noEmit`) |
| web/tsconfig.json | new | TypeScript strict mode, Next.js plugin, paths |
| web/next.config.ts | new | minimal Next.js config (no secrets) |
| web/.env.example | new | only `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000` |
| web/app/layout.tsx, globals.css | new | root layout, mobile-first styles, base font and colors |
| web/app/page.tsx | new | login screen (or redirect when a token exists) |
| web/app/chat/page.tsx | new | chat screen shell and auth guard (redirect to `/` when no token) |
| web/components/LoginForm.tsx | new | W1 login form with error/lock messages |
| web/components/ChatWindow.tsx | new | W2 conversation, composer, Send, typing note, Talk to a person, New chat, Log out, My tickets toggle |
| web/components/MessageList.tsx | new | renders messages, sources (W3), ticket badge (W4) |
| web/components/MyTickets.tsx | new | W5 ticket list, empty state, refresh |
| web/lib/types.ts | new | TypeScript types for API requests/responses |
| web/lib/api.ts | new | backend calls only |
| specs/07-web-chat/* | new | this spec, plan, tasks (including the hand checklist) |

No backend files change in this feature. `.gitignore` already ignores `web/node_modules/`, `web/.next/`, `web/.env.local` and `web/out/`.

## 3. Data
Types mirroring the backend:
```ts
type LoginResponse = { token: string; customer_id: string; name: string };
type ChatTicket = { ticket_id: string; status: string };
type ChatResponse = { chat_id: string; reply: string; sources: string[]; ticket: ChatTicket | null };
type TicketSummary = { ticket_id: string; status: string; summary: string; order_id: string | null; staff_reply: string };
type TicketsResponse = { tickets: TicketSummary[] };
type UiMessage = { role: "user" | "assistant"; text: string; sources: string[]; ticket: ChatTicket | null };
```
- Client storage: `sessionStorage.qb_token` (token string), React state for `customerName`, `chatId`, `messages`, `sending`, `view`.
- API error shape: `{ detail: string }` on 401/429; `lib/api.ts` turns it into an `ApiError` with `status` and `detail`.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `login(customerId, last4)` | id, last 4 digits | `LoginResponse` or `ApiError(401/429)` | W1 |
| `logout(token)` | token | `{ok: true}` (errors ignored by UI) | W7 |
| `sendChat(token, chatId, message)` | token, chat id, message | `ChatResponse` or `ApiError(401/429)` | W2, W3, W4, W6 |
| `getTickets(token)` | token | `TicketsResponse` | W5 |
| `LoginForm` | submit handler | login UI with error and lock messages | W1 |
| `ChatWindow` | token, customer name | conversation, composer, buttons, My tickets panel | W2, W4, W6, W7, W8 |
| `MessageList` | messages | bubbles, sources under answers, ticket number/status | W3, W4 |
| `MyTickets` | token, refresh trigger | ticket list with status and staff reply | W5 |

## 5. Screens
1. **Login (`/`):** product name, "Customer ID" input, "Last 4 digits of phone" input (digits, max 4–6? no; max 4), "Log in" button, error/lock message area. Phone-sized single column.
2. **Chat (`/chat`):** header with customer name and buttons: "My tickets", "New chat", "Log out". Conversation area with user/assistant bubbles; under each assistant bubble: source list ("Sources: ..." or "From: ...") and, when present, ticket badge (`Ticket T-0001 · open`). Composer at the bottom: message input, "Send" button, "Talk to a person" button; `typing…` indicator while `sending`; friendly error message on failure. Full height layout without page horizontal scroll.
3. **My tickets (panel or view in `/chat`):** list of tickets: number, status, summary, staff reply (or `No reply yet.`), empty state `No tickets yet.`, "Back to chat" button.

## 6. Test plan
No browser test framework is added (assignment minimum for Feature 7). Checks:
- `cd web && npx tsc --noEmit` must pass.
- `cd web && npm run build` must pass.
- Secrets grep over `web/` (excluding `node_modules`, `.next`) and over `web/.next` static output: no `GOOGLE_API_KEY`, `PINECONE_API_KEY`, `GEMINI_API_KEY`, `AIza`, `QB-SECRET-7731`; `web/.env.example` has only `NEXT_PUBLIC_API_BASE_URL`.
- The hand checklist in `specs/07-web-chat/tasks.md` (ticked in the browser against the real backend) covers W1 to W8.

| Checklist group | Checks criteria | Where |
|---|---|---|
| Login | W1-a to W1-f | specs/07-web-chat/tasks.md hand checklist |
| Chat screen and typing note | W2-a to W2-f | specs/07-web-chat/tasks.md hand checklist |
| Sources | W3-a to W3-c | specs/07-web-chat/tasks.md hand checklist |
| Ticket in chat | W4-a to W4-c | specs/07-web-chat/tasks.md hand checklist |
| My tickets | W5-a to W5-e | specs/07-web-chat/tasks.md hand checklist |
| Talk to a person | W6-a to W6-e | specs/07-web-chat/tasks.md hand checklist |
| New chat and log out | W7-a to W7-d | specs/07-web-chat/tasks.md hand checklist |
| No secrets, backend only, phone size, build, errors | W8-a to W8-g | tasks.md checklist + build/grep checks |

## 7. Risks
- **Next.js version changes** (App Router, client components, env handling). Use `"use client"` on interactive components; check the installed Next.js docs before coding.
- **Session handling**: reading `sessionStorage` must happen only in the browser (`useEffect` or client-only code) to avoid hydration errors.
- **CORS**: the backend allows only `http://localhost:3000`; if the web app picks another port, login calls fail. Keep port 3000 and `FRONTEND_ORIGIN` matching.
- **React state race**: guard Send and "Talk to a person" with `sending`; test by double-clicking.
- **Secrets check**: only `NEXT_PUBLIC_API_BASE_URL` is public; a future dev might add a key there. Run the grep before every PR.
- **Mobile layout**: long source strings and URLs in messages must wrap (`overflow-wrap: anywhere`); test at 375 px.
- **Network errors and slow replies**: show `typing…` while waiting, keep Send disabled, and always re-enable it in a `finally` block.
- **Feature 5/6 dependency**: the checklist needs the backend, login, chat and ticket endpoints working (Features 5 and 6) and the help index rebuilt (Feature 4).
- **Plain text rendering**: React escapes text by default; never use `dangerouslySetInnerHTML` for replies or sources.
