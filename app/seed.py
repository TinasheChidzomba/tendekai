"""Load sample data so the demo has six months of history. Run from the app (Demo -> Reset)
or with:  python -m app.seed"""
import json
import random
from datetime import date, timedelta

from . import db, ledger
from .config import ROOT

SAMPLES = json.loads((ROOT / "data" / "samples.json").read_text(encoding="utf-8"))


def sample(group: str, key: str) -> str:
    return next(s["text"] for s in SAMPLES[group] if s["key"] == key)


def run():
    db.reset()
    rnd = random.Random(7)
    today = date.today()
    start = today - timedelta(days=182)
    d = start
    while d < today:
        if d.weekday() != 6:                                    # closed on Sundays
            eco = round(rnd.uniform(30, 48), 2)
            cash = round(rnd.uniform(10, 22), 2)
            ledger.post({"date": d.isoformat(), "created_at": d.isoformat() + "T18:00:00", "type": "payment_in",
                         "amount": eco, "currency": "USD", "channel": "ecocash", "counterparty": "Customers",
                         "source": "wallet_alert", "verification": "VERIFIED", "note": "sample history", "scope": "business"})
            ledger.post({"date": d.isoformat(), "created_at": d.isoformat() + "T18:05:00", "type": "sale",
                         "amount": cash, "currency": "USD", "channel": "cash", "item": "Cash sales",
                         "source": "voice", "verification": "SELF_REPORTED", "note": "sample history"})
        if d.weekday() == 1:                                    # restock every Tuesday
            amt = round(rnd.uniform(95, 135), 2)
            ledger.post({"date": d.isoformat(), "created_at": d.isoformat() + "T08:00:00", "type": "payment_out",
                         "amount": amt, "currency": "USD", "channel": "ecocash", "counterparty": "Mbare Wholesalers",
                         "fee": round(amt * 0.013, 2), "imtt": round(amt * 0.02, 2),
                         "source": "wallet_alert", "verification": "VERIFIED", "note": "sample history", "scope": "business"})
        if d.day == 1:
            ledger.post({"date": d.isoformat(), "created_at": d.isoformat() + "T09:00:00", "type": "expense",
                         "amount": 80.0, "currency": "USD", "channel": "cash", "item": "Stall rent",
                         "source": "typed", "verification": "SELF_REPORTED", "note": "sample history"})
        d += timedelta(days=1)
    db.run("INSERT OR REPLACE INTO suppliers(name,number_masked) VALUES(?,?)", ("Mbare Wholesalers", "077*****10"))
    # today's first two genuine alerts start the balance chain (58 -> 66)
    ledger.process_alert(sample("alerts", "a1"))
    ledger.process_alert(sample("alerts", "a2"))
    db.run("DELETE FROM traces")
    return {"ok": True}


if __name__ == "__main__":
    print(run())
