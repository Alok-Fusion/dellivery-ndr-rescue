# Architecture

One FastAPI process (Python 3.11) serves the customer chat, the ops console and the API. State is in SQLite. The Dellivery TMS is the only outside system it needs.

## Diagram

```mermaid
flowchart LR
  TMS[(Dellivery TMS)]
  Cust[Customer web chat<br/>static/chat.html]
  Desk[Ops console<br/>static/console.html]
  Tests[Graders' test hooks<br/>/api/eval]

  subgraph App[FastAPI app]
    API[app/main.py<br/>routes, limits, webhook, poller]
    Guard[app/guard.py<br/>clean and redact input]
    NLU[app/nlu.py + app/everyday.py<br/>language, intent, day, slot, address, clear yes]
    Agent[app/agent.py<br/>collect, confirm, write]
    I18N[app/i18n.py<br/>reply templates, 4 languages]
    LLM[app/llm.py<br/>optional classifier, masked text]
    Client[app/tms.py<br/>rate limit, retries, pagination]
    DB[(SQLite<br/>app/db.py)]
  end

  TMS -- "NDR feed: poll or webhook" --> API
  Cust <--> API
  Desk <--> API
  Tests <--> API
  API --> Agent
  Agent --> Guard
  Agent --> NLU
  Agent -. "only if rules find nothing" .-> LLM
  Agent --> I18N
  Agent <--> DB
  Agent --> Client
  Client -- "idempotent writes, read-back" --> TMS
```

## One conversation, step by step

1. **An NDR arrives.** The poller reads the paginated feed, or a webhook names an NDR and the app fetches that NDR from the TMS itself. The payload is never trusted. An NDR that already has a conversation is not started again.
2. **The opener** depends on the failure reason and the customer's language. A customer who opted out earlier is not messaged.
3. **Each customer message** is handled under a lock for that conversation. `guard.py` cleans it before it is stored, then `nlu.py` turns it into a `Parsed` object.
4. **Collect.** The agent asks only for what is missing: day, slot, address, pincode or landmark.
5. **Confirm.** It reads the plan back. Only a clear yes moves on; "yes, but let me ask my wife" does not.
6. **Write.** `write_back` sends the change to the TMS, and only then tells the customer it is done.
7. **Silence.** One reminder after 30 minutes, then the case goes to the desk.

Conversation status is `open`, `resolved`, `needs_ops`, `human`, `opted_out` or `closed`. While it is `open`, the state is `collect` or `confirm`.

## Writes that can't double-book

The TMS sometimes saves a write and then loses the response.

- The `Idempotency-Key` is a hash of the NDR id and the action, so every retry, restart or replay sends the same key and the TMS returns the first result.
- The write goes into the `outbox` table before it is sent.
- 5xx, timeouts and 429 are retried with exponential backoff and jitter, honouring `Retry-After`. Business errors (4xx) are not retried.
- If every retry fails, the app reads the shipment back. If the change is there, the write counts as done.
- When a write is tried again later, the answer must show the wanted slot or address. If the key returned an older booking, the case goes to the desk instead of telling the customer something untrue.
- The bot writes each action once per NDR. A later change goes to the desk, which can replace it under a new key.

The rate limiter allows 30 requests a minute per key. Background polling may use two thirds of that, so a customer's confirmation does not wait behind it.

## Data model

| Table | Key | Holds |
|---|---|---|
| `conversations` | `id` | AWB, NDR id and original NDR, brand, reason, language, state, status, the plan awaiting a yes (`pending_json`), outcome, times, masked phone and phone hash |
| `messages` | `id` | Every message, with the sender (`agent`, `customer`, `ops`) and time |
| `events` | `id` | The timeline per AWB: received, contacted, replied, confirmed, TMS write, takeover, opt-out |
| `outbox` | `idem_key` | Each TMS write: action, payload, status, attempts, response or error |
| `optouts` | `phone_hash` | Customers who sent STOP |
| `llm_usage` | `id` | Tokens and rupee cost of each optional LLM call |

`messages`, `events` and `outbox` point to a conversation through `conv_id`. `events` is also indexed by AWB, because the desk looks up a shipment, not a chat.

## Trade-offs

| Choice | Gain | Cost |
|---|---|---|
| Rules for understanding, LLM optional and off on the live link | Same answer every time, no per-message cost, nothing sent to a third party | Unusual wording can be missed. The bot asks again or flags the desk |
| Replies only from templates | It can't invent a refund or discount | Less natural than generated text |
| Read back and wait for a clear yes | A misunderstanding costs one message, not a courier trip | One extra turn per customer |
| One write per action from the bot | No double bookings | A customer who changes their mind waits for the desk |
| SQLite in one process | Nothing to set up, easy to test | On Render's free plan, data is lost on redeploy or restart, and it can't run as several copies. A real rollout needs Postgres and a shared rate limiter |
| Web chat instead of WhatsApp | Works for anyone with the link | Real reach needs the WhatsApp Business API and approved templates |
| Console open unless `OPS_TOKEN` is set | Graders can use it without a login | Not for real customer data. Set `OPS_TOKEN`, then add real user accounts |

## Safety

Phone numbers and emails are masked in logs, and names, addresses and long digit runs are masked before any LLM call. The console shows masked phones. The full NDR and the TMS key are stored in SQLite so the agent can work, and are never returned by the API. More in the README's Guardrails section and [docs/discovery.md](docs/discovery.md).
