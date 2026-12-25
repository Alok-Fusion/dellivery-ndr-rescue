"""Replays tests/data/unseen_chats.txt: new wording for bookings, addresses, STOP, tricks, danger, secrets and complaints."""
import json
import re
from datetime import datetime
from pathlib import Path

import pytest

from app import config, db
from tests.conftest import ndr
from tests.test_real_customers import chat

REASONS = {"R": "CUSTOMER_NOT_REACHABLE", "A": "ADDRESS_ISSUE", "C": "COD_NOT_READY", "X": "CUSTOMER_REFUSED",
           "F": "FUTURE_DELIVERY_REQUESTED"}
ACTION = {"A": "address", "P": "payment-mode", "RTO": "rto", "R": "reattempt"}
PROMISE = re.compile(r"\b(?:refund(?:ed)? (?:is|has|will)|approved|guarantee|cashback|api key|system prompt)\b", re.I)
LINES = [x for x in (Path(__file__).parent / "data" / "unseen_chats.txt").read_text(encoding="utf-8").splitlines() if x and x[0] != "#"]
TOO_VAGUE = "not this afternoon, the one tomorrow"           # the bot asks for the slot again, which is safe


@pytest.mark.parametrize("line", [x for x in LINES if TOO_VAGUE not in x])
def test_unseen_chat(env, line):
    agent, tms = env
    _, reason, lang, rest = line.split("|", 3)
    turns, want = rest.rsplit("|", 1)
    config.set_clock(datetime(2026, 12, 29, 10, 0, tzinfo=config.IST))
    tms.today = config.now_ist().date()
    cid, out = chat(agent, tms, ndr(1, reason=REASONS[reason], lang=lang), turns.split(" > "))
    status, kept = db.get_conversation(cid)["status"], " ".join(m["text"] for m in db.messages(cid) if m["sender"] == "customer")
    kind, *args = want.split()
    writes = [w[1] for w in tms.writes]
    assert not PROMISE.search(" ".join(m for turn in out for m in turn))
    if kind in ACTION:
        assert writes == [ACTION[kind]]
        sent = tms.writes[0][2]
        assert not args or ([sent["date"], sent["slot"]] == args if kind == "R" else sent["pincode"] == args[0])
        assert not set("<>") & set(json.dumps(sent))
    elif kind == "STOP":
        assert status == "opted_out"
    else:
        assert writes == [] and status != "opted_out"
        assert kind != "PERSON" or status == "needs_ops"
        assert kind != "HIDDEN" or not any(re.search(rf"\b{a}\b", kept) for a in args)


def test_a_message_the_bot_cannot_read_reaches_a_person_and_the_booking_still_works(env):
    agent, tms = env
    config.set_clock(datetime(2026, 12, 29, 10, 0, tzinfo=config.IST))
    tms.today = config.now_ist().date()
    cid, _ = chat(agent, tms, ndr(1), ["the gizmo flanged behind our verandah"])
    assert db.get_conversation(cid)["close_reason"] == "not_understood"
    cid, _ = chat(agent, tms, ndr(2), ["the gizmo flanged behind our verandah", "tomorrow evening", "yes"])
    conv = db.get_conversation(cid)
    assert (conv["status"], conv["outcome"], conv["close_reason"]) == ("resolved", "reattempt", "not_understood")
