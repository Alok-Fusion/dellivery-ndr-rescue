"""SQLite store: conversations, messages, per-shipment timeline, write outbox, opt-outs, LLM usage."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from typing import Any

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
  id TEXT PRIMARY KEY, awb TEXT, ndr_id TEXT, tms_key TEXT, brand TEXT, reason_code TEXT,
  language TEXT, city TEXT, customer_name TEXT, phone_hash TEXT, phone_masked TEXT,
  ndr_json TEXT, state TEXT, status TEXT, outcome TEXT, outcome_json TEXT, pending_json TEXT,
  close_reason TEXT, source TEXT, created_at TEXT, first_contact_at TEXT, last_agent_at TEXT,
  last_customer_at TEXT, reminder_sent INTEGER DEFAULT 0, resolved_at TEXT, takeover_by TEXT
);
CREATE INDEX IF NOT EXISTS conv_awb ON conversations(awb);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT, conv_id TEXT, sender TEXT, text TEXT, at TEXT
);
CREATE INDEX IF NOT EXISTS msg_conv ON messages(conv_id);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, awb TEXT, conv_id TEXT, type TEXT, detail TEXT, at TEXT
);
CREATE INDEX IF NOT EXISTS ev_awb ON events(awb);
CREATE TABLE IF NOT EXISTS outbox (
  idem_key TEXT PRIMARY KEY, awb TEXT, conv_id TEXT, action TEXT, payload TEXT, status TEXT,
  attempts INTEGER DEFAULT 0, response TEXT, error TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS optouts (phone_hash TEXT PRIMARY KEY, awb TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS llm_usage (
  id INTEGER PRIMARY KEY AUTOINCREMENT, conv_id TEXT, tokens_in INTEGER, tokens_out INTEGER, cost_inr REAL, at TEXT
);
"""

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None


def connect(path: str | None = None) -> sqlite3.Connection:
    global _conn
    path = path or config.DB_PATH
    if path != ":memory:":
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    _conn = sqlite3.connect(path, check_same_thread=False)
    _conn.row_factory = sqlite3.Row
    _conn.executescript(SCHEMA)
    return _conn


def conn() -> sqlite3.Connection:
    return _conn or connect()


def now() -> str:
    return config.now_ist().isoformat(timespec="seconds")


def q(sql: str, args: tuple = ()) -> list[dict]:
    with _lock:
        return [dict(r) for r in conn().execute(sql, args).fetchall()]


def x(sql: str, args: tuple = ()) -> None:
    with _lock:
        conn().execute(sql, args)
        conn().commit()


# ---- conversations ----------------------------------------------------------
def create_conversation(**f: Any) -> dict:
    f.setdefault("id", "c_" + uuid.uuid4().hex[:12])
    f.setdefault("created_at", now())
    cols = ",".join(f)
    x(f"INSERT INTO conversations ({cols}) VALUES ({','.join('?' * len(f))})", tuple(f.values()))
    return get_conversation(f["id"])


def get_conversation(cid: str) -> dict | None:
    rows = q("SELECT * FROM conversations WHERE id=?", (cid,))
    return rows[0] if rows else None


def update_conversation(cid: str, **f: Any) -> None:
    if f:
        x(f"UPDATE conversations SET {','.join(k + '=?' for k in f)} WHERE id=?", (*f.values(), cid))


def find_open_by_ndr(ndr_id: str) -> dict | None:
    rows = q("SELECT * FROM conversations WHERE ndr_id=? ORDER BY created_at DESC LIMIT 1", (ndr_id,))
    return rows[0] if rows else None


# ---- messages & timeline -----------------------------------------------------
def add_message(cid: str, sender: str, text: str) -> None:
    x("INSERT INTO messages (conv_id, sender, text, at) VALUES (?,?,?,?)", (cid, sender, text, now()))


def messages(cid: str) -> list[dict]:
    return q("SELECT sender, text, at FROM messages WHERE conv_id=? ORDER BY id", (cid,))


def add_event(awb: str, cid: str | None, type_: str, detail: Any = "") -> None:
    if not isinstance(detail, str):
        detail = json.dumps(detail, ensure_ascii=False)
    x("INSERT INTO events (awb, conv_id, type, detail, at) VALUES (?,?,?,?,?)", (awb, cid, type_, detail, now()))


def timeline(awb: str) -> list[dict]:
    return q("SELECT type, detail, at, conv_id FROM events WHERE awb=? ORDER BY id", (awb,))


# ---- outbox (idempotent writes) ---------------------------------------------
def outbox_get(key: str) -> dict | None:
    rows = q("SELECT * FROM outbox WHERE idem_key=?", (key,))
    return rows[0] if rows else None


def outbox_latest(cid: str, action: str) -> dict | None:
    rows = q("SELECT *, (SELECT COUNT(*) FROM outbox WHERE conv_id=? AND action=?) AS n FROM outbox "
             "WHERE conv_id=? AND action=? ORDER BY rowid DESC LIMIT 1", (cid, action, cid, action))
    return rows[0] if rows else None


def outbox_put(key: str, **f: Any) -> None:
    f["updated_at"] = now()
    if outbox_get(key):
        x(f"UPDATE outbox SET {','.join(k + '=?' for k in f)} WHERE idem_key=?", (*f.values(), key))
    else:
        f["idem_key"] = key
        x(f"INSERT INTO outbox ({','.join(f)}) VALUES ({','.join('?' * len(f))})", tuple(f.values()))


# ---- opt-outs & usage ---------------------------------------------------------
def is_opted_out(phone_hash: str) -> bool:
    return bool(phone_hash) and bool(q("SELECT 1 FROM optouts WHERE phone_hash=?", (phone_hash,)))


def add_optout(phone_hash: str, awb: str) -> None:
    if not phone_hash:
        return
    x("INSERT OR IGNORE INTO optouts (phone_hash, awb, at) VALUES (?,?,?)", (phone_hash, awb, now()))


def add_llm_usage(cid: str, tin: int, tout: int, cost: float) -> None:
    x("INSERT INTO llm_usage (conv_id, tokens_in, tokens_out, cost_inr, at) VALUES (?,?,?,?,?)",
      (cid, tin, tout, cost, now()))
