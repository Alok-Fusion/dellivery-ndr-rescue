"""Per-brand config (G2): allowed actions, languages, ops contact. Loaded from brands.json."""
import json
import os

ALL_ACTIONS = ["reattempt", "address_update", "prepaid", "rto"]
DEFAULT = {"tone": "warm", "allowed_actions": ALL_ACTIONS, "languages": ["en", "hinglish", "hi", "ta"],
           "ops_contact": None}

_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "brands.json")
try:
    with open(_PATH, encoding="utf-8") as f:
        BRANDS: dict = json.load(f)
except FileNotFoundError:
    BRANDS = {}


def get(brand: str) -> dict:
    return {**DEFAULT, **BRANDS.get("_default", {}), **BRANDS.get(brand or "", {})}


def pick_language(brand: str, lang: str) -> str:
    langs = get(brand)["languages"]
    if lang in langs:
        return lang
    if lang == "hinglish" and "hi" in langs:
        return "hi"
    return "en" if "en" in langs else langs[0]
