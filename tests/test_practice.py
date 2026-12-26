"""The demo button keeps working while the TMS sandbox is down, and says it is practice."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app import config, db, main
from app.practice_tms import PRACTICE_KEY, practice


@pytest.fixture
def client(monkeypatch):
    async def quick(_):
        return None
    broken = httpx.MockTransport(lambda req: httpx.Response(500, json={"error": {"code": "INTERNAL"}}))
    monkeypatch.setattr(config, "TMS_API_KEY", "real-key")
    monkeypatch.setattr(config, "EVAL_HOOKS_ENABLED", True)
    monkeypatch.setattr(main.agent, "_transport", broken)
    monkeypatch.setattr(main.agent, "_sleep", quick)
    monkeypatch.setattr(main.agent, "_clients", {})
    monkeypatch.setattr(main, "_sandbox_down_until", 0.0)
    main._hits.clear() if hasattr(main, "_hits") else None
    db.connect(":memory:")
    return TestClient(main.app)


def test_demo_falls_back_to_a_marked_practice_parcel(client):
    r = client.post("/api/demo/ndr", json={"customer_name": "Asha"}).json()
    assert r["practice"] and "PRACTICE" in r["awb"] and r["messages"]
    say = lambda t: client.post(f"/api/chat/{r['conversation_id']}/messages", json={"text": t})  # noqa: E731
    say("day after tomorrow evening") if config.now_ist().weekday() != 4 else say("tomorrow evening")
    say("yes")
    d = client.get(f"/api/chat/{r['conversation_id']}").json()
    assert d["status"] == "resolved" and d["practice"]
    assert [w[1] for w in practice.writes_for(r["awb"])] == ["reattempt"]


def test_the_test_hooks_never_use_practice_parcels(client):
    awb = client.post("/api/demo/ndr", json={"customer_name": "Asha"}).json()["awb"]
    assert client.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": "some-key"}).status_code >= 400
    assert PRACTICE_KEY not in client.get("/api/ops/conversations").text
