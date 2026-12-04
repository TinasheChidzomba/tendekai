"""SQLite storage: one small file in the data folder. No server to install."""
import sqlite3
import threading
from datetime import datetime

from .config import DB_PATH

_lock = threading.RLock()
_conn = None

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
  channel TEXT,                    -- ecocash, cash, bank, ...
  reference TEXT,
  stated_balance REAL,
  fee REAL DEFAULT 0,
  imtt REAL DEFAULT 0,
  source TEXT,                     -- wallet_alert, voice, typed, document
  verification TEXT NOT NULL,      -- VERIFIED, DOCUMENT, SELF_REPORTED
  note TEXT,
  dedupe_key TEXT UNIQUE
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
  status TEXT NOT NULL,            -- UNMATCHED, NEVER_ARRIVED, CONFIRMED
  reason TEXT
);
CREATE TABLE IF NOT EXISTS wallet (
  currency TEXT PRIMARY KEY,
  balance REAL NOT NULL,
  updated_at TEXT NOT NULL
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


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def conn() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            _conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
            _conn.row_factory = sqlite3.Row
            _conn.executescript(SCHEMA)
            _conn.commit()
        return _conn


def q(sql: str, args=()) -> list:
    with _lock:
        cur = conn().execute(sql, args)
        rows = [dict(r) for r in cur.fetchall()]
        return rows


def one(sql: str, args=()):
    rows = q(sql, args)
    return rows[0] if rows else None


def run(sql: str, args=()) -> int:
    with _lock:
        cur = conn().execute(sql, args)
        conn().commit()
        return cur.lastrowid


def reset() -> None:
    with _lock:
        c = conn()
        for table in ("entries", "lines", "claims", "wallet", "consents", "consent_views", "suppliers", "traces"):
            c.execute(f"DELETE FROM {table}")
        c.execute("DELETE FROM sqlite_sequence")
        c.commit()
