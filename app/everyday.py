"""How people really say things: "after breakfast", "7 ke baad", "send the link", "yes, but let me ask my wife".

Two jobs, both plain rules:
- `plain_words` rewrites indirect wording into the words the parser already knows.
- `clear_yes` decides whether a message is an agreement with nothing else hanging on it. A courier trip or a return
  depends on that answer, so a yes with a doubt, a condition or an unread remark is not one: we ask again instead.
"""
from __future__ import annotations

import difflib
import re

_LEAVE = r"(?:ghar|office|kaam|college|duty|daftar|दफ्तर|ऑफिस|ऑफ़िस|काम|कॉलेज)"
_REWRITE = [(re.compile(rx), to) for rx, to in [
    # before noon
    (r"\b(?:dopahar|dopehar|afternoon|noon) se (?:pehle|pahle)\b|\bbefore (?:the )?afternoon\b|दोपहर से पहले|மதிய\S* முன்\S*", " morning "),
    (r"\baftr\b", "after"), (r"(?<!\d)(1[0-2]|[1-9])([0-5]\d) ?([ap]\.?m)\b", r"\1:\2 \3"),
    (r"^\W*that'?s (?:it|the one)\W*$", "yes"), (r"\byes,? i'?m sure\b", "yes"),
    # meals
    (r"\b(?:before|se pehle) (?:breakfast)\b|\b(?:after|around|at|by|during|post)?\s*breakfast(?: ?time)?\b|\bna+sht[ae]?\b|\bnashta\b|नाश्त[ेा]|காலை உணவு", " morning "),
    (r"\b(?:lunch|lanch)(?: ?(?:time|break|hour))?\b|(?<!\S)लंच(?!\S)|दोपहर के खाने|சாப்பாட்டு நேர\S*|மதிய உணவு", " afternoon "),
    (r"\b(?:dinner|supper)(?: ?time)?\b|(?<!\S)डिनर(?!\S)|रात के खाने|\bsun ?set\b", " evening "),
    # work and college
    (r"\b(?:before (?:i (?:leave|go)(?: for)?|leaving(?: for)?|going to)?\s*(?:my )?(?:work|office|college))\b"
     rf"|{_LEAVE} (?:se )?(?:nikalne|jaane|jane|निकलने|जाने) (?:se|के|से) (?:pehle|pahle|पहले)", " morning "),
    (r"\b(?:once|when|after|as soon as) i(?:'m| am| get| come| reach)?\s*(?:back|home|done|finish|return|leave)?\s*(?:home )?(?:from |with )?(?:my )?(?:work|office|college)\b"
     r"|\b(?:after|post) (?:my )?(?:office|work|college|duty)(?: hours)?\b|\b(?:back|home) from (?:work|office)\b"
     rf"|{_LEAVE} (?:se|ke|से|के) (?:(?:chh?ut|aa|laut|wapas|nikal|छूट|आ|लौट|वापस)\S*\s*)?(?:(?:ke|kar|के|कर|ne|ने)\s*)*(?:hi |ही )?(?:baad|bad|बाद)?(?= |,|$)(?<!se)(?<!ke)(?<!से)(?<!के)"
     r"|(?:ஆபீஸ்|ஆஃபீஸ்|வேலை|அலுவலகம்) முடி\S*|\boffice mudin?j\w*", " evening "),
    # spellings
    (r"\b(?:sav?ere|sawere|savera)\b|सवेरे|मॉर्निंग|காலைல|காலையில|\bkaa?la[iy](?:la|le)?\b", " morning "),
    (r"\b(?:dopehar|dopeher|dupahar|dupeher|dopahr)\b|आफ्टरनून|மதிய\S*|மத்தியான\S*|மத்யான\S*|\bmadh?iy?am\b|\bmathiyam\b|\bmaththiyanam\b", " afternoon "),
    (r"\b(?:saa?m ko|shaamko|saanjh|evng?|eveng|evenin)\b|इवनिंग|सांझ|சாயங்கால\S*|சாயந்தர\S*|சாயந்திர\S*|ஈவினிங்\S*|\bsaa?ya[nm](?:g|dh|th)aa?(?:la|ra)m\b", " evening "),
    (r"\bthis (afternoon|evening)\b", r" today \1 "),
    (r"\bsame day\b", " today "), (r"\bfirst thing (?:in the morning )?(tomorrow|today)\b|\b(tomorrow|today),? first thing\b", r" \1\2 morning "), (r"टुमारो|टूमारो", " कल "),
    (r"\b(som|mangal|budh|guru|shukra|shani|ravi)[vw]aa?r\b", r"\1var"), (r"\bbudh(?: ko)?\b(?!var)", "budhvar"), (r"\bravivar\b", "sunday"),
    (r"\b(?:do|two|rendu|2) (?:din|naal) (?:ke )?(?:baad|bad|kalich+u|kazhich+u)\b|\bafter two days\b|दो दिन (?:के )?बाद|இரண்டு நாள் கழித்து", " in 2 days "),
    (r"\b(?:teen|three|moonu|3) (?:din|naal) (?:ke )?(?:baad|bad|kalich+u|kazhich+u)\b|\bafter three days\b|तीन दिन (?:के )?बाद|மூன்று நாள் கழித்து", " in 3 days "),
    (r"\bin two days\b", "in 2 days"), (r"\bin three days\b", "in 3 days"),
    (r"நாளன்னைக்கு|நாளை மறு ?நாள்|நாளைக்கு அடுத்த நாள்|\bnaala?i marunaal\b|\bnaalannaiki?\b", " parso "), (r"நாளைக்கு", "நாளை"), (r"இன்னைக்க\S*|இன்னிக்க\S*", "இன்று"),
    (r"\bjumm?era+t\b|\bbrihaspati?v[aa]+r\b|बृहस्पतिवार|वीरवार|\bvi[yv]a+[zl]h?a?k?\S*mai\b", "thursday"), (r"\bjumm?a\b|\bvelli ?k\S*mai\b", "friday"), (r"\bbudha?n ?k\S*mai\b", "wednesday"),
    (r"\bsani ?k\S*mai\b", "saturday"), (r"\bthingal? ?k\S*mai\b", "monday"), (r"\bsevva+i? ?k\S*mai\b", "tuesday"),
    # a bare hour with an Indian "after / around / by"
    (r"(?<![\d/.-])(1[0-2]|[1-9])(?::\d\d)? ?(?:ke|के) (?:baad|bad|बाद)(?!\w)", r"after \1 "),
    (r"(?<![\d/.-])(1[0-2]|[1-9])(?::\d\d)? ?(?:ke|के) (?:aa?s ?paa?s|kareeb|आसपास|आस-पास|क़?रीब)(?!\w)", r"around \1 "),
    (r"(?<![\d/.-])(1[0-2]|[1-9])(?::\d\d)? (?:se pehle|से पहले)(?!\w)", r"before \1 "),
    (r"\bsay (1[0-2]|[1-9])(?!\d)(?=\W*$)", r"at \1"),
]]
_DIGITS = str.maketrans("०१२३४५६७८९௦௧௨௩௪௫௬௭௮௯", "01234567890123456789")

_DAY = (r"(?:today|tomorrow|tmrw|day after tomorrow|(?:mon|tues|wednes|thurs|fri|satur|sun)day|aaj|kal|parso|somvar|mangalvar|budhvar|budhwar|guruvar|shukravar|shanivar"
        r"|आज|कल|परसों|सोमवार|मंगलवार|बुधवार|गुरुवार|शुक्रवार|शनिवार)")
# "I'm travelling till Wednesday, Thursday is good": Wednesday is the reason, not the request
_REASON_DAY_RE = re.compile(rf"\b(?:till|until|upto|up to|(?:back|return\w*|reach\w*|wapas) (?:home |in town )?(?:on|by)?)\s+(?:the )?(?:{_DAY}|\d{{1,2}}(?:st|nd|rd|th))(?!\w)(?: (?:morning|afternoon|evening|night))?|{_DAY}\s+(?:tak|तक)(?!\w)"
                            rf"|\b(?:salary|money|cash|pay)\b[^,.]{{0,20}}\b(?:on|by)\s+{_DAY}(?!\w)")
_ANY_DAY_RE = re.compile(rf"(?<!\w)(?:{_DAY}|\d{{1,2}}(?:st|nd|rd|th))(?!\w)")
_TYPO_FIX = ("tuesday", "wednesday", "thursday", "saturday", "tomorrow", "morning", "afternoon", "evening")
_NOT_TYPOS = {"mourning", "evenings", "mornings", "afternoons", "warning", "yesterday"}


def _fix_typo(m: re.Match) -> str:
    """"tuseday mornig": close to exactly one day or slot name."""
    w = m[0]
    return w if w in _TYPO_FIX or w in _NOT_TYPOS else next(iter(difflib.get_close_matches(w, _TYPO_FIX, 1, 0.86)), w)


def plain_words(t: str) -> str:
    t = re.sub(r"\b[a-z]{6,10}\b", _fix_typo, t.translate(_DIGITS))
    for rx, to in _REWRITE:
        t = rx.sub(to, t)
    t = re.sub(rf"\bif (?:it'?s|it is) not ({_DAY}(?: (?:morning|afternoon|evening))?)\b.*$", r"only \1", t)      # "..., I don't want it"
    now = re.sub(r"\babhi\b|अभी", " ", t)
    if now != t and _ANY_DAY_RE.search(now):              # "abhi bahar hu, budhwar ko aana": now is not the day
        t = now
    rest = _REASON_DAY_RE.sub(" ", t)
    return rest if rest != t and _ANY_DAY_RE.search(rest) else t


PREPAID_RE = re.compile(
    r"(?<!map )(?<!location )\blink (?:bhej|send|share|de do|dedo|do\b)|\b(?:send|share|give|bhejo|bhej do)\b(?! \w* ?(?:map|location)).{0,14}\blink\b|\b(?:scan|scanner|qr)\b|\bdigital(?:ly)?\b"
    r"|\b(?:pay\w*|settle|clear)\b.{0,25}\b(?:in advance|before(?:hand)?|from my (?:phone|mobile|bank)|on my phone)\b|\b(?:bank|money|net ?banking|neft|imps) ?transfer\b|\btransfer (?:it|the (?:money|amount))\b|\bnet ?banking\b"
    r"|\b(?:bank|payment) app\b|\b(?:phone|mobile|account) se (?:hi )?(?:kar|de|bhej|pay)\w*|\bgoogle pay\b|\bphone ?pe (?:kar|se|pe)\w*"
    r"|(?:मोबाइल|फोन|खाते) से (?:भेज|दे|कर)|गूगल पे|फोन ?पे से|(?:पेमेंट|भुगतान).{0,8}लिंक|लिंक (?:भेज|दे)|स्कैन|ஸ்கேன்|ஆன்லைனில|\bscan\w*\b|லிங்க்|ஜிபே|போன்ல (?:அனுப்ப|கட்ட|பே)")
REFUSE_RE = re.compile(
    r"\b(?:don'?t|do not) remember (?:ordering|buying|placing)\b|\breturn karn?a\b|\b(?:koi )?(?:zaru+rat|jaru+rat) (?:nahi|nahin)\b|\b(?:don'?t|dont|do not) need it\b|(?:नहीं|ना) रखना|ज़?रूरत नहीं"
    r"|(?:கேன்சல்|கான்சல்)|திரு(?:ம்ப|ப்பி) எடுத்து|வேணாங்க|வேணாம்னு(?! சொல்ல)|"
    r"\bnot (?:at all )?interested\b(?! in (?:your|the) offer)|\bno (?:longer )?(?:interest|use for|need for)\b|\b(?:don'?t|do not) need (?:it|this|the (?:order|parcel))\b"
    r"|\breturn (?:it |this |the (?:order|parcel) )?to (?:the )?(?:seller|sender|shop|store|brand)\b|^\W*(?:please |pls )?return(?: it| please| pls| karo| kar do)?\W*$"
    r"|\b(?:bought|got|purchased|picked up|found) (?:it|one|this|the same(?: thing| one)?|another(?: one)?)\b.{0,18}\b(?:from|at|in|elsewhere|locally)\b|\balready (?:got|bought) (?:me |us )?(?:one|another)\b"
    r"|\b(?:haven'?t|have not|hasn'?t|didn'?t|did not|never) (?:\w+ )?(?:order(?:ed)?|buy|bought|purchased?)\b|\b(?:nobody|no ?one|none of us)\b.{0,22}\b(?:ordered|bought|purchased)\b"
    r"|\b(?:mang(?:a|wa)ya|order kiya|order kara) (?:hi )?(?:nahi|nahin)\b|\b(?:kuch|kuchh) (?:nahi|nahin) (?:mang(?:a|wa)ya|order)\b|\b(?:dukaa?n|market|bazaa?r) se (?:le|kharid) (?:liya|li)\b"
    r"|\b(?:nahi|nahin) (?:mang(?:a|wa)ya|chaiye|chahie)\b|(?:मंगाया|मंगवाया) (?:ही )?नहीं|नहीं (?:मंगाया|मंगवाया)|(?:दुकान|बाज़?ार) से (?:ले|खरीद) लिया|வேணாம்|(?:ஆர்டர்|புக்) (?:பண்ணல|பண்ணவே இல்ல|செய்யல)|\bvenaam?\b|தேவை ?(?:யில்ல|இல்ல|யில்லை)|அனுப்பியவரு\S* (?:கொடு|அனுப்பு)|(?:கடை|மார்க்கெட்)\S* வாங்கி|कैं?सिल|कैंसिल|वापस (?:भेज|कर)|लौटा (?:दो|दीजिए|देना)|\b(?:la+uta|wapa+s) (?:do|dena|dijiye|kar|bhej)\w*|\bback to (?:the )?(?:sender|seller)\b|\b(?:hand|give) it (?:over |back )?to the (?:sender|seller)\b|\bno idea about this (?:parcel|order)\b|\bfound the same\b.{0,25}\bcheaper\b|\border pannala\b")
STOP_EXTRA_RE = re.compile(r"\b(?:mess?age|msg|sms)\w*\b.{0,60}\bband kar\w*|बंद कर\S*.{0,8}(?:मैसेज|मेसेज|संदेश)|(?:மெசே\S+|செய்தி\S*) பண்ணாதீ|நம்பரை எடு|\bstop pannu\w*|\bm(?:es|s)s?a?ge? (?:anup|panna)\w*(?:adh|dh|th)\w*|"
    r"^\W*(?:(?:pls|please|plz|just|ok|bas|now|kindly|hello|hi)\W+)*(?:stop|स्टॉप|ஸ்டாப்)(?:\W+(?:it|this|now|pls|please|plz|sir|yaar|करो|करें|பண்ணுங்க))*\W*$|\b(?:ye|yeh|yah) sab band kar\w*"
    r"|(?:मैसेज|मेसेज|संदेश|\b(?:messages?|msgs?|sms))\S*.{0,12}(?:भेजना|bhejna|bhejne)?.{0,6}(?:रोक|\brok|मत भेज|\bmat bhej)\w*|\bget rid of my (?:number|contact)\b|\b(?:don'?t|do not) (?:wish|want) to (?:receive|get|hear)\b.{0,18}\b(?:any ?more|more of|messages?|from you)\b"
    r"|(?:மெசே[ஜஜ்]\S*|செய்தி\S*|மேசேஜ்\S*).{0,22}(?:அனுப்பாதீ|அனுப்பாத|வேண்டாம்|நிறுத்த)|தொடர்பு கொள்ள (?:வேண்டா|கூடா)|\bmess?age\w* (?:panna|anupa|anuppa)(?:adh|dh|d|th)\w*|\bnumber\b.{0,14}\blist\b.{0,16}\b(?:eduth|edu|remove|nikal|nikaal|hata)\w*"
    r"|\b(?:mera|mere|hamara|apna) (?:number|no|contact)\b.{0,14}\b(?:hata|nikal|delete|remove)\w*|मेरा (?:नंबर|नम्बर) .{0,14}(?:हटा|निकाल|डिलीट)|என் (?:நம்பரை|எண்ணை) (?:நீக்|எடு)")

# ---- a clear yes -----------------------------------------------------------
# Not now, not sure, on a condition, or somebody else decides.
DOUBT_RE = re.compile(
    r"\bmat (?:kar|bhej|aa|la)\w*|मत (?:कर|भेज|आ)\S*|\bcourt\b|\b(?:not (?:now|yet|today)|later|hopefully|probably|perhaps|maybe|may be|might|unless|if|depends|provided|shaa?yad|agar)\b|\bonly (?:when|after|once)\b"
    r"|\blet (?:me|us)\b|\blet'?s (?:see|wait|discuss)\b|\b(?:will|i'?ll|shall|have to|need to|want to|going to|gonna) (?:\w+ )?(?:think|ask|check|see|decide|discuss|tell|let you|inform|get back|confirm|reply|revert|update|talk|speak)\b"
    r"|\b(?:get|revert) back\b|\b(?:ask|talk to|speak to|check with) my\b|\b(?:decide|discuss|think)\b|\bsome ?(?:other )?time\b|\b(?:busy|in a meeting|hold on|wait|ruko|rukiye|rukna)\b|\b(?:a|one|two|five|ek|do|\d+|oru) (?:\w+ )?(?:sec\w*|min\w*|nimish\w*|moment)\b"
    r"|\bsoch\w*|\bp(?:oo|u)ch+h?(?:ke|kar|na|ta|ti|\b)\w*|\bba+d (?:me|mein)\b|\bba+t karni\b|\bdekh(?:te|ta|ti|enge|unga|ungi)\b|\bbata(?:ta|ti|unga|ungi|enge|te)\b|\b(?:abhi|ippo|ipo) (?:nahi|nahin|illa)\b|\bjab (?:main|mai|hum)\b"
    r"|\b(?:yosi\w*|paa?r?kk?a?lam|kett?u|aprom|apram|appuram|solren|solluren)\b|\bnever said\b|\bwho said\b|\bwhen did\b|\bwhy (?:should|not cancel)\b|\b(?:didn'?t|did not|haven'?t) (?:say|said|confirm\w*|agree)\b"
    r"|\b(?:don'?t|do not|can'?t|cannot|cant|won'?t)\W*$|\bcan'?t\b|\bcant\b|\bfraud\b|\bwhat is this\b|\bneed help\b|\b(?:will|can) you help\b|\b(?:send|give|share|bhejo|need) .{0,8}details\b|\bdetails (?:bhej|do\b|de)\w*|\bba+t kar\w*"
    r"|सोच|पूछ|बाद में|शायद|अगर|देख(?:ते|ता|ती|ेंगे)|बता(?:ता|ती|ऊ|ते|एंगे)|व्यस्त|अभी नहीं|रुक|एक मिनट|பார்க்கலாம்|பாக்கலாம்|யோசி|கேட்டு|அப்புறம்|இருங்க(?!\S)|நிமிஷ|பிறகு சொல்|(?:வந்தா|இருந்தா)(?:ல்)?(?!\S)")
_BUT_RE = re.compile(r"\b(?:but|lekin|par|magar|aa?na|aanaa?l)\b(?! se\b)|लेकिन|(?<!\S)पर(?!\S)|मगर|(?<!\S)ஆனா(?:ல்)?(?!\S)")

_AFFIRM = set("""final surely okie dokie कन्फर्म फाइनल ஆகட்டும் சரிம்மா confirmed pucca yes yess yea yeah yeh yep yup yaa ya s y k kk ok okay okk okie okey sure right correct confirm confirmed fine perfect absolutely definitely certainly exactly works
 haan haa han ha hn hnn haanji hanji sahi theek thik thk tik bilkul ji jee pakka pakki chalega badhiya done super np agreed great good cool alright
 sari seri aam aama aamaa aamam amanga aamanga kandippa kandipa proceed
 हाँ हां हा हाँजी जी सही ठीक ठिक बिल्कुल बिलकुल यस येस ओके पक्का चलेगा डन हओ
 ஆம் ஆமா ஆமாம் ஆமாங்க சரி சரிங்க சரிதான் ஓகே யெஸ் கண்டிப்பா கண்டிப்பாக நிச்சயமாக""".split())
_GO = set("""pannunga panunga varalaam வரலாம் bhijwao mangwa needful book lock arrange schedule fix go ahead kardo krdo kar karo kr karna kijiye kijiyega bhej bhejo bhejna bhejiye bhejdo bhijwa send deliver bring come aao aana aaiye aajao jaiye potrunga
 pannunga pannidunga panniko podunga anupunga anuppunga vaanga vanga
 कर कीजिए करो बुक भेज भेजो भेजना भिजवा आइए आना लिख
 பண்ணுங்க பண்ணிடுங்க அனுப்புங்க அனுப்பிடுங்க வாங்க போடுங்க போட்டுடுங்க புக் செஞ்சிடுங்க பண்ணிடுங்கள் அனுப்புங்கள் செய்யுங்கள்""".split())
_FILLER = set("""back take sure switch it one lauta wapis लौटा लो கேன்சல் திருப்பி திரும்ப எடுத்துக்கோங்க கரெக்ட் அதான் அப்படியே இப்போ पता கட்ட chalo set side from yahi yehi rahega rahegi raho that time thing bas aise hi main mai karta karti hu hoon hun ekdum ek dum bataya samjhe phir then jaldi jldi tension mat lo ghar pe par hi hoon rahunga rahungi ready rakhunga paise taiyar rahenge nu sollitten correct irukku ippo she
 चलो बोला बोल दिया ना अरे यार फिर यही रहेगा रहेगी बस आ जाओ एकदम हुज़ूर मैं घर पर रहूंगा रहूँगा रहूंगी हूँ पैसे तैयार रहेंगे मैडम सर जल्दी भेजो
 இப்ப சரியா இருக்கு வீட்ல இருப்பேன் கொண்டு டைமுக்கு அண்ணா தம்பி சொல்லிட்டேன்ல ஆமானு please pls plz kindly thanks thank thankyou you u so much very a lot sir madam maam mam bhai bhaiya bhaiyya yaar yar beta bro man boss dear baba da pa anna akka arre are uh um oh hmm mm hey ugh omg
 it it's its that that's thats this this's is the i me my we us do does will be all everything details detail looks look sounds sound seems and for with your help support quick kind said already told lets let's yes for at on in by as to tak
 of course what want need wanted asap fast jaldi quickly only same one there no problem issue issues worries dikkat koi baat nahi just now's
 hai hain h ho he hi to toh na naa ab de do dijiye dijiyega dena dena lo lijiye le laga aa jana jao ko ka ki ke me mein bhi wahi wohi bol bola diya dhanyavad dhanyawad shukriya aapka bahut bahot order parcel delivery booking address pata landmark pincode
 tomorrow today evening morning afternoon tmrw parso kal kl aaj sham shaam subah dopahar monday tuesday wednesday thursday friday saturday night after around before
 cancel return wapas online upi link payment pay prepaid cash ready ke liye
 है हैं दो दीजिए दीजिएगा देना को ही में भी का की के भाई भैया बेटा तो ना धन्यवाद शुक्रिया आपका बहुत कल परसों आज शाम सुबह दोपहर दे वापस आगे बढ़िए बढ़ाइए भेजिए कृपया मुझे
 நன்றி தான் அதே ரொம்ப நாளை நாளைக்கு மாலை காலை மதியம் சாயங்காலம் அனுப்பு செய்யவும் உதவிக்கு nandri than nalaiku naalaiku nalai naalai""".split())


# "yes book it, but the flat is locked that day": the rest of the message takes the yes back
_TAKEN_BACK_RE = re.compile(r"\bnow\W*$|\bforget it\b|\bso that\b|\bnot be (?:home|there|available)\b|\blocked\b|\bsorry\b|\binstead\b|\btell me\b|\bbata\w*|\btaala\b|\bjagah\b|\bdikkat\b|\bduty\b|\bbadhila\b|\bmatt?um\b|\billa\b"
                            r"|\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|की जगह|जब |लौट|ताला|गांव|गाँव|சாரி|மட்டும்|பூட்டி|இல்ல|ஹாஸ்பிடல்|பதிலா")


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z]+(?:'[a-z]+)?|[\u0900-\u097F]+|[\u0B80-\u0BFF]+|\d+", s)


def clear_yes(t: str, noted: bool = False) -> tuple[bool, bool, bool]:
    """(yes, go, doubt). `yes`: agrees and nothing is left open. `go`: only "book it" / "send it" / "bhej do", a yes to a
    delivery but not to a return. `doubt`: a yes that something else hangs on. `noted`: the rest is a note for the courier."""
    if noted:                       # "if I'm not home, give it to the neighbour" is the courier's note, not a condition on the yes
        t = re.sub(r"\bif (?:i'?m|i am|we are|we're|nobody is|no one is) not (?:at )?(?:home|there|around|available)\b|\bagar (?:main|mai|hum) (?:ghar (?:pe|par) )?(?:na|nahi) (?:milu|hu|rah|ho)\w*", " ", t)
    words = _words(t)
    if not words:
        return False, False, False
    said = any(w in _AFFIRM for w in words)
    if DOUBT_RE.search(t):
        return False, False, said
    if _BUT_RE.search(t) and not noted:
        return False, False, False
    known = _AFFIRM | _GO | _FILLER
    clauses = [c for c in (_words(x) for x in re.split(r"[,.!;:।\n]+|\s-+\s", t)) if c]
    head = clauses[0]
    # every word is understood, or the first clause is a full agreement and the rest is chat, or it is a courier note
    plain = all(w in known for w in words) or (all(w in known and not w.isdigit() for w in head) and not _TAKEN_BACK_RE.search(t)) or (noted and head[0] in _AFFIRM)
    first = words if all(w in known for w in words) else head
    return plain and any(w in _AFFIRM for w in first), plain and any(w in _GO for w in first), False
