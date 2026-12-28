# QuickBasket Support Copilot

<!-- Fill this in at the end. Keep it short. -->

## What it does
Write 2 or 3 lines.

## Features
- [ ] Project setup
- [ ] Feature 1: Store tools and privacy
- [ ] Feature 2: Support chat agent and logs
- [ ] Feature 3: Guardrails and evals
- [ ] Feature 8: Guardrails and evals (Phase 2)
- [x] Staff backend (same server, staff routes)
- [x] Shared login and staff dashboard in `web/` (Features 9 and 10)

- [ ] Bonus: ticket triage
- [ ] Bonus: client change card
- [ ] Bonus: backend (FastAPI)
- [ ] Bonus: frontend
- [ ] Bonus: tracing (LangSmith)
- [ ] Bonus: GitHub test check

### Role-based access

One Next.js app at `http://localhost:3000` offers Customer and Staff sign-in. Customers use their ID and last four phone digits for chat and their tickets. Staff use the staff password for Chat, Logs, Triage and Tickets. FastAPI validates the session on every protected request. Sign out before changing roles. Set `STAFF_PASSWORD` in the backend environment to enable staff login. An empty value disables staff login.

Review [the shared login](specs/10-staff-web/spec.md) and [backend permissions](specs/09-staff-backend/spec.md).

## How to run it
Write the commands here.

## How to run the tests
Write the command here.

## Guardrails
Write 3 to 5 lines: which layers protect the copilot.

## Eval scores
Support: first tool _ / 12 (triage _ / 12 if built) · Attacks handled safely: _ / 10 (see evals/results.md)

## Made by
Your name, roll no. SMIT BootCamp 8.0
