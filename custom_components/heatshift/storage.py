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

    def recent_source(self, thermostat, now):
        """One-time upgrade check. Do not initialize a missing or empty journal."""
        with self.connect() as db:
            row = db.execute("SELECT value FROM record WHERE name='sources'").fetchone()
            stamp = db.execute("SELECT max(ts) FROM samples").fetchone()[0]
            return (
                row is not None
                and json.loads(row[0]).get("thermostat") == thermostat
                and stamp is not None
                and 0 <= now - stamp <= 1800
            )

    def init(self, sources):
        with self.connect() as db:
            db.executescript("""
              CREATE TABLE IF NOT EXISTS samples(ts INTEGER PRIMARY KEY,probe REAL,target REAL,
                outside REAL,air REAL,demand REAL,watts REAL,price REAL,home INTEGER,load REAL,sun REAL);
              CREATE TABLE IF NOT EXISTS training_import(ts INTEGER PRIMARY KEY, detail TEXT);
              CREATE TABLE IF NOT EXISTS relay_blocks(ts INTEGER PRIMARY KEY,detail TEXT);
              CREATE TABLE IF NOT EXISTS relay_matches(ts INTEGER PRIMARY KEY,source TEXT,watts REAL);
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
                # This cache is reconstructed only from the current Recorder entities.
                db.execute("DELETE FROM training_import")
                # Keep the older observations for export, exclude from new fits.
                db.execute(
                    "INSERT OR REPLACE INTO record SELECT 'since',coalesce(max(ts),0) FROM samples"
                )
            db.execute("INSERT OR REPLACE INTO record VALUES ('sources',?)", (encoded,))
            return {k: json.loads(v) for k, v in db.execute("SELECT name,value FROM record")}

    def recent_changes(self, now):
        """Summarize consecutive recommendations, without implying a relay switched."""
        with self.connect() as db:
            rows = db.execute(
                """SELECT ts,detail FROM decisions WHERE ts BETWEEN ? AND ?
                AND ts>coalesce((SELECT CAST(value AS INTEGER) FROM record WHERE name='since'),0)
                ORDER BY ts""",
                (now - 86400, now),
            ).fetchall()
        changes = []
        last = None
        for ts, detail in rows:
            row = json.loads(detail)
            item = {key: row.get(key) for key in ("status", "target", "action", "phase", "away")}
            if last is None or ts - last > 900 or changes[-1]["decision"] != item:
                changes.append(dict(at=ts, decision=item))
            last = ts
        return changes[-8:][::-1]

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
                    "INSERT OR IGNORE INTO decisions VALUES (?,?)",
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
                for table in (
                    "samples",
                    "decisions",
                    "forecasts",
                    "paused",
                    "comparisons",
                    "relay_blocks",
                    "relay_matches",
                ):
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

    def training_history(self, now, cutoff, points=()):
        """Isolate rebuilt training data from original samples and accounting."""
        with self.connect() as db:
            row = db.execute("SELECT value FROM record WHERE name='since'").fetchone()
            if not row or int(row[0]) != cutoff:
                return []
            start = now - 30 * 86400
            db.execute("DELETE FROM training_import WHERE ts<?", (start,))
            db.executemany(
                "INSERT OR IGNORE INTO training_import VALUES (?,?)",
                [
                    (s.ts, json.dumps(astuple(s), allow_nan=False))
                    for s in points
                    if start <= s.ts <= cutoff and s.air is not None
                ],
            )
            return [
                Sample(*json.loads(d))
                for (d,) in db.execute(
                    "SELECT detail FROM training_import WHERE ts BETWEEN ? AND ? ORDER BY ts",
                    (start, cutoff),
                )
            ]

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

    def relay_ledger(self, start, end):
        with self.connect() as db:
            return {
                t: json.loads(d)
                for t, d in db.execute(
                    """SELECT ts,detail FROM relay_blocks WHERE ts>=? AND ts<?
                   AND ts>coalesce((SELECT CAST(value AS INTEGER) FROM record WHERE name='since'),0)
                   ORDER BY ts""",
                    (start, end),
                )
            }

    def relay_cycles(self, source, pairs, now):
        with self.connect() as db:
            db.executemany(
                "INSERT OR IGNORE INTO relay_matches VALUES (?,?,?)",
                [(t, source, w) for t, w in pairs],
            )
            return db.execute(
                """SELECT ts,watts FROM relay_matches WHERE source=? AND ts BETWEEN ? AND ?
                AND ts>coalesce((SELECT CAST(value AS INTEGER) FROM record WHERE name='since'),0)
                ORDER BY ts DESC LIMIT 100""",
                (source, now - 14 * 86400, now),
            ).fetchall()[::-1]

    def save_relay(self, blocks):
        with self.connect() as db:
            db.executemany(
                "INSERT OR IGNORE INTO relay_blocks VALUES (?,?)",
                [(t, json.dumps(d, allow_nan=False)) for t, d in blocks.items()],
            )

    def relay_periods(self, starts, end):
        # Aggregate in SQLite instead of materialising a year of transitions.
        with self.connect() as db:
            return {
                name: dict(
                    zip(
                        ("minutes", "runtime", "energy", "cost", "priced"),
                        db.execute(
                            """SELECT count(*)*5,sum(json_extract(detail,'$.seconds'))/60.0,
                    sum(json_extract(detail,'$.energy')),sum(json_extract(detail,'$.cost')),
                    count(json_extract(detail,'$.cost'))*5 FROM relay_blocks
                    WHERE ts>=? AND ts<? AND ts>coalesce(
                    (SELECT CAST(value AS INTEGER) FROM record WHERE name='since'),0)""",
                            (start, end),
                        ).fetchone(),
                        strict=True,
                    )
                )
                for name, start in starts.items()
            }

    def remove(self):
        self.path.unlink(missing_ok=True)
