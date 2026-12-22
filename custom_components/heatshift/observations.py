"""Read-only, household-wide observations. No link to a thermostat planner."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

from .inputs import power, quote_map, temperature
from .storage import Journal
from .thermal import number

_LOGGER = logging.getLogger(__name__)
FIELDS = {
    "hearth": "temperature",
    "room": "temperature",
    "ac_energy": "energy",
    "ac_power": "power",
    **{f"pump_{i}": "climate" for i in range(1, 3)},
    **{f"air_{i}": "temperature" for i in range(1, 3)},
    **{f"radiator_{i}": "climate" for i in range(1, 7)},
    **{f"energy_{i}": "energy" for i in range(1, 7)},
    **{f"ambient_{i}": "temperature" for i in range(1, 7)},
}


def validate(hass, config):
    if bool(config.get("hearth")) != bool(config.get("room")) or (
        "hearth" in config and config["hearth"] == config["room"]
    ):
        raise ValueError("Choose separate fireplace and room temperature sensors.")
    seen = set()
    for key, eid in config.items():
        kind = FIELDS.get(key)
        st = hass.states.get(eid)
        if not kind or not st or st.domain != ("climate" if kind == "climate" else "sensor"):
            raise ValueError(f"Check the observation source for {key}.")
        unit = st.attributes.get("unit_of_measurement")
        if kind != "temperature" and eid in seen:
            raise ValueError("Use each heater and energy meter only once.")
        seen.add(eid)
        if kind == "temperature" and unit not in ("°C", "C"):
            raise ValueError("Choose Celsius temperature sensors.")
        if kind == "power" and unit not in ("W", "kW"):
            raise ValueError("Choose a W or kW power sensor.")
        if kind == "energy" and (
            unit not in ("kWh", "Wh")
            or st.attributes.get("state_class") not in ("total_increasing", "total")
        ):
            raise ValueError("Choose energy counters with Wh or kWh statistics.")
    for i in range(1, 7):
        if f"ambient_{i}" in config and not (f"radiator_{i}" in config or f"energy_{i}" in config):
            raise ValueError("Select the radiator or its meter for this room.")
    for i in (1, 2):
        if f"air_{i}" in config and f"pump_{i}" not in config:
            raise ValueError("Select a heat pump for this room.")


def sample(hass, config):
    values = {}
    for key, eid in config.items():
        st = hass.states.get(eid)
        if not st or st.state in ("unknown", "unavailable") or st.attributes.get("restored"):
            continue
        attrs = st.attributes
        stamp = int(st.last_updated.timestamp())
        kind = FIELDS[key]
        if kind == "temperature":
            value = temperature(st)
        elif kind == "climate":
            value = dict(
                mode=st.state,
                target=number(attrs.get("temperature")),
                current=number(attrs.get("current_temperature")),
                fan=attrs.get("fan_mode"),
            )
        elif kind == "power":
            value = power(st)
        else:
            value = number(st.state, 0, 1e12)
            if value is not None and attrs.get("unit_of_measurement") == "Wh":
                value /= 1000
        if value is not None:
            values[key] = {"value": value, "updated": stamp}
    return values


def detect(now, readings, history):
    """Infer a burn from a rise and an independent ambient comparison, never a fixed level."""
    if any(k not in readings or now - readings[k]["updated"] > 10800 for k in ("room", "hearth")):
        return {"phase": "unknown"}
    hearth = readings["hearth"]["value"]
    gap = hearth - readings["room"]["value"]
    prior = history[-1] if history and now - history[-1]["at"] <= 600 else {}
    last = prior.get("fire", {})
    recent = []
    end = now
    for row in reversed(history):
        if end - row["at"] > 600 or now - row["at"] > 3600 or row["fire"]["phase"] == "unknown":
            break
        recent.append(row["values"]["hearth"]["value"])
        end = row["at"]
    rise = hearth - min(recent) if recent else 0
    phase = "quiet" if recent else "learning"
    start = None
    peak = hearth
    if last.get("phase") in ("likely", "cooling") and gap > 1:
        start = last["since"]
        peak = max(hearth, last["peak"])
        phase = "cooling" if peak - hearth >= 1 or last["phase"] == "cooling" else "likely"
        # Only a renewed rise from the cooling trough can indicate a refuel.
        trough = min(
            (
                r["values"]["hearth"]["value"]
                for r in history
                if r["fire"].get("since") == start and r["fire"]["phase"] == "cooling"
            ),
            default=hearth,
        )
        if last["phase"] == "cooling" and hearth - trough >= 1.5 and gap >= 2:
            phase, peak = "likely", hearth
    elif gap >= 2 and rise >= 1.5:
        phase, start = "likely", now
    return dict(phase=phase, since=start, peak=peak, gap=round(gap, 2), rise=round(rise, 2))


def statistics(hass, ids, start, stop):
    from homeassistant.components.recorder.statistics import statistics_during_period

    rows = statistics_during_period(
        hass,
        datetime.fromtimestamp(start, UTC),
        datetime.fromtimestamp(stop, UTC),
        ids,
        "5minute",
        {"energy": "kWh"},
        {"change"},
    )
    return [
        (eid, int(r["start"]), v)
        for eid, series in rows.items()
        for r in series
        if start <= r["start"]
        and r["start"] + 300 <= stop
        and (v := number(r.get("change"), 0, 100)) is not None
    ]


class Observations:
    def __init__(self, hass):
        self.hass = hass
        self.db = Journal(hass.config.path(".storage", "heatshift_observations.sqlite"))
        self.lock = asyncio.Lock()
        self.config = {}
        self.latest = None

    def record(self, config, now, values, changes, quotes, midnight, weather):
        identity = json.dumps(config, sort_keys=True)
        with self.db.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS readings(at INTEGER PRIMARY KEY, source TEXT, data TEXT);
                CREATE INDEX IF NOT EXISTS observations_by_source ON readings(source, at);
                CREATE TABLE IF NOT EXISTS energy(entity TEXT, at INTEGER, kwh REAL, price REAL,
                    PRIMARY KEY(entity,at));
            """)
            for table in ("readings", "energy"):
                db.execute(f"DELETE FROM {table} WHERE at<?", (now - 90 * 86400,))
            history = [
                json.loads(r[0])
                for r in db.execute(
                    "SELECT data FROM readings WHERE source=? AND at>=? AND at<? ORDER BY at",
                    (identity, now - 3600, now),
                )
            ]
            fire = detect(now, values, history) if "hearth" in config else None
            row = dict(
                at=now,
                values=values,
                fire=fire,
                outside=weather,
                price=quotes.get(now // 900 * 900),
            )
            db.execute(
                "INSERT OR REPLACE INTO readings VALUES(?,?,?)", (now, identity, json.dumps(row))
            )
            db.executemany(
                """INSERT INTO energy VALUES(?,?,?,?) ON CONFLICT(entity,at)
                DO UPDATE SET kwh=excluded.kwh,price=coalesce(energy.price,excluded.price)""",
                [(eid, t, v, quotes.get(t // 900 * 900)) for eid, t, v in changes],
            )
            meters = {}
            for key, eid in config.items():
                if FIELDS[key] != "energy":
                    continue
                count, kwh, priced, cost, through = db.execute(
                    "SELECT count(*),sum(kwh),count(price),sum(price*kwh/100),max(at) FROM energy WHERE entity=? AND at>=? AND at<?",
                    (eid, midnight, now),
                ).fetchone()
                meters[key] = dict(
                    kwh=kwh,
                    cost=cost if count == priced else None,
                    minutes=count * 5,
                    through=through + 300 if through is not None else None,
                )
            if fire is not None:
                # The last detection remains visible after the hearth cools.
                previous = db.execute(
                    """SELECT data FROM readings WHERE source=? AND at>=?
                       AND json_extract(data, '$.fire.since') IS NOT NULL ORDER BY at DESC LIMIT 1""",
                    (identity, now - 7 * 86400),
                ).fetchone()
                if previous:
                    previous_fire = json.loads(previous[0])["fire"]
                    row["last_fire"] = previous_fire["since"]
            row["meters"] = meters
            row["samples"] = db.execute(
                "SELECT count(*) FROM readings WHERE source=? AND at>=?", (identity, midnight)
            ).fetchone()[0]
            return row

    def history(self, config, start, until):
        if not self.db.path.exists():
            return []
        with self.db.connect() as db:
            rows = [
                json.loads(r[0])
                for r in db.execute(
                    "SELECT data FROM readings WHERE source=? AND at>=? AND at<? ORDER BY at",
                    (json.dumps(config, sort_keys=True), start, until),
                )
            ]

            by_time = {row["at"]: row for row in rows}
            for key, eid in config.items():
                if FIELDS[key] != "energy":
                    continue
                for stamp, kwh, price in db.execute(
                    "SELECT at,kwh,price FROM energy WHERE entity=? AND at>=? AND at<?",
                    (eid, start, until),
                ):
                    if stamp in by_time:
                        by_time[stamp].setdefault("energy", {})[key] = {
                            "kwh": kwh,
                            "cost": kwh * price / 100 if price is not None else None,
                        }
            return rows

    async def capture(self, shared, gate):
        async with self.lock:
            cfg = self.config
            if not cfg or not gate.enabled or not gate.zones or shared.values is None:
                return
            try:
                now = int(dt_util.utcnow().timestamp()) // 300 * 300
                tz = ZoneInfo(self.hass.config.time_zone)
                midnight = int(
                    datetime.fromtimestamp(now, tz)
                    .replace(hour=0, minute=0, second=0, microsecond=0)
                    .timestamp()
                )
                values = sample(self.hass, cfg)
                quotes = quote_map(
                    self.hass.states.get(shared.values.get("price") or ""), shared.defaults["fee"]
                )
                weather = self.hass.states.get(shared.values.get("weather") or "")
                outside = temperature(weather)
                if weather and weather.domain == "weather":
                    outside = number(weather.attributes.get("temperature"))
                ids = {eid for key, eid in cfg.items() if FIELDS[key] == "energy"}
                changes = []
                if ids and "recorder" in self.hass.config.components:
                    from homeassistant.components.recorder import get_instance

                    try:
                        start = (
                            midnight
                            if not self.latest
                            else min(now - 1800, self.latest["at"] - 600)
                        )
                        changes = await get_instance(self.hass).async_add_executor_job(
                            statistics, self.hass, ids, max(start, now - 86400 * 2), now
                        )
                    except Exception:
                        _LOGGER.exception("Observation meter statistics unavailable")
                if not gate.enabled or not gate.zones or cfg != self.config:
                    return
                self.latest = await self.hass.async_add_executor_job(
                    self.record, cfg, now, values, changes, quotes, midnight, outside
                )
            except Exception:
                _LOGGER.exception("Could not sample heating observations")
