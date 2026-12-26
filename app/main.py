"""HTTP API: eval test hooks, customer chat channel, ops console, TMS webhook + poller."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import statistics
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from . import config, db
from .agent import RESCUE_OUTCOMES, Agent, WriteFailed
from .pii import install_log_filter
from .practice_tms import PRACTICE_KEY, practice
from .tms import TmsError, background_calls

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
install_log_filter()
log = logging.getLogger("app")
STATIC = Path(__file__).resolve().parent.parent / "static"
agent = Agent()


async def _background():
    while True:
        try:
            await agent.tick()
            if config.POLL_ENABLED and config.TMS_API_KEY:
                start_poll()
        except Exception as e:   # keep the loop alive
            log.warning("background loop: %s", e)
        await asyncio.sleep(config.POLL_INTERVAL_S if config.POLL_ENABLED else 30)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.connect()
    task = asyncio.create_task(_background())
    yield
    task.cancel()
    if _poll_task:
        _poll_task.cancel()


app = FastAPI(title="Dellivery NDR Rescue", lifespan=lifespan)


@app.middleware("http")
async def safe_headers(request: Request, call_next):
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "no-referrer"        # the chat link is the customer's key to the chat
    return r


@app.exception_handler(PermissionError)
async def not_allowed(request: Request, e: PermissionError):
    return JSONResponse({"detail": str(e)}, 409)


_hits: dict[str, deque] = defaultdict(deque)


def limit(who: str, per_minute: int) -> None:
    """Stop one chat or a script from using up the server or the shared TMS quota."""
    now, seen = time.monotonic(), _hits[who]
    while seen and now - seen[0] > 60:
        seen.popleft()
    if len(seen) >= per_minute:
        raise HTTPException(429, "Too many requests. Wait a minute and try again.", {"Retry-After": "60"})
    seen.append(now)


# ---------------------------------------------------------------- eval hooks
class EvalStart(BaseModel):
    awb: str
    tms_api_key: str


class Text(BaseModel):
    text: str


def eval_enabled():
    if not config.EVAL_HOOKS_ENABLED:
        raise HTTPException(404, "eval hooks disabled (set EVAL_HOOKS_ENABLED=1)")


@app.post("/api/eval/conversations", dependencies=[Depends(eval_enabled)])
async def eval_start(body: EvalStart):
    if not re.fullmatch(r"[\x21-\x7e]{1,200}", body.tms_api_key):
        raise HTTPException(400, "tms_api_key is missing or has characters a key can't contain")
    if not re.fullmatch(r"[\w-]{1,64}", body.awb.strip(), re.A):
        raise HTTPException(404, "No NDR for that AWB")
    try:
        conv, texts = await agent.start_for_awb(body.awb.strip(), body.tms_api_key, source="eval")
    except LookupError as e:
        raise HTTPException(404, str(e))
    except TmsError as e:
        raise HTTPException(502, f"TMS unavailable: {e.code}")
    return {"conversation_id": conv["id"], "messages": [{"text": t} for t in texts]}


@app.post("/api/eval/conversations/{cid}/messages", dependencies=[Depends(eval_enabled)])
async def eval_message(cid: str, body: Text):
    return await _customer_message(cid, body.text)


# ------------------------------------------------------- customer chat channel
@app.post("/api/chat/{cid}/messages")
async def chat_message(cid: str, body: Text):
    return await _customer_message(cid, body.text)


@app.get("/api/chat/{cid}")
def chat_view(cid: str):
    conv = _conv(cid)
    msgs = [m for m in db.messages(cid) if m["sender"] in ("agent", "customer", "ops")]
    return {"conversation_id": cid, "brand": conv["brand"], "awb": conv["awb"], "status": conv["status"], "practice": conv["source"] == "practice",
            "messages": msgs, "city": conv["city"], **_order(conv),
            "plan": agent._outcome_text(conv) if conv["status"] == "resolved" else "",
            "quick_replies": agent.quick_replies(conv)}


async def _customer_message(cid: str, text: str):
    if not text.strip():
        raise HTTPException(400, "empty message")
    _conv(cid)
    limit(cid, 60)
    try:
        replies = await agent.on_customer(cid, text)
    except LookupError:
        raise HTTPException(404, "conversation not found")
    return {"messages": [{"text": t} for t in replies]}


# ------------------------------------------------------------- TMS ingestion
@app.post("/webhooks/tms")
async def tms_webhook(request: Request):
    """ndr.created events. The webhook drops events, so the poller is the source of truth."""
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(400, "not JSON")
    ndr = (body.get("data") or body.get("ndr") or body) if isinstance(body, dict) else None
    awb = ndr.get("awb") if isinstance(ndr, dict) else None
    if not config.TMS_API_KEY or not isinstance(awb, str) or not re.fullmatch(r"[\w-]{1,64}", awb, re.A):
        return {"ok": False}
    if isinstance(ndr.get("ndr_id"), str) and db.find_open_by_ndr(ndr["ndr_id"]):
        return {"ok": True}
    # Anyone can post here, so the event is only a hint: the TMS says whether it is real and who the customer is.
    limit("webhook", 60)
    try:
        real = await agent.tms(config.TMS_API_KEY).get_ndr(awb)
    except TmsError:
        return {"ok": False}                             # the poller will find it
    if not real:
        return {"ok": False}
    if not db.find_open_by_ndr(real["ndr_id"]):
        await agent.start(real, config.TMS_API_KEY, source="webhook")
    return {"ok": True}


async def poll_once(max_pages: int | None = None) -> dict:
    poll_state.update(running=True, started=0, error=None)
    try:
        with background_calls():
            async for ndr in agent.tms(config.TMS_API_KEY).iter_ndr("open", 50, max_pages or config.POLL_MAX_PAGES):
                if not db.find_open_by_ndr(ndr["ndr_id"]):
                    await agent.start(ndr, config.TMS_API_KEY, source="poller")
                    poll_state["started"] += 1
    except Exception as e:
        log.warning("TMS poll stopped: %s", e)
        poll_state["error"] = "The TMS stopped answering before the check finished. Try again."
    finally:
        poll_state["running"] = False
    return dict(poll_state)


poll_state: dict = {"running": False, "started": 0, "error": None}
_poll_task: asyncio.Task | None = None


def start_poll(max_pages: int | None = None) -> None:
    """Run one check in the background. A second request joins the check already running."""
    global _poll_task
    if _poll_task is None or _poll_task.done():
        poll_state.update(running=True, started=0, error=None)
        _poll_task = asyncio.create_task(poll_once(max_pages))


# ------------------------------------------------------------------ ops API
def ops_auth(x_ops_token: str | None = Header(default=None)):
    if config.OPS_TOKEN and x_ops_token != config.OPS_TOKEN:
        raise HTTPException(401, "ops token required")


@app.get("/api/ops/conversations", dependencies=[Depends(ops_auth)])
def ops_list(status: str = "", reason: str = "", language: str = "", brand: str = "", q: str = "", limit: int = Query(200, ge=1, le=500)):
    sql, args = """SELECT *, (SELECT text FROM messages m WHERE m.conv_id = conversations.id AND m.sender = 'customer'
                             ORDER BY m.id DESC LIMIT 1) AS last_said FROM conversations WHERE 1=1""", []
    for col, val in (("status", status), ("reason_code", reason), ("language", language), ("brand", brand)):
        if val:
            sql += f" AND {col}=?"
            args.append(val)
    if q:
        sql += " AND (awb LIKE ? OR id LIKE ? OR customer_name LIKE ? OR brand LIKE ?)"
        args += [f"%{q.strip()}%"] * 4
    sql += " ORDER BY COALESCE(last_customer_at, last_agent_at, created_at) DESC LIMIT ?"
    rows = db.q(sql, (*args, limit))
    return [{**_public(r), "last_said": r["last_said"]} for r in rows]


@app.get("/api/ops/conversations/{cid}", dependencies=[Depends(ops_auth)])
def ops_detail(cid: str):
    conv = _conv(cid)
    return {**_public(conv), **_order(conv), "pending": json.loads(conv["pending_json"] or "{}"),
            "messages": db.messages(cid), "timeline": db.timeline(conv["awb"])}


class Who(BaseModel):
    who: str = Field("ops", max_length=40)


class OpsText(BaseModel):
    text: str = Field(max_length=2000)
    who: str = Field("ops", max_length=40)


DESK_ERRORS = {
    "BAD_DATE": "The TMS rejected that day. Pick today to 3 days ahead, not a Sunday.",
    "SLOT_PASSED": "That slot is already over. Pick a later slot or another day.",
    "NOT_SERVICEABLE": "We don't deliver to that pincode.",
    "OPTED_OUT": "This customer opted out, so the TMS won't accept changes.",
    "TMS_UNAVAILABLE": "The TMS isn't responding, so nothing was changed. Try again in a minute.",
    "NOT_APPLIED": "The TMS answered but kept the earlier details. Check the shipment with the TMS team.",
}


class OpsAction(BaseModel):
    action: str
    payload: dict[str, str] = {}
    who: str = Field("ops", max_length=40)


@app.post("/api/ops/conversations/{cid}/takeover", dependencies=[Depends(ops_auth)])
def ops_takeover(cid: str, body: Who):
    _conv(cid)
    agent.takeover(cid, body.who)
    return {"ok": True}


@app.post("/api/ops/conversations/{cid}/release", dependencies=[Depends(ops_auth)])
def ops_release(cid: str):
    _conv(cid)
    agent.release(cid)
    return {"ok": True}


@app.post("/api/ops/conversations/{cid}/messages", dependencies=[Depends(ops_auth)])
def ops_send(cid: str, body: OpsText):
    if _conv(cid)["status"] == "opted_out":
        agent._may_contact(cid)
    if _conv(cid)["status"] != "human":
        raise HTTPException(409, "take over the conversation first")
    if not body.text.strip():
        raise HTTPException(400, "empty message")
    agent.ops_message(cid, body.who, body.text)
    return {"ok": True}


@app.post("/api/ops/conversations/{cid}/actions", dependencies=[Depends(ops_auth)])
async def ops_act(cid: str, body: OpsAction):
    _conv(cid)
    if body.action not in ("reattempt", "address_update", "prepaid", "rto"):
        raise HTTPException(400, "unknown action")
    try:
        return await agent.ops_action(cid, body.action, body.payload, body.who)
    except WriteFailed as e:
        raise HTTPException(409, DESK_ERRORS.get(e.code, f"The TMS didn't accept this ({e.code}). Nothing was marked as done."))
    except KeyError as e:
        raise HTTPException(400, f"missing field: {e.args[0]}")


@app.get("/api/ops/shipments/{awb}/timeline", dependencies=[Depends(ops_auth)])
def ops_timeline(awb: str):
    return db.timeline(awb)


@app.post("/api/ops/tick", dependencies=[Depends(ops_auth)])
async def ops_tick(force: bool = False):
    return await agent.tick(force=force)


@app.post("/api/ops/poll", dependencies=[Depends(ops_auth)])
async def ops_poll(pages: int = Query(1, ge=1, le=20)):
    if not config.TMS_API_KEY:
        raise HTTPException(400, "TMS_API_KEY not set on the server")
    start_poll(pages)
    return dict(poll_state)


@app.get("/api/ops/poll", dependencies=[Depends(ops_auth)])
async def ops_poll_status():
    return dict(poll_state)


class DemoNdr(BaseModel):
    reason_code: Literal["CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "FUTURE_DELIVERY_REQUESTED", "CUSTOMER_REFUSED",
                         "COD_NOT_READY"] = "CUSTOMER_NOT_REACHABLE"
    language: Literal["en", "hi", "ta"] = "en"
    customer_name: str = Field("Test Customer", min_length=1, max_length=60)


_sandbox_down_until = 0.0


async def _sandbox_ndr(body: DemoNdr) -> dict:
    tms = agent.tms(config.TMS_API_KEY)
    created = await tms.create_sandbox_ndr(body.reason_code, body.language, body.customer_name)
    return await tms.get_ndr(created["awb"]) or created


@app.post("/api/demo/ndr")
async def demo_ndr(body: DemoNdr):
    """Create a fresh sandbox NDR and start a conversation on it (for the demo chat)."""
    global _sandbox_down_until
    limit("demo", 20)                                    # each one spends the server's own TMS quota
    ndr, key = None, config.TMS_API_KEY
    if key and time.monotonic() >= _sandbox_down_until:
        try:
            ndr = await asyncio.wait_for(_sandbox_ndr(body), 12)
        except (TmsError, asyncio.TimeoutError) as e:
            _sandbox_down_until = time.monotonic() + 120         # don't make the next visitor wait for it too
            logging.getLogger("demo").warning("sandbox can't create a test NDR (%s); using a practice parcel", getattr(e, "code", "TIMEOUT"))
    if ndr is None:
        ndr, key = practice.new_parcel(body.reason_code, body.language, body.customer_name), PRACTICE_KEY
    conv, texts = await agent.start(ndr, key, source="practice" if key == PRACTICE_KEY else "demo")
    return {"practice": conv["source"] == "practice", "conversation_id": conv["id"], "awb": conv["awb"], "messages": [{"text": t} for t in texts]}


@app.get("/api/ops/metrics", dependencies=[Depends(ops_auth)])
def ops_metrics():
    return metrics()


def metrics() -> dict:
    rows = db.q("SELECT * FROM conversations")
    contacted = [r for r in rows if r["first_contact_at"]]
    replied = [r for r in contacted if r["last_customer_at"]]
    resolved = [r for r in rows if r["status"] == "resolved"]
    rescued = [r for r in resolved if r["outcome"] in RESCUE_OUTCOMES]
    ttr = sorted((datetime.fromisoformat(r["resolved_at"]) - datetime.fromisoformat(r["first_contact_at"])).total_seconds() / 60
                 for r in resolved if r["resolved_at"] and r["first_contact_at"])
    llm = db.q("SELECT COALESCE(SUM(cost_inr),0) c, COALESCE(SUM(tokens_in),0) i, COALESCE(SUM(tokens_out),0) o FROM llm_usage")[0]
    sent = db.q("SELECT COUNT(*) n FROM messages WHERE sender IN ('agent','ops')")[0]["n"]
    channel_cost = sent * config.CHANNEL_INR_PER_MSG
    total_cost = llm["c"] + channel_cost
    by = lambda key: {k: sum(1 for r in rows if r[key] == k) for k in sorted({r[key] or "-" for r in rows})}
    return {
        "conversations": len(rows), "contacted": len(contacted), "replied": len(replied),
        "resolved": len(resolved), "rescued": len(rescued),
        "rescued_pct": round(100 * len(rescued) / len(contacted), 1) if contacted else 0.0,
        "rto_confirmed": sum(1 for r in resolved if r["outcome"] == "rto"),
        "needs_ops": sum(1 for r in rows if r["status"] == "needs_ops"),
        "human": sum(1 for r in rows if r["status"] == "human"),
        "opted_out": sum(1 for r in rows if r["status"] == "opted_out"),
        "median_minutes_to_resolve": round(statistics.median(ttr), 1) if ttr else None,
        "by_status": by("status"), "by_outcome": by("outcome"), "by_language": by("language"),
        "cost": {"llm_inr": round(llm["c"], 2), "llm_tokens_in": llm["i"], "llm_tokens_out": llm["o"],
                 "messages_sent": sent, "channel_inr": round(channel_cost, 2), "total_inr": round(total_cost, 2),
                 "per_rescued_inr": round(total_cost / len(rescued), 2) if rescued else None},
    }


# ------------------------------------------------------------------ pages
NO_CACHE = {"Cache-Control": "no-cache"}     # a deploy must not leave an old page in the browser


@app.get("/")
def root():
    return RedirectResponse("/console")


@app.get("/console")
def console_page():
    return FileResponse(STATIC / "console.html", headers=NO_CACHE)


@app.get("/chat/{cid}")
def chat_page(cid: str):
    return FileResponse(STATIC / "chat.html", headers=NO_CACHE)


@app.get("/waybill.js")
def waybill_js():
    return FileResponse(STATIC / "waybill.js", headers=NO_CACHE)


@app.get("/healthz")
def health():
    return {"ok": True, "eval_hooks": config.EVAL_HOOKS_ENABLED, "poller": config.POLL_ENABLED,
            "llm_fallback": bool(config.ANTHROPIC_API_KEY)}


def _conv(cid: str) -> dict:
    conv = db.get_conversation(cid)
    if not conv:
        raise HTTPException(404, "conversation not found")
    return conv


def _order(conv: dict) -> dict:
    """What was ordered and what the courier has to collect."""
    ndr = json.loads(conv["ndr_json"] or "{}")
    cash = conv["outcome"] != "prepaid" and str(ndr.get("payment_mode", "COD")).upper() == "COD"
    return {"item": (ndr.get("items") or [{}])[0].get("name"), "cod_amount": ndr.get("cod_amount") if cash else None}


def _public(r: dict) -> dict:
    """What the console sees: never the TMS key or the full phone number."""
    return {k: r[k] for k in ("id", "awb", "ndr_id", "brand", "reason_code", "language", "city", "customer_name",
                              "phone_masked", "state", "status", "outcome", "close_reason", "source", "created_at",
                              "first_contact_at", "last_agent_at", "last_customer_at", "reminder_sent",
                              "resolved_at", "takeover_by")}
