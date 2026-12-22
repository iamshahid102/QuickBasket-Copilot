# Spec: Ticket triage

- Feature: 04 Ticket triage (R19 to R23; Phase 1 bonus, mandatory for customer tickets in Phase 2 by X4)
- Status: Done
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Staff read hundreds of messages a day. A separate command reads one customer message and sorts it into a fixed shape (category, priority, language, order ID, summary, needs a human), so that urgent and safety problems are seen first. The AI fills the shape; plain Python rules then fix what the AI must never get wrong (the order ID, safety words, legal words, the summary length).

## 2. User stories
- As a support lead, I want every message sorted into a fixed shape, so that I can sort and search tickets.
- As a support lead, I want messages about smoke, shocks or illness to be urgent for a human, so that nobody is hurt because the AI misjudged.
- As a support lead, I want legal or public complaints to be seen quickly, so that we react before they spread.
- As a support agent, I want the order ID found even when the customer types it in a strange way.

## 3. Rules
- R19: A separate command reads one customer message and gives: category (the 6 ticket categories), priority (`low`, `normal`, `high`, `urgent`), language (`english`, `urdu`, `roman_urdu`, `mixed`), order ID (or none), a one-line summary, and whether a human must handle it. The answer always has the same shape.
- R20: The order ID is always in the form `QB-1001`, or none. If the AI misses it but the message has one, the one in the message is used.
- R21: Safety words make the priority `urgent` and need a human: fire, smoke, spark, sparks, shock, burn, burnt, poison, poisoning, vomit, vomiting, sick, hospital, aag, dhuan, dhuaan, bimar, bimaar, ulti (whole words, any capitals).
- R22: Legal or public complaint words make the priority at least `high` and need a human: lawyer, wakeel, court, police, legal, viral, social media, facebook, tiktok.
- R23: The summary is at most 120 characters.

## 4. Acceptance criteria
Each criterion becomes one test, named with its ID. Day numbers count from the delivery day (day 0). Today is 2026-12-21 unless a criterion says otherwise.

**The shape and the model call (R19)**
- R19-a: Given the triage result type, when we build one with category `billing`, with priority `critical`, or with language `french`, then each is refused; a result with category `refund`, priority `high`, language `roman_urdu`, no order ID and `needs_human` false is accepted, and the order ID defaults to none.
- R19-b: Given a fake model scripted to return a triage result, when we triage one message, then the fake model was called exactly once and we get a triage result back.
- R19-c: Given the `triage` command with a scripted model, when we run it with a message, then it prints category, priority, language, order ID, summary and needs human.
- R19-d: Given the model says `product_question`, `low`, `english`, no order, needs human false for `Do you have basmati rice?`, then the result keeps all of that.

**Order ID (R20)**
- R20-a: Given the model gives no order ID and the message is `Mera order QB 1017 abhi tak nahi aaya`, then the result's order ID is `QB-1017`.
- R20-b: Given the model gives `qb1017`, then the result's order ID is `QB-1017`.
- R20-c: Given the model gives `1017` and the message has `QB-1017`, then the order ID is `QB-1017`; given the model gives `1017` and the message has no ID, then the order ID is none.
- R20-d: Given the model gives none and the message has no ID, then the order ID is none.

**Safety and legal words (R21, R22)**
- R21-a: Given each of the 19 safety words in a message (for example `The kettle gave a shock and there was smoke`, `ulti ho rahi hai`) and a model result with priority `low`, then the result is `urgent` with `needs_human` true.
- R21-b: Given `I was shocked at the price`, `sparkling water`, `sickness`, `multi pack` and `burner`, when the model said priority `normal`, then the priority stays `normal` and `needs_human` stays false.
- R21-c: Given `There is FIRE!` and `Smoke, sparks.`, then both become `urgent`.
- R21-d: Given the model said `urgent` and the message has no safety word, then it stays `urgent`.
- R22-a: Given each of the 9 legal words or phrases in a message and a model result of `low` or `normal`, then the result is `high` with `needs_human` true; `social media` also works with extra spaces.
- R22-b: Given `illegal`, `courtesy`, `policy` and `viralish`, when the model said `normal`, then the priority stays `normal`.
- R22-c: Given a legal word and the model said `urgent`, then it stays `urgent`; if the model said `high`, then it stays `high`.
- R22-d: Given a message with `smoke` and `lawyer`, then the result is `urgent`.

**Summary and other fields (R23)**
- R23-a: Given a summary of 120 characters it is kept; given 121 characters it is cut to 120.
- R23-b: Given a result and the rules, then category and language are never changed, and the original result object is not changed (a new one is returned).

## 5. Edge cases
- A message with a safety word used innocently (`I am sick of waiting`) is still `urgent` for a human. This is a known false positive; the client prefers safe.
- Safety words in Urdu script are not in the client's list and are not caught by the rules (the AI may still mark them).
- A model result with a priority that is not allowed cannot be built (the shape refuses it), so the rules never see it.
- The message may have two order IDs: the one the model gave (if valid) is kept; if the model gave none, the first one in the message is used.
- A summary with a new line in it is made one line (new lines become spaces) before it is cut to 120.
- An empty message: the command prints a short friendly error and does not call the model.

## 6. Not included
- Saving triage results or creating tickets from them automatically
- Using triage inside the Phase 1 staff chat agent (Phase 2 X4/T6 uses `triage_message` for every new customer ticket; see `specs/06-tickets/spec.md`)
- Changing the safety or legal word lists
- Triage in a web page or API (other bonus features)

## 7. Questions and client answers
The client is not available, so these are open points. Each row says what we assume. Confirm each one with your lead, then change the row to the client's answer.
| Question | Client's answer |
|---|---|
| If the model's order ID and the message's order ID differ, which wins? (R20) | Assumed the model's, if it is a valid ID. The client only said the message is used when the AI misses it. |
| Is `social media` matched as a two-word phrase with flexible spaces? (R22) | Assumed yes, whole phrase, capitals and extra spaces do not matter. |
| Do the rules set `needs_human` back to false ever? (R21, R22) | Assumed never: they only set it to true. |
| How is the triage score added to the evals? (G11) | Assumed: right when the category is in the case's allowed categories; target 9 of 12. |

## 8. Change log
- v1 (2026-12-17): first version (Draft)
- v2 (2026-12-19): checked against the brief and technical rules; Status Checked.
- v3 (2026-12-19): Status Done after final checks: tests green, hand checks done and triage eval target met.
- v4 (2026-12-22): Phase 2 merged note: X4 makes triage mandatory for every new customer ticket (T6, `specs/06-tickets/spec.md`). R19 to R23 and the triage command stay the same.
