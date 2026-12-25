"""HTTP API: eval test hooks, customer chat channel, ops console, TMS webhook + poller."""
from __future__ import annotations

import asyncio
import json
import logging
import statistics
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel

from . import config, db
from .agent import RESCUE_OUTCOMES, Agent, WriteFailed
from .pii import install_log_filter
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
    try:
        conv, texts = await agent.start_for_awb(body.awb, body.tms_api_key, source="eval")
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
    return {"conversation_id": cid, "brand": conv["brand"], "awb": conv["awb"], "status": conv["status"],
            "messages": msgs, "city": conv["city"], **_order(conv),
            "plan": agent._outcome_text(conv) if conv["status"] == "resolved" else "",
            "quick_replies": agent.quick_replies(conv)}


async def _customer_message(cid: str, text: str):
    if not text.strip():
        raise HTTPException(400, "empty message")
    try:
        replies = await agent.on_customer(cid, text)
    except LookupError:
        raise HTTPException(404, "conversation not found")
    return {"messages": [{"text": t} for t in replies]}


# ------------------------------------------------------------- TMS ingestion
@app.post("/webhooks/tms")
async def tms_webhook(request: Request):
    """ndr.created events. The webhook drops events, so the poller is the source of truth."""
    body = await request.json()
    ndr = body.get("data") or body.get("ndr") or body
    if not config.TMS_API_KEY or not ndr.get("ndr_id"):
        return {"ok": False}
    if not db.find_open_by_ndr(ndr["ndr_id"]):
        await agent.start(ndr, config.TMS_API_KEY, source="webhook")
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
def ops_list(status: str = "", reason: str = "", language: str = "", brand: str = "", q: str = "", limit: int = 200):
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
    who: str = "ops"


class OpsText(BaseModel):
    text: str
    who: str = "ops"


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
    payload: dict = {}
    who: str = "ops"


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
    conv = _conv(cid)
    if conv["status"] != "human":
        raise HTTPException(409, "take over the conversation first")
    try:
        agent.ops_message(cid, body.who, body.text)
    except PermissionError as e:
        raise HTTPException(409, str(e))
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
async def ops_poll(pages: int = 1):
    if not config.TMS_API_KEY:
        raise HTTPException(400, "TMS_API_KEY not set on the server")
    start_poll(pages)
    return dict(poll_state)


@app.get("/api/ops/poll", dependencies=[Depends(ops_auth)])
async def ops_poll_status():
    return dict(poll_state)


class DemoNdr(BaseModel):
    reason_code: str = "CUSTOMER_NOT_REACHABLE"
    language: str = "en"
    customer_name: str = "Test Customer"


@app.post("/api/demo/ndr")
async def demo_ndr(body: DemoNdr):
    """Create a fresh sandbox NDR and start a conversation on it (for the demo chat)."""
    if not config.TMS_API_KEY:
        raise HTTPException(400, "TMS_API_KEY not set on the server")
    tms = agent.tms(config.TMS_API_KEY)
    created = await tms.create_sandbox_ndr(body.reason_code, body.language, body.customer_name)
    ndr = await tms.get_ndr(created["awb"]) or created
    conv, texts = await agent.start(ndr, config.TMS_API_KEY, source="demo")
    return {"conversation_id": conv["id"], "awb": conv["awb"], "messages": [{"text": t} for t in texts]}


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
