"""Read-only panel projections. No controller writes, service calls or journal imports."""

import asyncio
import logging
from collections import defaultdict
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from statistics import mean, median

from . import comparison, external, presence
from .energy import daily, priced, projection, rating
from .household import breakdown
from .inputs import backfill, policy, power, quote_map, read, supports
from .planner import make_slots
from .runtime import at_night, learn, master
from .savings import readiness, review_required
from .thermal import STEP, initial, number

_LOGGER = logging.getLogger(__name__)


def boundaries(now, tz):
    today = datetime.fromtimestamp(now, tz).replace(hour=0, minute=0, second=0, microsecond=0)
    return [int((today + timedelta(days=i)).timestamp()) for i in range(3)]


def price_days(quotes, now, tz):
    """Show available prices for two local days, preserving the actual quarter boundaries."""
    start, end, stop = boundaries(now, tz)
    return [
        [dict(at=t, price=quotes.get(t)) for t in range(a, b, STEP)]
        for a, b in ((start, end), (end, stop))
    ]


def load_profile(readings, now, tz, quotes=None, split=None):
    """Use completed 5-minute means and prior days at the same local time, once each."""
    start, end, stop = boundaries(now, tz)
    first_day = datetime.fromtimestamp(start, tz).date() - timedelta(days=7)
    past = defaultdict(list)
    prices = quotes or {}
    for t, watts in readings.items():
        if t < start:
            local = datetime.fromtimestamp(t, tz)
            if local.date() >= first_day:
                past[(local.date(), local.hour, local.fold)].append(max(0, watts))
    hourly = defaultdict(list)
    for (_, hour, _), values in past.items():
        if len(values) >= 10:
            hourly[hour].append(mean(values))
    typical = {hour: median(values) for hour, values in hourly.items()}
    split = split or {}
    today = _day(readings, now, tz, prices, typical, start, end, split)
    today["tomorrow"] = _day(readings, now, tz, prices, typical, end, stop, split)
    return today


def _day(readings, now, tz, prices, typical, start, end, split):
    """Bill each five-minute block at its published quarter price."""
    bars = []
    known = predicted = missing = 0
    parts = defaultdict(float)
    for t in range(start, end, 300):
        if not (t - start) % 3600:
            typical_w = typical.get(datetime.fromtimestamp(t, tz).hour)
            bars.append(
                dict(
                    at=t,
                    actual=0.0,
                    forecast=0.0,
                    missing=0,
                    cost=0.0,
                    recorded_minutes=0,
                    prediction=None if typical_w is None else typical_w / 1000,
                )
            )
        slot = bars[-1]
        if t + 300 <= now and t in readings:
            watts = max(0, readings[t])
            slot["actual"] += watts / 12000
            slot["recorded_minutes"] += 5
            known += 1
        elif t in split:
            watts = sum(split[t].values())
            slot["forecast"] += watts / 12000
            slot["split"] = slot.get("split", 0) + 5
            for key, w in split[t].items():
                parts[key] += w / 12000
            predicted += 1
        elif (estimate := typical.get(datetime.fromtimestamp(t, tz).hour)) is not None:
            watts = estimate
            slot["forecast"] += watts / 12000
            predicted += 1
        else:
            slot["missing"] += 5
            slot["cost"] = None
            missing += 1
            continue
        price = prices.get(t // STEP * STEP)
        if price is None:
            slot["cost"] = None
        elif slot["cost"] is not None:
            slot["cost"] += watts / 12000 * price / 100
    for bar in bars:
        if bar.get("split") and bar["at"] >= now and not bar["missing"]:
            bar["prediction"] = bar["forecast"]
    used = sum(b["actual"] for b in bars)
    estimate = sum(b["forecast"] for b in bars)
    return dict(
        hours=bars,
        components=dict(parts),
        split_minutes=sum(b.get("split", 0) for b in bars),
        projected_cost=sum(b["cost"] for b in bars)
        if all(b["cost"] is not None for b in bars)
        else None,
        used=used if known else None,
        projected=used + estimate if not missing else None,
        estimated=estimate if predicted else None,
        measured_minutes=known * 5,
        missing_minutes=missing * 5,
        gap_minutes=max(0, min(now, end) - start) // 300 * 5 - known * 5,
    )


async def attach_predictions(shared, load, profile, now, tz, enabled):
    """Freeze the last prediction made before an hour begins, independently of billing."""
    if not load:
        return
    key = f"{load}|{tz}"
    async with shared.prediction_lock:
        if shared.predictions is None:
            shared.predictions = await shared.prediction_store.async_load() or {}
        start = profile["hours"][0]["at"]
        saved = {
            k: {t: v for t, v in values.items() if int(t) >= start}
            for k, values in shared.predictions.items()
        }
        series = saved.setdefault(key, {})
        for day in (profile, profile["tomorrow"]):
            for bar in day["hours"]:
                at = str(bar["at"])
                if bar["at"] > now:
                    if enabled and bar["prediction"] is not None:
                        series[at] = bar["prediction"]
                elif at in series:
                    bar.update(prediction=series[at], prediction_source="saved")
                elif bar["prediction"] is not None:
                    bar["prediction_source"] = "reconstructed"
        saved = {k: v for k, v in saved.items() if v}
        if enabled and saved != shared.predictions:
            await shared.prediction_store.async_save(saved)
            shared.predictions = saved


async def capture_predictions(hass, shared, gate, when):
    """Keep predictions when nobody has the dashboard open."""
    now = int(when.timestamp()) // 300 * 300
    for load, tz in {
        (z.cfg["load"], z.tz) for z in gate.zones if z.cfg.get("load") and not z.closed
    }:
        if not gate.enabled:
            return
        readings = await snapshot(hass, shared, "load", (load, now), power_means, load, now, tz)
        if readings and gate.enabled and gate.zones:
            split, _ = await breakdown(hass, shared, gate, load, readings, now, tz)
            await attach_predictions(
                shared, load, load_profile(readings, now, tz, split=split), now, tz, gate.enabled
            )


def power_means(hass, entity, now, zone):
    from homeassistant.components.recorder.statistics import statistics_during_period

    start = boundaries(now, zone)[0]
    rows = statistics_during_period(
        hass,
        (datetime.fromtimestamp(start, zone) - timedelta(days=7)).astimezone(UTC),
        datetime.fromtimestamp(now, UTC),
        {entity},
        "5minute",
        {"power": "W"},
        {"mean"},
    )
    return {
        int(r["start"]): w
        for r in rows.get(entity, [])
        if r["start"] + 300 <= now and (w := number(r.get("mean"), -100000, 100000)) is not None
    }


async def snapshot(hass, owner, key, stamp, func, *args):
    """Bound Recorder work to one query per source and time bucket across viewers."""
    if "recorder" not in hass.config.components:
        return None
    from homeassistant.components.recorder import get_instance

    if not hasattr(owner, "panel_cache"):
        owner.panel_cache = {}
    lock, _, _ = owner.panel_cache.setdefault(key, (asyncio.Lock(), None, None))
    async with lock:
        _, saved, rows = owner.panel_cache[key]
        if saved != stamp:
            try:
                rows = await get_instance(hass).async_add_executor_job(func, hass, *args)
            except Exception:
                _LOGGER.warning("Panel history unavailable for %s", key, exc_info=True)
                rows = None
            owner.panel_cache[key] = (lock, stamp, rows)
        return rows


def simulate(cfg, climate, obs, rows, quotes, tz, cal, mode, source=None, context=None):
    """An ephemeral setpoint simulation, without controller or pause side effects."""
    p = policy(cfg, climate)
    ts = obs.ts
    data = dict(
        probe=obs.probe,
        air=obs.air,
        price=obs.price,
        power_method=rating(cfg, cal)[0],
        **daily(rows, ts, tz, rating(cfg, cal), p),
    )
    guard = bool(p.load_limit and (obs.load is None or obs.load > p.load_limit))
    slots = make_slots(
        ts // STEP * STEP, quotes, obs.outside, tz, away=obs.home is False, guard=guard
    )
    if cfg["night_drop"]:
        slots = [
            replace(x, setback=cfg["night_drop"])
            if at_night(x.hour, cfg["night_start"], cfg["night_end"])
            else x
            for x in slots
        ]
    source = source or external.Source(cfg)
    slots = presence.apply(slots, context, bool(cfg.get("home")))
    slots = source.slots(slots)
    model, v = learn([r for r in rows if source.allowed(r.ts)], p.rated_w)
    if source.entity:
        source.estimate(rows, model if v.ready else None)
        data.update(source.data)
    data.update(
        horizon=len(slots),
        model_samples=model.count if model else 0,
        validation_count=v.count,
        error=v.mae,
        persistence=v.persistence,
    )
    if not supports(p, climate):
        reason = "check thermostat limits"
    elif not model or not v.ready:
        reason = "waiting for reliable temperature history"
    elif cfg.get("air") and not v.room_ready:
        reason = "room model uncertain"
    elif len(slots) < 8:
        reason = "need two hours of prices"
    elif p.load_limit and obs.load is None:
        reason = "power sensor unavailable"
    else:
        model = priced(model, cfg, cal)
        if (model.source == "meter" and obs.watts is None) or (
            model.source == "demand" and obs.demand is None
        ):
            model = replace(model, kw=0, scale=1)
        state = initial(obs, next((r for r in reversed(rows) if r.ts == ts - STEP), None))
        profile = (
            mode if mode in ("comfort", "balanced", "economy", "away", "savings") else "balanced"
        )
        if profile == "savings":
            if reason := readiness(p, model, obs):
                return dict(data, status=reason)
        slots, decision, arrival = presence.return_plan(
            model, state, slots, p, profile, obs.target, 0, context
        )
        if arrival:
            data["arrival"] = arrival
        if profile == "savings" and review_required(p, obs, decision):
            return dict(data, status="review room limits")
        data.update(projection(model, state, slots, decision, p, profile))
        data.update(target=decision.target, action=decision.reason)
        if model.kw and "cost" in data:
            comparison.forecast(model, state, slots, p, data)
        reason = profile.title() + " preview"
    data["status"] = reason
    return data


async def dashboard(hass, shared, z, now, days, enabled):
    cfg = z.cfg

    def get(key):
        return hass.states.get(cfg[key]) if cfg.get(key) else None

    quotes = quote_map(get("price"), cfg["fee"])
    load = cfg.get("load")
    means = (
        await snapshot(hass, shared, "load", (load, now), power_means, load, now, z.tz)
        if load
        else {}
    )
    split, warnings = (
        await breakdown(hass, shared, master(hass), load, means, now, z.tz)
        if means and enabled
        else ({}, [])
    )
    result = dict(
        prices=price_days(quotes, now, z.tz),
        electricity=dict(
            watts=power(get("load")),
            warnings=warnings,
            **load_profile(means or {}, now, z.tz, quotes, split),
        ),
    )
    await attach_predictions(shared, load, result["electricity"], now, z.tz, enabled)
    rows = await z.work(z.db.samples, now, days if enabled else max(10, days))
    if not enabled or len(rows) < min(10, days) * 288:
        # Keep high-frequency house/circuit meters and large price attributes out
        # of Recorder history requests. Only use quotes we actually have.
        inputs = {k: v for k, v in cfg.items() if k not in ("meter", "price", "load")}
        archive = await snapshot(hass, z, "room", now // STEP, backfill, inputs, now)
        lookup = {r.ts: replace(r, price=quotes.get(r.ts // STEP * STEP)) for r in archive or []}
        lookup.update({r.ts: r for r in rows})
        rows = sorted(lookup.values(), key=lambda r: r.ts)
        result["recorder_history"] = bool(archive)
    if not enabled:
        states = {
            cfg[k]: get(k)
            for k in ("thermostat", "outside", "demand", "meter", "air", "home", "load")
            if cfg.get(k)
        }
        obs, reason = read(states, now, cfg, quotes.get(now // STEP * STEP))
        result["preview"] = dict(status=reason)
        if obs:
            excluded = await z.work(z.db.pause_times, now)
            try:
                source = external.Source(cfg)
                await source.refresh(hass, now, True, cfg["bootstrap"])
                result["preview"] = await z.work(
                    simulate,
                    cfg,
                    get("thermostat"),
                    obs,
                    [r for r in rows if r.ts not in excluded and r.ts >= now - 10 * 86400],
                    quotes,
                    z.tz,
                    z.calibration,
                    z.mode,
                    source,
                    presence.household(hass, shared.presence, now),
                )
            except Exception:
                _LOGGER.warning("Unable to simulate a read-only plan", exc_info=True)
                result["preview"] = dict(status="preview unavailable")
    return result, rows
