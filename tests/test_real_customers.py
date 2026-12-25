"""How real people write: times, typos, negations, half-answers, second thoughts.

Every line here was a chat we tried by hand; many of them used to book, return or
pay for the wrong thing. "Today" is Friday 25 Dec 2026, 10:00.
"""
import asyncio

import pytest

from app import db, nlu
from tests.conftest import ndr
from tests.test_agent import chat
from tests.test_past_slots import at, booked

SAT, MON = "2026-12-26", "2026-12-28"


def talk(env, turns, reason="CUSTOMER_NOT_REACHABLE", lang="en"):
    agent, tms = env
    at(tms, 25, 10)
    n = ndr(80, reason=reason, lang=lang)
    cid, out = chat(agent, tms, n, turns)
    return n, db.get_conversation(cid), out


@pytest.mark.parametrize("text,day,slot", [
    ("tomorrow 3 pm", SAT, "afternoon"), ("come tomorrow at 6pm", SAT, "evening"), ("tomorrow after 5", SAT, "evening"),
    ("tomorrow between 1 and 3 pm", SAT, "afternoon"), ("tmrw 5-7pm pls", SAT, "evening"), ("tomorrow 11-1 pm", SAT, "morning"),
    ("tomorrow 12 pm", SAT, "afternoon"), ("I need it before 10 tomorrow", SAT, "morning"), ("kal 5 baje ke baad", SAT, "evening"),
    ("कल शाम 6 बजे के बाद", SAT, "evening"), ("only on saturday after 6pm", SAT, "evening"), ("28th morning", MON, "morning"),
    ("on 26 dec evening", SAT, "evening"), ("28 tarikh ko subah", MON, "morning"), ("Tommorow evning", SAT, "evening"),
    ("2moro eve", SAT, "evening"), ("sat 4pm", SAT, "evening"), ("mon mrng", MON, "morning"), ("anytime tomorrow", SAT, "morning"),
    ("good morning, come tomorrow evening", SAT, "evening"), ("can't do tomorrow. monday 2pm works", MON, "afternoon"),
    ("kal nahi parso bhi nahi, monday subah 11 baje", MON, "morning"), ("आज नहीं, सोमवार सुबह", MON, "morning"),
    ("நாளை வேண்டாம், திங்கள் காலை", MON, "morning"), ("I will not be there before 6 pm tomorrow", SAT, "evening"),
    ("I never refused it! please deliver tomorrow evening", SAT, "evening"), ("tonight", "2026-12-25", "evening"),
    ("no cash right now, come tomorrow evening", SAT, "evening"), ("cash nahi hai abhi, kal shaam ko de dunga", SAT, "evening"),
    ("give me a discount and come tomorrow evening", SAT, "evening"),
])
def test_day_and_time_the_way_people_say_it(env, text, day, slot):
    n, _, _ = talk(env, [text, "yes"])
    assert booked(env[1], n) == [(day, slot)]


@pytest.mark.parametrize("text", ["not today, I am out", "aaj mat bhejo", "I don't want it tomorrow", "kal bhi koi nahi aaya tha",
                                  "next friday evening", "after new year", "1st january morning", "I'm out of town for 10 days"])
def test_days_we_must_not_book(env, text):
    n, conv, _ = talk(env, [text, "yes"])
    assert env[1].writes == [] and conv["status"] == "open"


@pytest.mark.parametrize("reply", ["that's not right", "not ok", "theek nahi hai", "यह सही नहीं है", "சரி இல்லை", "ok wait", "not sure",
                                   "maybe", "is it confirmed?", "don't come", "nope, wrong day", "ok not tomorrow", "yes but I don't have cash"])
@pytest.mark.parametrize("first", ["tomorrow evening", "I don't want this order"])
def test_only_a_clear_yes_writes_to_the_tms(env, first, reply):
    talk(env, [first, reply])
    assert env[1].writes == []


@pytest.mark.parametrize("reply", ["YES!!!", "👍", "👍🏽", "k", "ok sure thanks", "yes no problem", "haan ji", "theek hai bhai", "perfect", "जी हाँ", "சரி"])
def test_clear_yes_in_many_forms(env, reply):
    n, _, _ = talk(env, ["tomorrow evening", reply])
    assert booked(env[1], n) == [(SAT, "evening")]


@pytest.mark.parametrize("text", ["don't cancel my order, I want it", "cancel mat karo, bhej do", "please don't return it. I was in a meeting",
                                  "I don't want to pay online", "I didn't refuse, I want it"])
def test_keeping_the_order_is_never_a_return(env, text):
    _, conv, _ = talk(env, [text, "yes"], reason="CUSTOMER_REFUSED")
    assert env[1].writes == [] and conv["status"] == "open"


@pytest.mark.parametrize("text,why", [
    ("HELP", "asked_for_person"), ("talk to a human", "asked_for_person"), ("मुझे किसी से बात करनी है", "asked_for_person"),
    ("call me at 5", "asked_for_person"), ("I already received it", "already_received"), ("parcel mil gaya hai", "already_received"),
    ("I already paid online", "already_paid"), ("wrong number", "wrong_person"), ("the product is damaged, I want replacement", "wrong_item"),
])
def test_things_only_a_person_can_solve(env, text, why):
    _, conv, out = talk(env, [text])
    assert (conv["status"], conv["close_reason"]) == ("needs_ops", why)
    assert out[1] and env[1].writes == []


def test_help_works_after_the_bot_told_them_to_use_it(env):
    _, conv, _ = talk(env, ["you people are useless", "HELP"])
    assert conv["status"] == "needs_ops"


@pytest.mark.parametrize("text", ["actually make it morning", "cancel it", "HELP"])
def test_change_of_mind_after_booking_reaches_the_desk(env, text):
    n, conv, out = talk(env, ["tomorrow evening", "yes", text])
    assert conv["status"] == "needs_ops" and "Sat 26 Dec" in out[3][0]
    assert booked(env[1], n) == [(SAT, "evening")]


def test_courier_note_reaches_the_tms(env):
    n, _, _ = talk(env, ["please leave it with the security guard", "tomorrow evening", "yes but call me first"])
    note = env[1].writes_for(n["awb"], "reattempt")[0][2]["note"]
    assert "security guard" in note and "call before arriving" in note


def test_pincode_without_a_comma_and_repeated_city(env):
    n, _, _ = talk(env, ["Flat 4B, Rose Apartments, Bandra West, Mumbai 400050", "near KFC", "yes"], reason="ADDRESS_ISSUE")
    a = env[1].writes_for(n["awb"], "address")[0][2]
    assert (a["line1"], a["landmark"], a["pincode"]) == ("Flat 4B, Rose Apartments, Bandra West", "KFC", "400050")


def test_numbers_and_days_inside_an_address_are_not_a_slot(env):
    n, _, _ = talk(env, ["Plot 28, 5th cross, near Monday market, 400703", "yes"], reason="ADDRESS_ISSUE")
    assert [w[1] for w in env[1].writes] == ["address"]


def test_going_in_circles_ends_with_a_person(env):
    _, conv, _ = talk(env, ["hmm", "what?", "??", "asdf"])
    assert (conv["status"], conv["close_reason"]) == ("needs_ops", "stuck")


def test_brand_called_bewakoof_is_not_abuse():
    assert not nlu.parse("where is my Bewakoof order?").abuse
    assert nlu.parse("tum bewakoof ho").abuse


def test_scam_question_gets_a_straight_answer(env):
    _, conv, out = talk(env, ["is this a scam? who are you"])
    assert "OTP" in out[1][0] and conv["status"] == "open"
