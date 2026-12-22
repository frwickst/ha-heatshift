"""Local admin view. No thermostat service calls or remote assets."""

import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import voluptuous as vol
from homeassistant.components import panel_custom
from homeassistant.components import websocket_api as ws
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from . import accounting, external, presence, relay
from .comparison import audit, forecast_check, recorded, totals
from .const import DOMAIN
from .dashboard import dashboard
from .energy import interval, rating, summary
from .house import KEYS, LIMITS, PREFERENCES, house, overrides, settings, validate_defaults
from .inputs import policy, supports
from .planner import Policy, Slot, base_for
from .runtime import master
from .thermal import number

_LOGGER = logging.getLogger(__name__)


def savings_forecast(now, tz, enabled, room):
    remaining, tomorrow = accounting.upcoming(
        now,
        tz,
        room["data"],
        enabled and room["armed"] and not room["guided"] and not room["resuming"],
    )
    return dict(remaining=remaining, tomorrow=tomorrow)


async def savings_summary(active, result, tz):
    now = result["now"]
    periods = accounting.dates(now, tz, 1)
    for z, room in zip(active, result["zones"], strict=True):
        (today,) = await z.work(accounting.page, z.db, periods)
        room["savings"] = dict(today=today, **savings_forecast(now, tz, result["enabled"], room))
    result["savings"] = {
        key: accounting.combine(room["savings"][key] for room in result["zones"])
        for key in ("today", "remaining", "tomorrow")
    }


@ws.websocket_command(
    {
        "type": DOMAIN + "/savings",
        vol.Optional("zone"): str,
        vol.Optional("days", default=7): vol.In([7, 30]),
        vol.Optional("until"): str,
    }
)
@ws.require_admin
@ws.async_response
async def savings_history(hass, connection, msg):
    """Fetch one date page without rebuilding temperature and whole-house charts."""
    active = zones(hass)
    if "zone" in msg:
        active = [z for z in active if z.entry.entry_id == msg["zone"]]
    if not active:
        connection.send_error(msg["id"], "not_found", "Room unavailable. Refresh and retry.")
        return
    tz = ZoneInfo(hass.config.time_zone)
    now = int(dt_util.utcnow().timestamp())
    count = msg.get("days", 7)
    today = datetime.fromtimestamp(now, tz).date()
    try:
        periods = accounting.dates(now, tz, count, msg.get("until"))
    except ValueError:
        connection.send_error(msg["id"], "invalid_date", "Choose a date in the last 400 days.")
        return
    try:
        rooms = [await z.work(accounting.page, z.db, periods) for z in active]
    except Exception:
        _LOGGER.exception("Could not read savings history")
        connection.send_error(msg["id"], "history_error", "Savings history unavailable.")
        return
    first = date.fromisoformat(periods[0][0])
    last = date.fromisoformat(periods[-1][0])
    result = dict(
        days=[
            dict(date=label, **accounting.combine(room[i] for room in rooms))
            for i, (label, _, _) in enumerate(periods)
        ],
        earlier=(first - timedelta(days=1)).isoformat() if (today - first).days < 399 else None,
        later=min(today, last + timedelta(days=count)).isoformat() if last < today else None,
        today=today.isoformat(),
        rooms=len(active),
    )
    if last == today:
        forecasts = [savings_forecast(now, tz, master(hass).enabled, detail(z)) for z in active]
        result["forecast"] = {
            key: accounting.combine(item[key] for item in forecasts)
            for key in ("remaining", "tomorrow")
        }
    connection.send_result(msg["id"], result)


def history(rows, start, end, source, p, ledger=None):
    ledger = ledger or {}
    samples = [interval(x, source, p, ledger) for x in rows if start <= x.ts < end]
    totals = summary(samples, start, end)
    step = 900 if end - start <= 86400 else 10800 if end - start <= 7 * 86400 else 43200
    buckets = {}
    for row in samples:
        buckets.setdefault(start + ((row["at"] - start) // step) * step, []).append(row)
    result = []
    for ts in range(start, end, step):
        group = buckets.get(ts, [])
        point = {"at": ts, "minutes": len(group) * 5}
        for key in ("cost", "energy", "outside", "probe", "air", "target", "price"):
            values = [r[key] for r in group if r[key] is not None]
            point[key] = (
                (sum(values) if key in ("cost", "energy", "outside") else sum(values) / len(values))
                if values
                else None
            )
        observed = [ledger[t] for t in range(ts, ts + step, 300) if t in ledger]
        if observed:
            point.update(
                runtime=sum(b["seconds"] for b in observed) / 60, tracked=5 * len(observed)
            )
            if step == 900:
                point["runs"] = [run for b in observed for run in b["runs"]]
                point["tracked_at"] = [t for t in range(ts, ts + step, 300) if t in ledger]
        result.append(point)
    return dict(points=result, totals=totals, step=step, start=start, end=end)


EDIT = {
    **LIMITS,
    "low": (4, 45),
    "base": (4, 45),
    "high": (4, 45),
    "air_low": (5, 35),
    "air_high": (5, 35),
    "no_late_boost": None,
}


def zones(hass):
    return [
        e.runtime_data
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.state == ConfigEntryState.LOADED and not e.runtime_data.closed
    ]


def detail(z):
    p = policy(z.cfg, z.climate) if z.climate else None
    return dict(
        away_target=base_for(p, Slot(0, 0, 0, 0, away=True), "balanced") if p else None,
        reduction_targets=[
            base_for(p, Slot(0, 0, 0, 0, away=True, away_drop=drop), "balanced")
            for drop in presence.REDUCTIONS
        ]
        if p
        else [],
        id=z.entry.entry_id,
        name=z.cfg["name"],
        kind=z.cfg["kind"],
        mode=z.mode,
        armed=z.armed,
        resuming=z.resuming,
        guided=dict(
            attempts=z.guide["attempts"], until=z.guide.get("last", 0) + 3600 if z.owned else None
        )
        if z.guide
        else None,
        current=number(z.climate.attributes.get("current_temperature"), -5, 60)
        if z.climate
        else None,
        cal=z.calibration,
        external=external.settings(z.cfg),
        thermostat=z.cfg["thermostat"],
        room_sensor=z.cfg.get("air"),
        occupancy_sensor=z.cfg.get("home"),
        air_on_change=bool(z.cfg.get("air") and z.cfg["air"] == z.cfg.get("air_on_change")),
        settings={k: z.cfg[k] for k in EDIT if k in z.cfg},
        data={**z.data, **z.observer.readings()},
        relay=z.observer.live(),
        relay_entity=er.async_get(z.hass).async_get_entity_id(
            "sensor", DOMAIN, f"{z.entry.entry_id}_relay_w"
        ),
        overrides=sorted(overrides(settings(z.entry))),
        step=p.step if p else 0.5,
    )


@ws.websocket_command(
    {
        "type": DOMAIN + "/overview",
        vol.Optional("zone"): str,
        vol.Optional("days", default=1): vol.In([1, 7, 30]),
    }
)
@ws.require_admin
@ws.async_response
async def overview(hass, connection, msg):
    active = zones(hass)
    now = int(dt_util.utcnow().timestamp()) // 300 * 300
    result = dict(
        enabled=master(hass).enabled,
        zones=[detail(z) for z in active],
        now=now,
        timezone=hass.config.time_zone,
    )
    shared = house(hass)
    if shared.values is not None:
        result["household"] = presence.household(hass, shared.presence, now)
        result["mode_defaults"] = shared.mode_defaults
        result["sources"] = shared.values
        result["appliances"] = shared.appliances
        result["observations"] = dict(
            config=shared.observations.config, latest=shared.observations.latest
        )
        result["defaults"] = shared.defaults
        result["factory"] = PREFERENCES
        result["limits"] = LIMITS
    if active:
        z = next((x for x in active if x.entry.entry_id == msg.get("zone")), active[0])
        days = msg["days"]
        p = Policy(**{k: z.cfg[k] for k in Policy.__dataclass_fields__ if k in z.cfg})
        view, rows = await dashboard(hass, shared, z, now, days, result["enabled"])
        result.update(view)
        result["forecast_check"] = await z.work(forecast_check, z.db, now)
        ledger = await z.work(z.db.relay_ledger, now - 86400 * days, now)
        result["history"] = await z.work(
            history, rows, now - 86400 * days, now, rating(z.cfg, z.calibration), p, ledger
        )
        graph = result["history"]
        graph["changes"] = await z.work(z.db.recent_changes, now)
        pairs = await z.work(recorded, z.db, graph["start"], now)
        graph["comparison"] = totals(pairs)
        audit_start = min(graph["start"], now - 14 * 86400)
        graph["observed"] = await z.work(
            audit,
            await z.work(recorded, z.db, audit_start, now),
            await z.work(z.db.relay_ledger, audit_start, now),
            graph["start"],
            now,
            rows,
        )
        graph["relay"] = relay.period(ledger, graph["start"], now)
        # Bucket by quarter start. Never add overlapping full forecasts.
        grouped = {}
        for stamp, entry in pairs:
            key = graph["start"] + ((stamp - graph["start"]) // graph["step"]) * graph["step"]
            grouped.setdefault(key, []).append((stamp, entry))
        for point in graph["points"]:
            point.update(totals(grouped.get(point["at"], [])))
        paused = await z.work(z.db.pause_times, now, days)
        for point in result["history"]["points"]:
            point["pause_minutes"] = sum(
                5
                for t in range(point["at"], point["at"] + result["history"]["step"], 300)
                if t in paused and t < now
            )
        result["selected"] = z.entry.entry_id
        try:
            await savings_summary(active, result, ZoneInfo(hass.config.time_zone))
        except Exception:
            _LOGGER.exception("Daily comparison unavailable")
            for room in result["zones"]:
                room.pop("savings", None)
    connection.send_result(msg["id"], result)


@ws.websocket_command(
    {
        "type": DOMAIN + "/tune",
        vol.Required("zone"): str,
        vol.Required("settings"): dict,
        vol.Required("original"): dict,
        vol.Optional("external"): dict,
        vol.Optional("previous_external"): dict,
        vol.Optional("air_on_change"): bool,
        vol.Optional("room_sensor"): str,
        vol.Optional("savings"): bool,
        vol.Optional("original_mode"): str,
    }
)
@ws.require_admin
@ws.async_response
async def tune(hass, connection, msg):
    z = next((x for x in zones(hass) if x.entry.entry_id == msg["zone"]), None)

    def fail(reason):
        connection.send_error(msg["id"], "invalid_settings", reason)

    if not z:
        return fail("Zone unavailable. Refresh this page.")
    async with z.lock:
        if house(hass).updating or z.requested or z.owned or z.pause.record or z.closed:
            return fail("Disarm the zone and wait for restoration before editing.")
        values = msg["settings"]
        current = detail(z)["settings"]
        if msg["original"] != current or values.keys() != current.keys():
            return fail("Settings changed. Refresh and try again.")
        if any(
            type(v) not in (int, float) or number(v, *EDIT[k]) is None
            for k, v in values.items()
            if k != "no_late_boost"
        ):
            return fail("Check all numeric limits.")
        cfg = {**z.cfg, **values}
        if "savings" in msg and msg.get("original_mode") != z.mode:
            return fail("Profile changed. Refresh and try again.")
        try:
            validate_defaults({k: cfg[k] for k in PREFERENCES})
        except ValueError as exc:
            return fail(str(exc))
        if msg.get("savings"):
            if cfg["kind"] == "floor" and not cfg.get("air"):
                return fail("Connect a room air sensor in Settings before selecting Savings.")
            lo, hi = (
                (cfg["air_low"], cfg["air_high"])
                if cfg["kind"] == "floor"
                else (cfg["low"], cfg["high"])
            )
            if not lo <= cfg["ideal"] <= hi:
                return fail("Your ideal temperature must fit within the existing room limits.")
        if not z.climate or not supports(policy(cfg, z.climate), z.climate):
            return fail(
                "Keep at least one thermostat step on either side of the usual target and check the air limits."
            )
        previous = external.settings(z.cfg)
        source = msg.get("external", previous)
        if "external" in msg and msg.get("previous_external") != previous:
            return fail("Heat source changed. Refresh and try again.")
        if source != previous:
            try:
                external.validate(hass, cfg, source)
            except ValueError as exc:
                return fail(str(exc))
            cfg.update(source)
        shared = house(hass)
        local = shared.local({**settings(z.entry), **values, **source})
        if "air_on_change" in msg:
            if not cfg.get("air") or msg.get("room_sensor") != cfg["air"]:
                return fail("Room sensor changed. Refresh and try again.")
            binding = cfg["air"] if msg["air_on_change"] else None
            if binding != cfg.get("air_on_change"):
                local["air_on_change"] = cfg["air_on_change"] = binding
                z.air_history = z.last_train = z.response_key = None
        local["overrides"] = [k for k in PREFERENCES if cfg[k] != shared.defaults[k]]
        hass.config_entries.async_update_entry(z.entry, options=local)
        z.cfg = cfg
        if source != previous:
            updated = external.Source(cfg)
            if updated.config != z.external.config:
                z.external = updated
                z.last_train = z.response_key = None
            else:
                z.external.drying = updated.drying
        if "savings" in msg and msg["savings"] != (z.mode == "savings"):
            z.mode = "savings" if msg["savings"] else "advisory"
            await z.work(z.db.save, "mode", z.mode)
    await z.tick(force=True)
    connection.send_result(msg["id"], True)


@ws.websocket_command({"type": DOMAIN + "/master", vol.Required("enabled"): bool})
@ws.require_admin
@ws.async_response
async def set_master(hass, connection, msg):
    await master(hass).set_enabled(msg["enabled"])
    connection.send_result(msg["id"], master(hass).enabled)


@ws.websocket_command(
    {
        "type": DOMAIN + "/source",
        vol.Required("key"): vol.In(KEYS),
        vol.Required("entity_id"): vol.Any(None, str),
        vol.Required("previous"): vol.Any(None, str),
    }
)
@ws.require_admin
@ws.async_response
async def set_source(hass, connection, msg):
    shared = house(hass)
    if shared.values is None:
        connection.send_error(msg["id"], "no_zone", "Add a zone first.")
        return
    try:
        await shared.change(msg["key"], msg["entity_id"], msg["previous"])
    except ValueError as exc:
        connection.send_error(msg["id"], "invalid_source", str(exc))
        return
    connection.send_result(msg["id"], True)


@ws.websocket_command(
    {"type": DOMAIN + "/defaults", vol.Required("settings"): dict, vol.Required("original"): dict}
)
@ws.require_admin
@ws.async_response
async def set_defaults(hass, connection, msg):
    try:
        await house(hass).set_defaults(msg["settings"], msg["original"])
    except ValueError as exc:
        connection.send_error(msg["id"], "invalid_settings", str(exc))
        return
    connection.send_result(msg["id"], True)


@ws.websocket_command(
    {"type": DOMAIN + "/guided_learning", vol.Required("zone"): str, vol.Required("enabled"): bool}
)
@ws.require_admin
@ws.async_response
async def guided_learning(hass, connection, msg):
    zone = next((x for x in zones(hass) if x.entry.entry_id == msg["zone"]), None)
    try:
        if not zone:
            raise ValueError("Zone unavailable.")
        if msg["enabled"]:
            await zone.enroll()
        elif zone.guide:
            await zone.change(arm=False)
        else:
            raise ValueError("Guided learning has already ended. Refresh the zone.")
    except ValueError as exc:
        connection.send_error(msg["id"], "invalid_settings", str(exc))
        return
    connection.send_result(msg["id"], True)


@ws.websocket_command(
    {
        "type": DOMAIN + "/appliances",
        vol.Required("previous"): list,
        vol.Required("items"): [
            {
                vol.Required("meter"): str,
                vol.Required("start"): str,
                vol.Required("watts"): int,
                vol.Required("minutes"): int,
            }
        ],
    }
)
@ws.require_admin
@ws.async_response
async def set_appliances(hass, connection, msg):
    from .household import validate

    shared = house(hass)
    async with shared.lock:
        if shared.values is None or shared.appliances != msg["previous"]:
            connection.send_error(msg["id"], "stale", "Refresh the settings and try again.")
            return
        try:
            validate(
                hass,
                msg["items"],
                {
                    shared.values.get("load"),
                    *(z.cfg.get(key) for z in zones(hass) for key in ("load", "meter")),
                    *(z.observer.ids.get("power") for z in zones(hass)),
                },
            )
        except ValueError as exc:
            connection.send_error(msg["id"], "invalid_settings", str(exc))
            return
        await shared.save(appliances=msg["items"])
        shared.appliances = msg["items"]
    connection.send_result(msg["id"], True)


@ws.websocket_command(
    {
        "type": DOMAIN + "/mode_defaults",
        vol.Required("previous"): dict,
        vol.Required("settings"): dict,
    }
)
@ws.require_admin
@ws.async_response
async def set_mode_defaults(hass, connection, msg):
    shared = house(hass)
    async with shared.lock:
        if shared.values is None or msg["previous"] != shared.mode_defaults:
            connection.send_error(msg["id"], "stale", "Mode defaults changed. Refresh and retry.")
            return
        values = msg["settings"]
        try:
            presence.validate_modes(values)
        except ValueError as exc:
            connection.send_error(msg["id"], "invalid_settings", str(exc))
            return
        await shared.save(mode_defaults=values)
        shared.mode_defaults = values.copy()
    connection.send_result(msg["id"], True)


@ws.websocket_command(
    {
        "type": DOMAIN + "/presence",
        vol.Optional("mode_defaults"): dict,
        vol.Required("previous"): dict,
        vol.Required("settings"): dict,
    }
)
@ws.require_admin
@ws.async_response
async def set_presence(hass, connection, msg):
    shared = house(hass)
    async with shared.lock:
        now = int(dt_util.utcnow().timestamp())
        if shared.values is None or msg["previous"] != presence.current(shared.presence, now):
            connection.send_error(msg["id"], "stale", "Household mode changed. Refresh and retry.")
            return
        if msg.get("mode_defaults", presence.MODE_DEFAULTS) != shared.mode_defaults:
            connection.send_error(
                msg["id"], "stale", "Mode defaults changed. Refresh and review the new targets."
            )
            return
        try:
            plan = presence.configure(
                msg["settings"], now, ZoneInfo(hass.config.time_zone), shared.mode_defaults
            )
        except ValueError as exc:
            connection.send_error(msg["id"], "invalid_settings", str(exc))
            return
        await shared.save(presence=plan)
        shared.presence = plan
    connection.send_result(msg["id"], True)


@ws.websocket_command(
    {
        "type": DOMAIN + "/observations",
        vol.Required("previous"): dict,
        vol.Required("config"): {str: str},
    }
)
@ws.require_admin
@ws.async_response
async def set_observations(hass, connection, msg):
    from .observations import validate

    shared = house(hass)
    obs = shared.observations
    async with shared.lock, obs.lock:
        if shared.values is None or obs.config != msg["previous"]:
            connection.send_error(msg["id"], "stale", "Refresh sources and try again.")
            return
        cfg = msg["config"]
        try:
            validate(hass, cfg)
        except ValueError as exc:
            connection.send_error(msg["id"], "invalid_settings", str(exc))
            return
        await shared.save(observations=cfg)
        obs.config, obs.latest = cfg, None
    await obs.capture(shared, master(hass))
    connection.send_result(msg["id"], dict(config=cfg, latest=obs.latest))


@ws.websocket_command(
    {
        "type": DOMAIN + "/observation_history",
        vol.Optional("until"): int,
        vol.Optional("days", default=1): vol.All(int, vol.Range(min=1, max=7)),
    }
)
@ws.require_admin
@ws.async_response
async def observation_history(hass, connection, msg):
    obs = house(hass).observations
    end = msg.get("until", int(dt_util.utcnow().timestamp()) + 1)
    async with obs.lock:
        rows = (
            await hass.async_add_executor_job(
                obs.history, obs.config, end - msg["days"] * 86400, end
            )
            if obs.config
            else []
        )
        connection.send_result(msg["id"], dict(config=obs.config, rows=rows))


async def setup_panel(hass):
    for handler in (
        overview,
        savings_history,
        tune,
        set_master,
        set_source,
        set_defaults,
        guided_learning,
        set_appliances,
        set_observations,
        observation_history,
        set_mode_defaults,
        set_presence,
    ):
        ws.async_register_command(hass, handler)
    await panel_custom.async_register_panel(
        hass,
        "heatshift",
        "heatshift-panel",
        sidebar_title="HeatShift",
        sidebar_icon="mdi:heating-coil",
        module_url="/heatshift-assets/heating-panel.js?v=1.20.0",
        require_admin=True,
    )
