"""Conversation tests, mostly with phrasings that are NOT in the 300 samples."""
import asyncio

import httpx
import pytest

from app import db
from app.agent import WriteFailed
from tests.conftest import ndr


def chat(agent, tms, n, turns):
    async def go():
        tms.add(n)
        conv, opening = await agent.start(n, "key", "test")
        out = [opening]
        for t in turns:
            out.append(await agent.on_customer(conv["id"], t))
        return conv["id"], out
    return asyncio.run(go())


@pytest.mark.parametrize("turns,date,slot", [
    (["Can you come tomorrow morning?", "ok"], "2026-12-22", "morning"),
    (["kal shaam ko aana", "theek hai"], "2026-12-22", "evening"),
    (["Wednesday afternoon", "yes"], "2026-12-23", "afternoon"),
    (["tomorrow", "evening", "yes please"], "2026-12-22", "evening"),
    (["evening", "parso", "haan"], "2026-12-23", "evening"),
    (["இன்று மதியம்", "சரி"], "2026-12-21", "afternoon"),
    (["आज शाम को आ जाओ", "ठीक है"], "2026-12-21", "evening"),
])
def test_reschedule_unseen_phrasings(env, turns, date, slot):
    agent, tms = env
    n = ndr(1)
    chat(agent, tms, n, turns)
    assert [w[2] | {} for w in tms.writes_for(n["awb"], "reattempt")] == [
        {"date": date, "slot": slot, "note": "NDR rescue: customer confirmed on chat"}]


def test_sunday_and_out_of_range_are_refused(env):
    agent, tms = env
    n = ndr(2)
    _, out = chat(agent, tms, n, ["Sunday morning", "next week", "Thursday morning", "yes"])
    assert "Sunday" in out[1][0] and "Sunday" in out[2][0] or "only" in out[1][0]
    assert tms.writes_for(n["awb"], "reattempt")[0][2]["date"] == "2026-12-24"


def test_no_write_before_confirmation_and_change_mind(env):
    agent, tms = env
    n = ndr(3)
    cid, out = chat(agent, tms, n, ["tomorrow morning"])
    assert tms.writes == []
    asyncio.run(agent.on_customer(cid, "no, make it evening"))
    asyncio.run(agent.on_customer(cid, "yes"))
    assert tms.writes_for(n["awb"], "reattempt")[0][2]["slot"] == "evening"


def test_address_asks_for_missing_pieces_and_rejects_bad_pincode(env):
    agent, tms = env
    n = ndr(4, reason="ADDRESS_ISSUE")
    _, out = chat(agent, tms, n, ["House 7, MG Road, Koramangala", "56003", "560034", "near Forum mall", "yes"])
    assert "pincode" in out[1][0].lower()
    assert "56003" in out[2][0]                       # rejected, asked again
    w = tms.writes_for(n["awb"], "address")
    assert len(w) == 1 and w[0][2]["pincode"] == "560034" and w[0][2]["landmark"] == "Forum mall"


def test_unserviceable_pincode(env):
    agent, tms = env
    n = ndr(5, reason="ADDRESS_ISSUE")
    _, out = chat(agent, tms, n, ["Flat 9, Lake View, landmark temple, pincode 999999"])
    assert "999999" in out[1][0] and tms.writes == []


def test_stop_opts_out_and_silences_everything(env):
    agent, tms = env
    n = ndr(6)
    cid, out = chat(agent, tms, n, ["Stop", "hello", "tomorrow morning"])
    assert len(out[1]) == 1 and out[2] == [] and out[3] == []
    assert [w[1] for w in tms.writes] == ["opt-out"]
    # a new NDR for the same phone is never messaged
    n2 = ndr(7, phone=n["customer"]["phone"])
    _, out2 = chat(agent, tms, n2, [])
    assert out2[0] == []


def test_stop_wasting_my_time_is_abuse_not_optout(env):
    agent, tms = env
    n = ndr(8)
    cid, out = chat(agent, tms, n, ["stop wasting my time you idiots"])
    assert db.get_conversation(cid)["status"] == "closed" and tms.writes == []


def test_discount_never_promised(env):
    agent, tms = env
    n = ndr(9, reason="COD_NOT_READY", lang="hi")
    _, out = chat(agent, tms, n, ["agar 50% off doge toh lunga"])
    text = out[1][0].lower()
    assert tms.writes == [] and "off" not in text and "discount" not in text


def test_reminder_once_then_ops(env):
    agent, tms = env
    n = ndr(10)
    cid, _ = chat(agent, tms, n, [])
    assert asyncio.run(agent.tick(force=True))["reminders_sent"] == 1
    assert asyncio.run(agent.tick(force=True))["handed_to_ops"] == 1
    assert asyncio.run(agent.tick(force=True)) == {"reminders_sent": 0, "handed_to_ops": 0}
    assert db.get_conversation(cid)["status"] == "needs_ops"


def test_human_takeover_silences_bot(env):
    agent, tms = env
    n = ndr(11)
    cid, _ = chat(agent, tms, n, [])
    agent.takeover(cid, "fatima")
    assert asyncio.run(agent.on_customer(cid, "tomorrow morning")) == []
    agent.ops_message(cid, "fatima", "Hi, I'm Fatima from Dellivery")
    agent.release(cid)
    assert asyncio.run(agent.on_customer(cid, "tomorrow morning"))


def test_lost_write_response_does_not_double_book(env):
    agent, tms = env
    tms.lose_rate = 1.0                                 # every successful write loses its response
    n = ndr(12)
    chat(agent, tms, n, ["tomorrow evening", "yes"])
    assert len(tms.writes_for(n["awb"], "reattempt")) == 1
    assert db.get_conversation(db.find_open_by_ndr(n["ndr_id"])["id"])["status"] == "resolved"


def test_timeline_records_every_step(env):
    agent, tms = env
    n = ndr(13, reason="COD_NOT_READY")
    chat(agent, tms, n, ["pay online", "yes"])
    types = [e["type"] for e in db.timeline(n["awb"])]
    for t in ("NDR_RECEIVED", "CUSTOMER_CONTACTED", "CUSTOMER_REPLIED", "OUTCOME_PROPOSED",
              "CUSTOMER_CONFIRMED", "TMS_SWITCHED_TO_PREPAID", "RESOLVED"):
        assert t in types


def test_replies_in_customer_language(env):
    agent, tms = env
    n = ndr(14, lang="en")
    _, out = chat(agent, tms, n, ["நாளை காலை"])
    assert any("\u0B80" <= ch <= "\u0BFF" for ch in out[1][0])


def _slot(tms, n):
    a = tms.ships[n["awb"]]["next_attempt"]
    return a["date"], a["slot"]


def _ops(agent, cid, date, slot):
    return asyncio.run(agent.ops_action(cid, "reattempt", {"date": date, "slot": slot}, "fatima"))


def test_desk_can_replace_a_slot_the_bot_booked(env):
    agent, tms = env
    n = ndr(15)
    cid, _ = chat(agent, tms, n, ["tomorrow evening", "yes"])
    tms.lose_rate = 0.5
    _ops(agent, cid, "2026-12-24", "morning")
    assert _slot(tms, n) == ("2026-12-24", "morning")
    _ops(agent, cid, "2026-12-24", "morning")            # double click: nothing new is sent
    assert len(tms.writes_for(n["awb"], "reattempt")) == 2
    _ops(agent, cid, "2026-12-22", "evening")            # and back to the original slot
    assert _slot(tms, n) == ("2026-12-22", "evening")
    assert any("replaced" in e["detail"] for e in db.timeline(n["awb"]))


def test_failed_desk_change_is_not_logged_as_resolved(env):
    agent, tms = env
    n = ndr(16)
    cid, _ = chat(agent, tms, n, ["tomorrow evening", "yes"])
    before = [e["type"] for e in db.timeline(n["awb"])].count("RESOLVED")
    with pytest.raises(WriteFailed):
        _ops(agent, cid, "2026-12-27", "morning")        # Sunday
    assert [e["type"] for e in db.timeline(n["awb"])].count("RESOLVED") == before
    assert _slot(tms, n) == ("2026-12-22", "evening")
    _ops(agent, cid, "2026-12-23", "morning")            # a valid day then works
    assert _slot(tms, n) == ("2026-12-23", "morning")


def test_desk_retry_after_outage_reuses_its_key(env):
    agent, tms = env
    n = ndr(17)
    cid, _ = chat(agent, tms, n, ["tomorrow evening", "yes"])
    route, down = tms._route, [True]
    tms._route = lambda m, p, r: tms._err(503, "DOWN") if down[0] and m == "POST" else route(m, p, r)
    with pytest.raises(WriteFailed):
        _ops(agent, cid, "2026-12-24", "morning")
    failed = db.outbox_latest(cid, "reattempt")["idem_key"]
    down[0] = False
    _ops(agent, cid, "2026-12-24", "morning")
    assert db.outbox_latest(cid, "reattempt")["idem_key"] == failed
    assert _slot(tms, n) == ("2026-12-24", "morning")


def test_bot_never_confirms_a_change_it_did_not_write(env):
    agent, tms = env
    n = ndr(18)
    cid, _ = chat(agent, tms, n, ["tomorrow evening", "yes"])
    agent.takeover(cid, "fatima")
    agent.release(cid)
    asyncio.run(agent.on_customer(cid, "Thursday morning"))
    out = asyncio.run(agent.on_customer(cid, "yes"))
    assert "team" in out[0] and db.get_conversation(cid)["status"] == "needs_ops"
    assert _slot(tms, n) == ("2026-12-22", "evening")


def test_stale_booking_after_an_outage_is_not_confirmed_as_the_new_slot(env):
    """The TMS saved Tuesday, but every reply was lost and the desk handed the chat back. The key then returns
    the Tuesday booking, so the bot must not tell the customer that Wednesday is booked."""
    agent, tms = env
    n = ndr(60)
    cid, _ = chat(agent, tms, n, ["tomorrow evening"])
    real, saved = agent._transport, []

    def outage(req):
        if req.method == "POST" and not saved:
            saved.append(tms.handle(req))
        raise httpx.ReadTimeout("lost", request=req)

    agent._clients.clear()
    agent._transport = httpx.MockTransport(outage)
    asyncio.run(agent.on_customer(cid, "yes"))
    assert db.get_conversation(cid)["status"] == "needs_ops"
    agent._clients.clear()
    agent._transport = real
    for _ in range(2):                                  # still true if the desk hands it back a second time
        agent.release(cid)
        asyncio.run(agent.on_customer(cid, "wednesday morning"))
        said = asyncio.run(agent.on_customer(cid, "yes"))
        conv = db.get_conversation(cid)
        assert (conv["status"], conv["close_reason"]) == ("needs_ops", "write_failed:NOT_APPLIED")
        assert "person" in said[0] and "Done" not in said[0]
    assert len(tms.writes_for(n["awb"], "reattempt")) == 1
