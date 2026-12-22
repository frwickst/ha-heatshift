"""One local coordinator per thermostat. Control always requires explicit arming."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import replace
from zoneinfo import ZoneInfo

from homeassistant.core import CoreState
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from . import accounting, comparison, evidence, external, learning, presence, recovery, tariff
from .calibration import from_recorder
from .coast import assess
from .const import DEFAULTS, DOMAIN, SOURCES
from .control import ControlState, journal
from .cooling import Cooling, learn_cooling, prior_duty
from .energy import daily, priced, projection, rating, sample_watts
from .house import house
from .inputs import backfill, policy, quote_map, read, supports, weather_points
from .observer import Observer
from .pause import Pause, capable
from .planner import ACTIVE, MODES, make_slots
from .savings import readiness, review_required
from .thermal import STEP, Validation, fit, initial, number, quarters, validate

_LOGGER = logging.getLogger(__name__)


def learn(rows, rated):
    data = quarters(rows)
    return fit(data, rated), validate(data, rated)


def at_night(hour, start, end):
    return start <= hour < end if start <= end else hour >= start or hour < end


class Master:
    """Shared enablement survives restarts independently of profile and permission."""

    def __init__(self, hass):
        self.saved = ControlState(hass)
        self.enabled = False
        self.lock = asyncio.Lock()
        self.control_lock = asyncio.Lock()
        self.reservations = {}
        self.zones = set()

    async def load(self):
        async with self.lock:
            if not self.saved.loaded:
                await self.saved.load()
                self.enabled = self.saved.enabled

    async def set_enabled(self, value):
        async with self.lock:
            if self.saved.loaded and value is self.enabled:
                return
            # Close the gate before waiting for a running planner or journal write.
            self.enabled = value
            zones = list(self.zones)
            for zone in zones:
                zone.armed = False
                zone.resuming = False
                zone.guide = None
            if value:
                try:
                    await self.saved.set_master(True)
                    for zone in zones:
                        await zone.activate()
                except BaseException:
                    self.enabled = False
                    try:
                        await self.saved.set_master(False)
                    finally:
                        await self.stop_all(zones)
                    raise
            else:
                try:
                    await self.saved.set_master(False)
                finally:
                    await self.stop_all(zones)

    async def stop_all(self, zones):
        # Give every circuit a chance to release an owned target or pause.
        errors = await asyncio.gather(*(z.disable() for z in zones), return_exceptions=True)
        for error in errors:
            if isinstance(error, BaseException):
                raise error


def master(hass):
    if DOMAIN not in hass.data:
        hass.data[DOMAIN] = Master(hass)
    return hass.data[DOMAIN]


class Zone(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry)
        self.cfg = house(hass).effective({**DEFAULTS, **(entry.options or entry.data)})
        self.db = journal(hass, entry)
        self.entry = entry
        self.tz = ZoneInfo(hass.config.time_zone)
        self.lock = asyncio.Lock()
        self.master = master(hass)
        self.control_lock = self.master.control_lock
        self.reservations = self.master.reservations
        self.mode = "learning"
        self.armed = False
        self.resuming = False
        self.starting = False
        self.owned = None
        self.forecast = {}
        self.last_weather = None
        self.air_history = None
        self.last_train = None
        self.guide = None
        self.evidence = {}
        self.progress = {}
        self.last_slot = None
        self.last_write = None
        self.last_sample = None
        self.calibration = None
        self.last_check = None
        self.model = None
        self.response = None
        self.response_key = None
        self.external = external.Source(self.cfg)
        self.cooling = Cooling()
        self.pause = Pause(self)
        self.observer = Observer(self)
        self.validation = Validation()
        self.comparison_model = None
        self.research = None
        self.checks = {}
        self.closed = False
        self.notice = ""
        self.expected = None
        self.data = {"status": "starting"}

    async def work(self, func, *args):
        return await self.hass.async_add_executor_job(func, *args)

    @property
    def climate(self):
        return self.hass.states.get(self.cfg["thermostat"])

    async def start(self):
        meta = await self.work(self.db.init, {k: self.cfg.get(k) for k in SOURCES})
        self.external = external.Source(self.cfg, meta.get("external"))
        self.cal_key = [
            self.cfg.get(k) for k in ("thermostat", "kind", "phases", "demand", "meter")
        ]
        if (
            meta.get("cal_key") == self.cal_key
            and int(dt_util.utcnow().timestamp()) - (meta.get("cal_time") or 0) < 86400
        ):
            self.calibration = meta.get("calibration")
            self.last_check = meta.get("cal_time")
        self.cutoff = meta.get("since", 0)
        self.archive = []
        self.allow_backfill = not self.cutoff
        self.return_started = meta.get("return_started")
        self.owned = meta.get("owned")
        self.pause.record = meta.get("pause")
        self.mode = meta.get("mode", "learning")
        if self.mode not in MODES:
            self.mode = "learning"
        async with self.master.lock:
            uid = self.entry.entry_id
            selected = self.master.saved.zones.get(uid)
            self.resuming = bool(
                self.master.enabled
                and selected == self.cfg["thermostat"]
                and self.mode in ACTIVE
                and self.cfg["allow_control"]
                and self.cfg.get("price")
                and self.cfg.get("outside")
            )
            stored = self.master.saved.guides.get(uid)
            if stored and self.resuming:
                if stored.get("identity") == self.guide_identity():
                    self.guide = dict(stored)
                else:
                    self.resuming = False
            if selected and not self.resuming:
                await self.master.saved.select(uid)
            if self.hass.state is CoreState.running:
                await self.ready()
            else:
                self.starting = True
                self.async_set_updated_data(
                    {"status": "waiting for Home Assistant" if self.master.enabled else "disabled"}
                )
                self.entry.async_on_unload(async_at_started(self.hass, self.after_start))
            self.master.zones.add(self)

    async def after_start(self, hass):
        async with self.master.lock:
            if not self.closed:
                self.starting = False
                await self.ready()

    async def ready(self):
        # Resolve earlier ownership before asking the current plan for a new target.
        if self.owned or self.pause.record:
            await self.release()
        if self.master.enabled:
            await self.activate()
        else:
            self.show_disabled()

    def guide_identity(self):
        return {
            key: self.cfg.get(key)
            for key in (*SOURCES, "base", "low", "high", "air_low", "air_high", "external_heat")
        }

    @property
    def requested(self):
        return self.armed or self.resuming or self.guide is not None

    async def save_selection(self):
        await self.master.saved.select(
            self.entry.entry_id,
            self.cfg["thermostat"] if self.requested and self.master.enabled else None,
            self.guide,
        )

    async def retry_start(self, when):
        if self.resuming and not self.starting and self.master.enabled:
            await self.tick(when, force=True)

    def show_disabled(self):
        self.observer.stop()
        pending = self.owned or self.pause.record
        self.async_set_updated_data(
            {"status": "disabled · restoration pending" if pending else "disabled"}
        )

    async def disable(self):
        async with self.lock:
            self.armed = False
            self.expected = None
            self.reservations.pop(self.entry.entry_id, None)
            try:
                await self.release()
            finally:
                self.show_disabled()

    async def activate(self):
        if self.closed or self.starting or not self.master.enabled:
            return
        now = int(dt_util.utcnow().timestamp()) // 300 * 300
        rows = await self.work(self.db.samples, now)
        if (
            self.cutoff
            and now - self.cutoff < 30 * 86400
            and self.cfg.get("air")
            and self.cfg["bootstrap"]
            and "recorder" in self.hass.config.components
        ):
            # Changing sensors invalidates old samples, not the current devices' own history.
            self.archive = await self.work(self.db.training_history, now, self.cutoff)
            if not self.archive and now - self.cutoff < 10 * 86400:
                from homeassistant.components.recorder import get_instance

                try:
                    inputs = {k: v for k, v in self.cfg.items() if k not in ("price", "load")}
                    prior = await get_instance(self.hass).async_add_executor_job(
                        backfill, self.hass, inputs, now
                    )
                    self.archive = await self.work(
                        self.db.training_history, now, self.cutoff, prior
                    )
                except Exception:
                    _LOGGER.warning(
                        "Unable to rebuild zone history from current sensors", exc_info=True
                    )
        if (
            not rows
            and self.cfg["bootstrap"]
            and "recorder" in self.hass.config.components
            and self.allow_backfill
        ):
            try:
                from homeassistant.components.recorder import get_instance

                prior = await get_instance(self.hass).async_add_executor_job(
                    backfill, self.hass, self.cfg, now
                )
                await self.work(self.db.append, prior, now)
            except Exception:
                _LOGGER.warning(
                    "Local history unavailable. Learning from new observations", exc_info=True
                )
        await self.tick(force=True)
        self.observer.start()

    async def close(self, *_):
        async with self.lock:
            self.armed = False
            await self.release()
            if self.pause.record:
                return False
            self.observer.stop()
            self.closed = True
            self.master.zones.discard(self)
            self.reservations.pop(self.entry.entry_id, None)
            return True

    async def enroll(self):
        async with self.lock:
            cfg = self.cfg
            if (
                self.closed
                or self.starting
                or self.requested
                or not self.master.enabled
                or house(self.hass).updating
                or self.owned
                or self.pause.record
                or not self.climate
                or not learning.eligible(cfg, self.mode, policy(cfg, self.climate))
                or self.data.get("status") not in ("learning", "room model uncertain")
                or self.climate.state != "heat"
                or self.climate.attributes.get("restored")
                or self.climate.attributes.get("temperature") != cfg["base"]
            ):
                raise ValueError(
                    "Check the profile, control permission, sensors and usual target before starting."
                )
            self.guide = dict(
                started=int(dt_util.utcnow().timestamp()),
                attempts=0,
                identity=self.guide_identity(),
            )
            self.expected = cfg["base"]
            self.notice = ""
            try:
                await self.save_selection()
            except Exception:
                self.guide = None
                raise
        await self.tick(force=True)

    async def change(self, mode=None, arm=None, retrain=False):
        async with self.lock:
            if self.closed:
                return
            if not self.master.enabled:
                if arm is False:
                    return
                raise ValueError(
                    "HeatShift is disabled. Use the master switch in the HeatShift panel."
                )
            if self.guide and arm is True:
                raise ValueError("Stop guided learning first.")
            if mode is not None:
                if self.guide and mode != self.mode:
                    arm = False
                if mode not in MODES:
                    raise ValueError(mode)
                if self.mode != mode and "savings" in (self.mode, mode):
                    arm = False
                self.mode = mode
                await self.work(self.db.save, "mode", mode)
                if mode not in ACTIVE:
                    arm = False
            if arm is not None:
                if arm and (
                    house(self.hass).updating
                    or not self.cfg.get("price")
                    or not self.cfg.get("outside")
                    or not self.cfg["allow_control"]
                    or self.mode not in ACTIVE
                    or self.owned
                    or self.pause.record
                ):
                    raise ValueError(
                        "Select an active profile and enable control in the zone configuration first"
                    )
                self.resuming = False
                self.armed = arm
                self.expected = (
                    number(self.climate.attributes.get("temperature"))
                    if arm and self.climate
                    else None
                )
                self.notice = ""
                if not arm:
                    self.guide = None
                    try:
                        await self.save_selection()
                    finally:
                        await self.release()
            if retrain:
                self.last_train = None
                self.last_check = None
        await self.tick(force=True)

    async def weather(self, ts):
        entity = self.cfg.get("weather")
        if not entity or self.last_weather is not None and ts - self.last_weather < 3600:
            return
        try:
            state = self.hass.states.get(entity)
            if not state or state.attributes.get("temperature_unit", "°C") != "°C":
                raise ValueError("Missing or incompatible weather source")
            async with asyncio.timeout(12):
                data = await self.hass.services.async_call(
                    "weather",
                    "get_forecasts",
                    {"entity_id": entity, "type": "hourly"},
                    blocking=True,
                    return_response=True,
                )
            self.forecast = weather_points(data[entity]["forecast"])
            self.last_weather = ts
        except Exception as exc:
            self.forecast = {}
            _LOGGER.debug(
                "Weather unavailable, persisting outdoor temperature (%s)", type(exc).__name__
            )

    async def call_target(self, target):
        async with asyncio.timeout(15):
            await self.hass.services.async_call(
                "climate",
                "set_temperature",
                {"entity_id": self.cfg["thermostat"], "temperature": target},
                blocking=True,
            )

    async def forget(self):
        self.owned = None
        self.last_write = None
        await self.work(self.db.save, "owned", None)

    async def release(self):
        """Restore owned pauses before restoring owned setpoints."""
        if self.pause.record and not await self.pause.restore():
            return
        if not self.owned:
            return
        cl = self.climate
        if not cl or cl.state in ("unknown", "unavailable") or cl.attributes.get("restored"):
            return
        current = number(cl.attributes.get("temperature"))
        if current is None:
            return
        if cl.state == "heat" and abs(current - self.owned["sent"]) < 0.05:
            try:
                if abs(current - self.owned["original"]) > 0.05:
                    await self.call_target(self.owned["original"])
                    ack = self.climate
                    if (
                        not ack
                        or ack.state in ("unknown", "unavailable")
                        or ack.attributes.get("temperature") == current
                    ):
                        self.notice = "restore awaiting confirmation"
                        return
            except Exception:
                self.notice = "restore failed, retry pending"
                _LOGGER.exception("Unable to restore the previous setpoint")
                return
        await self.forget()
        if self.notice.startswith("restore "):
            self.notice = ""

    async def suspend(self, why):
        self.guide = None
        self.resuming = False
        self.armed = False
        self.notice = why
        await self.release()

    async def tick(self, when=None, force=False):
        async with self.lock:
            if self.closed or self.starting:
                return
            if not self.master.enabled:
                # A pause owned before shutdown must never strand a heater in Off.
                if self.owned or self.pause.record:
                    await self.release()
                    self.show_disabled()
                return
            try:
                stamp = when or dt_util.utcnow()
                if self.resuming:
                    if not await self.can_resume(stamp):
                        return
                    force = True
                    if self.guide:
                        self.resuming = False
                await self.refresh_zone(stamp, force)
            except Exception:
                _LOGGER.exception("Zone processing failed, disarming")
                self.armed = False
                self.resuming = False
                self.guide = None
                self.notice = "processing error"
                self.async_set_updated_data({"status": "processing error"})
                await self.release()
            else:
                # A partial/manual block must never enter a savings comparison.
                ts = int(stamp.timestamp()) // 300 * 300
                controls = self.observer.controls
                for old in list(controls):
                    if old < ts - 10800:
                        del controls[old]
                if not self.armed or self.data.get("status") not in ("controlling", "coasting"):
                    controls.pop(ts, None)
                elif not force and stamp.timestamp() - ts <= 25:
                    controls[ts] = self.expected

            finally:
                await self.save_selection()

    async def recover_air_history(self, now):
        """Recover report-on-change gaps for fitting only, never for billing."""
        cfg = self.cfg
        if not (
            cfg.get("air")
            and cfg.get("air_on_change") == cfg["air"]
            and cfg["bootstrap"]
            and "recorder" in self.hass.config.components
        ):
            return []
        from homeassistant.components.recorder import get_instance

        inputs = {k: v for k, v in cfg.items() if k not in ("price", "load")}
        try:
            return await get_instance(self.hass).async_add_executor_job(
                backfill, self.hass, inputs, now
            )
        except Exception:
            _LOGGER.warning("Unable to recover room history", exc_info=True)
            return []

    async def can_resume(self, when):
        """Wait for actual device states. Never adopt a changed target as a baseline."""

        def waiting(reason):
            self.async_set_updated_data({"status": "waiting to resume · " + reason})
            return False

        if self.pause.record or self.owned:
            await self.release()
            if self.pause.record or self.owned:
                return waiting("restoring thermostat")
        cfg = self.cfg
        cl = self.climate
        if not cl or cl.attributes.get("restored") or cl.state in ("unknown", "unavailable"):
            return waiting("thermostat")
        target = number(cl.attributes.get("temperature"))
        if cl.state == "heat" and target is None:
            return waiting("target")
        if (
            cl.state != "heat"
            or abs(target - cfg["base"]) > 0.05
            or self.notice.startswith("manual")
        ):
            self.resuming = False
            self.guide = None
            self.notice = "manual override"
            self.async_set_updated_data({"status": self.notice})
            return False
        for key in ("outside", "price", "air", "meter", "demand", "load", "home"):
            if not (entity := cfg.get(key)):
                continue
            state = self.hass.states.get(entity)
            if (
                not state
                or state.attributes.get("restored")
                or state.state in ("unknown", "unavailable")
            ):
                return waiting(key)
        if not self.master.enabled or not self.resuming:
            return False
        self.expected = target
        return True

    async def refresh_zone(self, when, force):
        ts = int(when.timestamp()) // 300 * 300
        start = ts // STEP * STEP
        cfg = self.cfg
        if self.guide and self.owned and ts >= self.guide.get("last", 0) + 3600:
            await self.release()
            if self.owned:
                await self.suspend("restore awaiting confirmation")
                self.async_set_updated_data({"status": self.notice})
                return
            self.expected = self.cfg["base"]
        if self.pause.record and await self.pause.check(ts):
            if not self.armed:
                self.async_set_updated_data(
                    {"status": self.notice, "pause_status": "restoration pending"}
                )
            return
        if not self.requested and self.owned:
            await self.release()
        if not cfg.get("price") or not cfg.get("outside"):
            if self.guide:
                await self.suspend("missing source")
            self.async_set_updated_data(
                {"status": "set electricity price and weather in HeatShift"}
            )
            return
        await self.weather(ts)
        quotes = quote_map(self.hass.states.get(cfg["price"]), cfg["fee"])
        source = {
            eid: self.hass.states.get(eid)
            for key in ("thermostat", "outside", "demand", "meter", "air", "home", "load")
            if (eid := cfg.get(key))
        }
        sun = next((v[1] for stamp, v in self.forecast.items() if stamp <= ts < stamp + 3600), 0.0)
        obs, reason = read(source, ts, cfg, quotes.get(start), sun)
        if obs is None:
            if (
                reason == "outdoor temperature unavailable"
                and self.requested
                and not self.resuming
                and self.expected is not None
                and abs(float(source[cfg["thermostat"]].attributes["temperature"]) - self.expected)
                <= 0.05
            ):
                # Restore the baseline during a weather outage. Resume only through
                # the startup checks, including a fresh manual-override check.
                self.armed = False
                self.resuming = True
                await self.release()
            if self.resuming:
                self.async_set_updated_data({"status": "waiting to resume · " + reason})
                return
            if self.requested:
                await self.suspend(reason)
            self.async_set_updated_data({"status": reason})
            return
        cl = source[cfg["thermostat"]]
        pol = policy(cfg, cl)
        if self.requested and (self.expected is None or abs(obs.target - self.expected) > 0.05):
            self.armed = False
            self.resuming = False
            await self.forget()
            self.guide = None
            self.notice = "manual override"
        if ts != self.last_sample:
            archive = (
                {"weather": self.forecast, "prices": quotes}
                if ts % 3600 == 0 or self.last_sample is None
                else None
            )
            await self.work(self.db.append, [obs], ts, None, archive)
            self.last_sample = ts
        waiting = not self.validation.ready or (cfg.get("air") and not self.validation.room_ready)
        cadence = learning.RETRY if waiting else 21600
        train = self.last_train is None or ts - self.last_train >= cadence
        rowset = await self.work(self.db.samples, ts, 30 if train or waiting else 2)
        await self.external.refresh(self.hass, ts, train, cfg["bootstrap"])
        if train or waiting:
            paused = await self.work(self.db.pause_times, ts)
            if self.air_history is None:
                self.air_history = await self.recover_air_history(ts)
            combined = self.archive + rowset
            recovered = set()
            if self.air_history:
                samples = {x.ts: x for x in self.air_history}
                recovered = samples.keys() - {x.ts for x in combined}
                samples.update((x.ts, x) for x in combined)
                combined = [samples[k] for k in sorted(samples)]
            training = [
                x
                for x in combined
                if ts - 30 * 86400 <= x.ts <= ts
                and x.ts not in paused
                and self.external.allowed(x.ts)
            ]
            self.progress = await self.work(learning.coverage, training, ts, bool(cfg.get("air")))
            self.progress["recovered"] = sum(
                x.ts <= self.cutoff or x.ts in recovered for x in training
            )
        if train:
            self.model, self.validation, self.evidence = await self.work(
                learning.train,
                self.db,
                training,
                ts,
                pol,
                cfg["kind"] == "floor" and not cfg.get("meter"),
            )
            self.cooling = await self.work(learn_cooling, training, self.model, pol.rated_w)
            if self.external.entity:
                cache = await self.work(
                    self.external.estimate,
                    [x for x in rowset if x.ts not in paused],
                    self.model if self.validation.ready else None,
                )
                await self.work(self.db.save, "external", cache)
            self.research = None
            self.checks = {}
            try:
                self.research, self.checks = await self.work(
                    evidence.evaluate,
                    self.db,
                    [p for p in rowset if p.ts not in paused],
                    training,
                    ts,
                    self.tz,
                    self.external,
                    pol.base,
                )
            except Exception:
                _LOGGER.warning("Runtime checks unavailable", exc_info=True)
            self.last_train = ts
        if (
            cfg.get("phases")
            and cfg.get("demand")
            and not cfg.get("meter")
            and cfg["kind"] != "heat_pump"
            and "recorder" in self.hass.config.components
            and (self.last_check is None or ts - self.last_check >= 86400)
        ):
            from homeassistant.components.recorder import get_instance

            self.last_check = ts
            try:
                result = await get_instance(self.hass).async_add_executor_job(
                    from_recorder, self.hass, cfg, ts
                )
                self.calibration = result
                await self.work(self.db.save, "calibration", result)
                await self.work(self.db.save, "cal_key", self.cal_key)
                await self.work(self.db.save, "cal_time", ts)
            except Exception:
                self.calibration = None
                _LOGGER.warning("Power calibration unavailable", exc_info=True)
        v = self.validation
        guard = bool(pol.load_limit and (obs.load is None or obs.load > pol.load_limit))
        preview = self.mode == "tariff"
        visible = tariff.published(quotes, start, self.tz) if preview else quotes
        slots = make_slots(
            start,
            visible,
            obs.outside,
            self.tz,
            self.forecast,
            obs.home is False,
            guard,
        )
        if cfg["night_drop"]:
            slots = [
                replace(x, setback=cfg["night_drop"])
                if at_night(x.hour, cfg["night_start"], cfg["night_end"])
                else x
                for x in slots
            ]
        context = presence.household(self.hass, house(self.hass).presence, ts)
        slots = presence.apply(slots, context, bool(cfg.get("home")))
        slots = self.external.slots(slots)
        # Fail closed when any required input or evidence is lost.
        block = ""
        if not supports(pol, cl):
            block = "check temperature limits"
        elif not self.model or not v.ready:
            block = "learning"
        elif cfg.get("air") and not v.room_ready:
            block = "room model uncertain"
        elif len(slots) < 8:
            block = "price horizon incomplete"
        elif (
            self.requested
            and self.cfg.get("kind") == "heat_pump"
            and (obs.watts is None or self.model.source != "meter")
        ):
            block = "heat pump meter not validated"
        elif pol.load_limit and obs.load is None:
            block = "power sensor unavailable"
        elif self.requested and not pol.low <= obs.target <= pol.high:
            block = "target outside range"
        model = priced(self.model, cfg, self.calibration) if self.model else None
        if model and (
            (model.source == "meter" and obs.watts is None)
            or (model.source == "demand" and obs.demand is None)
        ):
            model = replace(model, kw=0, scale=1)
        if not block and self.mode == "savings":
            block = readiness(pol, model, obs)
        if not block and preview:
            block = tariff.check(pol, model, obs)
            key = (self.last_train, model.kw, model.scale, model.source)
            if not block and self.response_key != key:
                history = await self.work(self.db.samples, ts, 30)
                excluded = await self.work(self.db.pause_times, ts)
                self.response = await self.work(
                    tariff.identify_response,
                    [
                        row
                        for row in history
                        if row.ts not in excluded and self.external.allowed(row.ts)
                    ],
                    model.kw,
                    model.scale,
                    model.source == "meter",
                )
                self.response_key = key
            if not block and not self.response:
                block = "learning thermostat response"
        if self.guide:
            if (
                not self.master.enabled
                or not learning.eligible(cfg, self.mode, pol)
                or not supports(pol, cl)
                or (not self.owned and abs(obs.target - pol.base) > 0.05)
            ):
                await self.suspend("learning conditions changed")
            elif self.owned and not learning.conditions(obs, pol, slots):
                await self.suspend("learning test stopped")
            elif not block and not self.owned and ts >= self.guide.get("last", 0) + 7200:
                # The authorization is for this zone and the validated profile only.
                self.guide = None
                self.armed = True
                force = True
            elif (
                block == "learning"
                and not self.owned
                and not force
                and when.timestamp() - ts <= 30
                and not self.validation.excited
            ):
                async with self.control_lock:
                    target = (
                        learning.trial(self.guide, self.progress, obs, pol, slots, ts)
                        if self.guide
                        else None
                    )
                    if target is not None and not any(
                        z is not self and z.guide and z.owned for z in self.master.zones
                    ):
                        await self.apply(ts, obs, pol, dict(target=target, phase="Learning"))
                        if self.guide and self.owned:
                            self.guide.update(
                                last=ts, attempts=self.guide["attempts"] + 1, up=target > pol.base
                            )
                            if self.climate.attributes.get("temperature") == target:
                                obs = replace(obs, target=target)
            if self.guide and not block:
                block = "finishing guided learning"
        if self.resuming and self.master.enabled:
            if block:
                block = "waiting to resume · " + block
            else:
                self.armed = True
                self.resuming = False
        if self.armed and not block and not self.owned and abs(obs.target - pol.base) > 0.05:
            # Never adopt another controller's boost or setback as the baseline.
            block = "return to usual setpoint before arming"
        if block and self.armed:
            await self.suspend(block)
        data = {
            "status": block
            or self.notice
            or (
                "controlling"
                if self.armed
                else self.mode
                if self.mode in ("manual", "learning")
                else "advisory"
            ),
            "phase": "Maintain",
            "pause_enabled": cfg["allow_pause"] and cfg["allow_control"],
            "pause_check": "inactive",
            "cooling_runs": self.cooling.runs,
            "cooling_windows": self.cooling.samples[-1] if self.cooling.horizon else 0,
            "restart_samples": self.cooling.restarts,
            "cooling_range": self.cooling.horizon * 15,
            "cooling_error": self.cooling.errors[-1] if self.cooling.horizon else None,
            "restart_lead": self.cooling.lag * 15 if self.cooling.horizon else None,
            "pause_status": "select Savings"
            if self.mode != "savings"
            else block or "waiting for inputs",
            "household_mode": presence.phase(context["plan"], ts),
            "away": (slots[0].away or self.mode == "away") and not slots[0].drying
            if slots
            else None,
            "probe": obs.probe,
            "air": obs.air,
            "error": v.mae,
            "air_error": v.air_mae,
            "persistence": v.persistence,
            "validation_count": v.count,
            "learning_quarters": self.progress.get("quarters", 0),
            "learning_changes": self.progress.get("changes", 0),
            "learning_windows": self.progress.get("windows", 0),
            "learning_observations": self.progress.get("observations", 0),
            "learning_eta": self.progress.get("earliest")
            if not v.ready or cfg.get("air") and not v.room_ready
            else None,
            "learning": dict(
                self.progress,
                relay_windows=self.evidence.get("windows", 0),
                relay_valid=bool(self.evidence.get("gain")),
                excited=v.excited,
                probe_valid=v.ready,
                air_valid=v.room_ready if cfg.get("air") else None,
                air_checks=v.air_count,
                air_reference=v.air_persistence,
                next_fit=self.last_train
                + (learning.RETRY if not v.ready or cfg.get("air") and not v.room_ready else 21600),
                eligible=learning.eligible(cfg, self.mode, pol),
            ),
            "weather_duty": bool(model and model.duty and len(model.duty) == 5),
            "model_samples": self.model.count if self.model else 0,
            "energy_source": self.model.source if self.model else "unavailable",
            "price": obs.price,
            "horizon": len(slots),
            "weather": bool(self.forecast),
            "stored": max(0.0, (obs.probe - pol.low) * pol.capacity)
            if pol.capacity and cfg["kind"] == "floor"
            else None,
        }
        data.update(self.external.data)
        data.update(
            checks=self.checks, duty_bias=self.checks.get("bias"), duty_mae=self.checks.get("mae")
        )
        rating_info = rating(cfg, self.calibration)
        label, watts, scale = rating_info
        cal = self.calibration or {}
        data.update(
            power_method=label,
            circuit_w=watts or None,
            demand_scale=scale if watts and not cfg.get("meter") else None,
            matches=cal.get("hits"),
            tested=cal.get("tested"),
            power_source=cal.get("meter") or cfg.get("meter"),
            heating_w=sample_watts(obs, rating_info),
            demand_pct=obs.demand * 100 if obs.demand is not None else None,
            observed_target=obs.target,
            observed_outside=obs.outside,
            cost_rate=sample_watts(obs, rating_info) * obs.price / 1000
            if obs.price is not None and sample_watts(obs, rating_info) is not None
            else None,
            usual=pol.base,
            low=pol.low,
            high=pol.high,
            air_low=pol.air_low,
            air_high=pol.air_high,
            **daily(rowset, ts, self.tz, rating_info, pol),
        )
        await self.comparison_today(data, ts)
        if self.model and not block and self.mode != "manual":
            prev = next((p for p in reversed(rowset) if p.ts == ts - STEP), None)
            state = initial(obs, prev)
            hold = (
                max(0, pol.minimum - (start - self.last_write) // STEP)
                if self.last_write is not None
                else 0
            )
            profile = "balanced" if self.mode in ("learning", "advisory") else self.mode
            if preview:
                data["published_quarters"] = len(slots)
                decision = await self.work(tariff.preview, model, state, slots, pol, self.response)
            else:
                slots, decision, arrival = await self.work(
                    presence.return_plan,
                    model,
                    state,
                    slots,
                    pol,
                    profile,
                    obs.target,
                    hold,
                    context,
                    self.return_started,
                )
                if arrival:
                    data.update(arrival=arrival, away=slots[0].away and not slots[0].drying)
                    if data["away"] and data["household_mode"] == "return":
                        data["household_mode"] = "vacation"
            if profile == "savings":
                idle = obs.watts <= 5 if obs.watts is not None else obs.demand == 0
                prior = prior_duty(rowset, ts, pol.rated_w)
                ready = capable(cl) and self.pause.cooldown <= ts
                decision, details = await self.work(
                    assess,
                    model,
                    state,
                    slots,
                    pol,
                    decision,
                    self.cooling,
                    prior,
                    {**cfg, "capable": ready, "preview": not self.armed, "idle_now": idle},
                    max(hold, 1 if int(when.timestamp()) - start >= 60 else 0),
                )
                data.update(details)
                if arrival and "probe" in arrival:
                    actual = decision.states[(arrival["end"] - start) // STEP - 1]
                    arrival.update(
                        probe=round(actual.probe, 1),
                        air=round(actual.air, 1) if actual.air is not None else None,
                    )
                if self.pause.cooldown > ts:
                    data["pause_status"] = "recovering"
            data.update(
                target=decision.target,
                action=decision.reason,
                coast=decision.coast_minutes,
                predicted=decision.states[7].probe,
                air_predicted=decision.states[7].air,
                **projection(model, state, slots, decision, pol, profile),
            )
            data["phase"] = data["schedule"][0]["phase"]
            self.comparison_model = model
            if model.kw and "cost" in data:
                comparison.forecast(model, state, slots, pol, data)
            if profile == "savings" and review_required(pol, obs, decision):
                if self.armed:
                    await self.suspend("review room limits")
                data["status"] = "review room limits"
                data["action"] = "review room air and limits"
                data["target"] = None
            if (
                self.armed
                and not preview
                and (
                    start != self.last_slot
                    or force
                    or (slots[0].external and obs.target > pol.base and decision.target <= pol.base)
                    or (slots[0].drying and obs.target < pol.base and decision.target == pol.base)
                    or decision.reason in ("comfort limit", "power limit")
                )
            ):
                async with self.control_lock:
                    await self.apply(ts, obs, pol, data)
                if self.armed and slots[0].returning:
                    # Once the return period starts, never send this room back
                    # to Away because a later forecast looks slightly cheaper.
                    if not self.return_started or self.return_started["trip"] != context["plan"]:
                        self.return_started = dict(trip=context["plan"], at=start)
                        await self.work(self.db.save, "return_started", self.return_started)
                if not self.pause.record:
                    data["status"] = self.notice or ("controlling" if self.armed else "advisory")
            if (
                ts == start
                and data.get("target") is not None
                and "static_cost" in data["schedule"][0]
            ):
                await self.save_comparison(
                    ts,
                    state,
                    slots[0],
                    pol.base,
                    data["schedule"][0],
                    profile,
                    decision.states[0],
                    dict(
                        at=int(when.timestamp()),
                        control=bool(
                            self.armed and not preview and data["status"] == "controlling"
                        ),
                        status=data["status"],
                        source=cfg.get("price"),
                        external=data.get("external_status", "Inactive"),
                        phase=data.get("phase"),
                    ),
                )
            if model.kw and ts == start:
                try:
                    shadow = await self.work(
                        recovery.inspect,
                        self.db,
                        model,
                        state,
                        slots,
                        pol,
                        self.research,
                        data.get("external_status", "Inactive"),
                        obs.target,
                        hold,
                    )
                    data.update(
                        shadow=shadow,
                        shadow_net=shadow.get("net"),
                        shadow_target=shadow.get("target"),
                    )
                except Exception:
                    _LOGGER.warning("Observation forecast unavailable", exc_info=True)
            elif self.data.get("shadow") and self.last_slot == start:
                data.update(
                    {k: self.data.get(k) for k in ("shadow", "shadow_net", "shadow_target")}
                )
        remaining, tomorrow = accounting.upcoming(
            ts,
            self.tz,
            data,
            self.master.enabled and self.armed and not self.guide and not self.resuming,
        )
        for key, period in (
            ("remaining_saving_today", remaining),
            ("planned_saving_tomorrow", tomorrow),
        ):
            if period["minutes"] and period["minutes"] == period["expected"]:
                data[key] = period["difference"]
        if start != self.last_slot or force:
            await self.work(
                self.db.append,
                [],
                ts,
                {k: v for k, v in data.items() if k not in ("schedule", "checks")},
            )
            self.last_slot = start
        self.async_set_updated_data(data)

    async def comparison_today(self, data, ts):
        day = int(
            dt_util.utc_from_timestamp(ts)
            .astimezone(self.tz)
            .replace(hour=0, minute=0, second=0, microsecond=0)
            .timestamp()
        )
        result = comparison.totals(await self.work(comparison.recorded, self.db, day, ts))
        for k in (
            "static_cost",
            "plan_cost",
            "vs_static",
            "comparison_minutes",
        ):
            data[k + "_today"] = result.get(k)

    async def save_comparison(self, ts, state, slot, base, row, mode, after, execution):
        if self.comparison_model and "static_cost" in row:
            await self.work(
                comparison.record,
                self.db,
                ts,
                self.tz,
                self.comparison_model,
                state,
                slot,
                base,
                row,
                mode,
                after if row["phase"] == "Coast" else None,
                execution,
            )

    async def apply(self, ts, obs, pol, data):
        """Final check after computing in executor, including concurrent manual edits."""
        cl = self.climate

        def authorized():
            return self.guide is not None if data.get("phase") == "Learning" else self.armed

        if (
            not self.master.enabled
            or not authorized()
            or self.mode not in ACTIVE
            or not self.cfg["allow_control"]
            or not cl
            or cl.state != "heat"
            or cl.attributes.get("temperature") != obs.target
            or not supports(pol, cl)
        ):
            await self.suspend("device changed")
            return
        if data.get("phase") == "Coast":
            if not await self.pause.begin(ts, obs, pol, data):
                if self.armed:
                    await self.suspend("pause conditions changed")
            return
        target = data["target"]
        if not pol.low <= target <= pol.high:
            await self.suspend("outside bounds")
            return
        if abs(target - obs.target) < 0.05:
            return
        reservations = self.reservations
        zone = self.entry.entry_id
        for key, (stamp, _) in list(reservations.items()):
            if stamp != ts // STEP:
                del reservations[key]
        if (
            target > obs.target
            and pol.load_limit
            and obs.probe > pol.low
            and not (obs.air is not None and pol.air_low is not None and obs.air < pol.air_low)
        ):
            reserved = sum(w for key, (_, w) in reservations.items() if key != zone)
            if obs.load is None or obs.load + reserved + pol.rated_w > pol.load_limit:
                data["action"] = "deferred by shared power limit"
                return
        original = self.owned["original"] if self.owned else obs.target
        pending = {"sent": target, "original": original}
        await self.work(self.db.save, "owned", pending)
        if (
            not self.master.enabled
            or not authorized()
            or self.climate is None
            or self.climate.state != "heat"
            or self.climate.attributes.get("temperature") != obs.target
        ):
            await self.work(self.db.save, "owned", self.owned)
            await self.suspend("device changed")
            return
        prior = self.owned
        self.owned = pending
        self.expected = target
        try:
            await self.call_target(target)
        except Exception:
            # A failed second call may leave the first owned setpoint in place.
            current = self.climate
            if current and current.attributes.get("temperature") == obs.target:
                self.owned = prior
                await self.work(self.db.save, "owned", prior)
            raise
        # The controller changed the target just after observing the probe.
        # Associate this interval with the new setting only if acknowledged.
        if self.climate and self.climate.attributes.get("temperature") == target:
            await self.work(self.db.append, [replace(obs, target=target)], ts)
        if target > obs.target:
            reservations[zone] = (ts // STEP, pol.rated_w)
        self.last_write = ts // STEP * STEP
