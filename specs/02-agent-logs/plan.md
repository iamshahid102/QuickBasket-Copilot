# Plan: Support chat agent and logs

- Spec: specs/02-agent-logs/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build the logger first (no AI), then the agent, then the terminal. `log_event` and `summarize_logs` are plain Python. `build_agent(model, store, checkpointer=None, log_path=...)` calls LangChain 1.x `create_agent` with: the 5 tools as closures over the given store, a system prompt made by one function (policies, date, behaviours, and later the security rules), an in-memory saver when none is given, and middleware. Verify every LangChain call against the installed version and the docs (AGENTS.md section 6). Tests use the fake model; the chat is tested through small functions that take the input and output as arguments.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/logs.py | new | `log_event`, `summarize_logs`, the log middleware (message in and out, every tool call, errors) |
| copilot/agent.py | new | `TOOL_NAMES`, the 5 tools, `build_system_prompt`, `build_agent` |
| copilot/cli.py | new | the `chat` loop and the `logs` command (`triage` comes later in the bonus) |
| tests/test_logs.py | new | tests for L1 to L8 |
| tests/test_agent.py | new | tests for R24 to R29 |
| tests/fakes.py | changed only if needed | the fake model may need to script a tool error or a reply with no text; keep it network free |
| copilot/store.py | unchanged | used as is (it keeps `data_dir` and `today`) |
| copilot/config.py | changed | error message no longer contains a literal model name, so no model name is in the code (R29) |

## 3. Data
One log line (TECH-REQUIREMENTS section 6):
```
{"time": "2026-12-21T14:05:09", "level": "INFO", "event": "tool_call", "thread_id": "3f2a...", "tool": "check_refund", "args": {"order_id": "QB-1003", "sku": "E-401", "reason": "damaged"}, "ok": true, "ms": 3}
```
A chat ID is the `thread_id` in the agent's config (`{"configurable": {"thread_id": ...}}`). The chat memory lives in the checkpointer. Marker phrases for the R25-c test (the prompt must contain each, ignoring capitals): `never invent`, `check_refund before`, `customer's language`, `only about QuickBasket`, `create a ticket`, `apologise`.
No data lives in module-level variables: the store, the log path and the checkpointer are passed into `build_agent` and held by the agent.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| log_event(path, event, level="INFO", **fields) | path, name, level, details | the line as a dict; writes one JSON line; masks every text (also inside dicts and lists); removes the API key value; makes the folder | L1 to L5 |
| summarize_logs(path) | path | dict with exactly the 8 keys; zeros when the file is missing; skips bad lines | L7 |
| TOOL_NAMES | none | the 5 names in the contract order | R24 |
| build_system_prompt(store) | a store | text: behaviours, policies, today's date (security rules are added in Feature 3) | R25 |
| build_agent(model, store, checkpointer=None, log_path="logs/copilot.jsonl") | model, store, saver, path | the agent from `create_agent` | R24 to R29 |
| log middleware (custom) | runs inside the agent | `message_in` when the run starts, `message_out` when it ends, `tool_call` around each tool, `error` when a tool breaks | L3, L5 |
| tool error handling (`ToolErrorMiddleware`) | an `on_error` function | returns a short plain message that names the tool and the error type; no traceback | R28 |
| chat_loop(agent, read, write, log_path) | agent, input and output functions | runs the chat: a new chat ID, `new`, `exit`, tool steps shown, reply printed at the end | R26, R27 |
| main(argv) | `chat`, `logs`, `logs --last N` | runs the command | R27, L8 |

## 5. Screens
Terminal only. `chat`: a prompt, lines like `...using get_order` while it works, then the reply. `new` prints a short "new chat" line. `exit` ends. `logs` prints 8 labelled numbers. `logs --last 20` prints one easy line per log line, like `14:05:09 INFO tool_call check_refund ok 3ms`.

Middleware order (written here, as AGENTS.md asks; test it): `[log middleware, tool error middleware]`. The log middleware is first, so for the "before" hooks it runs first (so `message_in` is written before any later check) and for the "after" hooks it runs last (so `message_out` shows the final reply). Feature 3 adds its middleware after the log middleware and this order is checked again in that plan.

## 6. Test plan
Every acceptance criterion has its own test. Parametrised tests (one test, several inputs) are fine.

| Test name | Checks criterion | Test file |
|---|---|---|
| test_R24a_exactly_five_tools_with_contract_names | R24-a | tests/test_agent.py |
| test_R24b_tool_inputs_have_the_exact_names | R24-b | tests/test_agent.py |
| test_R24c_every_tool_has_a_real_description | R24-c | tests/test_agent.py |
| test_R24d_get_order_runs_and_result_is_in_the_chat | R24-d | tests/test_agent.py |
| test_R24e_get_order_unknown_says_not_found | R24-e | tests/test_agent.py |
| test_R24f_find_products_runs | R24-f | tests/test_agent.py |
| test_R24g_check_refund_runs | R24-g | tests/test_agent.py |
| test_R24h_issue_refund_runs_the_store_refund | R24-h | tests/test_agent.py |
| test_R24i_create_ticket_runs | R24-i | tests/test_agent.py |
| test_R24j_tool_results_are_text | R24-j | tests/test_agent.py |
| test_R25a_policies_are_in_the_instructions | R25-a | tests/test_agent.py |
| test_R25b_todays_date_is_in_the_instructions | R25-b | tests/test_agent.py |
| test_R25c_behaviour_rules_are_in_the_instructions | R25-c | tests/test_agent.py |
| test_R25d_instructions_come_with_every_model_call | R25-d | tests/test_agent.py |
| test_R26a_same_chat_remembers | R26-a | tests/test_agent.py |
| test_R26b_different_chat_remembers_nothing | R26-b | tests/test_agent.py |
| test_R26c_two_agents_share_nothing | R26-c | tests/test_agent.py |
| test_R26d_own_checkpointer_is_used_when_given | R26-d | tests/test_agent.py |
| test_R26e_each_chat_has_a_new_thread_id | R26-e | tests/test_agent.py |
| test_R27a_tool_steps_are_shown_while_working | R27-a | tests/test_agent.py |
| test_R27b_reply_is_printed_once_at_the_end | R27-b | tests/test_agent.py |
| test_R27c_new_and_exit_work | R27-c | tests/test_agent.py |
| test_R27d_empty_line_is_ignored | R27-d | tests/test_agent.py |
| test_R28a_broken_tool_does_not_crash_the_chat | R28-a | tests/test_agent.py |
| test_R28b_model_gets_a_short_plain_error | R28-b | tests/test_agent.py |
| test_R28c_chat_continues_after_a_broken_tool | R28-c | tests/test_agent.py |
| test_R28d_broken_tool_is_in_the_log | R28-d | tests/test_agent.py |
| test_R29a_no_key_or_model_name_in_the_code | R29-a | tests/test_agent.py |
| test_R29b_agent_uses_the_model_it_is_given | R29-b | tests/test_agent.py |
| test_L1a_one_json_line_per_event | L1-a | tests/test_logs.py |
| test_L1b_log_event_makes_the_folder_and_returns_the_line | L1-b | tests/test_logs.py |
| test_L2a_every_line_has_time_level_event_thread | L2-a | tests/test_logs.py |
| test_L2b_unknown_level_is_refused | L2-b | tests/test_logs.py |
| test_L3a_a_chat_turn_makes_the_events_in_order | L3-a | tests/test_logs.py |
| test_L3b_error_event_has_where_and_error | L3-b | tests/test_logs.py |
| test_L4a_personal_data_is_masked_everywhere_in_a_line | L4-a | tests/test_logs.py |
| test_L4b_message_text_is_cut_to_500_after_masking | L4-b | tests/test_logs.py |
| test_L4c_the_api_key_is_never_logged | L4-c | tests/test_logs.py |
| test_L6a_approval_line_has_tool_decision_reason | L6-a | tests/test_logs.py |
| test_L5a_tool_call_line_has_tool_args_ok_ms | L5-a | tests/test_logs.py |
| test_L5b_refused_by_the_rules_is_still_ok | L5-b | tests/test_logs.py |
| test_L5c_a_crash_makes_ok_false | L5-c | tests/test_logs.py |
| test_L7a_summary_counts_every_kind | L7-a | tests/test_logs.py |
| test_L7b_summary_has_exactly_the_8_keys | L7-b | tests/test_logs.py |
| test_L7c_missing_or_empty_file_gives_zeros | L7-c | tests/test_logs.py |
| test_L7d_bad_lines_are_skipped | L7-d | tests/test_logs.py |
| test_L7e_summary_matches_a_real_chat | L7-e | tests/test_logs.py |
| test_L8a_logs_command_prints_the_summary | L8-a | tests/test_logs.py |
| test_L8b_logs_last_prints_the_last_lines_readably | L8-b | tests/test_logs.py |
| test_L8c_logs_command_without_a_file_is_friendly | L8-c | tests/test_logs.py |

## 7. Risks
- Old LangChain code from AI tools (`AgentExecutor`). Check by reading the imports in review.
- Reading the chat ID inside a middleware hook: check how in the docs for the installed version, and test L3-a (every line carries the ID).
- A tool error stops the whole run by default. `ToolErrorMiddleware` needs an `on_error` function that returns text, or the error escapes (R28-a).
- Masking must happen before cutting to 500 characters (L4-b), or half a phone number can be left.
- The API key can appear inside an error message from the provider. `log_event` removes the key value (L4-c).
- R24-h has to be updated in Feature 3 when approval is added; record that in the Feature 3 Change log.
- Tests that need the key or the network mean the real model was used by accident. Run the tests with Wi-Fi off.
