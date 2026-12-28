# Tasks: Staff backend on the shared server

- Plan: `specs/09-staff-backend/plan.md`

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (SB1, SB2): Test both directions of wrong-role access on all protected routes, including mutations (SB2-e). Write failing tests for staff login, missing password, token isolation, logout and `staff_login` logs; implement `staff_password()` and staff sessions/login/logout. | Files: `tests/test_staff_api.py`, `copilot/config.py`, `copilot/api.py` | Done when: SB1 and SB2 tests fail first, then pass; old tests still pass.
- [ ] 2 (SB3, SB4, SB5): Write failing tests for staff chat, tool steps, guardrails, approval approve/reject, invalid decision, no waiting refund and refund limit; implement `copilot/staff_chat.py` and the staff chat routes. | Files: `tests/test_staff_api.py`, `copilot/staff_chat.py`, `copilot/api.py` | Done when: SB3 to SB5 tests pass with the fake model and no real calls.
- [ ] 3 (SB6): Write failing tests for summary, last lines, missing log and bad `last`; add readable-line helpers to `logs.py`, update CLI to use them, and add `GET /api/staff/logs`. | Files: `tests/test_staff_api.py`, `copilot/logs.py`, `copilot/cli.py`, `copilot/api.py` | Done when: SB6 tests pass and existing L8 CLI tests stay green.
- [ ] 4 (SB7): Write failing tests for triage shape, empty message and triage failure; add `POST /api/staff/triage`. | Files: `tests/test_staff_api.py`, `copilot/api.py` | Done when: SB7 tests pass and errors are logged without crashing.
- [ ] 5 (SB8): Write failing tests for ticket list/detail/reply/status/approve/reject and logs; add the staff ticket routes using the existing desk and refund helpers. | Files: `tests/test_staff_api.py`, `copilot/api.py` | Done when: SB8 tests pass and no customer route changes.
- [ ] 6 (SB9, SB10): Write failing tests for one shared origin and rejected alternatives, the old customer routes and secrets in responses/logs; finish the single-origin CORS config and secret checks. Update `.env.example` and `TECH-REQUIREMENTS-PHASE-2.md` with the staff settings, routes and `staff_login` event. | Files: `tests/test_staff_api.py`, `copilot/api.py`, `.env.example`, `TECH-REQUIREMENTS-PHASE-2.md` | Done when: SB9 and SB10 tests pass and old customer tests remain green.
- [ ] Last: Run `uv run pytest`, check the spec, plan, tasks and code agree, and set Status Done with a change-log date. | Files: `specs/09-staff-backend/spec.md` | Done when: all tests are green, no secret is in any response/log, and the spec is Done.
