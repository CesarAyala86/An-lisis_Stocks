"""Persistencia SQLite y registro de eventos de la aplicación."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS trades (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE, date TEXT NOT NULL, ticker TEXT NOT NULL,
    type TEXT NOT NULL, amount TEXT NOT NULL, price TEXT,
    close INTEGER NOT NULL DEFAULT 0, fee TEXT NOT NULL DEFAULT '0'
);
CREATE TABLE IF NOT EXISTS studies (
    id TEXT PRIMARY KEY, ticker TEXT NOT NULL, chapter TEXT NOT NULL,
    series TEXT NOT NULL, revision INTEGER NOT NULL, created TEXT NOT NULL, content TEXT NOT NULL,
    UNIQUE(ticker, chapter, series, revision)
);
CREATE TABLE IF NOT EXISTS approvals (
    study_id TEXT PRIMARY KEY REFERENCES studies(id),
    reviewer TEXT NOT NULL, date TEXT NOT NULL, comment TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL,
    action TEXT NOT NULL, reference TEXT NOT NULL
);
PRAGMA user_version = 1;
"""

MIGRATION_2 = """
CREATE TABLE IF NOT EXISTS methods (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, revision INTEGER NOT NULL,
    description TEXT NOT NULL, code_commit TEXT NOT NULL, created TEXT NOT NULL,
    UNIQUE(name, revision)
);
CREATE TABLE IF NOT EXISTS method_approvals (
    method_id TEXT PRIMARY KEY REFERENCES methods(id),
    reviewer TEXT NOT NULL, date TEXT NOT NULL, comment TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS quotes (
    id TEXT PRIMARY KEY, ticker TEXT NOT NULL, date TEXT NOT NULL, price TEXT NOT NULL,
    source TEXT NOT NULL, verified INTEGER NOT NULL, study_id TEXT REFERENCES studies(id)
);
CREATE TABLE IF NOT EXISTS voids (
    trade_id TEXT PRIMARY KEY REFERENCES trades(id), date TEXT NOT NULL, reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS requests (
    id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, response TEXT NOT NULL
);
PRAGMA user_version = 2;
"""


def timestamp():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connect(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize(path):
    with connect(path) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version > 5:
            raise ValueError("La base de datos requiere una versión más reciente")
        if version == 0:
            connection.executescript(SCHEMA)
            version = 1
        if version == 1:
            connection.executescript(MIGRATION_2)
            version = 2
        if version == 2:
            with connection:
                connection.execute("ALTER TABLE trades ADD COLUMN quantity TEXT")
                connection.execute("PRAGMA user_version = 3")
            version = 3
        if version == 3:
            with connection:
                connection.execute("""CREATE TABLE IF NOT EXISTS online_quotes (
                    ticker TEXT PRIMARY KEY, price TEXT NOT NULL, market_date TEXT NOT NULL,
                    fetched_at TEXT NOT NULL, source TEXT NOT NULL)""")
                connection.execute("PRAGMA user_version = 4")
            version = 4
        if version == 4:
            with connection:
                connection.execute("ALTER TABLE trades ADD COLUMN dividend_funding TEXT")
                connection.execute("PRAGMA user_version = 5")


def event(connection, action, reference):
    connection.execute("INSERT INTO events(date, action, reference) VALUES (?, ?, ?)",
                       (timestamp(), action, reference))


def trades(connection):
    return [dict(row) for row in connection.execute("""
        SELECT t.* FROM trades t LEFT JOIN voids v ON v.trade_id = t.id
        WHERE v.trade_id IS NULL ORDER BY t.date, t.sequence
    """)]


def trade_history(connection):
    return [dict(row) for row in connection.execute("""
        SELECT t.*, v.reason AS void_reason, v.date AS void_date
        FROM trades t LEFT JOIN voids v ON v.trade_id = t.id ORDER BY t.date, t.sequence
    """)]


def methods(connection):
    return [dict(row) for row in connection.execute("""
        SELECT m.*, a.reviewer, a.date AS approved_at, a.comment AS approval_comment
        FROM methods m LEFT JOIN method_approvals a ON a.method_id = m.id
        ORDER BY m.name, m.revision DESC
    """)]


def studies(connection):
    records = []
    for row in connection.execute("""
        SELECT s.*, a.reviewer, a.date AS approved_at, a.comment AS approval_comment
        FROM studies s LEFT JOIN approvals a ON a.study_id = s.id
        ORDER BY s.created DESC, s.revision DESC
    """):
        record = dict(row)
        record["content"] = json.loads(record["content"])
        record["legacy_approval"] = bool(record["reviewer"] and not record["content"].get("method_id"))
        records.append(record)
    return records


def online_quotes(connection):
    return [dict(row) for row in connection.execute("SELECT * FROM online_quotes ORDER BY ticker")]
