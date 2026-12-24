"""Client for the Dellivery TMS sandbox.

- Rate limiting: a sliding window per API key (30 requests / 60 s by default),
  shared by every caller in this process, so we wait instead of earning 429s.
- Retries: 5xx, timeouts, network errors and 429 are retried with exponential
  backoff plus jitter; 429 honours Retry-After. 4xx business errors are not retried.
- Pagination: iter_ndr() walks next_page until it is null.
- Idempotent writes: every write carries an Idempotency-Key that the *caller*
  derives deterministically (see agent.idem_key), so a retry after a lost
  response is deduplicated by the TMS instead of double-booking a courier.
"""
from __future__ import annotations

import asyncio
import logging
import random
import time
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, AsyncIterator

import httpx

from . import config

log = logging.getLogger("tms")


class TmsError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code, self.message = status, code, message

    @property
    def retryable(self) -> bool:
        return self.status >= 500 or self.status in (0, 408, 429)


_background: ContextVar[bool] = ContextVar("tms_background", default=False)


@contextmanager
def background_calls():
    """TMS calls made inside this block leave part of the rate limit free for customer replies."""
    token = _background.set(True)
    try:
        yield
    finally:
        _background.reset(token)


class RateLimiter:
    """Sliding-window limiter: at most `rate` acquisitions per `per` seconds.

    Background callers stop at two thirds of the rate, so a customer's
    confirmation never queues behind a bulk check of the TMS.
    """

    def __init__(self, rate: int, per: float = 60.0):
        self.rate, self.per = rate, per
        self.calls: deque[float] = deque()

    async def acquire(self) -> None:
        limit = max(1, self.rate - self.rate // 3) if _background.get() else self.rate
        # No lock: there is no await between the check and the append, and a
        # waiting background call must not block a customer's call.
        while True:
            now = time.monotonic()
            while self.calls and now - self.calls[0] >= self.per:
                self.calls.popleft()
            if len(self.calls) < limit:
                self.calls.append(now)
                return
            # wait until enough calls have left the window to get under the limit
            await asyncio.sleep(self.per - (now - self.calls[len(self.calls) - limit]) + 0.01)


_limiters: dict[str, RateLimiter] = {}


def limiter_for(key: str) -> RateLimiter:
    if key not in _limiters:
        _limiters[key] = RateLimiter(config.TMS_RATE_PER_MIN)
    return _limiters[key]


@dataclass
class CallStats:
    requests: int = 0
    retries: int = 0


class TmsClient:
    def __init__(self, api_key: str, base_url: str | None = None,
                 transport: httpx.AsyncBaseTransport | None = None,
                 max_attempts: int | None = None, base_delay: float = 0.5,
                 max_delay: float = 8.0, sleep=asyncio.sleep):
        self.api_key = api_key
        self.base_url = (base_url or config.TMS_BASE_URL).rstrip("/")
        self.max_attempts = max_attempts or config.TMS_MAX_ATTEMPTS
        self.base_delay, self.max_delay = base_delay, max_delay
        self.sleep = sleep
        self.stats = CallStats()
        self.http = httpx.AsyncClient(base_url=self.base_url, transport=transport, timeout=15.0,
                                      headers={"Authorization": f"Bearer {api_key}"})
        self.limiter = limiter_for(api_key)

    async def aclose(self) -> None:
        await self.http.aclose()

    # ---- core request loop -------------------------------------------------
    async def request(self, method: str, path: str, *, json: Any = None,
                      params: dict | None = None, idempotency_key: str | None = None) -> dict:
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        last: TmsError | None = None
        for attempt in range(1, self.max_attempts + 1):
            await self.limiter.acquire()
            self.stats.requests += 1
            retry_after = None
            try:
                r = await self.http.request(method, path, json=json, params=params, headers=headers)
                if r.status_code < 400:
                    return r.json()
                body = _safe_json(r)
                err = body.get("error", {}) if isinstance(body, dict) else {}
                last = TmsError(r.status_code, err.get("code", "HTTP"), err.get("message", r.text[:200]))
                if r.status_code == 429:
                    retry_after = _float(r.headers.get("Retry-After"))
            except (httpx.TimeoutException, httpx.TransportError) as e:
                # A lost response: the write may have succeeded. Retrying with the
                # same Idempotency-Key is safe; the TMS returns the original result.
                last = TmsError(0, "NETWORK", type(e).__name__)
            if not last.retryable or attempt == self.max_attempts:
                break
            delay = retry_after if retry_after is not None else min(
                self.max_delay, self.base_delay * 2 ** (attempt - 1)) * (0.5 + random.random())
            self.stats.retries += 1
            log.warning("TMS %s %s failed (%s), retry %d in %.1fs", method, path, last.code, attempt, delay)
            await self.sleep(delay)
        raise last  # type: ignore[misc]

    # ---- reads ---------------------------------------------------------------
    async def list_ndr(self, status: str = "open", page: int = 1, per_page: int = 50) -> dict:
        return await self.request("GET", "/v1/ndr", params={"status": status, "page": page, "per_page": per_page})

    async def iter_ndr(self, status: str = "open", per_page: int = 50, max_pages: int | None = None) -> AsyncIterator[dict]:
        page, seen = 1, 0
        while page is not None and (max_pages is None or seen < max_pages):
            body = await self.list_ndr(status, page, per_page)
            seen += 1
            for item in body.get("data", []):
                yield item
            page = body.get("next_page")

    async def get_ndr(self, awb: str) -> dict | None:
        body = await self.request("GET", "/v1/ndr", params={"awb": awb})
        data = body.get("data") or []
        return data[0] if data else None

    async def get_shipment(self, awb: str) -> dict:
        return await self.request("GET", f"/v1/shipments/{awb}")

    async def pincode(self, pincode: str) -> dict:
        return await self.request("GET", f"/v1/pincodes/{pincode}")

    # ---- writes (always idempotent) ------------------------------------------
    async def reattempt(self, awb: str, date: str, slot: str, note: str, key: str) -> dict:
        return await self.request("POST", f"/v1/shipments/{awb}/reattempt",
                                  json={"date": date, "slot": slot, "note": note}, idempotency_key=key)

    async def update_address(self, awb: str, line1: str, landmark: str, city: str, pincode: str, key: str) -> dict:
        return await self.request("POST", f"/v1/shipments/{awb}/address", idempotency_key=key,
                                  json={"line1": line1, "landmark": landmark, "city": city, "pincode": pincode})

    async def payment_mode(self, awb: str, key: str, mode: str = "prepaid") -> dict:
        return await self.request("POST", f"/v1/shipments/{awb}/payment-mode", json={"mode": mode}, idempotency_key=key)

    async def rto(self, awb: str, reason: str, key: str) -> dict:
        return await self.request("POST", f"/v1/shipments/{awb}/rto", json={"reason": reason}, idempotency_key=key)

    async def opt_out(self, awb: str, key: str) -> dict:
        return await self.request("POST", f"/v1/shipments/{awb}/opt-out", json={}, idempotency_key=key)

    async def create_sandbox_ndr(self, reason_code: str, language: str, customer_name: str) -> dict:
        return await self.request("POST", "/v1/sandbox/ndr", json={
            "reason_code": reason_code, "language": language, "customer_name": customer_name})


def _safe_json(r: httpx.Response) -> Any:
    try:
        return r.json()
    except ValueError:
        return {}


def _float(v: str | None) -> float | None:
    try:
        return float(v) if v else None
    except ValueError:
        return None
