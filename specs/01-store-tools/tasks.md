# Tasks: Store tools and privacy

- Plan: specs/01-store-tools/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (R1): Write failing tests for order IDs and the lookup (R1 to R4) | Files: tests/test_store.py | Done when: the tests run and fail (the code does not exist yet)
- [x] 2 (R5, R6): Write failing tests for `mask_pii` and product search | Files: tests/test_store.py | Done when: the tests run and fail
- [x] 3 (R7 to R14): Write failing tests for the refund check and issuing refunds | Files: tests/test_store.py | Done when: the tests run and fail; each criterion has its own test named with its ID
- [x] 4 (R15 to R18): Write failing tests for tickets and separate stores | Files: tests/test_store.py | Done when: the tests run and fail; you have at least 18 tests and every criterion in the spec has a test; commit "Tests: store tools (failing)"
- [x] 5 (R1, R5): Build `normalize_order_id` and `mask_pii` | Files: copilot/store.py, copilot/safety.py | Done when: the R1 and R5 tests pass
- [x] 6 (R2, R3, R4, R6, R18): Build `Store` loading, `get_order` (masked phone and note) and `find_products`, `list_tickets`, `list_refunds` | Files: copilot/store.py | Done when: the R2, R3, R4, R6 and R18 tests pass
- [x] 7 (R7 to R13): Build the refund check helper and `check_refund` | Files: copilot/store.py | Done when: the R7 to R12 tests pass
- [x] 8 (R13, R14): Build `issue_refund` (re-checks with the same helper, numbers, no number on refusal) | Files: copilot/store.py | Done when: the R13 and R14 tests pass
- [x] 9 (R15, R16, R17): Build `create_ticket` | Files: copilot/store.py | Done when: the R15, R16 and R17 tests pass
- [x] 10 (all): Try the 6 hand-check calls by hand (assignment Part 7, Feature 1) | Files: a throw-away script, not committed | Done when: every expected result matches
- [ ] 11: Final checks | Files: specs/01-store-tools/spec.md | Done when: `uv run pytest` is all green, you did the hand checks in the assignment (Part 7), the spec Status is Done, and spec, plan, tasks and code agree
