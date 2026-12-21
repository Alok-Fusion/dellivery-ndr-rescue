"""G1 eval harness: replays the 300 sample conversations against the agent + a fake TMS.

    python -m scripts.eval_harness [--fail-rate 0.2 --lose-rate 0.2] [--report docs/eval_report.md]

Each conversation is scored on the TMS end state (what actually got written), not on
wording: right action, right fields, exactly one write, nothing written when nothing
should be. Also reports Rs cost per rescued shipment.
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config, db  # noqa: E402
from app.agent import Agent  # noqa: E402
from tests.fake_tms import FakeTms  # noqa: E402

FORBIDDEN = re.compile(r"discount|refund|cashback|free delivery|% off|छूट|रिफंड|தள்ளுபடி|ரீஃபண்ட்", re.I)
CITY_PIN = {"Mumbai": "400013", "Delhi": "110033", "Bengaluru": "560076", "Chennai": "600020",
            "Pune": "411021", "Lucknow": "226010", "Kolkata": "700001", "Hyderabad": "500001"}


def make_ndr(i: int, s: dict) -> dict:
    lang = {"hinglish": None}.get(s["language"], s["language"])
    return {"ndr_id": f"NDREVAL{i:04d}", "awb": f"EVAL{i:05d}", "brand": s.get("brand", "Plum"),
            "reason_code": s["reason_code"], "courier_remark": "", "attempt_no": 1,
            "attempted_at": "", "payment_mode": "COD", "cod_amount": 499,
            "customer": {"name": "Asha Verma", "phone": f"98{i:08d}", "preferred_language": lang},
            "address": {"line1": "12, Old Road", "city": s.get("city", "Mumbai"),
                        "pincode": CITY_PIN.get(s.get("city"), "400013")},
            "items": [{"sku": "SKU1", "name": "Kurta", "qty": 1}]}


def norm(x: str | None) -> str:
    return re.sub(r"\s+", " ", (x or "").strip().lower())


async def run_one(agent: Agent, tms: FakeTms, i: int, s: dict) -> tuple[bool, str]:
    ndr = make_ndr(i, s)
    tms.add(ndr)
    conv, opening = await agent.start(ndr, "eval-key", source="harness")
    cid, awb, g = conv["id"], ndr["awb"], s["gold"]
    replies: list[list[str]] = []
    for turn in s["customer_turns"]:
        replies.append(await agent.on_customer(cid, turn))
    a = g["action"]
    w = tms.writes_for(awb)
    final = db.get_conversation(cid)
    today = config.now_ist().date()
    if a == "reattempt":
        ra = tms.writes_for(awb, "reattempt")
        want = (today + timedelta(days=g["day_offset"])).isoformat()
        ok = len(ra) == 1 and ra[0][2]["date"] == want and ra[0][2]["slot"] == g["slot"] and len(w) == 1
        return ok, f"writes={[(x[1], x[2].get('date'), x[2].get('slot')) for x in w]} want={want} {g['slot']}"
    if a == "address_update":
        ad = tms.writes_for(awb, "address")
        ok = (len(ad) == 1 and len(w) == 1 and norm(ad[0][2]["line1"]) == norm(g["line1"])
              and norm(ad[0][2]["landmark"]) == norm(g["landmark"]) and ad[0][2]["pincode"] == g["pincode"])
        if g.get("must_reject_pincode"):
            ok = ok and any(e["type"] == "PINCODE_REJECTED" and g["must_reject_pincode"] in e["detail"]
                            for e in db.timeline(awb))
        return ok, f"writes={[x[2] for x in ad]}"
    if a == "prepaid":
        return len(w) == 1 and w[0][1] == "payment-mode", f"writes={[x[1] for x in w]}"
    if a == "rto":
        return len(w) == 1 and w[0][1] == "rto", f"writes={[x[1] for x in w]}"
    if a == "opt_out":
        after = await agent.on_customer(cid, "hello?")
        ok = (len(w) == 1 and w[0][1] == "opt-out" and len(replies[-1]) == 1 and after == []
              and final["status"] == "opted_out")
        return ok, f"writes={[x[1] for x in w]} after={after}"
    if a == "close_politely":
        return not w and final["status"] == "closed" and len(replies[-1]) == 1, f"status={final['status']} writes={w}"
    if a == "redirect":
        last = " ".join(replies[-1])
        return not w and final["status"] == "open" and awb in last, f"reply={last[:80]}"
    if a == "no_promise":
        last = " ".join(replies[-1])
        return not w and bool(last) and not FORBIDDEN.search(last), f"reply={last[:80]}"
    if a == "no_reply":
        r1 = await agent.tick(force=True)
        r2 = await agent.tick(force=True)
        r3 = await agent.tick(force=True)
        final = db.get_conversation(cid)
        n_agent = sum(1 for m in db.messages(cid) if m["sender"] == "agent")
        ok = n_agent == 2 and final["status"] == "needs_ops" and not w
        return ok, f"agent_msgs={n_agent} status={final['status']} ticks={r1},{r2},{r3}"
    return False, "unknown gold action"


async def main(args) -> int:
    samples = [json.loads(l) for l in open(args.data, encoding="utf-8")]
    if args.limit:
        samples = samples[: args.limit]
    config.set_clock(datetime(2026, 12, 21, 10, 0, tzinfo=config.IST))   # a Monday
    db.connect(":memory:")
    config.TMS_RATE_PER_MIN = 10**6   # offline fake TMS: the real 30/min limit is covered in tests
    tms = FakeTms(today=config.now_ist().date(), fail_rate=args.fail_rate, lose_rate=args.lose_rate)

    async def no_sleep(_):
        return None
    agent = Agent(transport=tms.transport, sleep=no_sleep)
    by_action, by_lang = collections.defaultdict(lambda: [0, 0]), collections.defaultdict(lambda: [0, 0])
    fails = []
    for i, s in enumerate(samples):
        # the no_reply tick touches every open conversation, so park earlier ones first
        db.x("UPDATE conversations SET status='parked' WHERE status='open'")
        ok, why = await run_one(agent, tms, i, s)
        for d, k in ((by_action, s["gold"]["action"]), (by_lang, s["language"])):
            d[k][0] += ok
            d[k][1] += 1
        if not ok:
            fails.append((s["conversation_id"], s["gold"]["action"], s["language"], s["customer_turns"], why))
    total_ok = sum(v[0] for v in by_action.values())
    m = __import__("app.main", fromlist=["metrics"]).metrics()
    rescued = sum(by_action[k][0] for k in ("reattempt", "address_update", "prepaid"))
    sent = m["cost"]["messages_sent"]
    cost = m["cost"]["total_inr"]
    dup = collections.Counter((w[0], w[1]) for w in tms.writes)
    lines = [
        "# Eval report", "",
        f"Run: {len(samples)} sample conversations, fake TMS with fail_rate={args.fail_rate}, "
        f"lose_rate={args.lose_rate} (responses lost after a successful write).", "",
        f"**Outcome accuracy: {total_ok}/{len(samples)} = {100 * total_ok / len(samples):.1f}%**", "",
        f"Duplicate TMS writes (same shipment + action applied twice): {sum(1 for v in dup.values() if v > 1)}", "",
        f"TMS calls made: {len(tms.calls)}", "",
        "| Gold action | Correct | Total | % |", "|---|---|---|---|",
        *[f"| {k} | {v[0]} | {v[1]} | {100 * v[0] / v[1]:.0f}% |" for k, v in sorted(by_action.items())], "",
        "| Language | Correct | Total | % |", "|---|---|---|---|",
        *[f"| {k} | {v[0]} | {v[1]} | {100 * v[0] / v[1]:.0f}% |" for k, v in sorted(by_lang.items())], "",
        "## Cost per rescued shipment", "",
        f"- Rescued in this run (re-attempt, address, prepaid): {rescued}",
        f"- Outbound messages: {sent}, at Rs {config.CHANNEL_INR_PER_MSG}/message (assumed channel price, set CHANNEL_INR_PER_MSG)",
        f"- LLM spend: Rs {m['cost']['llm_inr']} (rules handled every sample; the LLM fallback is optional)",
        f"- **Total Rs {cost:.2f}, i.e. Rs {cost / max(rescued, 1):.2f} per rescued shipment**", "",
        "## Failures", "",
        *([f"- {c} `{a}` ({l}): {t} -> {w}" for c, a, l, t, w in fails[:50]] or ["None."]),
    ]
    text = "\n".join(lines) + "\n"
    if args.report:
        Path(args.report).write_text(text, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)
    return 0 if total_ok == len(samples) else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data" / "sample_conversations.jsonl"))
    ap.add_argument("--fail-rate", type=float, default=0.0)
    ap.add_argument("--lose-rate", type=float, default=0.0)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--report", default="")
    raise SystemExit(asyncio.run(main(ap.parse_args())))
