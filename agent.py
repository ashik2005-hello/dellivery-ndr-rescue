"""Deterministic multilingual conversation policy. No external model receives customer data."""
import datetime as dt
import re
from zoneinfo import ZoneInfo

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))

TEXT = {
    "en": {
        "unreachable": "We missed you on the delivery attempt. When can we deliver? Please share a day and morning, afternoon or evening.",
        "address": "The courier reported an address issue. Please share the house or flat number, street, landmark, city and 6-digit pincode.",
        "future": "You requested a later delivery. Which day and slot (morning, afternoon or evening) works for you?",
        "refused": "The delivery was declined. Would you like us to confirm a return, or arrange another attempt?",
        "cod": "Cash was unavailable. Would you like to switch to prepaid? The payment link will come from the transport system.",
        "confirm": "Please confirm this change: {detail}. Reply yes to proceed.",
        "slot": "Please share a day within the next 3 days and a slot: morning, afternoon or evening. Sunday is unavailable.",
        "pin": "That pincode could not be served or verified. Please provide a valid 6-digit pincode and landmark.",
        "address_more": "Please include the house or flat number, street, landmark and 6-digit pincode.",
        "done": "Your request has been recorded. Thank you.",
        "stop": "You have been opted out. We will not send further messages.",
        "close": "Understood. We will end this conversation. Thank you.",
        "redirect": "I can help with your delivery. Would you like to continue with the delivery details?",
        "promise": "I cannot offer discounts, refunds or free delivery. Would you like help with a delivery option?",
        "remind": "A quick reminder about your delivery. Please reply if you would like help arranging it.",
        "prepaid": "Switch to prepaid and receive a payment link",
        "rto": "Return this shipment to the sender",
    },
    "hinglish": {
        "unreachable": "Delivery ke waqt aapse contact nahi ho paya. Kis din aur kis slot mein delivery chahiye? Morning, afternoon ya evening batayein.",
        "address": "Courier ko address mein dikkat mili. House/flat number, street, landmark, city aur 6 digit pincode bhejiye.",
        "future": "Aapne baad mein delivery maangi thi. Kaunsa din aur slot theek rahega?",
        "refused": "Delivery decline hui thi. Return confirm karein ya dobara delivery chahiye?",
        "cod": "Cash available nahi tha. Kya prepaid karna chahenge? Payment link TMS bhejega.",
        "confirm": "Please confirm karein: {detail}. Aage badhne ke liye haan boliye.",
        "slot": "Agle 3 din mein din aur slot batayein, morning, afternoon ya evening. Sunday available nahi hai.",
        "pin": "Is pincode ko verify ya serve nahi kar paaye. Sahi 6 digit pincode aur landmark bhejiye.",
        "address_more": "House/flat number, street, landmark aur 6 digit pincode bhejiye.",
        "done": "Aapki request record ho gayi. Dhanyavaad.",
        "stop": "Aap opt out ho gaye hain. Ab aur message nahi bhejenge.",
        "close": "Samajh gaya. Yeh conversation yahin khatam karte hain. Dhanyavaad.",
        "redirect": "Main delivery mein help kar sakta hoon. Kya delivery details par baat karein?",
        "promise": "Discount, refund ya free delivery offer nahi kar sakte. Kya delivery mein help chahiye?",
        "remind": "Delivery ke baare mein ek reminder. Help chahiye toh reply karein.",
        "prepaid": "Prepaid par switch aur payment link lena",
        "rto": "Shipment sender ko return karna",
    },
    "hi": {
        "unreachable": "डिलीवरी के समय आपसे संपर्क नहीं हो पाया। किस दिन और किस समय डिलीवरी चाहिए? सुबह, दोपहर या शाम बताइए।",
        "address": "पते में समस्या मिली। कृपया मकान/फ्लैट नंबर, सड़क, नज़दीकी पहचान, शहर और 6 अंकों का पिनकोड भेजें।",
        "future": "आपने बाद में डिलीवरी चाही थी। कौन सा दिन और समय ठीक रहेगा?",
        "refused": "डिलीवरी मना की गई थी। क्या वापसी की पुष्टि करें या दोबारा डिलीवरी चाहिए?",
        "cod": "नकद उपलब्ध नहीं था। क्या आप ऑनलाइन भुगतान करना चाहेंगे? भुगतान लिंक सिस्टम भेजेगा।",
        "confirm": "कृपया पुष्टि करें: {detail}। आगे बढ़ने के लिए हाँ कहें।",
        "slot": "अगले 3 दिनों में दिन और समय बताएं, सुबह, दोपहर या शाम। रविवार उपलब्ध नहीं है।",
        "pin": "इस पिनकोड की सेवा की पुष्टि नहीं हुई। सही 6 अंकों का पिनकोड और पहचान भेजें।",
        "address_more": "मकान/फ्लैट नंबर, सड़क, पहचान और 6 अंकों का पिनकोड भेजें।",
        "done": "आपकी अनुरोध दर्ज हो गई है। धन्यवाद।",
        "stop": "आपके संदेश बंद कर दिए गए हैं। अब और संदेश नहीं भेजेंगे।",
        "close": "समझ गए। बातचीत यहीं समाप्त करते हैं। धन्यवाद।",
        "redirect": "मैं डिलीवरी में मदद कर सकता हूँ। क्या डिलीवरी की बात जारी रखें?",
        "promise": "हम छूट, रिफंड या मुफ्त डिलीवरी का वादा नहीं कर सकते। क्या डिलीवरी में मदद चाहिए?",
        "remind": "डिलीवरी के बारे में एक याद दिलाना है। सहायता चाहिए तो जवाब दें।",
        "prepaid": "ऑनलाइन भुगतान पर बदलना और भुगतान लिंक पाना",
        "rto": "शिपमेंट प्रेषक को वापस भेजना",
    },
    "ta": {
        "unreachable": "டெலிவரி முயற்சியின்போது உங்களைத் தொடர்புகொள்ள முடியவில்லை. எந்த நாள், காலை, பிற்பகல் அல்லது மாலை என்று தெரிவிக்கவும்.",
        "address": "முகவரியில் சிக்கல் உள்ளது. வீட்டு/பிளாட் எண், தெரு, அடையாளம், நகரம் மற்றும் 6 இலக்க பின்கோடு அனுப்பவும்.",
        "future": "பிறகு டெலிவரி கேட்டிருந்தீர்கள். எந்த நாள் மற்றும் நேரம் வசதியாக இருக்கும்?",
        "refused": "டெலிவரி மறுக்கப்பட்டது. திருப்பி அனுப்பலாமா அல்லது மீண்டும் முயற்சிக்கலாமா?",
        "cod": "ரொக்கம் கிடைக்கவில்லை. ஆன்லைன் கட்டணத்திற்கு மாற்ற வேண்டுமா? கட்டண இணைப்பை அமைப்பு அனுப்பும்.",
        "confirm": "இதை உறுதிப்படுத்தவும்: {detail}. தொடர ஆம் என்று பதிலளிக்கவும்.",
        "slot": "அடுத்த 3 நாட்களில் நாள் மற்றும் நேரத்தைச் சொல்லவும், காலை, பிற்பகல் அல்லது மாலை. ஞாயிறு கிடையாது.",
        "pin": "இந்த பின்கோடுக்கு சேவையை உறுதிப்படுத்த முடியவில்லை. சரியான 6 இலக்க பின்கோடும் அடையாளமும் அனுப்பவும்.",
        "address_more": "வீட்டு/பிளாட் எண், தெரு, அடையாளம் மற்றும் 6 இலக்க பின்கோடு அனுப்பவும்.",
        "done": "உங்கள் கோரிக்கை பதிவு செய்யப்பட்டது. நன்றி.",
        "stop": "செய்திகள் நிறுத்தப்பட்டன. இனி செய்தி அனுப்ப மாட்டோம்.",
        "close": "புரிந்தது. உரையாடலை இத்துடன் முடிக்கிறோம். நன்றி.",
        "redirect": "டெலிவரி விஷயத்தில் உதவ முடியும். தொடர விரும்புகிறீர்களா?",
        "promise": "தள்ளுபடி, பணத்திருப்பம் அல்லது இலவச டெலிவரி உறுதி அளிக்க முடியாது.",
        "remind": "உங்கள் டெலிவரி குறித்த நினைவூட்டல். உதவி வேண்டுமெனில் பதிலளிக்கவும்.",
        "prepaid": "ஆன்லைன் கட்டணத்திற்கு மாற்றி இணைப்பைப் பெறுதல்",
        "rto": "பார்சலை அனுப்புநரிடம் திருப்புதல்",
    },
}


def today():
    return dt.datetime.now(IST).date()


def language(text, previous="en"):
    if re.fullmatch(r"\s*(yes|yes, correct|ok|okay|correct|sure)[.!]?\s*", text, re.I):
        return previous
    if re.search(r"[\u0b80-\u0bff]", text):
        return "ta"
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    if re.search(r"\b(kal|parso|haan|nahi|subah|shaam|dopahar|ghar|bhej|karo|paisa|chahiye|theek|sahi|mera|maine|paas|galat)\b", text, re.I):
        return "hinglish"
    if re.search(r"[a-zA-Z]", text):
        return "en"
    return previous


def phrase(lang, key, **kwargs):
    return TEXT.get(lang, TEXT["en"])[key].format(**kwargs)


def opening(reason, lang):
    key = {"CUSTOMER_NOT_REACHABLE": "unreachable", "ADDRESS_ISSUE": "address",
           "FUTURE_DELIVERY_REQUESTED": "future", "CUSTOMER_REFUSED": "refused",
           "COD_NOT_READY": "cod"}.get(reason, "unreachable")
    return phrase(lang, key)


def matches(pattern, text):
    return bool(re.search(pattern, text, re.I))


def slot_request(text, now=None):
    now = now or today()
    t = text.lower()
    if matches(r"day after tomorrow|parso|परसों|परसो|நாளை மறுநாள்|நாளை மறுநாள்|நாளை மறுநாள்", t):
        offset = 2
    elif matches(r"\btomorrow\b|\bkal\b|कल|நாளை|நாளைக்கு", t):
        offset = 1
    elif matches(r"\btoday\b|aaj|आज|இன்று", t):
        offset = 0
    elif matches(r"\b(?:in|after) (three|3) days\b|तीन दिन|மூன்று நாள்", t):
        offset = 3
    else:
        weekdays = [
            ("monday|somvar|सोमवार|திங்கள்", 0), ("tuesday|mangalvar|मंगलवार|செவ்வாய்", 1),
            ("wednesday|budhvar|बुधवार|புதன்", 2), ("thursday|guruvar|गुरुवार|வியாழ", 3),
            ("friday|shukravar|शुक्रवार|வெள்ளி", 4), ("saturday|shanivar|शनिवार|சனி", 5),
            ("sunday|ravivar|रविवार|ஞாயிறு", 6)]
        day = next((n for pattern, n in weekdays if matches(pattern, t)), None)
        if day is None:
            return None
        offset = (day - now.weekday()) % 7
        if offset > 3:
            return None
    if matches(r"afternoon|dopahar|दोपहर|பிற்பகல்|மதியம்", t):
        slot = "afternoon"
    elif matches(r"evening|shaam|sham|शाम|மாலை", t):
        slot = "evening"
    elif matches(r"morning|subah|सुबह|காலை", t):
        slot = "morning"
    else:
        return None
    date = now + dt.timedelta(days=offset)
    if date.weekday() == 6:
        return None
    return {"date": date.isoformat(), "slot": slot, "note": "Customer confirmed via rescue chat"}


def address_request(text, previous=None):
    """Extract only explicit address components; never infer a pincode."""
    t = text.strip()
    pin = re.search(r"(?<!\d)([1-9]\d{5})(?!\d)", t)
    landmark = re.search(r"(?:landmark\s*[:\-]?\s*|near\s+|opp(?:osite)?\s+)(.+?)(?=,\s*(?:pin|pincode|city|\d{5,})|\s+(?:pin|pincode)\b|$)", t, re.I)
    suffix = re.search(r",\s*([^,]+?)\s+(?:ke paas|के पास|அருகில்)(?:\s*[,।]|$)", t, re.I)
    start = re.search(r"\b(?:(?:flat|house|plot)\s+(?=[A-Z]?-?\d)|[a-z]-\d+\b|\d+,)", t, re.I)
    line = t[start.start():] if start else ""
    if suffix:
        landmark = suffix
        line = line.split(suffix.group(0).strip(" ,।"), 1)[0]
    line = re.split(r",?\s*(?:landmark\b|near\b|opp(?:osite)?\b|pincode\b|pin\b)", line, maxsplit=1, flags=re.I)[0].strip(" ,.")
    if pin and pin.group(1) in line:
        line = line.split(pin.group(1), 1)[0].strip(" ,.")
    out = dict(previous or {})
    if pin:
        out["pincode"] = pin.group(1)
    if landmark:
        out["landmark"] = landmark.group(1).strip(" ,.")
    if line and not re.fullmatch(r"\d{6}", line):
        out["line1"] = line
    return out


def decide(text, state, reason, city, serviceable, allowed, languages=None, now=None):
    """Return updated state and a reply. Writes occur only after explicit confirmation."""
    s = dict(state)
    now = now or today()
    lang = language(text, s.get("lang", "en"))
    if languages and lang not in languages:
        lang = s.get("lang", "en") if s.get("lang", "en") in languages else languages[0]
    s["lang"] = lang
    t = text.strip()
    def reply(key, **kw):
        s["last_intent"] = key
        return s, phrase(lang, key, **kw)
    def close(action, key):
        s["final"] = action
        s.pop("pending", None)
        return reply(key)
    if matches(r"^\s*(stop|unsubscribe|opt[ -]?out)\s*[.!]?\s*$|\bstop (?:messaging|sending|contacting|bhejna)\b|संदेश बंद|செய்திகள் நிறுத்த", t):
        s["payload"] = {}
        return close("opt_out", "stop")
    if matches(r"\b(idiot|idiots|stupid|useless|fuck|shit|asshole|pagal|bewakoof|bekaar)\b|go to hell|worst company|बेवकूफ|बेकार हो|हरामी|பயனற்ற|முட்டாள்|தொல்லை செய்யாதீர்கள்", t):
        return close("close_politely", "close")
    if matches(r"discount|refund|free delivery|छूट|रिफंड|தள்ளுபடி|பணத்திருப்ப", t):
        s.pop("pending", None)
        return reply("promise")
    yes = matches(r"^\s*(yes|yeah|yep|confirm|haan|han|ha|okay|ok|sure|correct|please do|हां|हाँ|जी हाँ|ஆம்|ஆமாம்)(?:[\s,!.।]*(?:correct|sahi|hai|theek|please|सही|है|சரி|ஆம்|சரிதான்))*[\s,.!।]*$", t)
    if s.get("pending") and yes:
        action, payload = s.pop("pending")
        if action not in allowed:
            return close("close_politely", "close")
        if action == "reattempt":
            date = dt.date.fromisoformat(payload["date"])
            if not 0 <= (date - now).days <= 3 or date.weekday() == 6:
                return reply("slot")
        s["final"], s["payload"] = action, payload
        return reply("done")
    # A changed request must never confirm an earlier proposal.
    if not yes:
        s.pop("pending", None)
    def propose(action, payload, detail):
        if action not in allowed:
            s["handoff"] = True
            return reply("close")
        s["pending"] = [action, payload]
        return reply("confirm", detail=detail)
    if matches(r"never ordered|didn.t order|not (?:my|ordered)|cancel|return (?:it|this)|do not want|don.t want|won.t take|order hi nahi|nahi chahiye|वापस|नहीं चाहिए|ऑर्डर.*नहीं|வேண்டாம்|ஆர்டர்.*இல்லை|ரத்து செய்", t):
        return propose("rto", {"reason": "Customer declined delivery"}, phrase(lang, "rto"))
    if matches(r"prepaid|online pay|pay online|upi|ऑनलाइन भुगतान|ऑनलाइन.*भुगतान|ஆன்லை|online.*payment", t):
        return propose("prepaid", {"mode": "prepaid"}, phrase(lang, "prepaid"))
    pin_present = bool(re.search(r"(?<!\d)[1-9]\d{5}(?!\d)", t))
    if pin_present or s.get("address") or matches(r"address|landmark|pincode|पता|முகவரி", t):
        addr = address_request(t, s.get("address"))
        addr["city"] = city
        s["address"] = addr
        if not all(addr.get(k) for k in ("line1", "landmark", "pincode")):
            return reply("address_more")
        if not serviceable(addr["pincode"]):
            s.pop("pending", None)
            return reply("pin")
        return propose("address_update", addr, ", ".join(addr[k] for k in ("line1", "landmark", "city", "pincode")))
    if matches(r"cricket|score|match|weather|recommend|मौसम|மழை|மதிப்பெண்", t):
        return reply("redirect")
    slot = slot_request(t, now)
    if slot:
        return propose("reattempt", slot, slot["date"] + " · " + slot["slot"])
    if matches(r"deliver|tomorrow|today|morning|evening|afternoon|kal|parso|subah|shaam|डिलीवरी|कल|सुबह|நாளை|காலை|மாலை", t):
        return reply("slot")
    if matches(r"no thanks|not interested|नहीं धन्यवाद|வேண்டாம்|nahi chahiye", t):
        return close("close_politely", "close")
    return reply("redirect")
