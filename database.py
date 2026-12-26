"""
SQLite-backed storage for the `support_tickets` table.

Keeps the original module API (`create_ticket`, `get_ticket`,
`update_ticket_status`, `list_tickets`, `seed_demo_data`, `reset_db`)
while persisting records across restarts.
"""

import random
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from config import TICKET_NUMBER_DIGITS, TICKET_STATUSES

DB_PATH = Path("data/support_tickets.db")
_lock = threading.RLock()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS support_tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket_number TEXT NOT NULL UNIQUE,
            customer_name TEXT NOT NULL,
            original_message TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_support_tickets_number ON support_tickets(ticket_number)"
    )
    return conn


def _generate_ticket_number(conn: sqlite3.Connection) -> str:
    low = 10 ** (TICKET_NUMBER_DIGITS - 1)
    high = (10 ** TICKET_NUMBER_DIGITS) - 1
    while True:
        candidate = str(random.randint(low, high))
        row = conn.execute(
            "SELECT 1 FROM support_tickets WHERE ticket_number = ?",
            (candidate,),
        ).fetchone()
        if row is None:
            return candidate


def create_ticket(customer_message: str, customer_name: Optional[str] = None) -> dict:
    with _lock, _connect() as conn:
        now = _utc_now()
        name = customer_name or "Unknown"
        for _ in range(10):
            ticket_number = _generate_ticket_number(conn)
            try:
                conn.execute(
                    """
                    INSERT INTO support_tickets
                        (ticket_number, customer_name, original_message, status, created_at, updated_at)
                    VALUES (?, ?, ?, 'Open', ?, ?)
                    """,
                    (ticket_number, name, customer_message, now, now),
                )
                conn.commit()
                break
            except sqlite3.IntegrityError:
                continue
        else:
            raise RuntimeError("Could not allocate a unique ticket number.")
        return get_ticket(ticket_number)


def get_ticket(ticket_number: str) -> Optional[dict]:
    cleaned = (ticket_number or "").strip()
    if not cleaned:
        return None
    with _lock, _connect() as conn:
        row = conn.execute(
            """
            SELECT ticket_number, customer_name, original_message, status, created_at, updated_at
            FROM support_tickets
            WHERE ticket_number = ?
            """,
            (cleaned,),
        ).fetchone()
        return dict(row) if row else None


def update_ticket_status(ticket_number: str, status: str) -> Optional[dict]:
    if status not in TICKET_STATUSES:
        raise ValueError(f"Invalid status '{status}'. Must be one of {TICKET_STATUSES}")
    cleaned = (ticket_number or "").strip()
    with _lock, _connect() as conn:
        now = _utc_now()
        cur = conn.execute(
            """
            UPDATE support_tickets
            SET status = ?, updated_at = ?
            WHERE ticket_number = ?
            """,
            (status, now, cleaned),
        )
        conn.commit()
        if cur.rowcount == 0:
            return None
        return get_ticket(cleaned)


def list_tickets() -> list[dict]:
    with _lock, _connect() as conn:
        rows = conn.execute(
            """
            SELECT ticket_number, customer_name, original_message, status, created_at, updated_at
            FROM support_tickets
            ORDER BY created_at DESC, id DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]


def seed_demo_data() -> None:
    if list_tickets():
        return
    demo = [
        ("Debit card replacement delayed", "Resolved"),
        ("Unable to reset net banking password", "In Progress"),
        ("Duplicate charge on statement", "Open"),
    ]
    for msg, status in demo:
        rec = create_ticket(msg, customer_name="Demo Customer")
        update_ticket_status(rec["ticket_number"], status)


def reset_db() -> None:
    with _lock, _connect() as conn:
        conn.execute("DELETE FROM support_tickets")
        conn.commit()