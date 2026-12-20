"""Versioned SQLite schema for the active paper series; never opens older ledgers."""

import sqlite3


SCHEMA_VERSION = 1

_ACCOUNT = """
CREATE TABLE IF NOT EXISTS account (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    equity REAL NOT NULL,
    day TEXT NOT NULL,
    day_start REAL NOT NULL,
    strategy TEXT
)
"""

_TRADES = """
CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    side TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT NOT NULL,
    entry REAL NOT NULL,
    stop REAL NOT NULL,
    target REAL NOT NULL,
    qty REAL NOT NULL,
    notional REAL NOT NULL,
    leverage REAL NOT NULL,
    opened_at TEXT NOT NULL,
    entry_time INTEGER NOT NULL,
    closed_at TEXT,
    exit_price REAL,
    pnl REAL,
    signal_id TEXT,
    entry_fee REAL,
    symbol TEXT NOT NULL DEFAULT 'BTCUSDT'
)
"""

_ACCOUNT_REQUIRED = {"id", "equity", "day", "day_start"}
_TRADE_REQUIRED = {
    "id", "side", "status", "reason", "entry", "stop", "target", "qty", "notional",
    "leverage", "opened_at", "entry_time", "closed_at", "exit_price", "pnl",
}


def _version(connection: sqlite3.Connection) -> int:
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version not in (0, SCHEMA_VERSION):
        raise RuntimeError(f"Unsupported paper database schema version: {version}")
    return version


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    # The table name here is a fixed internal identifier.
    return {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}


def _has_signal_index(connection: sqlite3.Connection) -> bool:
    for _, name, unique, _, partial in connection.execute("PRAGMA index_list(trades)"):
        if unique and not partial:
            columns = connection.execute("SELECT name FROM pragma_index_info(?)", (name,))
            if [column[0] for column in columns] == ["signal_id"]:
                return True
    return False


def _migrate_0_to_1(connection: sqlite3.Connection, equity: float, day: str, strategy: str) -> None:
    # No executescript: it would implicitly commit the caller's transaction.
    connection.execute(_ACCOUNT)
    connection.execute(_TRADES)
    account = _columns(connection, "account")
    trades = _columns(connection, "trades")
    if not _ACCOUNT_REQUIRED <= account or not _TRADE_REQUIRED <= trades:
        raise RuntimeError("Unrecognized unversioned paper database; no migration applied")
    if "strategy" not in account:
        connection.execute("ALTER TABLE account ADD COLUMN strategy TEXT")
    if "symbol" not in trades:
        connection.execute("ALTER TABLE trades ADD COLUMN symbol TEXT NOT NULL DEFAULT 'BTCUSDT'")
    if "signal_id" not in trades:
        connection.execute("ALTER TABLE trades ADD COLUMN signal_id TEXT")
    if "entry_fee" not in trades:
        connection.execute("ALTER TABLE trades ADD COLUMN entry_fee REAL")
    if not _has_signal_index(connection):
        # Existing duplicate non-null IDs are an error. Do not discard history.
        connection.execute("CREATE UNIQUE INDEX paper_signal_id ON trades(signal_id)")
    connection.execute(
        """INSERT INTO account (id, equity, day, day_start, strategy) VALUES (1, ?, ?, ?, ?)
           ON CONFLICT(id) DO NOTHING""",
        (equity, day, equity, strategy),
    )


def ensure_schema(
    connection: sqlite3.Connection, *, equity: float, day: str, strategy: str,
) -> None:
    """Initialize or upgrade only the already-selected active series database."""
    if _version(connection) == SCHEMA_VERSION:
        return
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        # Concurrent startup may have migrated while this connection waited.
        if _version(connection) == 0:
            _migrate_0_to_1(connection, equity, day, strategy)
            connection.execute("PRAGMA user_version = 1")

