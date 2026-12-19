# Tasks: Ticket triage (bonus)

- Plan: specs/04-triage/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (R19, R20): Write failing tests for the shape, the model call and the order ID | Files: tests/test_triage.py, tests/fakes.py (if needed) | Done when: the tests run and fail
- [x] 2 (R21, R22, R23): Write failing tests for the safety, legal and summary rules | Files: tests/test_triage.py | Done when: the tests run and fail; at least 6 tests, every criterion has one; commit "Tests: triage (failing)"
- [x] 3 (R19): Build `TicketTriage` with allowed values | Files: copilot/triage.py | Done when: the R19-a test passes
- [ ] 4 (R20 to R23): Build `apply_priority_rules` | Files: copilot/triage.py | Done when: the R20 to R23 tests pass
- [ ] 5 (R19): Build `triage_message` and the `triage` command | Files: copilot/triage.py, copilot/cli.py | Done when: the R19-b, R19-c and R19-d tests pass
- [ ] 6 (G11): Add the triage score to the evals and run them once | Files: evals/run_evals.py, evals/results.md | Done when: at least 9/12 categories right; hand check of the three examples in the assignment
- [ ] 7: Final checks | Files: specs/04-triage/spec.md | Done when: `uv run pytest` is all green, you did the hand checks in the assignment (Part 7), the spec Status is Done, and spec, plan, tasks and code agree
