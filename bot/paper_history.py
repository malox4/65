"""Read-only JSON export of any paper series, without starting the bot."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

SERIES = {
    "legacy": "paper.db",
    "confirmed-v2": "paper_confirmed_v2.db",
    "spot-1m": "paper_spot_1m_v1.db",
}
DATA = Path(__file__).resolve().parent.parent / "data"


def read_history(directory, series):
    path = Path(directory).resolve() / SERIES[series]
    if not path.is_file():
        return None
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        return {
            "series": series,
            "account": [dict(row) for row in conn.execute("SELECT * FROM account")],
            "trades": [dict(row) for row in conn.execute("SELECT * FROM trades ORDER BY id")],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", choices=SERIES, required=True)
    args = parser.parse_args()
    try:
        result = read_history(DATA, args.series)
    except sqlite3.Error as exc:
        parser.exit(1, f"Can't read paper history: {exc}\n")
    if result is None:
        parser.exit(1, "Paper database does not exist; no database was created.\n")
    print(json.dumps(result, ensure_ascii=True, allow_nan=False))


if __name__ == "__main__":
    main()
