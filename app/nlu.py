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
    return any(re.search(rf"(?<![a-z\u0900-\u097F]){re.escape(w)}(?![a-z\u0900-\u097F])", text) for w in words)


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

REFUSE = ["never ordered", "not ordered", "didn't order", "did not order", "didnt order", "ordered by mistake", "order by mistake", "galti se order", "changed my mind", "stop the delivery", "stop delivery", "stop the order", "don't want",
          "do not want", "dont want", "no longer want", "not needed", "cancel", "return it", "send it back",
          "take it back", "order hi nahi", "order nahi kiya", "nahi chahiye", "nahin chahiye", "wapas le",
          "wapas bhej", "mat bhejo", "नहीं चाहिए", "वापस ले", "ऑर्डर नहीं", "आर्डर नहीं", "रद्द", "कैंसल",
          "ஆர்டர் செய்யவில்லை", "வேண்டாம்", "ரத்து", "திருப்பி அனுப்"]

PREPAID = ["online", "upi", "prepaid", "pay now", "payment link", "pay link", "paytm", "gpay", "phonepe",
           "card", "no cash", "cash nahi", "cash nahin", "didn't have cash", "did not have cash", "don't have cash", "do not have cash", "pay kar",
           "ऑनलाइन", "भुगतान", "नकद नहीं", "कैश नहीं", "यूपीआई", "ஆன்லைன்", "செலுத்த", "பணம் இல்லை", "யுபிஐ"]

OFFTOPIC = ["match", "cricket", "score", "recommend", "weather", "movie", "song", "joke", "news", "ipl",
            "मैच", "क्रिकेट", "मौसम", "மேட்ச்", "கிரிக்கெட்", "வானிலை", "who are you", "tum kaun"]

YES = ["yes", "yess", "yea", "haanji", "yeah", "yep", "yup", "correct", "confirm", "confirmed", "ok", "okay", "sure", "right", "fine", "perfect", "sounds good", "works",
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
    day_of_month: int | None = None
    month: int | None = None
    next_week: bool = False           # "next Friday", said on a Friday
    any_time: bool = False            # "anytime", "asap": the first slot we have is fine
    not_day: bool = False             # "not today": a day or slot was ruled out
    want: bool = False                # "don't cancel, I want it"
    help: bool = False                # asks for a person
    issue: str | None = None          # needs a person: already_received / already_paid / wrong_person / wrong_item
    question: str | None = None       # identity / status / amount / missed_visit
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
                  "stop sending", "stop messages", "मैसेज मत", "संदेश मत", "संदेश बंद", "मैसेज बंद", "भेजना बंद",
                  "அனுப்ப வேண்டாம்", "செய்தி வேண்டாம்", "நிறுத்து"]


def is_stop(text: str) -> bool:
    t = re.sub(r"[^\w\s\u0900-\u097F\u0B80-\u0BFF']", "", text.strip().lower()).strip()
    if t in STOP_WORDS or any(ph in t for ph in OPTOUT_PHRASES):
        return True
    words = t.split()
    return bool(words) and words[0] == "stop" and len(words) <= 4 and not any(
        w in words for w in ("wasting", "calling", "lying", "it", "delivery", "order", "parcel"))


# ---- meaning that single words get wrong ------------------------------------
_DAY = (r"(?:today|tonight|tomorrow|tmrw|monday|tuesday|wednesday|thursday|friday|saturday|sunday|day after tomorrow"
        r"|morning|afternoon|evening|night)")
_DAYS = rf"{_DAY}(?:\s+(?:morning|afternoon|evening|night))?"
_HD = r"(?:aaj|kal|parso|parson|subah|dopahar|shaam)"
_HI = r"(?:आज|कल|परसों|सुबह|दोपहर|शाम)"
# "not today", "I'm busy tomorrow", "kal mat aana", "kal bhi koi nahi aaya": days the customer rules out
NOT_DAY = [
    rf"\b(?:not|isn't|is not)\s+(?:(?:on|in|at|for|this|the)\s+)*{_DAYS}\b",
    rf"(?:don'?t|do not|can'?t|cannot|won'?t)\s+(?:be\s+)?(?:come|deliver|send|want|make|do|available|home|there|at home|take)?\s*"
    rf"(?:it|this|the delivery|delivery)?\s*(?:(?:on|in|at|for|this|the)\s+)*{_DAYS}\b",
    rf"\b(?:not (?:available|at home|home|free|there|in town)|busy|away|unavailable|out|out of town)\s+"
    rf"(?:(?:on|in|at|for|this|the)\s+)*{_DAYS}\b",
    rf"\b{_HD}(?:\s+(?:subah|dopahar|shaam|ghar|pe|par|mein|main|bhi|koi|ko|kyun|kyon|available))*\s+(?:nahi|nahin|mat|busy)\b(?!\s+toh?\b)",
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
WANT_RE = re.compile(r"\bi (?:still |do |really )?(?:want|need) (?:it|this|my|the (?:order|parcel))\b|\b(?:send|deliver) (?:it|again)\b"
                     r"|\btry again\b|\bbhej (?:do|dijiye|dena)\b|भेज (?:दो|दीजिए)")
CASH_RE = re.compile(r"(?:don'?t|do not|can'?t|cannot|won'?t|not)\s+(?:want to\s+)?(?:pay\s+)?(?:by\s+|via\s+)?(?:online|upi|card)"
                     r"|\b(?:online|upi)\s+(?:payment\s+)?(?:nahi|nahin|mat)\b|ऑनलाइन\s+(?:भुगतान\s+)?नहीं|ஆன்லைன்\s+வேண்டாம்")
NOT_OK_RE = re.compile(
    r"\bnot\s+(?:at all\s+)?(?:ok|okay|right|correct|fine|good|confirm\w*|yes)\b|\b(?:isn'?t|don'?t|do not)\s+(?:right|correct|ok|confirm)\b"
    r"|\b(?:theek|thik|sahi|ok|confirm)\s+(?:nahi|nahin|mat)\b|(?:ठीक|सही)\s+नहीं|சரி\s*(?:இல்லை|யில்லை)|சரியில்லை"
    r"|(?:don'?t|do not) (?:come|deliver|send)\b|\bmat (?:aana|aao|bhej\w*)\b|(?:n'?t|not) work\w*|मत (?:आना|भेज)"
    r"|\b(?:wait|hold on|ruko|rukiye|ek minute)\b|रुको|रुकिए")
UNSURE_RE = re.compile(r"\bnot (?:so |very )?sure\b|\bmaybe\b|\bpata nahi\b|पता नहीं|\bright now\b")
NO_PROBLEM_RE = re.compile(r"\bno (?:problem|issues?|worries)\b|\b(?:koi )?(?:dikkat|problem|baat) nahi\b|कोई (?:बात|दिक्कत) नहीं")
HELP_RE = re.compile(
    r"^\W*help(?: me)?\W*$|\b(?:talk|speak|connect|chat)\b.{0,12}\b(?:human|person|agent|someone|somebody|executive|manager|support|customer care)\b"
    r"|\b(?:real person|human agent|customer care|support number|helpline)\b|\bcall (?:me|karo|kijiye|kariye)\b|\b(?:kisi|insaan|aadmi) se baat\b"
    r"|\bpick (?:it|this|the \w+|my \w+)? ?up\b|किसी से बात|कॉल (?:करो|करें|कीजिए)|மனிதரிடம் பேச|அழையுங்கள்")
NOT_RECEIVED_RE = re.compile(r"(?:n'?t|not|never|nahi|nahin)\s+(?:yet\s+)?(?:receive|get|got|mila|mili)|नहीं मिला|கிடைக்கவில்லை")
ISSUES = [
    ("already_received", r"\balready (?:received|got|delivered|have it)\b|\b(?:received|got) (?:my|the) (?:order|parcel|package|delivery)\b|\bi (?:have )?received it\b"
                         r"|\bmil (?:gaya|gayi|chuka|chuki)\b|मिल (?:गया|गई|चुका)|கிடைத்து\s?விட்டது"),
    ("already_paid", r"\balready paid\b|\bpaid (?:already|online)\b|\bpayment (?:is )?(?:already )?(?:done|made)\b|\bpay(?:ment)? kar (?:diya|chuka|chuki)\b"
                     r"|भुगतान कर (?:दिया|चुका)|(?:பணம்|ஏற்கனவே) செலுத்திவிட்டேன்"),
    ("wrong_person", r"\bwrong (?:number|person)\b|\bnot my (?:order|parcel|package)\b|\b(?:galat|wrong) number\b|गलत नंबर|தவறான எண்"),
    ("payment_link", r"\blink\b.{0,20}\b(?:not|nahi|expired|broken|error)\b|(?:can'?t|cannot|not able to|unable to)\s+(?:open|pay|use)\b.{0,12}\blink\b"),
    ("wrong_item", r"\b(?:box|parcel|package|packet) (?:was |is )?(?:already )?(?:open|opened|torn|tampered)\b|\b(?:damaged|defective|broken|replacement|wrong (?:item|product|size))\b|टूटा|உடைந்த"),
]
QUESTIONS = [
    ("identity", r"\bwho (?:are|r) (?:you|u)\b|\bwho is this\b|\bscam\b|\bfraud\b|\bspam\b|\b(?:tum|aap) kaun\b|\bkaun bol\b|आप कौन|நீங்கள் யார்"),
    ("missed_visit", r"\b(?:nobody|no one|noone|no body) (?:came|called|visited|rang)\b|\b(?:courier|driver|delivery boy|delivery guy|he)\b.{0,12}\b(?:lying|lied|never came|didn'?t come|did not come)\b"
                     r"|\bi was (?:at )?home\b|\bkoi (?:nahi|nahin) (?:aaya|aya)\b|कोई नहीं आया|யாரும் வரவில்லை"),
    ("amount", r"\bhow much\b|\bkitn[ae] (?:paise|paisa|cash|rupa\w*|dena)\b|कितन[ेा] (?:पैसे|रुपये)|எவ்வளவு"),
    ("status", r"\bwhere(?: is|'s|s)\b.{0,20}\b(?:order|parcel|package|delivery|it)\b|\b(?:order|parcel|package) (?:kahan|kaha)\b|\bwhen (?:will|are) (?:you|it|my)\b"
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
NEW_ADDR_RE = re.compile(r"\b(?:to|at) my (?:office|work|workplace|shop|parents|friend|sister|brother)\b|\b(?:different|another|new|other|change(?: the| my)?|update(?: the| my)?) address\b"
                         r"|\b(?:office|dukaan) (?:pe|par|mein) (?:de|bhej|deliver)|\baddress (?:change|badal)|\baddress (?:is |was |hai )?(?:not (?:correct|right)|wrong|incorrect|galat)\b|\bwrong address\b|पता बदल|முகவரி(?:யை)? மாற்ற")
FAR_RE = re.compile(r"\b(?:in|after|for)\s+(?:a|an|one|two|three|few|a few|\d+)\s+(?:weeks?|months?)\b|\bnext (?:week|month|year)\b|\bafter new year\b"
                    r"|\b\d+ (?:weeks?|months?) (?:later|baad)\b|\b(?:agle|ek|do|\d+) (?:hafte|mahine)\b|अगले (?:हफ्ते|महीने)|அடுத்த (?:வாரம்|மாதம்)")
ANY_RE = re.compile(r"\bany\s?time\b|\bwhenever\b|\ball day\b|\bwhole day\b|\bkabhi bhi\b|\basap\b|\bright now\b|\bimmediately\b|\bas soon as\b|\bjaldi\b"
                    r"|\bin (?:an?|\d+) (?:hours?|hrs?)\b|कभी भी|जल्दी|எப்போது வேண்டுமானாலும்")
# "no cash right now, come tomorrow": a reason, not a request to pay online or to come right now
NO_CASH_RE = re.compile(r"(?:\b(?:no|don'?t have|do not have|didn'?t have|did not have) (?:any |the )?cash|\bcash (?:nahi|nahin)(?: hai| tha)?)"
                        r"(?: (?:right now|now|today|abhi|aaj|with me))*")
BRAND_WORD_RE = re.compile(r"\bbewakoof(?:\.com|'s)?\s+(?=order|parcel|package|delivery|product|t-?shirt|item|se\b|ka\b|wala)|(?<=from )bewakoof\b|(?<=my )bewakoof\b")
THUMBS_UP = re.compile(r"^[\s\U0001F3FB-\U0001F3FF\uFE0F]*[👍✅👌🆗🙏][\s👍✅👌🆗🙏\U0001F3FB-\U0001F3FF\uFE0F]*$")


def _first(pairs, t: str) -> str | None:
    return next((name for name, rx in pairs if re.search(rx, t)), None)


def parse(text: str, lang_hint: str | None = None) -> Parsed:
    raw = text.strip()
    t = BRAND_WORD_RE.sub(" ", raw.lower().replace("\u2019", "'"))
    t = GREETING_RE.sub(" ", t)
    p = Parsed(lang=detect_language(raw, lang_hint))
    p.stop = is_stop(raw)
    p.abuse = _has(t, ABUSE)
    p.question = _first(QUESTIONS, t)
    t, ruled_out = NOT_DAY_RE.subn(" ", t)      # what is left is what the customer does want
    p.not_day = bool(ruled_out)
    p.discount = _has(t, DISCOUNT) or bool(re.search(r"\d+\s*%", t))
    keep = bool(KEEP_RE.search(t))
    cash = bool(CASH_RE.search(t))
    p.refuse = _has(t, REFUSE) and not keep and not cash
    p.prepaid = _has(t, PREPAID) and not cash
    p.want = keep or cash or (bool(WANT_RE.search(t)) and not p.refuse)
    if not NOT_RECEIVED_RE.search(t):
        p.issue = _first(ISSUES, t)
    p.notes = [note for note, rx in NOTES if re.search(rx, t)]
    p.help = bool(HELP_RE.search(t)) and not p.notes
    p.same_address = bool(SAME_ADDR_RE.search(t))
    p.new_address = bool(NEW_ADDR_RE.search(t))
    p.offtopic = _has(t, OFFTOPIC)
    no_cash = NO_CASH_RE.sub(" ", t)
    _parse_schedule(no_cash, p)
    if p.prepaid and p.has_schedule and not _has(no_cash, PREPAID):
        p.prepaid = False                       # they will have cash on that day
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
    said_no = _word(plain, NO) or _has(plain, [w for w in NO if not w.isascii()])
    said_yes = (_word(plain, YES) or _has(plain, [w for w in YES if not w.isascii()]) or plain != t
                or t.strip(" .!") in ("k", "kk", "y", "hn", "hmm ok") or bool(THUMBS_UP.match(raw)))
    not_ok = bool(NOT_OK_RE.search(plain))
    # A booking or a return hangs on this, so anything mixed or unsure is not a yes.
    p.yes = short and said_yes and not said_no and not t.rstrip().endswith("?") and not not_ok and not UNSURE_RE.search(plain)
    p.no = short and not p.yes and (not_ok or (said_no and not said_yes))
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
CLOCK_RE = re.compile(rf"(?<!\d){_H}\s*(?:{_MER}|baje|बजे|மணி|o'?clock)")
NEAR_RE = re.compile(rf"\b(not before|at|after|before|by|around|till|until|from|post)\s+{_H}(?![\d:/])"
                     r"(?!\s*(?:st|nd|rd|th|days?|din|weeks?|months?|hours?|hrs?|min\w*|flat|floor|cross|main|-|/)\b)" rf"(?!\s*{_MONTH})")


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
    if h is None:
        return None
    if re.search(r"\b(?:before|by|till|until)\s+\d", t) and "not before" not in t or re.search(r"(?:se pehle|तक|से पहले)", t):
        h -= 1
    return "morning" if h < 12 else "afternoon" if h < 16 else "evening"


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
             or re.search(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?![\d/])", t)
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
    p.any_time = p.slot is None and p.question != "missed_visit" and bool(ANY_RE.search(t))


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
        tail = re.fullmatch(r"(.*\D)[\s\-–]+(\d{6})", part)          # "Mumbai 400050", "near KFC 400050"
        if tail:
            pin, part = tail[2], tail[1].strip(" -–")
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
