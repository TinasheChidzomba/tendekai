"""Chenjera: protects the trader. Payment checks live in ledger.py (balance chain);
this file checks forwarded messages for scams."""
import re

from . import caimex
from .config import ai_enabled
from .messages import SCAM
from .prompts import P6_SCAM
from .redact import redact

SCAM_RULES = [
    ("payee_change", "high", re.compile(
        r"\b(new|changed|updated|different)\b\W+(?:\w+\W+){0,3}?(ecocash|wallet|account|number)\b"
        r"|\b(ecocash|wallet|account|number)\b\W+(?:\w+\W+){0,2}?(changed|is new)\b|\bnhamba\s+itsva\b|\binombolo\s+entsha\b", re.I)),
    ("secret_request", "high", re.compile(r"\b(pin|otp|password)\b", re.I)),
    ("urgent_help_impersonation", "high", re.compile(
        r"\b(emergency|urgent(?:ly)?|hospital|muhospital|accident|stranded|ndapota tumira|send (?:me )?money now|izvozvi|ngokuphangisa)\b", re.I)),
    ("fake_promotion_or_prize", "high", re.compile(
        r"\b(congratulations|you have won|you've won|winner|prize|free data|free airtime|promotion|giveaway|wahwina|uwinile)\b", re.I)),
    ("fake_loan_or_job", "medium", re.compile(
        r"\b(loan|chikwereti|isikweletu|job offer|hiring)\b.*\b(fee|deposit|activation|processing|pay first)\b", re.I | re.S)),
    ("fake_payment_alert", "medium", re.compile(r"\b(received|sent)\b.*\b(usd|\$|zwg)\b", re.I | re.S)),
]
LINK = re.compile(r"https?://\S+|\bwww\.\S+|\b\w+\.(?:xyz|top|online|site|click|info|link)\b", re.I)
RANK = {"low": 0, "medium": 1, "high": 2}


def check(text: str) -> dict:
    t = text or ""
    found, risk = [], "low"
    for typ, level, rx in SCAM_RULES:
        if rx.search(t):
            found.append(typ)
            if RANK[level] > RANK[risk]:
                risk = level
    flags = []
    if LINK.search(t):
        flags.append("contains a link")
    if found:
        flags += [f.replace("_", " ") for f in found]
    priority = ["payee_change", "urgent_help_impersonation", "fake_promotion_or_prize", "fake_loan_or_job",
                "secret_request", "fake_payment_alert"]
    scam_type = next((f for f in priority if f in found), "none")
    decided_by = "rules"
    if ai_enabled():
        try:
            r = caimex.chat_json("C6 Scam check", "P6", "fast", P6_SCAM,
                                 f"output_language: en\n<message>\n{redact(t)[:3000]}\n</message>", max_tokens=500)
            ai_risk = str(r.get("risk", "low")).lower()
            if RANK.get(ai_risk, 0) > RANK[risk]:
                risk = ai_risk
                scam_type = r.get("scam_type") or scam_type
            flags += [f for f in (r.get("red_flags") or []) if isinstance(f, str)][:4]
            decided_by = "rules + scan (C6)"
        except Exception:
            decided_by = "rules (AI unavailable)"
    advice = SCAM.get(scam_type, SCAM["none"]) if risk != "low" else SCAM["none"]
    return {"risk": risk, "scam_type": scam_type if risk != "low" else "none",
            "red_flags": list(dict.fromkeys(flags))[:6], "advice": advice, "decided_by": decided_by}
