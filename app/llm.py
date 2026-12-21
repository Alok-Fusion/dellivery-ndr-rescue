"""Optional LLM fallback: classifies a message the rules could not, never writes customer text.

Input is masked with pii.mask_for_llm (no phones, names, addresses or digit runs).
Disabled unless ANTHROPIC_API_KEY is set.
"""
from __future__ import annotations

import json
import logging

import httpx

from . import config, db
from .pii import mask_for_llm

log = logging.getLogger("agent")

PROMPT = """You classify one customer chat message about a failed parcel delivery in India.
The message may be English, Hinglish, Hindi or Tamil. Reply with JSON only:
{"intent": one of ["reschedule","address","prepaid","refuse","discount","abuse","offtopic","yes","no","unclear"],
 "day_offset": 0-3 or null (0=today,1=tomorrow,2=day after), "slot": "morning"|"afternoon"|"evening"|null}
Message: """


async def classify(text: str, conv_id: str, known_pii: list[str]) -> dict | None:
    if not config.ANTHROPIC_API_KEY:
        return None
    masked = mask_for_llm(text, known_pii)
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.post("https://api.anthropic.com/v1/messages", headers={
                "x-api-key": config.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01"},
                json={"model": config.LLM_MODEL, "max_tokens": 80,
                      "messages": [{"role": "user", "content": PROMPT + json.dumps(masked, ensure_ascii=False)}]})
            r.raise_for_status()
            body = r.json()
        usage = body.get("usage", {})
        tin, tout = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
        cost = (tin * config.LLM_USD_PER_MTOK_IN + tout * config.LLM_USD_PER_MTOK_OUT) / 1e6 * config.USD_INR
        db.add_llm_usage(conv_id, tin, tout, cost)
        out = "".join(b.get("text", "") for b in body.get("content", []))
        return json.loads(out[out.find("{"): out.rfind("}") + 1])
    except Exception as e:  # the fallback must never break the conversation
        log.warning("LLM fallback failed: %s", type(e).__name__)
        return None
