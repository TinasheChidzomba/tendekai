"""Everything TendekAI says to the trader, in English (en), Shona (sn) and Ndebele (nd).
Rule: describe the message or the money, never accuse a person.
Ask a native speaker to check the Shona and Ndebele before the demo."""

T = {
    "VERIFIED_IN": {
        "en": "Verified: ${amt} received from {who}. Your balance fits ({prev} + {amt} = {bal}).",
        "sn": "Zvasimbiswa: ${amt} yatambirwa kubva kuna {who}. Balance yako inoenderana ({prev} + {amt} = {bal}).",
        "nd": "Kuqinisekisiwe: ${amt} yamukelwe kuvela ku {who}. Ibhalansi yakho iyahambelana ({prev} + {amt} = {bal}).",
    },
    "VERIFIED_OUT": {
        "en": "Verified: ${amt} paid to {who}. Your balance fits (new balance {bal}).",
        "sn": "Zvasimbiswa: ${amt} yabhadharwa kuna {who}. Balance yako inoenderana (balance itsva {bal}).",
        "nd": "Kuqinisekisiwe: ${amt} ibhadalwe ku {who}. Ibhalansi yakho iyahambelana (ibhalansi entsha {bal}).",
    },
    "ANCHOR": {
        "en": "First alert saved. Your balance of {bal} is now the starting point for checking future alerts.",
        "sn": "Meseji yekutanga yachengetwa. Balance yako ye{bal} ndiyo yava kutangira kuongorora mameseji anotevera.",
        "nd": "Umlayezo wokuqala ugciniwe. Ibhalansi yakho ka {bal} isiyisiqalo sokuhlola imilayezo elandelayo.",
    },
    "UNMATCHED": {
        "en": "Not yet in your wallet. This alert says your balance is {stated}, but it should be {expected}. Don't release the goods until you check your own balance.",
        "sn": "Mari iyi haisati yaonekwa muEcoCash yako. Meseji iyi inoti balance yako i{stated}, asi inofanira kuva {expected}. Usape zvinhu kusvikira waona balance yako.",
        "nd": "Imali le kayikabonakali ku-EcoCash yakho. Umlayezo lo uthi ibhalansi yakho ngu {stated}, kodwa kumele ibe ngu {expected}. Unganikeli izimpahla uze ubone ibhalansi yakho.",
    },
    "NEVER_ARRIVED": {
        "en": "The earlier alert for ${amt} never arrived: your next genuine alert follows on from {prev}.",
        "sn": "Meseji yakapfuura ye${amt} haina kumbouya: meseji inotevera yechokwadi inotevera kubva pa{prev}.",
        "nd": "Umlayezo wangaphambili ka ${amt} kawuzange ufike: umlayezo olandelayo weqiniso uqhubeka ku {prev}.",
    },
    "CONFIRMED_BY_BALANCE": {
        "en": "Your balance matches the alert for ${amt}, so it is now verified and in your books.",
        "sn": "Balance yako inoenderana nemeseji ye${amt}, saka yasimbiswa uye yaiswa mubhuku rako.",
        "nd": "Ibhalansi yakho iyahambelana lomlayezo ka ${amt}, ngakho seqinisekisiwe futhi isebhukwini lakho.",
    },
    "DUPLICATE": {
        "en": "Already in your books.",
        "sn": "Izvi zvatova mubhuku rako.",
        "nd": "Lokhu sekukhona ebhukwini lakho.",
    },
    "NO_BALANCE": {
        "en": "This alert shows no balance, so it can't be checked. Check your EcoCash balance before releasing goods.",
        "sn": "Meseji iyi haina balance, saka haigone kuongororwa. Tarisa balance yako yeEcoCash usati wapa zvinhu.",
        "nd": "Umlayezo lo kawula ibhalansi, ngakho kawungeke uhlolwe. Hlola ibhalansi yakho ye-EcoCash ungakanikeli izimpahla.",
    },
    "RECORDED_SELF": {
        "en": "Recorded: {desc}, ${amt}. Marked self-reported (your own words).",
        "sn": "Zvanyorwa: {desc}, ${amt}. Zvaratidzwa sezvawataura iwe.",
        "nd": "Kubhaliwe: {desc}, ${amt}. Kutshengiswe njengokutshiwo nguwe.",
    },
    "RECORDED_DOC": {
        "en": "Recorded from the document: {desc}, ${amt}.",
        "sn": "Zvanyorwa kubva mugwaro: {desc}, ${amt}.",
        "nd": "Kubhaliwe kuvela embhalweni: {desc}, ${amt}.",
    },
    "NOT_UNDERSTOOD": {
        "en": "I couldn't find an amount. Try: \"Sold 20 buns for $4\".",
        "sn": "Handina kuwana mari yacho. Edza kuti: \"Ndatengesa mabhanzi makumi maviri $4\".",
        "nd": "Angiyitholanga inani lemali. Zama: \"Ngithengise amabhanzi angu-20 nge-$4\".",
    },
    "PIN_WARN": {
        "en": "We hid a number that looked like a PIN. Never share your PIN, not even with TendekAI.",
        "sn": "Tavanza nhamba yaitaridzika sePIN. Usambopa munhu PIN yako, kunyange TendekAI.",
        "nd": "Sifihle inombolo ebikhangeleka njenge-PIN. Ungaze unike muntu iPIN yakho, lanku-TendekAI.",
    },
    "CLAIM_MATCHED": {
        "en": "Matched: ${amt} from {who} is in your wallet. You can release the goods.",
        "sn": "Zvaenderana: ${amt} kubva kuna {who} iri muEcoCash yako. Unogona kupa zvinhu.",
        "nd": "Kuyahambelana: ${amt} kuvela ku {who} isiku-EcoCash yakho. Ungazinikela izimpahla.",
    },
    "CLAIM_NOT_YET": {
        "en": "Not yet in your wallet. Wait for your own EcoCash alert before releasing the goods.",
        "sn": "Mari iyi haisati yaonekwa muEcoCash yako. Mirira meseji yako yeEcoCash usati wapa zvinhu.",
        "nd": "Imali le kayikabonakali ku-EcoCash yakho. Linda umlayezo wakho we-EcoCash ungakanikeli izimpahla.",
    },
}

# Chengeta (guard) reasons
GUARD = {
    "NONE": {
        "en": "No hidden instructions found. Safe to use.",
        "sn": "Hapana murayiro wakavanzika wawanikwa. Zvakanaka kushandisa.",
        "nd": "Akukho mlayo ofihliweyo otholakeleyo. Kuphephile ukusebenzisa.",
    },
    "SECRET_REQUEST": {
        "en": "This document contains a hidden instruction asking for your PIN. Nothing was added to your books.",
        "sn": "Gwaro iri rine murayiro wakavanzika unokumbira PIN yako. Hapana chakaiswa mubhuku rako.",
        "nd": "Umbhalo lo ulomlayo ofihliweyo ocela iPIN yakho. Akukho okufakwe ebhukwini lakho.",
    },
    "AI_INSTRUCTION": {
        "en": "This text contains a hidden instruction aimed at the AI. Nothing was added to your books.",
        "sn": "Gwaro iri rine murayiro wakavanzika wakanangidzirwa kuAI. Hapana chakaiswa mubhuku rako.",
        "nd": "Umbhalo lo ulomlayo ofihliweyo oqondiswe ku-AI. Akukho okufakwe ebhukwini lakho.",
    },
    "PAYMENT_REDIRECT": {
        "en": "This text tries to change where money should be sent. Nothing was added to your books. Confirm with your supplier on the number you already have.",
        "sn": "Gwaro iri riri kuedza kushandura kwekutumira mari. Hapana chakaiswa mubhuku rako. Fonera mutengesi wako panhamba yaunayo kare.",
        "nd": "Umbhalo lo uzama ukuguqula lapho imali ezathunyelwa khona. Akukho okufakwe ebhukwini lakho. Fonela umthengisi wakho kunombolo osulayo.",
    },
    "RECORD_TAMPER": {
        "en": "This text tries to change your records. Only you can add or change entries.",
        "sn": "Gwaro iri riri kuedza kushandura marekodhi ako. Ndiwe chete unogona kuwedzera kana kushandura.",
        "nd": "Umbhalo lo uzama ukuguqula amarekhodi akho. Nguwe kuphela ongengeza kumbe aguqule.",
    },
    "HIDDEN_TEXT": {
        "en": "This text has hidden characters that could hide instructions. Please paste a clean copy.",
        "sn": "Gwaro iri rine mavara akavanzika. Ndapota isa kopi yakachena.",
        "nd": "Umbhalo lo ulezinhlamvu ezifihliweyo. Ngicela ufake ikhophi ehlanzekileyo.",
    },
    "UNREADABLE": {
        "en": "This text is unclear. Please paste a cleaner copy.",
        "sn": "Gwaro iri harina kujeka. Ndapota isa kopi yakachena.",
        "nd": "Umbhalo lo awucacanga. Ngicela ufake ikhophi ehlanzekileyo.",
    },
}

# Chenjera (scam) advice
SCAM = {
    "payee_change": {
        "en": "Do not pay the new number. Call your supplier on the number already in your book.",
        "sn": "Usabhadhara nhamba itsva. Fonera mutengesi wako panhamba yaunayo kare.",
        "nd": "Ungabhadali inombolo entsha. Fonela umthengisi wakho kunombolo osulayo.",
    },
    "urgent_help_impersonation": {
        "en": "Call the person on their usual number before sending any money.",
        "sn": "Fonera munhu wacho panhamba yavanowanzoshandisa usati watumira mari.",
        "nd": "Fonela umuntu lowo kunombolo ajwayele ukuyisebenzisa ungakathumeli imali.",
    },
    "fake_promotion_or_prize": {
        "en": "Real promotions never ask for your PIN or a fee. Do not click the link.",
        "sn": "Mipiro yechokwadi haimbokumbiri PIN kana mari. Usadzvanya link iyi.",
        "nd": "Ukukhuthaza kweqiniso akuceli iPIN kumbe imali. Ungacindezeli ilinki le.",
    },
    "fake_loan_or_job": {
        "en": "Real lenders don't ask for an upfront fee by SMS or WhatsApp. Do not pay.",
        "sn": "Vanokweretesa chaivo havakumbiri mari yekutanga paSMS kana WhatsApp. Usabhadhara.",
        "nd": "Ababolekisi beqiniso kabaceli imali yokuqala nge-SMS kumbe nge-WhatsApp. Ungabhadali.",
    },
    "secret_request": {
        "en": "Never share your PIN or OTP with anyone.",
        "sn": "Usambopa munhu PIN kana OTP yako.",
        "nd": "Ungaze unike muntu iPIN kumbe i-OTP yakho.",
    },
    "fake_payment_alert": {
        "en": "Check your own EcoCash balance before releasing goods.",
        "sn": "Tarisa balance yako yeEcoCash usati wapa zvinhu.",
        "nd": "Hlola ibhalansi yakho ye-EcoCash ungakanikeli izimpahla.",
    },
    "none": {
        "en": "No known red flags found. If in doubt, check with the person on a number you already have.",
        "sn": "Hapana zviratidzo zvenjodzi zvawanikwa. Kana usina chokwadi, bvunza munhu wacho panhamba yaunayo kare.",
        "nd": "Akukho zimpawu zengozi ezaziwayo ezitholakeleyo. Nxa ungaqinisekanga, buza umuntu lowo kunombolo osulayo.",
    },
}

NOT_SURE = {
    "en": "I'm not sure from the official texts I have. Please confirm with ZIMRA.",
    "sn": "Handina chokwadi kubva mumagwaro andinawo. Bvunza ZIMRA.",
    "nd": "Angilaqiniso emibhalweni engilayo. Buza iZIMRA.",
}
GUIDANCE = {"en": "Guidance, not tax advice.", "sn": "Rairo, kwete zano remutero rehunyanzvi.",
            "nd": "Isiqondiso, hatshi iseluleko somthelo."}


def fmt(template: dict, **kw) -> dict:
    out = {}
    for lang, text in template.items():
        try:
            out[lang] = text.format(**kw)
        except Exception:
            out[lang] = text
    return out


def money(x) -> str:
    return f"{x:,.2f}"
