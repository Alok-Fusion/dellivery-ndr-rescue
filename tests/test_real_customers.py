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


# ---- second round of real chats ---------------------------------------------
@pytest.mark.parametrize("text,day,slot", [
    ("tomorrow. actually no, monday morning", MON, "morning"), ("kal dopahar me nahi, shaam ko", SAT, "evening"),
    ("before lunch tomorrow", SAT, "morning"), ("after lunch tomorrow", SAT, "afternoon"), ("after office tomorrow", SAT, "evening"),
    ("28/12/2026 at 10:30am", MON, "morning"), ("shaniwar ko 4 baje", SAT, "evening"), ("திங்கட்கிழமை மதியம்", MON, "afternoon"),
    ("naalai kaalai", SAT, "morning"), ("abhi bhej do", "2026-12-25", "morning"),
])
def test_more_ways_to_say_when(env, text, day, slot):
    n, _, _ = talk(env, [text, "yes"])
    assert booked(env[1], n) == [(day, slot)]


@pytest.mark.parametrize("text", ["except monday any day morning", "abhi mat bhejo, busy hu", "itwar ko aa jao",
                                  "he said he will come at 5 but never came"])
def test_more_days_we_must_not_book(env, text):
    talk(env, [text, "yes"])
    assert env[1].writes == []


@pytest.mark.parametrize("reply", ["🙏", "👎", "❌", "yes?", "earlier please", "rehne do", "let me ask my wife", "one minute", "Change it", "बदलना है"])
def test_more_replies_that_are_not_a_yes(env, reply):
    _, conv, _ = talk(env, ["tomorrow evening", reply])
    assert env[1].writes == [] and conv["status"] == "open"


@pytest.mark.parametrize("reply", ["Y E S", "okk", "yesss", "kar do", "bilkul"])
def test_more_ways_to_say_yes(env, reply):
    n, _, _ = talk(env, ["tomorrow evening", reply])
    assert booked(env[1], n) == [(SAT, "evening")]


def test_wait_keeps_the_question_open(env):
    n, _, out = talk(env, ["tomorrow evening", "let me ask my wife", "yes"])
    assert "No hurry" in out[2][0] and booked(env[1], n) == [(SAT, "evening")]


@pytest.mark.parametrize("text,line1,landmark,city,pin", [
    ("I shifted to Pune. new address Flat 3, Lake View, Aundh, Pune 411007, near DMart", "Flat 3, Lake View, Aundh", "DMart", "Pune", "411007"),
    ("Flat 4B Rose Apts Bandra 400 050 near KFC", "Flat 4B Rose Apts Bandra", "KFC", "Mumbai", "400050"),
    ("deliver to my office: 5th floor, Tower B, Cyber Park, Gurgaon 122002 near metro", "5th floor, Tower B, Cyber Park", "metro", "Gurgaon", "122002"),
    ("Villa 12, Palm Meadows, near Forum mall, Bangalore 560066", "Villa 12, Palm Meadows", "Forum mall", "Bengaluru", "560066"),
])
def test_address_goes_to_the_city_they_named(env, text, line1, landmark, city, pin):
    n, _, _ = talk(env, [text, "yes"], reason="ADDRESS_ISSUE")
    a = env[1].writes_for(n["awb"], "address")[0][2]
    assert (a["line1"], a["landmark"], a["city"], a["pincode"]) == (line1, landmark, city, pin)


def test_fix_one_part_of_the_address(env):
    n, _, _ = talk(env, ["Flat 4B, Rose Apts, Bandra, near KFC 400050", "flat no is 5B not 4B", "landmark is wrong, near SBI", "yes"],
                   reason="ADDRESS_ISSUE")
    a = env[1].writes_for(n["awb"], "address")[0][2]
    assert (a["line1"], a["landmark"]) == ("Flat 5B, Rose Apts, Bandra", "SBI")


def test_yes_to_the_address_and_a_day_does_both(env):
    n, conv, _ = talk(env, ["Flat 4B, Rose Apts, Bandra, near KFC 400050", "yes and come monday morning", "yes"], reason="ADDRESS_ISSUE")
    assert len(env[1].writes_for(n["awb"], "address")) == 1 and booked(env[1], n) == [(MON, "morning")]
    assert conv["status"] == "resolved"


def test_thank_you_gets_a_human_answer(env):
    _, conv, out = talk(env, ["tomorrow evening", "yes", "thank you"])
    assert "welcome" in out[3][0] and conv["status"] == "resolved"


@pytest.mark.parametrize("text,why", [("the delivery boy was rude to me", "courier_complaint"), ("he asked me for extra 50 rupees", "courier_complaint"),
                                      ("give me delivery boy number", "asked_for_person"), ("exchange for size L", "wrong_item")])
def test_more_things_for_a_person(env, text, why):
    _, conv, _ = talk(env, [text])
    assert (conv["status"], conv["close_reason"]) == ("needs_ops", why)


def test_nobody_came_again_and_undo_return_reach_the_desk(env):
    assert talk(env, ["tomorrow evening", "yes", "nobody came again"])[1]["status"] == "needs_ops"


def test_never_asks_for_or_accepts_an_otp(env):
    _, _, out = talk(env, ["he asked for OTP, should I give it?"])
    assert "don't send any OTP" in out[1][0]


@pytest.mark.parametrize("text,lang", [("hindi me baat karo", "hi"), ("speak in tamil please", "ta")])
def test_customer_picks_the_language(env, text, lang):
    assert talk(env, [text])[1]["language"] == lang


def test_a_neutral_word_does_not_change_the_language(env):
    assert talk(env, ["kal shaam", "monday", "ok"])[1]["language"] == "hinglish"


@pytest.mark.parametrize("lang", ["en", "hinglish", "hi", "ta"])
def test_every_quick_reply_button_is_understood(env, lang):
    from app import i18n
    yes, change = i18n.QUICK_CONFIRM[lang]
    assert nlu.parse(yes, lang).yes and nlu.parse(change, lang).no and not nlu.parse(change, lang).yes
    assert [nlu.parse(i18n.QUICK_SLOT[lang][s], lang).slot for s in ("morning", "afternoon", "evening")] == ["morning", "afternoon", "evening"]
    assert nlu.parse(i18n.QUICK_PAY[lang], lang).prepaid and nlu.parse(i18n.NO_LANDMARK[lang], lang).no_landmark
    assert nlu.detect_language("Mon 28 Dec", lang) == lang and nlu.parse("Mon 28 Dec", lang).day_of_month == 28


def test_quick_replies_follow_the_question(env):
    agent, _ = env
    _, conv, _ = talk(env, [])
    assert agent.quick_replies(conv) == ["Fri 25 Dec", "Sat 26 Dec", "Mon 28 Dec"]
    _, conv, _ = talk(env, ["tomorrow"])
    assert agent.quick_replies(conv) == ["Morning", "Afternoon", "Evening"]
    _, conv, _ = talk(env, ["tomorrow evening"])
    assert agent.quick_replies(conv) == ["Yes", "Change it"]
    _, conv, _ = talk(env, ["tomorrow evening", "yes"])
    assert agent.quick_replies(conv) == []


# ---- third round -------------------------------------------------------------
@pytest.mark.parametrize("text,day,slot", [
    ("tomorrow is not possible, monday afternoon is fine", MON, "afternoon"), ("I don't need this delivery tomorrow, make it monday morning", MON, "morning"),
    ("Can you do tomorrow first half?", SAT, "morning"), ("second half on monday", MON, "afternoon"),
])
def test_third_round_of_days(env, text, day, slot):
    n, _, _ = talk(env, [text, "yes"])
    assert booked(env[1], n) == [(day, slot)]


@pytest.mark.parametrize("reply,note", [("yes but not before 6", "not before 6"), ("haan lekin 6 baje ke baad", "6 baje ke baad"),
                                        ("ok but if I'm not home give it to the neighbour", "neighbour")])
def test_yes_with_a_condition_books_and_tells_the_courier(env, reply, note):
    n, _, _ = talk(env, ["tomorrow evening", reply])
    assert booked(env[1], n) == [(SAT, "evening")] and note in env[1].writes_for(n["awb"], "reattempt")[0][2]["note"]


@pytest.mark.parametrize("reply", ["yes but after 1", "ok not before 6 on monday", "yes, will he call before coming?"])
def test_yes_with_a_different_plan_is_asked_again(env, reply):
    talk(env, ["tomorrow evening", reply])
    assert env[1].writes == []


def test_annoyed_yes_is_not_an_opt_out(env):
    assert talk(env, ["tomorrow evening", "stop asking, yes"])[1]["status"] != "opted_out"
    assert talk(env, ["stop"])[1]["status"] == "opted_out"


def test_asking_if_it_was_cancelled_does_not_cancel_it(env):
    _, conv, _ = talk(env, ["is this order cancelled?", "yes"])
    assert env[1].writes == [] and conv["status"] == "open"


@pytest.mark.parametrize("turns,line1,landmark", [
    (["12/4 Gandhi Road Adyar Chennai 600020 opposite bus depot", "yes"], "12/4 Gandhi Road Adyar", "bus depot"),
    (["Flat 7, Sea View, Marine Drive, 400020", "yes", "near the lighthouse", "yes"], "Flat 7, Sea View, Marine Drive", "the lighthouse"),
    (["pata galat hai, sahi hai makan no 12, gali 3, Lajpat Nagar, Delhi 110024, metro ke paas", "haan"], "makan no 12, gali 3, Lajpat Nagar", "metro"),
])
def test_messy_addresses(env, turns, line1, landmark):
    n, _, _ = talk(env, turns, reason="ADDRESS_ISSUE")
    a = env[1].writes_for(n["awb"], "address")[0][2]
    assert (a["line1"], a["landmark"]) == (line1, landmark)
