# Engineering and validation

## Data flow

A new installation starts off. The local heatshift.control store persists the master switch and the thermostat identity for each explicitly armed entry. Master off clears every selection. A clean shutdown releases owned settings without clearing user intent. On startup, selected zones wait for live inputs, normal thermostat settings, a validated model and current prices before planning. A changed thermostat, manual override or disarm cancels resumption. While off the coordinator skips observation, backfill, model training and scheduling. Pending recovery is limited to previously owned changes. With the master on, the integration takes snapshots every five minutes and archives price and weather horizons hourly. At first activation it can read up to ten days of local recorder data for the configured signals. It operates without Recorder if unavailable. SQLite work and model fitting run in an executor. The journal keeps 400 days of samples, forecasts and decision summaries. A source change creates a training cutoff so different sensors are not mixed. Runtime models refit from the last 30 days.

Intervals use epoch timestamps. The price parser preserves negative and zero prices, detects conflicting intervals, converts currency and expands coarser boundaries onto quarter hours. Planning stops at the first missing quote. Local time determines the day-average price, 23:00 rule and night schedule. A 24-hour rolling horizon can span midnight. Incomplete future data requires at least eight contiguous quarter hours. A missing forecast falls back to the current outdoor reading.

## Identification

Five-minute samples become quarter-hour points only when all three observations exist with a consistent target. The model learns a bounded ridge regression for the change in the thermostat's controlled temperature. Predictor inputs include separate positive and negative target gaps, previous temperature change, outside conditions and optional independent room temperature. A second regression models the room response to the floor, previous room change, outside temperature and sunlight proxy. Room temperature never replaces a floor probe as the target feedback.

Heating effort is a separate regression using a dedicated circuit meter scaled by its electrical rating when available, otherwise requested percentage, otherwise a simple gap proxy. These models are estimates of operation at observed setpoints. Only a fitted meter with a rating or scaled and calibrated demand supports monetary forecasts. A gap proxy or raw percentage alone cannot qualify. The controller does not infer a concrete slab's physical capacity from temperature alone.

For validation, fit on the earliest 75% of complete intervals and predict two hours ahead on later contiguous windows. Use targets that were actually commanded, holding outdoor temperature and sunlight at their origin readings. Compare with holding the latest reading unchanged. A minimum of 96 training examples, four target changes, positive responses, 48 evaluation windows and a probe mean absolute error at most 0.6°C beating persistence are required. Independent air models also need 48 windows and at most 0.6°C error within 0.05°C of persistence or better. Adjacent windows overlap. These are operating heuristics, not physical guarantees. Check longer periods in other weather before relying on them.

## Power and tariff attribution

The optional local phase estimator scans five days in six-hour batches. Changes of at least 90 W within 40 seconds are grouped in 20 W bins. It pairs opposing steps within 4.5% of each candidate size, requires recurring cycles of 240–1800 seconds, and learns seconds of on-time per demand percentage from the earliest two thirds. It tests the final third against a 22-second timing tolerance, a six-hour shifted comparison and a wattage consistency check. Weak, constant or ambiguous signals fail closed. Selecting candidates using that check makes this an internal quality screen. An independent circuit meter remains the best cross-check.

The runtime caps scaled demand at 100%. A five-minute energy estimate is watts divided by 12000. The quarter-hour forecast uses predicted duty times rated kW divided by four. Multiply kWh by the interval price in cents and divide by 100 for euros. Samples may miss rapid cycles on direct meters. Differences in heating demand and correlated appliance activity can bias pulse attribution. Repeated rolling projections cannot be added to measure realised savings.

The local panel requests one zone's journal and current summaries over admin-only HA WebSocket commands. Quick edits are limited to validated comfort, pause and spread settings, use optimistic concurrency and refuse armed zones or pending ownership. The panel can be exercised offline with a local replay fixture via `python -m tools.panel_check .private`.

## Planning and actuation

The beam search keeps up to 16 candidate trajectories per interval. Candidate setpoints respect device increments. The objective includes forecast effort at the actual price, target changes, deviation from the preferred temperature, predicted comfort violations and a terminal penalty for deferred recovery. Small spreads suppress discretionary actions. The default minimum interval between price-driven changes is one hour. Bounds, household power, profile changes and the late boost rule can override it.

Heat pump support is temperature control of an individually metered zone. Joint COP-based dispatch between a heat pump and several rooms would require additional measurement. Weather, price and the current occupancy feed each zone independently. The shared power reservation is intentionally conservative and can double-count load already visible on the house meter.

## Savings planning

Each search compares quarter-hour trajectories, carrying temperature, slope, the floor-to-air response, previous setpoint and remaining hold time. The beam retains a mix of cheap and thermally distinct states. A small deviation and switching penalty breaks close cost comparisons. This is a bounded heuristic with no guarantee of a global optimum. Candidate schedules use existing device increments. Only the Savings profile evaluates normal, mild and deep room-air envelopes, with and without additional preheating. A cooler envelope must be feasible and add enough modeled savings to qualify. The price test uses all available quotes on the local calendar day. When the sensor only supplies partial days the average is partial too.

The reserve prices excess modeled duty for four hours at the end of the price horizon and includes remaining probe deficit if a usable kWh/K rating is configured. No credit is assumed for residual warmth. All comparisons use the same starting state. Out-of-range initial air, a projected absolute breach or more than 0.25°C outside the selected envelope from the two-hour mark blocks arming or disarms automatic control. The forecast remains visible for diagnosis. Hardware limits and independent protective controls still apply. The model cannot guarantee actual future air temperatures.

## Reproducing the checks

Use Python 3.14 and the pinned test dependencies in a dedicated environment. Install public dependencies before opening any private data. On macOS the following commands deny outbound network connections to test processes. The tests create their own temporary HA config, local Recorder and simulated climate service. They never require a production URL or token.

```sh
uv venv --python 3.14
uv pip install -r requirements-test.txt
sandbox-exec -p '(version 1)(allow default)(deny network-outbound)' .venv/bin/python -m pytest -q
.venv/bin/python -m tools.package
sandbox-exec -p '(version 1)(allow default)(deny network-outbound)' .venv/bin/python -I tools/check_install.py dist/heatshift-1.8.0.zip
```

Set `HEAT_TRACES` to an absolute directory with the local five-zone CSVs to enable the two additional private tests. Timestamps are shifted together into the temporary instance's retention window. The simulated thermostat accepts writes and feeds them back. Measured temperatures remain recorded observations, so this test establishes actuation and ownership behavior only. The offline simulator separately propagates a modeled temperature for each alternative.

```sh
export HEAT_TRACES="$PWD/.private"
sandbox-exec -p '(version 1)(allow default)(deny network-outbound)' .venv/bin/python -m pytest -q
sandbox-exec -p '(version 1)(allow default)(deny network-outbound)' .venv/bin/python -m tools.replay --schedule .private/schedule.json .private/zone*.csv
sandbox-exec -p '(version 1)(allow default)(deny network-outbound)' .venv/bin/python -m tools.card_check .private
```

The card check requires installed Chromium. Set BROWSER_BIN to an existing headless shell if using a separately installed browser. It opens an offline test document with the local JS, historical inputs and a sample HA theme. It does not open your dashboard.

The replay accepts a local journal or CSV with columns ts, probe, target, outside, air, demand, watts, price, home, load and sun. Use epoch seconds, Celsius, fractional demand, watts and cents per kWh. A schedule file maps local ISO dates to eight one-hour start timestamps, four cheap then four expensive. The optional usual target defaults to the rounded median of the training portion. This evaluation simulates a common range of −1°C to +1.5°C around that target. It resets all trajectories after a data gap. It assumes price availability from 14:15 for the next day and uses measured external temperature at each origin. Score the same windows for all variants.

The replay is exploratory. The controller was refined after looking at the same time period. Independent confirmation requires a new period and measured energy at equivalent comfort. Device-specific live tests, publication and deployment are separate from the isolated release checks.

## Timed pauses in 1.3.0

A five-minute sample provides a demand fraction or dedicated watts divided by configured rating. The passive fit starts once per positive-to-zero transition with 15 minutes of complete prior readings. It uses up to eight contiguous quarter hours per run. Dedicated power above 2 W excludes a zero-request interval. Controlled pauses are marked in SQLite and excluded from both training fits. A percentage sensor alone cannot establish that the element was unpowered throughout.

The regression uses recent slope, preceding demand, probe and outdoor difference and optional room coupling. The earlier 65% of runs train the validation fit. Each later run is rolled forward from its first state, with a separate earlier fit for room temperature. At each horizon require at least four windows, mean absolute error at most 0.35°C and 90th percentile at most 0.55°C, taking the larger error of air and probe. Stop at the first failed horizon. The operational fit then uses all available runs. Reject predictions outside the observed probe or weather envelope with tolerances of 0.5°C and 2°C. The restart allowance is the median time to a 0.09°C rise during sustained renewed demand after at least 15 idle minutes, capped at an hour, rounded up to quarters, with a two-quarter default below five samples. This is an empirical heuristic.

A second pass over the Savings plan compares a contiguous stop at each eligible peak with optional preheating for one minimum setpoint period. It reserves a nondecreasing temperature margin of at least the configured buffer, 0.15°C and the validation percentile plus 0.05°C. A trend allowance covers continuing losses during restart. It rejects a depleted terminal state beyond 0.1°C and reserves replacement electricity in the next hour up to circuit capacity. This allowance is a cost estimate independent of the temperature trajectory. An optional capacity-based penalty prices residual probe loss. The best incremental saving must beat the configured threshold and still improve on ordinary targets including recovery. Only one pause is scheduled per rolling forecast. This search does not solve a joint multi-zone optimum.

The preview carries the numeric reference setpoint through Coast for backward compatibility. Check the phase before using it. Owned Off requests require separate explicit permission and arming. Only a previously heating thermostat can be paused. A persisted deadline and a minute watchdog govern restoration independently of the five-minute sampling loop. On a continued request or more than 5 W after two minutes the watchdog disarms and attempts Heat. Stale input (at most one hour), lost price, manual changes, missing feedback or crossing a comfort margin also cause early exit. Recovery delays a second pause. When HA is down it has no control. Independent thermostat fallback must be verified before opt-in.

Design references include [EMHASS thermal dynamics](https://emhass.readthedocs.io/en/latest/thermal_model.html) for heating lag and [Versatile Thermostat troubleshooting](https://github.com/jmcollin78/versatile_thermostat/blob/main/documentation/en/troubleshooting.md) for stale sensor handling. Here, missing feedback during an owned pause triggers a restoration attempt. The implementation uses local Python and HA services.
