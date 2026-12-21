# Discovery note: Dellivery NDR rescue pilot

Sources: the client brief (Ritu Malhotra, Head of Last-Mile Ops), the kick-off call (Ritu, Karan from TMS, Fatima from the NDR desk), the 2,000-event NDR feed, 300 sample conversations, and my own probing of the TMS sandbox on 21 Dec.

## Users
| Who | What they need from this |
|---|---|
| **COD customer** whose delivery failed | A short chat in their own language (English, Hinglish, Hindi script, Tamil) that fixes the problem in a couple of messages. No spam, and STOP works. |
| **NDR desk agent** (40 people, Gurugram, lead: Fatima) | One screen with every conversation, the ability to jump into any of them, and a queue of the cases the bot hands over. |
| **Ops head** (Ritu) | Rescued %, RTO rate, time to resolve, cost per rescued shipment (finance wants under Rs 10). |
| **TMS team** (Karan) | No extra load beyond 30 requests/min per key, and never a double-booked re-attempt. |
| **Brands / Legal** | No promises of refunds, discounts or free delivery. No phone numbers or addresses in third-party AI logs. |

## Today's process
NDR arrives in the TMS, then lands in a spreadsheet, then an agent phones the customer. The desk reaches about 35% of customers, usually after the courier has already marked the shipment for return. 18% of COD orders fail on the first attempt; RTO costs the brand Rs 150-200 in two-way freight; pilot brands run at 31% RTO.

Failure mix in the feed (2,000 events): not reachable 757, address issue 462, future delivery requested 270, customer refused 266, COD not ready 245. 613 events have no preferred language.

## Success metrics (targets from the brief, 4 weeks)
| Metric | Definition | Target |
|---|---|---|
| RTO rate on pilot brands | RTO'd / shipped, pilot brands, vs the 31% baseline | **< 24%** |
| Re-attempt success | delivered on the re-attempt the bot booked / re-attempts booked | **> 70%** |
| Median time to resolve | first message to outcome written in the TMS | **< 2 h** |
| Reach | NDRs messaged within 30 min of the failed attempt | every NDR |
| Cost per rescued shipment | LLM + channel spend / rescued shipments | < Rs 10 |

Leading indicators the console shows from day 1: contacted, replied, resolved, rescued %, needs-ops queue, opt-outs, median time to resolve, cost per rescued. Re-attempt success and RTO rate need delivery outcomes from the TMS after the next run; they are week-1 joins, not live tiles.

## Scope (built)
- Poll the paginated NDR feed (webhook as a second, deduplicated path, since Karan says it drops events).
- One conversation per NDR, opened by failure reason, replies in the customer's language and script.
- Outcomes: new slot (today to +3 days, no Sundays, morning/afternoon/evening), corrected address with pincode check and landmark, switch to prepaid (TMS sends the link), RTO when the customer insists they don't want it.
- Every outcome is read back to the customer and confirmed before anything is written.
- One reminder on silence, then hand to the desk. STOP opts out via the TMS endpoint plus a local list keyed on a phone hash, so a new NDR for the same customer is never messaged.
- Ops console: live list with filters, conversation + shipment timeline, takeover / hand back, manual TMS actions, metrics.

## Non-scope (pilot) and why
- **Real WhatsApp Business API.** Template approval takes longer than 5 days; the web chat is a stand-in with the same message model.
- **Free-text LLM replies.** Every customer message comes from a template, so the bot can't invent a promise. An optional LLM only classifies messages the rules miss, and it only sees masked text.
- **Voice calls, prepaid payment confirmation, courier-app changes, multi-NDR shipments.** These are week-2+ items.
- **Disputes** ("my brother ordered it"): the bot confirms RTO only when the customer insists. Anything ambiguous goes to the desk.

## Risks and mitigations
| Risk | Mitigation |
|---|---|
| Double-booked re-attempt (courier penalties) | Idempotency-Key derived from NDR id + action, so the key is identical on every retry, restart or replay. Verified on the sandbox that a *different* key does double-book. On exhausted retries, the shipment is read back before anything else is tried. |
| TMS flaky, 30 req/min | Shared sliding-window limiter per key, exponential backoff with jitter, Retry-After honoured, no retry on 4xx. |
| Wrong slot/date understood | Explicit read-back and YES before writing; Sundays and out-of-range days refused up front. |
| Wrong or unserviceable pincode | Format check, then `GET /v1/pincodes` before the write; the TMS rejection is also handled. |
| Bot promises discounts | No generated text; a test scans every template in all four languages. |
| PII leaks | Masking before any LLM call; a log filter masks phones and emails; the console shows masked phones and never the TMS key. |
| Spam / harassment | One reminder only; STOP honoured globally; abuse ends the chat politely with no write-back. |
| Hidden phrasings the rules don't know | Eval harness on 300 samples plus unseen-phrasing tests; the LLM fallback; unknown input gets a redirect question, never a guess written to the TMS. |
