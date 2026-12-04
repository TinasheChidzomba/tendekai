"""Credit Passport: a consent-based cash-flow summary. The trader decides who sees it
and for how long, and can revoke it at any time. No score, no protected attributes."""
import json
import secrets
from datetime import datetime, timedelta

from . import caimex, db, ledger, tenant
from .config import ai_enabled
from .prompts import P8_PASSPORT


def narrative(f: dict) -> str:
    if not f.get("months_active"):
        return "No records yet."
    if ai_enabled():
        try:
            r = caimex.chat_json("C8 Passport", "P8", "chat", P8_PASSPORT, "passport_features: " + json.dumps(f), max_tokens=300)
            if r.get("summary"):
                return r["summary"]
        except Exception:
            pass
    return (f"Records cover {f['period']} ({f['months_active']} months with sales). Average monthly sales: "
            f"{f['currency']} {f['avg_monthly_sales']:,.2f}; the lowest month was {f['lowest_month_ratio']:.0%} of the average. "
            f"Supplier payments were recorded in {f['supplier_payment_months']} months. "
            f"{f['verified_share']:.0%} of recorded sales are verified against wallet alerts; "
            f"{f['self_reported_share']:.0%} are self-reported.")


def build() -> dict:
    f = ledger.passport_features()
    b = tenant.business()
    return {"features": f, "summary": narrative(f), "generated_at": db.now(),
            "business": {"name": b.get("name"), "type": b.get("btype"), "town": b.get("town")},
            "notice": "Shared with the trader's consent. Not a credit score. The lender makes the decision. "
                      "Only business transactions are included; personal ones are left out."}


def create_consent(lender: str, days: int) -> dict:
    token = tenant.token_prefix() + secrets.token_urlsafe(12)
    now = datetime.now()
    cid = db.run("INSERT INTO consents(token,lender,created_at,expires_at) VALUES(?,?,?,?)",
                 (token, lender.strip()[:60] or "Lender", now.isoformat(timespec="seconds"),
                  (now + timedelta(days=max(1, min(int(days), 90)))).isoformat(timespec="seconds")))
    return db.one("SELECT * FROM consents WHERE id=?", (cid,))


def list_consents() -> list:
    rows = db.q("SELECT * FROM consents ORDER BY id DESC")
    for r in rows:
        r["views"] = db.q("SELECT at FROM consent_views WHERE consent_id=? ORDER BY id DESC", (r["id"],))
        r["active"] = r["revoked_at"] is None and r["expires_at"] > db.now()
    return rows


def revoke(cid: int):
    db.run("UPDATE consents SET revoked_at=? WHERE id=? AND revoked_at IS NULL", (db.now(), cid))


def lender_view(token: str):
    c = db.one("SELECT * FROM consents WHERE token=?", (token,))
    if not c:
        return None, "This link is not valid."
    if c["revoked_at"]:
        return None, "The trader has revoked access to this passport."
    if c["expires_at"] <= db.now():
        return None, "This passport link has expired."
    db.run("INSERT INTO consent_views(consent_id,at) VALUES(?,?)", (c["id"], db.now()))
    p = build()
    p["lender"] = c["lender"]
    p["expires_at"] = c["expires_at"]
    return p, None
