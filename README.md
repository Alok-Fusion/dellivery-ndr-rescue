# Dellivery NDR Rescue

An AI agent that contacts customers whose cash-on-delivery order failed, in their language (English, Hinglish, Hindi, Tamil), on a chat page with tap-to-answer buttons. It fixes the problem (new slot, corrected address, switch to prepaid, or a confirmed return) and writes the result back to the Dellivery TMS, idempotently. An ops console lets the NDR desk watch every conversation and take one over.

```
TMS NDR feed ──poll (paginated) / webhook──▶ orchestrator (FastAPI)
                                              │  rules NLU (+ optional masked LLM classifier)
                                              │  state machine: collect → confirm → write
         customer web chat  ◀──templates───────┤
                                              ├──idempotent write-back──▶ TMS (reattempt / address / payment-mode / rto / opt-out)
         ops console  ◀──timeline, metrics─────┘  SQLite: conversations, messages, events, outbox, opt-outs
```

Live: https://dellivery-ndr-rescue-h4cn.onrender.com · How it fits together: [ARCHITECTURE.md](ARCHITECTURE.md) · Why it is scoped this way: [docs/discovery.md](docs/discovery.md)

## Run locally
```powershell
pip install -r requirements.txt
$env:EVAL_HOOKS_ENABLED="1"; $env:TMS_API_KEY="<sandbox key>"; uvicorn app.main:app --port 8000
```
To get a sandbox key: `POST https://d2fx6o52qv8n2b.cloudfront.net/v1/sandbox/tenants {"name":"me"}`.
Then open `/console`, click **+ Test NDR** and chat as the customer in the tab that opens.

Settings are listed in [.env.example](.env.example). The app reads them from environment variables; it does not load a `.env` file by itself.

## Test logins
None needed. The live console at `/console` is open so it can be reviewed, and holds only sandbox data. Click **+ Test NDR** to create a failed delivery and chat as its customer. To lock the console, set `OPS_TOKEN`.

## Test hooks (enabled with `EVAL_HOOKS_ENABLED=1`)
- `POST /api/eval/conversations` `{"awb","tms_api_key"}` → `{"conversation_id","messages":[{"text"}]}`
- `POST /api/eval/conversations/{id}/messages` `{"text"}` → `{"messages":[{"text"}]}`, returned only after any TMS write-back has finished.

## Feature status
| Feature | Status |
|---|---|
| M1 discovery, M2 TMS client, M3 agent, M4 write-back and timeline, M5 console, M6 safety | Working on the live link |
| NDR intake | Webhook and the console's poll button work. Automatic polling is built but off on the live link (`POLL_ENABLED=0`) to stay inside the TMS rate limit |
| G1 eval harness and cost per rescue | Working. 300 of 300 sample conversations against the stand-in TMS |
| G2 brand config | Partly: allowed actions and languages work, `tone` is stored but not used |
| Bonus: pincode check, Hindi and Tamil script | Working on the live link |
| Bonus: outbound voice call | Not built |
| LLM fallback | Built, off on the live link (no key set). The rules handle every message there |
| Data after a restart | Not kept on Render's free plan (SQLite) |

## Requirements map
| Req | Where |
|---|---|
| M1 discovery | [docs/discovery.md](docs/discovery.md) |
| M2 TMS client | [app/tms.py](app/tms.py): sliding-window limiter, backoff + jitter, Retry-After, pagination, Idempotency-Key on every write. [app/agent.py](app/agent.py) `write_back`: key = hash(NDR id, action), outbox table, read-back after exhausted retries |
| M3 agent | [app/agent.py](app/agent.py) state machine, [app/nlu.py](app/nlu.py) language/intent/date/address parsing, [app/i18n.py](app/i18n.py) replies in 4 languages and scripts. One reminder, then handover |
| M4 write-back + timeline | `write_back` + `events` table; `GET /api/ops/shipments/{awb}/timeline` |
| M5 console | [static/console.html](static/console.html): filters, conversation, takeover / hand back, manual TMS actions, metrics |
| M6 safety | [app/pii.py](app/pii.py) masking for LLM and logs; template-only replies (tested for promise words); STOP → TMS opt-out + local phone-hash list |
| G1 eval | [scripts/eval_harness.py](scripts/eval_harness.py) → [docs/eval_report.md](docs/eval_report.md) (accuracy + Rs per rescued) |
| G2 brand config | [brands.json](brands.json): allowed actions and languages per brand (`tone` is stored but not yet used by the templates) |
| Bonus | Pincode serviceability check before the address write; replies in Tamil and Hindi script |

## Guardrails

[app/guard.py](app/guard.py) cleans every message before anything reads or stores it: 1,000 characters at most, no invisible characters, card numbers, CVVs and OTPs removed, no markup in addresses. Replies come only from templates and every write needs a confirmed plan, so prompt injection has nothing to act on. Threats, self-harm and emergencies go to a person with 112 and Tele MANAS (14416). STOP covers all of the customer's parcels and binds the desk too. A webhook is only a hint: the NDR is fetched from the TMS before anyone is messaged. A real sentence the bot can't read goes on the desk's list at once, and the bot keeps helping meanwhile. Attack cases are in [tests/test_guardrails.py](tests/test_guardrails.py). Wording the bot had never seen is in [tests/data/unseen_chats.txt](tests/data/unseen_chats.txt): it got 91 of 128, 79 of 104 and 33 of 40 right on the first run of each batch, before the misses were fixed.

**A yes has to be a clear yes.** [app/everyday.py](app/everyday.py) refuses to book on "yes, but let me ask my wife", "ok, if the price drops" or "book mat karna"; the bot says there is no hurry, or asks again. It also reads indirect wording ("7 ke baad", "after breakfast", "just send me the link") and knows that in "travelling till Tuesday, Wednesday is good" the customer wants Wednesday.

We checked this against test chats that other entrants in this contest have published in their public repos. The chats were only run locally; none are copied here. On 716 chats scored before we read them, the version before this work got 604 right with 21 wrong TMS writes, and the new rules got 628 with 16 on their first run. After fixing what that showed, the same chats score higher, but they are no longer unseen. New wording will still be missed; a miss normally means the bot asks again.

## When the sandbox is down
**Create a test NDR** falls back to a practice parcel when the TMS sandbox can't create one (seen on 26 Dec). It runs the same agent against the in-memory stand-in in [app/practice_tms.py](app/practice_tms.py), the AWB says `PRACTICE`, and the console and chat say so too. The test hooks and the live feed never use it.

## Tests and eval
```powershell
python -m pytest -q
python -m scripts.eval_harness --report docs/eval_report.md
python -m scripts.eval_harness --fail-rate 0.2 --lose-rate 0.3
```
The harness replays all 300 sample conversations against an in-process fake TMS that injects 500s and *lost responses after successful writes*. It scores the TMS end state (right action, right fields, exactly one write) and also reports duplicate writes.

## Deploy (Render)
`render.yaml` is included: create a Web Service from this repo, set `TMS_API_KEY`, and keep `EVAL_HOOKS_ENABLED=1`. Health check: `/healthz`. SQLite on the free plan is wiped on redeploy, which is fine for the pilot demo; use Postgres for a real rollout.

## Design choices
- **Templates, not generated text.** The bot can't promise a refund it never wrote. The LLM (optional, `ANTHROPIC_API_KEY`) only classifies messages the rules miss, and sees masked text.
- **Confirm before write.** Every outcome is read back and needs a YES, so a misunderstanding costs one message, not a courier trip.
- **Idempotency by construction.** The key is derived from NDR id + action, never random, so retries, restarts and replayed requests all dedupe at the TMS. The bot books at most one re-attempt per NDR; changes after that go to the desk. A desk change gets a new key (retries of it reuse that key), and nothing is sent if the TMS already shows the wanted result. The TMS keeps a single next attempt, so the new slot replaces the old one.

## AI usage log
This project was built with Claude Code (Claude Opus 5.5 and 5.6), working from my instructions. Every commit it helped with names it as co-author.

| Area | What the AI did | How it was checked |
|---|---|---|
| Code, tests and docs | Wrote the code, the tests and these documents | 599 automated tests, the 300 sample conversations, and chats played on the live link |
| Past-slot bug | Fixed it and added tests | I found it by using the chat at 9 PM: the bot offered delivery "today by 4 PM" |
| Interface | Redesigned the console and chat | I rejected the first look and asked for new versions |
| Customer wording | Wrote new test chats, then fixed the misses | First-run scores were recorded before fixing (see Guardrails) |
| Unclear yes | Found while running other entrants' published test chats, then fixed | Scored before and after on the same chats. No code or chats were copied |

**Where AI is not used:** the live bot. It understands messages with rules and answers from templates, so no customer text goes to an AI service.
