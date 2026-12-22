"""Read-only floor relay diagnostics. Independent of controller and actuator policy."""

import logging
from datetime import UTC, datetime

from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event, async_track_utc_time_change
from homeassistant.util import dt as dt_util

from . import accounting, comparison, relay
from .energy import daily, rating
from .inputs import power
from .planner import Policy
from .thermal import number

_LOGGER = logging.getLogger(__name__)


def companions(hass, thermostat):
    """Use only unambiguous companions on the same physical device."""
    registry = er.async_get(hass)
    entry = registry.async_get(thermostat)
    if not entry or not entry.device_id:
        return {}
    siblings = er.async_entries_for_device(registry, entry.device_id)
    if sum(s.domain == "climate" for s in siblings) != 1:
        return {}
    result = {}
    for name, domain in (
        ("fixed_load_demand", "number"),
        ("power", "sensor"),
        ("energy", "sensor"),
    ):
        candidates = [
            s.entity_id
            for s in siblings
            if s.domain == domain
            and not s.disabled
            and (
                s.translation_key == name
                or s.entity_id.endswith("_" + name)
                or "_" + name + "_zigbee2mqtt" in s.unique_id
            )
        ]
        if len(candidates) == 1:
            result[name] = candidates[0]
    return result


def action(state):
    if not state:
        return None
    if state.state == "off":
        return False
    if state.state != "heat":
        return None
    return {"idle": False, "heating": True, "off": False}.get(state.attributes.get("hvac_action"))


def recorder(hass, ids, start, end):
    from homeassistant.components.recorder.history import get_significant_states

    def series(keys, begin):
        if not keys:
            return {}
        return get_significant_states(
            hass,
            datetime.fromtimestamp(begin, UTC),
            datetime.fromtimestamp(end, UTC),
            keys,
            significant_changes_only=False,
        )

    history = series([v for k, v in ids.items() if k != "meter"], start)
    if ids.get("meter"):
        history.update(series([ids["meter"]], max(start, end - 4500)))

    def samples(k, convert):
        # Some Recorder backends keep the original timestamp of the seed state.
        return [
            (max(start, s.last_updated.timestamp()), convert(s))
            for s in history.get(ids.get(k), ())
        ]

    return dict(
        climates=samples("climate", action),
        targets=samples(
            "climate",
            lambda s: number(s.attributes.get("temperature")) if s.state == "heat" else None,
        ),
        settings=samples("fixed_load_demand", power),
        powers=samples("power", power),
        phase=samples("meter", power),
        counter=samples(
            "energy",
            lambda s: number(s.state, 0)
            if s.attributes.get("unit_of_measurement") == "kWh"
            else None,
        ),
    )


def aggregate(db, end, tz, ids, nominal, controls, raw, begin, cfg, source, clean=None):
    """Use only closed blocks. A later calibration cannot rewrite past energy."""
    manual = cfg.get("rated_w")
    rows = db.samples(end, 14)
    settings = raw["settings"]
    powers = raw["powers"]
    if "fixed_load_demand" in ids:
        settings = [(begin, None), *settings]
    if "power" in ids:
        powers = [(begin, None), *powers]
    events = relay.signals(raw["climates"], settings, powers, nominal)
    key = f"{ids.get('meter')}:{nominal}"
    pairs = relay.matches(events, raw["phase"], nominal)
    cycles = db.relay_cycles(key, [(t, w) for t, w in pairs if t + 22 <= end], end)
    cal = relay.estimate(cycles, nominal)
    watts = manual or cal["watts"] or nominal
    blocks = relay.blocks(events, begin, end, rows, nominal, controls, raw["targets"])
    # Apply independent validation prospectively, never to the cycle being tested.
    if not manual and cycles:
        t = end - 300
        prior = relay.estimate([(stamp, w) for stamp, w in cycles if stamp + 22 <= t], nominal)
        if t in blocks and prior["watts"]:
            b = blocks[t]
            b["watts"] = prior["watts"]
            b["energy"] *= b["watts"] / nominal
            if b["cost"] is not None:
                b["cost"] *= b["watts"] / nominal
    if cfg.get("kind") == "room":
        # A room thermostat may be modulating. Only count future blocks after
        # independent, paired power steps on the configured circuit.
        validated = relay.estimate([(t, w) for t, w in cycles if t + 22 <= end - 300], nominal)
        blocks = {t: b for t, b in blocks.items() if validated["watts"] and t == end - 300}
    db.save_relay(blocks)
    ledger = db.relay_ledger(end - 14 * 86400, end)
    midnight = datetime.fromtimestamp(end, tz).replace(hour=0, minute=0, second=0, microsecond=0)
    today = int(midnight.timestamp())
    periods = db.relay_periods(
        dict(
            today=today,
            month=int(midnight.replace(day=1).timestamp()),
            year=int(midnight.replace(day=1, month=1).timestamp()),
        ),
        end,
    )
    counter = [v for t, v in raw["counter"]]
    # The cumulative counter can be delayed or reset. Only compare matching windows.
    window = relay.period(ledger, begin, end)
    delta = (
        counter[-1] - counter[0]
        if len(counter) > 1
        and None not in counter
        and all(a <= b for a, b in zip(counter, counter[1:]))
        else None
    )
    policy = Policy(**{k: cfg[k] for k in Policy.__dataclass_fields__ if k in cfg})
    totals = daily(rows, end, tz, source, policy, ledger)
    pairs = comparison.recorded(db, end - 14 * 86400, end)
    estimate = accounting.completed(pairs, ledger, today, end // 900 * 900)
    totals.update(
        estimated_saving_today=estimate["difference"], estimated_minutes_today=estimate["minutes"]
    )
    training = rows if clean is None else [r for r in rows if r.ts in clean]
    return dict(
        periods=periods,
        calibration=cal,
        rated=watts,
        nominal=nominal,
        meter=ids.get("meter"),
        counter_delta=delta,
        counter_hours=(end - begin) / 3600,
        counter_estimate=window.get("energy") if window["minutes"] * 60 == end - begin else None,
        through=end,
        comparison=comparison.audit(pairs, ledger, today, end, rows),
        response=relay.response(ledger, training, cfg["low"])
        if training and training[-1].ts == end
        else {},
        confirmed=any(b["seconds"] for t, b in ledger.items() if t >= end - 10800),
        recent=ledger.get(end - 300),
    ), totals


class Observer:
    def __init__(self, zone):
        self.z = zone
        self.ids = {}
        self.report = {}
        self.today = {}
        self.controls = {}
        self.remove = []
        self.task = None
        self.start_time = 0

    def stop(self):
        for unsubscribe in self.remove:
            unsubscribe()
        self.remove.clear()
        if self.task:
            self.task.cancel()
        self.task = None
        self.controls.clear()
        self.report = {}
        self.today = {}

    def start(self):
        z = self.z
        if (
            (z.cfg["kind"] != "floor" and not (z.cfg["kind"] == "room" and z.cfg.get("rated_w")))
            or z.cfg.get("meter")
            or self.remove
        ):
            return
        try:
            self.ids = companions(z.hass, z.cfg["thermostat"])
            self.ids["climate"] = z.cfg["thermostat"]
            self.start_time = int(dt_util.utcnow().timestamp())
            self.remove.append(
                async_track_state_change_event(z.hass, list(self.ids.values()), self.changed)
            )
            self.remove.append(
                async_track_utc_time_change(
                    z.hass, self.schedule, minute=list(range(0, 60, 5)), second=40
                )
            )
            self.schedule(dt_util.utcnow())
        except Exception:
            self.stop()
            _LOGGER.warning("Relay observation unavailable", exc_info=True)

    def nominal(self):
        z = self.z
        fixed = self.ids.get("fixed_load_demand")
        w = power(z.hass.states.get(fixed)) if fixed else None
        if fixed and not number(w, 10, 50000):
            return None
        return number(z.cfg.get("rated_w") or w or (z.calibration or {}).get("watts"), 10, 50000)

    def live(self):
        if not self.remove or not self.z.master.enabled:
            return {}
        watts = self.nominal()
        z = self.z
        active = action(z.climate)
        if (
            not watts
            or not z.climate
            or (dt_util.utcnow() - z.climate.last_updated).total_seconds() > 10800
        ):
            active = None
        elif "power" in self.ids:
            seen = power(z.hass.states.get(self.ids["power"]))
            if seen is None or abs(seen - (watts if active else 0)) > max(2, watts * 0.15):
                active = None
        # Do not keep yesterday's totals or a stale idle signal during an outage.
        report = self.report
        if report and dt_util.utcnow().timestamp() - report["through"] > 600:
            report = {}
        if z.cfg["kind"] == "room" and not report.get("calibration", {}).get("watts"):
            active = None
        if active is False and z.climate and z.climate.state != "off":
            recent = report.get("recent")
            if not report.get("confirmed") or (not recent and z.data.get("demand_pct")):
                active = None
        rated = report.get("rated") if report.get("nominal") == watts else watts
        return dict(
            report,
            state="Heating" if active else "Idle" if active is False else "Unknown",
            watts=(rated if active else 0) if active is not None else None,
        )

    @callback
    def changed(self, event):
        if not self.z.hass.is_stopping:
            self.z.async_update_listeners()

    @callback
    def schedule(self, now):
        if self.task and not self.task.done():
            return
        self.task = self.z.hass.async_create_background_task(
            self.update(int(now.timestamp()) // 300 * 300), "HeatShift relay accounting"
        )

    async def update(self, end):
        z = self.z
        try:
            nominal = self.nominal()
            if not nominal or "recorder" not in z.hass.config.components:
                return
            from homeassistant.components.recorder import get_instance

            ids = self.ids.copy()
            if meter := (z.calibration or {}).get("meter") or z.cfg.get("load"):
                ids["meter"] = meter
            begin = end - (10800 if self.report else 86400)
            if not z.cfg["bootstrap"]:
                begin = max(begin, ((self.start_time + 299) // 300) * 300)
            if begin >= end:
                return
            raw = await get_instance(z.hass).async_add_executor_job(
                recorder, z.hass, ids, begin, end
            )
            report, today = await z.work(
                aggregate,
                z.db,
                end,
                z.tz,
                ids,
                nominal,
                dict(self.controls),
                raw,
                begin,
                z.cfg.copy(),
                rating(z.cfg, z.calibration),
                z.external.clean.copy() if z.external.entity else None,
            )
            self.report = report
            self.today = today
            z.async_update_listeners()
        except Exception:
            _LOGGER.warning("Relay history unavailable. Keeping demand estimates", exc_info=True)

    def readings(self):
        live = self.live()
        if not live:
            return {}
        values = {}
        # Keep the last complete report while the recorder commits the next block.
        through = live.get("through")
        sample = self.z.last_sample
        if (
            through is not None
            and sample is not None
            and 0 <= sample - through <= 300
            and (
                datetime.fromtimestamp(through, self.z.tz).date()
                == datetime.fromtimestamp(sample, self.z.tz).date()
            )
        ):
            values.update(self.today)
        if live["watts"] is not None:
            price = self.z.data.get("price")
            values.update(
                power_method="Relay estimate",
                circuit_w=live.get("rated") or self.nominal(),
                heating_w=live["watts"],
                cost_rate=live["watts"] * price / 1000 if price is not None else None,
            )
        values.update(
            relay_state=live["state"],
            relay_w=live["watts"],
            relay_rating=live.get("rated"),
            relay_pairs=live.get("calibration", {}).get("pairs"),
        )
        for group in ("comparison", "response"):
            for name, v in live.get(group, {}).items():
                if not isinstance(v, (dict, list)):
                    values[f"relay_{name}"] = v
        for period, row in live.get("periods", {}).items():
            for name, v in row.items():
                values[f"relay_{name}_{period}"] = v
        return values
