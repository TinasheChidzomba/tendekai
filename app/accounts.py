"""Accounts: owners, their businesses, sessions and settings. Kept in data/accounts.db,
separate from each business's books. Passwords are hashed (PBKDF2-SHA256, salted);
session tokens are stored only as hashes. Only the last digits of money accounts are kept."""
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from .config import DB_PATH

ACCOUNTS_DB = DB_PATH.parent / "accounts.db"
BIZ_DIR = DB_PATH.parent / "biz"
SESSION_DAYS = 30
PBKDF2_ROUNDS = 200_000

RAILS = {"ecocash": "EcoCash", "onemoney": "OneMoney", "innbucks": "InnBucks", "omari": "O'mari",
         "telecash": "Telecash", "mukuru": "Mukuru", "bank": "Bank", "cash": "Cash"}
BTYPES = ("tuckshop", "market stall", "salon", "hardware", "cross-border", "food", "clothing", "services", "other")

DEMO = {
    "id": 0, "demo": True, "name": "Mai Rudo’s Tuckshop", "btype": "tuckshop", "town": "Mbare, Harare",
    "currency": "USD", "lang": "en",
    "settings": {
        "accounts": [{"rail": "ecocash", "label": "EcoCash wallet", "ref": "…755"},
                     {"rail": "bank", "label": "CBZ Bank", "ref": "…4417"}],
        "incoming_default": "business",
    },
}

_lock = threading.RLock()
_conn = None
_failures: dict = {}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  phone TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  pw_hash TEXT NOT NULL,
  salt TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS businesses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_id INTEGER NOT NULL,
  name TEXT NOT NULL,
  btype TEXT, town TEXT,
  currency TEXT DEFAULT 'USD',
  lang TEXT DEFAULT 'en',
  settings TEXT DEFAULT '{}',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  biz_id INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fake_refs (
  ref_hash TEXT PRIMARY KEY,
  first_seen TEXT NOT NULL,
  reports INTEGER NOT NULL DEFAULT 1
);
"""


class AuthError(Exception):
    pass


def _db() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            ACCOUNTS_DB.parent.mkdir(parents=True, exist_ok=True)
            _conn = sqlite3.connect(str(ACCOUNTS_DB), check_same_thread=False)
            _conn.row_factory = sqlite3.Row
            _conn.executescript(SCHEMA)
            _conn.commit()
        return _conn


def _q(sql, args=()):
    with _lock:
        return [dict(r) for r in _db().execute(sql, args).fetchall()]


def _one(sql, args=()):
    rows = _q(sql, args)
    return rows[0] if rows else None


def _run(sql, args=()):
    with _lock:
        c = _db()
        cur = c.execute(sql, args)
        c.commit()
        return cur.lastrowid


def _now():
    return datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------- helpers
def normalise_phone(phone: str) -> str:
    d = re.sub(r"\D", "", phone or "")
    if d.startswith("00"):
        d = d[2:]
    if d.startswith("0") and len(d) == 10:          # 077xxxxxxx -> 26377xxxxxxx
        d = "263" + d[1:]
    if len(d) == 9 and d.startswith("7"):
        d = "263" + d
    if not (10 <= len(d) <= 15):
        raise AuthError("Enter a valid phone number, for example 0771 234 567.")
    return "+" + d


def mask_phone(phone: str) -> str:
    return phone[:5] + "*****" + phone[-2:] if phone and len(phone) > 8 else "***"


def mask_ref(ref: str) -> str:
    """Keep only the last digits of an account or wallet number."""
    digits = re.sub(r"\D", "", ref or "")
    if len(digits) >= 3:
        return "…" + digits[-4:] if len(digits) >= 4 else "…" + digits
    return (ref or "").strip()[:20]


def _hash_pw(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ROUNDS).hex()


def _clean(s, n=60):
    return " ".join(str(s or "").split())[:n]


def clean_settings(s: dict) -> dict:
    s = s or {}
    accounts = []
    for a in (s.get("accounts") or [])[:8]:
        rail = a.get("rail") if a.get("rail") in RAILS else "bank"
        accounts.append({"rail": rail, "label": _clean(a.get("label") or RAILS[rail], 40), "ref": mask_ref(a.get("ref", ""))})
    return {"accounts": accounts,
            "incoming_default": "ask" if s.get("incoming_default") == "ask" else "business"}


def tenant_path(biz_id: int) -> Path:
    return DB_PATH if not biz_id else BIZ_DIR / f"b{int(biz_id)}.db"


def _biz_out(b: dict) -> dict:
    out = {k: b[k] for k in ("id", "name", "btype", "town", "currency", "lang")}
    out["settings"] = clean_settings(json.loads(b.get("settings") or "{}"))
    out["demo"] = False
    return out


# ---------------------------------------------------------------- sign up, log in, sessions
def _throttle(key: str):
    now = time.time()
    recent = [t for t in _failures.get(key, []) if now - t < 600]
    _failures[key] = recent
    if len(recent) >= 5:
        raise AuthError("Too many tries. Wait 10 minutes and try again.")


def _new_session(user_id: int, biz_id: int) -> str:
    token = secrets.token_urlsafe(32)
    exp = (datetime.now() + timedelta(days=SESSION_DAYS)).isoformat(timespec="seconds")
    _run("INSERT INTO sessions(token_hash,user_id,biz_id,created_at,expires_at) VALUES(?,?,?,?,?)",
         (hashlib.sha256(token.encode()).hexdigest(), user_id, biz_id, _now(), exp))
    return token


def signup(name: str, phone: str, password: str, business: dict) -> tuple:
    name = _clean(name, 60)
    phone = normalise_phone(phone)
    if len(name) < 2:
        raise AuthError("Enter your name.")
    if len(password or "") < 8:
        raise AuthError("Use a password of at least 8 characters. Never use your EcoCash PIN.")
    if re.fullmatch(r"\d{4,5}", password or ""):
        raise AuthError("That looks like a PIN. Use a longer password, not your EcoCash PIN.")
    bname = _clean(business.get("name"), 60)
    if len(bname) < 2:
        raise AuthError("Enter your business name.")
    if _one("SELECT id FROM users WHERE phone=?", (phone,)):
        raise AuthError("This phone number already has an account. Log in instead.")
    salt = secrets.token_hex(16)
    uid = _run("INSERT INTO users(phone,name,pw_hash,salt,created_at) VALUES(?,?,?,?,?)",
               (phone, name, _hash_pw(password, salt), salt, _now()))
    btype = business.get("btype") if business.get("btype") in BTYPES else "other"
    bid = _run("INSERT INTO businesses(owner_id,name,btype,town,currency,lang,settings,created_at) VALUES(?,?,?,?,?,?,?,?)",
               (uid, bname, btype, _clean(business.get("town"), 60), "USD",
                business.get("lang") if business.get("lang") in ("en", "sn", "nd") else "en",
                json.dumps(clean_settings({"incoming_default": "ask"})), _now()))
    return _new_session(uid, bid), session_info(uid, bid)


def login(phone: str, password: str) -> tuple:
    phone = normalise_phone(phone)
    _throttle(phone)
    u = _one("SELECT * FROM users WHERE phone=?", (phone,))
    if not u or not hmac.compare_digest(u["pw_hash"], _hash_pw(password or "", u["salt"])):
        _failures.setdefault(phone, []).append(time.time())
        raise AuthError("Phone number or password is not right.")
    _failures.pop(phone, None)
    b = _one("SELECT * FROM businesses WHERE owner_id=? ORDER BY id LIMIT 1", (u["id"],))
    return _new_session(u["id"], b["id"]), session_info(u["id"], b["id"])


def logout(token: str):
    if token:
        _run("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))


def session_info(user_id: int, biz_id: int) -> dict:
    u = _one("SELECT id,name,phone FROM users WHERE id=?", (user_id,))
    b = _one("SELECT * FROM businesses WHERE id=? AND owner_id=?", (biz_id, user_id))
    if not u or not b:
        return None
    return {"user": {"id": u["id"], "name": u["name"], "phone": mask_phone(u["phone"])}, "business": _biz_out(b)}


def from_token(token: str):
    if not token:
        return None
    s = _one("SELECT * FROM sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))
    if not s or s["expires_at"] <= _now():
        return None
    return session_info(s["user_id"], s["biz_id"])


def update_business(biz_id: int, owner_id: int, data: dict) -> dict:
    b = _one("SELECT * FROM businesses WHERE id=? AND owner_id=?", (biz_id, owner_id))
    if not b:
        raise AuthError("Business not found.")
    name = _clean(data.get("name") or b["name"], 60)
    btype = data.get("btype") if data.get("btype") in BTYPES else b["btype"]
    town = _clean(data.get("town") if data.get("town") is not None else b["town"], 60)
    currency = data.get("currency") if data.get("currency") in ("USD", "ZWG") else b["currency"]
    lang = data.get("lang") if data.get("lang") in ("en", "sn", "nd") else b["lang"]
    settings = clean_settings(data.get("settings") if data.get("settings") is not None else json.loads(b["settings"] or "{}"))
    _run("UPDATE businesses SET name=?,btype=?,town=?,currency=?,lang=?,settings=? WHERE id=?",
         (name, btype, town, currency, lang, json.dumps(settings), biz_id))
    return _biz_out(_one("SELECT * FROM businesses WHERE id=?", (biz_id,)))


# ---------------------------------------------------------------- shared fake-alert register
def _ref_hash(ref: str, amount=None, balance=None) -> str:
    key = f"tendekai-fake:{(ref or '').upper().strip()}:{float(amount or 0):.2f}:{float(balance or 0):.2f}"
    return hashlib.sha256(key.encode()).hexdigest()


def report_fake(ref: str, amount=None, balance=None):
    """Only messages PROVEN fake are reported, as a one-way hash of code + amount + balance:
    no names, no phone numbers. Scammers sometimes copy a real code, so a match is treated
    as a warning elsewhere, never as proof on its own."""
    if not ref:
        return
    h = _ref_hash(ref, amount, balance)
    if _one("SELECT ref_hash FROM fake_refs WHERE ref_hash=?", (h,)):
        _run("UPDATE fake_refs SET reports=reports+1 WHERE ref_hash=?", (h,))
    else:
        _run("INSERT INTO fake_refs(ref_hash,first_seen,reports) VALUES(?,?,1)", (h, _now()))


def is_known_fake(ref: str, amount=None, balance=None) -> bool:
    return bool(ref) and bool(_one("SELECT ref_hash FROM fake_refs WHERE ref_hash=?", (_ref_hash(ref, amount, balance),)))
