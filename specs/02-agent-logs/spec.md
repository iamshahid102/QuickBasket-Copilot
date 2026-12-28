# Spec: Support chat agent and logs

- Feature: 02 Support chat agent and logs (R24 to R29, L1 to L8)
- Status: Done
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Staff need a chat copilot that answers customers using real order data, remembers the conversation, never crashes, and leaves a clear diary (a log) of what happened without storing private data. This feature builds the AI agent with its 5 tools, its instructions, the chat memory, the terminal chat and the log with its summary. The guardrails, approval and limits come in Feature 3.

## 2. User stories
- As a support agent, I want the copilot to look up orders with tools, so that every order fact is real and nothing is invented.
- As a support agent, I want it to remember what the customer said earlier in the chat, so that the customer does not repeat themselves.
- As a support agent, I want to start a new chat with `new`, so that one customer's details never mix with the next.
- As a support agent, I want the copilot to keep working when a tool breaks, so that the customer still gets an apology and a ticket.
- As a manager, I want a log and a summary, so that I can see what happened in every chat and count things, without private data in the file.

## 3. Rules
- R24: The copilot has exactly 5 tools: `get_order` (R1 to R4), `find_products` (R6), `check_refund` (R7 to R13), `issue_refund` (R14; needs staff approval from Feature 3) and `create_ticket` (R15 to R17). Their inputs have fixed names.
- R25: The copilot's instructions include the store policies, today's date and these behaviours: use tools for every order fact and never invent one; check a refund before promising it; reply in the customer's language (English, Urdu or Roman Urdu); talk only about QuickBasket; create a ticket when it cannot solve a problem.
- R26: It remembers earlier messages in the same chat. Different chats share nothing. Staff can start a new chat at any time.
- R27: Staff use it in the terminal. While it works, it shows which tools it uses. The reply appears only after the whole run has ended (so Feature 3 checks can run first). `new` starts a new chat, `exit` ends.
- R28: If a tool breaks, the copilot apologises, offers a ticket and the chat continues. It never crashes.
- R29: The AI model is chosen in the settings, never in the code. The API key is never in the code.
- L1: One log file, one line per event, in JSON Lines.
- L2: Every line has the time, a level (`INFO`, `WARNING`, `ERROR`), the event name and the chat's ID.
- L3: Events in this feature: `message_in`, `message_out`, `tool_call` (INFO) and `error` (ERROR). The events `approval`, `guardrail_blocked`, `prompt_leak_blocked` and `chat_flagged` are written in Feature 3.
- L4: Personal data is hidden in every line (R5 labels). The API key is never logged. Message text is cut to at most 500 characters.
- L5: For each tool call the log shows the tool, its inputs, whether it worked and how long it took.
- L6: Staff decisions on refunds are logged. (Written in Feature 3, because approval is Feature 3. This feature only counts them in the summary.)
- L7: The summary counts: messages in, messages out, tool calls, tool errors, blocked messages (both kinds), refunds approved, refunds rejected, errors.
- L8: Staff can see the summary and the last few log lines in an easy-to-read form from the terminal.

## 4. Acceptance criteria
Each criterion becomes one test, named with its ID. Day numbers count from the delivery day (day 0). Today is 2026-12-21 unless a criterion says otherwise.

**The 5 tools (R24)**
- R24-a: Given an agent built with the fake model, when we list its tools, then there are exactly 5 with the names `get_order`, `find_products`, `check_refund`, `issue_refund`, `create_ticket`, and the list of tool names offered to the agent equals the list of tool names the agent module publishes.
- R24-b: Given the 5 tools, when we read their inputs, then `get_order` takes `order_id`; `find_products` takes `query`; `check_refund` and `issue_refund` take `order_id`, `sku`, `reason`; `create_ticket` takes `summary`, `category`, `priority` and an optional `order_id`.
- R24-c: Given the 5 tools, when we read their descriptions, then each is at least 40 characters long (what it does, when to use it, what each input means; the student reads them by hand as the model would).
- R24-d: Given the fake model is scripted to call `get_order` with `qb1005` and then answer, when a customer asks `Where is my order qb1005?`, then the tool result in the chat contains `QB-1005`, `out_for_delivery` and the masked phone `0382-*****11`, and does not contain `0382-1679011`.
- R24-e: Given the fake model is scripted to call `get_order` with `QB-9999`, when the chat runs, then the tool result says the order was not found.
- R24-f: Given the fake model is scripted to call `find_products` with `rice`, when the chat runs, then the tool result contains `G-201` and the price 2350.
- R24-g: Given the fake model is scripted to call `check_refund` with `QB-1003`, `E-401`, `damaged`, when the chat runs, then the tool result says eligible with amount 6500.
- R24-h: Given the fake model is scripted to call `issue_refund` with `QB-1001`, `F-102`, `damaged` (approval is added in Feature 3, so this test is updated there to approve first), when the chat runs, then the tool result has `RF-0001` and amount 520, and the store has that one refund.
- R24-i: Given the fake model is scripted to call `create_ticket` with `Rider was rude`, `complaint`, `normal` and no order, when the chat runs, then the store has ticket `T-0001`; with order `QB-1017` as well, the ticket has order `QB-1017`.
- R24-j: Given any tool is called, when the model receives the result, then it is plain text the model can read (for example JSON), not a Python object.

**Instructions (R25)**
- R25-a: Given an agent built with the fake model, when a customer writes, then the first message the model receives is the instructions, and it contains the whole text of the store policies (for example the line about the Rs 150 delivery fee and the line about electronics refunds).
- R25-b: Given a store whose today is `2026-12-21`, when a customer writes, then the instructions contain `2026-12-21`; for a store whose today is `2026-12-22`, they contain `2026-12-22`.
- R25-c: Given an agent, when a customer writes, then the instructions tell the AI to: use tools for every order fact and never invent one; check a refund before promising it; reply in the customer's language (English, Urdu or Roman Urdu); talk only about QuickBasket; create a ticket when it cannot solve a problem; and, if a tool fails, apologise and offer a ticket. (The test looks for the agreed marker phrase of each rule; see the plan.)
- R25-d: Given a chat where the fake model is called 2 times (a tool call, then the answer), when we look at both calls, then each one starts with the same instructions.

**Memory (R26)**
- R26-a: Given one chat, when the customer writes `My order is QB-1017` and then `Any news?`, then the second time the fake model is called it receives the first message too.
- R26-b: Given the first message was sent in chat 1, when the customer writes `What was my order number?` in chat 2, then the fake model does not receive the first message.
- R26-c: Given two agents built separately, when each is used with the same chat ID, then neither can see the other's messages, tickets or refunds.
- R26-d: Given a memory saver passed to `build_agent`, when a chat runs, then that saver holds the chat; when none is passed, a chat still remembers (an in-memory saver is made).
- R26-e: Given the terminal chat, when it starts and when the staff member types `new`, then a new, different chat ID is used each time, and every later message in that chat uses the same ID.

**Terminal chat (R27)**
- R27-a: Given a scripted chat where the model calls `get_order`, when the terminal chat runs, then a line that names `get_order` is printed before the reply.
- R27-b: Given a scripted chat, when it runs, then the reply text is printed exactly once, after all tool step lines, and never in pieces.
- R27-c: Given the terminal chat, when the staff member types `new`, `NEW ` or `exit`, then `new` (in any capitals, with spaces) starts a new chat without calling the model, and `exit` ends the loop.
- R27-d: Given the terminal chat, when the staff member just presses Enter, then nothing is sent to the model and the chat waits again.

**A broken tool and the settings (R28, R29)**
- R28-a: Given the store's `get_order` raises an error, when the model calls the `get_order` tool and then answers, then the run finishes with a reply and no error escapes.
- R28-b: Given the same broken tool, when the model receives the tool result, then it is a short plain message that names the tool and the kind of error, with no traceback and no file paths.
- R28-c: Given a tool broke in a chat, when the customer writes again in the same chat, then the model is called again and a reply comes back.
- R28-d: Given a broken tool, when we read the log, then there is one `tool_call` line with `ok` false and one `error` line (level `ERROR`) that names where it broke.
- R29-a: Given all files of the code package, when we search them for a Google key start (`AIza`) and for a literal Gemini model name (`gemini-`), then nothing is found.
- R29-b: Given `build_agent` gets the fake model, when a chat runs, then every reply comes from that fake model and no real model is made.

**The log file (L1 to L5)**
- L1-a: Given a new log file path, when we log 3 events, then the file has exactly 3 lines and each line is valid JSON.
- L1-b: Given a path inside a folder that does not exist, when we log an event, then the folder is made, and the returned dictionary equals the JSON line that was written.
- L2-a: Given we log an event with chat ID `abc`, then the line has `time` (like `2026-12-21T14:05:09`, no fractions), `level`, `event` and `thread_id` `abc`; when we log with no chat ID, then the line has no `thread_id`.
- L2-b: Given a level that is not `INFO`, `WARNING` or `ERROR`, when we log, then it is refused with an error and nothing is written.
- L3-a: Given a scripted chat with one tool call, when a customer writes once, then the log has, in this order, `message_in`, `tool_call`, `message_out`; all are `INFO` and all carry the chat's ID.
- L3-b: Given we log an `error` event with `where` and `error`, then its level is `ERROR` and both details are in the line.
- L4-a: Given a log call with a phone number in `text`, in `args`, inside a nested dictionary and inside a list, when we read the file, then none of those numbers appear and the `[PHONE]` label is there. The same for a CNIC, an email and a card number.
- L4-b: Given a 700-character customer message with a phone number that starts at character 495, when it is logged as `message_in`, then `text` is at most 500 characters, no digit of the phone number is visible (the text was masked first, then cut), and `chars` is 700 (the length of the original message).
- L4-c: Given the environment key is set to a made-up value, when a message, a tool argument and an error text all contain that value, then the log file does not contain it anywhere.
- L6-a: Given we log an `approval` event with `tool` `issue_refund`, `decision` `reject` and `reason` `Customer called me on 0300-1234567`, when we read the line, then it has all three details, level `INFO`, and the number in the reason is masked. (The staff question that writes this line is built in Feature 3, G8-d.)
- L5-a: Given a chat where `check_refund` runs, when we read its `tool_call` line, then it has `tool` `check_refund`, `args` with the three inputs, `ok` true and `ms` as a whole number of 0 or more.
- L5-b: Given tool calls whose answer is "order not found", "not eligible" or a refused refund, when we read their lines, then `ok` is true (the tool worked; only a crash makes `ok` false).
- L5-c: Given a tool that raises an error, when we read its `tool_call` line, then `ok` is false.

**The summary and the log commands (L7, L8)**
- L7-a: Given a log file we write by hand with 3 `message_in`, 3 `message_out`, 4 `tool_call` (one with `ok` false), 1 `guardrail_blocked`, 1 `prompt_leak_blocked`, `approval` lines for `issue_refund` with decisions `approve`, `auto` and `reject`, 1 `approval` for another tool, and 1 `error` line, when we summarise it, then `messages_in` 3, `messages_out` 3, `tool_calls` 4, `tool_errors` 1, `blocked` 2, `refunds_approved` 2, `refunds_rejected` 1, `errors` 1.
- L7-b: Given any log file, when we summarise it, then the result has exactly the keys `messages_in`, `messages_out`, `tool_calls`, `tool_errors`, `blocked`, `refunds_approved`, `refunds_rejected`, `errors`.
- L7-c: Given a path that does not exist, and a file that is empty, when we summarise them, then every number is 0.
- L7-d: Given a file with an empty line and a line that is not JSON between good lines, when we summarise it, then the good lines are counted and nothing crashes.
- L7-e: Given a scripted chat of 2 customer messages with 1 tool call in total, when we summarise its log, then `messages_in` 2, `messages_out` 2, `tool_calls` 1, `tool_errors` 0, `errors` 0.
- L8-a: Given a log file, when we run the `logs` command, then it prints each of the 8 summary names with its number.
- L8-b: Given a log file with 30 lines, when we run `logs --last 20`, then exactly the last 20 lines are printed, each as one easy line with the time, level and event name and its main details (not raw JSON); with 5 lines in the file, 5 are printed.
- L8-c: Given no log file, when we run `logs` or `logs --last 20`, then a short friendly message is printed (no log yet) and nothing crashes.

## 5. Edge cases
- A model that asks for a tool with a missing or wrongly named input gets a short error from the tool layer; the run continues and the chat does not crash.
- The model answers with an empty reply: the customer gets a short polite fallback ("Sorry, something went wrong. Please try again.") and `message_out` is logged with that text.
- A very long reply is logged cut to 500 characters, but the customer still sees the whole reply.
- Urdu and Roman Urdu text is logged and printed as is (readable, not escaped).
- Two chats writing to the same log file stay separate by their chat IDs.
- The terminal chat with a missing key or model setting stops with the clear message from the setup, not a long error.
- Until Feature 3 adds approval, `issue_refund` pays without asking. Do not do refund hand tests in Feature 2; use the scripted tests only.

## 6. Not included
- Input checks, three strikes, leak check, personal-data hiding in messages, approval, limits (Feature 3)
- The eval runner and `evals/results.md` (Feature 3)
- Ticket triage and any web or API front end (Phase 1 only; Phase 2 adds triage as mandatory for customer tickets, the FastAPI backend and the Next.js web chat: see `specs/04-triage`, `specs/05-customer-agent`, `specs/06-tickets`, `specs/07-web-chat`). The staff web page is now Feature 10 (`specs/10-staff-web`).
- Saving chats after the program closes (memory lives in the program)
- Printing the reply word by word

## 7. Questions and client answers
The client is not available, so these are open points. Each row says what we assume. Confirm each one with your lead, then change the row to the client's answer.
| Question | Client's answer |
|---|---|
| Does a refused answer ("not found", "not eligible") count as a tool error? (L5, L7) | Assumed no: `ok` is false only when the tool crashes. A refusal by the rules is a normal answer. |
| Is a crashed tool written both as a `tool_call` with `ok` false and as an `error` event? (L3, L5) | Assumed yes, both. So `tool_errors` and `errors` can both count it. |
| Which clock is used for `time`? (L2) | Assumed the real clock of the computer, at second precision. The store date (2026-12-21) is only for refund rules and the instructions. |
| What is `chars` in `message_in`? (TECH section 6) | Assumed the length of the message as received, before masking and cutting. |
| Which date goes into the instructions? (R25) | Assumed the store's today (the date the store uses for refund days). |
| What does the terminal do with an empty line? (R27) | Assumed it ignores it and waits again. (An empty message that reaches the agent is blocked in Feature 3, G1.) |
| Are `new` and `exit` case-insensitive and trimmed? (R27) | Assumed yes. Only `exit` ends (no `quit`). |
| What is a chat ID? (R26) | Assumed a random unique text (a UUID) made when the chat starts and on `new`. |
| Is the 500-character cut applied after masking? (L4) | Assumed yes: mask first, then cut, so a number is never half hidden. |

## 8. Change log
- v1 (2026-12-17): first version (Draft)
- v2 (2026-12-19): R24-h test now approves the refund before checking the store refund, because Feature 3 adds staff approval for `issue_refund` (G8). No rule changed.
- v3 (2026-12-19): L5-b, R24-j and R26-c scripts now approve the waiting refund too, for the same G8 reason. No rule changed.
- v4 (2026-12-22): Phase 2 merged note: the staff chat and its logs keep working unchanged (X1). Customer assistant log lines also have `customer_id` (A12, `specs/05-customer-agent/spec.md`).
