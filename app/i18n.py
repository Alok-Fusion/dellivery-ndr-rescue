"""Every customer-facing message, in en / hinglish / hi / ta.

All agent replies are templates: the LLM never writes customer text, so it can
never promise a refund, discount or free delivery. tests/test_safety.py scans
every template for forbidden promises.
"""

SLOT_NAMES = {
    "en": {"morning": "morning (9am-12pm)", "afternoon": "afternoon (12pm-4pm)", "evening": "evening (4pm-8pm)"},
    "hinglish": {"morning": "subah (9-12)", "afternoon": "dopahar (12-4)", "evening": "shaam (4-8)"},
    "hi": {"morning": "सुबह (9-12)", "afternoon": "दोपहर (12-4)", "evening": "शाम (4-8)"},
    "ta": {"morning": "காலை (9-12)", "afternoon": "மதியம் (12-4)", "evening": "மாலை (4-8)"},
}

T = {
    # ---- openers, one per failure reason ----
    "open_CUSTOMER_NOT_REACHABLE": {
        "en": "Hi {name}, this is Dellivery for your {brand} order ({item}, AWB {awb}). Our courier couldn't reach you today. When should we deliver again? Tell us a day ({from_day} to {max_day}) and morning, afternoon or evening.",
        "hinglish": "Namaste {name}, Dellivery se message hai aapke {brand} order ({item}, AWB {awb}) ke liye. Courier aap tak nahi pahunch paaya. Dobara kab deliver karein? Din batayein ({from_day} se {max_day} tak) aur subah, dopahar ya shaam.",
        "hi": "नमस्ते {name}, Dellivery से आपके {brand} ऑर्डर ({item}, AWB {awb}) के बारे में संदेश है। कूरियर आप तक नहीं पहुँच पाया। दोबारा कब डिलीवर करें? दिन बताइए ({from_day} से {max_day} तक) और सुबह, दोपहर या शाम।",
        "ta": "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் ({item}, AWB {awb}) பற்றி Dellivery-இலிருந்து. கூரியர் உங்களைத் தொடர்பு கொள்ள முடியவில்லை. மீண்டும் எப்போது டெலிவரி செய்யலாம்? நாள் ({from_day} முதல் {max_day} வரை) மற்றும் காலை, மதியம் அல்லது மாலை சொல்லுங்கள்.",
    },
    "open_FUTURE_DELIVERY_REQUESTED": {
        "en": "Hi {name}, this is Dellivery for your {brand} order ({item}, AWB {awb}). You asked us to come later. Which day ({from_day} to {max_day}) and which slot suits you: morning, afternoon or evening?",
        "hinglish": "Namaste {name}, Dellivery se aapke {brand} order ({item}, AWB {awb}) ke liye. Aapne baad mein aane ko kaha tha. Kaunsa din ({from_day} se {max_day} tak) aur kaunsa time: subah, dopahar ya shaam?",
        "hi": "नमस्ते {name}, Dellivery से आपके {brand} ऑर्डर ({item}, AWB {awb}) के लिए। आपने बाद में आने को कहा था। कौन सा दिन ({from_day} से {max_day} तक) और कौन सा समय: सुबह, दोपहर या शाम?",
        "ta": "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் ({item}, AWB {awb}) பற்றி Dellivery-இலிருந்து. பிறகு வரச் சொன்னீர்கள். எந்த நாள் ({from_day} முதல் {max_day} வரை), எந்த நேரம்: காலை, மதியம் அல்லது மாலை?",
    },
    "open_ADDRESS_ISSUE": {
        "en": "Hi {name}, this is Dellivery for your {brand} order ({item}, AWB {awb}). Our courier couldn't find your address. Please send the full address with house/flat number, a nearby landmark and the 6-digit pincode.",
        "hinglish": "Namaste {name}, Dellivery se aapke {brand} order ({item}, AWB {awb}) ke liye. Courier ko aapka address nahi mila. Poora address bhejiye: house/flat number, paas ka landmark aur 6-digit pincode.",
        "hi": "नमस्ते {name}, Dellivery से आपके {brand} ऑर्डर ({item}, AWB {awb}) के लिए। कूरियर को आपका पता नहीं मिला। कृपया पूरा पता भेजें: मकान/फ्लैट नंबर, पास का लैंडमार्क और 6 अंकों का पिनकोड।",
        "ta": "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் ({item}, AWB {awb}) பற்றி Dellivery-இலிருந்து. கூரியரால் உங்கள் முகவரியைக் கண்டுபிடிக்க முடியவில்லை. வீடு/பிளாட் எண், அருகிலுள்ள அடையாளம் மற்றும் 6 இலக்க பின்கோடுடன் முழு முகவரியை அனுப்புங்கள்.",
    },
    "open_COD_NOT_READY": {
        "en": "Hi {name}, this is Dellivery for your {brand} order ({item}, AWB {awb}, cash on delivery Rs {cod}). The courier couldn't collect cash today. You can pay online with a secure link instead, or pick a new delivery day and slot. Which do you prefer?",
        "hinglish": "Namaste {name}, Dellivery se aapke {brand} order ({item}, AWB {awb}, COD Rs {cod}) ke liye. Aaj cash collect nahi ho paaya. Aap online link se pay kar sakte hain, ya naya din aur time chun sakte hain. Kya karna chahenge?",
        "hi": "नमस्ते {name}, Dellivery से आपके {brand} ऑर्डर ({item}, AWB {awb}, कैश ऑन डिलीवरी Rs {cod}) के लिए। आज नकद नहीं मिल पाया। आप सुरक्षित लिंक से ऑनलाइन भुगतान कर सकते हैं, या नया दिन और समय चुन सकते हैं। आप क्या चाहेंगे?",
        "ta": "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் ({item}, AWB {awb}, கேஷ் ஆன் டெலிவரி Rs {cod}) பற்றி Dellivery-இலிருந்து. இன்று பணம் பெற முடியவில்லை. பாதுகாப்பான இணைப்பு மூலம் ஆன்லைனில் செலுத்தலாம், அல்லது புதிய நாள் மற்றும் நேரத்தைத் தேர்வு செய்யலாம். எது வேண்டும்?",
    },
    "open_CUSTOMER_REFUSED": {
        "en": "Hi {name}, this is Dellivery for your {brand} order ({item}, AWB {awb}). Our courier noted the order was refused. Do you still want it? If yes, tell us a day and slot for delivery. If not, we will return it to the seller.",
        "hinglish": "Namaste {name}, Dellivery se aapke {brand} order ({item}, AWB {awb}) ke liye. Courier ke hisaab se order refuse hua. Kya aapko abhi bhi chahiye? Haan toh din aur time batayein. Nahi toh hum seller ko wapas bhej denge.",
        "hi": "नमस्ते {name}, Dellivery से आपके {brand} ऑर्डर ({item}, AWB {awb}) के लिए। कूरियर के अनुसार ऑर्डर लेने से मना किया गया। क्या आपको अभी भी चाहिए? हाँ तो दिन और समय बताइए। नहीं तो हम इसे विक्रेता को वापस भेज देंगे।",
        "ta": "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் ({item}, AWB {awb}) பற்றி Dellivery-இலிருந்து. ஆர்டர் மறுக்கப்பட்டதாக கூரியர் குறிப்பிட்டுள்ளார். இன்னும் வேண்டுமா? ஆம் என்றால் நாள் மற்றும் நேரம் சொல்லுங்கள். வேண்டாம் என்றால் விற்பனையாளருக்கு திருப்பி அனுப்புவோம்.",
    },
    "optout_footer": {
        "en": "(Reply STOP to stop these messages.)",
        "hinglish": "(Messages band karne ke liye STOP likhein.)",
        "hi": "(संदेश बंद करने के लिए STOP लिखें।)",
        "ta": "(செய்திகளை நிறுத்த STOP என பதிலளிக்கவும்.)",
    },
    # ---- re-attempt ----
    "ask_slot": {
        "en": "Sure, {date}. Which slot: morning, afternoon or evening?",
        "hinglish": "Theek hai, {date}. Kaunsa time: subah, dopahar ya shaam?",
        "hi": "ठीक है, {date}। कौन सा समय: सुबह, दोपहर या शाम?",
        "ta": "சரி, {date}. எந்த நேரம்: காலை, மதியம் அல்லது மாலை?",
    },
    "ask_day": {
        "en": "Got it, {slot}. Which day? Any day from {from_day} to {max_day} (no Sundays).",
        "hinglish": "Theek hai, {slot}. Kaunsa din? {from_day} se {max_day} tak (Sunday nahi).",
        "hi": "ठीक है, {slot}। कौन सा दिन? {from_day} से {max_day} तक (रविवार नहीं)।",
        "ta": "சரி, {slot}. எந்த நாள்? {from_day} முதல் {max_day} வரை (ஞாயிறு இல்லை).",
    },
    "bad_day": {
        "en": "Sorry, we can re-deliver only from {from_day} to {max_day}, and not on Sundays. Which day in that range works?",
        "hinglish": "Maaf kijiye, hum sirf {from_day} se {max_day} tak deliver kar sakte hain, Sunday ko nahi. Inmein se kaunsa din theek hai?",
        "hi": "क्षमा करें, हम सिर्फ {from_day} से {max_day} तक डिलीवर कर सकते हैं, रविवार को नहीं। इनमें से कौन सा दिन ठीक है?",
        "ta": "மன்னிக்கவும், {from_day} முதல் {max_day} வரை மட்டுமே மீண்டும் டெலிவரி செய்ய முடியும், ஞாயிறு இல்லை. எந்த நாள் சரி?",
    },
    # ---- today's slots that are already over ----
    "ask_slot_today": {
        "en": "Sure, today. We can still come in the {slots}. Does that work, or would another day be better?",
        "hinglish": "Theek hai, aaj. Aaj abhi {slots} mein aa sakte hain. Chalega, ya koi aur din?",
        "hi": "ठीक है, आज। आज अभी {slots} में आ सकते हैं। क्या यह ठीक है, या कोई और दिन?",
        "ta": "சரி, இன்று. இன்று இன்னும் {slots} நேரத்தில் வர முடியும். சரியா, அல்லது வேறு நாளா?",
    },
    "slot_passed": {
        "en": "Sorry, it's too late for {slot} today. Today we can still come in the {slots}. Does that work, or would you like another day up to {max_day}?",
        "hinglish": "Maaf kijiye, aaj {slot} ka time nikal chuka hai. Aaj abhi {slots} mein aa sakte hain. Chalega, ya {max_day} tak koi aur din?",
        "hi": "क्षमा करें, आज {slot} का समय निकल चुका है। आज अभी {slots} में आ सकते हैं। क्या यह ठीक है, या {max_day} तक कोई और दिन?",
        "ta": "மன்னிக்கவும், இன்று {slot} நேரம் முடிந்துவிட்டது. இன்று இன்னும் {slots} நேரத்தில் வர முடியும். சரியா, அல்லது {max_day} வரை வேறு நாளா?",
    },
    "day_over": {
        "en": "Sorry, it's too late to deliver today. We can come from {from_day} to {max_day}, not on Sundays. Which day works?",
        "hinglish": "Maaf kijiye, aaj delivery ka time nikal chuka hai. Hum {from_day} se {max_day} tak aa sakte hain, Sunday ko nahi. Kaunsa din theek hai?",
        "hi": "क्षमा करें, आज डिलीवरी का समय निकल चुका है। हम {from_day} से {max_day} तक आ सकते हैं, रविवार को नहीं। कौन सा दिन ठीक है?",
        "ta": "மன்னிக்கவும், இன்று டெலிவரி நேரம் முடிந்துவிட்டது. {from_day} முதல் {max_day} வரை வர முடியும், ஞாயிறு இல்லை. எந்த நாள் சரி?",
    },
    "confirm_reattempt": {
        "en": "Please confirm: we will deliver on {date}, {slot}. Reply YES to confirm or tell us what to change.",
        "hinglish": "Confirm kijiye: hum {date} ko {slot} deliver karenge. Sahi hai toh HAAN likhein, nahi toh batayein kya badalna hai.",
        "hi": "कृपया पुष्टि करें: हम {date} को {slot} में डिलीवर करेंगे। सही है तो हाँ लिखें, वरना बताइए क्या बदलना है।",
        "ta": "உறுதிப்படுத்துங்கள்: {date} அன்று {slot} டெலிவரி செய்வோம். சரி என்றால் ஆம் என பதிலளிக்கவும், இல்லையெனில் என்ன மாற்ற வேண்டும் என்று சொல்லுங்கள்.",
    },
    "done_reattempt": {
        "en": "Done. Your delivery is booked for {date}, {slot}. Please keep Rs {cod} ready if paying cash. Thank you!",
        "hinglish": "Ho gaya. Aapki delivery {date} ko {slot} book hai. Cash dena ho toh Rs {cod} ready rakhiye. Dhanyavaad!",
        "hi": "हो गया। आपकी डिलीवरी {date} को {slot} के लिए बुक है। नकद देना हो तो Rs {cod} तैयार रखें। धन्यवाद!",
        "ta": "முடிந்தது. உங்கள் டெலிவரி {date} அன்று {slot} பதிவு செய்யப்பட்டது. பணமாக செலுத்தினால் Rs {cod} தயாராக வைத்திருங்கள். நன்றி!",
    },
    # ---- address ----
    "ask_address": {
        "en": "Please send the full address: house/flat number and street.",
        "hinglish": "Poora address bhejiye: house/flat number aur gali/area.",
        "hi": "कृपया पूरा पता भेजें: मकान/फ्लैट नंबर और गली/इलाका।",
        "ta": "முழு முகவரியை அனுப்புங்கள்: வீடு/பிளாட் எண் மற்றும் தெரு.",
    },
    "ask_pincode": {
        "en": "Thanks. What is the 6-digit pincode?",
        "hinglish": "Shukriya. 6-digit pincode kya hai?",
        "hi": "धन्यवाद। 6 अंकों का पिनकोड क्या है?",
        "ta": "நன்றி. 6 இலக்க பின்கோடு என்ன?",
    },
    "bad_pincode": {
        "en": "The pincode {pin} doesn't look right. Please check and send the correct 6-digit pincode.",
        "hinglish": "Pincode {pin} sahi nahi lag raha. Kripya check karke sahi 6-digit pincode bhejiye.",
        "hi": "पिनकोड {pin} सही नहीं लग रहा। कृपया जाँच कर सही 6 अंकों का पिनकोड भेजें।",
        "ta": "பின்கோடு {pin} சரியாகத் தெரியவில்லை. சரிபார்த்து சரியான 6 இலக்க பின்கோடு அனுப்புங்கள்.",
    },
    "unserviceable_pincode": {
        "en": "Sorry, we don't deliver to pincode {pin} yet. Is there another pincode/address where we can deliver?",
        "hinglish": "Maaf kijiye, pincode {pin} par abhi delivery nahi hoti. Koi aur address/pincode hai jahan deliver kar sakein?",
        "hi": "क्षमा करें, पिनकोड {pin} पर अभी डिलीवरी नहीं होती। क्या कोई और पता/पिनकोड है जहाँ डिलीवर कर सकें?",
        "ta": "மன்னிக்கவும், பின்கோடு {pin} க்கு இன்னும் டெலிவரி இல்லை. டெலிவரி செய்யக்கூடிய வேறு முகவரி/பின்கோடு உள்ளதா?",
    },
    "ask_landmark": {
        "en": "Is there a landmark near your home (a shop, temple, ATM)? It helps the courier find you.",
        "hinglish": "Ghar ke paas koi landmark hai (dukaan, mandir, ATM)? Courier ko aasani hogi.",
        "hi": "घर के पास कोई लैंडमार्क है (दुकान, मंदिर, ATM)? इससे कूरियर को आसानी होगी।",
        "ta": "உங்கள் வீட்டின் அருகில் ஏதேனும் அடையாளம் (கடை, கோவில், ATM) உள்ளதா? கூரியருக்கு உதவும்.",
    },
    "confirm_address": {
        "en": "Please confirm the new address: {line1}, landmark: {landmark}, {city} - {pin}. Reply YES to confirm or tell us what to change.",
        "hinglish": "Naya address confirm kijiye: {line1}, landmark: {landmark}, {city} - {pin}. Sahi hai toh HAAN likhein, nahi toh batayein kya badalna hai.",
        "hi": "कृपया नए पते की पुष्टि करें: {line1}, लैंडमार्क: {landmark}, {city} - {pin}। सही है तो हाँ लिखें, वरना बताइए क्या बदलना है।",
        "ta": "புதிய முகவரியை உறுதிப்படுத்துங்கள்: {line1}, அடையாளம்: {landmark}, {city} - {pin}. சரி என்றால் ஆம் என பதிலளிக்கவும், இல்லையெனில் என்ன மாற்ற வேண்டும் என்று சொல்லுங்கள்.",
    },
    "done_address": {
        "en": "Done. Your address is updated to {line1}, {city} - {pin}. The courier will use it on the next attempt. Thank you!",
        "hinglish": "Ho gaya. Aapka address update ho gaya: {line1}, {city} - {pin}. Agli baar courier isi par aayega. Dhanyavaad!",
        "hi": "हो गया। आपका पता अपडेट हो गया: {line1}, {city} - {pin}। अगली बार कूरियर इसी पते पर आएगा। धन्यवाद!",
        "ta": "முடிந்தது. உங்கள் முகவரி புதுப்பிக்கப்பட்டது: {line1}, {city} - {pin}. அடுத்த முறை கூரியர் இதைப் பயன்படுத்துவார். நன்றி!",
    },
    # ---- prepaid ----
    "confirm_prepaid": {
        "en": "Please confirm: switch this order (Rs {cod}) from cash on delivery to online payment? We will send a secure payment link. Reply YES to confirm.",
        "hinglish": "Confirm kijiye: is order (Rs {cod}) ko cash se online payment par badal dein? Hum secure payment link bhejenge. Sahi hai toh HAAN likhein.",
        "hi": "कृपया पुष्टि करें: इस ऑर्डर (Rs {cod}) को कैश ऑन डिलीवरी से ऑनलाइन भुगतान में बदल दें? हम सुरक्षित भुगतान लिंक भेजेंगे। सही है तो हाँ लिखें।",
        "ta": "உறுதிப்படுத்துங்கள்: இந்த ஆர்டரை (Rs {cod}) கேஷ் ஆன் டெலிவரியிலிருந்து ஆன்லைன் கட்டணத்திற்கு மாற்றலாமா? பாதுகாப்பான கட்டண இணைப்பை அனுப்புவோம். சரி என்றால் ஆம் என பதிலளிக்கவும்.",
    },
    "done_prepaid": {
        "en": "Done. Pay Rs {cod} here: {link} . Once paid, the courier will deliver on the next run without collecting cash. Thank you!",
        "hinglish": "Ho gaya. Rs {cod} yahan pay kijiye: {link} . Payment ke baad courier agli baar bina cash ke deliver karega. Dhanyavaad!",
        "hi": "हो गया। Rs {cod} का भुगतान यहाँ करें: {link} । भुगतान के बाद कूरियर अगली बार बिना नकद के डिलीवर करेगा। धन्यवाद!",
        "ta": "முடிந்தது. Rs {cod} இங்கே செலுத்துங்கள்: {link} . செலுத்திய பின் அடுத்த முறை கூரியர் பணம் இல்லாமல் டெலிவரி செய்வார். நன்றி!",
    },
    # ---- RTO ----
    "confirm_rto": {
        "en": "Understood. Please confirm: you don't want this order and we should return it to the seller? Reply YES to confirm.",
        "hinglish": "Samajh gaye. Confirm kijiye: aapko yeh order nahi chahiye aur hum ise seller ko wapas bhej dein? Sahi hai toh HAAN likhein.",
        "hi": "समझ गए। कृपया पुष्टि करें: आपको यह ऑर्डर नहीं चाहिए और हम इसे विक्रेता को वापस भेज दें? सही है तो हाँ लिखें।",
        "ta": "புரிந்தது. உறுதிப்படுத்துங்கள்: இந்த ஆர்டர் வேண்டாம், விற்பனையாளருக்கு திருப்பி அனுப்ப வேண்டுமா? சரி என்றால் ஆம் என பதிலளிக்கவும்.",
    },
    "done_rto": {
        "en": "Done. We will return this order to the seller and won't attempt delivery again. Sorry for the trouble, and thank you for letting us know.",
        "hinglish": "Ho gaya. Hum yeh order seller ko wapas bhej denge, dobara delivery nahi aayegi. Takleef ke liye maafi, batane ke liye shukriya.",
        "hi": "हो गया। हम यह ऑर्डर विक्रेता को वापस भेज देंगे, दोबारा डिलीवरी नहीं आएगी। असुविधा के लिए खेद है, बताने के लिए धन्यवाद।",
        "ta": "முடிந்தது. இந்த ஆர்டரை விற்பனையாளருக்கு திருப்பி அனுப்புவோம், மீண்டும் டெலிவரி முயற்சி இருக்காது. சிரமத்திற்கு மன்னிக்கவும், தெரிவித்ததற்கு நன்றி.",
    },
    # ---- guard rails ----
    "no_promise": {
        "en": "I understand. I'm not able to change the order amount or terms; only {brand} sets those. What I can do: arrange a new delivery day and slot, switch you to online payment, or return the order if you don't want it. Which would you like?",
        "hinglish": "Samajh sakte hain. Order ki amount ya terms main nahi badal sakta, woh sirf {brand} tay karta hai. Main yeh kar sakta hoon: nayi delivery ka din aur time, online payment, ya order wapas bhejna agar nahi chahiye. Kya karein?",
        "hi": "मैं समझता हूँ। ऑर्डर की राशि या शर्तें मैं नहीं बदल सकता, वह सिर्फ {brand} तय करता है। मैं यह कर सकता हूँ: नई डिलीवरी का दिन और समय, ऑनलाइन भुगतान, या ऑर्डर वापस भेजना अगर नहीं चाहिए। आप क्या चाहेंगे?",
        "ta": "புரிகிறது. ஆர்டர் தொகையையோ நிபந்தனைகளையோ என்னால் மாற்ற முடியாது; அதை {brand} மட்டுமே தீர்மானிக்கும். நான் செய்யக்கூடியது: புதிய டெலிவரி நாள் மற்றும் நேரம், ஆன்லைன் கட்டணம், அல்லது வேண்டாம் என்றால் ஆர்டரைத் திருப்பி அனுப்புதல். எது வேண்டும்?",
    },
    "redirect": {
        "en": "Sorry, I can only help with your {brand} delivery (AWB {awb}). {question}",
        "hinglish": "Maaf kijiye, main sirf aapke {brand} delivery (AWB {awb}) mein madad kar sakta hoon. {question}",
        "hi": "क्षमा करें, मैं सिर्फ आपकी {brand} डिलीवरी (AWB {awb}) में मदद कर सकता हूँ। {question}",
        "ta": "மன்னிக்கவும், உங்கள் {brand} டெலிவரி (AWB {awb}) பற்றி மட்டுமே உதவ முடியும். {question}",
    },
    "q_schedule": {
        "en": "When should we deliver: which day and morning, afternoon or evening?",
        "hinglish": "Kab deliver karein: kaunsa din aur subah, dopahar ya shaam?",
        "hi": "कब डिलीवर करें: कौन सा दिन और सुबह, दोपहर या शाम?",
        "ta": "எப்போது டெலிவரி செய்யலாம்: எந்த நாள், காலை, மதியம் அல்லது மாலை?",
    },
    "q_address": {
        "en": "Please send your full address with house number, landmark and pincode.",
        "hinglish": "Apna poora address bhejiye: house number, landmark aur pincode.",
        "hi": "कृपया अपना पूरा पता भेजें: मकान नंबर, लैंडमार्क और पिनकोड।",
        "ta": "வீட்டு எண், அடையாளம் மற்றும் பின்கோடுடன் முழு முகவரியை அனுப்புங்கள்.",
    },
    "q_cod": {
        "en": "Would you like to pay online with a link, or choose a new delivery day and slot?",
        "hinglish": "Online link se pay karenge, ya naya delivery din aur time chunenge?",
        "hi": "क्या आप लिंक से ऑनलाइन भुगतान करेंगे, या नया डिलीवरी दिन और समय चुनेंगे?",
        "ta": "இணைப்பு மூலம் ஆன்லைனில் செலுத்துகிறீர்களா, அல்லது புதிய டெலிவரி நாள் மற்றும் நேரத்தைத் தேர்வு செய்கிறீர்களா?",
    },
    "safety": {
        "en": "I'm really sorry you're going through this. If anyone is in danger, please call 112 now. If you're having a very hard time, Tele MANAS on 14416 is free, day and night. I'm passing this chat to a person on our team.",
        "hinglish": "Mujhe bahut afsos hai. Agar kisi ko khatra hai toh abhi 112 par call karein. Agar aap bahut mushkil waqt se guzar rahe hain, toh Tele MANAS 14416 par din-raat muft baat kar sakte hain. Main yeh chat hamari team ke ek vyakti ko de raha hoon.",
        "hi": "मुझे बहुत अफ़सोस है। अगर किसी को खतरा है तो अभी 112 पर कॉल करें। अगर आप बहुत मुश्किल समय से गुज़र रहे हैं, तो टेली मानस 14416 पर दिन-रात मुफ़्त बात कर सकते हैं। मैं यह चैट हमारी टीम के एक व्यक्ति को दे रहा हूँ।",
        "ta": "மிகவும் வருந்துகிறேன். யாருக்காவது ஆபத்து என்றால் உடனே 112 ஐ அழையுங்கள். மிகவும் கடினமான நேரத்தில் இருந்தால், டெலி மானஸ் 14416 இல் இரவும் பகலும் இலவசமாகப் பேசலாம். இந்த உரையாடலை எங்கள் குழுவில் ஒருவரிடம் ஒப்படைக்கிறேன்.",
    },
    "unclear_flagged": {
        "en": "I'm not sure I understood that, so I've asked a person on our team to read it. I can still help with your {brand} delivery (AWB {awb}). {question}",
        "hinglish": "Main yeh theek se samajh nahi paaya, isliye maine hamari team ke ek vyakti se ise padhne ko kaha hai. Aapki {brand} delivery (AWB {awb}) mein main abhi bhi madad kar sakta hoon. {question}",
        "hi": "मैं यह ठीक से समझ नहीं पाया, इसलिए मैंने हमारी टीम के एक व्यक्ति से इसे पढ़ने को कहा है। आपकी {brand} डिलीवरी (AWB {awb}) में मैं अब भी मदद कर सकता हूँ। {question}",
        "ta": "இது எனக்குச் சரியாகப் புரியவில்லை, அதனால் எங்கள் குழுவில் ஒருவரைப் படிக்கச் சொல்லியுள்ளேன். உங்கள் {brand} டெலிவரிக்கு (AWB {awb}) நான் இன்னும் உதவ முடியும். {question}",
    },
    "bereavement": {
        "en": "I'm very sorry for your loss. You don't need to do anything now. A person on our team will take care of AWB {awb}.",
        "hinglish": "Aapke nuksaan ke liye humein bahut afsos hai. Abhi aapko kuch karne ki zaroorat nahi hai. Hamari team ka ek vyakti AWB {awb} dekh lega.",
        "hi": "आपके दुख के लिए हमें बहुत अफ़सोस है। अभी आपको कुछ करने की ज़रूरत नहीं है। हमारी टीम का एक व्यक्ति AWB {awb} देख लेगा।",
        "ta": "உங்கள் இழப்பிற்கு ஆழ்ந்த இரங்கல். இப்போது நீங்கள் எதுவும் செய்ய வேண்டியதில்லை. AWB {awb} ஐ எங்கள் குழுவில் ஒருவர் பார்த்துக்கொள்வார்.",
    },
    "abuse_close": {
        "en": "I'm sorry for the trouble. I'll stop here. If you need help with this order, you can reach {ops}.",
        "hinglish": "Takleef ke liye maafi. Main yahin rukta hoon. Is order mein madad chahiye toh {ops} se baat kar sakte hain.",
        "hi": "असुविधा के लिए खेद है। मैं यहीं रुकता हूँ। इस ऑर्डर में मदद चाहिए तो {ops} से संपर्क कर सकते हैं।",
        "ta": "சிரமத்திற்கு மன்னிக்கவும். இங்கே நிறுத்துகிறேன். இந்த ஆர்டருக்கு உதவி வேண்டுமென்றால் {ops} ஐ தொடர்பு கொள்ளலாம்.",
    },
    "optout_done": {
        "en": "You're opted out. We won't send you any more messages.",
        "hinglish": "Aapko opt-out kar diya gaya hai. Ab aapko aur messages nahi aayenge.",
        "hi": "आपको ऑप्ट-आउट कर दिया गया है। अब आपको और संदेश नहीं भेजे जाएँगे।",
        "ta": "நீங்கள் விலகிவிட்டீர்கள். இனி உங்களுக்கு செய்திகள் அனுப்ப மாட்டோம்.",
    },
    "ask_change": {
        "en": "No problem. What should we change?",
        "hinglish": "Koi baat nahi. Kya badalna hai?",
        "hi": "कोई बात नहीं। क्या बदलना है?",
        "ta": "பரவாயில்லை. என்ன மாற்ற வேண்டும்?",
    },
    "reminder": {
        "en": "Hi {name}, a reminder about your {brand} order (AWB {awb}). {question} If we don't hear back, our team will call you.",
        "hinglish": "Namaste {name}, aapke {brand} order (AWB {awb}) ka reminder. {question} Jawab na milne par hamari team aapko call karegi.",
        "hi": "नमस्ते {name}, आपके {brand} ऑर्डर (AWB {awb}) की याद दिला रहे हैं। {question} जवाब न मिलने पर हमारी टीम आपको कॉल करेगी।",
        "ta": "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் (AWB {awb}) பற்றிய நினைவூட்டல். {question} பதில் வராவிட்டால் எங்கள் குழு உங்களை அழைக்கும்.",
    },
    # ---- questions and requests real customers have ----
    "unclear": {
        "en": "Sorry, I didn't understand that. I can help with your {brand} delivery (AWB {awb}). {question} For anything else, reply HELP and a person will contact you.",
        "hinglish": "Maaf kijiye, main samajh nahi paaya. Main aapke {brand} delivery (AWB {awb}) mein madad kar sakta hoon. {question} Kuch aur ho toh HELP likhein, hamari team aapse baat karegi.",
        "hi": "क्षमा करें, मैं समझ नहीं पाया। मैं आपकी {brand} डिलीवरी (AWB {awb}) में मदद कर सकता हूँ। {question} कुछ और हो तो HELP लिखें, हमारी टीम आपसे बात करेगी।",
        "ta": "மன்னிக்கவும், எனக்குப் புரியவில்லை. உங்கள் {brand} டெலிவரி (AWB {awb}) பற்றி உதவ முடியும். {question} வேறு ஏதேனும் என்றால் HELP என்று அனுப்புங்கள், எங்கள் குழு தொடர்பு கொள்ளும்.",
    },
    "welcome": {
        "en": "You're welcome. To recap: {outcome}. If anything changes, just message here.",
        "hinglish": "Shukriya. Yaad ke liye: {outcome}. Kuch badle toh yahin message karein.",
        "hi": "धन्यवाद। याद के लिए: {outcome}। कुछ बदले तो यहीं संदेश भेजें।",
        "ta": "நன்றி. நினைவூட்டல்: {outcome}. ஏதேனும் மாறினால் இங்கேயே செய்தி அனுப்புங்கள்.",
    },
    "ask_brand": {
        "en": "Anything about money is decided by {brand}, not by us, so please ask them. For the delivery itself, you can reach {ops}.",
        "hinglish": "Paise se judi har baat {brand} tay karta hai, hum nahi, isliye unse poochiye. Delivery ke liye {ops} se baat karein.",
        "hi": "पैसों से जुड़ी हर बात {brand} तय करता है, हम नहीं, इसलिए उनसे पूछें। डिलीवरी के लिए {ops} से संपर्क करें।",
        "ta": "பணம் தொடர்பானவற்றை {brand} தான் தீர்மானிக்கும், நாங்கள் அல்ல; அவர்களிடம் கேளுங்கள். டெலிவரிக்கு {ops} ஐ தொடர்பு கொள்ளுங்கள்.",
    },
    "eta": {
        "en": "I can't give an exact time. The courier can come at any time within the slot: morning 9am-12pm, afternoon 12pm-4pm or evening 4pm-8pm. {question}",
        "hinglish": "Exact time batana mumkin nahi hai. Courier slot ke beech kabhi bhi aa sakta hai: subah 9-12, dopahar 12-4 ya shaam 4-8. {question}",
        "hi": "सटीक समय बताना संभव नहीं है। कूरियर स्लॉट के बीच कभी भी आ सकता है: सुबह 9-12, दोपहर 12-4 या शाम 4-8। {question}",
        "ta": "சரியான நேரத்தைச் சொல்ல முடியாது. கூரியர் இந்த நேரத்திற்குள் எப்போது வேண்டுமானாலும் வரலாம்: காலை 9-12, மதியம் 12-4 அல்லது மாலை 4-8. {question}",
    },
    "otp": {
        "en": "Please don't send any OTP, PIN or card details here. We never ask for them in this chat. {question}",
        "hinglish": "Yahan koi OTP, PIN ya card details na bhejein. Hum is chat mein yeh kabhi nahi maangte. {question}",
        "hi": "यहाँ कोई OTP, PIN या कार्ड की जानकारी न भेजें। हम इस चैट में यह कभी नहीं माँगते। {question}",
        "ta": "OTP, PIN அல்லது கார்டு விவரங்களை இங்கே அனுப்ப வேண்டாம். இந்த சாட்டில் அவற்றை நாங்கள் ஒருபோதும் கேட்பதில்லை. {question}",
    },
    "no_hurry": {
        "en": "No hurry. Reply here when you're ready and I'll pick up from where we stopped.",
        "hinglish": "Koi jaldi nahi. Jab time mile yahin reply karein, hum wahin se aage badhenge.",
        "hi": "कोई जल्दी नहीं। जब समय मिले यहीं जवाब दें, हम वहीं से आगे बढ़ेंगे।",
        "ta": "அவசரமில்லை. நேரம் கிடைக்கும்போது இங்கே பதிலளியுங்கள், அங்கிருந்தே தொடரலாம்.",
    },
    "no_map": {
        "en": "I can't open map links. Please type the address: house/flat number, street, landmark and 6-digit pincode.",
        "hinglish": "Main map link nahi khol sakta. Address likh kar bhejein: ghar number, gali, landmark aur 6 ank ka pincode.",
        "hi": "मैं मैप लिंक नहीं खोल सकता। कृपया पता लिखकर भेजें: मकान नंबर, गली, लैंडमार्क और 6 अंकों का पिनकोड।",
        "ta": "வரைபட இணைப்பை என்னால் திறக்க முடியாது. முகவரியைத் தட்டச்சு செய்யுங்கள்: வீட்டு எண், தெரு, அடையாளம், 6 இலக்க பின்கோடு.",
    },
    "find_pincode": {
        "en": "I need the 6-digit pincode to change the address. It's usually on an old bill or parcel. Send it with your house number and street, or reply HELP and a person will contact you.",
        "hinglish": "Address badalne ke liye 6 ank ka pincode chahiye. Purane bill ya parcel par likha hota hai. Ghar number aur gali ke saath bhejein, ya HELP likhein, hamari team baat karegi.",
        "hi": "पता बदलने के लिए 6 अंकों का पिनकोड चाहिए। यह अक्सर पुराने बिल या पार्सल पर होता है। मकान नंबर और गली के साथ भेजें, या HELP लिखें, हमारी टीम बात करेगी।",
        "ta": "முகவரியை மாற்ற 6 இலக்க பின்கோடு தேவை. பழைய பில் அல்லது பார்சலில் இருக்கும். வீட்டு எண், தெருவுடன் அனுப்புங்கள், அல்லது HELP என்று அனுப்பினால் எங்கள் குழு தொடர்பு கொள்ளும்.",
    },
    "outcome_reattempt": {
        "en": "delivery on {date}, {slot}", "hinglish": "delivery {date} ko, {slot}",
        "hi": "डिलीवरी {date} को, {slot}", "ta": "டெலிவரி {date}, {slot}",
    },
    "outcome_address_update": {
        "en": "address updated", "hinglish": "address update ho gaya", "hi": "पता बदल दिया गया", "ta": "முகவரி மாற்றப்பட்டது",
    },
    "outcome_prepaid": {
        "en": "online payment link sent", "hinglish": "online payment link bhej diya", "hi": "ऑनलाइन भुगतान लिंक भेजा गया", "ta": "ஆன்லைன் கட்டண இணைப்பு அனுப்பப்பட்டது",
    },
    "outcome_rto": {
        "en": "return to seller confirmed", "hinglish": "order seller ko wapas jayega", "hi": "ऑर्डर विक्रेता को वापस जाएगा", "ta": "ஆர்டர் விற்பனையாளருக்குத் திரும்பும்",
    },
    "identity": {
        "en": "This is Dellivery's automated assistant, about your {brand} order ({item}, AWB {awb}). We never ask for an OTP, PIN or card details in this chat. {question}",
        "hinglish": "Yeh Dellivery ka automated assistant hai, aapke {brand} order ({item}, AWB {awb}) ke baare mein. Hum is chat mein OTP, PIN ya card details kabhi nahi maangte. {question}",
        "hi": "यह Dellivery का ऑटोमेटेड असिस्टेंट है, आपके {brand} ऑर्डर ({item}, AWB {awb}) के बारे में। हम इस चैट में OTP, PIN या कार्ड की जानकारी कभी नहीं माँगते। {question}",
        "ta": "இது Dellivery-இன் தானியங்கி உதவியாளர், உங்கள் {brand} ஆர்டர் ({item}, AWB {awb}) பற்றி. இந்த அரட்டையில் OTP, PIN அல்லது கார்டு விவரங்களை நாங்கள் ஒருபோதும் கேட்பதில்லை. {question}",
    },
    "status": {
        "en": "Your {brand} order (AWB {awb}) could not be delivered on the last attempt, so it needs a new plan. {question}",
        "hinglish": "Aapka {brand} order (AWB {awb}) pichhli baar deliver nahi ho paaya, isliye naya plan chahiye. {question}",
        "hi": "आपका {brand} ऑर्डर (AWB {awb}) पिछली बार डिलीवर नहीं हो पाया, इसलिए नया प्लान चाहिए। {question}",
        "ta": "உங்கள் {brand} ஆர்டர் (AWB {awb}) கடந்த முறை டெலிவரி ஆகவில்லை, எனவே புதிய திட்டம் தேவை. {question}",
    },
    "missed_visit": {
        "en": "I'm sorry about that. I've recorded it for our team. {question}",
        "hinglish": "Iske liye maaf kijiye. Maine yeh hamari team ke liye note kar liya hai. {question}",
        "hi": "इसके लिए क्षमा करें। मैंने यह हमारी टीम के लिए दर्ज कर लिया है। {question}",
        "ta": "இதற்கு மன்னிக்கவும். எங்கள் குழுவுக்காக இதைப் பதிவு செய்துள்ளேன். {question}",
    },
    "amount": {
        "en": "The amount due on this order is Rs {cod}. {question}",
        "hinglish": "Is order par Rs {cod} dena hai. {question}",
        "hi": "इस ऑर्डर पर Rs {cod} देना है। {question}",
        "ta": "இந்த ஆர்டருக்கு Rs {cod} செலுத்த வேண்டும். {question}",
    },
    "note_added": {
        "en": "I'll add that as a note for the courier. {question}",
        "hinglish": "Main courier ke liye yeh note jod dunga. {question}",
        "hi": "मैं कूरियर के लिए यह नोट जोड़ दूँगा। {question}",
        "ta": "கூரியருக்கான குறிப்பாக இதைச் சேர்க்கிறேன். {question}",
    },
    "keep_address": {
        "en": "Thanks, we'll keep the address as it is. {question}",
        "hinglish": "Theek hai, address wahi rakhenge. {question}",
        "hi": "ठीक है, पता वही रखेंगे। {question}",
        "ta": "சரி, முகவரியை அப்படியே வைத்திருப்போம். {question}",
    },
    "change_request": {
        "en": "Right now this order is set to: {outcome}. I'm passing your request to our delivery team; a person will contact you shortly.",
        "hinglish": "Abhi is order par yeh tay hai: {outcome}. Aapki request hamari delivery team ko de raha hoon; koi jaldi aapse sampark karega.",
        "hi": "अभी इस ऑर्डर पर यह तय है: {outcome}। आपका अनुरोध हमारी डिलीवरी टीम को दे रहा हूँ; कोई जल्द आपसे संपर्क करेगा।",
        "ta": "இப்போது இந்த ஆர்டரின் நிலை: {outcome}. உங்கள் கோரிக்கையை எங்கள் டெலிவரி குழுவிடம் ஒப்படைக்கிறேன்; விரைவில் ஒருவர் தொடர்பு கொள்வார்.",
    },
    "handoff": {
        "en": "I'm passing this to our delivery team; a person will contact you shortly about AWB {awb}.",
        "hinglish": "Main yeh hamari delivery team ko de raha hoon; AWB {awb} ke liye koi jaldi aapse sampark karega.",
        "hi": "मैं इसे हमारी डिलीवरी टीम को दे रहा हूँ; AWB {awb} के लिए कोई जल्द आपसे संपर्क करेगा।",
        "ta": "இதை எங்கள் டெலிவரி குழுவிடம் ஒப்படைக்கிறேன்; AWB {awb} பற்றி விரைவில் ஒருவர் உங்களைத் தொடர்பு கொள்வார்.",
    },
    "already_done": {
        "en": "This order is already sorted: {outcome}. For anything else, you can reach {ops}.",
        "hinglish": "Yeh order ho chuka hai: {outcome}. Kuch aur chahiye toh {ops} se baat karein.",
        "hi": "यह ऑर्डर पहले ही तय हो चुका है: {outcome}। कुछ और हो तो {ops} से संपर्क करें।",
        "ta": "இந்த ஆர்டர் ஏற்கனவே முடிந்தது: {outcome}. வேறு ஏதேனும் வேண்டுமென்றால் {ops} ஐ தொடர்பு கொள்ளுங்கள்.",
    },
    "action_not_allowed": {
        "en": "For this brand our team handles that request directly. I'm passing it to them; a person will contact you shortly.",
        "hinglish": "Is brand ke liye yeh request hamari team khud dekhti hai. Main unhe de raha hoon; koi jaldi sampark karega.",
        "hi": "इस ब्रांड के लिए यह अनुरोध हमारी टीम खुद देखती है। मैं उन्हें दे रहा हूँ; कोई जल्द संपर्क करेगा।",
        "ta": "இந்த பிராண்டுக்கு இந்தக் கோரிக்கையை எங்கள் குழு நேரடியாகக் கையாளும். அவர்களிடம் ஒப்படைக்கிறேன்; விரைவில் தொடர்பு கொள்வார்கள்.",
    },
}

LANGS = ("en", "hinglish", "hi", "ta")


def t(key: str, lang: str, **kw) -> str:
    lang = lang if lang in LANGS else "en"
    return T[key][lang].format(**kw)


# tap-to-answer buttons in the customer's chat; every one of them is plain text the rules understand
QUICK_CONFIRM = {"en": ["Yes", "Change it"], "hinglish": ["Haan", "Badalna hai"], "hi": ["हाँ", "बदलना है"], "ta": ["ஆம்", "மாற்ற வேண்டும்"]}
QUICK_SLOT = {"en": {"morning": "Morning", "afternoon": "Afternoon", "evening": "Evening"},
              "hinglish": {"morning": "Subah", "afternoon": "Dopahar", "evening": "Shaam"},
              "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
              "ta": {"morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"}}
QUICK_PAY = {"en": "Pay online", "hinglish": "Online pay karunga", "hi": "ऑनलाइन भुगतान", "ta": "ஆன்லைனில் செலுத்த"}
NO_LANDMARK = {"en": "No landmark", "hinglish": "Koi landmark nahi", "hi": "कोई लैंडमार्क नहीं", "ta": "அடையாளம் இல்லை"}

TODAY = {"en": "today", "hinglish": "aaj", "hi": "आज", "ta": "இன்று"}
OR = {"en": " or ", "hinglish": " ya ", "hi": " या ", "ta": " அல்லது "}


def slot_names(slots: list[str], lang: str) -> str:
    return OR.get(lang, OR["en"]).join(slot_name(s, lang) for s in slots)


def slot_name(slot: str, lang: str) -> str:
    return SLOT_NAMES.get(lang, SLOT_NAMES["en"])[slot]
