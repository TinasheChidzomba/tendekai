"""Statement import: the strongest proof TendekAI can get. An EcoCash or bank statement
(CSV or PDF) comes from the provider, so each row is treated as verified. Importing one
reconciles the books: it confirms waiting alerts and POPs, upgrades self-reported entries
it can match, proves which waiting alerts never arrived, fills the gaps (airtime, cash-outs,
personal payments) and re-anchors the balance chain. Plain code; CAIMEX (P10) is only a
fallback for statement layouts the rules cannot read."""
import csv
import io
import re
from datetime import date, datetime, timedelta

from . import accounts, caimex, db, ledger
from .config import ai_enabled
from .messages import T, fmt
from .prompts import P10_STATEMENT
from .redact import redact

TOL = 0.011
DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%Y/%m/%d", "%d %b %Y", "%d %B %Y",
                "%d-%b-%Y", "%d-%b-%y", "%d %b %y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M",
                "%d/%m/%Y %H:%M:%S")
COLS = {
    "date": ("transaction date", "value date", "posting date", "date"),
    "time": ("time",),
    "desc": ("description", "details", "narration", "narrative", "particulars", "transaction details", "remarks", "type"),
    "ref": ("reference", "ref", "receipt", "transaction id", "txn id", "approval", "trans id"),
    "in": ("money in", "credit", "credits", "paid in", "deposit", "amount in", "cr"),
    "out": ("money out", "debit", "debits", "paid out", "withdrawal", "amount out", "dr"),
    "amount": ("amount", "value"),
    "balance": ("balance", "running balance", "available balance"),
    "party": ("counterparty", "from/to", "from", "to", "name", "beneficiary", "sender", "recipient"),
}
OUT_WORDS = re.compile(r"\b(sent|paid|payment|pay merchant|withdraw|cash ?out|airtime|bundle|data|zesa|electricity|bill|debit|charge|fee|imtt|tax|transfer to)\b", re.I)
IN_WORDS = re.compile(r"\b(received|deposit|credit|cash ?in|transfer from|refund)\b", re.I)
EXPENSE_WORDS = re.compile(r"\b(airtime|bundle|data|zesa|electricity|bill|charge|fee|imtt|tax)\b", re.I)
MAYBE_PERSONAL = re.compile(r"\b(airtime|bundle|data|zesa|electricity|school|fees|rent|transfer to)\b", re.I)


def parse_date(s: str):
    s = (s or "").strip()
    for f in DATE_FORMATS:
        try:
            return datetime.strptime(s, f).date().isoformat()
        except ValueError:
            continue
    return None


def parse_money(s):
    if s is None:
        return None
    t = str(s).strip()
    if not t or t in ("-", "—"):
        return None
    neg = t.startswith("(") and t.endswith(")") or t.startswith("-") or t.upper().endswith("DR")
    t = re.sub(r"[^\d.]", "", t.replace(",", ""))
    if not t or t == ".":
        return None
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


def _party(desc: str):
    m = re.search(r"\b(?:from|to|received from|payment to|paid to)\s+([A-Za-z][A-Za-z .'\-]{1,40}?)(?=\s*(?:\(|,|\.|$|ref|\d))", desc or "", re.I)
    return m.group(1).strip().title() if m else None


def parse_csv(text: str) -> list:
    sample = text[:4000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    head_i, cols = None, {}
    for i, r in enumerate(rows[:15]):
        low = [c.strip().lower() for c in r]
        found = {}
        for key, names in COLS.items():
            for j, c in enumerate(low):
                if j not in found.values() and any(c == n or c.startswith(n + " ") or n == c.replace("_", " ") for n in names):
                    found.setdefault(key, j)
        if "date" in found and ({"in", "out"} & found.keys() or "amount" in found):
            head_i, cols = i, found
            break
    if head_i is None:
        return []
    out = []
    for r in rows[head_i + 1:]:
        if not any(x.strip() for x in r):
            continue
        get = lambda k: r[cols[k]].strip() if k in cols and cols[k] < len(r) else ""
        d = parse_date(get("date")) or parse_date((get("date") + " " + get("time")).strip())
        if not d:
            continue
        desc = get("desc")
        mi, mo = parse_money(get("in")), parse_money(get("out"))
        amt = parse_money(get("amount"))
        if mi:
            direction, amount = "in", abs(mi)
        elif mo:
            direction, amount = "out", abs(mo)
        elif amt:
            direction = "out" if amt < 0 or (OUT_WORDS.search(desc) and not IN_WORDS.search(desc)) else "in"
            amount = abs(amt)
        else:
            continue
        out.append({"date": d, "time": get("time") or None, "description": desc, "reference": get("ref") or None,
                    "direction": direction, "amount": round(amount, 2), "balance": parse_money(get("balance")),
                    "counterparty": get("party") or _party(desc)})
    return out


LINE = re.compile(r"^\s*(\d{4}-\d{2}-\d{2}|\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}[ \-](?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[ \-]\d{2,4})\s+(.*)$", re.I)
MONEY = re.compile(r"\(?-?\d[\d,]*\.\d{2}\)?(?:\s?(?:CR|DR))?", re.I)
REF_TOKEN = re.compile(r"\b([A-Z]{2}\d{6}\.\d{4}\.[A-Z]\d{3,6}|[A-Z0-9]{8,20})\b")


def parse_text(text: str) -> list:
    out, prev_bal = [], None
    for line in (text or "").splitlines():
        m = LINE.match(line)
        if not m:
            continue
        d = parse_date(m.group(1).replace("-", " ") if re.search(r"[a-z]", m.group(1), re.I) else m.group(1))
        rest = m.group(2)
        nums = MONEY.findall(rest)
        if not d or not nums:
            continue
        vals = [parse_money(x) for x in nums]
        bal = vals[-1] if len(vals) >= 2 else None
        amt = vals[-2] if len(vals) >= 2 else vals[-1]
        desc = MONEY.sub("", rest).strip()
        if amt is None:
            continue
        if amt < 0:
            direction = "out"
        elif prev_bal is not None and bal is not None and abs(round(prev_bal - abs(amt), 2) - bal) <= TOL:
            direction = "out"
        elif prev_bal is not None and bal is not None and abs(round(prev_bal + abs(amt), 2) - bal) <= TOL:
            direction = "in"
        else:
            direction = "out" if OUT_WORDS.search(desc) and not IN_WORDS.search(desc) else "in"
        ref = REF_TOKEN.search(desc)
        out.append({"date": d, "time": None, "description": desc[:120], "reference": ref.group(1) if ref else None,
                    "direction": direction, "amount": round(abs(amt), 2), "balance": bal, "counterparty": _party(desc)})
        prev_bal = bal if bal is not None else prev_bal
    return out


def ai_rows(text: str) -> list:
    r = caimex.chat_json("C10 Statement", "P10", "fast", P10_STATEMENT, f"<statement>\n{redact(text[:12000])}\n</statement>", max_tokens=3000)
    rows = []
    for x in (r.get("rows") or [])[:200]:
        d = parse_date(str(x.get("date") or ""))
        amt = parse_money(x.get("amount"))
        if not d or not amt:
            continue
        rows.append({"date": d, "time": None, "description": str(x.get("description") or "")[:120],
                     "reference": x.get("reference"), "direction": "out" if x.get("direction") == "out" else "in",
                     "amount": round(abs(amt), 2), "balance": parse_money(x.get("balance")),
                     "counterparty": x.get("counterparty")})
    return rows


def read_file(name: str, data: bytes) -> tuple:
    """Returns (rows, how) for a CSV, PDF or text statement."""
    name = (name or "").lower()
    if name.endswith(".pdf"):
        from pypdf import PdfReader
        text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
    else:
        text = data.decode("utf-8-sig", errors="ignore")
    rows, how = [], "rules"
    if not name.endswith(".pdf") and ("," in text or ";" in text or "\t" in text):
        rows = parse_csv(text)
    if not rows:
        rows = parse_text(text)
    if not rows and ai_enabled() and text.strip():
        try:
            rows, how = ai_rows(text), "caimex"
        except Exception:
            rows = []
    return rows, how


def _near(d1: str, d2: str, before: int = 1, after: int = 1) -> bool:
    try:
        delta = (date.fromisoformat(d1) - date.fromisoformat(d2)).days
    except (TypeError, ValueError):
        return False
    return -before <= delta <= after


def reconcile(rows: list, rail: str = "ecocash", currency: str = "USD", filename: str = "") -> dict:
    rows = sorted(rows, key=lambda r: (r["date"], r.get("time") or ""))
    rail = rail if rail in ledger.RAIL_NAMES else "ecocash"
    matched = confirmed = new = never = upgraded = 0
    notes = []
    for r in rows:
        typ_in = r["direction"] == "in"
        key = ("ref:" + r["reference"].upper()) if r.get("reference") else \
              f"stmt:{rail}:{r['date']}:{r.get('time') or ''}:{r['direction']}:{r['amount']:.2f}:{r.get('balance')}"
        e = db.one("SELECT * FROM entries WHERE dedupe_key=?", (key,))
        if e:
            matched += 1
            if e["verification"] != "VERIFIED":
                db.run("UPDATE entries SET verification='VERIFIED', note=? WHERE id=?", ("confirmed by statement", e["id"]))
                upgraded += 1
            continue
        # a waiting alert (same reference, or same amount and day)
        c = None
        if r.get("reference"):
            c = db.one("SELECT * FROM claims WHERE kind='alert' AND status='PENDING' AND upper(reference)=upper(?)", (r["reference"],))
        if not c:
            for x in db.q("SELECT * FROM claims WHERE kind='alert' AND status='PENDING' AND direction=? AND currency=? "
                          "AND abs(amount-?)<0.011", (r["direction"], currency, r["amount"])):
                if _near(r["date"], x["created_at"][:10]) and not (x["reference"] and r.get("reference")):
                    c = x
                    break
        if c:
            eid = ledger.post({"date": r["date"], "type": "payment_in" if typ_in else "payment_out", "amount": c["amount"],
                               "currency": currency, "counterparty": c["counterparty"] or r.get("counterparty"),
                               "reference": c["reference"] or r.get("reference"), "stated_balance": r.get("balance"),
                               "channel": rail, "source": "statement", "verification": "VERIFIED",
                               "note": "alert confirmed by statement"})
            db.run("UPDATE claims SET status='CONFIRMED', entry_id=? WHERE id=?", (eid, c["id"]))
            confirmed += 1
            notes.append(fmt(T["CONFIRMED_BY_CHAIN"], amt=f"{c['amount']:,.2f}"))
            continue
        # a waiting proof of payment
        if typ_in:
            pops = db.q("SELECT * FROM claims WHERE kind='pop' AND status='PENDING' AND currency=? AND abs(amount-?)<0.011",
                        (currency, r["amount"]))
            p = next((x for x in pops if _near(r["date"], x["created_at"][:10], before=1, after=3) and
                      (not x["counterparty"] or ledger.party_key(x["counterparty"]).split()[0] in
                       ledger.party_key(r.get("counterparty") or r.get("description")) or
                       (x["reference"] and r.get("reference") and x["reference"].upper() == r["reference"].upper()))), None)
            if p:
                eid = ledger.post({"date": r["date"], "type": "payment_in", "amount": r["amount"], "currency": currency,
                                   "counterparty": p["counterparty"] or r.get("counterparty"), "reference": r.get("reference"),
                                   "stated_balance": r.get("balance"), "channel": rail, "source": "statement",
                                   "verification": "VERIFIED", "note": "POP confirmed by statement"})
                db.run("UPDATE claims SET status='CONFIRMED', entry_id=? WHERE id=?", (eid, p["id"]))
                confirmed += 1
                notes.append(fmt(T["POP_MATCHED"], amt=f"{r['amount']:,.2f}", who=p["counterparty"] or "the customer"))
                continue
        # an entry she typed or said herself that this row proves
        types = ("sale", "payment_in") if typ_in else ("purchase", "expense", "payment_out")
        cand = [x for x in db.q("SELECT * FROM entries WHERE verification!='VERIFIED' AND channel=? AND abs(amount-?)<0.011",
                                (rail, r["amount"])) if x["type"] in types and _near(r["date"], x["date"])]
        if cand:
            x = cand[0]
            db.run("UPDATE entries SET verification='VERIFIED', note=? WHERE id=?", ("confirmed by statement", x["id"]))
            if not x["dedupe_key"] and not db.one("SELECT id FROM entries WHERE dedupe_key=?", (key,)):
                db.run("UPDATE entries SET dedupe_key=?, reference=coalesce(reference, ?) WHERE id=?", (key, r.get("reference"), x["id"]))
            matched += 1
            upgraded += 1
            continue
        # a transaction TendekAI had not seen: add it, verified, and let her sort business/personal
        desc = r.get("description") or ""
        typ = ("payment_in" if typ_in else ("expense" if EXPENSE_WORDS.search(desc) else "payment_out"))
        e = {"date": r["date"], "type": typ, "amount": r["amount"], "currency": currency,
             "counterparty": r.get("counterparty"), "item": desc[:60] or None, "reference": r.get("reference"),
             "stated_balance": r.get("balance"), "channel": rail, "source": "statement",
             "verification": "VERIFIED", "note": "from statement"}
        if not r.get("reference"):
            e["dedupe"] = key
        if MAYBE_PERSONAL.search(desc) and not db.one("SELECT 1 FROM rules WHERE counterparty_key=?", (ledger.party_key(r.get("counterparty")),)):
            e["scope"] = "review"                         # airtime, bills, transfers: could be personal, so ask
        ledger.post(e)
        new += 1
    # waiting incoming alerts inside the statement's dates that are not on it never reached the wallet
    if rows:
        first, last = rows[0]["date"], rows[-1]["date"]
        for c in db.q("SELECT * FROM claims WHERE kind='alert' AND status='PENDING' AND direction='in' AND currency=? AND rail=?",
                      (currency, rail)):
            if first <= c["created_at"][:10] <= last:
                db.run("UPDATE claims SET status='NEVER_ARRIVED', reason='NOT_ON_STATEMENT' WHERE id=?", (c["id"],))
                accounts.report_fake(c["reference"], c["amount"], c["stated_balance"])
                never += 1
        last_bal = next((r["balance"] for r in reversed(rows) if r.get("balance") is not None), None)
        if last_bal is not None:
            ledger.set_wallet(currency, last_bal, rail)
    db.run("INSERT INTO statements(imported_at,filename,rail,rows,matched,confirmed,new_entries,never_arrived,period_from,period_to) "
           "VALUES(?,?,?,?,?,?,?,?,?,?)", (db.now(), filename[:80], rail, len(rows), matched, confirmed, new, never,
                                          rows[0]["date"] if rows else None, rows[-1]["date"] if rows else None))
    to_sort = db.one("SELECT COUNT(*) AS n FROM entries WHERE scope='review'")["n"]
    return {"rows": len(rows), "matched": matched, "confirmed": confirmed, "new": new, "never": never,
            "upgraded": upgraded, "to_sort": to_sort, "notes": notes,
            "message": fmt(T["STATEMENT_DONE"], rows=len(rows), matched=matched, confirmed=confirmed, never=never, new=new)}


def sample_csv() -> str:
    """A sample EcoCash statement for the demo, dated today. It contains the day's genuine
    alerts plus the airtime purchase and Chipo's payment that the trader never shared."""
    today = date.today().isoformat()
    rows = [
        ("08:14", "Received from RUTENDO MARUFU", "MP261204.0814.A10021", "12.00", "", "58.00"),
        ("09:02", "Received from TATENDA MOYO", "MP261204.0902.A10022", "8.00", "", "66.00"),
        ("10:05", "Received from FARAI CHIKAFU", "MP261204.1005.A10023", "5.00", "", "71.00"),
        ("10:30", "Payment to MBARE WHOLESALERS (incl. charge and IMTT)", "MP261204.1030.A10024", "", "30.99", "40.01"),
        ("11:02", "Airtime purchase", "MP261204.1102.A10025", "", "1.00", "39.01"),
        ("11:15", "Received from CHIPO NDLOVU", "MP261204.1115.A10026", "15.00", "", "54.01"),
    ]
    lines = ["Date,Time,Description,Reference,Money in,Money out,Balance"]
    lines += [f"{today},{t},{d},{r},{i},{o},{b}" for t, d, r, i, o, b in rows]
    return "\n".join(lines) + "\n"
