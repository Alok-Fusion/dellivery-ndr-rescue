"""A slot that is already over today must never be offered, confirmed or booked."""
import asyncio
from datetime import datetime

import pytest

from app import config, i18n
from app.agent import WriteFailed
from tests.conftest import ndr
from tests.test_agent import chat


def at(tms, day, hour, minute=0):
    now = datetime(2026, 12, day, hour, minute, tzinfo=config.IST)
    config.set_clock(now)
    tms.today = now.date()


def booked(tms, n):
    return [(w[2]["date"], w[2]["slot"]) for w in tms.writes_for(n["awb"], "reattempt")]


def test_reported_chat_at_9pm(env):
    agent, tms = env
    at(tms, 25, 21, 4)
    n = ndr(70)
    cid, out = chat(agent, tms, n, ["afternoon", "today", "yes"])
    assert "Sat 26 Dec to Mon 28 Dec" in out[0][0] and "today to" not in out[0][0]
    assert "Sat 26 Dec" in out[1][0] and "too late" in out[2][0]
    assert booked(tms, n) == []
    asyncio.run(agent.on_customer(cid, "tomorrow"))
    asyncio.run(agent.on_customer(cid, "yes"))
    assert booked(tms, n) == [("2026-12-26", "afternoon")]     # the slot they asked for is remembered


@pytest.mark.parametrize("turns,expected", [
    (["today afternoon", "yes", "yes"], ("2026-12-25", "evening")),       # takes the one slot left
    (["today afternoon", "tomorrow", "yes"], ("2026-12-26", "afternoon")),
    (["today", "evening", "yes"], ("2026-12-25", "evening")),
    (["today evening", "yes"], ("2026-12-25", "evening")),
    (["Friday morning", "monday", "yes"], ("2026-12-28", "morning")),
])
def test_later_slot_today_still_works_at_5pm(env, turns, expected):
    agent, tms = env
    at(tms, 25, 17)
    n = ndr(71)
    chat(agent, tms, n, turns)
    assert booked(tms, n) == [expected]


@pytest.mark.parametrize("hour,minute,ok", [(11, 0, True), (11, 1, False)])
def test_slot_closes_an_hour_before_it_ends(env, hour, minute, ok):
    agent, tms = env
    at(tms, 25, hour, minute)
    n = ndr(72)
    chat(agent, tms, n, ["today morning", "confirm"])
    assert bool(booked(tms, n)) is ok


@pytest.mark.parametrize("day,hour", [(25, 20), (26, 10)])
def test_slot_that_ends_before_the_customer_confirms(env, day, hour):
    agent, tms = env
    at(tms, 25, 18)
    n = ndr(73)
    cid, _ = chat(agent, tms, n, ["today evening"])
    at(tms, day, hour)
    r = asyncio.run(agent.on_customer(cid, "yes"))
    assert "too late" in r[0] and booked(tms, n) == []


def test_saturday_night_skips_sunday(env):
    agent, tms = env
    at(tms, 26, 21)
    _, out = chat(agent, tms, ndr(74), [])
    assert "Mon 28 Dec to Tue 29 Dec" in out[0][0]


def test_desk_cannot_book_a_past_slot(env):
    agent, tms = env
    at(tms, 25, 21)
    n = ndr(75)
    cid, _ = chat(agent, tms, n, [])
    with pytest.raises(WriteFailed, match="SLOT_PASSED"):
        asyncio.run(agent.ops_action(cid, "reattempt", {"date": "2026-12-25", "slot": "evening"}, "desk"))
    assert booked(tms, n) == []


@pytest.mark.parametrize("lang,today", [("hi", "आज शाम"), ("ta", "இன்று மாலை")])
def test_other_languages_at_night(env, lang, today):
    agent, tms = env
    at(tms, 25, 21)
    n = ndr(76, lang=lang)
    _, out = chat(agent, tms, n, [today])
    assert out[1][0] == i18n.t("day_over", lang, from_day="Sat 26 Dec", max_day="Mon 28 Dec")
    assert booked(tms, n) == []
