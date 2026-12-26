"""In-process stand-in for the Dellivery TMS: tests, the offline eval harness, and practice parcels while the sandbox is down.

Mirrors the sandbox as probed on 21 Dec 2026: pagination with next_page, Bearer auth,
Idempotency-Key dedupe on writes, BAD_DATE / NOT_SERVICEABLE / OPTED_OUT errors.
Knobs inject the failures the brief warns about: random 500s *before* a write,
and lost responses *after* a write succeeded.
"""
from __future__ import annotations

import json
import random
import re
import secrets
from datetime import date, timedelta

import httpx

from . import config


class FakeTms:
    def __init__(self, ndrs: list[dict] | None = None, today: date | None = None,
                 fail_rate: float = 0.0, lose_rate: float = 0.0, seed: int = 7,
                 unserviceable: set[str] | None = None):
        self.today = today or date.today()
        self.rng = random.Random(seed)
        self.fail_rate, self.lose_rate = fail_rate, lose_rate
        self.unserviceable = unserviceable or {"999999"}
        self.ndrs: dict[str, dict] = {}
        self.ships: dict[str, dict] = {}
        self.idem: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []
        self.writes: list[tuple[str, str, dict]] = []   # writes that actually changed state
        for n in ndrs or []:
            self.add(n)

    def add(self, ndr: dict) -> None:
        ndr = {**ndr, "status": "open"}
        self.ndrs[ndr["awb"]] = ndr
        self.ships[ndr["awb"]] = {"awb": ndr["awb"], "brand": ndr.get("brand"), "status": "NDR",
                                  "payment_mode": ndr.get("payment_mode", "COD"), "cod_amount": ndr.get("cod_amount"),
                                  "address": dict(ndr.get("address") or {}), "next_attempt": None,
                                  "opted_out": False, "payment_link": None,
                                  "timeline": [{"event": "DELIVERY_FAILED", "detail": ndr.get("reason_code")}]}

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def _json(self, status: int, body: dict) -> httpx.Response:
        return httpx.Response(status, json=body)

    def _err(self, status: int, code: str, msg: str = "") -> httpx.Response:
        return self._json(status, {"error": {"code": code, "message": msg or code}})

    def handle(self, req: httpx.Request) -> httpx.Response:
        path, method = req.url.path, req.method
        self.calls.append((method, path))
        if not req.headers.get("authorization", "").startswith("Bearer "):
            return self._err(401, "UNAUTHORIZED")
        is_write = method == "POST"
        if self.rng.random() < self.fail_rate:
            return self._err(500, "INTERNAL", "Upstream timeout")
        key = req.headers.get("idempotency-key")
        if is_write and key and key in self.idem:
            return self._json(200, self.idem[key])
        resp = self._route(method, path, req)
        if is_write and key and resp.status_code == 200:
            self.idem[key] = json.loads(resp.content)
        if is_write and resp.status_code == 200 and self.rng.random() < self.lose_rate:
            raise httpx.ReadTimeout("response lost after successful write", request=req)
        return resp

    def _route(self, method: str, path: str, req: httpx.Request) -> httpx.Response:
        q = req.url.params
        if method == "GET" and path == "/v1/ndr":
            items = list(self.ndrs.values())
            if q.get("awb"):
                items = [n for n in items if n["awb"] == q["awb"]]
            else:
                items = [n for n in items if n["status"] == q.get("status", "open")]
            page, per = int(q.get("page", 1)), int(q.get("per_page", 50))
            chunk = items[(page - 1) * per: page * per]
            nxt = page + 1 if page * per < len(items) else None
            return self._json(200, {"data": chunk, "page": page, "per_page": per, "total": len(items), "next_page": nxt})
        m = re.fullmatch(r"/v1/pincodes/(\w+)", path)
        if m:
            pin = m.group(1)
            valid = bool(re.fullmatch(r"[1-9]\d{5}", pin))
            return self._json(200, {"pincode": pin, "valid": valid, "serviceable": valid and pin not in self.unserviceable})
        m = re.fullmatch(r"/v1/shipments/(\w+)(?:/([\w-]+))?", path)
        if not m or m.group(1) not in self.ships:
            return self._err(404, "NOT_FOUND")
        awb, action = m.group(1), m.group(2)
        s = self.ships[awb]
        if method == "GET" and not action:
            return self._json(200, s)
        body = json.loads(req.content or b"{}")
        if action != "opt-out" and s["opted_out"]:
            return self._err(409, "OPTED_OUT", "Customer opted out of messages")
        if action == "reattempt":
            d = date.fromisoformat(body["date"])
            if not (self.today <= d <= self.today + timedelta(days=3)) or d.weekday() == 6:
                return self._err(400, "BAD_DATE", "bad date")
            if body.get("slot") not in ("morning", "afternoon", "evening"):
                return self._err(400, "BAD_SLOT")
            s["status"], s["next_attempt"] = "REATTEMPT_SCHEDULED", {"date": body["date"], "slot": body["slot"]}
        elif action == "address":
            pin = body.get("pincode", "")
            if not re.fullmatch(r"[1-9]\d{5}", pin) or pin in self.unserviceable:
                return self._err(422, "NOT_SERVICEABLE", "We do not deliver to this pincode")
            s["address"] = {k: body.get(k) for k in ("line1", "landmark", "city", "pincode")}
        elif action == "payment-mode":
            s["payment_mode"], s["payment_link"] = "PREPAID_PENDING", f"https://pay.dellivery.example/{awb}"
        elif action == "rto":
            s["status"] = "RTO_CONFIRMED"
        elif action == "opt-out":
            s["opted_out"] = True
        else:
            return self._err(404, "NOT_FOUND")
        self.writes.append((awb, action, body))
        s["timeline"].append({"event": action.upper(), "detail": body})
        return self._json(200, {k: s[k] for k in ("awb", "status", "next_attempt", "address", "payment_mode",
                                                  "payment_link", "opted_out")})

    def writes_for(self, awb: str, action: str | None = None) -> list:
        return [w for w in self.writes if w[0] == awb and (action is None or w[1] == action)]


# New for each process, so nobody can reach the practice parcels by sending a known key to the API.
PRACTICE_KEY = "practice-" + secrets.token_hex(16)


class PracticeTms(FakeTms):
    """Practice parcels for the demo button when the sandbox can't create one. Kept in memory, marked as practice."""
    KEEP = 300

    def handle(self, req: httpx.Request) -> httpx.Response:
        self.today = config.now_ist().date()
        self.calls.clear()
        return super().handle(req)

    def new_parcel(self, reason_code: str, language: str, customer_name: str) -> dict:
        while len(self.ndrs) >= self.KEEP:
            old = next(iter(self.ndrs))
            del self.ndrs[old], self.ships[old]
        awb = f"DLVSPRACTICE{secrets.randbelow(10**8):08d}"
        ndr = {"ndr_id": "NDR" + awb, "awb": awb, "brand": "Plum", "reason_code": reason_code, "courier_remark": "Practice parcel, not in the TMS sandbox",
               "attempt_no": 1, "attempted_at": config.now_ist().isoformat(), "payment_mode": "COD", "cod_amount": 499,
               "customer": {"name": customer_name, "phone": "9000000000", "preferred_language": language},
               "address": {"line1": "108, Civil Lines", "landmark": "", "city": "Mumbai", "pincode": "400013"},
               "items": [{"sku": "PRACTICE", "name": "Face wash", "qty": 1}]}
        self.add(ndr)
        return ndr


practice = PracticeTms()
