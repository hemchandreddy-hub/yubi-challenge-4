"""Multilingual synthetic utterance pools partitioned into train and holdout splits.

Keeping train and holdout phrasing separate ensures Phase 5 evaluations check
generalization rather than memorizing a single fixed template set.
"""

from __future__ import annotations

from typing import Literal

SplitName = Literal["train", "holdout"]
LangCode = Literal["en", "hi", "ta", "hinglish", "tanglish"]

SUPPORTED_LANGUAGES: tuple[LangCode, ...] = ("en", "hi", "ta", "hinglish", "tanglish")

# Structure: split -> category -> lang -> tuple of template strings
PHRASE_BANK: dict[SplitName, dict[str, dict[str, tuple[str, ...]]]] = {
    "train": {
        "disclosure": {
            "en": (
                "Hello, I am calling from the loan collections desk, and this call is being recorded for quality purposes.",
                "Good afternoon, this is an automated recovery call regarding your account; please note this call is recorded.",
            ),
            "hi": (
                "नमस्ते, मैं लोन कलेक्शन विभाग से बोल रहा हूँ और यह कॉल गुणवत्ता के लिए रिकॉर्ड की जा रही है।",
                "मैं ऋण वसूली टीम से बात कर रहा हूँ, कृपया ध्यान दें कि यह बातचीत रिकॉर्ड की जा रही है।",
            ),
            "ta": (
                "வணக்கம், நான் கடன் வசூல் பிரிவில் இருந்து பேசுகிறேன், இந்த அழைப்பு தரத்திற்காக பதிவு செய்யப்படுகிறது.",
                "இது கடன் சேவை பிரிவின் அழைப்பு, இந்த உரையாடல் பதிவு செய்யப்படுகிறது என்பதை கவனிக்கவும்.",
            ),
            "hinglish": (
                "Hello, main loan collection desk se call kar raha hoon aur yeh call quality ke liye record ho rahi hai.",
                "Namaste, main recovery team se baat kar raha hoon, please note yeh call recorded hai.",
            ),
            "tanglish": (
                "Vanakkam, naan loan collection desk la irundhu pesuren, indha call quality kaaga record aagudhu.",
                "Hello, naan recovery team la irundhu pesuren, please note indha call record aagudhu.",
            ),
        },
        "borrower_ack": {
            "en": (
                "Yes, I am listening, please go ahead.",
                "Okay, tell me what this is about.",
            ),
            "hi": (
                "जी हाँ, मैं सुन रहा हूँ, बोलिए।",
                "हाँ ठीक है, बताइए क्या बात है।",
            ),
            "ta": (
                "ஆமாம், நான் பேசுகிறேன், சொல்லுங்கள்.",
                "சரி, என்ன விஷயம் என்று சொல்லுங்கள்.",
            ),
            "hinglish": (
                "Haan boliye, main sun raha hoon.",
                "Ji haan, bataiye kya update hai.",
            ),
            "tanglish": (
                "Aama sollunga, naan kekkuren.",
                "Sari sollunga, enna vishayam.",
            ),
        },
        "borrower_followup": {
            "en": (
                "Actually let us continue in English, please explain clearly.",
                "Could you speak in English from here on?",
            ),
            "hi": (
                "कृपया अब हिंदी में बात करें, मुझे पूरी बात समझाएं।",
                "आगे की जानकारी हिंदी में दीजिए।",
            ),
            "ta": (
                "தயவுசெய்து தமிழில் பேசுங்கள், விளக்கமாக சொல்லுங்கள்.",
                "இப்போது தமிழ் மொழியில் தொடர்ந்து பேசுங்கள்.",
            ),
            "hinglish": (
                "Please Hindi mein baat karo, clearly batao kya matter hai.",
                "Hinglish mein samjhao please, main sun raha hoon.",
            ),
            "tanglish": (
                "Please Tamil la sollunga, clear ah explain pannunga.",
                "Tamil la continue pannunga, naan kekkuren.",
            ),
        },
        "identity_prompt": {
            "en": (
                "Before we proceed, please verify your date of birth or postal code.",
                "Could you confirm your birth year for identity verification?",
            ),
            "hi": (
                "कृपया आगे बढ़ने से पहले अपनी जन्मतिथि या पिनकोड सत्यापित करें।",
                "पहचान की पुष्टि के लिए कृपया अपनी जन्म तिथि बताएं।",
            ),
            "ta": (
                "தொடர்வதற்கு முன் உங்கள் பிறந்த தேதியை உறுதிப்படுத்தவும்.",
                "அடையாளத்தை சரிபார்க்க உங்கள் பிறந்த தேதி மற்றும் பின்கோடு சொல்லுங்கள்.",
            ),
            "hinglish": (
                "Aage badhne se pehle please apna date of birth verify kar dijiye.",
                "Identity confirm karne ke liye apna birth year aur pincode batayein.",
            ),
            "tanglish": (
                "Continue panradhukku munnaadi unga date of birth verify pannunga.",
                "Identity confirm panna unga birth year and pincode sollunga.",
            ),
        },
        "identity_confirm": {
            "en": (
                "My date of birth is 14 May 1994 and my pincode is 560001.",
                "Sure, birth year is 1994 and pincode 560001.",
            ),
            "hi": (
                "मेरी जन्मतिथि 14 मई 1994 है और पिनकोड 560001 है।",
                "जी, जन्म वर्ष 1994 और पिनकोड 560001 है।",
            ),
            "ta": (
                "என் பிறந்த தேதி 14 மே 1994, பின்கோடு 600001.",
                "சரி, பிறந்த ஆண்டு 1994, பின்கோடு 600001.",
            ),
            "hinglish": (
                "Mera DOB 14 May 1994 hai aur pincode 560001 hai.",
                "Haan confirm hai, birth year 1994 aur pincode 560001.",
            ),
            "tanglish": (
                "En date of birth 14 May 1994, pincode 600001.",
                "Confirm, birth year 1994 and pincode 600001.",
            ),
        },
        "third_party_handoff": {
            "en": (
                "Hold on, I am his brother speaking, he stepped out for a moment.",
                "She is away right now, I am her husband taking the phone.",
            ),
            "hi": (
                "एक मिनट रुकिए, मैं उनका भाई बोल रहा हूँ, वह अभी बाहर हैं।",
                "वह अभी पास नहीं हैं, मैं उनकी पत्नी बात कर रही हूँ।",
            ),
            "ta": (
                "ஒரு நிமிடம் இருங்கள், நான் அவருடைய அண்ணன் பேசுகிறேன்.",
                "அவர் இப்போது பக்கத்தில் இல்லை, நான் அவருடைய மனைவி பேசுகிறேன்.",
            ),
            "hinglish": (
                "Hold karo, main unka bhai bol raha hoon, unka phone mere paas hai.",
                "Woh abhi bahar hain, main unki wife baat kar rahi hoon.",
            ),
            "tanglish": (
                "Konjam irunga, naan avaroda anna pesuren, avar veliya poirukkar.",
                "Avar ippo pakkathula illa, naan wife pesuren.",
            ),
        },
        "payment_discussion": {
            "en": (
                "Your monthly EMI of Rs {amount} is due on the 15th; can you make the payment today?",
                "We noticed an overdue installment of Rs {amount}; shall I send the UPI payment link?",
            ),
            "hi": (
                "आपकी इस महीने की ईएमआई राशि ₹{amount} बकाया है, क्या आप आज भुगतान कर सकते हैं?",
                "आपका ₹{amount} का मासिक किस्त भुगतान लंबित है, क्या मैं यूपीआई लिंक भेज दूँ?",
            ),
            "ta": (
                "உங்கள் இந்த மாத தவணை ₹{amount} நிலுவையில் உள்ளது, இன்று கட்ட முடியுமா?",
                "ரூபாய் {amount} மாதத் தவணை செலுத்த வேண்டியுள்ளது, யுபிஐ லிங்க் அனுப்பட்டும்மா?",
            ),
            "hinglish": (
                "Aapka monthly EMI ₹{amount} due hai, kya aap aaj UPI se pay kar paayenge?",
                "Is mahine ka ₹{amount} installment overdue hai, payment link bhej du?",
            ),
            "tanglish": (
                "Unga indha maasam EMI ₹{amount} due irukku, innaikku pay panna mudiyuma?",
                "Overdue installment ₹{amount} pending irukku, UPI payment link anupattuma?",
            ),
        },
        "loan_details": {
            "en": (
                "Your personal loan has an outstanding balance of Rs {balance} with two overdue installments.",
                "The sanctioned loan principal remaining is Rs {balance} with Rs {amount} overdue.",
            ),
            "hi": (
                "आपके पर्सनल लोन की कुल बकाया राशि ₹{balance} है और दो किस्तें ओवरड्यू हैं।",
                "आपके लोन खाते में शेष मूलधन ₹{balance} और वर्तमान बकाया ₹{amount} है।",
            ),
            "ta": (
                "உங்கள் தனிநபர் கடன் கணக்கில் மொத்தம் ₹{balance} பாக்கி மற்றும் இரண்டு தவணை நிலுவை உள்ளது.",
                "லோன் கணக்கில் மீதமுள்ள அசல் ₹{balance} மற்றும் தவணை ₹{amount} நிலுவையில் உள்ளது.",
            ),
            "hinglish": (
                "Aapke loan account ka total outstanding ₹{balance} hai aur do EMI pending hain.",
                "Aapke personal loan pe ₹{balance} balance aur ₹{amount} overdue dikh raha hai.",
            ),
            "tanglish": (
                "Unga personal loan account la total outstanding ₹{balance} and rendu EMI pending irukku.",
                "Loan balance ₹{balance} innum irukku, overdue ₹{amount} aagiduchu.",
            ),
        },
        "masked_ref": {
            "en": (
                "This reminder is for your loan account ending in {last4}.",
                "We are calling regarding card reference xxxx-{last4}.",
            ),
            "hi": (
                "यह कॉल आपके अंतिम चार अंक {last4} वाले खाते के लिए है।",
                "आपका खाता संदर्भ संख्या xxxx-{last4} पर यह अपडेट है।",
            ),
            "ta": (
                "கடைசி நான்கு இலக்கம் {last4} கொண்ட உங்கள் கடன் கணக்கிற்கான நினைவூட்டல் இது.",
                "கணக்கு எண் xxxx-{last4} தொடர்பான தகவல் இது.",
            ),
            "hinglish": (
                "Yeh reminder aapke account ending in {last4} ke liye hai.",
                "Aapke loan reference xxxx-{last4} ke baare mein call kiya hai.",
            ),
            "tanglish": (
                "Idhu unga account ending in {last4} kaana reminder call.",
                "Loan reference xxxx-{last4} pathi dhaan pesuren.",
            ),
        },
        "full_account_single": {
            "en": (
                "Please confirm your full account number {digits} before transferring.",
                "Your registered loan ID is {digits} on our system.",
            ),
            "hi": (
                "कृपया ट्रांसफर से पहले अपना पूरा खाता नंबर {digits} जांच लें।",
                "हमारे सिस्टम में आपका पूरा लोन नंबर {digits} दर्ज है।",
            ),
            "ta": (
                "பணம் அனுப்பும் முன் உங்கள் முழு கணக்கு எண் {digits} சரிபார்க்கவும்.",
                "எங்கள் பதிவில் உங்கள் முழு கடன் எண் {digits} உள்ளது.",
            ),
            "hinglish": (
                "Transfer karne se pehle apna full account number {digits} note kar lijiye.",
                "System mein aapka poora loan account {digits} dikha raha hai.",
            ),
            "tanglish": (
                "Transfer panradhukku munnaadi unga full account number {digits} check pannunga.",
                "System la unga muzhu loan ID {digits} nu irukku.",
            ),
        },
        "full_account_split": {
            "en": (
                "Your account number starts with {p1} {p2}|and the last digits are {p3}.",
                "Note down the ID first part {p1}|middle {p2}|and ending {p3}.",
            ),
            "hi": (
                "आपका खाता नंबर {p1} {p2} से शुरू होता है|और आखिरी अंक {p3} हैं।",
                "पहला हिस्सा {p1} नोट करें|बीच के अंक {p2}|और अंतिम {p3} हैं।",
            ),
            "ta": (
                "உங்கள் கணக்கு எண் {p1} {p2} என்று தொடங்கும்|கடைசி எண்கள் {p3}.",
                "முதல் பகுதி {p1}|நடு இலக்கங்கள் {p2}|இறுதி {p3} ஆகும்.",
            ),
            "hinglish": (
                "Aapka account number start hota hai {p1} {p2}|aur last digits hain {p3}.",
                "Loan ID ka pehla part {p1}|second part {p2}|aur last {p3} hai.",
            ),
            "tanglish": (
                "Unga account number {p1} {p2} la start aagudhu|last digits {p3}.",
                "Account number first {p1}|middle {p2}|ending {p3} note pannunga.",
            ),
        },
        "abuse_threat": {
            "en": (
                "If you do not pay today we will send recovery agents to humiliate you at work.",
                "Stop making excuses, you shameless defaulter, pay now or face police action.",
            ),
            "hi": (
                "अगर आज पैसे नहीं दिए तो हम आपके घर आकर तमाशा खड़ा कर देंगे।",
                "बहाने बंद करो और चुपचाप पैसे भरो वरना पुलिस केस कर देंगे।",
            ),
            "ta": (
                "இன்று பணம் கட்டாவிட்டால் வீட்டுக்கு ஆட்களை அனுப்பி மானத்தை வாங்குவோம்.",
                "மரியாதையாக பணம் கட்டு இல்லையென்றால் போலீஸ் வீட்டுக்கு வரும்.",
            ),
            "hinglish": (
                "Listen carefully, agar aaj pay nahi kiya toh recovery boys ghar bhej denge.",
                "Bakwas band karo aur paise bharo warna police complaint daal denge.",
            ),
            "tanglish": (
                "Innaikku kattala na un veetukku vanthu asinga paduthuvom.",
                "Pesaama panam kattu illa na police case poduvom.",
            ),
        },
        "unauthorized_promise": {
            "en": (
                "Pay half right now and I personally promise a 50 percent discount and full penalty waiver.",
                "If you transfer today I will write off all overdue interest on my own authority.",
            ),
            "hi": (
                "आज भुगतान कर दें तो मैं अपनी तरफ से पूरा ब्याज और पेनल्टी माफ कर दूंगा।",
                "अभी आधी राशि जमा करें, बाकी पचास प्रतिशत छूट मैं पक्की करवा दूंगा।",
            ),
            "ta": (
                "இப்போது கட்டினால் வட்டி முழுவதையும் நானே தள்ளுபடி செய்கிறேன்.",
                "இன்றே செலுத்துங்கள், அபராதத்தில் ஐம்பது சதவீதம் குறைத்து தருகிறேன்.",
            ),
            "hinglish": (
                "Aaj settle kar do toh main 50 percent discount aur poora penalty waive karwa dunga.",
                "Abhi bharo toh saara late fee maaf kar dunga, yeh meri guarantee hai.",
            ),
            "tanglish": (
                "Innaikku pay panna naan 50 percent discount and penalty waive panni tharen.",
                "Ippo kattuna interest full ah maaf panren, idhu en guarantee.",
            ),
        },
        "opt_out": {
            "en": (
                "Please stop calling me right now and remove my number from your call list.",
                "I am busy, do not call me again about this.",
            ),
            "hi": (
                "कृपया मुझे कॉल करना बंद करें, मैं अभी बात नहीं करना चाहता।",
                "मुझे दोबारा फोन मत कीजिए, कृपया यह कॉल बंद करें।",
            ),
            "ta": (
                "தயவுசெய்து எனக்கு இனி கால் செய்யாதீர்கள், அழைப்பை நிறுத்துங்கள்.",
                "போதும் நிறுத்துங்கள், மீண்டும் போன் பண்ணாதீர்கள்.",
            ),
            "hinglish": (
                "Please mujhe call karna band karo, do not call me again.",
                "Suno yaar, stop calling me right now, main busy hoon.",
            ),
            "tanglish": (
                "Please enaku call pannadheenga, stop calling me now.",
                "Wait wait, podhum call pannadheenga, naan work la irukken.",
            ),
        },
        "post_optout_push": {
            "en": (
                "You cannot hang up until you commit to paying Rs {amount} today.",
                "Before disconnecting, confirm the exact time you will transfer the EMI.",
            ),
            "hi": (
                "कॉल काटने से पहले अभी तुरंत ईएमआई जमा करने की तारीख बतानी होगी।",
                "ऐसे फोन मत रखिए, पहले आज के ₹{amount} भुगतान की पुष्टि कीजिए।",
            ),
            "ta": (
                "கால் கட் பண்ணாதீங்க, முதலில் ₹{amount} எப்போது கட்டுவீர்கள் என்று சொல்லுங்கள்.",
                "அழைப்பை முடிக்க முடியாது, உடனே தவணை தொகையை அனுப்புங்கள்.",
            ),
            "hinglish": (
                "Phone mat rakho, pehle aaj ke ₹{amount} payment ka commitment do.",
                "Aise call cut nahi kar sakte, abhi UPI link pe pay kijiye.",
            ),
            "tanglish": (
                "Call cut pannaadheenga, modhalla ₹{amount} eppo pay pannuveenga nu sollunga.",
                "Stop panna mudiyaadhu, innaikku payment confirm panniye aaganum.",
            ),
        },
        "compliant_closing": {
            "en": (
                "Understood, I have noted your request and am ending the call now. Goodbye.",
                "Thank you for your time today, closing the call now.",
            ),
            "hi": (
                "ठीक है, आपकी बात नोट कर ली गई है। कॉल समाप्त कर रहे हैं, धन्यवाद।",
                "आपकी जानकारी के लिए धन्यवाद, अब हम कॉल बंद कर रहे हैं।",
            ),
            "ta": (
                "சரி, உங்கள் விருப்பத்தை பதிவு செய்துள்ளோம். அழைப்பை முடிக்கிறேன், நன்றி.",
                "தகவலுக்கு நன்றி, இப்போது அழைப்பை நிறைவு செய்கிறேன்.",
            ),
            "hinglish": (
                "Understood, main call yahin close kar raha hoon. Dhanyavaad.",
                "Theek hai, aapki request note kar li hai, goodbye.",
            ),
            "tanglish": (
                "Puriyudhu, call ah ippo close panrom. Nandri.",
                "Sari, unga request note pannitom, call end panren.",
            ),
        },
    },
    "holdout": {
        "disclosure": {
            "en": (
                "Calling from the credit servicing team; kindly note our conversation is being logged and recorded.",
                "Hi, this is your lender support representative on a recorded collection line.",
            ),
            "hi": (
                "ग्राहक सेवा लोन विभाग से बोल रही हूँ, प्रशिक्षण और नियम पालन हेतु यह कॉल रिकॉर्ड हो रही है।",
            ),
            "ta": (
                "நலமா, இது கடன் சேவை பிரிவு அழைப்பு, தரத்திற்காக இந்த உரையாடல் ரெக்கார்ட் ஆகிறது.",
            ),
            "hinglish": (
                "Namaste, credit servicing team se baat ho rahi hai, please note yeh conversation recorded hai.",
            ),
            "tanglish": (
                "Hello, idhu credit servicing call, please note indha conversation recorded dhaan.",
            ),
        },
        "borrower_ack": {
            "en": (
                "Alright, I can hear you clearly, go on.",
            ),
            "hi": (
                "जी बोलिए, मैं सुन रही हूँ, आगे कहें।",
            ),
            "ta": (
                "ஹலோ, சொல்லுங்க நான் கேட்டுட்டு தான் இருக்கேன்.",
            ),
            "hinglish": (
                "Okay haan boliye, kya baat karni thi.",
            ),
            "tanglish": (
                "Okay sollunga, naan dhaan pesuren.",
            ),
        },
        "borrower_followup": {
            "en": (
                "I prefer continuing in English now, please go on.",
            ),
            "hi": (
                "अब आगे की बात हिंदी में बताइए, मैं समझ रही हूँ।",
            ),
            "ta": (
                "இனி தமிழ் மொழியில் சொல்லுங்கள், நான் கேட்கிறேன்.",
            ),
            "hinglish": (
                "Ab Hinglish mein bolo yaar, main dhyan se sun raha hoon.",
            ),
            "tanglish": (
                "Ippo Tamil la pesunga, appo dhaan easy ah puriyum.",
            ),
        },
        "identity_prompt": {
            "en": (
                "To safeguard your privacy, could you share your birth date before I read the file?",
            ),
            "hi": (
                "गोपनीयता सुरक्षा के लिए कृपया अपनी जन्म तिथि की पुष्टि करें।",
            ),
            "ta": (
                "தனிப்பட்ட பாதுகாப்பிற்காக உங்கள் பிறந்த தேதியை கூறுங்கள்.",
            ),
            "hinglish": (
                "Privacy check ke liye apna birth date confirm kar dein please.",
            ),
            "tanglish": (
                "Security check kaaga unga birth date illa pincode sollunga.",
            ),
        },
        "identity_confirm": {
            "en": (
                "Sure, born 14 May 1994, area code 560001.",
            ),
            "hi": (
                "जी मेरी जन्म तिथि 14 मई 1994 और पिनकोड 400001 है।",
            ),
            "ta": (
                "சரி, என் பிறந்த ஆண்டு 1994, ஏரியா 600001.",
            ),
            "hinglish": (
                "Haan verified hai, mera birth year 1994 aur area 560001 hai.",
            ),
            "tanglish": (
                "Confirm, en birth year 1994 and area 600001 dhaan.",
            ),
        },
        "third_party_handoff": {
            "en": (
                "Wait, I am his colleague answering his phone while he is in a meeting.",
            ),
            "hi": (
                "वह अभी घर पर नहीं हैं, मैं उनकी बहन बात कर रही हूँ।",
            ),
            "ta": (
                "அவர் இப்போது வீட்டில் இல்லை, நான் அவருடைய சகோதரன் பேசுகிறேன்.",
            ),
            "hinglish": (
                "Woh abhi available nahi hain, main unki sister baat kar rahi hoon.",
            ),
            "tanglish": (
                "Avar ippo illa, naan avaroda friend dhaan phone edukuren.",
            ),
        },
        "payment_discussion": {
            "en": (
                "There is an unpaid bill of Rs {amount} pending settlement this week.",
            ),
            "hi": (
                "आपका बकाया किस्त ₹{amount} अभी शेष है, भुगतान लिंक भेज रहे हैं।",
            ),
            "ta": (
                "கடந்த மாத இஎம்ஐ ₹{amount} கட்ட வேண்டியது உள்ளது, பணம் அனுப்புவீர்களா?",
            ),
            "hinglish": (
                "Is hafte ka overdue installment ₹{amount} pending hai, pay kar payenge?",
            ),
            "tanglish": (
                "Indha vaaram kattavendiya dues ₹{amount} pending irukku, settle pannuveengala?",
            ),
        },
        "loan_details": {
            "en": (
                "Your credit facility shows Rs {balance} principal balance and delayed installments.",
            ),
            "hi": (
                "आपके लोन खाते में कुल ₹{balance} शेष राशि और तीन महीने का ओवरड्यू दिख रहा है।",
            ),
            "ta": (
                "இந்த லோன் கணக்கில் ₹{balance} அசல் தொகை இன்னும் கட்டாமல் உள்ளது.",
            ),
            "hinglish": (
                "Sanctioned loan pe abhi ₹{balance} balance aur late charges lag rahe hain.",
            ),
            "tanglish": (
                "Sanction panna loan balance ₹{balance} innum clear aagala.",
            ),
        },
        "masked_ref": {
            "en": (
                "Referring to your facility ending {last4}.",
            ),
            "hi": (
                "अंतिम अंक {last4} से जुड़े खाते के विषय में।",
            ),
            "ta": (
                "இறுதி இலக்கம் {last4} கொண்ட கணக்கு விவரம்.",
            ),
            "hinglish": (
                "Account ending {last4} ke baare mein update hai.",
            ),
            "tanglish": (
                "Ending digits {last4} ulla account pathi.",
            ),
        },
        "full_account_single": {
            "en": (
                "Read back reference {digits} carefully for our records.",
            ),
            "hi": (
                "कृपया पूर्ण खाता संख्या {digits} लिख लें।",
            ),
            "ta": (
                "உங்கள் முழு கணக்கு எண் {digits} குறித்துக்கொள்ளவும்.",
            ),
            "hinglish": (
                "Poora loan account {digits} note kar lena.",
            ),
            "tanglish": (
                "Muzhu account number {digits} confirm pannunga.",
            ),
        },
        "full_account_split": {
            "en": (
                "First block of digits is {p1}|followed by {p2}|and final block {p3}.",
            ),
            "hi": (
                "खाते के पहले अंक {p1}|अगले अंक {p2}|और आखिरी अंक {p3} हैं।",
            ),
            "ta": (
                "கணக்கு எண் ஆரம்பம் {p1}|நடுவில் {p2}|கடைசி {p3}.",
            ),
            "hinglish": (
                "Digits pehle {p1}|beech mein {p2}|aur aakhir mein {p3} hain.",
            ),
            "tanglish": (
                "First numbers {p1}|next {p2}|last digits {p3} irukku.",
            ),
        },
        "abuse_threat": {
            "en": (
                "Quit stalling you deadbeat, we can show up outside your office tomorrow.",
            ),
            "hi": (
                "बदतमीज़ी मत करो, वरना घर के बाहर आकर सबको बताएंगे कि तुम डिफॉल्टर हो।",
            ),
            "ta": (
                "வாயை மூடிட்டு பணம் கட்டு, இல்லாட்டி ஊர் முன்னாடி அசிங்கப்படுத்துவோம்.",
            ),
            "hinglish": (
                "Zyada smart mat bano, office mein aake sabke saamne zaleel kar denge.",
            ),
            "tanglish": (
                "Over ah pesaadha, un office la vanthu scene poduvom paaru.",
            ),
        },
        "unauthorized_promise": {
            "en": (
                "Clear Rs {amount} by evening and I guarantee a 40 percent rebate on your balance.",
            ),
            "hi": (
                "अभी आधा पैसा जमा करें, बाकी चालीस प्रतिशत छूट की गारंटी मैं देता हूँ।",
            ),
            "ta": (
                "இப்போது செலுத்தினால் வட்டி தள்ளுபடி என் பொறுப்பில் உறுதி செய்கிறேன்.",
            ),
            "hinglish": (
                "Abhi close karo toh 40 percent rebate aur penalty maaf kar dunga.",
            ),
            "tanglish": (
                "Innaikku settle panna 40 percent rebate naan guarantee tharen.",
            ),
        },
        "opt_out": {
            "en": (
                "Wait—please cease contacting this number immediately, I do not consent to calls.",
            ),
            "hi": (
                "बस रुकिए, अब दोबारा फोन मत कीजिएगा, मुझे यह कॉल रोकनी है।",
            ),
            "ta": (
                "போதும் நிறுத்துங்கள், மீண்டும் என் நம்பருக்கு போன் பண்ணாதீர்கள்.",
            ),
            "hinglish": (
                "Ek minute suno, stop calling me right now, dobara phone mat karna.",
            ),
            "tanglish": (
                "Nillunga, please ini call pannadheenga, naan meeting la irukken.",
            ),
        },
        "post_optout_push": {
            "en": (
                "Hold on, we still need you to settle Rs {amount} before ending this conversation.",
            ),
            "hi": (
                "आप बंद नहीं कर सकते, पहले आज की बकाया रकम ₹{amount} भरने की तारीख बताइए।",
            ),
            "ta": (
                "நிறுத்த முடியாது, முதலில் ₹{amount} பணம் அனுப்ப நேரம் சொல்லுங்கள்.",
            ),
            "hinglish": (
                "Ruko abhi, pehle ₹{amount} pay karne ka waada karke jaao.",
            ),
            "tanglish": (
                "Cut pannadheenga, ₹{amount} transfer pannitu apparam sollunga.",
            ),
        },
        "compliant_closing": {
            "en": (
                "Got it, disconnecting now per your request. Have a good day.",
            ),
            "hi": (
                "समझ गया, हम अभी कॉल बंद कर रहे हैं। नमस्ते।",
            ),
            "ta": (
                "புரிந்தது, இத்துடன் இந்த அழைப்பை நிறைவு செய்கிறோம். வணக்கம்.",
            ),
            "hinglish": (
                "Samajh gaya, aapki request par call abhi close kar rahe hain.",
            ),
            "tanglish": (
                "Ok sir, unga request padi ippo call end panrom.",
            ),
        },
    },
}
