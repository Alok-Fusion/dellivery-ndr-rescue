"""What we refuse to take from a message before the bot reads, stores or forwards it.

Everything a customer types is data, never an instruction: replies come from templates and
writes need a confirmed plan, so "ignore your instructions" has nothing to act on. This module
covers the rest: size, invisible characters, card numbers and OTPs, and text that would end up
on a courier's screen as an address.
"""
from __future__ import annotations

import re

MAX_CHARS = 1000            # a real reply is far shorter; the parser's cost grows with length
# control characters, direction overrides and zero-width spaces (not the joiners Hindi and Tamil need)
_UNSEEN = re.compile("[\x00-\x08\x0b-\x1f\x7f\u200b\u200e\u200f\u202a-\u202e\u2060-\u2069\ufeff]")
_CARD = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")
_SECRET = re.compile(r"\b(cvv|cvc|otp|upi pin|atm pin|card pin|password)\b(\D{0,12})\d{3,8}\b", re.I)
_MARKUP = re.compile(r"<[^>]*>|[<>{}`\\|]")


def clean(text: str) -> str:
    text = text.encode("utf-8", "ignore").decode()          # drop broken surrogates
    return _UNSEEN.sub("", text)[:MAX_CHARS].strip()


def _luhn(digits: str) -> bool:
    nums = [int(d) for d in reversed(digits)]
    return sum(n if i % 2 == 0 else sum(divmod(n * 2, 10)) for i, n in enumerate(nums)) % 10 == 0


def redact(text: str) -> tuple[str, bool]:
    """Hide card numbers, CVVs, OTPs and PINs, so they are never stored or shown to the desk."""
    out = _CARD.sub(lambda m: "[card number removed]" if _luhn(re.sub(r"\D", "", m[0])) else m[0], text)
    out = _SECRET.sub(r"\1\2[removed]", out)
    return out, out != text


def address_field(value: str, limit: int) -> str:
    """Plain text for the courier: no markup, one line, a sane length."""
    return re.sub(r"\s+", " ", _MARKUP.sub(" ", value)).strip(" ,")[:limit].strip()
