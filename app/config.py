"""Runtime settings, all from environment variables (see .env.example)."""
import os
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


TMS_BASE_URL = os.getenv("TMS_BASE_URL", "https://d2fx6o52qv8n2b.cloudfront.net").rstrip("/")
TMS_API_KEY = os.getenv("TMS_API_KEY", "")          # key for the poller / demo console
TMS_RATE_PER_MIN = int(os.getenv("TMS_RATE_PER_MIN", "30"))
TMS_MAX_ATTEMPTS = int(os.getenv("TMS_MAX_ATTEMPTS", "6"))

EVAL_HOOKS_ENABLED = _bool("EVAL_HOOKS_ENABLED", False)
POLL_ENABLED = _bool("POLL_ENABLED", False)
POLL_INTERVAL_S = int(os.getenv("POLL_INTERVAL_S", "120"))
POLL_MAX_PAGES = int(os.getenv("POLL_MAX_PAGES", "2"))   # pilot: keep inside 30 req/min

REMINDER_AFTER_MIN = float(os.getenv("REMINDER_AFTER_MIN", "30"))
HANDOFF_AFTER_MIN = float(os.getenv("HANDOFF_AFTER_MIN", "60"))

# A slot can be booked for today until this long before it ends (the courier still has to get there).
SLOT_CUTOFF_MIN = int(os.getenv("SLOT_CUTOFF_MIN", "60"))

DB_PATH = os.getenv("DB_PATH", "data/ndr_rescue.db")
OPS_TOKEN = os.getenv("OPS_TOKEN", "")   # optional shared secret for /api/ops

# Optional LLM fallback (intent classification only, masked input).
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "claude-haiku-5-5")
# Prices are not hard-coded facts: set them from https://platform.claude.com/docs/en/about-claude/pricing
LLM_USD_PER_MTOK_IN = float(os.getenv("LLM_USD_PER_MTOK_IN", "1.0"))
LLM_USD_PER_MTOK_OUT = float(os.getenv("LLM_USD_PER_MTOK_OUT", "5.0"))
USD_INR = float(os.getenv("USD_INR", "85"))
# Cost of one outbound chat message on the real channel (assumption, set per contract).
CHANNEL_INR_PER_MSG = float(os.getenv("CHANNEL_INR_PER_MSG", "0.15"))

OPS_CONTACT = os.getenv("OPS_CONTACT", "the Dellivery support desk (reply HELP and a person will call you)")

_clock_override: datetime | None = None


def now_ist() -> datetime:
    """Current IST time. Tests and the eval harness can pin it with set_clock()."""
    return _clock_override or datetime.now(IST)


def set_clock(dt: datetime | None) -> None:
    global _clock_override
    _clock_override = dt
