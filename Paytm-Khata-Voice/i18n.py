import re

LANGS = ('en', 'hi', 'te')


def norm_lang(lang: str | None) -> str:
    s = (lang or 'en').strip()[:2].lower()
    return s if s in LANGS else 'en'


def detect_utterance_lang(text: str | None, default_lang: str = 'en') -> str:
    q = (text or '').strip()
    fb = norm_lang(default_lang)
    if not q:
        return fb
    has_te = bool(re.search(r'[\u0C00-\u0C7F]', q))
    has_hi = bool(re.search(r'[\u0900-\u097F]', q))
    if has_te and not has_hi:
        return 'te'
    if has_hi and not has_te:
        return 'hi'
    if has_te and has_hi:
        return fb
    ql = q.lower()
    te_words = bool(re.search(r'\b(entha|baaki undi|appu|aruvu|teesukunnadu|teesukunnaru|ichadu|ichaadu|ichindi|kattadu|avunu|vellandi|cheppandi)\b', ql))
    hi_words = bool(re.search(r'\b(kitna|baki hai|baaki hai|udhaar|udhar|le liya|le gaya|chukaya|wapas|batao|haan|nahi)\b', ql))
    if te_words and not hi_words:
        return 'te'
    if hi_words and not te_words:
        return 'hi'
    en_words = bool(re.search(r'\b(how|much|owe|owes|what|who|show|bring|balance|credit|payment|paid|took|today|totals|risk|risky|cautious|add|new|customer|confirm|yes|cancel|void|correct|status|headroom|another|delete|share|export|does|anything)\b', ql))
    if en_words and not te_words and not hi_words:
        # Pure English utterance -> reply in English; if mixed with unknown/ambiguous, fallback to selected
        return 'en'
    return fb


TEXT = {
    'en': {
        'cancelled': 'Cancelled.',
        'review_draft': 'Review the draft and say yes or tap to confirm.',
        'review_customer': 'Review the customer details and say yes or tap to confirm.',
        'find_customer_first': 'Please find the customer by name first.',
        'not_found': 'I couldn’t find that customer.',
        'no_entries': 'No entries.',
        'specify_entry': 'Please specify the entry number.',
        'specify_customer_amount': 'Please specify the customer and amount.',
        'voided': 'Entry voided.',
        'saved_no_phone': 'Saved as unconfirmed. No phone number.',
        'saved_stopped': 'Saved as unconfirmed. Updates stopped.',
        'saved_cash_off': 'Saved as unconfirmed. Cash confirmations are off.',
        'messaging_disabled': 'Messaging disabled.',
        'rate_limit': 'Message limit reached. No new confirmation sent.',
        'confirmation_sent': 'Confirmation sent. Still unconfirmed.',
        'didnt_catch': 'Didn’t catch that. Please try again.',
        'blocked': 'I can only manage shop records and send entry confirmations.',
        'credit_word': 'Credit',
        'payment_word': 'Payment',
        'settle_word': 'Settle',
        'void_word': 'Void',
        'confirm_or_dispute': 'Confirm or dispute',
    },
    'hi': {
        'cancelled': 'रद्द किया गया।',
        'review_draft': 'ड्राफ्ट देखें और पक्का करने के लिए हाँ बोलें या टैप करें।',
        'review_customer': 'ग्राहक का विवरण देखें और पक्का करने के लिए हाँ बोलें या टैप करें।',
        'find_customer_first': 'कृपया पहले ग्राहक का नाम खोजें।',
        'not_found': 'यह ग्राहक नहीं मिला।',
        'no_entries': 'कोई प्रविष्टि नहीं है।',
        'specify_entry': 'कृपया प्रविष्टि नंबर बताएं।',
        'specify_customer_amount': 'कृपया ग्राहक और राशि बताएं।',
        'voided': 'प्रविष्टि रद्द की गई।',
        'saved_no_phone': 'बिना पुष्टि के सहेजा गया। फोन नंबर नहीं है।',
        'saved_stopped': 'बिना पुष्टि के सहेजा गया। संदेश बंद हैं।',
        'saved_cash_off': 'बिना पुष्टि के सहेजा गया। नकद पुष्टि बंद है।',
        'messaging_disabled': 'संदेश बंद हैं।',
        'rate_limit': 'संदेश सीमा पूरी हो गई। नया संदेश नहीं भेजा गया।',
        'confirmation_sent': 'पुष्टि संदेश भेज दिया। अभी पुष्टि बाकी है।',
        'didnt_catch': 'समझ नहीं आया। कृपया फिर से बोलें।',
        'blocked': 'मैं सिर्फ दुकान का खाता और पुष्टि के संदेश संभाल सकता हूँ।',
        'credit_word': 'उधार',
        'payment_word': 'भुगतान',
        'settle_word': 'निपटान',
        'void_word': 'रद्द',
        'confirm_or_dispute': 'पुष्टि करें या आपत्ति करें',
    },
    'te': {
        'cancelled': 'రద్దు చేయబడింది.',
        'review_draft': 'వివరాలు చూసి నిర్ధారించడానికి అవును అని చెప్పండి లేదా నొక్కండి.',
        'review_customer': 'కస్టమర్ వివరాలు చూసి నిర్ధారించడానికి అవును అని చెప్పండి లేదా నొక్కండి.',
        'find_customer_first': 'దయచేసి ముందుగా కస్టమర్ పేరును వెతకండి.',
        'not_found': 'ఈ కస్టమర్ కనిపించలేదు.',
        'no_entries': 'నమోదులు లేవు.',
        'specify_entry': 'దయచేసి నమోదు సంఖ్యను చెప్పండి.',
        'specify_customer_amount': 'దయచేసి కస్టమర్ పేరు మరియు మొత్తం చెప్పండి.',
        'voided': 'నమోదు రద్దు చేయబడింది.',
        'saved_no_phone': 'నిర్ధారణ కానిదిగా సేవ్ చేయబడింది. ఫోన్ నంబర్ లేదు.',
        'saved_stopped': 'నిర్ధారణ కానిదిగా సేవ్ చేయబడింది. సందేశాలు ఆపబడ్డాయి.',
        'saved_cash_off': 'నిర్ధారణ కానిదిగా సేవ్ చేయబడింది. నగదు నిర్ధారణ ఆఫ్‌లో ఉంది.',
        'messaging_disabled': 'సందేశాలు ఆపబడ్డాయి.',
        'rate_limit': 'సందేశ పరిమితి పూర్తయింది. కొత్త సందేశం పంపలేదు.',
        'confirmation_sent': 'నిర్ధారణ సందేశం పంపాం. ఇంకా నిర్ధారణ కాలేదు.',
        'didnt_catch': 'స్పష్టంగా వినిపించలేదు. దయచేసి మళ్లీ ప్రయత్నించండి.',
        'blocked': 'ఖాతా వివరాలు, నిర్ధారణ సందేశాలకు మాత్రమే అనుమతి ఉంది.',
        'credit_word': 'అప్పు',
        'payment_word': 'చెల్లింపు',
        'settle_word': 'పూర్తి చెల్లింపు',
        'void_word': 'రద్దు',
        'confirm_or_dispute': 'నిర్ధారించండి లేదా అభ్యంతరం చెప్పండి',
    },
}


def t(key: str, lang: str = 'en') -> str:
    l = norm_lang(lang)
    return TEXT.get(l, TEXT['en']).get(key, TEXT['en'].get(key, key))


def ask_add_customer_msg(name: str, lang: str = 'en') -> str:
    l = norm_lang(lang)
    if l == 'hi':
        return f'क्या {name} को नया ग्राहक जोड़ें?'
    if l == 'te':
        return f'{name} ను కొత్త కస్టమర్‌గా జోడించాలా?'
    return f'Add {name} as a new customer?'


def duplicate_customer_msg(names_str: str, clean: str, lang: str = 'en') -> str:
    l = norm_lang(lang)
    if l == 'hi':
        return f'मिलता-जुलता ग्राहक मिला ({names_str})। मौजूदा उपयोग करें या {clean} को नया ग्राहक जोड़ें?'
    if l == 'te':
        return f'ఇదే పేరుతో కస్టమర్ ఉన్నారు ({names_str}). ఉన్నవారిని వాడాలా లేదా {clean} ను కొత్త కస్టమర్‌గా జోడించాలా?'
    return f'Similar customer found ({names_str}). Use existing or add {clean} as a new customer?'


def propose_customer_msg(name: str, phone: str | None, lang: str = 'en') -> str:
    l = norm_lang(lang)
    if l == 'hi':
        return f'नया ग्राहक {name}' + (f', फोन {phone}' if phone else ', बिना फोन नंबर') + '। पक्का करें?'
    if l == 'te':
        return f'కొత్త కస్టమర్ {name}' + (f', ఫోన్ {phone}' if phone else ', ఫోన్ నంబర్ లేదు') + '. నిర్ధారించాలా?'
    return f'Add new customer {name}' + (f', phone {phone}' if phone else ', no phone number') + '. Confirm?'


def customer_added_msg(name: str, has_phone: bool, lang: str = 'en') -> str:
    l = norm_lang(lang)
    if l == 'hi':
        return f'{name} जोड़ा गया।' + ('' if has_phone else ' फोन नंबर नहीं है।')
    if l == 'te':
        return f'{name} జోడించబడింది.' + ('' if has_phone else ' ఫోన్ నంబర్ లేదు.')
    return f'Added {name}.' + ('' if has_phone else ' No phone number.')


def qr_paid_msg(name: str, amount: str, lang: str = 'en') -> str:
    l = norm_lang(lang)
    if l == 'hi':
        return f'{name} ने QR से {amount} भुगतान किया। भुगतान सत्यापित।'
    if l == 'te':
        return f'{name} QR ద్వారా {amount} చెల్లించారు. చెల్లింపు నిర్ధారించబడింది.'
    return f'{name} paid {amount} by QR. Payment verified.'


def notice_msg(ev: str, name: str, amount: str | None = None, other: str | None = None, lang: str = 'en') -> str:
    l = norm_lang(lang)
    if ev == 'STOP':
        if l == 'hi':
            return f'{name} ने संदेश रोक दिए हैं।'
        if l == 'te':
            return f'{name} సందేశాలను ఆపివేశారు.'
        return f'{name} stopped updates.'
    if ev == 'CONFIRMED':
        if l == 'hi':
            return f'{name} ने {amount} की पुष्टि की।'
        if l == 'te':
            return f'{name} {amount} ను నిర్ధారించారు.'
        return f'{name} confirmed {amount}.'
    if ev == 'DISPUTED':
        if l == 'hi':
            base = f'{name} ने {amount} पर आपत्ति की।'
            return base + (f' उनके अनुसार {other}।' if other else '')
        if l == 'te':
            base = f'{name} {amount} పై అభ్యంతరం చెప్పారు.'
            return base + (f' వారి ప్రకారం {other}.' if other else '')
        base = f'{name} disputed {amount}.'
        return base + (f' They say {other}.' if other else '')
    if ev == 'UNCONFIRMED':
        if l == 'hi':
            return f'{name}, {amount} अभी भी बिना पुष्टि के है।'
        if l == 'te':
            return f'{name}, {amount} ఇంకా నిర్ధారణ కాలేదు.'
        return f'{name}, {amount} remains unconfirmed.'
    return ''


def whatsapp_msg(shop: str, kind: str, amount: str, date_str: str, url: str, lang: str = 'en') -> str:
    l = norm_lang(lang)
    k = t('payment_word' if kind == 'payment' else 'credit_word', l)
    if l == 'hi':
        return f'{shop} · {k} {amount} ({date_str})। कृपया पुष्टि करें या आपत्ति दर्ज करें: {url}'
    if l == 'te':
        return f'{shop} · {k} {amount} ({date_str}). దయచేసి నిర్ధారించండి లేదా అభ్యంతరం చెప్పండి: {url}'
    return f'{shop} · {k} {amount} ({date_str}). Please confirm or dispute: {url}'


# ---- Collections agent wording ---------------------------------------------
_REMINDER = {
    'en': {
        'gentle': 'Namaste {name}, a friendly note from {shop}: your khata balance is {amount}. Please pay when convenient. Thank you!',
        'due': 'Namaste {name}, your khata balance at {shop} is {amount}, pending for {days} days. Please clear it this week. Thank you!',
        'firm': 'Namaste {name}, your khata balance at {shop} is {amount}, pending for {days} days. Please pay it soon so we can continue credit. Thank you.',
    },
    'hi': {
        'gentle': 'नमस्ते {name}, {shop} से याद दिलाना: आपका बकाया {amount} है। सुविधा अनुसार चुका दें। धन्यवाद!',
        'due': 'नमस्ते {name}, {shop} में आपका बकाया {amount} है, {days} दिन से बाकी। कृपया इस हफ्ते चुका दें। धन्यवाद!',
        'firm': 'नमस्ते {name}, {shop} में आपका बकाया {amount} है, {days} दिन से बाकी। उधार जारी रखने के लिए कृपया जल्द चुकाएँ। धन्यवाद।',
    },
    'te': {
        'gentle': 'నమస్తే {name}, {shop} నుండి గుర్తు: మీ బాకీ {amount}. వీలైనప్పుడు చెల్లించండి. ధన్యవాదాలు!',
        'due': 'నమస్తే {name}, {shop}లో మీ బాకీ {amount}, {days} రోజులుగా ఉంది. దయచేసి ఈ వారం చెల్లించండి. ధన్యవాదాలు!',
        'firm': 'నమస్తే {name}, {shop}లో మీ బాకీ {amount}, {days} రోజులుగా ఉంది. అప్పు కొనసాగాలంటే దయచేసి త్వరగా చెల్లించండి. ధన్యవాదాలు.',
    },
}
_PAY_LINE = {'en': 'Pay here: {url}', 'hi': 'यहाँ भुगतान करें: {url}', 'te': 'ఇక్కడ చెల్లించండి: {url}'}


def reminder_msg(name: str, shop: str, amount: str, days: int, tone: str, lang: str = 'en', pay_url: str | None = None) -> str:
    l = norm_lang(lang)
    text = _REMINDER[l].get(tone, _REMINDER[l]['gentle']).format(name=name.split()[0], shop=shop, amount=amount, days=days)
    return f"{text} {_PAY_LINE[l].format(url=pay_url)}" if pay_url else text


def collections_brief(n: int, total: str, report: dict, lang: str = 'en') -> str:
    l = norm_lang(lang)
    done = report.get('collected', '₹0')
    if l == 'hi':
        head = f'आज {n} ग्राहकों को याद दिलाना है, कुल {total}।' if n else 'आज किसी को याद दिलाने की ज़रूरत नहीं।'
        return head + (f' पिछले 7 दिनों में याद दिलाने के बाद {done} मिले।' if report.get('paid') else '')
    if l == 'te':
        head = f'ఈరోజు {n} మందికి గుర్తు చేయాలి, మొత్తం {total}.' if n else 'ఈరోజు ఎవరికీ గుర్తు చేయాల్సిన అవసరం లేదు.'
        return head + (f' గత 7 రోజుల్లో గుర్తు చేసిన తర్వాత {done} వచ్చింది.' if report.get('paid') else '')
    head = f'{n} reminders ready today, {total} to collect.' if n else 'No reminders needed today.'
    return head + (f' Last 7 days: {done} collected after reminders.' if report.get('paid') else '')
