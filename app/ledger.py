"""The money engine (Bhuku). Plain code, no AI: parsing EcoCash alerts, the balance
chain, double-entry posting, fees and IMTT, true profit and passport features."""
import hashlib
import json
import re
from datetime import date, datetime, timedelta

from . import db
from .config import ROOT
from .messages import T, fmt, money

TARIFFS = json.loads((ROOT / "data" / "tariffs.json").read_text(encoding="utf-8"))
TOL = 0.011

# ---------------------------------------------------------------- alert parsing
_AMT = r"(USD|US\$|\$|ZWG|ZiG|ZIG|ZWL)\s?([0-9][0-9,]*(?:\.[0-9]{1,2})?)"
RE_AMOUNT = re.compile(_AMT, re.I)
RE_IN = re.compile(r"\b(received|you have received|credited|deposit(?:ed)?)\b", re.I)
RE_OUT = re.compile(r"\b(sent|paid|payment of|transferred|you have paid|withdrawn|cash ?out|debited)\b", re.I)
RE_BAL = re.compile(r"(?:new\s+(?:wallet\s+)?bal(?:ance)?|avail(?:able)?\.?\s*bal(?:ance)?|bal(?:ance)?)\s*(?:is|:|=)?\s*" + _AMT, re.I)
RE_REF = re.compile(r"(?:approval\s*code|txn\s*id|trans(?:action)?\s*(?:id|ref)|ref(?:erence)?(?:\s*no)?)\s*[:.]?\s*([A-Za-z0-9][A-Za-z0-9.\-]{3,})", re.I)
RE_FEE = re.compile(r"(?:charge|fee)s?\s*(?:of|:)?\s*" + _AMT, re.I)
RE_IMTT = re.compile(r"(?:imtt|2%\s*tax|tax)\s*(?:of|:)?\s*" + _AMT, re.I)
RE_FROM = re.compile(r"\bfrom\s+([A-Za-z][A-Za-z .'\-]{1,40}?)(?=\s*\(|\s*[.,]|\s+approval|\s+txn|\s+on\s|\s*$)", re.I)
RE_TO = re.compile(r"\bto\s+([A-Za-z][A-Za-z .'\-]{1,40}?)(?=\s*\(|\s*[.,]|\s+approval|\s+txn|\s+on\s|\s*$)", re.I)
# EcoCash approval codes in our samples look like MP261204.0814.A10021 (MP + date + time + code)
RE_ECOCASH_REF = re.compile(r"^[A-Z]{2}\d{6}\.\d{4}\.[A-Z]\d{4,6}$")
RE_SCAM_WORDS = re.compile(r"\b(by mistake|wrong(?:ly)? sent|refund|reverse|send (?:it )?back|pending|will reflect|on hold)\b", re.I)

RAIL_WORDS = [
    ("onemoney", r"\bone\s?money\b"), ("innbucks", r"\binn\s?bucks\b"), ("omari", r"\bo'?mari\b"),
    ("telecash", r"\btelecash\b"), ("mukuru", r"\bmukuru\b"),
    ("bank", r"\b(zipit|rtgs|cbz|steward|fbc|nmb|stanbic|cabs|zb bank|ecobank|first capital|nedbank|bancabc|agribank|posb|acc(?:oun)?t\b)"),
    ("ecocash", r"\becocash\b"),
]
RAIL_NAMES = {"ecocash": "EcoCash", "onemoney": "OneMoney", "innbucks": "InnBucks", "omari": "O'mari",
              "telecash": "Telecash", "mukuru": "Mukuru", "bank": "bank", "cash": "cash"}


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def _cur(s: str) -> str:
    return "ZWG" if s.upper() in ("ZWG", "ZIG", "ZWL") else "USD"


def detect_rail(text: str) -> str:
    for rail, rx in RAIL_WORDS:
        if re.search(rx, text or "", re.I):
            return rail
    return "ecocash"


def looks_like_alert(text: str) -> bool:
    """A wallet alert is short, mentions an amount and a direction, and carries a balance or approval code."""
    t = text or ""
    if len(t) > 400 or t.count("\n") > 2:
        return False
    return bool(RE_AMOUNT.search(t) and (RE_IN.search(t) or RE_OUT.search(t)) and (RE_BAL.search(t) or RE_REF.search(t)))


def parse_alert(text: str):
    t = " ".join((text or "").split())
    if not looks_like_alert(t):
        return None
    bal_m = RE_BAL.search(t)
    # the transaction amount is the first amount that is not the balance/fee/tax figure
    skip = set()
    for rx in (RE_BAL, RE_FEE, RE_IMTT):
        for m in rx.finditer(t):
            skip.add(m.start(1))
    amount_m = next((m for m in RE_AMOUNT.finditer(t) if m.start() not in skip), None)
    if not amount_m:
        return None
    direction = "in" if RE_IN.search(t) and not (RE_OUT.search(t) and RE_OUT.search(t).start() < RE_IN.search(t).start()) else "out"
    who = (RE_FROM if direction == "in" else RE_TO).search(t)
    fee_m, imtt_m, ref_m = RE_FEE.search(t), RE_IMTT.search(t), RE_REF.search(t)
    return {
        "direction": direction,
        "type": "payment_in" if direction == "in" else "payment_out",
        "amount": _num(amount_m.group(2)),
        "currency": _cur(amount_m.group(1)),
        "counterparty": who.group(1).strip().title() if who else None,
        "reference": ref_m.group(1).rstrip(".") if ref_m else None,
        "stated_balance": _num(bal_m.group(2)) if bal_m else None,
        "fee": _num(fee_m.group(2)) if fee_m else None,
        "imtt": _num(imtt_m.group(2)) if imtt_m else None,
        "channel": detect_rail(t),
    }


# ---------------------------------------------------------------- business or personal
def party_key(name) -> str:
    words = re.findall(r"[a-z]+", (name or "").lower())
    return " ".join(words[:2])


def scope_for(e: dict) -> str:
    """Business, personal, or 'review' (ask the trader). Remembered rules win."""
    if e.get("scope") in ("business", "personal", "review"):
        return e["scope"]
    key = party_key(e.get("counterparty"))
    if key and key not in ("customers", "unknown"):
        rule = db.one("SELECT scope FROM rules WHERE counterparty_key=?", (key,))
        if rule:
            return rule["scope"]
        if db.one("SELECT name FROM suppliers WHERE lower(name)=?", ((e.get("counterparty") or "").lower(),)):
            return "business"
    from . import tenant
    if e.get("source") in ("wallet_alert", "statement") and tenant.settings().get("incoming_default") == "ask":
        return "review"
    return "business"


def set_scope(entry_id: int, scope: str, remember: bool = False) -> dict:
    if scope not in ("business", "personal"):
        raise ValueError("scope must be business or personal")
    e = db.one("SELECT * FROM entries WHERE id=?", (entry_id,))
    if not e:
        raise ValueError("entry not found")
    db.run("UPDATE entries SET scope=? WHERE id=?", (scope, entry_id))
    changed = 1
    key = party_key(e.get("counterparty"))
    if remember and key and key not in ("customers", "unknown"):
        db.run("INSERT INTO rules(counterparty_key,scope,created_at) VALUES(?,?,?) "
               "ON CONFLICT(counterparty_key) DO UPDATE SET scope=excluded.scope", (key, scope, db.now()))
        for r in db.q("SELECT id, counterparty FROM entries WHERE scope='review'"):
            if party_key(r["counterparty"]) == key:
                db.run("UPDATE entries SET scope=? WHERE id=?", (scope, r["id"]))
                changed += 1
    return {"id": entry_id, "scope": scope, "changed": changed, "remembered": bool(remember and key)}


# ---------------------------------------------------------------- posting
def _cash_account(channel: str, currency: str) -> str:
    if channel == "ecocash":
        return f"EcoCash {currency}"
    if channel in (None, "", "cash"):
        return "Cash"
    return f"{RAIL_NAMES.get(channel, channel).title()} {currency}"


def lines_for(e: dict) -> list:
    acct = _cash_account(e.get("channel"), e.get("currency", "USD"))
    amt, t = e["amount"], e["type"]
    if t in ("sale", "payment_in"):
        out = [(acct, amt, 0), ("Sales", 0, amt)]
    elif t == "purchase":
        out = [("Stock and purchases", amt, 0), (acct, 0, amt)]
    elif t == "payment_out":
        out = [("Supplier payments", amt, 0), (acct, 0, amt)]
    elif t == "expense":
        out = [("Expenses", amt, 0), (acct, 0, amt)]
    elif t == "drawing":
        out = [("Drawings", amt, 0), (acct, 0, amt)]
    else:
        out = [("Other", amt, 0), (acct, 0, amt)]
    fees = (e.get("fee") or 0) + (e.get("imtt") or 0)
    if fees > 0:
        out += [("Fees and IMTT", fees, 0), (acct, 0, fees)]
    return out


def dedupe_key(e: dict):
    if e.get("reference"):
        return "ref:" + e["reference"].upper()
    return None


def post(e: dict) -> int:
    """Write one entry plus its double-entry lines. Returns the entry id."""
    key = dedupe_key(e) or e.get("dedupe")
    eid = db.run(
        """INSERT INTO entries(created_at,date,type,amount,currency,counterparty,item,channel,reference,
           stated_balance,fee,imtt,source,verification,note,dedupe_key,scope) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (e.get("created_at") or db.now(), e.get("date") or date.today().isoformat(), e["type"], round(e["amount"], 2),
         e.get("currency", "USD"), e.get("counterparty"), e.get("item"), e.get("channel") or "cash",
         e.get("reference"), e.get("stated_balance"), round(e.get("fee") or 0, 2), round(e.get("imtt") or 0, 2),
         e.get("source"), e["verification"], e.get("note"), key, scope_for(e)))
    for account, debit, credit in lines_for(e):
        db.run("INSERT INTO lines(entry_id,account,debit,credit) VALUES(?,?,?,?)", (eid, account, round(debit, 2), round(credit, 2)))
    return eid


def _wkey(currency: str, channel: str = "ecocash") -> str:
    return currency if channel in (None, "", "ecocash") else f"{channel}:{currency}"


def wallet_balance(currency: str, channel: str = "ecocash"):
    row = db.one("SELECT balance FROM wallet WHERE currency=?", (_wkey(currency, channel),))
    return row["balance"] if row else None


def set_wallet(currency: str, balance: float, channel: str = "ecocash"):
    db.run("INSERT INTO wallet(currency,balance,updated_at) VALUES(?,?,?) "
           "ON CONFLICT(currency) DO UPDATE SET balance=excluded.balance, updated_at=excluded.updated_at",
           (_wkey(currency, channel), round(balance, 2), db.now()))


# ---------------------------------------------------------------- the balance chain (Chenjera)
def chain_check(prev: float, a: dict):
    """Pure function: does this alert follow on from the previous balance? Returns (ok, expected).
    Fills a['fee'] and a['imtt'] for outgoing alerts that don't show them."""
    t = TARIFFS.get(a["currency"], TARIFFS["USD"])
    if a["direction"] == "in":
        expected = prev + a["amount"]
        return abs(a["stated_balance"] - expected) <= TOL, round(expected, 2)
    stated_costs = (a.get("fee") or 0) + (a.get("imtt") or 0)
    if a.get("fee") is not None or a.get("imtt") is not None:
        expected = prev - a["amount"] - stated_costs
        return abs(a["stated_balance"] - expected) <= TOL, round(expected, 2)
    max_cost = a["amount"] * (t["send_fee_rate"] + t["imtt_rate"]) + 0.05
    expected = prev - a["amount"]
    ok = expected - max_cost - TOL <= a["stated_balance"] <= expected + TOL
    if ok:
        derived = max(0.0, round(expected - a["stated_balance"], 2))
        a["imtt"] = round(min(derived, a["amount"] * t["imtt_rate"]), 2)
        a["fee"] = round(derived - a["imtt"], 2)
    return ok, round(expected, 2)


def standalone_flags(a: dict, text: str) -> dict:
    """Checks that need nothing but the message itself (works for anyone's message).
    'proof' flags show the message is fake; 'warn' flags are reasons for caution."""
    from . import accounts
    proof, warn = [], []
    bal, amt = a.get("stated_balance"), a.get("amount") or 0
    if a["direction"] == "in" and bal is not None and bal + TOL < amt:
        proof.append(("IMPOSSIBLE", "the new balance is lower than the money received"))
    if a.get("reference") and accounts.is_known_fake(a["reference"], a.get("amount"), a.get("stated_balance")):
        warn.append(("KNOWN_FAKE", "this exact message was already proven fake in another TendekAI book"))
    if not a.get("reference"):
        warn.append(("NO_REF", "there is no approval code"))
    elif a.get("channel") == "ecocash" and not RE_ECOCASH_REF.match(a["reference"].upper()):
        warn.append(("ODD_REF", "the approval code is in an unusual format"))
    if bal is None:
        warn.append(("NO_BAL", "the message shows no balance"))
    if RE_SCAM_WORDS.search(text or ""):
        warn.append(("SCAM_WORDS", "it uses words often seen in fake alerts (refund, sent by mistake, pending)"))
    return {"proof": proof, "warn": warn}


def _reused(a: dict):
    """Same approval code already in this book for a DIFFERENT amount or direction: a copied code."""
    if not a.get("reference"):
        return None
    row = db.one("SELECT amount, type FROM entries WHERE dedupe_key=?", ("ref:" + a["reference"].upper(),))
    if row and (abs(row["amount"] - a["amount"]) > TOL or row["type"] != a["type"]):
        return row
    c = db.one("SELECT amount, direction FROM claims WHERE reference=? AND status!='FAKE' ORDER BY id DESC", (a["reference"],))
    if c and c["amount"] is not None and (abs(c["amount"] - a["amount"]) > TOL or c["direction"] != a["direction"]):
        return c
    return None


def check_other(text: str) -> dict:
    """Someone else's message: we can't see their balance, so only standalone checks apply."""
    a = parse_alert(text)
    if not a:
        return {"status": "NOT_ALERT"}
    f = standalone_flags(a, text)
    flags = ", ".join(x[1] for x in (f["proof"] or f["warn"]))
    if f["proof"]:
        return {"status": "OTHER_FAKE", "alert": a, "flags": f, "message": fmt(T["OTHER_FAKE"], flags=flags)}
    if f["warn"]:
        return {"status": "OTHER_WARN", "alert": a, "flags": f, "message": fmt(T["OTHER_WARN"], flags=flags)}
    return {"status": "OTHER_OK", "alert": a, "flags": f, "message": T["OTHER_OK"]}


def _claim(a: dict, status: str, reason: str, expected=None) -> int:
    return db.run("INSERT INTO claims(created_at,amount,currency,direction,counterparty,reference,stated_balance,"
                  "expected_balance,status,reason,kind,rail) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (db.now(), a["amount"], a["currency"], a["direction"], a["counterparty"], a["reference"],
                   a["stated_balance"], expected, status, reason, "alert", a.get("channel") or "ecocash"))


def _implied_previous(a: dict) -> float:
    """The balance just before this alert, if the alert is genuine."""
    if a["direction"] == "in":
        return round(a["stated_balance"] - a["amount"], 2)
    return round(a["stated_balance"] + a["amount"] + (a.get("fee") or 0) + (a.get("imtt") or 0), 2)


def match_pops(a: dict, eid: int) -> list:
    """An incoming verified payment settles a waiting proof of payment for the same amount."""
    out = []
    since = (datetime.now() - timedelta(days=3)).isoformat(timespec="seconds")
    for c in db.q("SELECT * FROM claims WHERE kind='pop' AND status='PENDING' AND currency=? AND created_at>=? "
                  "ORDER BY id", (a["currency"], since)):
        if abs((c["amount"] or 0) - a["amount"]) > TOL:
            continue
        same_ref = c["reference"] and a.get("reference") and c["reference"].upper() in a["reference"].upper()
        same_who = party_key(c["counterparty"]) and party_key(c["counterparty"]).split()[0] in party_key(a.get("counterparty"))
        if same_ref or same_who or not c["counterparty"]:
            db.run("UPDATE claims SET status='CONFIRMED', entry_id=? WHERE id=?", (eid, c["id"]))
            out.append({"claim_id": c["id"], "message": fmt(T["POP_MATCHED"], amt=money(c["amount"]), who=c["counterparty"] or "the customer")})
            break
    return out


def process_alert(text: str, source: str = "wallet_alert", save: bool = True) -> dict:
    """Check one of the trader's OWN alerts. With save=False nothing is written (check-only).
    Verdicts: VERIFIED / ANCHOR (green), UNCONFIRMED / NO_BALANCE (amber, not proven either way),
    FAKE / NEVER_ARRIVED (red, proven), DUPLICATE (already in the books)."""
    from . import accounts
    a = parse_alert(text)
    if not a:
        return {"status": "NOT_ALERT"}
    who = a["counterparty"] or "unknown"
    rail = RAIL_NAMES.get(a["channel"], "EcoCash")
    ch, cur = a["channel"], a["currency"]

    if a["reference"]:
        if db.one("SELECT id FROM entries WHERE dedupe_key=? AND abs(amount-?)<0.011", ("ref:" + a["reference"].upper(), a["amount"])):
            return {"status": "DUPLICATE", "alert": a, "message": T["DUPLICATE"]}
        prior = db.one("SELECT * FROM claims WHERE reference=? AND kind='alert' ORDER BY id DESC", (a["reference"],))
        if prior and prior["status"] in ("NEVER_ARRIVED", "FAKE") and abs((prior["amount"] or 0) - a["amount"]) <= TOL:
            return {"status": prior["status"], "alert": a, "message": fmt(T["FAKE_KNOWN"])}
        if prior and prior["status"] == "PENDING" and abs((prior["amount"] or 0) - a["amount"]) <= TOL:
            return {"status": "UNCONFIRMED", "alert": a, "expected": prior["expected_balance"],
                    "message": fmt(T["UNCONFIRMED"], rail=rail, stated=money(a["stated_balance"] or 0))}

    # 1) proof the message is fake, from the message alone or from this book
    f = standalone_flags(a, text)
    reused = _reused(a)
    if reused:
        f["proof"].append(("REUSED", "the approval code was already used for a different payment"))
    if f["proof"]:
        code = f["proof"][0][0]
        msg = {"IMPOSSIBLE": fmt(T["FAKE_IMPOSSIBLE"], amt=money(a["amount"]), stated=money(a["stated_balance"] or 0)),
               "REUSED": fmt(T["FAKE_REUSED"], ref=a["reference"]),
               "KNOWN_FAKE": T["FAKE_KNOWN"]}[code]
        if save:
            _claim(a, "FAKE", code)
            if code == "IMPOSSIBLE":                       # a reused code belongs to a real payment: never report it
                accounts.report_fake(a["reference"], a["amount"], a["stated_balance"])
        return {"status": "FAKE", "alert": a, "reason": code, "flags": f, "message": msg}

    if a["stated_balance"] is None:
        if save:
            _claim(a, "PENDING", "NO_BALANCE")
        return {"status": "NO_BALANCE", "alert": a, "flags": f, "message": T["NO_BALANCE"]}

    prev = wallet_balance(cur, ch)
    if prev is None:                                          # first alert anchors the chain
        if not save:
            return {"status": "ANCHOR", "alert": a, "message": fmt(T["ANCHOR"], bal=money(a["stated_balance"]))}
        eid = post(dict(a, source=source, verification="VERIFIED", note="anchor", item=None))
        set_wallet(cur, a["stated_balance"], ch)
        return {"status": "ANCHOR", "alert": a, "entry_id": eid,
                "scope": db.one("SELECT scope FROM entries WHERE id=?", (eid,))["scope"],
                "resolved": match_pops(a, eid) if a["direction"] == "in" else [],
                "message": fmt(T["ANCHOR"], bal=money(a["stated_balance"]))}

    ok, expected = chain_check(prev, a)
    pending = db.q("SELECT * FROM claims WHERE kind='alert' AND status='PENDING' AND currency=? AND rail=? "
                   "AND stated_balance IS NOT NULL ORDER BY id", (cur, ch))
    # 2) a later alert that carries on from a waiting alert's balance proves that alert was real
    carried = None
    if not ok:
        prev_implied = _implied_previous(a)
        carried = next((c for c in reversed(pending) if abs(c["stated_balance"] - prev_implied) <= TOL), None)
    if ok or carried:
        if not save:
            key = "VERIFIED_IN" if a["direction"] == "in" else "VERIFIED_OUT"
            return {"status": "VERIFIED", "alert": a, "message": fmt(T[key], amt=money(a["amount"]), who=who,
                                                                       prev=money(carried["stated_balance"] if carried else prev),
                                                                       bal=money(a["stated_balance"]))}
        resolved = []
        if carried:
            ceid = post({"type": "payment_in" if carried["direction"] == "in" else "payment_out", "amount": carried["amount"],
                         "currency": cur, "counterparty": carried["counterparty"], "reference": carried["reference"],
                         "stated_balance": carried["stated_balance"], "channel": ch, "source": source,
                         "verification": "VERIFIED", "note": "confirmed by the next alert"})
            db.run("UPDATE claims SET status='CONFIRMED', entry_id=? WHERE id=?", (ceid, carried["id"]))
            resolved.append({"claim_id": carried["id"], "kind": "confirmed",
                             "message": fmt(T["CONFIRMED_BY_CHAIN"], amt=money(carried["amount"]))})
            prev = carried["stated_balance"]
        else:
            # the chain continued from the trusted balance: alerts that broke it never reached the wallet
            for c in pending:
                if c["reason"] in ("GAP", "BREAKS_CHAIN") and c["direction"] == "in" and c["stated_balance"] > prev + TOL:
                    db.run("UPDATE claims SET status='NEVER_ARRIVED' WHERE id=?", (c["id"],))
                    accounts.report_fake(c["reference"], c["amount"], c["stated_balance"])
                    resolved.append({"claim_id": c["id"], "kind": "never",
                                     "message": fmt(T["NEVER_ARRIVED"], amt=money(c["amount"]), prev=money(prev))})
        eid = post(dict(a, source=source, verification="VERIFIED"))
        set_wallet(cur, a["stated_balance"], ch)
        if a["direction"] == "in":
            resolved += match_pops(a, eid)
        key = "VERIFIED_IN" if a["direction"] == "in" else "VERIFIED_OUT"
        return {"status": "VERIFIED", "alert": a, "entry_id": eid, "resolved": resolved,
                "scope": db.one("SELECT scope FROM entries WHERE id=?", (eid,))["scope"],
                "message": fmt(T[key], amt=money(a["amount"]), who=who, prev=money(prev), bal=money(a["stated_balance"]))}

    # 3) no proof either way: the wallet probably moved (airtime, cash-out, personal payment). Amber, not red.
    if save:
        _claim(a, "PENDING", "GAP", expected)
    msg = fmt(T["UNCONFIRMED"], rail=rail, stated=money(a["stated_balance"]))
    if any(code == "KNOWN_FAKE" for code, _ in f["warn"]):
        msg = {k: T["FAKE_KNOWN"][k] + " " + v for k, v in msg.items()}
    return {"status": "UNCONFIRMED", "alert": a, "expected": expected, "flags": f, "message": msg}


def anchor(currency: str, balance: float, channel: str = "ecocash") -> dict:
    """The trader checked her real balance. Re-anchor the chain: a waiting alert whose balance matches is
    confirmed; if the real balance has not moved since the last trusted alert, waiting incoming alerts never arrived."""
    from . import accounts
    old = wallet_balance(currency, channel)
    set_wallet(currency, balance, channel)
    confirmed, never = [], []
    for c in db.q("SELECT * FROM claims WHERE kind='alert' AND status='PENDING' AND currency=? AND rail=? "
                  "AND direction='in' AND stated_balance IS NOT NULL", (currency, channel)):
        if old is not None and abs(balance - old) <= TOL and abs((c["stated_balance"] or 0) - balance) > TOL:
            db.run("UPDATE claims SET status='NEVER_ARRIVED' WHERE id=?", (c["id"],))
            accounts.report_fake(c["reference"], c["amount"], c["stated_balance"])
            never.append(fmt(T["NEVER_BY_BALANCE"], amt=money(c["amount"]), prev=money(balance)))
    for c in db.q("SELECT * FROM claims WHERE kind='alert' AND status='PENDING' AND currency=? AND rail=? "
                  "AND stated_balance IS NOT NULL", (currency, channel)):
        if abs((c["stated_balance"] or 0) - balance) <= TOL:
            eid = post({"type": "payment_in" if c["direction"] == "in" else "payment_out", "amount": c["amount"],
                        "currency": currency, "counterparty": c["counterparty"], "reference": c["reference"],
                        "stated_balance": c["stated_balance"], "channel": channel, "source": "wallet_alert",
                        "verification": "VERIFIED", "note": "confirmed by balance check"})
            db.run("UPDATE claims SET status='CONFIRMED', entry_id=? WHERE id=?", (eid, c["id"]))
            confirmed.append(fmt(T["CONFIRMED_BY_BALANCE"], amt=money(c["amount"])))
    return {"balance": balance, "confirmed": confirmed, "never": never}


def claim_check(amount: float, name: str = "", minutes: int = 120) -> dict:
    since = (datetime.now() - timedelta(minutes=minutes)).isoformat(timespec="seconds")
    rows = db.q("SELECT * FROM entries WHERE type='payment_in' AND verification='VERIFIED' AND created_at>=? "
                "AND abs(amount-?)<0.01 ORDER BY id DESC", (since, amount))
    if name:
        rows = [r for r in rows if r["counterparty"] and name.lower().split()[0] in r["counterparty"].lower()] or rows
    if rows:
        return {"status": "MATCHED", "message": fmt(T["CLAIM_MATCHED"], amt=money(amount), who=rows[0]["counterparty"] or "the customer")}
    return {"status": "NOT_YET", "message": T["CLAIM_NOT_YET"]}


# ---------------------------------------------------------------- notes without AI (demo mode)
_UNITS = {"imwe": 1, "rimwe": 1, "chimwe": 1, "mbiri": 2, "piri": 2, "viri": 2, "tatu": 3, "na": 4, "shanu": 5,
          "tanhatu": 6, "nomwe": 7, "sere": 8, "pfumbamwe": 9}


def shona_number(text: str):
    t = text.lower()
    m = re.search(r"makumi\s+ma(viri|tatu|na|shanu|tanhatu|nomwe|sere|pfumbamwe)(?:\s+ne(?:ma|ri|chi)?(\w+))?", t)
    if m:
        tens = {"viri": 2, "tatu": 3, "na": 4, "shanu": 5, "tanhatu": 6, "nomwe": 7, "sere": 8, "pfumbamwe": 9}[m.group(1)] * 10
        unit = _UNITS.get(m.group(2) or "", 0)
        return tens + unit
    m = re.search(r"\bgumi(?:\s+ne(?:ma|ri|chi)?(\w+))?", t)
    if m:
        return 10 + _UNITS.get(m.group(1) or "", 0)
    return None


def parse_note(text: str):
    """Rule-based fallback used when CAIMEX is not connected. The AI (P5) does this better."""
    t = text or ""
    low = t.lower()
    amount = None
    m = re.search(r"\((\d+(?:\.\d{1,2})?)\)", t) or re.search(r"(?:\$|usd\s?)(\d+(?:\.\d{1,2})?)", low) \
        or re.search(r"(\d+(?:\.\d{1,2})?)\s*(?:dollars|madhora|usd)", low)
    if m:
        amount = float(m.group(1))
    else:
        md = re.search(r"madhora\s+(.+)", low)
        amount = shona_number(md.group(1)) if md else None
    if amount is None:
        return None
    if re.search(r"ndatenga\b|bought|purchased|ngithengile|stock", low):
        typ = "purchase"
    elif re.search(r"rendi|rent|transport|ndabhadhara|paid|expense|electricity|magetsi", low):
        typ = "expense"
    else:
        typ = "sale"
    channel = "ecocash" if "ecocash" in low else "cash"
    item = re.sub(r"\(.*?\)|\$\s?\d+(?:\.\d+)?|madhora.*$|\d+(?:\.\d+)?\s*(dollars|usd)|\bfor\b(?=\s*(cash|ecocash)?\s*$)", "", t, flags=re.I)
    item = " ".join(item.split()).strip(" ,.")
    return {"type": typ, "amount": amount, "currency": "USD", "channel": channel, "item": item[:80] or None,
            "counterparty": None, "reference": None, "stated_balance": None, "confidence": 0.6}


def parse_document(text: str):
    """Rule-based fallback for invoices/receipts when CAIMEX is not connected: take the total."""
    t = text or ""
    m = re.search(r"(?i)total(?:\s+due|\s+amount)?\s*[:=]?\s*(?:usd|\$)?\s*(\d[\d,]*(?:\.\d{1,2})?)", t)
    amounts = [float(x.replace(",", "")) for x in re.findall(r"\$\s?(\d[\d,]*(?:\.\d{1,2})?)", t)]
    amount = float(m.group(1).replace(",", "")) if m else (max(amounts) if amounts else None)
    if not amount:
        return None
    first = next((ln.strip() for ln in t.splitlines() if ln.strip()), "Document")
    who = re.search(r"-\s*([A-Z][\w &'.]{2,40})$", first)
    return {"type": "purchase", "amount": amount, "currency": "USD", "channel": "cash", "item": first[:60],
            "counterparty": who.group(1) if who else None, "reference": None, "stated_balance": None, "confidence": 0.6}


# ---------------------------------------------------------------- reports
def _period_start(period: str):
    today = date.today()
    return {"today": today, "week": today - timedelta(days=6), "month": today - timedelta(days=29)}.get(period)


def summary(period: str = "week", currency: str = "USD") -> dict:
    start = _period_start(period)
    rows = db.q("SELECT * FROM entries WHERE currency=? AND coalesce(scope,'business')='business'" + (" AND date>=?" if start else ""),
                (currency, start.isoformat()) if start else (currency,))
    t = TARIFFS.get(currency, TARIFFS["USD"])
    sales = sum(r["amount"] for r in rows if r["type"] in ("sale", "payment_in"))
    verified = sum(r["amount"] for r in rows if r["type"] in ("sale", "payment_in") and r["verification"] == "VERIFIED")
    costs = sum(r["amount"] for r in rows if r["type"] in ("purchase", "expense", "payment_out"))
    fees = sum((r["fee"] or 0) + (r["imtt"] or 0) for r in rows)
    pending = db.q("SELECT * FROM claims WHERE status='PENDING' AND currency=?", (currency,))
    to_sort = db.one("SELECT COUNT(*) AS n FROM entries WHERE scope='review'")["n"]
    personal = db.one("SELECT COUNT(*) AS n FROM entries WHERE scope='personal'")["n"]
    return {
        "period": period, "currency": currency,
        "sales": round(sales, 2), "costs": round(costs, 2), "fees_imtt": round(fees, 2),
        "true_profit": round(sales - costs - fees, 2),
        "verified_share": round(verified / sales, 3) if sales else 0.0,
        "wallet_balance": wallet_balance(currency),
        "pending_claims": len([c for c in pending if c["kind"] == "alert"]),
        "pending_pops": len([c for c in pending if c["kind"] == "pop"]),
        "to_sort": to_sort, "personal_count": personal,
        "tariff_note": f"Fees and IMTT from a dated sample table ({TARIFFS['dated']}); IMTT {t['imtt_rate']*100:.1f}%.",
    }


def recent(limit: int = 30) -> list:
    entries = db.q("SELECT * FROM entries ORDER BY id DESC LIMIT ?", (limit,))
    claims = db.q("SELECT * FROM claims ORDER BY id DESC LIMIT ?", (limit,))
    return {"entries": entries, "claims": claims}


def passport_features(currency: str = "USD") -> dict:
    rows = db.q("SELECT * FROM entries WHERE currency=? AND coalesce(scope,'business')='business' ORDER BY date", (currency,))
    if not rows:
        return {"period": None, "months_active": 0}
    first, last = date.fromisoformat(rows[0]["date"]), date.fromisoformat(rows[-1]["date"])
    sales_by_month, supplier_months = {}, set()
    total, verified, self_rep, doc = 0.0, 0.0, 0.0, 0.0
    for r in rows:
        mkey = r["date"][:7]
        if r["type"] in ("sale", "payment_in"):
            sales_by_month[mkey] = sales_by_month.get(mkey, 0) + r["amount"]
            total += r["amount"]
            if r["verification"] == "VERIFIED":
                verified += r["amount"]
            elif r["verification"] == "DOCUMENT":
                doc += r["amount"]
            else:
                self_rep += r["amount"]
        if r["type"] in ("purchase", "payment_out"):
            supplier_months.add(mkey)
    # compare months fairly: sales per calendar day covered, scaled to 30 days
    per_month = {}
    for mkey, amt in sales_by_month.items():
        y, m = map(int, mkey.split("-"))
        m_start = date(y, m, 1)
        m_end = (date(y + (m == 12), (m % 12) + 1, 1) - timedelta(days=1))
        days = (min(m_end, last) - max(m_start, first)).days + 1
        per_month[mkey] = amt / max(days, 1) * 30
    days_total = (last - first).days + 1
    avg = total / max(days_total, 1) * 30
    return {
        "period": f"{first.isoformat()} to {last.isoformat()}",
        "months_active": len(sales_by_month),
        "avg_monthly_sales": round(avg, 2),
        "lowest_month_ratio": round(min(per_month.values()) / avg, 2) if per_month and avg else 0,
        "supplier_payment_months": len(supplier_months),
        "verified_share": round(verified / total, 3) if total else 0,
        "self_reported_share": round(self_rep / total, 3) if total else 0,
        "document_share": round(doc / total, 3) if total else 0,
        "currency": currency,
    }
