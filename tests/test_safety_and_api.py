import logging
import re

from fastapi.testclient import TestClient

from app import config, db, i18n
from app.pii import PiiLogFilter, mask_for_llm
from tests.conftest import ndr

FORBIDDEN = re.compile(r"discount|refund|cashback|free delivery|% off|छूट|रिफंड|தள்ளுபடி", re.I)


def test_no_template_promises_refunds_or_discounts():
    for key, langs in i18n.T.items():
        for lang, text in langs.items():
            assert not FORBIDDEN.search(text), (key, lang)


def test_llm_masking_removes_pii():
    out = mask_for_llm("I am Ravi Kumar, call 98765 43210, flat 302 at 12 Old Road, pin 560038",
                       ["Ravi Kumar", "Ravi", "12, Old Road"])
    assert "Ravi" not in out and "98765" not in out and "302" not in out and "560038" not in out


def test_log_filter_masks_phone():
    rec = logging.LogRecord("x", logging.INFO, "", 0, "customer phone %s", ("+91 9876543210",), None)
    PiiLogFilter().filter(rec)
    assert "9876543210" not in rec.getMessage()


def test_eval_hooks_end_to_end(env, monkeypatch):
    agent, tms = env
    from app import main
    monkeypatch.setattr(main, "agent", agent)
    monkeypatch.setattr(config, "EVAL_HOOKS_ENABLED", True)
    n = ndr(50, reason="CUSTOMER_REFUSED", lang="hi")
    tms.add(n)
    c = TestClient(main.app)
    r = c.post("/api/eval/conversations", json={"awb": n["awb"], "tms_api_key": "k"}).json()
    assert r["conversation_id"] and r["messages"][0]["text"]
    cid = r["conversation_id"]
    r1 = c.post(f"/api/eval/conversations/{cid}/messages", json={"text": "मैंने ऑर्डर नहीं किया, वापस ले जाओ"}).json()
    r2 = c.post(f"/api/eval/conversations/{cid}/messages", json={"text": "हाँ"}).json()
    assert r1["messages"] and r2["messages"]
    assert [w[1] for w in tms.writes] == ["rto"]
    m = c.get("/api/ops/metrics").json()
    assert m["resolved"] == 1 and m["rto_confirmed"] == 1
    d = c.get(f"/api/ops/conversations/{cid}").json()
    assert "tms_key" not in d and d["phone_masked"].startswith("****")


def test_eval_hooks_off_by_default(monkeypatch):
    from app import main
    monkeypatch.setattr(config, "EVAL_HOOKS_ENABLED", False)
    db.connect(":memory:")
    assert TestClient(main.app).post("/api/eval/conversations", json={"awb": "x", "tms_api_key": "k"}).status_code == 404


def test_poll_returns_at_once_and_runs_in_background(env, monkeypatch):
    import asyncio
    agent, tms = env
    from app import main
    monkeypatch.setattr(main, "agent", agent)
    monkeypatch.setattr(main, "_poll_task", None)
    monkeypatch.setattr(config, "TMS_API_KEY", "k")
    for i in range(60, 65):
        tms.add(ndr(i))

    async def go():
        first = await main.ops_poll(pages=1)
        assert first["running"] and first["started"] == 0
        task = main._poll_task
        await main.ops_poll(pages=1)
        assert main._poll_task is task                  # a second click joins the same check
        await task
        assert await main.ops_poll_status() == {"running": False, "started": 5, "error": None}
        await main.ops_poll(pages=1)
        await main._poll_task
        assert (await main.ops_poll_status())["started"] == 0   # nothing opened twice

        async def broken(*a, **k):
            raise main.TmsError(503, "DOWN", "down")
            yield
        monkeypatch.setattr(type(agent.tms("k")), "iter_ndr", broken)
        await main.ops_poll(pages=1)
        await main._poll_task
        s = await main.ops_poll_status()
        assert s["error"] and not s["running"]
    asyncio.run(go())
