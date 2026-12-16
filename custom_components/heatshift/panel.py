"""Local admin view. No thermostat service calls or remote assets."""

import voluptuous as vol
from homeassistant.components import panel_custom
from homeassistant.components import websocket_api as ws
from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import dt as dt_util

from .comparison import recorded, totals
from .const import DOMAIN
from .energy import interval, rating, summary
from .house import KEYS, house, settings
from .inputs import policy, supports
from .planner import Policy
from .runtime import master
from .thermal import number


def history(rows, start, end, source, p):
    samples = [interval(x, source, p) for x in rows if start <= x.ts < end]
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
        result.append(point)
    return dict(points=result, totals=totals, step=step, start=start, end=end)


EDIT = {
    "pause_limit": (0, 120),
    "pause_buffer": (0.1, 2.0),
    "pause_cents": (0, 100),
    "ideal": (17, 30),
    "normal_min": (17, 30),
    "normal_max": (17, 30),
    "mild_min": (17, 30),
    "deep_min": (17, 30),
    "boost_max": (17, 30),
    "mild_eur": (0, 100),
    "deep_eur": (0, 100),
    "peak_margin": (0, 100),
    "low": (4, 45),
    "base": (4, 45),
    "high": (4, 45),
    "spread": (0, 100),
    "air_low": (5, 35),
    "air_high": (5, 35),
}


def zones(hass):
    return [
        e.runtime_data
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.state == ConfigEntryState.LOADED and not e.runtime_data.closed
    ]


def detail(z):
    return dict(
        id=z.entry.entry_id,
        name=z.cfg["name"],
        kind=z.cfg["kind"],
        mode=z.mode,
        armed=z.armed,
        cal=z.calibration,
        settings={k: z.cfg[k] for k in EDIT if k in z.cfg},
        data=z.data,
        step=policy(z.cfg, z.climate).step if z.climate else 0.5,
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
        result["sources"] = shared.values
    if active and result["enabled"]:
        z = next((x for x in active if x.entry.entry_id == msg.get("zone")), active[0])
        days = msg["days"]
        p = Policy(**{k: z.cfg[k] for k in Policy.__dataclass_fields__ if k in z.cfg})
        rows = await z.work(z.db.samples, now, days)
        result["history"] = await z.work(
            history, rows, now - 86400 * days, now, rating(z.cfg, z.calibration), p
        )
        graph = result["history"]
        pairs = await z.work(recorded, z.db, graph["start"], now)
        graph["comparison"] = totals(pairs)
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
    connection.send_result(msg["id"], result)


@ws.websocket_command(
    {
        "type": DOMAIN + "/tune",
        vol.Required("zone"): str,
        vol.Required("settings"): dict,
        vol.Required("original"): dict,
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
        if z.armed or z.owned or z.pause.record or z.closed:
            return fail("Disarm the zone and wait for restoration before editing.")
        values = msg["settings"]
        current = detail(z)["settings"]
        if msg["original"] != current or values.keys() != current.keys():
            return fail("Settings changed. Refresh and try again.")
        if any(
            type(v) not in (int, float) or number(v, *EDIT[k]) is None for k, v in values.items()
        ):
            return fail("Check all numeric limits.")
        cfg = {**z.cfg, **values}
        if "savings" in msg and msg.get("original_mode") != z.mode:
            return fail("Profile changed. Refresh and try again.")
        if not (
            cfg["deep_min"]
            <= cfg["mild_min"]
            <= cfg["normal_min"]
            < cfg["ideal"]
            < cfg["normal_max"]
            <= cfg["boost_max"]
            and cfg["mild_eur"] <= cfg["deep_eur"]
        ):
            return fail(
                "Order the temperature limits from coolest to warmest. Deep cooling must require at least as much saving as mild cooling."
            )
        if cfg["pause_limit"] % 15:
            return fail("Use a multiple of 15 minutes for the pause limit.")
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
        hass.config_entries.async_update_entry(
            z.entry, options=house(hass).local({**settings(z.entry), **values})
        )
        z.cfg = cfg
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


async def setup_panel(hass):
    for handler in (overview, tune, set_master, set_source):
        ws.async_register_command(hass, handler)
    await panel_custom.async_register_panel(
        hass,
        "heatshift",
        "heatshift-panel",
        sidebar_title="HeatShift",
        sidebar_icon="mdi:heating-coil",
        module_url="/heatshift-assets/heating-panel.js?v=1.7.1",
        require_admin=True,
    )
