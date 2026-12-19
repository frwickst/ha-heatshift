# Winter simulator

The simulator separates public data collection from offline household calculations. It reads no HA credentials, contacts no devices and is excluded from the integration ZIP.

## Inputs

Use a local Python 3.14 environment with the repository's test dependencies. The price loader expects December through March starting in 2024 or 2025. Public price files are from [Volton Technology](https://public-data.volton.energy/day-ahead-spot-fi/) based on Nord Pool and ENTSO-E. Historical regional outdoor temperatures are from [Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api). Public data are adapted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The download script uses Helsinki by default. Supply --latitude and --longitude for a different public weather station area. Use a fresh cache directory when changing the region.

```sh
.venv/bin/python -m tools.winter_inputs .private/winter --year 2025
.venv/bin/python -m tools.winter_inputs .private/winter24 --year 2024
```

Local sources are the earlier five-minute zone0.csv through zone4.csv traces, with the Sample fields in thermal.py, and a money.json list in matching order. Each list item supplies a name, usual base temperature, optional ambient flag and a rating object containing watts and scale from the paired pulse calibration. The legacy fifth entry controls air. Set ambient explicitly for other setups. Use uninterrupted source timestamps for demand calibration and preserve missing readings. The report's strategy descriptions refer to the five-zone reference setup.

## Reproducing the earlier 16:00 study on macOS

Use separate output directories for different seasons and parameter sets. Run from the repository root. No private inputs should be committed or distributed.

```sh
export PYTHONPATH="$PWD"
run_winter_offline() {
  sandbox-exec -p '(version 1)(allow default)(deny network-outbound)' .venv/bin/python "$@"
}
run_winter_offline -m tools.winter .private .private/winter .private/main14 --arrival 960 --methods static timed integration peak_only selective storage savings local flex guarded
run_winter_offline -m tools.winter .private .private/winter .private/fast14 --arrival 960 --inertia 0.7 --methods static timed integration peak_only selective storage local flex guarded
run_winter_offline -m tools.winter .private .private/winter .private/slow14 --arrival 960 --inertia 1.5 --methods static timed integration peak_only selective storage local flex guarded
run_winter_offline -m tools.winter .private .private/winter24 .private/previous14 --arrival 960 --methods static timed integration peak_only selective storage local flex guarded
run_winter_offline -m tools.winter_report .private main14 fast14 slow14 previous14
```

The report creates Winter.html and Winter-daily.csv locally. Every run directory also holds per-zone quarter-hour CSVs. The fee input in the report reprices existing decisions. Use the simulator's --fee option in cents per kWh for a new optimization. Avoid mixing results from different settings in the same directory.

## Model and interpretation

The three reference paths are static targets, the existing four cheap and four expensive hours and the integration's Balanced profile. The simulation also evaluates Savings setpoints where the room inputs permit and reports the combination with either Balanced or the existing schedule elsewhere. The separate physical Off permission is disabled. Optional future devices, manual changes, absence, power caps, other heat sources, night setbacks and fixed fees are excluded.

The simulated thermostat estimates a fraction of each quarter energized, bounded from zero to one. The independent thermal balance learns mean demand, sensitivity to target gap and one-hour probe response to demand from complete observations. Reported demand uses the calibrated multiplier capped at 100%. Power follows circuit rating times duty. The heat balance carries 42% of the previous delivered heat rate forward, uses a weather-dependent standing loss, a probe-dependent loss term and a small deterministic disturbance shared across strategies. An independent air state, where observed, follows floor and weather with a delay. The delay, weather sensitivity, disturbance and room coupling are assumptions. Changing inertia scales the probe response. These fits are approximate and the generated temperatures cannot establish comfort or actual savings. Deep frost extends beyond calibration.

The integration uses its own fitted predictor for decisions. Models remain frozen across the winter, with new decisions every 15 minutes. The controller knows the local day's prices, with tomorrow added at 14:15 Helsinki time by default. Balanced uses at most 24 hours. It holds current weather constant for predictions. The simulated building receives historical weather as time progresses. An incomplete final horizon under two hours falls back to the usual target. Each strategy carries its own state through month boundaries without a terminal heat credit. A season with hourly prices repeats each actual price across its four quarters. Local daylight-saving days have their actual duration.

The additional strategies are simulator experiments. Local uses 60% of the next six hours including the current quarter and 40% of today's mean as a reference, with a 1 c/kWh deadband and temperature checks. Flex adds a one-hour hold, changes the weights and makes the threshold proportional to price. Guarded keeps the original schedule for zones lacking plausible independent room readings. For the other zones it uses Local with a half-hour hold, restricts boosts near the top of the room band and starts recovering below 20.35°C. The hold can be overridden by temperature or the 23:00 rule. These are exploratory comparisons. An independent trial with actual metering is needed to validate a change of controller.

## Economic dispatch study

Use the offline function above. This study uses 14:15 Helsinki time by default. Keep each run directory separate. The optional JSON argument `--publications` maps each delivery date (YYYY-MM-DD) to the Unix timestamp at which its full set of prices actually arrived. A missing record withholds advance access. The controller assumes current-day prices at midnight. A 14:17 arrival first affects the 14:30 decision. Home Assistant uses complete published data directly, without a clock cutoff.

```sh
run_dispatch_study() {
  local cache="$1" output="$2"
  shift 2
  run_winter_offline -m tools.winter .private ".private/$cache" ".private/$output" "$@" --methods static timed integration local dispatch verified stretch wide charge shift buffer
}
run_dispatch_study winter main15
run_dispatch_study winter24 previous15
run_dispatch_study winter fee15 --fee 6
run_dispatch_study winter early15 --arrival 840
run_dispatch_study winter late15 --arrival 960
run_dispatch_study winter fast15 --inertia 0.7
run_dispatch_study winter slow15 --inertia 1.5
run_dispatch_study winter delay15 --delay 5
run_dispatch_study winter lag15 --delay 10
run_winter_offline -m tools.winter .private .private/winter .private/main15 --methods guarded reserve value
run_winter_offline -m tools.winter .private .private/winter24 .private/previous15 --methods guarded reserve value
run_winter_offline -m tools.winter_report .private main15 previous15 fee15 early15 late15 fast15 slow15 delay15 lag15 --name Dispatch
```

Dispatch models the thermostat as a heat store. For every published quarter and 51 possible probe deviations, it computes the least future expense working backward. Each candidate setpoint has a bounded duty fraction and moves the thermal state. Linear interpolation values the next state. An end deficit is priced at the nonnegative mean of the available prices with no payment for surplus. The objective contains no energy budget or switching charge. The controller checks current probe trend, room air where usable, and late-boost limits. Historical future outdoor measurements never feed the decision. The simulated building and optimizer share estimated parameters, so results may be optimistic.

In the simulator the policy is rebuilt on price publication, then evaluated against each new temperature. The read-only integration recalculates from the latest state at refresh, using its own fitted predictor for the three displayed costs. The independent simulator can differ from this forecast. The simulator allows one target decision per quarter and rejects over 96 changes per zone per local day. The delay test shifts part of each quarter's energized time to the next quarter. It approximates thermostat lag. It does not reconstruct individual relay pulses.

| Experiment | Circuits optimized | Simulated target limits |
|---|---|---|
| dispatch | Five | Usual −1 to +1.5°C |
| verified | Two | Same limits |
| shift | Two | Usual −1 to +2.5°C on the floor, up to 24°C on room control |
| stretch | Two | Usual −2 to +2.5°C on the floor, 20–24°C on room control |
| charge | Two | Shift with a maximum setback of 0.5°C |
| buffer | Two | Stretch with floor minimum usual −3.5°C and room minimum 19°C |
| wide | Five | Stretch limits, including floors with uncertain air |
| reserve | Five | Dispatch with a 30-minute hold |
| value | Five | Backward marginal heat value, without room feedback |

In the two-zone runs, other circuits follow 4 + 4. Set `trust_air` explicitly in each local input for another installation. The reference setup excludes the fourth circuit's room reading and two floors have no room sensor. The hypothetical wider ranges are sensitivity tests. They do not establish device or floor material limits. The control integration uses the configured limits.

The explorer separates the euro difference into two additive parts. The volume effect values the kWh difference at the 4 + 4 weighted price. The timing effect values the alternative kWh at the difference between weighted prices. This is an accounting breakdown, not a causal estimate. The table counts target changes per zone and displays total room-hours below 20°C only for trusted readings. Household files stay outside version control.

## Where the savings come from

To compare the candidate and the three reference plans in a completed replay, run

```sh
run_winter_offline -m tools.winter_costs .private/main15 --candidate stretch
```

The command reads the numbered `*-timed.csv` files to discover circuits. Check the circuit list against your run. It requires a static, timed, integration and requested candidate file for each discovered circuit, with identical timestamps, local date labels and prices. It checks consecutive 900-second intervals and recomputes every cost from the kWh and price in cents per kWh. Keep the output private.

All differences use the 4 + 4 bill as reference. Positive numbers mean a lower bill. Each circuit uses its own weighted prices. The following terms sum to `saving_eur` before rounding.

| Field | Interpretation |
| --- | --- |
| `volume_eur` | Change in purchased kWh valued at the reference period rate |
| `between_days_eur` | Change from assigning the new daily kWh to days with different reference rates |
| `within_day_eur` | Amount saved buying those daily kWh at the candidate's actual modeled prices |
| `unmatched_eur` | Remaining difference on days or circuits with no reference energy |

For equal consumption over the period the volume term is zero. A plan can shift purchases to cheaper hours and still pay more overall. Read the bill alongside minimum, average and high room temperatures and the energy left in the floor. None of the four terms establishes a causal effect or measured household savings.

## Recovery comparison

Run the observation planner with the same cached data and trace directory as the original replay.

```sh
python -m tools.recovery_replay TRACES settings.json output.csv WINTER_A WINTER_B
```

The settings file is a local JSON array in trace order. A zone can look like this.

```json
[
  {
    "kind": "floor", "watts": 900, "low": 22, "base": 23, "high": 24.5,
    "air": 21, "air_low": 19, "air_high": 24, "scenario_air": true,
    "fee": 0, "mild_eur": 0.10
  }
]
```

Add the ten fitted duty coefficients as `coeff` and the held-out absolute quarter error in kWh as `mae` to exercise the runtime model. An explicit null coefficient list forces abstention. Omitting the key uses the older fitted effort curve for sensitivity testing. Set `scenario_air` for a synthetic air response when the historical sensor is unsuitable. The simulation assumes a supplied initial air temperature, holds outdoor temperature at its current value for each decision, and uses published prices assuming next-day release at 16:00 Helsinki time. The independent thermal plant receives actual historical weather.

Each strategy starts after the same 24-hour warm-up and keeps thermal state across days. Static uses the usual target. Timed applies the historical four-plus-four rule. Shadow re-evaluates eligible opportunities each quarter, then follows a selected cycle through recovery unless observed comfort limits intervene. The live controller does not use this experiment. Offline runs substitute an explicit error floor for unavailable historical error groups, so these results cannot be treated as measured savings.

Sum `eur` and `terminal` for each case and strategy. Terminal cost includes 24 hours of normal recovery at the last day's mean price plus any remaining heat deficit relative to static. The kWh and comfort columns cover the winter itself. The central scenario has a minimum error allowance of 5% of rated quarter energy. The other cases separately increase thermal inertia by 50%, reduce outdoor temperatures by 5 °C, or double the error floor. Track `outside_h`, `degree_h`, `below20_h` and the number of selected cycles alongside cost. Room hours are additive across zones.
