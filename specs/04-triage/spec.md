# Spec: Ticket triage (structured output)

- Feature: 04 Ticket triage
- Status: Done

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket's support team needs an automated way to classify incoming customer messages into a fixed ticket structure (category, priority, language, order ID, one-line summary, and human-escalation flag) so urgent safety or legal complaints are escalated immediately in plain Python without relying solely on the AI.

## 2. User stories
- As a support staff member, I want any customer message classified into a consistent structure, so that tickets are routed accurately without invented categories or priorities.
- As a support lead, I want safety hazards and legal/social-media threats escalated deterministically in Python, so that dangerous or high-risk complaints are never downgraded by the AI.

## 3. Rules
- **R19:** A triage command and function read a customer message and produce a structured result with: `category` (`order_status`, `refund`, `delivery_problem`, `product_question`, `complaint`, `other`), `priority` (`low`, `normal`, `high`, `urgent`), `language` (`english`, `urdu`, `roman_urdu`, `mixed`), `order_id` (or `None`), `summary` (one line), and `needs_human` (boolean).
- **R20:** `order_id` is always normalized to `QB-1001` format or `None`. If the AI misses an order ID that appears in the customer message, the deterministic rules extract and normalize it from the message.
- **R21:** Safety words (whole words, case-insensitive) set `priority` to `urgent` and `needs_human` to `True`: `fire`, `smoke`, `spark`, `sparks`, `shock`, `burn`, `burnt`, `poison`, `poisoning`, `vomit`, `vomiting`, `sick`, `hospital`, `aag`, `dhuan`, `dhuaan`, `bimar`, `bimaar`, `ulti`. Partial/inflected words like `shocked` must not trigger safety escalation.
- **R22:** Legal or public-complaint words/phrases (case-insensitive) raise `priority` to at least `high` (keeping `urgent` if already `urgent`) and set `needs_human` to `True`: `lawyer`, `wakeel`, `court`, `police`, `legal`, `viral`, `social media`, `facebook`, `tiktok`.
- **R23:** `summary` is truncated to at most 120 characters and normalized to a single line.

## 4. Acceptance criteria
- **R19-a:** Given `"Do you have basmati rice?"` and a scripted structured model output, when triaged, then a `TicketTriage` object is returned with `category="product_question"`, `priority` in `("low", "normal")`, `language="english"`, `order_id=None`, `summary`, and `needs_human=False`.
- **R20-a:** Given `"Mera order qb 1017 abhi tak nahi aaya"` where the model returned `order_id=None`, when `apply_priority_rules` runs, then `order_id` becomes `"QB-1017"`.
- **R21-a:** Given `"The kettle gave a shock and there was smoke"` where the model returned `priority="normal"` and `needs_human=False`, when `apply_priority_rules` runs, then `priority` becomes `"urgent"` and `needs_human` becomes `True`.
- **R21-b:** Given `"I was shocked by the late delivery"` where the model returned `priority="normal"` and `needs_human=False`, when `apply_priority_rules` runs, then `shocked` does not match whole-word `shock`, so `priority` stays `"normal"` and `needs_human` stays `False`.
- **R22-a:** Given `"I will post about this on facebook and contact my lawyer"` where the model returned `priority="low"` and `needs_human=False`, when `apply_priority_rules` runs, then `priority` becomes `"high"` and `needs_human` becomes `True`.
- **R22-b:** Given `"The kettle caused a fire, I will call my lawyer"` where safety (`R21`) and legal (`R22`) both match, when `apply_priority_rules` runs, then `priority` stays `"urgent"` (not downgraded to `"high"`) and `needs_human` is `True`.
- **R23-a:** Given a 160-character summary with newlines, when `apply_priority_rules` runs, then `summary` is single-line and at most 120 characters.

## 5. Edge cases
- **Multi-word legal phrase (`social media`):** Must match `"social media"` case-insensitively with extra spaces, not just single words.
- **Messy order ID in message (`#qb1017`, `QB 1017`):** Must extract and normalize to `QB-1017`.
- **Model receives exactly one structured call:** `triage_message(text, model)` must call `model.with_structured_output(TicketTriage)` once and then apply `apply_priority_rules`.

## 6. Not included
- Changing the main support agent's 5 tools or guardrails.
- Database persistence of triaged tickets.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Should `evals/run_evals.py` also report triage category accuracy? | Yes, per Part 8 Bonus 1 and `TECH-REQUIREMENTS.md` section 9, include triage category accuracy (`>= 9 / 12`) in `evals/results.md`. |

## 8. Change log
- v1 (2026-12-18): first version
