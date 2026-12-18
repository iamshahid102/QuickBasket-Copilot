# Tasks: Support chat agent and logs

- Plan: specs/02-agent-logs/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (L1 to L5, L7, L8): Write failing tests for the log file, the summary and the `logs` command | Files: tests/test_logs.py | Done when: the tests run and fail
- [x] 2 (R24, R25, R29): Write failing tests for the 5 tools, the instructions and the settings (scripted with the fake model) | Files: tests/test_agent.py | Done when: the tests run and fail
- [x] 3 (R26, R27, R28, L3, L5): Write failing tests for memory, the terminal chat, a broken tool and the chat events | Files: tests/test_agent.py, tests/test_logs.py, tests/fakes.py (only if needed) | Done when: the tests run and fail; at least 8 tests and every criterion has one; commit "Tests: agent and logs (failing)"
- [x] 4 (L1, L2, L4): Build `log_event` (JSON line, masking, 500 cut, key removal, folder) | Files: copilot/logs.py | Done when: the L1, L2, L3-b, L4 and L6-a tests pass
- [x] 5 (L7): Build `summarize_logs` | Files: copilot/logs.py | Done when: the L7-a to L7-d tests pass
- [x] 6 (R24, R25): Build the 5 tools, `TOOL_NAMES` and `build_system_prompt` | Files: copilot/agent.py | Done when: the R24 and R25 tests pass
- [x] 7 (R26, R28, R29): Build `build_agent` with `create_agent`, the memory saver and tool error handling | Files: copilot/agent.py | Done when: the R26-a to R26-d, R28 (without log), R29 tests pass
- [x] 8 (L3, L5, R28): Build the log middleware (`message_in`, `message_out`, `tool_call`, `error`) and add it first | Files: copilot/logs.py, copilot/agent.py | Done when: the L3-a, L5, R28-d and L7-e tests pass
- [x] 9 (R26, R27): Build the `chat` loop (new chat ID, `new`, `exit`, tool steps, reply at the end) | Files: copilot/cli.py | Done when: the R26-e and R27 tests pass
- [x] 10 (L8): Build the `logs` and `logs --last N` commands | Files: copilot/cli.py | Done when: the L8 tests pass
- [x] 11 (all): Try the 5-message chat and the log check by hand (assignment Part 7, Feature 2). Do not test refunds yet | Files: none | Done when: the chat behaves as listed; the log tells the story; searching the log for `0300-1234567` finds nothing
- [x] 12: Final checks | Files: specs/02-agent-logs/spec.md | Done when: `uv run pytest` is all green, you did the hand checks in the assignment (Part 7), the spec Status is Done, and spec, plan, tasks and code agree
