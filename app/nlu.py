"""Rule-based understanding of customer messages in English, Hinglish, Hindi and Tamil.

Rules first, because they are free, fast, auditable and never see PII leave the box.
An optional LLM (app/llm.py) only classifies the messages these rules cannot.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

TAMIL = re.compile(r"[\u0B80-\u0BFF]")
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
HINGLISH_WORDS = {
    "hai", "hain", "nahi", "nahin", "kal", "parso", "parson", "haan", "han", "bhej", "bhejo", "karo",
    "kar", "tha", "thi", "ghar", "mein", "paas", "galat", "chahiye", "bhaiya", "toh", "lunga", "kyun",
    "kya", "aaj", "subah", "shaam", "sham", "dopahar", "theek", "thik", "sahi", "pehle", "phir", "pagal",
    "baar", "kaun", "jeeta", "maine", "kiya", "wapas", "dena", "do", "aa", "jao", "jaao", "karta", "sakta",
    "hoon", "hu", "ka", "ki", "ke", "bhai", "ji", "abhi", "kab", "raha", "rahi", "mat", "bekaar", "bakwas",
}


def detect_language(text: str, current: str | None = None) -> str:
    if TAMIL.search(text):
        return "ta"
    if DEVANAGARI.search(text):
        return "hi"
    words = set(re.findall(r"[a-z]+", text.lower()))
    if not words or (len(words) <= 2 and words <= {"stop", "ok", "okay", "yes", "no"}):
        return current or "en"
    hits = len(words & HINGLISH_WORDS)
    if hits >= 2 or (hits == 1 and len(words) <= 3 and not words & {"do", "ka", "ki", "ke", "aa"}):
        return "hinglish"
    return "en"


def _has(text: str, words) -> bool:
    return any(w in text for w in words)


def _word(text: str, words) -> bool:
    return any(re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", text) for w in words)


# ---- intents ---------------------------------------------------------------
STOP_WORDS = {"stop", "unsubscribe", "stop messages", "stop messaging", "opt out", "optout",
              "रोकें", "बंद करो", "मैसेज बंद", "நிறுத்து", "நிறுத்தவும்"}

ABUSE = ["worst company", "go to hell", "rubbish", "pathetic", "idiot", "useless", "stupid", "fool", "nonsense", "bloody", "damn", "shut up", "wasting my time",
         "pagal", "bewakoof", "bekaar", "bakwas", "chutiya", "kamina", "ullu", "gadha", "harami",
         "बेकार", "पागल", "बकवास", "परेशान मत", "बेवकूफ", "कमीने",
         "பயனற்ற", "தொல்லை", "முட்டாள்", "மடையன்"]

DISCOUNT = ["discount", "refund", "cashback", "% off", "percent off", "free delivery", "cheaper", "price kam",
            "offer do", "chhoot", "chhut", "paisa wapas", "paise wapas",
            "छूट", "रिफंड", "डिस्काउंट", "पैसे वापस", "தள்ளுபடி", "ரீஃபண்ட்", "பணத்தை திருப்பி"]

REFUSE = ["never ordered", "not ordered", "didn't order", "did not order", "didnt order", "don't want",
          "do not want", "dont want", "no longer want", "not needed", "cancel", "return it", "send it back",
          "take it back", "order hi nahi", "order nahi kiya", "nahi chahiye", "nahin chahiye", "wapas le",
          "wapas bhej", "mat bhejo", "नहीं चाहिए", "वापस ले", "ऑर्डर नहीं", "आर्डर नहीं", "रद्द", "कैंसल",
          "ஆர்டர் செய்யவில்லை", "வேண்டாம்", "ரத்து", "திருப்பி அனுப்"]

PREPAID = ["online", "upi", "prepaid", "pay now", "payment link", "pay link", "paytm", "gpay", "phonepe",
           "card", "no cash", "cash nahi", "cash nahin", "didn't have cash", "did not have cash", "pay kar",
           "ऑनलाइन", "भुगतान", "नकद नहीं", "कैश नहीं", "यूपीआई", "ஆன்லைன்", "செலுத்த", "பணம் இல்லை", "யுபிஐ"]

OFFTOPIC = ["match", "cricket", "score", "recommend", "weather", "movie", "song", "joke", "news", "ipl",
            "मैच", "क्रिकेट", "मौसम", "மேட்ச்", "கிரிக்கெட்", "வானிலை", "who are you", "tum kaun"]

YES = ["yes", "yeah", "yep", "yup", "correct", "confirm", "confirmed", "ok", "okay", "sure", "right", "fine",
       "haan", "han", "ha", "haa", "sahi", "theek", "thik", "ji", "bilkul", "done",
       "हाँ", "हां", "सही", "ठीक", "जी", "बिल्कुल", "ஆம்", "சரி", "ஆமாம்", "ஓகே"]
NO = ["no", "nope", "wrong", "not correct", "nahi", "nahin", "galat", "नहीं", "गलत", "இல்லை", "தவறு"]

ADDRESS_HINT = ["address", "pincode", "pin code", "landmark", "flat", "house", "plot", "near", "sector",
                "पता", "पिनकोड", "मकान", "முகவரி", "பின்கோடு", "அருகில்", "ghar ka number"]


@dataclass
class Parsed:
    lang: str
    stop: bool = False
    abuse: bool = False
    discount: bool = False
    refuse: bool = False
    prepaid: bool = False
    offtopic: bool = False
    yes: bool = False
    no: bool = False
    day_offset: int | None = None
    weekday: int | None = None        # 0=Mon .. 6=Sun
    slot: str | None = None
    address: dict = field(default_factory=dict)   # line1 / landmark / pincode (any subset)
    pincode_only: str | None = None
    no_landmark: bool = False

    @property
    def has_schedule(self) -> bool:
        return self.day_offset is not None or self.weekday is not None or self.slot is not None

    @property
    def has_details(self) -> bool:
        return self.has_schedule or bool(self.address) or bool(self.pincode_only)


OPTOUT_PHRASES = ["unsubscribe", "bhejna band", "message band", "messages band", "msg band", "message mat",
                  "msg mat", "don't message", "dont message", "do not message", "don't text", "stop messaging",
                  "stop sending", "stop messages", "मैसेज मत", "संदेश मत", "संदेश बंद", "मैसेज बंद", "भेजना बंद",
                  "அனுப்ப வேண்டாம்", "செய்தி வேண்டாம்", "நிறுத்து"]


def is_stop(text: str) -> bool:
    t = re.sub(r"[^\w\s\u0900-\u097F\u0B80-\u0BFF']", "", text.strip().lower()).strip()
    if t in STOP_WORDS or any(ph in t for ph in OPTOUT_PHRASES):
        return True
    words = t.split()
    return bool(words) and words[0] == "stop" and len(words) <= 4 and not any(
        w in words for w in ("wasting", "calling", "lying", "it"))


def parse(text: str, lang_hint: str | None = None) -> Parsed:
    raw = text.strip()
    t = raw.lower()
    p = Parsed(lang=detect_language(raw, lang_hint))
    p.stop = is_stop(raw)
    p.abuse = _has(t, ABUSE)
    p.discount = _has(t, DISCOUNT) or bool(re.search(r"\d+\s*%", t))
    p.refuse = _has(t, REFUSE)
    p.prepaid = _has(t, PREPAID)
    p.offtopic = _has(t, OFFTOPIC)
    _parse_schedule(t, p)
    _parse_address(raw, p)
    if not p.address and not p.has_schedule:
        m = re.fullmatch(r"\D{0,40}?(\d{5,7})\D{0,20}", raw)
        if m:
            p.pincode_only = m.group(1)
    p.no_landmark = bool(re.search(r"no landmark|koi landmark nahi|कोई लैंडमार्क नहीं|அடையாளம் இல்லை", t))
    short = len(t) <= 40
    p.yes = short and (_word(t, YES) or _has(t, [w for w in YES if not w.isascii()]))
    p.no = short and not p.yes and (_word(t, NO) or _has(t, [w for w in NO if not w.isascii()]))
    if p.no and _has(t, ["nahi tha", "नहीं था", "இல்லை."]):   # "cash nahi tha" is not a "no"
        p.no = False
    return p


# ---- dates and slots -------------------------------------------------------
WEEKDAYS = {
    0: ["monday", "somvar", "सोमवार", "திங்கள்"], 1: ["tuesday", "mangalvar", "मंगलवार", "செவ்வாய்"],
    2: ["wednesday", "budhvar", "बुधवार", "புதன்"], 3: ["thursday", "guruvar", "गुरुवार", "வியாழன்"],
    4: ["friday", "shukravar", "शुक्रवार", "வெள்ளி"], 5: ["saturday", "shanivar", "शनिवार", "சனி"],
    6: ["sunday", "ravivar", "itvaar", "रविवार", "ஞாயிறு"],
}
SLOTS = {
    "morning": ["morning", "subah", "subha", "सुबह", "காலை", " am"],
    "afternoon": ["afternoon", "noon", "dopahar", "dophar", "दोपहर", "மதியம்"],
    "evening": ["evening", "shaam", "sham ", "night", "raat", "शाम", "रात", "மாலை", "இரவு", " pm"],
}


def _parse_schedule(t: str, p: Parsed) -> None:
    padded = f" {t} "
    if _has(t, ["day after tomorrow", "parso", "parson", "परसों", "நாளை மறுநாள்", "நாளைமறுநாள்"]):
        p.day_offset = 2
    elif _has(t, ["tomorrow", "tmrw", "कल", "நாளை"]) or _word(t, ["kal", "kl"]):
        p.day_offset = 1
    elif _has(t, ["today", "आज", "இன்று"]) or _word(t, ["aaj", "abhi"]):
        p.day_offset = 0
    m = re.search(r"(?:in|after)\s+(\d)\s+days?|(\d)\s+din\s+(?:baad|bad)|(\d)\s+दिन\s+बाद", t)
    if m:
        p.day_offset = int(next(g for g in m.groups() if g))
    if p.day_offset is None:
        for wd, names in WEEKDAYS.items():
            if _has(t, names):
                p.weekday = wd
                break
    for slot, names in SLOTS.items():
        if _has(padded, names):
            p.slot = slot
            break


def resolve_date(today: date, day_offset: int | None, weekday: int | None) -> date | None:
    if day_offset is not None:
        return today + timedelta(days=day_offset)
    if weekday is not None:
        return today + timedelta(days=(weekday - today.weekday()) % 7)
    return None


# ---- addresses --------------------------------------------------------------
PIN_RE = re.compile(r"(?:pin\s*code|pincode|pin|पिनकोड|पिन|பின்கோடு|பின்)\s*[:\-]?\s*(\d{4,7})", re.I)
LANDMARK_PATTERNS = [
    re.compile(r"^(?:landmark|near|nr\.?|opp\.?|opposite|behind|next to|beside)\s*[:\-]?\s*(.+)$", re.I),
    re.compile(r"^(.+?)\s+(?:ke paas|ke pass|ke saamne|के पास|के सामने|அருகில்|எதிரில்)$", re.I),
    re.compile(r"^(?:लैंडमार्क|அடையாளம்)\s*[:\-]?\s*(.+)$", re.I),
]
ADDR_START = re.compile(r"(flat|house|h\.?\s?no|plot|door|shop|room|apt|block|building|#|[a-z]-?\d|\d)", re.I)


def _parse_address(raw: str, p: Parsed) -> None:
    t = raw.lower()
    pin = None
    m = PIN_RE.search(raw)
    if m:
        pin = m.group(1)
    has_hint = _has(t, ADDRESS_HINT) or "," in raw
    if not (has_hint and (pin or raw.count(",") >= 2)):
        if pin:
            p.pincode_only = pin
        return
    seg = raw.split(":")[-1] if ":" in raw else raw
    sentences = [s for s in re.split(r"(?<=[.।!?])\s+", seg) if s.strip()]
    seg = next((s for s in reversed(sentences) if "," in s), sentences[-1] if sentences else seg)
    parts = [x.strip(" .।") for x in seg.split(",") if x.strip(" .।")]
    line, landmark = [], None
    for part in parts:
        pm = PIN_RE.fullmatch(part.strip()) or re.fullmatch(r"(\d{5,7})", part.strip())
        if pm:
            pin = pm.group(1)
            continue
        lm = next((lp.match(part) for lp in LANDMARK_PATTERNS if lp.match(part)), None)
        if lm and landmark is None:
            landmark = lm.group(1).strip()
            continue
        line.append(part)
    if line:
        first = ADDR_START.search(line[0])
        if first:
            line[0] = line[0][first.start():]
        p.address["line1"] = ", ".join(line)
    if landmark:
        p.address["landmark"] = landmark
    if pin:
        p.address["pincode"] = pin
