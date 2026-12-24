import asyncio
import time

import httpx
import pytest

from app import config
from app.tms import RateLimiter, TmsClient, TmsError, background_calls
from tests.conftest import ndr, no_sleep
from tests.fake_tms import FakeTms


def client(handler, **kw):
    config.TMS_RATE_PER_MIN = 10**6
    return TmsClient("k-" + str(id(handler)), base_url="http://tms", transport=httpx.MockTransport(handler),
                     sleep=no_sleep, **kw)


def test_retries_5xx_then_succeeds():
    calls = []

    def h(req):
        calls.append(1)
        return httpx.Response(500, json={"error": {"code": "INTERNAL"}}) if len(calls) < 3 else httpx.Response(200, json={"ok": 1})
    assert asyncio.run(client(h).get_shipment("A")) == {"ok": 1}
    assert len(calls) == 3


def test_does_not_retry_4xx():
    calls = []

    def h(req):
        calls.append(1)
        return httpx.Response(400, json={"error": {"code": "BAD_DATE", "message": "x"}})
    with pytest.raises(TmsError) as e:
        asyncio.run(client(h).reattempt("A", "2026-12-22", "morning", "", "key"))
    assert e.value.code == "BAD_DATE" and len(calls) == 1


def test_429_honours_retry_after():
    waits, calls = [], []

    async def rec(s):
        waits.append(s)

    def h(req):
        calls.append(1)
        return httpx.Response(429, headers={"Retry-After": "7"}) if len(calls) == 1 else httpx.Response(200, json={})
    c = client(h)
    c.sleep = rec
    asyncio.run(c.get_shipment("A"))
    assert waits == [7.0]


def test_gives_up_after_max_attempts():
    def h(req):
        return httpx.Response(503)
    with pytest.raises(TmsError) as e:
        asyncio.run(client(h, max_attempts=4).get_shipment("A"))
    assert e.value.status == 503


def test_same_idempotency_key_on_every_retry():
    keys = []

    def h(req):
        keys.append(req.headers.get("idempotency-key"))
        if len(keys) < 3:
            raise httpx.ReadTimeout("lost", request=req)
        return httpx.Response(200, json={})
    asyncio.run(client(h).rto("A", "r", "fixed-key"))
    assert keys == ["fixed-key"] * 3


def test_pagination_walks_all_pages():
    tms = FakeTms([ndr(i) for i in range(1, 121)])
    c = TmsClient("pg", base_url="http://tms", transport=tms.transport, sleep=no_sleep)
    config.TMS_RATE_PER_MIN = 10**6

    async def go():
        return [n async for n in c.iter_ndr(per_page=50)]
    got = asyncio.run(go())
    assert len(got) == 120 and len({n["awb"] for n in got}) == 120
    assert sum(1 for m, p in tms.calls if p == "/v1/ndr") == 3


def test_rate_limiter_caps_requests_per_window():
    async def go():
        rl = RateLimiter(5, per=0.3)
        t0 = time.monotonic()
        for _ in range(10):
            await rl.acquire()
        return time.monotonic() - t0
    assert asyncio.run(go()) >= 0.3


def test_customer_calls_go_ahead_of_background_calls():
    async def go():
        rl = RateLimiter(6, per=0.6)

        async def bulk():
            with background_calls():
                for _ in range(8):
                    await rl.acquire()
        task = asyncio.create_task(bulk())
        await asyncio.sleep(0.05)
        assert len(rl.calls) == 4 and not task.done()   # two thirds of 6, then it waits
        t0 = time.monotonic()
        await rl.acquire()
        await rl.acquire()
        waited = time.monotonic() - t0
        assert len(rl.calls) == 6                       # the overall cap still holds
        await task
        return waited
    assert asyncio.run(go()) < 0.2
