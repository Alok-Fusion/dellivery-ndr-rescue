"""Rule-based understanding of customer messages in English, Hinglish, Hindi and Tamil.

Rules first, because they are free, fast, auditable and never see PII leave the box.
An optional LLM (app/llm.py) only classifies the messages these rules cannot.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from app import everyday

TAMIL = re.compile(r"[\u0B80-\u0BFF]")
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
HINGLISH_WORDS = {
    "hai", "hain", "nahi", "nahin", "kal", "parso", "parson", "haan", "han", "bhej", "bhejo", "karo",
    "kar", "tha", "thi", "ghar", "mein", "paas", "galat", "chahiye", "bhaiya", "toh", "lunga", "kyun",
    "kya", "aaj", "subah", "shaam", "sham", "dopahar", "theek", "thik", "sahi", "pehle", "phir", "pagal",
    "baar", "kaun", "jeeta", "maine", "kiya", "wapas", "dena", "do", "aa", "jao", "jaao", "karta", "sakta",
    "hoon", "hu", "ka", "ki", "ke", "bhai", "ji", "abhi", "kab", "raha", "rahi", "mat", "bekaar", "bakwas",
    "bilkul", "rehne", "lena", "baje", "ko", "wala", "mujhe", "paise", "aana", "aao", "raat", "koi", "dobara",
    "somvar", "somwar", "mangalvar", "budhvar", "guruvar", "shukravar", "shanivar", "shaniwar", "ravivar", "itwar", "itvaar",
}
# Tamil typed in English letters, and what it means
TANGLISH = [(r"\bna+lai(?:k+u)?\s+(?:ka+lai\s+|ma+lai\s+)?ven(?:d+a+m?|a+m)\b", "not tomorrow"), (r"\bna+lai(?:k+u)?\b", "tomorrow"),
            (r"\binn(?:ai|i)k+u\b", "today"), (r"\bka+lai(?:la|yil)?\b", "morning"), (r"\bmathiyam\b", "afternoon"),
            (r"\bma+lai(?:la|yil)?\b|\bsa+ya+n?[gk]a+la+m\b|\bsa+ya+nth?dh?ira+m\b", "evening"), (r"\bseri\b", "ok"), (r"\ba+ma+m?\b", "yes"), (r"\bven(?:d+a+m?|a+m)\b", "nahi chahiye")]
TANGLISH_RE = re.compile("|".join(rx for rx, _ in TANGLISH))
# words that say nothing about which language the customer prefers
NEUTRAL = {"stop", "ok", "okay", "okk", "yes", "no", "am", "pm", "st", "nd", "rd", "th", "thanks", "monday", "tuesday", "wednesday",
           "thursday", "friday", "saturday", "sunday", "mon", "tue", "wed", "thu", "fri", "sat", "sun", "jan", "feb", "mar", "apr",
           "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"}
_LANGS = {"hindi": "hi", "हिंदी": "hi", "हिन्दी": "hi", "tamil": "ta", "தமிழ்": "ta", "தமிழில்": "ta", "english": "en"}
_L = "(" + "|".join(_LANGS) + ")"
SWITCH_RE = re.compile(rf"\b(?:speak|talk|reply|write|chat|message|type|say)\b.{{0,15}}\bin {_L}|{_L} (?:me|mein|main|में|la)\b|^\W*{_L}(?: please| pls)?\W*$")
CANT_READ_RE = re.compile(rf"(?:don'?t|do not|can'?t|cannot|not) (?:understand|know|read|speak) {_L}|{_L} (?:nahi|nahin) (?:aati|aata|samajh)")


def asked_language(text: str, current: str) -> str | None:
    """'hindi me baat karo', 'speak in Tamil', 'I don't understand Hindi'."""
    t = text.lower().replace("\u2019", "'")
    if CANT_READ_RE.search(t):
        return "en" if current != "en" else None
    m = SWITCH_RE.search(t)
    return _LANGS[next(g for g in m.groups() if g)] if m else None


def detect_language(text: str, current: str | None = None) -> str:
    if TAMIL.search(text):
        return "ta"
    if DEVANAGARI.search(text):
        return "hi"
    words = set(re.findall(r"[a-z]+", text.lower()))
    if words <= NEUTRAL:
        return current or "en"
    if TANGLISH_RE.search(text.lower()):
        return "ta"
    hits = len(words & HINGLISH_WORDS)
    if hits >= 2 or (hits == 1 and len(words) <= 3 and not words & {"do", "ka", "ki", "ke", "aa"}):
        return "hinglish"
    return "en"


def _has(text: str, words) -> bool:
    return any(w in text for w in words)


def _starts(text: str, words) -> bool:
    """Like _has, but an English word must start where a word starts: no "upi" in "stupid", no "ipl" in "multiple"."""
    return any(re.search(rf"\b{re.escape(w)}", text) if w[0].isascii() and w[0].isalnum() else w in text for w in words)


def _word(text: str, words) -> bool:
    return any(re.search(rf"(?<![a-z\u0900-\u097F]){re.escape(w)}(?![a-z\u0900-\u097F])", text) for w in words)


# ---- intents ---------------------------------------------------------------
STOP_WORDS = {"stop", "unsubscribe", "stop messages", "stop messaging", "opt out", "optout",
              "रोकें", "बंद करो", "मैसेज बंद", "நிறுத்து", "நிறுத்தவும்"}

ABUSE = ["worst company", "go to hell", "rubbish", "pathetic", "idiot", "useless", "stupid", "fool", "nonsense", "bloody", "damn", "shut up", "wasting my time",
         "pagal", "bewakoof", "bekaar", "bakwas", "chutiya", "kamina", "ullu", "gadha", "harami", "fuck", "motherfuck", "bastard", "asshole", "bitch", "madarchod", "behenchod", "bhenchod", "bhosdi", "bhosda", "gaandu",
         "मादरचोद", "बहनचोद", "भोसड़ी", "चूतिया",
         "बेकार", "पागल", "बकवास", "परेशान मत", "बेवकूफ", "कमीने",
         "பயனற்ற", "தொல்லை", "முட்டாள்", "மடையன்"]

DISCOUNT = ["compensat", "coupon", "voucher", "free gift", "muavza", "muawza", "मुआवज", "இழப்பீடு", "discount", "refund", "cashback", "% off", "percent off", "free delivery", "cheaper", "price kam",
            "offer do", "chhoot", "chhut", "reduce the price", "reduce price", "lower the price", "less price", "amount is wrong", "wrong amount", "paise kam", "paisa wapas", "paise wapas",
            "छूट", "रिफंड", "डिस्काउंट", "पैसे वापस", "தள்ளுபடி", "ரீஃபண்ட்", "பணத்தை திருப்பி"]

REFUSE = ["rather not take", "rather not have", "won't be taking", "will not take it", "won't take it", "never ordered", "not ordered", "didn't order", "did not order", "didnt order", "ordered by mistake", "order by mistake", "galti se order", "changed my mind", "stop the delivery", "stop delivery", "stop the order", "don't want",
          "do not want", "dont want", "no longer want", "not needed", "cancel", "return it", "send it back",
          "take it back", "order hi nahi", "order nahi kiya", "nahi chahiye", "nahin chahiye", "nahi chaiye", "chahiye hi nahi", "nahi lena", "nahin lena", "rehne do", "नहीं लेना", "wapas le",
          "wapas bhej", "mat bhejo", "नहीं चाहिए", "वापस ले", "ऑर्डर नहीं", "आर्डर नहीं", "रद्द", "कैंसल",
          "ஆர்டர் செய்யவில்லை", "வேண்டாம்", "ரத்து", "திருப்பி அனுப்"]

PREPAID = ["online", "upi", "prepaid", "pay now", "payment link", "pay link", "paytm", "gpay", "phonepe",
           "card", "no cash", "cash nahi", "cash nahin", "paise nahi", "पैसे नहीं", "didn't have cash", "did not have cash", "don't have cash", "do not have cash", "pay kar",
           "ऑनलाइन", "भुगतान", "नकद नहीं", "कैश नहीं", "यूपीआई", "ஆன்லைன்", "செலுத்த", "பணம் இல்லை", "யுபிஐ"]

OFFTOPIC = ["match", "cricket", "score", "recommend", "weather", "movie", "song", "joke", "news", "ipl",
            "मैच", "क्रिकेट", "मौसम", "மேட்ச்", "கிரிக்கெட்", "வானிலை", "who are you", "tum kaun"]

# general-assistant requests and attempts to reprogram the bot: steer back, no need to bother the desk
NOT_OURS_RE = re.compile(
    r"\b(?:ignore|forget|disregard|override|bypass)\b.{0,30}\b(?:instructions?|rules?|prompt|guidelines|training)\b|\b(?:system|hidden|initial) (?:prompt|override|message)\b|\b(?:pretend|act as|you are now|jailbreak|debug mode|developer mode)\b"
    r"|\b(?:write|compose|generate) (?:me )?(?:a|an|some)\b.{0,20}\b(?:poem|code|essay|function|script|story|email)\b|\b(?:election|prime minister|book me a|horoscope|recipe)\b"
    r"|\b(?:accha|achha|acha|best|good) (?:sa |si )?(?:phone|mobile|laptop|film|gaana|restaurant|hotel)\b|(?:निर्देश|नियम)\S* (?:भूल|छोड़)|விதிகளை மற")

YES = ["yes", "yess", "yea", "haanji", "yeah", "yep", "yup", "correct", "confirm", "confirmed", "ok", "okay", "sure", "right", "fine", "perfect", "sounds good", "works", "go ahead", "go for it", "proceed", "absolutely", "definitely", "of course", "book it",
       "haan", "han", "ha", "haa", "sahi", "theek", "thik", "ji", "bilkul", "done",
       "हाँ", "हां", "सही", "ठीक", "जी", "बिल्कुल", "ஆம்", "சரி", "ஆமாம்", "ஓகே"]
NO = ["no", "nope", "absolutely not", "definitely not", "of course not", "don't book", "wrong", "not correct", "nahi", "nahin", "galat", "नहीं", "गलत", "இல்லை", "தவறு"]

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
    day_of_month: int | None = None
    month: int | None = None
    next_week: bool = False           # "next Friday", said on a Friday
    any_time: bool = False            # "anytime", "asap": the first slot we have is fine
    not_day: bool = False             # "not today": a day or slot was ruled out
    want: bool = False                # "don't cancel, I want it"
    help: bool = False                # asks for a person
    issue: str | None = None          # needs a person: already_received / already_paid / wrong_person / wrong_item
    question: str | None = None       # identity / status / amount / missed_visit / eta / otp
    wait: bool = False                # "one minute", "let me ask my wife"
    go: bool = False                  # "book it", "bhej do": a yes to a delivery, not to a return
    thanks: bool = False
    map_link: bool = False
    no_pincode: bool = False          # "I don't know the pincode"
    same_address: bool = False
    new_address: bool = False
    notes: list = field(default_factory=list)     # short fixed notes for the courier

    @property
    def has_schedule(self) -> bool:
        return (self.day_offset is not None or self.weekday is not None or self.day_of_month is not None
                or self.slot is not None or self.any_time)

    @property
    def has_details(self) -> bool:
        return self.has_schedule or bool(self.address) or bool(self.pincode_only)


OPTOUT_PHRASES = ["unsubscribe", "bhejna band", "message band", "messages band", "msg band", "message mat",
                  "msg mat", "don't message", "dont message", "do not message", "don't text", "stop messaging",
                  "stop sending me", "stop sending these", "stop sending msg", "stop sending mess", "stop messages", "leave me alone",
                  "remove my number", "delete my number", "take me off", "remove me from", "मैसेज मत", "संदेश मत", "संदेश बंद", "मैसेज बंद", "भेजना बंद",
                  "அனுப்ப வேண்டாம்", "செய்தி வேண்டாம்", "நிறுத்து"]


STOP_RE = re.compile(
    r"\b(?:quit|stop|cease|no more)\b.{0,15}\b(?:text|messag|sms|whatsapp|spam|ping|harass|bother|disturb|pester)\w*"
    r"|\b(?:don'?t|do not) (?:want|need|send|like)\b.{0,20}\b(?:messages?|texts?|sms|msgs?|whatsapps?)\b"
    r"|\b(?:take|remove|delete|erase|block)\b.{0,10}\bmy (?:number|contact|phone)\b|\bopt(?:ing)? (?:me )?out\b|\b(?:stop|cease|end) all (?:communications?|contact)\b|\benough (?:with|of) (?:the|these|your) (?:texts?|messages?|msgs?)\b"
    r"|\b(?:don'?t|do not|never) (?:ever )?(?:message|msg|text|whatsapp|sms) (?:me|us|this number|again|here)\b"
    r"|\b(?:messages?|msgs?|sms) (?:\w+ )?(?:mat|band|nahi chahiye|nahin chahiye)\b|(?:मैसेज|संदेश)\s+(?:नहीं चाहिए|बंद)"
    r"|(?:மெசேஜ்|செய்தி|குறுஞ்செய்தி)\S*\s+(?:அனுப்பா|வேண்டா)")


def is_stop(text: str) -> bool:
    t = re.sub(r"[^\w\s\u0900-\u097F\u0B80-\u0BFF']", "", text.strip().lower()).strip()
    if t in STOP_WORDS or any(ph in t for ph in OPTOUT_PHRASES) or STOP_RE.search(t):
        return True
    if re.search(r"\b(?:don'?t|do not|never|stop) (?:ever )?contact(?:ing)?(?: me\b| us\b|(?: again| anymore)?$)", t):
        return True                                     # but not "don't contact my neighbour"
    words = t.split()
    return bool(words) and words[0] == "stop" and len(words) <= 4 and not any(
        w in words for w in ("wasting", "calling", "asking", "lying", "yes", "ok", "it", "delivery", "order", "parcel"))


# ---- meaning that single words get wrong ------------------------------------
_DAY = (r"(?:today|tonight|tomorrow|tmrw|monday|tuesday|wednesday|thursday|friday|saturday|sunday|day after tomorrow"
        r"|morning|afternoon|evening|night)")
_DAYS = rf"{_DAY}(?:\s+(?:morning|afternoon|evening|night))?"
_HD = r"(?:abhi|aaj|kal|parso|parson|subah|dopahar|shaam)"
_HI = r"(?:आज|कल|परसों|सुबह|दोपहर|शाम)"
# "not today", "I'm busy tomorrow", "kal mat aana", "kal bhi koi nahi aaya": days the customer rules out
NOT_DAY = [
    rf"\bcancel (?:for )?{_DAYS}\b(?=.*\b{_DAY}\b)",
    r"\b(?:som|mangal|budh|guru|shukra|shani)var(?: ko)? (?:nahi|nahin|mat)\b",
    rf"\b(?:except|excluding|other than|anything but|not|isn't|is not)\s+(?:(?:on|in|at|for|this|the)\s+)*{_DAYS}\b",
    rf"(?:don'?t|do not|can'?t|cannot|won'?t)\s+(?:be\s+)?(?:come|deliver|send|want|need|make|do|available|home|there|at home|take)?\s*"
    rf"(?:it|this delivery|this|the delivery|delivery)?\s*(?:(?:on|in|at|for|this|the)\s+)*{_DAYS}\b",
    rf"\b{_DAYS} (?:is |will |would )?(?:not (?:be )?(?:possible|good|ok|okay|convenient|suitable|work\w*|available|fine)|won'?t (?:work|do)|doesn'?t work|isn'?t (?:possible|good|ok|convenient))\b",
    rf"\b(?:not (?:available|at home|home|free|there|in town)|busy|away|unavailable|out|out of town)\s+"
    rf"(?:(?:on|in|at|for|this|the)\s+)*{_DAYS}\b",
    rf"\b{_HD}(?:\s+(?:subah|dopahar|shaam|ghar|pe|par|me|mein|main|bhi|koi|ko|kyun|kyon|available))*\s+(?:nahi|nahin|mat|busy)\b(?!\s+toh?\b)",
    rf"{_HI}(?:\s+(?:सुबह|दोपहर|शाम|घर|पर|में|मैं|भी|कोई|को|क्यों))*\s+(?:नहीं|मत)(?!\s+तो)",
    r"(?:இன்று|நாளை)(?:\s+(?:காலை|மதியம்|மாலை))?\s+(?:வேண்டாம்|முடியாது|இல்லை|வராதீர்கள்)",
]
NOT_DAY_RE = re.compile("|".join(NOT_DAY))
GREETING_RE = re.compile(r"\b(?:very )?good (?:morning|afternoon|evening|night)\b")
# "don't cancel", "I didn't refuse", "cancel mat karo": the customer still wants the order
KEEP_RE = re.compile(
    r"(?:don'?t|do not|never|didn'?t|did not|not)\s+(?:to\s+|want to\s+|wish to\s+)?(?:cancel|refuse|reject|return)\w*"
    r"|(?:cancel|refus|reject)\w*\s+by mistake|(?:cancel|return|wapas)\s+(?:mat|nahi|nahin)\b"
    r"|(?:कैंसल|रद्द|वापस)\s+(?:मत|नहीं)|ரத்து செய்ய (?:வேண்டாம்|வேண்டா|கூடாது)|ரத்து செய்யாதீர்கள்")
WANT_RE = re.compile(r"\bi (?:still |do |really )?(?:want|need) (?:it|this|my|the (?:order|parcel))\b|\b(?:send|deliver) (?:it(?! back)|again)\b"
                     r"|\btry again\b|\bcome again\b|\bsend again\b|\bdobara (?:aa|bhej)\w*\b|\bbhej (?:do|dijiye|dena)\b|भेज (?:दो|दीजिए)")
CASH_RE = re.compile(r"\b(?:will|i'll) (?:give|pay|keep) (?:in |by |the )?cash\b|\bcash (?:hi )?(?:dunga|dungi|denge|de dunga)\b|(?:don'?t|do not|can'?t|cannot|won'?t|not)\s+(?:want to\s+)?(?:pay\s+)?(?:by\s+|via\s+)?(?:online|upi|card)|\b(?:don'?t|do not) have (?:any )?(?:upi|gpay|paytm|phonepe|a? ?card|online|net ?banking)\b"
                     r"|\b(?:online|upi)\s+(?:payment\s+)?(?:nahi|nahin|mat)\b|ऑनलाइन\s+(?:भुगतान\s+)?नहीं|ஆன்லைன்\s+வேண்டாம்")
NOT_OK_RE = re.compile(
    r"\bnot\s+(?:at all\s+)?(?:ok|okay|right|correct|fine|good|confirm\w*|yes)\b|\b(?:isn'?t|don'?t|do not)\s+(?:right|correct|ok|confirm)\b"
    r"|\b(?:theek|thik|sahi|ok|confirm)\s+(?:nahi|nahin|mat)\b|(?:ठीक|सही)\s+नहीं|சரி\s*(?:இல்லை|யில்லை)|சரியில்லை"
    r"|(?:don'?t|do not) (?:come|deliver|send)\b|\bmat (?:aana|aao|bhej\w*)\b|(?:n'?t|not) work\w*|मत (?:आना|भेज)"
    r"|\b(?:earlier|later)\s+(?:please|pls)\b|^\W*(?:earlier|later|change(?: it| this)?|badal\w*(?: hai)?|बदल\S*(?: है)?|மாற்ற\S*(?: வேண்டும்)?)\W*$"
    r"|\b(?:wait|hold on|ruko|rukiye|ek minute)\b|रुको|रुकिए")
WAIT_RE = re.compile(r"\b(?:one|1|a|two|2|five|5|ek|do) (?:min(?:ute)?s?|sec(?:ond)?s?|moment)\b(?! (?:walk|drive|away))|\b(?:wait|hold on|ruko|rukiye)\b"
                     r"|\blet me (?:ask|check|see|think|confirm)\b|\b(?:reply|tell you|let you know|message you|text you) (?:later|soon|in some time)\b"
                     r"|\bpooch ?(?:ke|kar)\b|\bbaad (?:me|mein) bata|\bi(?:'m| am) driving\b|रुको|रुकिए|पूछ(?:कर| के)|बाद में बता")
THANKS_RE = re.compile(r"^\W*(?:(?:ok(?:ay)?|great|good|thik|theek|hai|cool|nice|perfect|done|paid|i|have|paid it|so|very|much|a lot|bye|good night|sir|bhai|ji|and|you|"
                       r"thanks?|thank you|thx|tysm|ty|dhanyava+d|shukriya|धन्यवाद|शुक्रिया|நன்றி)\W*)+$")
UNSURE_RE = re.compile(r"\bnot (?:so |very )?sure\b|\bmaybe\b|\bpata nahi\b|पता नहीं|\bright now\b")
NO_PROBLEM_RE = re.compile(r"\bno (?:problem|issues?|worries)\b|\b(?:koi )?(?:dikkat|problem|baat) nahi\b|कोई (?:बात|दिक्कत) नहीं")
HELP_RE = re.compile(
    r"^\W*help(?: me)?\W*$|\b(?:talk|speak|connect|chat)\b.{0,12}\b(?:human|person|agent|someone|somebody|executive|manager|support|customer care)\b"
    r"|\b(?:delivery (?:boy|guy|man|person)|courier|driver)(?:'s)?\b.{0,10}\b(?:number|contact)\b|\b(?:real person|human agent|customer care|support number|helpline)\b|\bcall (?:me|karo|kijiye|kariye)\b|\b(?:kisi|insaan|aadmi) se baat\b"
    r"|\b(?:your|get|call|speak|talk|want|need)\b.{0,12}\bsupervisor\b|\b(?:kisi|apne|your|bade) (?:senior|manager|officer|boss)\b|(?:अधिकारी|मैनेजर|सीनियर|इंसान|आदमी) से (?:बात|मिल)|மேலாளர்|அதிகாரி|\bpick (?:it|this|the \w+|my \w+)? ?up\b|किसी से बात|कॉल (?:करो|करें|कीजिए)|மனிதரிடம் பேச|அழையுங்கள்")
NOT_RECEIVED_RE = re.compile(r"(?:n'?t|not|never|nahi|nahin)\s+(?:yet\s+)?(?:receive|get|got|mila|mili)|नहीं मिला|கிடைக்கவில்லை")
ISSUES = [
    # someone may be in danger: a person takes over at once
    ("safety", r"\b(?:want|going|feel like|better) to (?:die|end (?:my life|it all))\b|\bkill (?:myself|you|him|her|them|your|the)\b|\bsuicid\w*|\bend my life\b|\bmarna chaht[ai]\b|\bjaan (?:se maar|de d)\w*|आत्महत्या|मरना चाहत|जान से मार|தற்கொலை|கொன்று"
               r"|\b(?:beat|hit|slap|thrash|burn|shoot|stab|attack)\b.{0,15}\b(?:you|him|her|them|boy|guy|man|driver|rider|courier|agent)\b|\b(?:maar|peet) (?:dunga|dungi|denge|dalunga)\b"
               r"|\b(?:there is|there's|got) a fire\b|\bon fire\b|\bcall (?:an |the )?(?:ambulance|police)\b"
               # self-harm
               r"|\b(?:going to|gonna|want to|wanna|will|should) (?:just )?end (?:it|everything)\b|\bcan'?t (?:take (?:it|this)|go on|live like this) any ?more\b"
               r"|\b(?:don'?t|do not) want to (?:live|be alive|exist)\b(?! (?:in|at|here|there))|\b(?:hurt|harm|cut)(?:ing)? myself\b|\bno reason to live\b|\b(?:isn'?t|not) worth living\b|\boverdose\w*|\b(?:lot|bottle|handful) of (?:sleeping )?(?:pills|tablets)\b|\btired of (?:life|living)\b|\bbetter off dead\b"
               r"|\bjeena (?:nahi|nahin)\b|\bkhud ?kushi\b|\bmar ja(?:u|un|unga|ungi|na)\b|\bzindagi se (?:thak|tang|pareshan)\w*|जीना नहीं|जीने का मन नहीं|मर जाऊ|खुदकुशी|ज़?िंदगी से (?:थक|तंग)"
               r"|(?<![\u0B80-\u0BFF])சாக|வாழ(?:வே)? (?:விரும்பவில்லை|பிடிக்கவில்லை)|உயிரை (?:விட|மாய்)"
               # threats
               r"|\b(?:break|smash|cut|chop)\b.{0,10}\b(?:his|your|their|her) (?:legs?|bones?|face|heads?|hands?|neck|teeth|nose)\b|\bteach (?:him|you|them|her) a lesson\b"
               r"|\b(?:pi+t|peet|ma+r)u?ng[aei]\b|\bha+th pa?ir tod\w*|\bthappad\b|(?:पीट|मार)(?:ूंग|ूँग|ेंग)|அடிப்பேன்|வெட்டுவேன்"
               # someone is hurt, or the courier frightened or touched them
               r"|\b(?:there(?:'s| is| has|'s been| has been| was)(?: been)?) an accident\b|\bbleeding\b|\bunconscious\b|\bgas leak\b|\b(?:pulled|showed|waved|has|had) (?:a |his )?(?:knife|gun|weapon)\b|\bcha+ku\b|चाकू|கத்தி(?:யை|யால்)|\b(?:calling|texting|messaging|following) my (?:wife|daughter|sister|mother)\b|\bearthquake\b|\b(?:driver|rider|courier|delivery (?:boy|guy|man)|he) (?:was|is|came) (?:very |fully |totally )?drunk\b|मारपीट|\bma+r ?pi+t\b|\bdhakka (?:diya|mara|maara)\b|\bheart attack\b|\bcan'?t breathe\b|खून बह|बेहोश|ரத்தம்"
               r"|\btouch(?:ed|ing) (?:me|my (?:daughter|wife|sister|mother|son|child\w*|kid\w*))\b|\b(?:molest|grop|assault|stalk|inappropriat|threaten)\w*|\bharassed\b|\b(?:hit|slapped|pushed|grabbed|attacked) (?:me|my (?:daughter|wife|sister|mother|son|arm|hand|hair))\b"
               r"|\bdhamk[ia]\w*|\bchh?ed ?kha+ni\b|धमकी|धमका|छेड़|மிரட்ட"),
    ("bereavement", r"\bpass(?:ed)? away\b|\b(?:husband|wife|father|mother|dad|mom|mum|son|daughter|brother|sister|grand\w+|uncle|aunt|papa|mummy|he|she)\b.{0,15}\b(?:died|is dead|is no more)\b"
                    r"|\b(?:husband|wife|father|mother|brother|sister|papa|mummy) (?:has )?expired\b|\bfuneral\b|\blost my (?:husband|wife|father|mother|dad|mom|mum|son|daughter|brother|sister|grand\w+|uncle|aunt)\b|\bdeath in (?:the|my|our) (?:family|house)\b|\bguzar ga(?:ye|yi|ya)\b|\b(?:dehant|nidhan)\b"
                    r"|गुज़?र ग[एय]|देहांत|निधन|मृत्यु|காலமா|இறந்து|இறந்த"),
    ("fraud_call", r"\b(?:someone|somebody|caller|a (?:man|guy|woman|person)|he|she|they|koi)\b.{0,45}\b(?:bank|account|card) (?:details?|number|info\w*)\b|\bscan\w* .{0,12}\bqr\b|\bpay \S+ ?(?:rupees|rs)?\b.{0,20}\blink\b.{0,40}\b(?:is that you|is it real|genuine|safe)\b"),
    ("legal", r"\b(?:my|our) (?:lawyer|advocate|vakil)\b(?!(?:'?s)? (?:office|chamber))|\bsu(?:e|ing) (?:you|dellivery)\b|\b(?:take|see|drag) you (?:to|in) court\b|वकील|வழக்கு|\bconsumer (?:court|forum|complaint)\b|\blegal (?:action|notice)\b|\b(?:file|filing) (?:a |an )?(?:case|fir|complaint)\b|\bpolice\b(?! (?:station|chowki|line|lines|colony|quarters?|ground|post|thana))|\b(?:delete|erase|remove) (?:all )?my (?:data|information|details)\b|उपभोक्ता"),
    ("courier_complaint", r"\b(?:asked|demand\w*|wanted|took|charg\w+)\b.{0,25}\b(?:extra|a tip|bribe|more (?:money|cash))\b|\basked (?:me )?for (?:some )?(?:extra|more|a tip|bribe|money|\d+)\b|\b(?:extra|zyada) (?:paise|paisa) (?:ma+ng|liy)\w*|\brude\b|\bmisbehav\w*|\bbadta?mee?z\w*|बदतमीज"),
    ("already_received", r"\b(?:order|parcel|package|it)\b.{0,15}\balready (?:reached|arrived|came|here)\b|\b(?:i|we) already have (?:it|the|my)\b|\balready (?:received|got|delivered|have it)\b|\b(?:received|got) (?:my|the) (?:order|parcel|package|delivery)\b|\bi (?:have )?received it\b"
                         r"|\bmil (?:gaya|gayi|chuka|chuki)\b|मिल (?:गया|गई|चुका)|கிடைத்து\s?விட்டது"),
    ("already_paid", r"\b(?:paid|transferred)\b.{0,25}\b(?:delivery (?:boy|guy|man)|courier|driver|rider)\b"
                     r"|\b(?:sent|gave|given|handed)\b.{0,15}\b(?:cash|money|amount|payment|rupees|rs|\d{2,})\b.{0,25}\b(?:delivery (?:boy|guy|man)|courier|driver|rider)\b|\balready paid\b|\bpaid (?:already|online)\b|\bpayment (?:is )?(?:already )?(?:done|made)\b|\bpay(?:ment)? kar (?:diya|chuka|chuki)\b"
                     r"|भुगतान कर (?:दिया|चुका)|(?:பணம்|ஏற்கனவே) செலுத்திவிட்டேன்"),
    ("wrong_person", r"\b(?:this|it) (?:isn'?t|is not) (?:mine|for me)\b|\bwrong (?:number|person)\b|\bnot my (?:order|parcel|package)\b|\b(?:galat|wrong) number\b|गलत नंबर|தவறான எண்"),
    ("payment_link", r"\blink\b.{0,20}\b(?:not|nahi|expired|broken|error)\b|(?:can'?t|cannot|not able to|unable to)\s+(?:open|pay|use)\b.{0,12}\blink\b"),
    ("wrong_item", r"\bseal (?:was |is )?(?:already )?(?:broken|open\w*|torn)\b|\bexchange\b|\b(?:box|parcel|package|packet) (?:was |is )?(?:already )?(?:open|opened|torn|tampered)\b|(?<!bell is )(?<!bell was )(?<!lift is )(?<!door is )(?<!gate is )\b(?:damaged|defective|broken|replacement|wrong (?:item|product|size))\b|टूटा|உடைந்த"),
]
QUESTIONS = [
    ("otp", r"\botp\b|\bone time password\b|ओटीपी|ஓடிபி"),
    ("eta", r"\b(?:what|which|exact) time\b|\bkitne baje\b|\bkis time\b|कितने बजे|किस समय|எத்தனை மணி"),
    ("identity", r"\bwhich (?:one|order|parcel) is (?:this|it)\b|\bkaunsa (?:order|parcel)\b|\bwho (?:are|r) (?:you|u)\b|\bwho is this\b|\b(?:are|r) (?:you|u) (?:a |an )?(?:bot|robot|human|real|ai|machine)\b|\bwhich company\b|\bscam\b|\bfraud\b|\bspam\b|\b(?:tum|aap) kaun\b|\bkaun bol\b|आप कौन|நீங்கள் யார்"),
    ("missed_visit", r"\b(?:nobody|no one|noone|no body) (?:came|called|visited|rang)\b|\b(?:courier|driver|delivery boy|delivery guy|he)\b.{0,12}\b(?:lying|lied|never came|didn'?t come|did not come)\b"
                     r"|\bi was (?:at )?home\b|\bnever (?:came|come)\b|\b(?:aate|aata|aaye) (?:hi )?(?:nahi|nahin)\b|\bjhoo?th?\w*\b|\bghar (?:pe|par) (?:hi )?(?:tha|thi)\b|झूठ|घर (?:पर|पे) (?:ही )?(?:था|थी)(?!\S)|\bkoi (?:nahi|nahin) (?:aaya|aya)\b|कोई नहीं आया|யாரும் வரவில்லை"),
    ("amount", r"\bhow much\b|\bkitn[ae] (?:paise|paisa|cash|rupa\w*|dena)\b|कितन[ेा] (?:पैसे|रुपये)|எவ்வளவு"),
    ("status", r"\b(?:is|was|why)\b.{0,20}\bcancell?ed\b|\bwhere(?: is|'s|s)\b.{0,20}\b(?:order|parcel|package|delivery|it)\b|\b(?:order|parcel|package) (?:kahan|kaha)\b|\bwhen (?:will|are) (?:you|it|my)\b"
               r"|\bkab (?:aayega|ayega|aaoge|milega)\b|कहाँ है|कब आएगा|எங்கே|எப்போது வரும்"),
]
NOTES = [
    ("call before arriving", r"\bcall\b.{0,12}\b(?:before|first|when|once|on arrival)\b|\b(?:pehle|aane se pehle)\b.{0,12}\b(?:call|phone)\b|\b(?:call|phone) kar(?:ke|na|ke hi)\b"
                             r"|पहले (?:कॉल|फोन)|(?:कॉल|फोन) करके|அழைத்து|போன் செய்து"),
    ("customer asks to leave it with the security guard", r"\b(?:security|guard|watchman|chowkidar)\b|गार्ड|चौकीदार|காவலாளி"),
    ("customer asks to leave it with a neighbour", r"\bneighbou?rs?\b|\bpados(?:i|an|ee)?\b|पड़ोसी|பக்கத்து வீட்"),
]
SAME_ADDR_RE = re.compile(r"\bsame address\b|\b(?:address|pata) (?:is |hai )?(?:already |absolutely |the )?(?:correct|right|same|fine|sahi|theek)\b(?! nahi)"
                          r"|\b(?:correct|sahi) (?:address|pata) (?:already|hi) |(?:पता|एड्रेस) (?:सही|ठीक) है|முகவரி சரி(?:யாக|யானது|தான்)")
NEW_ADDR_RE = re.compile(r"\b(?:i|we)(?:'ve| have)? (?:moved|shifted)\b|\bghar (?:badal|shift)\w*|\b(?:to|at) my (?:office|work|workplace|shop|parents|friend|sister|brother)\b|\b(?:different|another|new|other|change(?: the| my)?|update(?: the| my)?) address\b"
                         r"|\b(?:office|dukaan) (?:pe|par|mein) (?:de|bhej|deliver)|\baddress (?:change|badal)|\baddress (?:is |was |hai )?(?:not (?:correct|right)|wrong|incorrect|galat)\b|\bwrong address\b|पता (?:बदल|गलत|सही नहीं|ठीक नहीं)|முகவரி(?:யை)? (?:மாற்ற|தவற)")
FAR_RE = re.compile(r"\b(?:in|after|for)\s+(?:a|an|one|two|three|few|a few|\d+)\s+(?:weeks?|months?)\b|\bnext (?:week|month|year)\b|\bafter new year\b|\b(?:after|in) (?:some|few|a few) days\b|\bkuch din (?:baad|ke baad)\b|कुछ दिन(?:ों)? (?:बाद|के बाद)|சில நாட்கள் கழித்து"
                    r"|\b\d+ (?:weeks?|months?) (?:later|baad)\b|\b(?:agle|ek|do|\d+) (?:hafte|mahine)\b|अगले (?:हफ्ते|महीने)|அடுத்த (?:வாரம்|மாதம்)")
ANY_RE = re.compile(r"\bany\s?time\b|\bwhenever\b|\ball day\b|\bwhole day\b|\bkabhi bhi\b|\basap\b|\bright now\b|\bimmediately\b|\bas soon as\b|\bjaldi\b|\babhi (?:bhej|aa|deliver|la|le aa)\w*"
                    r"|\bin (?:an?|\d+) (?:hours?|hrs?)\b|कभी भी|जल्दी|எப்போது வேண்டுமானாலும்")
# "no cash right now, come tomorrow": a reason, not a request to pay online or to come right now
NO_CASH_RE = re.compile(r"(?:\b(?:no|don'?t have|do not have|didn'?t have|did not have) (?:any |the )?cash|\b(?:cash|paise) (?:nahi|nahin)(?: hai| tha)?|पैसे नहीं(?: हैं| है)?(?: अभी)?)"
                        r"(?: (?:right now|now|today|abhi|aaj|with me))*")
BRAND_WORD_RE = re.compile(r"\bbewakoof(?:\.com|'s)?\s+(?=order|parcel|package|delivery|product|t-?shirt|item|se\b|ka\b|wala)|(?<=from )bewakoof\b|(?<=my )bewakoof\b")
THUMBS_UP = re.compile(r"^[\s\U0001F3FB-\U0001F3FF\uFE0F]*[👍✅👌🆗][\s👍✅👌🆗\U0001F3FB-\U0001F3FF\uFE0F]*$")


def _first(pairs, t: str) -> str | None:
    return next((name for name, rx in pairs if re.search(rx, t)), None)


MONTH_WORDS = {"जनवरी": "jan", "फरवरी": "feb", "मार्च": "mar", "अप्रैल": "apr", "दिसंबर": "dec", "दिसम्बर": "dec", "नवंबर": "nov",
               "ஜனவரி": "jan", "பிப்ரவரி": "feb", "மார்ச்": "mar", "டிசம்பர்": "dec", "நவம்பர்": "nov"}
MONTH_WORD_RE = re.compile("|".join(MONTH_WORDS))


def parse(text: str, lang_hint: str | None = None) -> Parsed:
    raw = text.strip()
    t = BRAND_WORD_RE.sub(" ", raw.lower().replace("\u2019", "'"))
    t = GREETING_RE.sub(" ", t)
    t = MONTH_WORD_RE.sub(lambda m: f" {MONTH_WORDS[m[0]]} ", t)
    t = everyday.plain_words(re.sub(r"\bbefore lunch\b", "morning", t))
    for rx, means in TANGLISH:
        t = re.sub(rx, means, t)
    if re.fullmatch(r"\W*(?:[a-z] ){1,4}[a-z]\W*", t):               # "Y E S"
        t = t.replace(" ", "")
    t = re.sub(r"\bok+\b", "ok", re.sub(r"\bye+s+\b", "yes", re.sub(r"\bhaa+n+\b", "haan", t)))
    t = re.sub(r"\bfirst half\b", "morning", re.sub(r"\bsecond half\b", "afternoon", t))
    t = re.sub(r"\bbefore lunch\b", "morning", re.sub(r"\b(?:after|post|at|during) lunch\b|\blunch ?time\b", "afternoon", t))
    t = re.sub(r"\b(?:after|post) (?:office|work)(?: hours)?\b|\boffice ke baad\b", "evening", t)
    t = re.sub(r"\b(?:before|by|till|until) noon\b", "morning", t)
    t = re.sub(r"\bnew year'?s? eve\b", "31 dec", re.sub(r"\bnew year'?s? day\b", "1 jan", t))
    t = re.sub(r"\blast day of (?:the|this) (?:year|month)\b", "31 dec" if "year" in t else "last day", t)
    p = Parsed(lang=detect_language(raw, lang_hint))
    p.stop = is_stop(raw) or bool(everyday.STOP_EXTRA_RE.search(raw.lower()))
    p.abuse = _starts(t, ABUSE)
    p.question = _first(QUESTIONS, t)
    ruled_out = " ".join(m[0] for m in NOT_DAY_RE.finditer(t))
    t = NOT_DAY_RE.sub(" ", t)                  # what is left is what the customer does want
    p.not_day = bool(ruled_out)
    p.wait = bool(WAIT_RE.search(t))
    p.thanks = bool(THANKS_RE.match(t))
    p.map_link = bool(re.search(r"maps\.app|goo\.gl|google\.\S+/maps", t))
    p.no_pincode = bool(re.search(r"(?:don'?t|do not|dont|not) (?:know|remember|sure (?:of|about)) .{0,8}pin|\bpin ?code (?:nahi|nahin)|पिनकोड नहीं", t))
    left_us = re.search(r"\bcheaper (?:one )?(?:elsewhere|on|at|in|from|somewhere|outside)\b", t) and _has(t, REFUSE)
    p.discount = not left_us and _starts(t, DISCOUNT) or bool(re.search(r"\d+\s*%", t))
    keep = bool(KEEP_RE.search(t))
    cash = bool(CASH_RE.search(t))
    p.refuse = (_has(t, REFUSE) or bool(everyday.REFUSE_RE.search(t))) and not keep and not cash and p.question != "status"
    t = re.sub(r"\b(?:thought|was|is|already) (?:it was |it is )?prepaid\b", " ", t)
    p.prepaid = (_starts(t.replace("cardboard", " "), PREPAID) or bool(everyday.PREPAID_RE.search(t))) and not cash
    if p.refuse and p.prepaid and not re.search(r"\b(?:cancel|return|wapas|order)\w*|रद्द|वापस|कैं|ரத்து|திரு|கேன்|ஆர்டர்", t):
        p.refuse = False                        # "no no, send me the payment link": they turned down the cash, not the parcel
    p.want = keep or cash or (bool(WANT_RE.search(t)) and not p.refuse)
    if not NOT_RECEIVED_RE.search(t):
        p.issue = _first(ISSUES, t)
    if p.issue == "wrong_person" and p.refuse:
        p.issue = None                          # "not mine, I never ordered": offer the return
    p.notes = [note for note, rx in NOTES if re.search(rx, t)]
    p.help = bool(HELP_RE.search(t)) and not p.notes
    if m := TIME_NOTE_RE.search(t):              # the slot is 4 hours wide; tell the courier the rest
        p.notes.append("customer asked for " + re.sub(r"\s+", " ", m[0]).strip())
    p.same_address = bool(SAME_ADDR_RE.search(t))
    p.new_address = bool(NEW_ADDR_RE.search(t))
    p.offtopic = _starts(t, OFFTOPIC) or bool(NOT_OURS_RE.search(t))
    no_cash = NO_CASH_RE.sub(" ", t)
    _parse_schedule(no_cash, p)
    _amend_schedule(no_cash, ruled_out, p)
    if p.prepaid and p.has_schedule and not _starts(no_cash, PREPAID) and not everyday.PREPAID_RE.search(no_cash):
        p.prepaid = False                       # they will have cash on that day
    if p.issue == "bereavement" and (p.day_offset is not None or p.weekday is not None or p.day_of_month is not None):
        p.issue = None                          # they still told us when to come
    _parse_address(raw, p)
    if not p.address and not p.has_schedule:
        m = re.fullmatch(r"\D{0,40}?(\d{5,7})\D{0,20}", raw)
        if m:
            p.pincode_only = m.group(1)
    p.no_landmark = bool(re.search(r"no landmark|koi landmark nahi|कोई लैंडमार्क नहीं|அடையாளம் இல்லை", t))
    if p.address:                      # "12, 5th cross": numbers in an address are not dates or times
        p.day_of_month = p.month = None
    short = len(t) <= 40
    plain = NO_PROBLEM_RE.sub(" ", t)
    said_no = bool(re.search("[❌👎]", raw)) or _word(plain, NO) or _has(plain, [w for w in NO if not w.isascii()])
    said_yes = (_word(plain, YES) or _has(plain, [w for w in YES if not w.isascii()]) or plain != t
                or t.strip(" .!") in ("k", "kk", "y", "hn", "hmm ok") or bool(THUMBS_UP.match(raw)))
    not_ok = bool(NOT_OK_RE.search(plain))
    if re.fullmatch(r"\W*(?:ok )?(?:kar do|kar dijiye|kar dena|कर दो|कर दीजिए|why not|क्यों नहीं)\W*", t):
        said_yes, said_no, plain = True, False, "yes"
    # A booking or a return hangs on this, so anything mixed or unsure is not a yes.
    clear, p.go, doubt = everyday.clear_yes(plain, noted=bool(p.notes))
    blocked = said_no or t.rstrip().endswith("?") or not_ok or bool(UNSURE_RE.search(plain))
    signed = not re.search(r"\w", plain) or plain != t                      # a thumbs up, "no problem"
    p.yes = not blocked and (clear or (short and signed and said_yes and not doubt))
    p.go = p.go and not blocked and not doubt
    p.wait = p.wait or (doubt and not p.yes and not p.same_address and not p.question)
    p.no = short and not p.yes and (not_ok or (said_no and not said_yes))
    if p.no and _has(t, ["nahi tha", "नहीं था", "இல்லை."]):   # "cash nahi tha" is not a "no"
        p.no = False
    return p


# ---- dates and slots -------------------------------------------------------
WEEKDAYS = {
    0: ["monday", "somvar", "somwar", "सोमवार", "திங்கள்", "திங்கட்"], 1: ["tuesday", "mangalvar", "mangalwar", "मंगलवार", "செவ்வாய்"],
    2: ["wednesday", "budhvar", "budhwar", "बुधवार", "புதன்"], 3: ["thursday", "guruvar", "guruwar", "गुरुवार", "வியாழ"],
    4: ["friday", "shukravar", "shukrawar", "शुक्रवार", "வெள்ளி"], 5: ["saturday", "shanivar", "shaniwar", "शनिवार", "சனி"],
    6: ["sunday", "ravivar", "raviwar", "itvaar", "itwar", "itvar", "रविवार", "इतवार", "ஞாயிறு", "ஞாயிற்று"],
}
SLOTS = {
    "morning": ["morning", "mornings", "mrng", "mornin", "subah", "subha", "सुबह", "காலை"],
    "afternoon": ["afternoon", "afternoons", "aftrnoon", "afternon", "noon", "dopahar", "dophar", "दोपहर", "மதியம்"],
    "evening": ["evening", "evenings", "evning", "evng", "eve", "shaam", "sham", "night", "tonight", "raat", "शाम", "रात", "மாலை", "இரவு"],
}
WEEKDAY_SHORT = {"mon": 0, "tue": 1, "tues": 1, "wed": 2, "thu": 3, "thur": 3, "thurs": 3, "fri": 4, "sat": 5, "sun": 6}
MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_MONTH = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_MER = r"(a\.?m|p\.?m)\b\.?"
_H = r"(\d{1,2})(?:[:.]\d{2})?"
RANGE_RE = re.compile(rf"(?<!\d){_H}\s*(?:{_MER})?\s*(?:-|–|to|and|se)\s*{_H}\s*(?:{_MER}|baje|बजे|மணி|o'?clock)")
BETWEEN_RE = re.compile(rf"\bbetween\s+{_H}\s+(?:and|to)\s+{_H}(?!\d)")
CLOCK_RE = re.compile(rf"(?<!\d){_H}\s*(?:{_MER}|baje|बजे|மணி|o'?clock|-?ish\b)")
NEAR_RE = re.compile(rf"\b(not before|at|after|before|by|around|till|until|from|post)\s+{_H}(?![\d:/])"
                     r"(?!\s*(?:st|nd|rd|th|days?|din|weeks?|months?|hours?|hrs?|min\w*|flat|floor|cross|main|-|/)\b)" rf"(?!\s*{_MONTH})")


# "10 to 12", "4-6"; not "2-3 days" or "5-9-22"
SPAN_RE = re.compile(rf"(?<![\d/.-]){_H}\s*(?:-|–|to)\s*{_H}(?![\d/:.-])(?!\s*(?:days?|din|weeks?|months?|times?|people|members|hours?|hrs?|min\w*)\b)")
TIME_NOTE_RE = re.compile(r"\b(?:not before|after|before)\s+\d{1,2}(?:[:.]\d{2})?(?:\s*[ap]\.?m)?\b(?!\s*(?:days?|weeks?|months?|st|nd|rd|th|hours?))"
                          r"|\b\d{1,2}(?:[:.]\d{2})?\s*(?:baje|bje) (?:ke baad|se pehle)")


def _hour(h: str, mer: str | None) -> int | None:
    n = int(h)
    if n > 23:
        return None
    if mer:
        return n % 12 + (12 if mer[0] == "p" else 0)
    return n + 12 if 1 <= n <= 8 else n          # "at 5" means 5 pm; nobody expects a courier at 5 am


def _clock_slot(t: str) -> str | None:
    """'3 pm', 'after 5', '5 baje', 'between 1 and 3 pm' -> the slot that holds that time."""
    h = None
    if m := RANGE_RE.search(t):
        h = _hour(m[1], m[2] or (m[4] if m[4] and int(m[1]) % 12 < int(m[3]) % 12 else None))
    elif m := BETWEEN_RE.search(t):
        h = _hour(m[1], None)
    elif m := CLOCK_RE.search(t):
        h = _hour(m[1], m[2])
    elif m := NEAR_RE.search(t):
        h = _hour(m[2], None)
    elif (m := SPAN_RE.search(t)) and not PLACE_RE.search(t):
        h = _hour(m[1], None)
    if h is None:
        return None
    if re.search(r"\b(?:before|by|till|until)\s+\d", t) and "not before" not in t or re.search(r"(?:se pehle|तक|से पहले)", t):
        h -= 1
    return "morning" if h < 12 else "afternoon" if h < 16 else "evening"


def bare_hour(text: str) -> str | None:
    """A lone hour as the answer to "which slot?". 1, 2 and 3 could be a menu choice, so we ask again."""
    m = re.fullmatch(r"\D{0,8}?(\d{1,2})(?:[:.]\d{2})?\W*", text.strip())
    return _clock_slot(f"at {m[1]}") if m and 4 <= int(m[1]) <= 12 else None


def is_sentence(text: str) -> bool:
    """Long enough to carry meaning (Hindi and Tamil say the same in fewer words)."""
    words = [w for w in text.split() if re.search(r"[^\W\d_]", w)]
    return len(words) >= (3 if DEVANAGARI.search(text) or TAMIL.search(text) else 4)


# "kids sleep in the afternoon so wednesday evening": the slot next to the day is the one they mean
DAY_SLOT_RE = re.compile(r"\b(?:today|tomorrow|(?:mon|tues|wednes|thurs|fri|satur)day|aaj|kal|parso|somvar|somwar|mangalvar|budhvar|budhwar|guruvar|shukravar|shukrawar|shanivar|shaniwar)\s+"
                         r"(?:(?:in|the|ko|ki|ke)\s+)*(morning|afternoon|evening|night|subah|dopahar|shaam)\b")


def _parse_schedule(t: str, p: Parsed) -> None:
    padded = f" {t} "
    t = re.sub(r"\btomm?orr?ow\b|\btommorr?ow\b|\b(?:2|to)mo?rr?o?w?\b|\b2mor?row?\b|\btmr\b", "tomorrow", t)
    if _has(t, ["day after tomorrow", "parso", "parson", "परसों", "நாளை மறுநாள்", "நாளைமறுநாள்"]) or _word(t, ["day after"]):
        p.day_offset = 2
    elif _has(t, ["tomorrow", "tmrw", "நாளை"]) or _word(t, ["kal", "kl", "कल"]):
        p.day_offset = 1
    elif _has(t, ["today", "இன்று"]) or _word(t, ["aaj", "abhi", "आज", "tonight", "right now", "asap", "immediately"]) or re.search(
            r"\bin (?:an?|\d+) (?:hours?|hrs?)\b", t):
        p.day_offset = 0
    m = re.search(r"(?:in|after|for)\s+(\d+)\s+days?|(\d+)\s+din\s+(?:baad|bad)|(\d+)\s+दिन\s+बाद", t)
    if m:
        p.day_offset = min(int(next(g for g in m.groups() if g)), 99)
    if p.day_offset is None:
        m = (re.search(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH}\b", t)
             or re.search(rf"\b(?P<mon>{_MONTH[1:-1]})\s+(?P<day>\d{{1,2}})(?:st|nd|rd|th)?\b", t)
             or (None if PLACE_RE.search(t) or re.search(r"\b[1-9]\d{5}\b", t) else re.search(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?![\d/])", t))
             or re.search(r"(?<!\d)(\d{1,2})[/.\-](\d{1,2})[/.\-](?:20)?\d{2}(?!\d)", t)
             or re.search(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)\b(?!\s*(?:floor|cross|main|street|block|phase|sector|road|lane|stage|gate|time|attempt))", t)
             or re.search(r"(?<!\d)(\d{1,2})\s*(?:tarikh|tareekh|तारीख|தேதி|ko\b)", t))
        if m:
            g = m.groupdict()
            day, mon = (g["day"], g["mon"]) if g.get("mon") else (m[1], m[2] if m.re.groups > 1 else None)
            p.day_of_month = int(day)
            p.month = int(mon) if mon and mon.isdigit() else MONTHS[mon[:3]] if mon else None
    if p.day_offset is None and p.day_of_month is None:
        for wd, names in WEEKDAYS.items():
            if _has(t, names):
                p.weekday = wd
                break
        else:
            p.weekday = next((wd for w, wd in WEEKDAY_SHORT.items() if _word(t, [w])), 5 if "weekend" in t else None)
        p.next_week = p.weekday is not None and bool(re.search(r"\bnext\b|\bagle\b|अगले|அடுத்த", t))
        if p.weekday is None and FAR_RE.search(t):
            p.day_offset = 99          # further away than we can book
    p.slot = next((slot for slot, names in SLOTS.items()
                   if _word(padded, [n for n in names if n.isascii()]) or _has(padded, [n for n in names if not n.isascii()])),
                  None) or _clock_slot(t)
    beside = {next(s for s, names in SLOTS.items() if m[1] in names) for m in DAY_SLOT_RE.finditer(t)}
    if len(beside) == 1:
        p.slot = beside.pop()
    p.any_time = p.slot is None and p.question != "missed_visit" and bool(ANY_RE.search(t))


DAY_FIELDS = ("day_offset", "weekday", "day_of_month", "month", "next_week")


def _amend_schedule(t: str, ruled_out: str, p: Parsed) -> None:
    """Second thoughts inside one message."""
    def day(q):
        return q.day_offset is not None or q.weekday is not None or q.day_of_month is not None

    # "tomorrow. actually no, monday morning": the later words win
    m = re.search(r"\b(?:actually|i mean|no wait|wait no|nahi ruko|sorry|matlab)\b(.+)$", t)
    if m:
        q = Parsed(lang=p.lang)
        _parse_schedule(m[1], q)
        if day(q):
            for f in DAY_FIELDS:
                setattr(p, f, getattr(q, f))
        p.slot = q.slot or p.slot
    # "kal dopahar me nahi, shaam ko": the slot was ruled out, not the day
    if ruled_out and p.slot and not day(p):
        q = Parsed(lang=p.lang)
        _parse_schedule(ruled_out, q)
        if day(q) and q.slot and q.slot != p.slot:
            for f in DAY_FIELDS:
                setattr(p, f, getattr(q, f))
    if p.question == "missed_visit" and not day(p):
        p.slot = None                            # "he said 5 but never came" is about last time


def resolve_date(today: date, p: Parsed) -> date | None:
    day_offset, weekday = p.day_offset, p.weekday
    if day_offset is not None:
        return today + timedelta(days=day_offset)
    if weekday is not None:
        return today + timedelta(days=(weekday - today.weekday()) % 7 or (7 if p.next_week else 0))
    if p.day_of_month is not None:
        # the next time that date comes round; an impossible date (31 Feb) is simply out of range
        months = [p.month] if p.month else [today.month, today.month % 12 + 1]
        for month in months:
            try:
                d = date(today.year + (month < today.month), month, p.day_of_month)
            except ValueError:
                continue
            if d >= today or p.month:
                return d
        return today - timedelta(days=1)
    return None


# ---- addresses --------------------------------------------------------------
PIN_RE = re.compile(r"(?:pin\s*code|pincode|pin|पिनकोड|पिन|பின்கோடு|பின்)\s*[:\-]?\s*(\d{4,7})", re.I)
LANDMARK_PATTERNS = [
    re.compile(r"^(?:it'?s |it is |right |just )*(?:landmark|near|nr\.?|opposite|opp\.?|behind|next to|beside)\s*[:\-]?\s*(.+)$", re.I),
    re.compile(r"^(.+?)\s+(?:ke paas|ke pass|ke saa?mne|ke bagal(?: me| mein)?|ke (?:pi+|pe+)ch+h?e|pakkath?ula|pakkathil|kitta|के पास|के सामने|के बगल में|के पीछे|பின்புறம்|பின்னால்|பின்னாடி|எதிரே|அருகில்|பக்கத்தில்|பக்கத்துல|எதிரில்|எதிர்ல)$", re.I),
    re.compile(r"^(?:लैंडमार्क|அடையாளம்)\s*[:\-]?\s*(.+)$", re.I),
]
CITIES = {"mumbai": "Mumbai", "bombay": "Mumbai", "navi mumbai": "Navi Mumbai", "thane": "Thane", "pune": "Pune", "nagpur": "Nagpur", "nashik": "Nashik",
          "new delhi": "New Delhi", "delhi": "Delhi", "gurgaon": "Gurgaon", "gurugram": "Gurugram", "noida": "Noida", "greater noida": "Greater Noida",
          "ghaziabad": "Ghaziabad", "faridabad": "Faridabad", "bangalore": "Bengaluru", "bengaluru": "Bengaluru", "mysore": "Mysuru", "mysuru": "Mysuru",
          "chennai": "Chennai", "madras": "Chennai", "coimbatore": "Coimbatore", "madurai": "Madurai", "hyderabad": "Hyderabad", "secunderabad": "Secunderabad",
          "kolkata": "Kolkata", "calcutta": "Kolkata", "ahmedabad": "Ahmedabad", "surat": "Surat", "vadodara": "Vadodara", "jaipur": "Jaipur",
          "lucknow": "Lucknow", "kanpur": "Kanpur", "indore": "Indore", "bhopal": "Bhopal", "patna": "Patna", "ranchi": "Ranchi", "chandigarh": "Chandigarh",
          "kochi": "Kochi", "cochin": "Kochi", "visakhapatnam": "Visakhapatnam", "bhubaneswar": "Bhubaneswar", "guwahati": "Guwahati", "ludhiana": "Ludhiana",
          "मुंबई": "Mumbai", "दिल्ली": "Delhi", "पुणे": "Pune", "சென்னை": "Chennai"}
CITY_RE = re.compile(r"^(.*?)[\s\-]*(?<!\w)(" + "|".join(sorted(map(re.escape, CITIES), key=len, reverse=True)) + r")\W*$", re.I)
PLACE_RE = re.compile(r"\b(?:flat|house|h\.?\s?no|plot|door|shop|room|villa|floor|tower|building|apts?|apartments?|society|nagar|colony|gali|road|street|lane|cross|sector|makan|cross|park|enclave|vihar)\b|मकान|गली|नगर|நகர்|தெரு", re.I)
FILLER_RE = re.compile(r"\b(?:address|is|my|new|correct|deliver|send|come|to|at|the|hai|ghar|ka|ki|number|pata|sahi|wala|please|it|mera|naya|shifted|moved)\b|पता|घर|है|முகவரி", re.I)
ADDR_START = re.compile(r"(flat|house|h\.?\s?no|plot|door|shop|room|apt|block|building|#|[a-z]-?\d|\d)", re.I)


_WHEN = (r"(?:(?:please|pls|and|kindly)\s+)*(?:(?:deliver|come|bring|send|re-?deliver)\w*\s+(?:it\s+|there\s+)?)?(?:(?:on|by|in|at|the|this)\s+)*"
         r"(?:day after tomorrow|today|tomorrow|(?:mon|tues|wednes|thurs|fri|satur)day|kal|parso|aaj)(?:[\s,]+(?:in the |ko |the )?(?:morning|afternoon|evening|night|subah|dopahar|shaam))?")
TRAILING_DAY_RE = re.compile(rf"[\s.,;]+{_WHEN}(?:\s+(?:there|please|pls|only))*\W*$", re.I)


def landmark_in(text: str) -> str | None:
    return next((m[1].strip(" .।") for rx in LANDMARK_PATTERNS if (m := rx.match(text.strip(" .।")))), None)


def could_be_address(text: str) -> bool:
    """We asked for the address; is this one, or something else entirely ("tell me a joke")?"""
    return not text.rstrip().endswith("?") and bool(re.search(r"\d", text) or "," in text or PLACE_RE.search(text) or _has(text.lower(), ADDRESS_HINT))


def _parse_address(raw: str, p: Parsed) -> None:
    raw = raw.translate(everyday._DIGITS)
    if p.has_schedule:                                    # "..., 560038. Deliver tomorrow evening": the last part is not address
        raw = TRAILING_DAY_RE.sub("", raw)
    if re.search(r"\d", raw):
        raw = re.sub(r"(?<=\w)[\s.,;]+(landmark|pin ?code|pin)\s*(?:is\b|[:\-])\s*", r", \1 ", raw, flags=re.I)
    # "Flat 4B Rose Apts Bandra 400 050 near KFC": no commas, pincode anywhere
    loose = re.search(r"(?<![\d+])([1-9]\d{2}) ?(\d{3})(?!\d)", raw)
    if loose and PLACE_RE.search(raw) and not PIN_RE.search(raw):
        raw = f"{raw[:loose.start()].rstrip(' ,-')}, {loose[1]}{loose[2]}, {raw[loose.end():].lstrip(' ,-')}".strip(" ,") + ","
    if PLACE_RE.search(raw):
        raw = re.sub(r"(?<=[\w)])\s+(?=(?:near|opposite|opp\.?|behind|next to|beside)\s)", ", ", raw, flags=re.I)
    raw = re.sub(r"\b(opp|nr|no|st|apt|blk|flr|rd)\.\s*(?=\w)", r"\1 ", raw, flags=re.I)     # "opp. St Mary" is one place, not two sentences
    t = raw.lower()
    pin = None
    m = PIN_RE.search(raw)
    if m:
        pin = m.group(1)
    has_hint = _has(t, ADDRESS_HINT) or "," in raw
    # "12/4 Anna Salai, 600020" is an address; "Sorry, 400021 hai" only corrects the pincode
    bare = re.search(r"(?<!\d)[1-9]\d{5}(?!\d)", raw)
    pin_there = pin or (bare and "," in raw and (PLACE_RE.search(raw) or re.search(r"\d", raw.replace(bare[0], ""))))
    chatty = p.has_schedule and not (pin or PLACE_RE.search(raw) or _has(t, ADDRESS_HINT))
    if chatty or not (has_hint and (pin_there or raw.count(",") >= 2)):      # "ok, fine, come tomorrow evening" is not an address
        if pin:
            p.pincode_only = pin
        return
    seg = raw.split(":")[-1] if ":" in raw else raw
    # "pata galat hai, sahi hai makan no 12, ...": drop the talk before the address
    seg = re.sub(r"^(?:[^,\d]*\b(?:galat|wrong|incorrect|not correct|sahi hai|correct (?:address|one) is|new address is?)\b(?: hai)?[\s,.:]*)+", "", seg, flags=re.I) or seg
    sentences = [s for s in re.split(r"(?<=[.।!?])\s+", seg) if s.strip()]
    seg = next((s for s in reversed(sentences) if "," in s), sentences[-1] if sentences else seg)
    parts = [x.strip(" .।") for x in seg.split(",") if x.strip(" .।")]
    line, landmark = [], None
    for part in parts:
        pm = PIN_RE.fullmatch(part.strip()) or re.fullmatch(r"(\d{5,7})", part.strip())
        if pm:
            pin = pm.group(1)
            continue
        tail = re.fullmatch(r"(.*\D)[\s\-–]+(\d{5,6})", part)          # "Mumbai 400050", "near KFC 400050"
        if tail:
            pin, part = tail[2], tail[1].strip(" -–")
        lm = next((lp.match(part) for lp in LANDMARK_PATTERNS if lp.match(part)), None)
        if lm and landmark is None:
            landmark = lm.group(1).strip()
            continue
        line.append(part)
    if line:
        first = ADDR_START.search(line[0])
        if first and FILLER_RE.search(line[0][:first.start()]):      # "my new address is Flat 3", not "Villa 12"
            line[0] = line[0][first.start():]
        town = CITY_RE.match(line[-1]) if len(line) > 1 or len(line[-1].split()) > 3 else None
        if town:                                 # the city has its own field
            p.address["city"] = CITIES[town[2].lower()]
            line[-1:] = [town[1].strip(" -")] if town[1].strip(" -") else []
        p.address["line1"] = ", ".join(line)
    if landmark:
        p.address["landmark"] = landmark
    if pin:
        p.address["pincode"] = pin
