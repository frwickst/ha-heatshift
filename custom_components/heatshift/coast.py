"""Plan one reversible price-peak pause, including lag and priced catch-up."""

from dataclasses import replace

from .savings import review_required, room


def margin_ok(s, p, lo, hi, buffer):
    return p.low + buffer <= s.probe <= p.high - buffer and lo + buffer <= room(s, p) <= hi - buffer


def off_path(c, m, s, slots, p, decision, start, prior, cfg):
    """Stop before the first projected limit, retaining a restart margin."""
    results = []
    if not margin_ok(s, p, decision.floors[start], decision.ceilings[start], cfg["pause_buffer"]):
        return results
    for j in range(min(c.horizon, len(slots) - start)):
        i = start + j
        if (
            slots[i].returning
            or slots[i].drying
            or slots[i].guarded
            or not c.supported(s, slots[i])
        ):
            break
        s = c.advance(m, s, slots[i], prior if j == 0 else 0)
        buffer = max(c.margins[j], cfg["pause_buffer"])
        # Project continued loss until renewed heat can be felt.
        low = max(decision.floors[i : i + c.lag + 1])
        hi = min(decision.ceilings[i : i + c.lag + 1])
        extra = c.lag * max(0, -s.trend, -s.air_trend)
        if (
            not margin_ok(s, p, low, hi, buffer)
            or s.probe < p.low + buffer + extra
            or room(s, p) < low + buffer + extra
        ):
            break
        results.append(s)
    return results


def assess(m, initial, slots, p, d, c, prior, cfg, hold=0):
    """Compare equivalent schedules. Prices in cents and final deltas in euros."""
    meta = dict(pause_status="learning cooling", pause_minutes=0, pause_gain=0.0)

    def skip(status):
        return d, {**meta, "pause_status": status}

    protected = [i for i, x in enumerate(slots) if x.returning or x.drying]
    if slots and slots[0].external:
        return skip("external heat")
    if p.kind == "heat_pump":
        return skip("resistive zones only")
    if not c.horizon or prior is None:
        return skip("learning cooling")
    if not c.supported(initial, slots[0]):
        return skip("outside cooling history")
    if review_required(p, initial, d):
        return skip("review room limits")
    if not m.kw:
        return skip("power unavailable")
    available = off_path(c, m, initial, slots, p, d, 0, prior, cfg)
    meta["pause_available"] = 15 * len(available)
    meta["off_curve"] = []
    free = initial
    for j, x in enumerate(slots[: c.horizon]):
        if not c.supported(free, x):
            break
        free = c.advance(m, free, x, prior if not j else 0)
        meta["off_curve"].append(
            dict(minutes=(j + 1) * 15, probe=round(free.probe, 2), room=round(room(free, p), 2))
        )
        if free.probe <= p.low and "probe_limit_in" not in meta:
            meta["probe_limit_in"] = (j + 1) * 15
        if room(free, p) <= d.floors[j] and "air_limit_in" not in meta:
            meta["air_limit_in"] = (j + 1) * 15
    meta["coast_energy"] = sum(
        m.effort(d.states[j - 1] if j else initial, d.path[j], slots[j].outside) * m.kw / 4
        for j in range(len(available))
    )
    cap = min(c.horizon, int(cfg["pause_limit"] // 15))
    if not cap:
        return skip("disabled")
    if not cfg.get("capable", True):
        return skip("off mode unavailable")
    if not cfg.get("preview", True) and not cfg["allow_pause"]:
        return skip("setpoints only")
    prices = [x.price for x in slots]
    fallback = sum(prices) / len(prices)
    peak = [
        x.price > max(0, (x.day_average if x.day_average is not None else fallback) + p.peak_margin)
        for x in slots
    ]
    if max(prices) - min(prices) < p.spread or not any(peak):
        return skip("no price peak")
    # Keep a known-price recovery window after every pause.
    n = len(slots)
    original = [
        m.effort(initial if i == 0 else d.states[i - 1], target, slots[i].outside) * m.kw / 4
        for i, target in enumerate(d.path)
    ]
    best = None
    gain = 0.0
    for i in range(hold, n - max(4, c.lag)):
        if not peak[i] or slots[i].guarded:
            continue
        for charge in (0, p.minimum):
            begin = i - charge
            if begin < hold:
                continue
            path = list(d.path)
            states = list(d.states[:begin])
            energy = original[:begin]
            if charge:
                # A higher floor setting must stay inside the existing charge envelope.
                if any(
                    x.away
                    or x.returning
                    or x.external
                    or x.drying
                    or x.setback
                    or x.guarded
                    or x.price + p.spread > prices[i]
                    or (p.no_late_boost and x.hour == 23)
                    for x in slots[begin:i]
                ):
                    continue
                target = max(p.targets(p.base))
                if p.kind != "floor" and target > p.boost_max:
                    continue
                for j in range(begin, i):
                    s = states[-1] if states else initial
                    path[j] = target
                    energy.append(m.effort(s, target, slots[j].outside) * m.kw / 4)
                    s = m.advance(s, target, slots[j].outside, slots[j].sun)
                    if not margin_ok(s, p, d.floors[j], d.ceilings[j], 0):
                        break
                    states.append(s)
                if len(states) != i:
                    continue
            s = states[-1] if states else initial
            u = min(1.0, energy[-1] * 4 / m.kw / m.scale) if energy else prior
            free = off_path(c, m, s, slots, p, d, i, u, cfg)
            for length in range(1, min(cap, len(free)) + 1):
                end = i + length
                if end + max(4, c.lag) > n or not peak[end - 1]:
                    break
                # Finish the entire catch-up period before the return window.
                if any(i <= j < end + max(4, c.lag) for j in protected):
                    break
                skipped = sum(original[i:end])
                if i == 0 and cfg.get("idle_now"):
                    # Do not credit an already idle first quarter with avoided energy.
                    continue
                if skipped < 0.001:
                    continue
                trajectory = states + free[:length]
                kwh = energy + [0.0] * length
                s = trajectory[-1]
                for j in range(end, n):
                    x = slots[j]
                    kwh.append(m.effort(s, path[j], x.outside) * m.kw / 4)
                    s = m.advance(s, path[j], x.outside, x.sun)
                    if not margin_ok(s, p, d.floors[j], d.ceilings[j], 0):
                        break
                    trajectory.append(s)
                if len(trajectory) != n:
                    continue
                # No colder arrival due to an earlier pause, even if the
                # house would recover by the end of tomorrow's forecast.
                if any(
                    trajectory[j].probe < d.states[j].probe - 1e-6
                    or room(trajectory[j], p) < room(d.states[j], p) - 1e-6
                    for j in protected
                ):
                    continue
                # Budget for replacing all shifted energy. Never count a warmer
                # start or an unpaid end-of-plan heat deficit as free savings.
                outstanding = max(0, sum(original) - sum(kwh))
                for j in range(end, min(n, end + max(4, c.lag))):
                    extra = min(outstanding, max(0, m.kw / 4 - kwh[j]))
                    kwh[j] += extra
                    outstanding -= extra
                if (
                    outstanding > 0.0001
                    or s.probe < d.states[-1].probe - 0.1
                    or room(s, p) < room(d.states[-1], p) - 0.1
                ):
                    continue
                total = sum(v * x.price for v, x in zip(kwh, slots, strict=True))
                residual = (
                    max(0, d.states[-1].probe - s.probe)
                    * p.capacity
                    * max(0, prices[-1], fallback)
                    / 100
                )
                delta = (d.cost * m.kw - total) / 100 - residual
                if (
                    delta <= gain
                    or delta * 100 < cfg["pause_cents"]
                    or total / 100 + d.recovery + residual >= d.baseline_cost * m.kw / 100
                ):
                    continue
                gain = delta
                best = replace(
                    d,
                    target=path[0],
                    path=tuple(path),
                    states=tuple(trajectory),
                    effort=sum(kwh) / m.kw,
                    cost=total / m.kw,
                    recovery=d.recovery + residual,
                    paused=tuple(i <= j < end for j in range(n)),
                    recovery_energy=tuple(kwh),
                    reason="coasting"
                    if not i
                    else "preheating"
                    if charge and not begin
                    else d.reason,
                )
                meta.update(
                    pause_status="planned",
                    pause_start=slots[i].ts,
                    resume_at=slots[end].ts,
                    pause_gain=gain,
                    pause_minutes=length * 15,
                    shifted_kwh=skipped,
                    payback_kwh=max(0.0, sum(kwh[end:]) - sum(original[end:])),
                    precharge_kwh=max(0.0, sum(kwh[:i]) - sum(original[:i])),
                )
    if best is None:
        return skip("no profitable pause within limits")
    return best, meta
