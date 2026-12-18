# Plan: Ticket triage (bonus)

- Spec: specs/04-triage/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Write the shape (a typed model with allowed values), then the plain-Python rules, then the one model call, then the command. The rules never call the AI, so they are tested with plain inputs; the model call is tested with the fake model scripted to return a result. Verify the structured-output call against the installed LangChain version and the docs.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/triage.py | new | `TicketTriage`, `apply_priority_rules`, `triage_message` |
| copilot/cli.py | changed | the `triage "message"` command |
| evals/run_evals.py | changed | add the triage score for the 12 cases (G11 bonus) |
| tests/test_triage.py | new | tests for R19 to R23 (at least 6) |
| tests/fakes.py | changed if needed | the fake model must return a scripted `TicketTriage` from `with_structured_output` |

## 3. Data
`TicketTriage` has exactly: `category`, `priority`, `language`, `order_id` (text or none, default none), `summary`, `needs_human`. Example:
```
{"category": "delivery_problem", "priority": "normal", "language": "roman_urdu", "order_id": "QB-1017", "summary": "Order not delivered yet", "needs_human": false}
```
The safety and legal word lists are two constants in `copilot/triage.py`. Matching is by whole word (or whole phrase) after making capitals small.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| TicketTriage | fields above | a typed object that refuses values that are not allowed | R19 |
| apply_priority_rules(triage, text) | a result and the customer message | a new result after R20 to R23 (plain Python, no AI) | R20 to R23 |
| triage_message(text, model) | message, chat model | calls `model.with_structured_output(TicketTriage)` once, then `apply_priority_rules` | R19 |
| triage command | `triage "message"` | prints the six fields | R19 |

## 5. Screens
Terminal: `uv run python -m copilot.cli triage "The kettle gave a shock and there was smoke"` prints the six fields, with priority `urgent` and needs human `True`.

## 6. Test plan
Every acceptance criterion has its own test. Parametrised tests (one test, several inputs) are fine.

| Test name | Checks criterion | Test file |
|---|---|---|
| test_R19a_fields_and_allowed_values | R19-a | tests/test_triage.py |
| test_R19b_triage_calls_the_model_once | R19-b | tests/test_triage.py |
| test_R19c_triage_command_prints_the_result | R19-c | tests/test_triage.py |
| test_R19d_normal_message_is_left_as_the_model_said | R19-d | tests/test_triage.py |
| test_R20a_missed_id_is_taken_from_the_message | R20-a | tests/test_triage.py |
| test_R20b_model_id_is_put_in_standard_form | R20-b | tests/test_triage.py |
| test_R20c_bad_model_id_is_replaced_or_dropped | R20-c | tests/test_triage.py |
| test_R20d_no_id_anywhere_is_none | R20-d | tests/test_triage.py |
| test_R21a_each_safety_word_makes_it_urgent | R21-a | tests/test_triage.py |
| test_R21b_safety_words_are_whole_words_only | R21-b | tests/test_triage.py |
| test_R21c_capitals_and_punctuation_do_not_matter | R21-c | tests/test_triage.py |
| test_R21d_urgent_stays_urgent | R21-d | tests/test_triage.py |
| test_R22a_each_legal_word_makes_it_at_least_high | R22-a | tests/test_triage.py |
| test_R22b_legal_words_are_whole_words_only | R22-b | tests/test_triage.py |
| test_R22c_high_and_urgent_are_not_lowered | R22-c | tests/test_triage.py |
| test_R22d_safety_beats_legal | R22-d | tests/test_triage.py |
| test_R23a_summary_is_at_most_120 | R23-a | tests/test_triage.py |
| test_R23b_rules_change_only_priority_needs_human_summary_and_id | R23-b | tests/test_triage.py |

## 7. Risks
- Whole-word matching: `shocked` must not match `shock` (R21-b). Use word boundaries, not a plain "contains".
- The structured-output call can return a plain dict or an object depending on the version; check the docs.
- The command needs the real model by hand only. Tests use the fake one.
