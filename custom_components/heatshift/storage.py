"""Private rolling journal. All disk operations run on HA executor threads."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import astuple
from pathlib import Path

from .thermal import Sample


class Journal:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            yield db

    def init(self, sources):
        with self.connect() as db:
            db.executescript("""
              CREATE TABLE IF NOT EXISTS samples(ts INTEGER PRIMARY KEY,probe REAL,target REAL,
                outside REAL,air REAL,demand REAL,watts REAL,price REAL,home INTEGER,load REAL,sun REAL);
              CREATE TABLE IF NOT EXISTS comparisons(ts INTEGER PRIMARY KEY,detail TEXT);
              CREATE TABLE IF NOT EXISTS paused(ts INTEGER PRIMARY KEY);
              CREATE TABLE IF NOT EXISTS record(name TEXT PRIMARY KEY, value TEXT);
              CREATE TABLE IF NOT EXISTS decisions(ts INTEGER PRIMARY KEY,detail TEXT);
              CREATE TABLE IF NOT EXISTS forecasts(ts INTEGER PRIMARY KEY,detail TEXT);
            """)
            old = db.execute("SELECT value FROM record WHERE name='sources'").fetchone()
            encoded = json.dumps(sources, sort_keys=True)
            previous = json.loads(old[0]) if old else {}

            # Past quotes retain the fee at collection. Ratings can be corrected
            # without changing the identity of the observed circuit.
            def identity(data):
                return {k: v for k, v in data.items() if k not in ("fee", "rated_w")}

            if old and identity(previous) != identity(sources):
                # Keep the older observations for export, exclude from new fits.
                db.execute(
                    "INSERT OR REPLACE INTO record SELECT 'since',coalesce(max(ts),0) FROM samples"
                )
            db.execute("INSERT OR REPLACE INTO record VALUES ('sources',?)", (encoded,))
            return {k: json.loads(v) for k, v in db.execute("SELECT name,value FROM record")}

    def save(self, key, value):
        with self.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO record VALUES (?,?)",
                (key, json.dumps(value, allow_nan=False)),
            )

    def append(self, points, now, decision=None, forecast=None):
        with self.connect() as db:
            db.executemany(
                "INSERT OR REPLACE INTO samples VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (astuple(p) for p in points),
            )
            if decision is not None:
                db.execute(
                    "INSERT OR REPLACE INTO decisions VALUES (?,?)",
                    (now, json.dumps(decision, allow_nan=False)),
                )
            if forecast is not None:
                db.execute(
                    "INSERT OR REPLACE INTO forecasts VALUES (?,?)",
                    (now, json.dumps(forecast, allow_nan=False)),
                )
            if (
                db.execute(
                    "SELECT 1 FROM record WHERE name='prune' AND CAST(value AS INTEGER)>?",
                    (now - 86400,),
                ).fetchone()
                is None
            ):
                for table in ("samples", "decisions", "forecasts", "paused", "comparisons"):
                    db.execute(f"DELETE FROM {table} WHERE ts<?", (now - 400 * 86400,))
                db.execute("INSERT OR REPLACE INTO record VALUES('prune',?)", (str(now),))

    def mark_paused(self, start, end):
        with self.connect() as db:
            db.executemany(
                "INSERT OR IGNORE INTO paused VALUES (?)", [(t,) for t in range(start, end, 300)]
            )

    def pause_times(self, now, days=30):
        with self.connect() as db:
            return {
                t
                for (t,) in db.execute(
                    "SELECT ts FROM paused WHERE ts BETWEEN ? AND ?", (now - days * 86400, now)
                )
            }

    def samples(self, now, days=30):
        with self.connect() as db:
            since = db.execute("SELECT value FROM record WHERE name='since'").fetchone()
            start = max(int(since[0]) + 1 if since else 0, now - days * 86400)
            return [
                Sample(*v)
                for v in db.execute(
                    "SELECT * FROM samples WHERE ts BETWEEN ? AND ? ORDER BY ts", (start, now)
                )
            ]

    def remove(self):
        self.path.unlink(missing_ok=True)
