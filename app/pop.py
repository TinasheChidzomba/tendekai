"""Proof of payment (POP) checks for any channel: EcoCash, OneMoney, InnBucks, O'mari,
Telecash, Mukuru and bank transfers (ZIPIT, RTGS, internal). A POP comes from the PAYER,
so it is never treated as money. TendekAI reads it (CAIMEX P9, or rules), checks it was
paid to one of the trader's own accounts and has not been used before, then keeps it
waiting until the money appears in her own alert or statement."""
import re
from datetime import date, datetime, timedelta

from . import caimex, db, ledger, tenant
from .config import ai_enabled
from .messages import T, fmt, money
from .prompts import P9_POP
from .redact import redact

RE_AMT = re.compile(r"(?:amount|amt|total|sum|paid|transfer(?:red)?)?\s*[:=]?\s*(USD|US\$|\$|ZWG|ZiG|ZIG)\s?([0-9][0-9,]*(?:\.[0-9]{1,2})?)", re.I)
RE_REF = re.compile(r"(?:approval\s*code|ref(?:erence)?(?:\s*(?:no|number|#))?|transaction\s*(?:id|ref|no)|txn\s*(?:id|ref)?|receipt\s*(?:no|number)?)\s*[:.#]?\s*([A-Za-z0-9][A-Za-z0-9.\-/]{3,})", re.I)
RE_PAYER = re.compile(r"(?:from|sender|payer|paid by|debit(?:ed)? account name|remitter)\s*[:\-]?\s*([A-Za-z][A-Za-z .'\-]{1,40}?)(?=\s*(?:\(|,|\.|\n|$|ref|account|acc|to\b|on\b))", re.I)
RE_PAYEE = re.compile(r"(?:\bto\b|beneficiary(?: name)?|recipient|payee|credit(?:ed)? account name)\s*[:\-]?\s*([A-Za-z][A-Za-z .'\-]{1,40}?)(?=\s*(?:\(|,|\.|\n|$|ref|account|acc|on\b))", re.I)
RE_ACCT = re.compile(r"(?:account|acc(?:ount)?\s*no|a/c|beneficiary account|credit account|wallet|merchant code|to)\s*[:#]?\s*[*xX.…]*\s*(\d[\d \-*xX.…]{2,20}\d)", re.I)
RE_DATE = re.compile(r"(\d{4}-\d{2}-\d{2}|\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{4})", re.I)
RE_METHOD = re.compile(r"\b(zipit|rtgs|internal transfer|fca transfer|send money|merchant payment|pay merchant)\b", re.I)
RE_PENDING = re.compile(r"\b(pending|processing|in progress|queued|awaiting)\b", re.I)


RE_POPWORDS = re.compile(r"transfer successful|payment successful|transaction successful|proof of payment|zipit|rtgs|"
                         r"beneficiary|send money|status\s*:\s*(?:success|pending|completed)", re.I)


def looks_like_pop(text: str) -> bool:
    return bool(RE_AMT.search(text or "") and RE_POPWORDS.search(text or ""))


def _date(s):
    if not s:
        return None
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(s.strip(), f).date().isoformat()
        except ValueError:
            continue
    return None


def parse_text(text: str) -> dict:
    """Rule-based reading of a POP's text (used without CAIMEX, and as a cross-check)."""
    t = text or ""
    amt = RE_AMT.search(t)
    ref = RE_REF.search(t)
    payer = RE_PAYER.search(t)
    payee = RE_PAYEE.search(t)
    acct = RE_ACCT.search(t)
    d = RE_DATE.search(t)
    method = RE_METHOD.search(t)
    digits = re.sub(r"\D", "", acct.group(1)) if acct else ""
    if not digits:                                   # e.g. "To: RUDO MARUFU (078*****55)"
        to_line = next((ln for ln in t.splitlines() if re.match(r"\s*(to|beneficiary|recipient|payee)\b", ln, re.I)), "")
        mm = re.search(r"\d{2,4}[*xX•.…]{2,}(\d{2,4})", to_line)
        digits = mm.group(1) if mm else ""
    return {
        "rail": ledger.detect_rail(t) if re.search(r"ecocash|one\s?money|inn\s?bucks|o'?mari|telecash|mukuru|bank|zipit|rtgs|cbz|steward|fbc|nmb|stanbic|cabs", t, re.I) else "other",
        "method": method.group(1).upper() if method else None,
        "amount": float(amt.group(2).replace(",", "")) if amt else None,
        "currency": "ZWG" if amt and amt.group(1).upper() in ("ZWG", "ZIG") else "USD",
        "date": _date(d.group(1)) if d else None,
        "reference": ref.group(1).rstrip(".") if ref else None,
        "payer": payer.group(1).strip().title() if payer else None,
        "payee_name": payee.group(1).strip().title() if payee else None,
        "payee_account_last_digits": digits[-4:] if len(digits) >= 2 else None,
        "status_text": (RE_PENDING.search(t).group(1).title() if RE_PENDING.search(t) else None),
        "inconsistencies": [],
        "confidence": 0.6,
    }


def extract(text: str = "", image: bytes = None, mime: str = "image/jpeg") -> dict:
    if image is not None:
        r = caimex.see(image, mime, P9_POP, step="C9 POP", prompt_id="P9")
    elif ai_enabled():
        try:
            r = caimex.chat_json("C9 POP", "P9", "fast", P9_POP, f"<pop>\n{redact(text)}\n</pop>", max_tokens=500)
        except Exception:
            r = parse_text(text)
        rules = parse_text(text)
        for k, v in rules.items():                      # rules fill any gap the model left
            if r.get(k) in (None, "", []) and v not in (None, "", []):
                r[k] = v
    else:
        r = parse_text(text)
    if r.get("amount") not in (None, ""):
        try:
            r["amount"] = float(str(r["amount"]).replace(",", ""))
        except ValueError:
            r["amount"] = None
    last = re.sub(r"\D", "", str(r.get("payee_account_last_digits") or ""))
    r["payee_account_last_digits"] = last[-4:] if last else None
    return r


def _mine(last_digits: str) -> tuple:
    """Is this account one of the trader's own (from Settings)?"""
    accts = tenant.settings().get("accounts") or []
    refs = [re.sub(r"\D", "", a.get("ref") or "") for a in accts]
    refs = [r for r in refs if r]
    if not refs or not last_digits:
        return None, accts
    tail = last_digits[-3:]
    return any(r.endswith(tail) or (len(tail) >= 2 and r[-len(tail):] == tail) for r in refs), accts


def check(fields: dict, lang: str = "en", save: bool = True) -> dict:
    lang = lang if lang in ("en", "sn", "nd") else "en"
    amt, ref, who = fields.get("amount"), fields.get("reference"), fields.get("payer") or "the customer"
    rail = ledger.RAIL_NAMES.get(fields.get("rail"), "bank" if fields.get("method") in ("ZIPIT", "RTGS") else "payment")
    if fields.get("method"):
        rail = f"{rail} ({fields['method']})" if rail != "payment" else fields["method"]
    out = {"type": "pop", "fields": fields, "flags": []}
    if not amt:
        return {**out, "status": "POP_NO_AMOUNT", "message": "No amount found on this proof of payment. Try a clearer screenshot or paste its text."}

    # 1) a reference that was used before (another POP, or a payment in the books)
    if ref:
        prior = db.one("SELECT * FROM claims WHERE kind='pop' AND upper(reference)=upper(?) ORDER BY id DESC", (ref,))
        entry = db.one("SELECT * FROM entries WHERE upper(reference)=upper(?)", (ref,))
        same = prior and abs((prior["amount"] or 0) - amt) <= 0.011
        if prior and same:
            status = {"CONFIRMED": "POP_ALREADY_IN"}.get(prior["status"], "POP_DUPLICATE")
            msg = (fmt(T["POP_ALREADY_IN"], amt=money(amt), who=who)[lang] if status == "POP_ALREADY_IN"
                   else "This POP was already checked. It is still waiting for the money to show in your account.")
            return {**out, "status": status, "message": msg}
        if (prior and not same) or (entry and abs(entry["amount"] - amt) > 0.011):
            return {**out, "status": "POP_REUSED", "flags": ["reference used before for a different amount"],
                    "message": fmt(T["POP_REUSED"], ref=ref)[lang]}

    # 2) the money may already be in a verified alert
    since = (date.today() - timedelta(days=2)).isoformat()
    rows = db.q("SELECT * FROM entries WHERE type IN ('payment_in','sale') AND verification='VERIFIED' AND date>=? "
                "AND abs(amount-?)<0.011 ORDER BY id DESC", (since, amt))
    first = ledger.party_key(fields.get("payer")).split()[:1]
    match = next((r for r in rows if not first or first[0] in ledger.party_key(r["counterparty"])), None)
    if match:
        return {**out, "status": "POP_ALREADY_IN", "message": fmt(T["POP_ALREADY_IN"], amt=money(amt), who=who)[lang]}

    # 3) paid to one of HER accounts?
    flags = []
    mine, accts = _mine(fields.get("payee_account_last_digits"))
    if mine is False:
        flags.append("paid to an account that is not in your Settings")
    if fields.get("status_text") and RE_PENDING.search(fields["status_text"]):
        flags.append(f"the POP itself says '{fields['status_text']}'")
    if fields.get("date"):
        try:
            age = (date.today() - date.fromisoformat(fields["date"])).days
            if age > 3:
                flags.append(f"it is dated {fields['date']}, {age} days ago")
        except ValueError:
            pass
    flags += [str(x) for x in (fields.get("inconsistencies") or [])][:3]

    claim_id = None
    if save:
        claim_id = db.run("INSERT INTO claims(created_at,amount,currency,direction,counterparty,reference,status,reason,kind,rail,account) "
                          "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                          (db.now(), amt, fields.get("currency") or "USD", "in", fields.get("payer"), ref, "PENDING", "POP",
                           "pop", fields.get("rail") or "other", fields.get("payee_account_last_digits")))
    if mine is False:
        msg = fmt(T["POP_WRONG_ACCOUNT"], acct="…" + fields["payee_account_last_digits"])[lang]
        status = "POP_WRONG_ACCOUNT"
    else:
        msg = fmt(T["POP_PENDING"], amt=money(amt), who=who, rail=rail, ref=f", ref {ref}" if ref else "")[lang]
        status = "POP_PENDING"
    if mine is None and not accts:
        msg += " Add your accounts in Settings so TendekAI can check the POP was paid to you."
    if flags and status == "POP_PENDING":
        msg += " Watch out: " + "; ".join(flags) + "."
    if not save:
        msg += T["CHECK_ONLY"][lang]
    return {**out, "status": status, "flags": flags, "claim_id": claim_id, "message": msg}
