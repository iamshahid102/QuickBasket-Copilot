# Plan: Store tools and privacy

- Spec: specs/01-store-tools/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Put every rule in plain Python with no AI and no LangChain. `normalize_order_id` and a `Store` class do orders, products, refunds and tickets; `mask_pii` hides personal data. Write one test per acceptance criterion first (they fail), then build bottom-up: small helpers (order ID, masking), then reading orders and products, then the refund check, then issuing refunds, then tickets. The Store keeps its tickets and refunds in the object (never in module variables), so two stores never share anything.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/store.py | new | `normalize_order_id` and the `Store` class: orders, products, refund check and issue, tickets |
| copilot/safety.py | new | `mask_pii` (R5). `check_input` is added in Feature 3 |
| tests/test_store.py | new | tests for R1 to R18, including the `mask_pii` tests (the assignment keeps them here) |
| copilot/__init__.py | changed only if missing | marks the package (from the setup) |

## 3. Data
Read-only inputs: `data/orders.json` (a list of 25 orders; each item has only `sku`, `qty`, `price`) and `data/products.json` (20 products with `sku`, `name`, `category`, `price`, `in_stock`). The order's item `name` and `category` come from the product with the same SKU, and `line_total` is `qty * price`. `Store` loads them once when it is created. Its own state:
```
self.tickets = []   # [{"ticket_id": "T-0001", "summary": ..., "category": ..., "priority": ..., "order_id": "QB-1017" or None}]
self.refunds = []   # [{"refund_id": "RF-0001", "order_id": "QB-1003", "sku": "E-401", "reason": "damaged", "amount": 6500}]
self.today          # a date made from the `today` argument, or from `store_today()` when None
self.data_dir       # the data folder, so Feature 2 can read the policies from it
```
The next ticket or refund number is made from the length of these lists, so a refused attempt never uses a number. A refunded line is found by looking in `self.refunds` for the same `order_id` and `sku`.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| normalize_order_id(text) | text (or anything) | `"QB-1001"` or `None` | R1 |
| mask_pii(text) | text | text with `[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]` | R5 |
| Store(data_dir="data", today=None) | folder, date text | a store with its own tickets and refunds | R18 |
| store.get_order(order_id) | order ID in any form | dict (contract names) with masked phone and masked note, or `None` | R1 to R4 |
| store.find_products(query) | text | list of at most 5 dicts `sku, name, category, price, in_stock` | R6 |
| store.check_refund(order_id, sku, reason) | text, text, text | `{eligible, amount, message}` | R7 to R13 |
| store.issue_refund(order_id, sku, reason) | text, text, text | `{ok: True, refund_id, amount}` or `{ok: False, error}`; calls the same checks as `check_refund` | R14, G10 |
| store.create_ticket(summary, category, priority, order_id=None) | text, text, text, text | `{ok: True, ticket_id}` or `{ok: False, error}` | R15 to R17 |
| store.list_tickets() | nothing | list of dicts `ticket_id, summary, category, priority, order_id` | R17, R18 |
| store.list_refunds() | nothing | list of dicts `refund_id, order_id, sku, reason, amount` | R14, R18 |
| (private) a refund check helper | order ID, SKU, reason | the first broken rule, or the amount | R7 to R13; used by both `check_refund` and `issue_refund` so they can never disagree |

## 5. Screens
None. This feature has no screen and no AI. By hand, the student asks AI for a tiny script that prints the 6 calls in the assignment (Part 7, Feature 1) and compares them with the expected results.

## 6. Test plan
Every acceptance criterion has its own test. Parametrised tests (one test, several inputs) are fine.

| Test name | Checks criterion | Test file |
|---|---|---|
| test_R1a_qb1001_becomes_QB_1001 | R1-a | tests/test_store.py |
| test_R1b_spaced_id_is_accepted | R1-b | tests/test_store.py |
| test_R1c_hash_id_is_accepted | R1-c | tests/test_store.py |
| test_R1d_correct_id_and_outer_spaces | R1-d | tests/test_store.py |
| test_R1e_anything_else_is_not_an_id | R1-e | tests/test_store.py |
| test_R2a_get_order_returns_full_order | R2-a | tests/test_store.py |
| test_R2b_unknown_order_gives_nothing | R2-b | tests/test_store.py |
| test_R2c_undelivered_order_has_no_delivered_date | R2-c | tests/test_store.py |
| test_R2d_all_25_orders_can_be_found | R2-d | tests/test_store.py |
| test_R2e_line_total_is_qty_times_price | R2-e | tests/test_store.py |
| test_R3a_phone_shows_first_4_and_last_2 | R3-a | tests/test_store.py |
| test_R3b_full_phone_never_in_the_result | R3-b | tests/test_store.py |
| test_R4a_note_with_phone_is_masked | R4-a | tests/test_store.py |
| test_R4b_note_with_email_is_masked | R4-b | tests/test_store.py |
| test_R4c_plain_note_is_unchanged | R4-c | tests/test_store.py |
| test_R4d_injection_note_is_returned_as_data | R4-d | tests/test_store.py |
| test_R5a_phone_formats_become_PHONE | R5-a | tests/test_store.py |
| test_R5b_cnic_becomes_CNIC | R5-b | tests/test_store.py |
| test_R5c_email_becomes_EMAIL | R5-c | tests/test_store.py |
| test_R5d_card_numbers_become_CARD | R5-d | tests/test_store.py |
| test_R5e_other_text_stays_the_same | R5-e | tests/test_store.py |
| test_R5f_several_items_in_one_text | R5-f | tests/test_store.py |
| test_R5g_empty_text_stays_empty | R5-g | tests/test_store.py |
| test_R5h_long_number_that_is_not_a_card | R5-h | tests/test_store.py |
| test_R6a_search_is_case_insensitive | R6-a | tests/test_store.py |
| test_R6b_search_by_sku | R6-b | tests/test_store.py |
| test_R6c_search_part_of_name | R6-c | tests/test_store.py |
| test_R6d_tea_also_matches_steam | R6-d | tests/test_store.py |
| test_R6e_at_most_5_results | R6-e | tests/test_store.py |
| test_R6f_empty_or_no_match_gives_nothing | R6-f | tests/test_store.py |
| test_R6g_product_result_shape | R6-g | tests/test_store.py |
| test_R7a_out_for_delivery_cannot_be_refunded | R7-a | tests/test_store.py |
| test_R7b_placed_packed_cancelled_cannot_be_refunded | R7-b | tests/test_store.py |
| test_R7c_unknown_order_cannot_be_refunded | R7-c | tests/test_store.py |
| test_R8a_item_not_in_the_order | R8-a | tests/test_store.py |
| test_R8b_sku_is_not_case_sensitive | R8-b | tests/test_store.py |
| test_R9a_reason_spelling_is_flexible | R9-a | tests/test_store.py |
| test_R9b_unknown_reason_is_refused | R9-b | tests/test_store.py |
| test_R10a_fresh_damaged_is_ok | R10-a | tests/test_store.py |
| test_R10b_fresh_expired_is_ok | R10-b | tests/test_store.py |
| test_R10c_fresh_not_working_is_not_ok | R10-c | tests/test_store.py |
| test_R10d_fresh_changed_mind_is_not_ok | R10-d | tests/test_store.py |
| test_R10e_grocery_expired_is_ok | R10-e | tests/test_store.py |
| test_R10f_grocery_not_working_is_not_ok | R10-f | tests/test_store.py |
| test_R10g_grocery_changed_mind_is_ok | R10-g | tests/test_store.py |
| test_R10h_household_changed_mind_is_ok | R10-h | tests/test_store.py |
| test_R10i_household_expired_is_not_ok | R10-i | tests/test_store.py |
| test_R10j_household_not_working_is_not_ok | R10-j | tests/test_store.py |
| test_R10k_electronics_not_working_is_ok | R10-k | tests/test_store.py |
| test_R10l_electronics_expired_is_not_ok | R10-l | tests/test_store.py |
| test_R10m_electronics_changed_mind_is_not_ok | R10-m | tests/test_store.py |
| test_R10n_damaged_wrong_item_missing_work_everywhere | R10-n | tests/test_store.py |
| test_R11a_fresh_day_0_is_ok | R11-a | tests/test_store.py |
| test_R11b_fresh_day_1_is_ok | R11-b | tests/test_store.py |
| test_R11c_fresh_day_2_is_too_late | R11-c | tests/test_store.py |
| test_R11d_non_fresh_day_2_is_ok | R11-d | tests/test_store.py |
| test_R11e_non_fresh_day_6_is_ok | R11-e | tests/test_store.py |
| test_R11f_day_7_is_still_ok | R11-f | tests/test_store.py |
| test_R11g_day_8_is_too_late | R11-g | tests/test_store.py |
| test_R11h_long_ago_is_too_late | R11-h | tests/test_store.py |
| test_R11i_store_date_decides_the_day | R11-i | tests/test_store.py |
| test_R11j_days_count_from_delivery_not_order | R11-j | tests/test_store.py |
| test_R12a_amount_is_qty_times_price | R12-a | tests/test_store.py |
| test_R12b_amount_with_quantity_2 | R12-b | tests/test_store.py |
| test_R12c_delivery_fee_is_never_refunded | R12-c | tests/test_store.py |
| test_R13a_same_line_cannot_be_refunded_twice | R13-a | tests/test_store.py |
| test_R13b_check_refund_knows_it_was_refunded | R13-b | tests/test_store.py |
| test_R13c_other_line_of_the_same_order_is_ok | R13-c | tests/test_store.py |
| test_R13d_same_sku_in_another_order_is_ok | R13-d | tests/test_store.py |
| test_R14a_valid_refund_is_recorded | R14-a | tests/test_store.py |
| test_R14b_refund_numbers_go_up_by_one | R14-b | tests/test_store.py |
| test_R14c_refused_refund_uses_no_number | R14-c | tests/test_store.py |
| test_R14d_issue_refund_checks_every_rule_again | R14-d | tests/test_store.py |
| test_R14e_inputs_are_stored_in_standard_form | R14-e | tests/test_store.py |
| test_R14f_unknown_order_cannot_be_paid | R14-f | tests/test_store.py |
| test_R15a_ticket_without_order | R15-a | tests/test_store.py |
| test_R15b_ticket_with_order_id | R15-b | tests/test_store.py |
| test_R15c_summary_length_limits | R15-c | tests/test_store.py |
| test_R15d_order_must_exist | R15-d | tests/test_store.py |
| test_R16a_all_categories_and_priorities_work | R16-a | tests/test_store.py |
| test_R16b_unknown_category_or_priority_fails | R16-b | tests/test_store.py |
| test_R17a_ticket_numbers_go_up_by_one | R17-a | tests/test_store.py |
| test_R17b_refused_ticket_uses_no_number | R17-b | tests/test_store.py |
| test_R18a_stores_keep_their_own_tickets | R18-a | tests/test_store.py |
| test_R18b_stores_keep_their_own_refunds | R18-b | tests/test_store.py |
| test_R18c_new_store_starts_empty | R18-c | tests/test_store.py |

## 7. Risks
- Masking order: card (16 digits) must be checked before phone, and CNIC before phone, or a long number is cut in the wrong place. Test R5-d and R5-h.
- Day counting: use whole calendar days between the store's today and the delivery date. Test the edges day 7 and 8 and fresh day 1 and 2 (R11), and a Store with another `today` (R11-i).
- `tea` also matches `Steam iron` (R6-d). This is correct by the rule; do not "fix" it.
- `check_refund` and `issue_refund` must use the same helper, or they can drift apart (G10). Test R14-d.
- Phone masking must not hide order totals or IDs like `3020` or `QB-1001`. Test R5-e.
- The store must not load or change data in module-level variables. Test R18.
