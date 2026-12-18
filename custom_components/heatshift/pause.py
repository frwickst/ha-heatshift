"""Persistent, bounded Heat → Off → Heat ownership for a resistive thermostat."""

import asyncio
import logging

from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event

from .inputs import quote_map, read
from .thermal import number

_LOGGER = logging.getLogger(__name__)


def capable(cl):
    return cl is not None and {"heat", "off"}.issubset(cl.attributes.get("hvac_modes", ()))


class Pause:
    def __init__(self, zone):
        self.z = zone
        self.record = None
        self.cooldown = 0
        self.confirmed = None

    async def persist(self, value):
        await self.z.work(self.z.db.save, "pause", value)
        self.record = value

    async def mode(self, target):
        z = self.z
        event = asyncio.Event()

        @callback
        def changed(_):
            if z.climate and z.climate.state == target:
                event.set()

        cancel = async_track_state_change_event(z.hass, [z.cfg["thermostat"]], changed)
        try:
            async with asyncio.timeout(12):
                await z.hass.services.async_call(
                    "climate",
                    "set_hvac_mode",
                    {"entity_id": z.cfg["thermostat"], "hvac_mode": target},
                    blocking=True,
                )
                if z.climate is None or z.climate.state != target:
                    await event.wait()
                if not z.climate or z.climate.state != target:
                    raise RuntimeError("Thermostat changed before confirmation")
        finally:
            cancel()

    def observation(self, ts):
        z = self.z
        cfg = z.cfg
        states = {
            cfg[k]: z.hass.states.get(cfg[k])
            for k in ("thermostat", "air", "outside", "demand", "meter", "load", "home")
            if cfg.get(k)
        }
        quotes = quote_map(z.hass.states.get(cfg["price"]), cfg["fee"])
        sample, reason = read(
            states,
            ts,
            {**cfg, "air_on_change": None, "stale_hours": min(cfg["stale_hours"], 1.0)},
            quotes.get(ts // 900 * 900),
            paused=bool(self.record),
        )
        if not sample:
            return None, reason
        if sample.price is None:
            return None, "price unavailable"
        if cfg.get("meter") and sample.watts is None:
            return None, "meter unavailable"
        if not cfg.get("meter") and sample.demand is None:
            return None, "demand unavailable"
        return sample, ""

    async def begin(self, ts, obs, pol, data):
        z = self.z
        cfg = z.cfg
        until = data["resume_at"]
        if not (
            z.master.enabled
            and z.armed
            and z.mode == "savings"
            and cfg["allow_control"]
            and cfg["allow_pause"]
            and cfg["kind"] != "heat_pump"
            and not self.record
            and capable(z.climate)
            and ts >= self.cooldown
            and ts % 900 == 0
            and 0 < until - ts <= 60 * cfg["pause_limit"]
        ):
            return False
        sample, err = self.observation(ts)
        if (
            err
            or (sample.watts <= 5 if sample.watts is not None else sample.demand == 0)
            or sample.target != obs.target
            or sample.price != obs.price
            or sample.air != obs.air
            or sample.probe != obs.probe
        ):
            return False
        active = [r for r in data["schedule"] if ts <= r["at"] < until]
        if [r["at"] for r in active] != list(range(ts, until, 900)) or not all(
            r.get("phase") == "Coast" for r in active
        ):
            return False
        record = dict(
            start=ts,
            until=until,
            target=obs.target,
            entity=cfg["thermostat"],
            prices=[r["price"] for r in active],
            floor=pol.low,
            lower=max(r["room_min"] for r in active),
            upper=min(r["room_max"] for r in active),
            high=pol.high,
            buffer=cfg["pause_buffer"],
        )
        buf = record["buffer"]
        air = sample.air if pol.kind == "floor" else sample.probe
        if not (
            record["floor"] + buf <= sample.probe <= record["high"] - buf
            and air is not None
            and record["lower"] + buf <= air <= record["upper"] - buf
        ):
            return False
        await self.persist(record)
        if (
            not z.master.enabled
            or not z.armed
            or not z.climate
            or z.climate.state != "heat"
            or z.climate.attributes.get("temperature") != obs.target
        ):
            await self.persist(None)
            return False
        try:
            await self.mode("off")
        except Exception:
            z.armed = False
            z.notice = "off unconfirmed, check thermostat"
            _LOGGER.warning("Pause not confirmed, requesting restoration")
            # A late Off acknowledgement can arrive after a failed call.
            # Queue a compensating Heat command even if HA still reports Heat.
            if z.climate and z.climate.state == "heat":
                try:
                    await self.mode("heat")
                except Exception:
                    _LOGGER.warning("Unable to confirm compensating command")
            await z.release()
            return False
        self.confirmed = z.climate.last_changed
        await z.work(z.db.mark_paused, ts, ts + 300)
        data["pause_check"] = "awaiting power feedback"
        data.update(
            status="coasting",
            action="coasting",
            phase="Coast",
            pause_status="active",
            remaining=(until - ts) // 60,
        )
        return True

    async def restore(self):
        z = self.z
        r = self.record
        if not r:
            return True
        cl = z.climate
        if not cl or cl.state in ("unknown", "unavailable") or cl.attributes.get("restored"):
            self.confirmed = None
            z.notice = "restore awaiting device"
            return False
        if r["entity"] != z.cfg["thermostat"]:
            z.notice = "review original thermostat"
            return False
        if cl.state == "off":
            current = number(cl.attributes.get("temperature"))
            if self.confirmed and self.confirmed != cl.last_changed:
                z.armed = False
                z.notice = "manual override, check thermostat"
                await self.persist(None)
                await z.forget()
                return True
            if current is not None and abs(current - r["target"]) > 0.05:
                z.armed = False
                z.notice = "manual target retained"
                await z.forget()
            try:
                await self.mode("heat")
            except Exception:
                z.notice = "restore failed, retry pending"
                _LOGGER.error("Heating resume failed, retry pending")
                return False
        self.cooldown = max(self.cooldown, r["until"] + max(1, z.cooling.lag) * 900)
        self.confirmed = None
        await self.persist(None)
        if z.notice.startswith("restore "):
            z.notice = ""
        return True

    async def check(self, ts):
        """Under zone lock. Never extend a pause from a moving forecast."""
        z = self.z
        r = self.record
        if not r:
            return False
        if not z.armed:
            await z.release()
            return bool(self.record)
        cl = z.climate
        if cl and cl.state not in ("off", "unavailable", "unknown"):
            await self.persist(None)
            await z.forget()
            z.armed = False
            z.notice = "manual override"
            return False
        sample, reason = self.observation(ts)
        if ts >= r["until"] and not reason:
            if await self.restore():
                return False
            reason = "restore failed, retry pending"
        if not reason:
            air = sample.air if z.cfg["kind"] == "floor" else sample.probe
            j = (ts - r["start"]) // 900
            buf = r["buffer"]
            if (
                sample.target != r["target"]
                or not cl
                or cl.state != "off"
                or (self.confirmed and self.confirmed != cl.last_changed)
            ):
                reason = "thermostat changed"
            elif j < 0 or j >= len(r["prices"]) or sample.price != r["prices"][j]:
                reason = "prices changed"
            elif not (
                r["floor"] + buf <= sample.probe <= r["high"] - buf
                and r["lower"] + buf <= air <= r["upper"] - buf
            ):
                reason = "comfort limit"
            elif ts - r["start"] >= 120 and ((sample.watts or 0) > 5 or (sample.demand or 0) > 0):
                reason = "power or demand during pause"
        if reason:
            await z.suspend(reason)
            return bool(self.record)
        if ts % 300 == 0:
            await z.work(z.db.mark_paused, ts, ts + 300)
            if z.last_sample != ts:
                await z.work(z.db.append, [sample], ts)
                z.last_sample = ts
        data = {
            **z.data,
            "probe": sample.probe,
            "air": sample.air,
            "remaining": max(0, (r["until"] - ts) // 60),
            "pause_check": (
                "meter below 5 W"
                if sample.watts is not None and sample.watts <= 5
                else "zero request, watts unverified"
                if sample.demand == 0
                else "awaiting power feedback"
            ),
            "heating_w": sample.watts,
            "demand_pct": sample.demand * 100 if sample.demand is not None else None,
            "price": sample.price,
            "cost_rate": None,
            "status": "coasting",
            "phase": "Coast",
        }
        if ts % 900 == 0 and ts > r["start"]:
            from .planner import Slot
            from .thermal import State

            row = next((x for x in data.get("schedule", []) if x["at"] == ts), None)
            if row:
                await z.save_comparison(
                    ts,
                    State(sample.probe, sample.air),
                    Slot(ts, sample.price, sample.outside, 0),
                    z.cfg["base"],
                    row,
                    z.mode,
                    State(row["probe"], row["air"]),
                )
            await z.comparison_today(data, ts)
        z.async_set_updated_data(data)
        return True

    async def watchdog(self, when):
        z = self.z
        if not self.record or z.closed:
            return
        async with z.lock:
            if not self.record or z.closed:
                return
            try:
                active = await self.check(int(when.timestamp()) // 60 * 60)
            except Exception:
                _LOGGER.exception("Pause watchdog failed")
                await z.suspend("watchdog error")
                active = False
            if not z.armed:
                await z.save_selection()
            if self.record and not z.armed:
                z.async_set_updated_data(
                    {"status": z.notice, "pause_status": "restoration pending"}
                )
        if not active:
            await z.tick(when, force=True)
