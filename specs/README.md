# specs folder

Each feature gets its own folder with 3 files:

```
specs/
  01-store-tools/
    spec.md    WHAT we build and WHY (rules, acceptance criteria)
    plan.md    HOW we build it (files, functions, LangChain parts, tests)
    tasks.md   Small steps in order, each with a check
  02-agent-logs/
  03-guardrails/
  04-triage/              Phase 1 bonus; mandatory for customer tickets in Phase 2 (X4)
  04-knowledge-base/      Phase 2 Feature 4 (K1 to K8)
  05-customer-agent/      Phase 2 Feature 5 (A1 to A12)
  06-tickets/             Phase 2 Feature 6 (T1 to T13, X2 to X4)
  07-web-chat/            Phase 2 Feature 7 (W1 to W8; Next.js + TypeScript)
  08-guardrails-evals/    Phase 2 Feature 8 (G13 to G18, E1 to E3)
  09-staff-backend/       Staff web change request, backend (SB1 to SB10; same FastAPI server)
  10-staff-web/           Shared login and staff dashboard in web/ (SW1 to SW8)
```

- `_templates/` has empty files to copy.
- `_example-library-loans/` shows filled files for a different app. Use it to see the level of detail. Do not copy it.
- Phase 1 and Phase 2 rules live together in `CLIENT-BRIEF.md`; the technical contract is `TECH-REQUIREMENTS-PHASE-2.md`. Phase 1 names and tests stay green (P7).
- The Phase 2 specs add the merged project decisions: FastAPI backend (`copilot/api.py`) and Next.js with TypeScript frontend (`web/`).
- Features 7, 9 and 10 share one Next.js app and one FastAPI backend. The login form selects credentials. The backend enforces the authenticated role.
- Work order for each feature: spec, plan, tasks, tests (red), code (green). One branch and one pull request per feature. Do not write feature code before its spec, plan and tasks are committed.
