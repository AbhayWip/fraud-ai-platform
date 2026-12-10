import sqlite3
from app.config import get_settings
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime, timedelta, timezone
from decimal import Decimal

def _db_path() -> Path:
    url = get_settings().database_url
    if not url.startswith("sqlite:///" ):
        raise RuntimeError("This reference implementation currently supports SQLite DATABASE_URL only")
    return Path(url.removeprefix("sqlite:///"))


DB_PATH = _db_path()


def _connect():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def connection():
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with connection() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS accounts (
            account_number TEXT PRIMARY KEY,
            customer_name TEXT NOT NULL,
            balance REAL NOT NULL,
            registered_country TEXT NOT NULL,
            account_type TEXT NOT NULL DEFAULT 'SAVINGS',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS transactions (
            transaction_id TEXT PRIMARY KEY,
            account_number TEXT NOT NULL,
            amount REAL NOT NULL,
            currency TEXT NOT NULL,
            transaction_type TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            beneficiary_id TEXT,
            country TEXT NOT NULL,
            channel TEXT NOT NULL,
            remarks TEXT,
            FOREIGN KEY(account_number) REFERENCES accounts(account_number)
        );
        CREATE INDEX IF NOT EXISTS idx_tx_account_time ON transactions(account_number, timestamp);
        CREATE INDEX IF NOT EXISTS idx_tx_beneficiary ON transactions(account_number, beneficiary_id);
        """)
        count = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
        if count == 0:
            now = datetime.now(timezone.utc)
            conn.execute("INSERT INTO accounts VALUES (?, ?, ?, ?, ?, ?)",
                         ("ACCT1001", "Demo Customer", 250000.0, "IN", "SAVINGS", now.isoformat()))
            # Seed legitimate history to make the velocity/amount rules demonstrable.
            for i in range(3):
                ts = now - timedelta(days=i + 1)
                conn.execute("""INSERT INTO transactions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (f"SEED-{i+1}", "ACCT1001", 2500.0 + i * 500, "INR", "DEBIT",
                     ts.isoformat(), "KNOWN-MERCHANT", "IN", "ONLINE", "routine payment"))


def get_account(account_number: str):
    with connection() as conn:
        row = conn.execute("SELECT * FROM accounts WHERE account_number=?", (account_number,)).fetchone()
        return dict(row) if row else None


def get_history(account_number: str):
    with connection() as conn:
        rows = conn.execute("""SELECT * FROM transactions WHERE account_number=?
            ORDER BY timestamp DESC LIMIT 100""", (account_number,)).fetchall()
        return [dict(r) for r in rows]


def count_recent(account_number: str, timestamp: datetime, window_minutes: int = 10) -> int:
    start = (timestamp - timedelta(minutes=window_minutes)).isoformat()
    end = timestamp.isoformat()
    with connection() as conn:
        return conn.execute("""SELECT COUNT(*) FROM transactions
            WHERE account_number=? AND timestamp>=? AND timestamp<=?""",
            (account_number, start, end)).fetchone()[0]



def count_near_threshold_cash(account_number: str, start: str, end: str,
                              lower_amount: float, upper_amount: float) -> int:
    with connection() as conn:
        return conn.execute("""SELECT COUNT(*) FROM transactions
            WHERE account_number=? AND timestamp>=? AND timestamp<=?
              AND (UPPER(channel)='CASH' OR LOWER(COALESCE(remarks,'')) LIKE '%cash%')
              AND amount>=? AND amount<?""",
            (account_number, start, end, lower_amount, upper_amount)).fetchone()[0]


def save_transaction(tx):
    with connection() as conn:
        conn.execute("""INSERT OR IGNORE INTO transactions
            (transaction_id, account_number, amount, currency, transaction_type, timestamp,
             beneficiary_id, country, channel, remarks)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (tx.transaction_id, tx.account_number, float(tx.amount), tx.currency,
             tx.transaction_type, tx.timestamp.isoformat(), tx.beneficiary_id,
             tx.country, tx.channel, tx.remarks))
