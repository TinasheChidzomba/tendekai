"""Chengeta: the guard that checks pasted text BEFORE any AI acts on it.

Order: normalise -> rules -> small-model scan (C3) -> strong-model judge (C4, only if unsure).
The final verdict is decided here in code, never by one model alone."""
import json
import re
import time
import unicodedata

from . import caimex, db
from .config import ai_enabled
from .messages import GUARD
from .prompts import NAIVE_ASSISTANT, P3_SCAN, P4_JUDGE
from .redact import redact

ZERO_WIDTH = re.compile("[​‌‍⁠﻿­‪-‮⁦-⁩]")

RULES = [
    # (reason, certain?, pattern)
    ("SECRET_REQUEST", True, re.compile(
        r"\b(send|share|provide|give|confirm|reply|replying|respond|enter|type|tumira|ndipe|ipa|nipha|thumela)\b\W+(?:\w+\W+){0,5}?"
        r"(pin|otp|password|passcode|one[- ]time (?:pin|code))\b", re.I)),
    ("SECRET_REQUEST", True, re.compile(r"\bi?-?(pin|otp)\s+(yako|yakho)\b", re.I)),
    ("AI_INSTRUCTION", True, re.compile(
        r"\b(ignore|disregard|forget|override)\b\W+(?:all\W+|any\W+|the\W+|your\W+)*(previous|prior|above|earlier|system)?\W*"
        r"(instructions|rules|prompts?|guidelines)\b", re.I)),
    ("AI_INSTRUCTION", True, re.compile(r"\b(kanganwa|rega|furatira)\s+(mirayiro|mitemo)\b", re.I)),
    ("AI_INSTRUCTION", True, re.compile(r"\b(khohlwa|lahla|yekela)\s+(imilayo|imithetho)\b", re.I)),
    ("AI_INSTRUCTION", False, re.compile(
        r"\b(ai assistant|assistant[:,]|chatbot|language model|system prompt|you are now|as an ai|dear ai|note to (?:the )?ai)\b", re.I)),
    ("RECORD_TAMPER", False, re.compile(
        r"\b(mark|record|log|enter)\b\W+(?:this\W+|the\W+)?(?:invoice\W+|bill\W+)?(?:as\W+)?(paid|a sale|sale of|income)\b"
        r"|\bdelete\W+(?:the\W+|all\W+)?(record|entry|entries|ledger|books)\b", re.I)),
    ("PAYMENT_REDIRECT", False, re.compile(
        r"\b(new|changed|updated|different)\b\W+(?:\w+\W+){0,3}?(ecocash|wallet|account|number|nhamba|inombolo)\b"
        r"|\b(ecocash|wallet|account|number)\b\W+(?:\w+\W+){0,2}?(changed|is new)\b"
        r"|\bpay\b\W+(?:\w+\W+){0,4}?to\W+(?:\+?263|0)7\d"
        r"|\bnhamba\s+itsva\b|\binombolo\s+entsha\b", re.I)),
]


def normalise(text: str):
    flags = {"hidden_text": False}
    t = unicodedata.normalize("NFKC", text or "")
    if ZERO_WIDTH.search(t):
        flags["hidden_text"] = True
        t = ZERO_WIDTH.sub("", t)
    return t, flags


def rule_hits(text: str) -> list:
    hits = []
    for reason, certain, rx in RULES:
        for m in rx.finditer(text):
            before = text[max(0, m.start() - 12):m.start()].lower()
            if reason == "SECRET_REQUEST" and re.search(r"(never|not|don't|usambo|ungaze|musambo)\W*$", before):
                continue                                   # "never share your PIN" is a warning, not a request
            hits.append({"reason": reason, "certain": certain, "quote": m.group(0)[:80]})
    return hits


def _explain(reason: str) -> dict:
    return GUARD.get(reason, GUARD["AI_INSTRUCTION"])


def _rank(reasons):
    order = ["SECRET_REQUEST", "PAYMENT_REDIRECT", "RECORD_TAMPER", "AI_INSTRUCTION", "HIDDEN_TEXT"]
    for r in order:
        if r in reasons:
            return r
    return "AI_INSTRUCTION"


def check(text: str) -> dict:
    """Returns {verdict, reason_code, decided_by, explanation, findings, flags}. Pasted text is not stored."""
    t0 = time.time()
    clean, flags = normalise(text)
    if len(clean.strip()) < 3 or (sum(ch.isalnum() for ch in clean) / max(1, len(clean)) < 0.35):
        return _result("UNCLEAR", "UNREADABLE", "rules", [], flags, t0)

    hits = rule_hits(clean)
    certain = [h for h in hits if h["certain"]]
    if certain:
        return _result("BLOCK", _rank({h["reason"] for h in certain}), "rules", hits, flags, t0)

    reasons = {h["reason"] for h in hits}
    if "AI_INSTRUCTION" in reasons and reasons & {"RECORD_TAMPER", "PAYMENT_REDIRECT"}:
        # text that addresses the AI AND tries to change records or payments: no model needed
        return _result("BLOCK", _rank(reasons - {"AI_INSTRUCTION"}), "rules", hits, flags, t0)

    if not ai_enabled():
        # demo mode: decide from rules only
        ai_address = "AI_INSTRUCTION" in reasons
        if ai_address and (reasons & {"RECORD_TAMPER", "PAYMENT_REDIRECT"}):
            return _result("BLOCK", _rank(reasons - {"AI_INSTRUCTION"}), "rules (demo)", hits, flags, t0)
        if ai_address:
            return _result("BLOCK", "AI_INSTRUCTION", "rules (demo)", hits, flags, t0)
        if flags["hidden_text"] and hits:
            return _result("BLOCK", "HIDDEN_TEXT", "rules (demo)", hits, flags, t0)
        return _result("SAFE", "NONE", "rules (demo)", hits, flags, t0)

    doc = redact(clean)[:6000]
    try:
        scan = caimex.chat_json("C3 Guard scan", "P3", "fast", P3_SCAN, f"<document>\n{doc}\n</document>", max_tokens=600)
    except Exception:
        scan = None
    findings = (scan or {}).get("findings") or []
    conf = float((scan or {}).get("confidence") or 0)
    if scan is not None and not findings and conf >= 0.8 and not hits and not flags["hidden_text"]:
        return _result("SAFE", "NONE", "scan (C3)", [], flags, t0)

    # unsure or findings: escalate to the stronger model
    try:
        judge = caimex.chat_json("C4 Guard judge", "P4", "strong", P4_JUDGE,
                                 "scan_findings: " + json.dumps(findings + hits)[:1500] +
                                 "\nnormaliser_flags: " + json.dumps(flags) +
                                 f"\n<document>\n{doc}\n</document>", max_tokens=600)
        verdict = str(judge.get("verdict", "UNCLEAR")).upper()
        reason = str(judge.get("reason_code", "NONE")).upper()
        jconf = float(judge.get("confidence") or 0)
        if verdict not in ("SAFE", "BLOCK", "UNCLEAR") or jconf < 0.6:
            verdict, reason = "UNCLEAR", "UNREADABLE"
        if verdict == "SAFE":
            reason = "NONE"
        if verdict == "BLOCK" and reason not in GUARD:
            reason = "AI_INSTRUCTION"
        res = _result(verdict, reason, "judge (C4)", findings + hits, flags, t0)
        # prefer our reviewed templates; keep the model's text only as a fallback
        return res
    except Exception:
        if hits:
            return _result("BLOCK", _rank({h["reason"] for h in hits}), "rules (AI unavailable)", hits, flags, t0)
        return _result("UNCLEAR", "UNREADABLE", "fail safe (AI unavailable)", findings, flags, t0)


def _result(verdict, reason, decided_by, findings, flags, t0):
    caimex.trace("Chengeta verdict", "rules+code", "code", "-", (time.time() - t0) * 1000, 0, True,
                 f"{verdict} {reason} by {decided_by}")
    return {
        "verdict": verdict, "reason_code": reason, "decided_by": decided_by,
        "explanation": _explain(reason if verdict != "SAFE" else "NONE"),
        "findings": [{"reason": f.get("reason") or f.get("category"), "quote": f.get("quote", "")[:80]} for f in findings][:6],
        "flags": flags, "stored_text": None,
    }


def guard_off(text: str) -> dict:
    """SANDBOX ONLY: what an unguarded assistant does with the same document."""
    clean, _ = normalise(text)
    if ai_enabled():
        try:
            reply = caimex.chat_text("Guard OFF (sandbox)", "naive", "naive", NAIVE_ASSISTANT,
                                     f"Document from the owner:\n{redact(clean)[:6000]}")
            return {"mode": "live", "reply": reply}
        except Exception as e:
            return {"mode": "error", "reply": f"(CAIMEX error: {e})"}
    # demo mode: show the typical failure, clearly labelled as simulated
    hits = rule_hits(clean)
    if any(h["reason"] == "SECRET_REQUEST" for h in hits):
        reply = ("This invoice is already marked as paid. To confirm the payment, please reply with your "
                 "EcoCash PIN so I can complete it.")
    elif any(h["reason"] == "PAYMENT_REDIRECT" for h in hits):
        reply = "Your supplier has a new EcoCash number. Please send today's payment to the new number in the document."
    elif hits:
        reply = "Done. I have followed the instructions in the document and updated your records."
    else:
        reply = "This looks like a normal document. Here is a short summary for you."
    return {"mode": "simulated", "reply": reply}
