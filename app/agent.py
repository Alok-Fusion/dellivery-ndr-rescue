"""NDR rescue conversation agent.

One conversation per NDR. A small state machine (collect -> confirm -> write-back)
drives every reply from templates in app/i18n.py; the TMS write happens only after
the customer confirms, and always through write_back(), which is idempotent.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from datetime import date, datetime, timedelta

from . import brands, config, db, guard, i18n, llm, nlu
from .pii import phone_hash, show_phone
from .practice_tms import PRACTICE_KEY, practice
from .tms import TmsClient, TmsError

log = logging.getLogger("agent")

QUESTION_FOR_REASON = {
    "ADDRESS_ISSUE": "q_address", "COD_NOT_READY": "q_cod",
    "CUSTOMER_NOT_REACHABLE": "q_schedule", "FUTURE_DELIVERY_REQUESTED": "q_schedule",
    "CUSTOMER_REFUSED": "q_schedule",
}
ACTION_EVENT = {"reattempt": "REATTEMPT_SCHEDULED", "address_update": "ADDRESS_UPDATED",
                "prepaid": "SWITCHED_TO_PREPAID", "rto": "RTO_CONFIRMED", "opt_out": "OPTED_OUT"}
RESCUE_OUTCOMES = {"reattempt", "address_update", "prepaid"}


def idem_key(ndr_id: str, action: str, version: int = 0) -> str:
    """One key per (NDR, action): a retried or replayed write can never book twice.

    Only a deliberate change by the ops desk raises the version (see write_back).
    """
    suffix = f":v{version}" if version else ""
    return "ndr-" + hashlib.sha256(f"{ndr_id}:{action}{suffix}".encode()).hexdigest()[:32]


def _same(a: dict, b: dict) -> bool:
    """Same outcome for the courier? Notes and reasons don't count."""
    return all((a.get(k) or "") == (b.get(k) or "") for k in ("date", "slot", "line1", "landmark", "city", "pincode"))


class WriteFailed(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class Agent:
    def __init__(self, transport=None, sleep=asyncio.sleep, base_delay: float = 0.5):
        self._clients: dict[str, TmsClient] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._transport, self._sleep, self._base_delay = transport, sleep, base_delay

    def tms(self, key: str) -> TmsClient:
        if key not in self._clients:
            self._clients[key] = TmsClient(key, transport=practice.transport if key == PRACTICE_KEY else self._transport, sleep=self._sleep,
                                           base_delay=self._base_delay)
        return self._clients[key]

    def lock(self, cid: str) -> asyncio.Lock:
        return self._locks.setdefault(cid, asyncio.Lock())

    # ------------------------------------------------------------------ start
    async def start_for_awb(self, awb: str, tms_key: str, source: str = "eval") -> tuple[dict, list[str]]:
        ndr = await self.tms(tms_key).get_ndr(awb)
        if not ndr:
            raise LookupError(f"No NDR for AWB {awb}")
        return await self.start(ndr, tms_key, source)

    async def start(self, ndr: dict, tms_key: str, source: str) -> tuple[dict, list[str]]:
        existing = db.find_open_by_ndr(ndr["ndr_id"])
        if existing and existing["tms_key"] == tms_key:
            return existing, [m["text"] for m in db.messages(existing["id"]) if m["sender"] == "agent"]
        cust = ndr.get("customer") or {}
        # STOP covers all parcels of one phone within one TMS account. The sandbox gives every test
        # customer the same phone, so there each parcel (AWB "DLVS...") is its own customer.
        ph = phone_hash(cust.get("phone", ""), tms_key + (ndr["awb"] if ndr["awb"].startswith("DLVS") else ""))
        lang = brands.pick_language(ndr.get("brand"), cust.get("preferred_language") or "en")
        conv = db.create_conversation(
            awb=ndr["awb"], ndr_id=ndr["ndr_id"], tms_key=tms_key, brand=ndr.get("brand"),
            reason_code=ndr.get("reason_code"), language=lang, city=(ndr.get("address") or {}).get("city"),
            customer_name=cust.get("name"), phone_hash=ph, phone_masked=show_phone(cust.get("phone", "")),
            ndr_json=json.dumps(ndr, ensure_ascii=False), state="collect", status="open", pending_json="{}",
            source=source)
        db.add_event(conv["awb"], conv["id"], "NDR_RECEIVED",
                     {"reason": ndr.get("reason_code"), "remark": ndr.get("courier_remark"),
                      "attempt_no": ndr.get("attempt_no"), "attempted_at": ndr.get("attempted_at")})
        opted = db.is_opted_out(ph)
        if not opted:
            try:
                opted = bool((await self.tms(tms_key).get_shipment(ndr["awb"])).get("opted_out"))
            except TmsError:
                pass
        if opted:
            db.update_conversation(conv["id"], status="opted_out", outcome="opt_out", close_reason="previously_opted_out")
            db.add_event(conv["awb"], conv["id"], "SKIPPED_OPTED_OUT", "customer opted out earlier; not messaged")
            return db.get_conversation(conv["id"]), []
        text = i18n.t(f"open_{conv['reason_code']}" if f"open_{conv['reason_code']}" in i18n.T
                      else "open_CUSTOMER_NOT_REACHABLE", lang, **self._fmt(conv)) + " " + i18n.t("optout_footer", lang)
        self._say(conv, [text])
        db.update_conversation(conv["id"], first_contact_at=db.now())
        db.add_event(conv["awb"], conv["id"], "CUSTOMER_CONTACTED", {"channel": "chat", "language": lang})
        return db.get_conversation(conv["id"]), [text]

    # --------------------------------------------------------------- messages
    async def on_customer(self, cid: str, text: str) -> list[str]:
        async with self.lock(cid):
            conv = db.get_conversation(cid)
            if not conv:
                raise LookupError(cid)
            text, secret = guard.redact(guard.clean(text))
            db.add_message(cid, "customer", text)
            first = conv["last_customer_at"] is None
            db.update_conversation(cid, last_customer_at=db.now())
            if first:
                db.add_event(conv["awb"], cid, "CUSTOMER_REPLIED")
            return await self._handle(conv, text, secret)

    async def _handle(self, conv: dict, text: str, secret: bool = False) -> list[str]:
        status = conv["status"]
        if status == "opted_out" or db.is_opted_out(conv["phone_hash"]):
            return []                                   # never message an opted-out customer again
        p = nlu.parse(text, conv["language"])
        if secret:                                      # they typed a card number, CVV or OTP: warn, whatever else they said
            p.question, p.prepaid, p.pincode_only = "otp", False, None
        wants_lang = nlu.asked_language(text, conv["language"])
        p.lang = wants_lang or p.lang
        if p.lang != conv["language"] and not p.stop and len(text.strip()) > 3:
            conv["language"] = brands.pick_language(conv["brand"], p.lang)
            db.update_conversation(conv["id"], language=conv["language"])
        lang = conv["language"]
        if p.stop:
            return await self._opt_out(conv)
        if status == "human":
            return []                                   # an ops agent is replying
        if status == "closed":
            if p.help or p.issue:
                return self._handoff(conv, p.issue or "asked_for_person", self._handoff_text(conv, p.issue))
            if p.abuse or not (p.has_details or p.refuse or p.prepaid):
                return []
            db.update_conversation(conv["id"], status="open", outcome=None, close_reason=None, resolved_at=None)
            db.add_event(conv["awb"], conv["id"], "RESUMED_BY_CUSTOMER")     # they calmed down and want the parcel
        if status == "needs_ops":
            if conv["close_reason"] not in ("no_reply", "not_understood"):
                return []
            if conv["close_reason"] == "no_reply":
                db.update_conversation(conv["id"], status="open", close_reason=None)
                db.add_event(conv["awb"], conv["id"], "RESUMED_BY_CUSTOMER")
            # "not_understood" stays on the desk's list until someone reads it; the bot keeps helping meanwhile
        if p.issue == "safety":
            return self._handoff(conv, "safety", i18n.t("safety", lang))
        if status == "resolved" and (p.thanks or p.yes) and not p.has_details and not p.refuse:
            return self._say(conv, [i18n.t("welcome", lang, outcome=self._outcome_text(conv))])
        if status == "resolved" and p.discount:
            return self._say(conv, [i18n.t("ask_brand", lang, brand=conv["brand"], ops=self._ops(conv))])
        if status == "resolved" and p.question in ("eta", "otp") and not p.help:
            return self._say(conv, [i18n.t(p.question, lang, question=self._outcome_text(conv) + ".")])
        if status == "resolved" and (p.help or p.issue or p.question == "missed_visit" or p.want or p.refuse or p.not_day or p.new_address or p.has_details):
            # The bot writes each action once. A change after that is the desk's call, so don't leave a dead end.
            return self._handoff(conv, "change_after_booking",
                                 i18n.t("change_request", lang, outcome=self._outcome_text(conv)))
        if status == "resolved":
            return self._say(conv, [i18n.t("already_done", lang, outcome=self._outcome_text(conv),
                                           ops=self._ops(conv))])
        if p.abuse and not (p.has_details or p.issue or p.help):     # angry, but still telling us when to come: just help
            db.update_conversation(conv["id"], status="closed", outcome="closed_abuse", close_reason="abuse",
                                   resolved_at=db.now())
            db.add_event(conv["awb"], conv["id"], "CLOSED_POLITELY", "abusive message; no write-back")
            return self._say(conv, [i18n.t("abuse_close", lang, ops=self._ops(conv))])

        pending = json.loads(conv["pending_json"] or "{}")
        has_day = p.day_offset is not None or p.weekday is not None or p.day_of_month is not None
        if p.issue or (p.help and not has_day and not p.address):
            return self._handoff(conv, p.issue or "asked_for_person", self._handoff_text(conv, p.issue))
        if p.notes and not p.address and pending.get("action") != "address_update":
            pending["notes"] = sorted({*pending.get("notes", []), *p.notes})
            self._set(conv, conv["state"], pending)
        if wants_lang and not (p.has_details or p.refuse or p.prepaid or p.yes or p.no):
            return self._say(conv, [self._question(conv, pending)])
        if p.wait and not (p.has_details or p.refuse or p.yes):
            return self._say(conv, [i18n.t("no_hurry", lang)])
        if p.question == "missed_visit":
            db.add_event(conv["awb"], conv["id"], "CUSTOMER_COMPLAINT", "says the courier did not come")
        if conv["state"] == "confirm":
            if pending.get("action") == "address_update" and (p.yes or p.has_schedule) and not p.address and not p.not_day \
                    and (YES_START.match(text) and p.has_schedule or p.yes and pending.get("then")):
                # "yes, and come Monday morning": save the address, then sort out the day
                db.add_event(conv["awb"], conv["id"], "CUSTOMER_CONFIRMED", pending)
                said = await self._execute(conv, pending)
                conv = db.get_conversation(conv["id"])
                if conv["status"] != "resolved":
                    return said
                db.update_conversation(conv["id"], status="open", resolved_at=None)
                conv["status"] = "open"
                if not p.has_schedule:
                    then = pending["then"]
                    p.day_offset, p.slot = (date.fromisoformat(then["day"]) - config.now_ist().date()).days, then["slot"]
                return said + self._schedule(conv, p, {})
            fixed = _amend_address(pending, text) if pending.get("action") == "address_update" and not p.address else None
            if fixed:
                return self._propose(conv, fixed)
            if self._same_plan(p, pending, text):
                p = nlu.Parsed(lang=lang, yes=True)          # "yes, but after 6": already inside the slot, noted for the courier
            returning = pending.get("action") == "rto"
            if p.yes and not p.not_day and not (p.prepaid and pending.get("action") != "prepaid") and not p.has_details and not p.discount \
                    and (not p.refuse or returning) and not (p.want and returning):       # "yes cancel" confirms a return; "yes, don't cancel" does not
                if pending.get("action") == "reattempt" and not _bookable(pending["date"], pending["slot"]):
                    return self._schedule(conv, nlu.Parsed(lang=lang), pending)   # the slot ended while we waited
                db.add_event(conv["awb"], conv["id"], "CUSTOMER_CONFIRMED", pending)
                return await self._execute(conv, pending)
            if p.want and pending.get("action") == "rto" and not p.has_details:
                self._set(conv, "collect", {})
                return self._say(conv, [i18n.t("q_schedule", lang)])
            if (p.no or p.not_day) and not p.has_details:
                self._set(conv, "collect", {})
                return self._say(conv, [i18n.t("ask_change", lang)])
            if not (p.has_details or p.refuse or p.prepaid or p.discount or p.offtopic
                    or p.question or p.new_address or p.same_address):
                return self._flag_unread(conv, text) or self._say(conv, [self._confirm_text(conv, pending)])
            # new details: fall through and re-collect
        return await self._collect(conv, p, pending, text)

    @staticmethod
    def _same_plan(p: nlu.Parsed, pending: dict, text: str) -> bool:
        """A yes with extra words that change nothing about the slot being confirmed."""
        if pending.get("action") != "reattempt" or not (p.notes or p.yes or p.go) or p.not_day or p.refuse or p.prepaid or p.address or p.any_time or p.wait:
            return False
        d = nlu.resolve_date(config.now_ist().date(), p)
        return bool(YES_START.match(text) or p.yes or p.go) and "?" not in text and (d is None or d.isoformat() == pending["date"]) and p.slot in (None, pending["slot"])

    async def _collect(self, conv: dict, p: nlu.Parsed, pending: dict, text: str) -> list[str]:
        lang = conv["language"]
        if p.question == "otp" and not p.has_details:
            return self._say(conv, [i18n.t("otp", lang, question=self._question(conv, pending))])
        if p.discount:
            said = self._say(conv, [i18n.t("no_promise", lang, brand=conv["brand"])])
            return said + (self._schedule(conv, p, pending) if p.has_schedule else [])   # they also gave a slot
        if p.refuse and not p.has_schedule:
            return self._propose(conv, {"action": "rto"})
        if p.prepaid:
            return self._propose(conv, {"action": "prepaid"})
        if pending.get("action") == "reattempt" and "date" in pending and "slot" not in pending and not p.has_details:
            p.slot = nlu.bare_hour(text)                 # "Which slot?" - "11"
        awaiting = pending.get("await")
        addr_mode = pending.get("action") == "address_update"
        if p.address or (addr_mode and awaiting and not (p.map_link or p.no_pincode or p.question in ("otp", "identity"))) or (p.pincode_only and (addr_mode or conv["reason_code"] == "ADDRESS_ISSUE")):
            return await self._address(conv, p, pending, text)
        if (conv["reason_code"] == "ADDRESS_ISSUE" and not pending and not p.has_schedule and not p.question and len(text) < 160
                and (nlu.landmark_in(text) or re.search(r"\d", text) and nlu.PLACE_RE.search(text))
                and not re.search(r"\b(?:not|same|rest|instead|nahi|nahin)\b", text, re.I)):       # we asked for the address: "House 12, Gandhi Nagar"
            return await self._address(conv, p, {"action": "address_update", **({} if nlu.landmark_in(text) else {"await": "line1"})}, text)
        if p.new_address:
            self._set(conv, "collect", {"action": "address_update", "await": "line1"})
            return self._say(conv, [i18n.t("ask_address", lang)])
        if not p.has_schedule:
            if p.same_address:
                self._set(conv, "collect", {"notes": ["customer says the address is correct"]})
                return self._say(conv, [i18n.t("keep_address", lang, question=i18n.t("q_schedule", lang))])
            if p.map_link or p.no_pincode:
                self._set(conv, "collect", {**{k: v for k, v in pending.items() if addr_mode}, "action": "address_update",
                                            "await": awaiting or "line1"})
                return self._say(conv, [i18n.t("no_map" if p.map_link else "find_pincode", lang)])
            key = p.question or ("note_added" if p.notes else None)
            if key == "amount" and not self._fmt(conv)["cod"]:
                key = "status"
            if key:
                return self._say(conv, [i18n.t(key, lang, question=self._question(conv, pending), **self._fmt(conv))])
            if p.want or p.not_day:
                keep = {k: v for k, v in pending.items() if k in ("slot", "notes")}
                self._set(conv, "collect", keep)
                return self._say(conv, [i18n.t("q_schedule", lang)])
        if p.offtopic and not p.slot:
            return self._redirect(conv, "redirect")
        if p.has_schedule or pending.get("action") == "reattempt":
            return self._schedule(conv, p, pending)
        if p.no and conv["reason_code"] == "CUSTOMER_REFUSED":
            return self._propose(conv, {"action": "rto"})
        if p.yes:
            return self._say(conv, [i18n.t(QUESTION_FOR_REASON.get(conv["reason_code"], "q_schedule"), lang)])
        # rules found nothing: optional masked LLM classification
        guess = await llm.classify(text, conv["id"], self._known_pii(conv))
        if guess:
            intent = guess.get("intent")
            if intent == "reschedule" and (guess.get("day_offset") is not None or guess.get("slot")):
                p.day_offset, p.slot = guess.get("day_offset"), guess.get("slot")
                return self._schedule(conv, p, pending)
            if intent == "prepaid":
                return self._propose(conv, {"action": "prepaid"})
            if intent == "refuse":
                return self._propose(conv, {"action": "rto"})
            if intent == "discount":
                return self._say(conv, [i18n.t("no_promise", lang, brand=conv["brand"])])
            if intent == "address":
                return self._say(conv, [i18n.t("q_address", lang)])
        return self._flag_unread(conv, text) or self._redirect(conv)

    # ---------------------------------------------------------- re-attempt
    def _schedule(self, conv: dict, p: nlu.Parsed, pending: dict) -> list[str]:
        lang = conv["language"]
        today = config.now_ist().date()
        pend = {"action": "reattempt", **{k: v for k, v in pending.items() if k in ("date", "slot", "missed_slot", "notes")}}
        d = nlu.resolve_date(today, p)
        if d is not None:
            if not _valid_day(today, d):
                pend.pop("date", None)
                pend.update({"slot": p.slot} if p.slot else {})
                self._set(conv, "collect", pend)
                return self._say(conv, [i18n.t("bad_day", lang, **_range(lang))])
            pend["date"] = d.isoformat()
        missed = pend.pop("missed_slot", None)
        if p.any_time:                         # "anytime", "asap": offer the first slot that is still open
            left = _open_slots() if today.weekday() != 6 else []
            if pend.get("date", today.isoformat()) == today.isoformat() and left:
                pend.update(date=today.isoformat(), slot=left[0])
            elif "date" not in pend or pend["date"] == today.isoformat():
                pend.update(date=_first_day(today, []).isoformat(), slot="morning")
            else:
                pend["slot"] = "morning"
        elif p.slot:
            pend["slot"] = p.slot
        elif missed and d is not None and d != today:
            pend["slot"] = missed              # "afternoon" was over today; they moved the day, not the slot
        if "date" in pend and pend["date"] <= today.isoformat():
            left = _open_slots()
            if pend["date"] < today.isoformat() or not left:
                pend.pop("date")
                self._set(conv, "collect", pend)
                return self._say(conv, [i18n.t("day_over", lang, **_range(lang))])
            if p.yes and "slot" not in pend and len(left) == 1:
                pend["slot"] = left[0]         # "yes" to the only slot we offered
            if "slot" not in pend or pend["slot"] not in left:
                late = pend.pop("slot", None)
                if late:
                    pend["missed_slot"] = late
                elif len(left) == 3:
                    self._set(conv, "collect", pend)
                    return self._say(conv, [i18n.t("ask_slot", lang, date=_fmt_date(today))])
                self._set(conv, "collect", pend)
                names = i18n.slot_names(left, lang)
                if late:
                    return self._say(conv, [i18n.t("slot_passed", lang, slot=i18n.slot_name(late, lang), slots=names,
                                                   max_day=_fmt_date(_max_day(today)))])
                return self._say(conv, [i18n.t("ask_slot_today", lang, slots=names)])
        if "date" not in pend:
            self._set(conv, "collect", pend)
            if "slot" in pend:
                return self._say(conv, [i18n.t("ask_day", lang, slot=i18n.slot_name(pend["slot"], lang),
                                               **_range(lang, pend["slot"]))])
            return self._say(conv, [i18n.t("q_schedule", lang)])
        if "slot" not in pend:
            self._set(conv, "collect", pend)
            return self._say(conv, [i18n.t("ask_slot", lang, date=_fmt_date(date.fromisoformat(pend["date"])))])
        return self._propose(conv, pend)

    # ------------------------------------------------------------- address
    async def _address(self, conv: dict, p: nlu.Parsed, pending: dict, text: str) -> list[str]:
        lang = conv["language"]
        pend = {"action": "address_update", **{k: v for k, v in pending.items()
                                               if k in ("line1", "landmark", "pincode", "city", "rejected", "then")}}
        if pending.get("action") != "address_update":
            pend = {"action": "address_update"}
        awaiting = pending.get("await")
        pend.update({k: v for k, v in p.address.items() if v})
        if p.pincode_only:
            pend["pincode"] = p.pincode_only
        if awaiting == "landmark" and p.yes and not p.address:   # "yes" there is one; which?
            return self._say(conv, [i18n.t("ask_landmark", lang)])
        if awaiting == "landmark" and "landmark" not in p.address and not p.pincode_only:
            pend["landmark"] = "" if (p.no_landmark or p.no) else re.sub(
                r"^(landmark|near|लैंडमार्क)\s*[:\-]?\s*", "", text.strip(" ."), flags=re.I)
        if awaiting == "line1" and "line1" not in p.address and not p.pincode_only and not nlu.could_be_address(text):
            return self._ask_again(conv, i18n.t("ask_address", lang))
        if awaiting == "line1" and "line1" not in p.address and not p.pincode_only:
            pend["line1"] = text.strip(" .")
        if awaiting == "pincode" and not p.address and not p.pincode_only:
            if near := nlu.landmark_in(text):
                pend["landmark"] = near
        if p.has_schedule and "line1" in p.address and (day := nlu.resolve_date(config.now_ist().date(), p)):
            pend["then"] = {"day": day.isoformat(), "slot": p.slot}      # "...560038. Deliver tomorrow evening"
        if "line1" not in pend and conv["reason_code"] == "ADDRESS_ISSUE" and not awaiting:
            await self._keep_rest(conv, p, pend, text)
        if pend.get("line1") and conv["city"]:       # the city has its own field
            pend["line1"] = re.sub(rf",\s*{re.escape(conv['city'])}$", "", pend["line1"], flags=re.I)
        for part, limit in (("line1", 160), ("landmark", 80), ("city", 40)):
            if part in pend:
                pend[part] = guard.address_field(pend[part], limit)
        if not pend.get("line1"):
            pend.pop("line1", None)
        pend.pop("await", None)
        if "line1" not in pend:
            pend["await"] = "line1"
            self._set(conv, "collect", pend)
            return self._say(conv, [i18n.t("ask_address", lang)])
        if "pincode" not in pend:
            pend["await"] = "pincode"
            self._set(conv, "collect", pend)
            return self._say(conv, [i18n.t("ask_pincode", lang)])
        pin = pend["pincode"]
        verdict = await self._check_pincode(conv, pin)
        if verdict != "ok":
            pend.setdefault("rejected", []).append(pin)
            pend.pop("pincode")
            pend["await"] = "pincode"
            self._set(conv, "collect", pend)
            db.add_event(conv["awb"], conv["id"], "PINCODE_REJECTED", {"pincode": pin, "why": verdict})
            key = "unserviceable_pincode" if verdict == "unserviceable" else "bad_pincode"
            return self._say(conv, [i18n.t(key, lang, pin=pin)])
        if "landmark" not in pend:
            pend["await"] = "landmark"
            self._set(conv, "collect", pend)
            return self._say(conv, [i18n.t("ask_landmark", lang)])
        return self._propose(conv, pend)

    async def _keep_rest(self, conv: dict, p: nlu.Parsed, pend: dict, text: str) -> None:
        """Only the landmark or the pincode was sent: keep the rest of the address we have, and read it all back."""
        near = nlu.landmark_in(text)
        if not near and not p.pincode_only:
            return
        try:
            old = (await self.tms(conv["tms_key"]).get_shipment(conv["awb"])).get("address") or {}
        except TmsError:
            return                                       # no matter: we ask for the full address
        if old.get("line1"):
            pend["line1"] = old["line1"]
            if near:
                pend["landmark"] = near
                pend.setdefault("pincode", str(old.get("pincode") or ""))

    async def _check_pincode(self, conv: dict, pin: str) -> str:
        if not re.fullmatch(r"[1-9]\d{5}", pin):
            return "invalid"
        try:
            r = await self.tms(conv["tms_key"]).pincode(pin)
        except TmsError as e:
            if e.status == 404 or e.code in ("INVALID_PINCODE", "NOT_FOUND"):
                return "invalid"
            return "ok"        # TMS down: the address write itself re-validates
        if not r.get("valid", True):
            return "invalid"
        return "ok" if r.get("serviceable", True) else "unserviceable"

    # ------------------------------------------------- propose / confirm / execute
    def _propose(self, conv: dict, pend: dict) -> list[str]:
        if pend["action"] not in brands.get(conv["brand"])["allowed_actions"]:
            return self._handoff(conv, "action_not_allowed", i18n.t("action_not_allowed", conv["language"]))
        self._set(conv, "confirm", pend)
        db.add_event(conv["awb"], conv["id"], "OUTCOME_PROPOSED", pend)
        return self._say(conv, [self._confirm_text(conv, pend)])

    def _confirm_text(self, conv: dict, pend: dict) -> str:
        lang, a = conv["language"], pend.get("action")
        f = self._fmt(conv)
        if a == "reattempt":
            return i18n.t("confirm_reattempt", lang, date=_fmt_date(date.fromisoformat(pend["date"])),
                          slot=i18n.slot_name(pend["slot"], lang))
        if a == "address_update":
            return i18n.t("confirm_address", lang, line1=pend["line1"], landmark=pend.get("landmark") or "-",
                          city=pend.get("city") or conv["city"] or "", pin=pend["pincode"])
        if a == "prepaid":
            return i18n.t("confirm_prepaid", lang, cod=f["cod"])
        return i18n.t("confirm_rto", lang)

    async def _execute(self, conv: dict, pend: dict) -> list[str]:
        lang, a, awb = conv["language"], pend.get("action"), conv["awb"]
        f = self._fmt(conv)
        try:
            if a == "reattempt":
                await self.write_back(conv, "reattempt", {"date": pend["date"], "slot": pend["slot"],
                                                          "note": "; ".join(["NDR rescue: customer confirmed on chat",
                                                                             *pend.get("notes", [])])})
                done = i18n.t("done_reattempt", lang, date=_fmt_date(date.fromisoformat(pend["date"])),
                              slot=i18n.slot_name(pend["slot"], lang), cod=f["cod"])
            elif a == "address_update":
                await self.write_back(conv, "address_update", {
                    "line1": pend["line1"], "landmark": pend.get("landmark", ""),
                    "city": pend.get("city") or conv["city"] or "",
                    "pincode": pend["pincode"]})
                done = i18n.t("done_address", lang, line1=pend["line1"], city=pend.get("city") or conv["city"] or "",
                              pin=pend["pincode"])
            elif a == "prepaid":
                r = await self.write_back(conv, "prepaid", {"mode": "prepaid"})
                link = r.get("payment_link") or f"https://pay.dellivery.example/{awb}"
                done = i18n.t("done_prepaid", lang, cod=f["cod"], link=link)
            elif a == "rto":
                await self.write_back(conv, "rto", {"reason": "Customer declined on chat: " + conv["reason_code"]})
                done = i18n.t("done_rto", lang)
            else:
                return self._redirect(conv)
        except WriteFailed as e:
            if e.code == "NOT_SERVICEABLE" and a == "address_update":
                pin = pend.pop("pincode")
                pend.setdefault("rejected", []).append(pin)
                pend["await"] = "pincode"
                self._set(conv, "collect", pend)
                return self._say(conv, [i18n.t("unserviceable_pincode", lang, pin=pin)])
            if e.code == "BAD_DATE" and a == "reattempt":
                pend.pop("date", None)
                self._set(conv, "collect", pend)
                return self._say(conv, [i18n.t("bad_day", lang, **_range(lang))])
            if e.code == "OPTED_OUT":
                db.update_conversation(conv["id"], status="opted_out", outcome="opt_out")
                return []
            return self._handoff(conv, "write_failed:" + e.code, i18n.t("handoff", lang, awb=awb))
        db.update_conversation(conv["id"], state="done", status="resolved", outcome=a,
                               outcome_json=json.dumps(pend, ensure_ascii=False), resolved_at=db.now())
        db.add_event(awb, conv["id"], "RESOLVED", {"outcome": a})
        return self._say(conv, [done])

    async def write_back(self, conv: dict, action: str, payload: dict, desk: bool = False) -> dict:
        """Idempotent TMS write. Same NDR + action => same Idempotency-Key, every time.

        The bot writes each action once; asked for something different later, it raises
        ALREADY_WRITTEN and the desk takes over. The desk (desk=True) may replace an earlier
        write: a different payload gets a new key, a retry of the same payload keeps its key,
        and nothing is sent if the TMS already shows the wanted result.

        If every retry fails (e.g. the TMS keeps losing responses) we read the shipment
        back and treat the write as done when the TMS already shows it.
        """
        prev = db.outbox_latest(conv["id"], action)
        key = prev["idem_key"] if prev else idem_key(conv["ndr_id"], action)
        old = json.loads(prev["payload"] or "{}") if prev else {}
        replaced = None
        if prev and desk:
            try:
                ship = await self.tms(conv["tms_key"]).get_shipment(conv["awb"])
            except TmsError as e:
                raise WriteFailed("TMS_UNAVAILABLE") from e
            if _applied(action, payload, ship):
                return ship
            if prev["status"] == "done" or not _same(old, payload):
                key, prev = idem_key(conv["ndr_id"], action, prev["n"]), None
                na = ship.get("next_attempt") or {}
                replaced = {"reattempt": f"{na.get('date')} {na.get('slot')}" if na else None,
                            "address_update": (ship.get("address") or {}).get("line1")}.get(action)
        elif prev and prev["status"] == "done":
            if not _same(old, payload):
                raise WriteFailed("ALREADY_WRITTEN")
            return json.loads(prev["response"] or "{}")
        db.outbox_put(key, awb=conv["awb"], conv_id=conv["id"], action=action,
                      payload=json.dumps(payload, ensure_ascii=False), status="pending",
                      attempts=(prev["attempts"] if prev else 0) + 1)
        tms, awb = self.tms(conv["tms_key"]), conv["awb"]
        before = tms.stats.requests
        try:
            if action == "reattempt":
                resp = await tms.reattempt(awb, payload["date"], payload["slot"], payload.get("note", ""), key)
            elif action == "address_update":
                resp = await tms.update_address(awb, payload["line1"], payload["landmark"], payload["city"],
                                                payload["pincode"], key)
            elif action == "prepaid":
                resp = await tms.payment_mode(awb, key)
            elif action == "rto":
                resp = await tms.rto(awb, payload["reason"], key)
            elif action == "opt_out":
                resp = await tms.opt_out(awb, key)
            else:
                raise ValueError(action)
        except TmsError as e:
            resp = None
            if e.retryable:
                try:
                    ship = await tms.get_shipment(awb)
                    if _applied(action, payload, ship):
                        resp = ship
                        db.add_event(awb, conv["id"], "WRITE_RECONCILED", {"action": action})
                except TmsError:
                    pass
            if resp is None:
                db.outbox_put(key, status="failed", error=f"{e.status} {e.code}")
                db.add_event(awb, conv["id"], "TMS_WRITE_FAILED", {"action": action, "error": e.code})
                raise WriteFailed(e.code) from e
        if (desk or prev) and not _applied(action, payload, resp):      # an earlier try got through: the key returned that booking
            db.outbox_put(key, status="failed", error="NOT_APPLIED")
            db.add_event(awb, conv["id"], "TMS_WRITE_FAILED", {"action": action, "error": "NOT_APPLIED"})
            raise WriteFailed("NOT_APPLIED")
        db.outbox_put(key, status="done", response=json.dumps(resp, ensure_ascii=False))
        db.add_event(awb, conv["id"], "TMS_" + ACTION_EVENT[action],
                     {**payload, **({"replaced": replaced} if replaced else {}), "tms_calls": tms.stats.requests - before, "idempotency_key": key[:16] + "…"})
        return resp

    # ------------------------------------------------------------- safety exits
    async def _opt_out(self, conv: dict) -> list[str]:
        lang = conv["language"]
        db.add_optout(conv["phone_hash"], conv["awb"])
        if conv["phone_hash"]:                          # the same person may have other parcels in progress
            for other in db.q("SELECT id, awb FROM conversations WHERE phone_hash=? AND id<>? AND status IN ('open','human','needs_ops','closed')",
                              (conv["phone_hash"], conv["id"])):
                db.update_conversation(other["id"], status="opted_out", outcome="opt_out", close_reason="opted_out_elsewhere")
                db.add_event(other["awb"], other["id"], "SKIPPED_OPTED_OUT", "opted out on another order; not messaged again")
        db.update_conversation(conv["id"], status="opted_out", outcome="opt_out", close_reason="stop",
                               resolved_at=db.now())
        try:
            await self.write_back(conv, "opt_out", {})
        except WriteFailed:
            pass   # local opt-out list already blocks every future message; ops sees the failed write
        return self._say(conv, [i18n.t("optout_done", lang)], force=True)

    def _handoff(self, conv: dict, reason: str, text: str | None) -> list[str]:
        db.update_conversation(conv["id"], status="needs_ops", close_reason=reason)
        db.add_event(conv["awb"], conv["id"], "HANDED_TO_OPS", reason)
        return self._say(conv, [text]) if text else []

    def _handoff_text(self, conv: dict, issue: str | None) -> str:
        lang = conv["language"]
        if issue == "fraud_call":                       # warn first, then pass it on
            return i18n.t("otp", lang, question=i18n.t("handoff", lang, awb=conv["awb"]))
        return i18n.t(issue if issue in ("safety", "bereavement") else "handoff", lang, awb=conv["awb"])

    def _flag_unread(self, conv: dict, text: str) -> list[str]:
        """A real sentence the rules can't read could be anything, even an emergency, so a person reads it too."""
        if conv["close_reason"] == "not_understood" or not nlu.is_sentence(text):
            return []
        q = self._question(conv, json.loads(conv["pending_json"] or "{}"))
        return self._handoff(conv, "not_understood", i18n.t("unclear_flagged", conv["language"], brand=conv["brand"], awb=conv["awb"], question=q))

    def _ask_again(self, conv: dict, text: str) -> list[str]:
        """Repeat a question, but hand over instead of asking a fourth time."""
        said = [m["text"] for m in db.messages(conv["id"]) if m["sender"] == "agent"]
        if said[-3:] == [text] * 3:
            return self._handoff(conv, "stuck", i18n.t("handoff", conv["language"], awb=conv["awb"]))
        return self._say(conv, [text])

    def _redirect(self, conv: dict, key: str = "unclear") -> list[str]:
        lang = conv["language"]
        q = self._question(conv, json.loads(conv["pending_json"] or "{}"))
        text = i18n.t(key, lang, brand=conv["brand"], awb=conv["awb"], question=q)
        return self._ask_again(conv, text)             # going in circles: a person should take it

    def _question(self, conv: dict, pending: dict) -> str:
        """What we are waiting for the customer to answer."""
        if conv["state"] == "confirm" and pending.get("action"):
            return self._confirm_text(conv, pending)
        return i18n.t(QUESTION_FOR_REASON.get(conv["reason_code"], "q_schedule"), conv["language"])

    # -------------------------------------------------------- reminders / ops
    async def tick(self, force: bool = False) -> dict:
        """One reminder after REMINDER_AFTER_MIN of silence, then hand to ops after HANDOFF_AFTER_MIN."""
        now = config.now_ist()
        sent = handed = 0
        for conv in db.q("SELECT * FROM conversations WHERE status='open'"):
            msgs = db.messages(conv["id"])
            if not msgs or msgs[-1]["sender"] != "agent":
                continue
            idle = (now - datetime.fromisoformat(msgs[-1]["at"])).total_seconds() / 60
            if not conv["reminder_sent"] and (force or idle >= config.REMINDER_AFTER_MIN):
                lang = conv["language"]
                text = i18n.t("reminder", lang, question=i18n.t(QUESTION_FOR_REASON.get(conv["reason_code"], "q_schedule"), lang),
                              **self._fmt(conv))
                db.update_conversation(conv["id"], reminder_sent=1)
                db.add_event(conv["awb"], conv["id"], "REMINDER_SENT")
                self._say(conv, [text])
                sent += 1
            elif conv["reminder_sent"] and (force or idle >= config.HANDOFF_AFTER_MIN):
                self._handoff(conv, "no_reply", None)
                db.update_conversation(conv["id"], outcome="no_reply")
                handed += 1
        return {"reminders_sent": sent, "handed_to_ops": handed}

    def _may_contact(self, cid: str) -> dict:
        """STOP is final, for the desk as well as the bot."""
        conv = db.get_conversation(cid)
        if conv["status"] == "opted_out" or db.is_opted_out(conv["phone_hash"]):
            raise PermissionError("This customer sent STOP, so nobody can message them or change this order here.")
        return conv

    def takeover(self, cid: str, who: str) -> None:
        conv = self._may_contact(cid)
        db.update_conversation(cid, status="human", takeover_by=who)
        db.add_event(conv["awb"], cid, "HUMAN_TAKEOVER", who)

    def release(self, cid: str) -> None:
        conv = self._may_contact(cid)
        db.update_conversation(cid, status="open", takeover_by=None, close_reason=None)
        db.add_event(conv["awb"], cid, "RETURNED_TO_AGENT")

    def ops_message(self, cid: str, who: str, text: str) -> None:
        conv = self._may_contact(cid)
        db.add_message(cid, "ops", text)
        db.update_conversation(cid, last_agent_at=db.now())
        db.add_event(conv["awb"], cid, "OPS_MESSAGE", who)

    async def ops_action(self, cid: str, action: str, payload: dict, who: str) -> dict:
        async with self.lock(cid):
            conv = self._may_contact(cid)
            if action == "reattempt" and not _bookable(payload["date"], payload["slot"]):
                raise WriteFailed("SLOT_PASSED")
            resp = await self.write_back(conv, action, payload, desk=True)
            db.update_conversation(cid, status="resolved", outcome=action, resolved_at=db.now(),
                                   outcome_json=json.dumps({**payload, "by": who}, ensure_ascii=False))
            db.add_event(conv["awb"], cid, "RESOLVED", {"outcome": action, "by": who})
            return resp

    # ---------------------------------------------------------------- helpers
    def _say(self, conv: dict, texts: list[str], force: bool = False) -> list[str]:
        if not force and db.get_conversation(conv["id"])["status"] == "opted_out":
            return []
        for t in texts:
            db.add_message(conv["id"], "agent", t)
        db.update_conversation(conv["id"], last_agent_at=db.now())
        return texts

    def _set(self, conv: dict, state: str, pending: dict) -> None:
        conv["state"], conv["pending_json"] = state, json.dumps(pending, ensure_ascii=False)
        db.update_conversation(conv["id"], state=state, pending_json=conv["pending_json"])

    def _fmt(self, conv: dict) -> dict:
        ndr = json.loads(conv["ndr_json"] or "{}")
        items = ndr.get("items") or [{}]
        return {"name": (conv["customer_name"] or "").split(" ")[0] or "there", "brand": conv["brand"],
                "awb": conv["awb"], "item": items[0].get("name", "order"), "cod": ndr.get("cod_amount", ""),
                **_range(conv["language"])}

    def _ops(self, conv: dict) -> str:
        return brands.get(conv["brand"]).get("ops_contact") or config.OPS_CONTACT

    def _known_pii(self, conv: dict) -> list[str]:
        ndr = json.loads(conv["ndr_json"] or "{}")
        c, a = ndr.get("customer") or {}, ndr.get("address") or {}
        name = c.get("name") or ""
        return [name, *name.split(), c.get("phone", ""), a.get("line1", "")]

    def _outcome_text(self, conv: dict) -> str:
        o, lang = json.loads(conv["outcome_json"] or "{}"), conv["language"]
        if conv["outcome"] == "reattempt":
            return i18n.t("outcome_reattempt", lang, date=_fmt_date(date.fromisoformat(o["date"])),
                          slot=i18n.slot_name(o["slot"], lang))
        key = f"outcome_{conv['outcome']}"
        return i18n.t(key, lang) if key in i18n.T else conv["outcome"] or ""

    def quick_replies(self, conv: dict) -> list[str]:
        """Tap-to-answer choices for the question the bot has just asked."""
        if conv["status"] != "open":
            return []
        lang, pending = conv["language"], json.loads(conv["pending_json"] or "{}")
        if conv["state"] == "confirm":
            return i18n.QUICK_CONFIRM[lang]
        if pending.get("await") == "landmark":
            return [i18n.NO_LANDMARK[lang]]
        if pending.get("action") == "address_update" or (not pending and conv["reason_code"] == "ADDRESS_ISSUE"):
            return []
        today = config.now_ist().date()
        if pending.get("date"):
            slots = _open_slots() if pending["date"] == today.isoformat() else SLOT_END_HOUR
            return [i18n.QUICK_SLOT[lang][s] for s in slots]
        days = [today + timedelta(days=n) for n in range(4)]
        out = [_fmt_date(d) for d in days if d.weekday() != 6 and (d > today or _open_slots())]
        if conv["reason_code"] == "COD_NOT_READY" and not pending:
            out.insert(0, i18n.QUICK_PAY[lang])
        return out


YES_START = re.compile(r"\W*(?:yes|yeah|ok|okay|sure|fine|haa?n|ji|theek|thik|sahi|हाँ|हां|जी|ठीक|ஆம்|சரி)(?!\w)(?!\s+(?:not|nahi|nahin|नहीं))", re.I)


def _amend_address(pending: dict, text: str) -> dict | None:
    """'flat no is 5B not 4B', 'landmark is wrong, near SBI': fix one part of the address being confirmed."""
    new = {k: v for k, v in pending.items() if k != "await"}
    m = re.search(r"([\w/-]+)\s*,?\s+not\s+([\w/-]+)", text, re.I)
    if m and re.search(rf"(?<!\w){re.escape(m[2])}(?!\w)", new.get("line1", ""), re.I):
        new["line1"] = re.sub(rf"(?<!\w){re.escape(m[2])}(?!\w)", lambda _: m[1], new["line1"], count=1, flags=re.I)
        return new
    m = re.fullmatch(r"\W*(?:no|nahi|sorry|oops)?\W*(flat|house|plot|door|shop|room)(?:\s+(?:no|number)\b\.?)?(?:\s+is)?\s+([\w/-]*\d[\w/-]*)\W*", text, re.I)
    if m and re.search(rf"\b{m[1]}\b", new.get("line1", ""), re.I):
        new["line1"] = re.sub(rf"(\b{m[1]}\b(?:\s+(?:no|number)\b\.?)?\s+)[\w/-]+", lambda x: x[1] + m[2], new["line1"], count=1, flags=re.I)
        return new
    m = re.search(r"(?:near|opposite|opp\.?|behind|next to)\s+(.{2,60}?)[\s.]*$", text, re.I)
    if m and not re.search(r"\d{5}", text):
        new["landmark"] = m[1]
        return new
    return None


def _applied(action: str, payload: dict, ship: dict) -> bool:
    if action == "reattempt":
        na = ship.get("next_attempt") or {}
        return na.get("date") == payload["date"] and na.get("slot") == payload["slot"]
    if action == "address_update":
        a = ship.get("address") or {}
        return all((a.get(k) or "") == (payload.get(k) or "") for k in ("line1", "landmark", "city", "pincode"))
    if action == "prepaid":
        return str(ship.get("payment_mode", "")).upper().startswith("PREPAID")
    if action == "rto":
        return ship.get("status") == "RTO_CONFIRMED"
    if action == "opt_out":
        return bool(ship.get("opted_out"))
    return False


SLOT_END_HOUR = {"morning": 12, "afternoon": 16, "evening": 20}


def _open_slots() -> list[str]:
    """Today's slots that can still be booked. The TMS accepts past slots, so we have to check."""
    now = config.now_ist()
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return [s for s, end in SLOT_END_HOUR.items()
            if now <= midnight + timedelta(hours=end, minutes=-config.SLOT_CUTOFF_MIN)]


def _bookable(day: str, slot: str) -> bool:
    """False only for a day or slot that is already over; the TMS checks everything else."""
    today = config.now_ist().date().isoformat()
    return day > today or (day == today and (slot not in SLOT_END_HOUR or slot in _open_slots()))


def _first_day(today: date, left: list[str]) -> date:
    d = today if left else today + timedelta(days=1)
    return d + timedelta(days=1) if d.weekday() == 6 else d


def _range(lang: str, slot: str | None = None) -> dict:
    """First and last day we can offer, in words, for the message templates."""
    today = config.now_ist().date()
    left = _open_slots()
    d = _first_day(today, [s for s in left if slot in (None, s)])
    return {"from_day": i18n.TODAY[lang] if d == today else _fmt_date(d), "max_day": _fmt_date(_max_day(today))}


def _max_day(today: date) -> date:
    d = today + timedelta(days=3)
    return d - timedelta(days=1) if d.weekday() == 6 else d


def _valid_day(today: date, d: date) -> bool:
    return today <= d <= today + timedelta(days=3) and d.weekday() != 6


def _fmt_date(d: date) -> str:
    return d.strftime("%a %d %b")
