"""Shared integration settings."""

DOMAIN = "heatshift"
NAME = "HeatShift"
PLATFORMS = ("sensor", "select", "switch", "button")
SAVINGS = {
    "pause_limit": 30,
    "pause_cents": 1.0,
    "pause_buffer": 0.2,
    "ideal": 21.0,
    "normal_min": 20.0,
    "normal_max": 22.0,
    "boost_max": 24.0,
    "mild_min": 19.0,
    "deep_min": 18.0,
    "mild_eur": 0.10,
    "deep_eur": 0.50,
    "peak_margin": 3.0,
}
DEFAULTS = {
    **SAVINGS,
    "kind": "floor",
    "spread": 3.0,
    "fee": 0.0,
    "demand_scale": 0.0,
    "rated_w": 0.0,
    "load_limit": 0.0,
    "capacity": 0.0,
    "away_drop": 1.0,
    "no_late_boost": True,
    "allow_control": False,
    "allow_pause": False,
    "bootstrap": True,
    "minimum": 4,
    "stale_hours": 3.0,
    "night_start": 22,
    "night_end": 6,
    "night_drop": 0.0,
}
SOURCES = ("thermostat", "kind", "outside", "air", "demand", "meter", "price", "rated_w", "fee")
