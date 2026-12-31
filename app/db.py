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
        if version > 1:
            raise ValueError("La base de datos requiere una versión más reciente")
        connection.executescript(SCHEMA)


def event(connection, action, reference):
    connection.execute("INSERT INTO events(date, action, reference) VALUES (?, ?, ?)",
                       (timestamp(), action, reference))


def trades(connection):
    return [dict(row) for row in connection.execute("SELECT * FROM trades ORDER BY date, sequence")]


def studies(connection):
    records = []
    for row in connection.execute("""
        SELECT s.*, a.reviewer, a.date AS approved_at, a.comment AS approval_comment
        FROM studies s LEFT JOIN approvals a ON a.study_id = s.id
        ORDER BY s.created DESC, s.revision DESC
    """):
        record = dict(row)
        record["content"] = json.loads(record["content"])
        records.append(record)
    return records
