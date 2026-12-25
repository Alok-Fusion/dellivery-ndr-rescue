"""PII masking for LLM prompts and logs.

Legal's rule: no customer phone numbers or addresses in third-party AI logs.
- mask_for_llm() strips phones, emails, the customer's name and address, and
  every run of 3+ digits (house numbers, pincodes) before text leaves us.
- PiiLogFilter masks phones and emails in every log record.
"""
import hashlib
import logging
import re

PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
DIGITS = re.compile(r"\d{3,}")


def mask_phone(text: str) -> str:
    return PHONE.sub("<PHONE>", text)


def mask_for_llm(text: str, known: list[str] | None = None) -> str:
    out = EMAIL.sub("<EMAIL>", mask_phone(text))
    for k in known or []:
        if k and len(k) >= 3:
            out = re.sub(re.escape(k), "<PII>", out, flags=re.IGNORECASE)
    return DIGITS.sub("<NUM>", out)


def phone_hash(phone: str, scope: str = "") -> str:
    digits = re.sub(r"\D", "", phone or "")[-10:]
    return hashlib.sha256((scope + digits).encode()).hexdigest()[:16] if digits else ""       # no phone: nothing to match on


def show_phone(phone: str) -> str:
    d = re.sub(r"\D", "", phone or "")
    return f"******{d[-4:]}" if len(d) >= 4 else "****"


class PiiLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        masked = EMAIL.sub("<EMAIL>", mask_phone(msg))
        if masked != msg:
            record.msg, record.args = masked, ()
        return True


def install_log_filter() -> None:
    f = PiiLogFilter()
    for h in logging.getLogger().handlers:
        h.addFilter(f)
    for name in ("uvicorn", "uvicorn.access", "uvicorn.error", "tms", "agent", "app"):
        logging.getLogger(name).addFilter(f)
