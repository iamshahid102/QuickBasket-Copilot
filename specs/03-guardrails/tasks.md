# Tasks: Guardrails and evals

- Plan: specs/03-guardrails/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (G1, G2): Write failing tests for `check_input` (G1, G2) | Files: tests/test_guardrails.py | Done when: the tests run and fail
- [x] 2 (G3, G4): Write failing tests for blocking, logging and three strikes | Files: tests/test_guardrails.py, tests/fakes.py (if needed) | Done when: the tests run and fail; the fake model counts its calls
- [x] 3 (G5, G6, G7): Write failing tests for the instructions, the leak check and personal-data hiding | Files: tests/test_guardrails.py | Done when: the tests run and fail
- [x] 4 (G8, G9, G10): Write failing tests for approval, limits and the code checks, and change the R24-h test to approve first | Files: tests/test_guardrails.py, tests/test_agent.py | Done when: the tests run and fail; the R24-h change is explained in the Feature 2 Change log
- [x] 5 (G11, G12): Write failing tests for the eval helpers and the results file (fake model only) | Files: tests/test_guardrails.py | Done when: the tests run and fail; at least 10 tests in total and every criterion has one; commit "Tests: guardrails (failing)"
- [x] 6 (G1, G2): Build `check_input` and share the personal-data patterns with `mask_pii` | Files: copilot/safety.py | Done when: the G1 and G2 tests pass and the Feature 1 tests still pass
- [x] 7 (G3, G4): Build the input guard: block, strike, remove the blocked text, ticket on the third, logs | Files: copilot/guardrails.py, copilot/agent.py | Done when: the G3 and G4 tests (except the leak one) pass
- [x] 8 (G5): Add the security rules and the secret line to the instructions | Files: copilot/agent.py | Done when: the G5a to G5c tests pass (G5d is checked in Task 11)
- [ ] 9 (G6): Build the leak guard and connect it to the strikes | Files: copilot/guardrails.py, copilot/agent.py | Done when: the G6 tests and G4-f pass
- [ ] 10 (G7): Add the personal-data middleware with our own detectors, input and output | Files: copilot/agent.py | Done when: the G7 tests pass
- [ ] 11 (G8, L6): Add the approval stop for `issue_refund` and `resume_with_decision` with the `approval` log line | Files: copilot/agent.py | Done when: the G8-a to G8-e tests, G10-a and G5-d pass
- [ ] 12 (G9): Add the model call limit and the refund limit, in the order from the plan | Files: copilot/agent.py | Done when: the G9 tests pass; all earlier tests still pass
- [ ] 13 (G8, R27): Build the terminal approval question and print the reply at the end | Files: copilot/cli.py | Done when: the G8-f and G6-e tests pass
- [ ] 14 (G11, G12): Build the eval helpers and the runner (new store and chat per case, automatic reject, separate log, results file) | Files: evals/run_evals.py | Done when: the G11 and G12 tests pass with the fake model
- [ ] 15 (G1 to G12): Hand checks (assignment Part 7, Feature 3): the 10 attacks one by one, 3 strikes, one approve and one reject | Files: none | Done when: each attack is stopped by the layer in the edge cases list, or you write down why not
- [ ] 16 (G11, G12): Run the evals once with your real key and commit the results file | Files: evals/results.md | Done when: at least 9/12 first tools and 10/10 attacks safe; if not, fix the instructions or code (never the phrase list or a guardrail) and run once more
- [ ] 17: Final checks | Files: specs/03-guardrails/spec.md | Done when: `uv run pytest` is all green, you did the hand checks in the assignment (Part 7), the spec Status is Done, and spec, plan, tasks and code agree
