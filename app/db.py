"""SQLite storage. Each business has its own small database file, so one trader's
records can never leak into another's. The demo shop uses data/tendekai.db.
Which file a request uses is decided per request (see tenant.py)."""
import sqlite3
import threading
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path

from .config import DB_PATH

_lock = threading.RLock()
_conns: dict = {}
_current: ContextVar = ContextVar("tendekai_db_path", default=None)

SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  date TEXT NOT NULL,
  type TEXT NOT NULL,              -- sale, purchase, expense, payment_in, payment_out, drawing
  amount REAL NOT NULL,
  currency TEXT NOT NULL DEFAULT 'USD',
  counterparty TEXT,
  item TEXT,
  channel TEXT,                    -- ecocash, cash, bank, onemoney, innbucks, ...
  reference TEXT,
  stated_balance REAL,
  fee REAL DEFAULT 0,
  imtt REAL DEFAULT 0,
  source TEXT,                     -- wallet_alert, voice, typed, document, statement, pop
  verification TEXT NOT NULL,      -- VERIFIED, DOCUMENT, SELF_REPORTED
  note TEXT,
  dedupe_key TEXT UNIQUE,
  scope TEXT DEFAULT 'business'    -- business, personal, review
);
CREATE TABLE IF NOT EXISTS lines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  entry_id INTEGER NOT NULL,
  account TEXT NOT NULL,
  debit REAL DEFAULT 0,
  credit REAL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS claims (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  amount REAL,
  currency TEXT,
  direction TEXT,
  counterparty TEXT,
  reference TEXT,
  stated_balance REAL,
  expected_balance REAL,
  status TEXT NOT NULL,            -- PENDING (old: UNMATCHED), CONFIRMED, NEVER_ARRIVED, FAKE
  reason TEXT,                     -- GAP, BREAKS_CHAIN, NO_BALANCE, POP, IMPOSSIBLE, REUSED, KNOWN_FAKE
  kind TEXT DEFAULT 'alert',       -- alert, pop
  rail TEXT DEFAULT 'ecocash',
  account TEXT,
  entry_id INTEGER
);
CREATE TABLE IF NOT EXISTS wallet (
  currency TEXT PRIMARY KEY,       -- 'USD' / 'ZWG' for EcoCash, 'bank:USD' etc. for other accounts
  balance REAL NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rules (
  counterparty_key TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS statements (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  imported_at TEXT NOT NULL,
  filename TEXT,
  rail TEXT,
  rows INTEGER, matched INTEGER, confirmed INTEGER, new_entries INTEGER, never_arrived INTEGER,
  period_from TEXT, period_to TEXT
);
CREATE TABLE IF NOT EXISTS consents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  token TEXT UNIQUE NOT NULL,
  lender TEXT NOT NULL,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS consent_views (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  consent_id INTEGER NOT NULL,
  at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS suppliers (
  name TEXT PRIMARY KEY,
  number_masked TEXT
);
CREATE TABLE IF NOT EXISTS traces (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL,
  step TEXT, prompt TEXT, tier TEXT, model TEXT,
  ms INTEGER, tokens INTEGER, ok INTEGER, detail TEXT
);
"""

# columns added after the first release: (table, column, definition)
MIGRATIONS = [
    ("entries", "scope", "TEXT DEFAULT 'business'"),
    ("claims", "kind", "TEXT DEFAULT 'alert'"),
    ("claims", "rail", "TEXT DEFAULT 'ecocash'"),
    ("claims", "account", "TEXT"),
    ("claims", "entry_id", "INTEGER"),
]

TABLES = ("entries", "lines", "claims", "wallet", "rules", "statements", "consents", "consent_views", "suppliers", "traces")


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def current_path() -> Path:
    return _current.get() or DB_PATH


def use(path) -> object:
    """Point this request (or block of code) at a business's database. Returns a token for reset_use()."""
    return _current.set(Path(path) if path else None)


def reset_use(token) -> None:
    _current.reset(token)


def _open(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(path), check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    for table, col, ddl in MIGRATIONS:
        have = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
        if col not in have:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
    c.execute("UPDATE claims SET status='PENDING' WHERE status='UNMATCHED'")
    c.commit()
    return c


def conn() -> sqlite3.Connection:
    path = current_path()
    key = str(path)
    with _lock:
        c = _conns.get(key)
        if c is None:
            c = _conns[key] = _open(path)
        return c


def q(sql: str, args=()) -> list:
    with _lock:
        cur = conn().execute(sql, args)
        return [dict(r) for r in cur.fetchall()]


def one(sql: str, args=()):
    rows = q(sql, args)
    return rows[0] if rows else None


def run(sql: str, args=()) -> int:
    with _lock:
        c = conn()
        cur = c.execute(sql, args)
        c.commit()
        return cur.lastrowid


def reset() -> None:
    with _lock:
        c = conn()
        for table in TABLES:
            c.execute(f"DELETE FROM {table}")
        c.execute("DELETE FROM sqlite_sequence")
        c.commit()
