"""Everyday wording: what counts as a yes, indirect times, partial addresses, more ways to say stop."""
import asyncio
import json
from datetime import datetime

import pytest

from app import config, db, nlu
from app.agent import Agent
from tests.conftest import ndr, no_sleep
from tests.fake_tms import FakeTms


@pytest.fixture(autouse=True)
def reset_clock():
    yield
    config.set_clock(None)


def play(turns, reason="CUSTOMER_NOT_REACHABLE", lang="en"):
    return asyncio.run(_play(turns, reason, lang))


async def _play(turns, reason, lang):
    now = datetime(2026, 12, 21, 9, tzinfo=config.IST)          # a Monday
    config.set_clock(now)
    db.connect(":memory:")
    tms = FakeTms(today=now.date())
    agent = Agent(transport=tms.transport, sleep=no_sleep)
    n = ndr(1, reason=reason, lang=lang)
    tms.add(n)
    conv, _ = await agent.start(n, "k", "t")
    for t in turns:
        await agent.on_customer(conv["id"], t)
    return db.get_conversation(conv["id"]), [(w[1], w[2]) for w in tms.writes]


@pytest.mark.parametrize("text", [
    "yes but I need to check with my family", "ok I'll decide tonight", "yes, if the price is lower", "sure, maybe", "ok give me two minutes",
    "haan soch ke batati hu", "haan agar chhutti mili to", "theek hai baad me batata hu", "book mat karna", "haan lekin abhi nahi",
    "हाँ, पहले घर में पूछ लूँ", "ठीक है, सोचती हूँ", "சரி, யோசிக்கிறேன்", "seri, apram solren", "I never said yes", "yes what is this about",
    "yes book it, sorry wrong chat", "ok but nobody will be there"])
def test_a_yes_with_a_doubt_books_nothing(text):
    conv, writes = play(["tomorrow evening", text])
    assert writes == [] and conv["status"] != "resolved"


@pytest.mark.parametrize("text", [
    "yes go ahead please", "haan bhai book kar do", "ji bilkul pakka", "yes tomorrow evening is fine", "kal shaam ko bhej do", "arre haan kar do yaar",
    "हाँ भैया, बुक कर दीजिए", "ठीक है कल शाम को भेज दो", "ஆமா, புக் பண்ணுங்க", "sari anna, book pannidunga", "ok done, thank you so much", "that's it"])
def test_a_clear_yes_books_once(text):
    conv, writes = play(["tomorrow evening", text])
    assert conv["status"] == "resolved" and [a for a, _ in writes] == ["reattempt"]


def test_send_it_is_not_a_yes_to_a_return():
    _, writes = play(["I don't want this", "bhej do"], reason="CUSTOMER_REFUSED")
    assert writes == []


@pytest.mark.parametrize("text,slot", [
    ("tomorrow around breakfast", "morning"), ("kal lunch ke time", "afternoon"), ("tomorrow after dinner", "evening"), ("kal 7 ke baad", "evening"),
    ("kal 11 ke aaspaas", "morning"), ("कल ऑफिस के बाद", "evening"), ("நாளைக்கு சாயங்காலம் வாங்க", "evening"), ("tomorow mornig", "morning"),
    ("kal dopahar se pehle", "morning"), ("tomorrow once I'm back from work", "evening")])
def test_indirect_times(text, slot):
    p = nlu.parse(text)
    assert (p.day_offset, p.slot) == (1, slot)


@pytest.mark.parametrize("text,weekday", [
    ("I'm travelling till Tuesday, Wednesday morning is good", 2), ("back on Monday night, come Tuesday morning", 1), ("abhi bahar hu, jumeraat ko subah aana", 3)])
def test_the_day_they_are_away_is_not_the_day_they_want(text, weekday):
    p = nlu.parse(text)
    assert p.weekday == weekday and p.slot == "morning"


@pytest.mark.parametrize("text,action,reason", [
    ("just send me the link", "prepaid", "COD_NOT_READY"), ("bank transfer chalega?", "prepaid", "COD_NOT_READY"), ("मोबाइल से भेज देता हूँ", "prepaid", "COD_NOT_READY"),
    ("not interested anymore", "rto", "CUSTOMER_REFUSED"), ("ऑर्डर कैंसिल कर दीजिए", "rto", "CUSTOMER_REFUSED"), ("market se le liya maine", "rto", "CUSTOMER_REFUSED")])
def test_indirect_payment_and_refusal(text, action, reason):
    conv, _ = play([text], reason=reason)
    assert json.loads(conv["pending_json"])["action"] == action


@pytest.mark.parametrize("text,stop", [
    ("pls stop", True), ("स्टॉप", True), ("மெசேஜ் அனுப்பாதீர்கள்", True), ("ye messages rok do", True), ("mera number list se hata do", True), ("I don't wish to receive any more messages", True),
    ("near the bus stop", False), ("I got no message from him", False), ("stop sending this to my old address", False), ("मुझे कोई मैसेज नहीं आया", False)])
def test_more_ways_to_say_stop(text, stop):
    assert nlu.parse(text).stop is stop


@pytest.mark.parametrize("turns,line1,landmark,pin", [
    (["House 4, 3rd Cross, Anna Nagar, near Post Office, 600040. Deliver tomorrow evening", "yes"], "House 4, 3rd Cross, Anna Nagar", "Post Office", "600040"),
    (["address galat hai", "Makan no 21, Shiv Nagar", "mandir ke peeche", "800016", "haan sahi hai"], "Makan no 21, Shiv Nagar", "mandir", "800016"),
    (["Flat 9, Lake View, near City Hospital, 400021", "no, flat 19", "yes"], "Flat 19, Lake View", "City Hospital", "400021"),
    (["7/2 Mount Road, 600002", "no landmark", "yes"], "7/2 Mount Road", "", "600002")])
def test_addresses_people_really_type(turns, line1, landmark, pin):
    _, writes = play(turns, reason="ADDRESS_ISSUE")
    a, body = writes[0]
    assert a == "address" and (body["line1"], body["landmark"], body["pincode"]) == (line1, landmark, pin)


def test_only_the_landmark_was_missing():
    conv, writes = play(["near Reliance Fresh"], reason="ADDRESS_ISSUE")
    pend = json.loads(conv["pending_json"])
    assert writes == [] and conv["state"] == "confirm" and pend["landmark"] == "Reliance Fresh" and pend["line1"] and pend["pincode"]


def test_a_day_sent_with_the_address_is_not_lost():
    conv, writes = play(["House 4, 3rd Cross, Anna Nagar, near Post Office, 600040. Deliver tomorrow evening", "yes", "yes"], reason="ADDRESS_ISSUE")
    assert [a for a, _ in writes] == ["address", "reattempt"] and writes[1][1]["slot"] == "evening"
