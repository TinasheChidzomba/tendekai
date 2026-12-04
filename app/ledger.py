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
RE_BAL = re.compile(r"(?:new\s+(?:wallet\s+)?bal(?:ance)?|available\s+bal(?:ance)?|bal(?:ance)?)\s*(?:is|:|=)?\s*" + _AMT, re.I)
RE_REF = re.compile(r"(?:approval\s*code|txn\s*id|trans(?:action)?\s*(?:id|ref)|ref(?:erence)?(?:\s*no)?)\s*[:.]?\s*([A-Za-z0-9][A-Za-z0-9.\-]{3,})", re.I)
RE_FEE = re.compile(r"(?:charge|fee)s?\s*(?:of|:)?\s*" + _AMT, re.I)
RE_IMTT = re.compile(r"(?:imtt|2%\s*tax|tax)\s*(?:of|:)?\s*" + _AMT, re.I)
RE_FROM = re.compile(r"\bfrom\s+([A-Za-z][A-Za-z .'\-]{1,40}?)(?=\s*\(|\s*[.,]|\s+approval|\s+txn|\s+on\s|\s*$)", re.I)
RE_TO = re.compile(r"\bto\s+([A-Za-z][A-Za-z .'\-]{1,40}?)(?=\s*\(|\s*[.,]|\s+approval|\s+txn|\s+on\s|\s*$)", re.I)


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def _cur(s: str) -> str:
    return "ZWG" if s.upper() in ("ZWG", "ZIG", "ZWL") else "USD"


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
        "channel": "ecocash",
    }


# ---------------------------------------------------------------- posting
def _cash_account(channel: str, currency: str) -> str:
    if channel == "ecocash":
        return f"EcoCash {currency}"
    if channel in (None, "", "cash"):
        return "Cash"
    return channel.title()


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
    key = dedupe_key(e)
    eid = db.run(
        """INSERT INTO entries(created_at,date,type,amount,currency,counterparty,item,channel,reference,
           stated_balance,fee,imtt,source,verification,note,dedupe_key) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (e.get("created_at") or db.now(), e.get("date") or date.today().isoformat(), e["type"], round(e["amount"], 2),
         e.get("currency", "USD"), e.get("counterparty"), e.get("item"), e.get("channel") or "cash",
         e.get("reference"), e.get("stated_balance"), round(e.get("fee") or 0, 2), round(e.get("imtt") or 0, 2),
         e.get("source"), e["verification"], e.get("note"), key))
    for account, debit, credit in lines_for(e):
        db.run("INSERT INTO lines(entry_id,account,debit,credit) VALUES(?,?,?,?)", (eid, account, round(debit, 2), round(credit, 2)))
    return eid


def wallet_balance(currency: str):
    row = db.one("SELECT balance FROM wallet WHERE currency=?", (currency,))
    return row["balance"] if row else None


def set_wallet(currency: str, balance: float):
    db.run("INSERT INTO wallet(currency,balance,updated_at) VALUES(?,?,?) "
           "ON CONFLICT(currency) DO UPDATE SET balance=excluded.balance, updated_at=excluded.updated_at",
           (currency, round(balance, 2), db.now()))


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


def process_alert(text: str, source: str = "wallet_alert") -> dict:
    a = parse_alert(text)
    if not a:
        return {"status": "NOT_ALERT"}
    who = a["counterparty"] or "unknown"
    if a["reference"]:
        if db.one("SELECT id FROM entries WHERE dedupe_key=?", ("ref:" + a["reference"].upper(),)):
            return {"status": "DUPLICATE", "alert": a, "message": T["DUPLICATE"]}
        prior = db.one("SELECT * FROM claims WHERE reference=? ORDER BY id DESC", (a["reference"],))
        if prior and prior["status"] == "NEVER_ARRIVED":
            prev_bal = (prior["expected_balance"] or 0) - (prior["amount"] or 0)
            return {"status": "NEVER_ARRIVED", "alert": a, "expected": prior["expected_balance"],
                    "message": fmt(T["NEVER_ARRIVED"], amt=money(a["amount"]), prev=money(prev_bal))}
        if prior and prior["status"] == "UNMATCHED":
            return {"status": "UNMATCHED", "alert": a, "expected": prior["expected_balance"],
                    "message": fmt(T["UNMATCHED"], stated=money(a["stated_balance"] or 0), expected=money(prior["expected_balance"] or 0))}
    if a["stated_balance"] is None:
        db.run("INSERT INTO claims(created_at,amount,currency,direction,counterparty,reference,stated_balance,expected_balance,status,reason) "
               "VALUES(?,?,?,?,?,?,?,?,?,?)", (db.now(), a["amount"], a["currency"], a["direction"], a["counterparty"],
                                               a["reference"], None, None, "UNMATCHED", "NO_BALANCE"))
        return {"status": "NO_BALANCE", "alert": a, "message": T["NO_BALANCE"]}

    prev = wallet_balance(a["currency"])
    if prev is None:                                          # first alert anchors the chain
        e = dict(a, source=source, verification="VERIFIED", note="anchor", item=None)
        eid = post(e)
        set_wallet(a["currency"], a["stated_balance"])
        return {"status": "ANCHOR", "alert": a, "entry_id": eid,
                "message": fmt(T["ANCHOR"], bal=money(a["stated_balance"]))}

    ok, expected = chain_check(prev, a)
    if ok:
        e = dict(a, source=source, verification="VERIFIED")
        eid = post(e)
        set_wallet(a["currency"], a["stated_balance"])
        resolved = []
        for c in db.q("SELECT * FROM claims WHERE status='UNMATCHED' AND currency=? AND reason='BREAKS_CHAIN'", (a["currency"],)):
            db.run("UPDATE claims SET status='NEVER_ARRIVED' WHERE id=?", (c["id"],))
            resolved.append({"claim_id": c["id"], "amount": c["amount"],
                             "message": fmt(T["NEVER_ARRIVED"], amt=money(c["amount"]), prev=money(prev))})
        key = "VERIFIED_IN" if a["direction"] == "in" else "VERIFIED_OUT"
        return {"status": "VERIFIED", "alert": a, "entry_id": eid, "resolved": resolved,
                "message": fmt(T[key], amt=money(a["amount"]), who=who, prev=money(prev), bal=money(a["stated_balance"]))}

    shown_expected = expected
    db.run("INSERT INTO claims(created_at,amount,currency,direction,counterparty,reference,stated_balance,expected_balance,status,reason) "
           "VALUES(?,?,?,?,?,?,?,?,?,?)", (db.now(), a["amount"], a["currency"], a["direction"], a["counterparty"],
                                           a["reference"], a["stated_balance"], round(shown_expected, 2), "UNMATCHED", "BREAKS_CHAIN"))
    return {"status": "UNMATCHED", "alert": a, "expected": round(shown_expected, 2),
            "message": fmt(T["UNMATCHED"], stated=money(a["stated_balance"]), expected=money(shown_expected))}


def anchor(currency: str, balance: float) -> dict:
    """The trader checked her real balance. Re-anchor the chain and confirm any alert that matches it."""
    set_wallet(currency, balance)
    confirmed = []
    for c in db.q("SELECT * FROM claims WHERE status='UNMATCHED' AND currency=? AND stated_balance IS NOT NULL", (currency,)):
        if abs((c["stated_balance"] or 0) - balance) <= TOL:
            post({"type": "payment_in" if c["direction"] == "in" else "payment_out", "amount": c["amount"],
                  "currency": currency, "counterparty": c["counterparty"], "reference": c["reference"],
                  "stated_balance": c["stated_balance"], "channel": "ecocash", "source": "wallet_alert",
                  "verification": "VERIFIED", "note": "confirmed by balance check"})
            db.run("UPDATE claims SET status='CONFIRMED' WHERE id=?", (c["id"],))
            confirmed.append(fmt(T["CONFIRMED_BY_BALANCE"], amt=money(c["amount"])))
    return {"balance": balance, "confirmed": confirmed}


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
    rows = db.q("SELECT * FROM entries WHERE currency=?" + (" AND date>=?" if start else ""),
                (currency, start.isoformat()) if start else (currency,))
    t = TARIFFS.get(currency, TARIFFS["USD"])
    sales = sum(r["amount"] for r in rows if r["type"] in ("sale", "payment_in"))
    verified = sum(r["amount"] for r in rows if r["type"] in ("sale", "payment_in") and r["verification"] == "VERIFIED")
    costs = sum(r["amount"] for r in rows if r["type"] in ("purchase", "expense", "payment_out"))
    fees = sum((r["fee"] or 0) + (r["imtt"] or 0) for r in rows)
    pending = db.q("SELECT * FROM claims WHERE status='UNMATCHED' AND currency=?", (currency,))
    return {
        "period": period, "currency": currency,
        "sales": round(sales, 2), "costs": round(costs, 2), "fees_imtt": round(fees, 2),
        "true_profit": round(sales - costs - fees, 2),
        "verified_share": round(verified / sales, 3) if sales else 0.0,
        "wallet_balance": wallet_balance(currency),
        "pending_claims": len(pending),
        "tariff_note": f"Fees and IMTT from a dated sample table ({TARIFFS['dated']}); IMTT {t['imtt_rate']*100:.1f}%.",
    }


def recent(limit: int = 30) -> list:
    entries = db.q("SELECT * FROM entries ORDER BY id DESC LIMIT ?", (limit,))
    claims = db.q("SELECT * FROM claims ORDER BY id DESC LIMIT ?", (limit,))
    return {"entries": entries, "claims": claims}


def passport_features(currency: str = "USD") -> dict:
    rows = db.q("SELECT * FROM entries WHERE currency=? ORDER BY date", (currency,))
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
