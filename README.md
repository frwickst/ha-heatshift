# HeatShift

A local Home Assistant custom integration for price-aware heating. Each thermostat is a zone. The integration records the controlled probe, optional room air, outdoor temperature, setpoint and demand, learns a thermal response and suggests temperature targets in 15-minute intervals. Automatic control is opt-in. The thermostat regulates heat locally. Savings can also preview timed pauses on resistive circuits.

## Install with Home Assistant Marketplace or HACS

[Open HeatShift in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=frwickst&repository=ha-heatshift&category=integration)

1. Use Home Assistant Core 2026.12 or later. Open **Marketplace** or **HACS** and add `https://github.com/frwickst/ha-heatshift` as a custom repository of type **Integration**.
2. Download HeatShift and restart Home Assistant when prompted. For manual installation, copy only `custom_components/heatshift` into your configuration directory under `custom_components/` and restart.
3. Go to **Settings → Devices & services → Add integration → HeatShift**. Add a first zone and choose the correct thermostat feedback type. Enter the normal target without any temporary boost or setback.
4. Open **HeatShift → Settings → Sources** in the sidebar. Under **Shared by all zones**, review **Main power**, **Weather** and **Electricity price**. Each opens its own searchable picker. You can save one without changing the others, even with HeatShift off.
5. Add the remaining thermostats. They automatically use the shared sources. Keep **Allow manual arming** and **Permit timed HVAC Off in Savings** off. You can finish setting up every zone with HeatShift off.

### Navigation and bookmarks

Use Back and Forward to move between the overview, rooms, forecasts, savings, settings tabs and dialogs. Copy the address bar to bookmark the current view. For example, `/heatshift?settings=sources` opens shared sources and `/heatshift?savings=30` opens 30 days of household savings. Room links use the zone’s stable Home Assistant entry ID. Changing a graph metric, date or time range updates the current link without adding extra Back steps.

Opening a link never applies a mode or saves a setting. Draft form values stay out of URLs. A link to a removed room returns to the overview.

### Master switch

**HeatShift starts off on first install.** Open **HeatShift** in the administrator sidebar to see the master switch and configured zones. While off, HeatShift stops background observation and control. Opening the panel still shows a read-only simulation without saving samples, training the running controller or sending new heating commands. Home Assistant restarts, updates and integration reloads preserve the master switch and each zone’s automatic control selection.

Turning on the master starts observation. It never arms a thermostat. Each zone still requires an active profile, separate permission and explicit arming. Turning off the master clears all automatic control selections, including zones still waiting to resume. An owned pause or setpoint from earlier operation may still need to be restored, including after a restart. Manual target changes take priority.

### Household modes

Choose **Settings → Modes** to save defaults for Home, Away and Vacation. Check the daytime targets before saving. An asterisk means a room minimum limits the requested reduction. A dagger means HeatShift rounded to a supported thermostat step. A room with its own Away profile stays Away. The table shows starting targets before price shifts, holds and drying protection.

**Save modes** changes the defaults for your next activation. It leaves the active schedule and thermostat permissions alone. To start or replace a mode, use the buttons on the HeatShift overview, review the times and targets, and confirm. **Configure Auto** also opens a confirmation before switching modes.

| Mode | When to use it |
| --- | --- |
| Auto | Keep existing room settings. Optionally follow Home Assistant’s `zone.home` for rooms without their own presence sensor. An unknown count leaves normal heating in place. |
| Home | Ignore absence for guests. Keep night reductions or skip them during Home. |
| Away | Use a shared reduction or each room’s own Away reduction. Choose 2, 4, 8 or 24 hours, or keep it until you switch back. Home supports the same durations. |
| Vacation | Save a separate reduction and return window. On activation enter a departure and return in the Home Assistant time zone. Leave departure blank to start now. Choose 0–24 hours of normal heating before the return. The default is two hours. |

Household presence is off by default. Only enable it if Home Assistant tracks everyone. HeatShift waits for the home zone to stay empty for 30 minutes by default. Choose 0, 15, 30, 60 or 120 minutes in **Auto**. A return clears the delay. The delay applies only to automatic absence inferred from `zone.home`.

Both reduction selectors default to **Per room**. This follows the Away value under **Settings → Heating** and any individual overrides. Alternatively choose 0–10°C in half-degree steps. Room limits still apply.

Select **Auto** to cancel a trip or end an override early. Saving a different household mode replaces the previous one. There is one trip at a time. Timed overrides count from the next quarter hour. Vacation dates use quarter-hour boundaries. Ambiguous or skipped local times at clock changes are rejected. The schedule survives a restart and expires even if Home Assistant was offline at the end.

The return lead restores the usual schedule. Actual temperature on arrival depends on heating capacity and existing limits. Once the trip ends, Auto reads current presence again. Home keeps night settings by default. An explicit per-zone Away profile stays Away. The master switch, zone permissions, manual overrides, guided learning, price plans, drying and thermostat limits remain in force. Saving a mode never arms a zone. Live forecasts refresh on the next five-minute cycle, with control decisions at quarter hours. Check the Status sensor’s `household_mode` and `away` attributes and the Recommended target schedule’s `away` field.

### Smart return

Enable **Smart return** in Vacation and choose how early a room may resume heating (1–24 hours). For example, with a return at 18:00 and a four-hour window, the usual schedule can resume from 14:00. Slow zones can take the whole window. Faster zones can wait if the predicted cost is lower. The return period uses normal targets, including your night settings. HeatShift avoids discretionary price cuts and boosts during that period. It still respects operating limits and existing holds.

The controller compares later quarter-hour starts with using the entire window. It checks the optimized plan again, allowing for four hours of catch-up after the forecast. At arrival, the probe must be predicted to reach at least the scheduled target minus 0.15°C to justify delaying. At arrival and the forecast end, the prediction must also be within 0.15°C below the full-window probe estimate and 0.1°C below its air estimate when available. These are model comparisons. Actual temperatures can differ. The full window is used when power calibration or prices through arrival are missing. Zones still learning or blocked by missing inputs keep their existing safeguards. Once a controlled zone enters return heating, a later price change cannot put it back into vacation setback for that trip.

**Thermostat plan** shows the planned start and expected arrival temperatures when available. The Recommended target sensor exposes `arrival` and per-quarter `returning`. **Recent decisions** summarizes up to eight changes in the last 24 hours, including advisory recommendations. Check the relay history for evidence of actual heating.

### Room thermometers that report only changes

For a thermometer that sends a value only when the temperature changes, disarm its zone and enable **Room settings → Room thermometer reports only changes**. HeatShift accepts the last valid reading while Home Assistant reports that sensor as available. An unchanged reading alone cannot distinguish a steady room from a silent device, so use this setting only with reliable availability reporting. Changing the room sensor resets this option. Unknown, unavailable, restored and invalid readings still block control. A full heating pause still requires recent feedback. With history import enabled, HeatShift can also recover training intervals from the current sensors without rewriting energy or cost records.

### Learning progress

Select a learning zone to see five-minute readings, complete quarters, training examples, target changes, two-hour checks and the earliest possible validation time. HeatShift checks hourly while learning and every six hours after validation. The first fit needs 96 usable examples. Validation trains on the first 75% of complete quarters and checks the rest. With 48 overlapping two-hour windows, a continuous series needs at least 221 quarters. Gaps, missing target changes or prediction errors can extend this. The date estimates data availability only.

With history import enabled, a new installation reads up to ten days of Recorder history. When a room sensor changes, the integration can reconstruct pre-change training samples using the current entities. These samples are kept separately from live energy, cost and control records. The HA diagnostic sensors expose readings, usable quarters, target changes, available windows and earliest validation time.

**Start guided learning** authorizes tests and subsequent Balanced control for one zone. It requires a floor thermostat with a 0.5°C step, room thermometer, control permission, a minimum hold of at most an hour, and no external heat source. Start with the usual target and disable competing thermostat automations. HeatShift can try two one-hour changes of 0.5°C between 06:00 and 22:00, at least six hours apart, one zone at a time. Tests respect room and floor margins, load limits and away periods. It restores its own adjustments and respects manual overrides. Use **Stop guided learning** or turn off the zone’s **Automatic control** switch to cancel. Once the model passes validation, an enrolled zone starts Balanced control. Other zones stay disarmed.

### Restarts and updates

HeatShift waits for Home Assistant to start and for live thermostat and sensor readings. It resolves any outstanding setpoint or timed pause before computing a fresh plan from the current prices and limits. It never replays an old plan. A disarmed zone continues observation only. Explicit guided learning selections resume after live sensor and thermostat checks. A previously selected zone with missing inputs shows **waiting to resume** and retries every minute. Turn off its Automatic control switch to cancel. A changed target or HVAC mode takes precedence.

If the outdoor temperature becomes unavailable during control, HeatShift restores any target it owns and waits. When the sensor returns, the same startup checks apply. Turning the zone off or changing the thermostat target cancels recovery.

On the first upgrade from an older version without saved switches, HeatShift checks for a matching zone journal sampled within 30 minutes and its last status in Recorder. Automatic control also requires the recorded switch to be on, the last status to confirm active control, an active profile and permission. If the previous selection cannot be verified, check the panel and enable the desired switches once. Future restarts use HeatShift’s own saved choices.

The guide and optional dashboard card are served locally under `/heatshift-assets/`. For a dry run, keep automatic control off and compare forecasts with actual temperatures before changing an existing schedule.

## HeatShift sidebar

**Overview** shows the active household mode, daily savings estimates, one set of room cards and the whole-home electricity chart. Select a room for current readings, the target, what changes next, its thermostat plan, temperature history and forecast. **All rooms** takes you back to your place on the overview.

**Home electricity** remains available with the master off. Recorded energy comes from five-minute mean power in Recorder, counting positive load only. For each hour, the forecast uses the median of the previous seven days’ hourly averages with at least ten readings per hour. This fills gaps and remaining intervals today and estimates tomorrow on the same scale. A full total requires coverage for every interval. Cost uses the first loaded room’s variable tariff and appears for a day only when every quarter is priced. With the master on, the forecast can separate controlled heating and scheduled appliances from ordinary household use.

**Settings → Sources → Scheduled loads** accepts up to three independent appliance meters. For each, choose a power sensor with Recorder statistics in W or kW, a date and time entity for the next start, average watts and minutes. Use distinct devices whose power is already included in the house meter. The integration never schedules a device. Clear both selectors to remove an entry.

HeatShift subtracts matched power samples for these loads and eligible controlled zones before computing the median. It adds back scheduled power by time overlap and planned heating by quarter. A controlled zone needs at least 240 prior five-minute relay records and a current plan. Untracked use stays in the remainder. Without an upcoming or in-progress start, that appliance stays in the historical profile. Beyond the heating horizon, appliances can still use their own paired history with heating left in other use. Missing matched history falls back to the whole-home median. Itemised totals cover only the intervals that could be separated. The dashboard warns when it falls back. Previously saved predictions stay frozen after each hour begins.

**Compare hourly use** by selecting a bar. A solid orange line marks the last whole-hour prediction saved before that hour began. HeatShift saves these locally while enabled, even with the panel closed. A dashed line marks a reconstruction from earlier days when no saved prediction exists. The difference is recorded use minus the estimate and appears only after all 60 minutes are measured. Neither marker adds energy to the daily total.

**Thermostat plan** groups changes for the selected zone and shows when a drying interval applies. The Forecast tab plots setpoints and projected temperatures over up to 48 hours of published prices. Shading marks the portion beyond two hours. The last 24 hours of forecast checks compare two-hour predictions with later readings. Energy checks compare the first forecast for each completed quarter with relay runtime times circuit power where all three five-minute blocks were under automatic control. These are estimates. A weather term enters the power model only with at least 192 examples and a reduction of more than 3% in mean absolute error on the final quarter of the training history.

If the best candidate in the standard planner would leave the zone too cold at the end, HeatShift checks other candidates and shorter peak windows with time to recover. It keeps the usual schedule when no acceptable alternative clears the cost and comfort checks. A level target can still produce varying relay demand.

With the master off, opening a zone uses available journal data and up to ten days of Recorder history for a temporary simulation. The simulation requires a validated temperature response and two hours of contiguous prices. It uses constant outdoor temperature and excludes timed pauses. It uses Balanced for learning, advisory, manual and tariff modes. Savings requires calibrated power. The panel never feeds preview results back to the controller. Stored comparisons and automatic power calibration require observation.

**Settings → Heating → Household defaults** contains the temperature ranges, price and savings thresholds, pause rules, night and away schedule, hold interval and variable fee. Save once for all inheriting zones. On upgrade, values different from factory defaults are retained as individual overrides. Use **Room settings → Use household defaults** and save to clear overrides. Thermostat and room limits, profile selection and control permissions remain separate. Use **Settings → Manage thermostats** for sensors and device permissions.


The admin sidebar appears when the integration loads. The three shared settings apply to existing and future zones. On upgrade, values that agree are adopted automatically. If sources differ, **Varies by zone** keeps the old assignments until you choose a replacement. Disarm all zones and wait for any restoration to finish before changing shared sources.

Zone setup suggests the thermostat’s demand sensor when its name matches. Advanced settings let you override the outdoor thermometer and phase meters. Existing overrides are preserved. Use **Room settings** to adjust targets, independent air limits or price spread while disarmed. Use **Settings** to change sensors, costs or scheduling.

- **History** covers rolling 24-hour, 7-day and 30-day windows. Charts group readings into 15-minute, 3-hour or 12-hour intervals. Hover, touch or focus a graph and press left or right to inspect an interval. Priced coverage is the percentage of expected five-minute samples with both energy and tariff data. Partial totals omit gaps. Outside-range minutes include either a probe or an air limit breach, counted once per interval. Journal history uses the selected limits. Relay intervals retain their original power estimate. Demand estimates use current calibration. Recorded quotes retain their own fees.
- **Forecast** covers contiguous prices up to 48 hours, from the start of the current quarter. Compare the plan with usual targets including away and night settings. The panel explicitly shows extra cost when maintaining comfort costs more.
- **Power** for resistive heating can be inferred locally from a demand percentage plus one to three high-frequency house or phase power sensors. Choose individual phases where possible and leave watts and multiplier at zero. The integration uses five days of Recorder data and checks again daily or on Retrain. No test heating is triggered. Inspect matched pulses before trusting the cost. Unmatched circuits keep monetary forecasts blank. If already known, enter rated watts and a verified multiplier together. Use a dedicated meter for heat pumps.
- **Dashboard entities** include reported demand, heating watts, estimated circuit rating, observed target, outdoor temperature, c/h cost rate, daily energy and cost, priced coverage, observed and out-of-range minutes, current limits, forecast energy and cost, usual cost, signed difference, prediction errors and pulse diagnostics. Use History Graph with the generated sensor IDs. The Recommended target sensor's schedule includes per-interval prices, temperatures, energy, cost, baseline and comfort data. Large schedules are omitted from Recorder.

## Floor heating and relay history

For a resistive floor with no dedicated circuit meter, HeatShift looks for the thermostat’s heating or idle action. It checks for a unique fixed load, power and energy entity on the same device. Keep these entities and the climate entity in Recorder. With HeatShift enabled, observation works while a zone is disarmed. The master switch still stops background collection.

A resistive room thermostat with an explicit load and no dedicated meter can also contribute. HeatShift checks the heating and idle transitions against paired steps on the phase or main power meter. Only new blocks following independent validation count. An unvalidated device continues to use its existing demand estimate. This check never changes a device rating.

- **Rooms** shows live estimated heating watts where a relay is available. Open a room and expand **Relay history** for today, month and year to date, calibration and floor response. Grey on the history strip means idle, mint means heating, and gaps mean unknown. The 24-hour view uses event times. Longer views show proportions within each interval.
- **Accounting** splits runs at five-minute boundaries and applies each block’s recorded price. Energy is seconds on × watts ÷ 3,600,000 in kWh. Delayed cumulative counter reports are a cross-check. A device can derive both power and energy from the same configured load. For independent measurement, use a circuit meter. HeatShift never adds relay energy to a meter or registers a second Energy dashboard source.
- **Coverage** matters. Relay-only totals omit unverified and missing periods. Main history and daily totals fall back to calibrated demand for such periods, leaving unpriced consumption out of cost. The first cycle establishes evidence that an idle relay can switch on. With history import enabled, startup checks the last 24 hours against available journal samples. Otherwise it starts with the next full block. Annual figures cover available history only.
- **Power checks** use both edges of a cycle on the selected phase or house meter. Ambiguous changes are rejected. At least eight consistent matches spanning one hour are needed for refinement. A manual rating wins. Adjustments apply prospectively to relay accounting only. HeatShift never changes the thermostat’s fixed load.
- **Controlled heating** compares the relay estimate against the modeled cost of holding the usual target. It uses only complete, priced quarters with automatic control and target agreement. Savings are estimates, and can be negative.
- **Floor response** provides independent evidence from relay cycles. A model learns from the previous and current half-hour of electrical input and outside temperature. It needs at least 96 complete windows, including heated and idle examples. It must outperform an unchanged-temperature forecast on held-out data before showing gain, delayed response and estimates of usable energy above the floor limit. The cooling projection assumes no further heating and constant outdoor temperature for up to two hours. With validated relay response, one qualifying upward and one downward target change can replace the four-change requirement. Heating and cooling coefficients and all forecast accuracy checks still have to pass.

Home Assistant exposes relay activity, watts, matched cycles, run time, coverage, energy, cost, matched savings and response estimates as zone sensors. Missing estimates remain unknown. Day, month and year boundaries use the Home Assistant time zone.

## Savings profile

Set preferences in **HeatShift → Settings**. Select **Room settings → Savings profile** for each eligible zone. Review the existing thermostat and room limits, save while disarmed, then open Forecast. Selecting this profile never arms automatic control. Turning it off from the panel returns to Advisory. Selecting another profile through HA also disarms Savings. A separate air sensor and validated room model are required for floor feedback. Ambient thermostats use their own temperature. All zones require calibrated power or a fitted dedicated meter.

| Room-air preference | Initial setting |
| --- | --- |
| Preferred temperature | 21°C |
| Usual room range | 20–22°C |
| Upper limit when buying heat early | 24°C |
| Mild reduction | 19°C for at least €0.10 extra per zone |
| Deep reduction | 18°C for at least €0.50 extra per zone, adjustable down to 17°C |
| Price peak | More than 3 c/kWh above the local day’s available average |

These are editable household defaults. A temperature limit is permission to drift, not a command to reach that temperature. Floor setpoints and device limits remain separate. Existing limits take priority, so a 19°C air minimum rules out an 18°C dip. Check the actual meaning of each thermostat probe before changing limits.

The planner compares purchase cost across the published price horizon, allowing up to 48 hours. Preheating requires a later price rise and an expected cost advantage over both a plan without discretionary preheating and usual settings. It accounts for the predicted loss of heat through the fitted temperature response. Cooler plans must clear the incremental threshold relative to warmer alternatives as well as against the usual target schedule. Savings tests use euros per zone per rolling plan. The first two hours after a peak allow recovery toward the normal band. Automatic control is blocked if the observed room is outside the absolute envelope or the predicted room cannot respect the limits within the review tolerances.

**Savings after recovery** subtracts estimated extra recovery cost from the raw forecast difference. The allowance estimates four additional hours at usual targets using the last forecast outdoor conditions and the highest of zero, the mean price and the last quote. It is an estimate beyond the forecast. **Forecast cost** still covers only published intervals. Repeated estimates overlap. The panel also reports predicted minimum and maximum room air, preheating duration, minutes below the normal minimum and the selected band. Per-interval room limits are available on the Recommended target schedule. The history view uses the fixed configured probe and air limits.

## Tariff preview

Choose **tariff** on a disarmed zone's **Profile** entity. Open **HeatShift → Forecast** to compare the economic plan with the usual target. The preview needs a calibrated resistive load, a trained temperature model and usable room feedback. It cannot be armed. Select **advisory** to leave it. Installing the update does not widen any limits or change the selected profile.

The planner compares the cost of heating in each quarter with storing heat for later and paying for recovery. It considers the remaining day and tomorrow once complete prices are present. The displayed comparison still uses at most 48 hours. It can suggest changes every quarter regardless of the discretionary hold and price spread used by other profiles. The temperature checks are estimates. Review the projected temperatures and limits before drawing conclusions. See [the winter study](docs/winter.md) for experiments with hypothetical bounds.

## Checking the model

**Forecast → Model checks** runs separately from active control. The runtime model uses the target gap, recent relay fraction, time at target, probe trend, outdoor temperature, room air when available, and separate active and residual heat indicators. It fits earlier dates and tests the last completed local day, including shorter or longer clock-change days. A check needs at least 96 training quarters, at least 80% of that day and lower mean absolute error than the training mean. Each test predicts one quarter with the preceding observed runtime. Signed bias is predicted minus observed. Temperature checks separately replay two hours of actual targets against unchanged probe temperature. Unavailable groups have no score.

The experimental planner compares purchases, lower setpoints and combined cycles against the usual target for up to 24 hours of contiguous known prices. It requires eligible evidence for the same outdoor temperature band, at least an hour of recovery, similar final probe and air temperatures, and a similar probe trend. It reserves for remaining heat deficits, charges a per-quarter error allowance and requires the remaining gain to exceed the configured mild savings threshold. It abstains for unsupported conditions including a household power cap. The separate steady-target projection uses estimated excess probe warmth where the heat-source history supports it. Neither estimate changes the active plan, drying policy, validation checks or thermostat targets.

## Estimated savings

The three numbers on the overview compare heating costs in euros. A positive value means a saving. A negative value means extra spend. A dash means there is no comparison. The household total includes eligible rooms only.

| Number | Period and evidence |
| --- | --- |
| So far today | Completed, priced quarters since local midnight with confirmed automatic targets. |
| By midnight | The estimate so far plus the current forecast from the start of the active quarter. With no completed evidence, **Rest of today** shows the forecast alone. |
| Tomorrow | The portion of tomorrow covered by contiguous prices and a current automatic plan. Partial forecasts are labelled. |

Open **Estimated savings → History** for the home or select the savings figure in a room. Choose 7 or 30 local dates and use the range arrows to go further back, up to 400 days of retained data. The total includes only completed comparisons. Select a bar, use the previous and next day buttons or press the arrow keys to inspect that date. Home and End select the first and last dates. A cross marks unavailable data. A flat white mark means a zero estimate. Room hours add up across thermostats, so two rooms reporting for one hour contribute two hours.

HeatShift replays two paths from the same observation at the start of each local day, after gaps and when the usual target changes. One holds the usual target. The other follows the automatic targets confirmed by the thermostat. Each uses the model, outdoor conditions and tariff captured for that quarter. Savings equal the first modeled cost minus the second. This includes absence and night settings as well as price changes. Stored heat and recovery can affect another day. The forecast starts from the latest observed state.

Only on-time decisions with three supervised, priced five-minute relay records and matching acknowledgements count. Advisory suggestions, timed Off periods and missing evidence leave gaps. Older records can contribute when they have this evidence. Relay cost appears separately over exactly the same intervals. Comparing two model paths keeps meter and model differences from producing a saving when the targets were identical. These estimates cannot establish your exact bill without HeatShift.

Rooms with relay support expose **Estimated saving from confirmed control today** and **Estimated saving coverage today**. Each room also has **Forecast saving remaining today** and **Forecast saving tomorrow**. The two forecast sensors require automatic control and full coverage of their respective periods. The panel can also show labelled partial forecasts.

### Detailed room comparisons

**Forecast** models the plan and a constant usual target from the same observation over the same prices. The plan includes configured setbacks and planned pauses. Static holds the usual target even during away and night settings. A separate reserve estimates recovery beyond the quoted horizon.

**History → Compare costs** uses a private journal. It records the first modeled plan at the start of each quarter with calibrated power and a valid forecast. The usual target and the plan advance independent simulated temperatures. New records preserve stored heat over midnight. The simulation restarts from observed conditions after a missing interval or a change of profile or usual target. Paused quarters model zero heating and the projected cooling state. The summary counts only completed matching quarters. Installation starts an empty comparison history. Selecting a time period never adds overlapping full forecasts.

Sensors expose the forecast costs, both modeled costs today, the difference between them and the number of matched minutes today. Positive values mean the integration costs less. A negative value means it costs more. A gap means insufficient evidence. The separate heating cost today sensor uses observed power or estimated demand. A simulated saving is a counterfactual, even when control is armed.

**History → Controlled heating** separates advisory simulations from fully supervised execution. Each quarter needs an on-time frozen plan, three priced five-minute relay blocks, uninterrupted supervision and the acknowledged target. Intervals without that evidence, including older records, cannot contribute to savings. The usual-target comparison starts again at gaps. A savings estimate needs an actual adjustment, observed recovery within 0.15 °C of modeled probe and available air temperatures, and at least 16 earlier fixed-target reference quarters per condition after one hour at the usual target. The allowance sums absolute baseline energy errors averaged by target, 5 °C outdoor band and external heat state, weighted by the absolute interval price. If evidence is insufficient or that allowance covers the difference, the savings sensor is unavailable. This is a conservative screening rule, not a statistical confidence interval. Runtime multiplied by wattage remains an estimate.

See [the offline winter simulator](docs/winter.md) for multi-zone comparisons, data inputs and reproducibility.

## Stored heat and timed pauses

In **HeatShift → Forecast** with Savings selected, expand **Cooling forecast**. Read the expected probe and room temperatures for each supported quarter hour without heat. A crossing beyond the forecast is unknown. A validated horizon describes past prediction accuracy and can shrink with new data. The available window includes a margin for sensor error and time to feel renewed heat.

- **Charge** raises the target before a more expensive period.
- **Maintain** keeps the thermostat in heat mode, possibly at a reduced target.
- **Coast** requests Off for a fixed time, then requests Heat. The schedule shows a power symbol and an Off label. In History a marker indicates a five-minute sample during an owned pause. Meter or demand readings determine recorded cost independently.

The plan compares one potential pause with the Savings setpoint plan. Extra savings include the cost of preheating and estimated catch-up. The forecast assumes zero heating energy during an Off interval. A zero demand reading cannot prove zero watts. Use a dedicated meter to check actual energy. The estimated electricity for the available window is a separate quantity from the optional stored thermal energy estimate, which requires calibrated capacity.

Under **Room settings → Heating pauses**, set the maximum duration in 15-minute steps (default 30, maximum 120, zero disables), minimum additional saving (default 1 cent per pause) and temperature margin (default 0.2°C). The model may require a larger margin or skip a peak. Forecasts are revised as conditions change. Do not add savings from overlapping forecasts.

**Device control is disabled by default.** Keep it disabled unless the thermostat controls a resistive circuit and you have verified local protections, temperature and power reporting in Off, restoration to Heat and an independent means of resuming heat during a Home Assistant outage. An outage can leave a thermostat off indefinitely. A supported mode alone does not establish these properties. Never enable timed Off for a heat pump. If verified, the additional checkbox is **Permit timed HVAC Off in Savings** under Scheduling and controls. This does not arm the zone. Disable competing schedules before any control test.

While paused, Home Assistant checks the device each minute and attempts early restoration on missing inputs, changed prices, temperature limits or continued heat demand. Manual mode changes disarm control. The journal keeps a pending restoration across a restart. Confirm restoration on the device before deleting a zone or changing its inputs.

## Heating observations

Choose **Settings → Sources → Heating observations**. The **Other heating** card on the Rooms page shows current readings and daily metered totals. Saving these sources gives HeatShift read access only. They never enter floor control, model training, savings, or the heating forecast. Leave **External heat** unchanged if you only want to observe a fireplace.

- **Fireplace** uses two Celsius sensors. A rise of at least 1.5°C within an hour and a reading at least 2°C above the room suggest a fire. A drop of 1°C from the peak indicates cooling. The episode ends when the difference from the room falls to 1°C or less. Readings older than three hours give an unknown status. Missing samples for over ten minutes break continuity. A hot fireplace at startup needs a fresh rise to qualify. This temperature estimate cannot confirm combustion or serve as a safety alarm.
- **Heat pumps** can share one energy counter and one power sensor. Add up to two climate entities and their independent room sensors. HeatShift records each operating mode, setpoint, reported temperature and fan setting when available. It keeps electricity use combined.
- **Radiators** can have separate energy counters, climate entities and room thermometers for up to six rooms. A heat setting alone does not establish that the element is drawing power.

When the master is enabled, HeatShift samples every five minutes and imports completed five-minute energy changes from Recorder, starting with the current local day. Use Wh or kWh counters with total or total-increasing statistics. Delayed reports can shift usage between price intervals. The card shows the duration covered by statistics. Costs use the household price plus variable fee at the time of each interval and stay blank when prices are missing. These readings are already part of whole-home electricity.

The local file `.storage/heatshift_observations.sqlite` retains up to 90 days during collection. Clearing the selections stops sampling. Removing the last zone deletes the file. Administrators can query `heatshift/observation_history` via Home Assistant WebSocket with `days` from 1 to 7 and an optional exclusive `until` in Unix seconds. Rows match the current source selection and include readings, observation timestamps, fireplace estimates, outdoor temperature, price in c/kWh and available interval energy and cost in kWh and euros.

## External heat

For a floor warmed by a nearby sauna, or a room with a stove, turn off automatic
control for that zone and open **HeatShift → Room settings → External heat**. Choose
a separate climate device, Celsius temperature sensor or on/off indicator. Save,
check the forecast and enable automatic control again once the model is ready.
The source is optional and read-only. You can connect it to more than one zone.

A climate device in heat mode counts as on even between relay cycles. Its
measured temperature can still signal residual heat when switched off. Set
the hot threshold (default 35°C) above its usual idle temperature. Cooldown
(default 60 minutes, rounded up to five minutes) starts after the source goes
off and cools below the threshold. On/off indicators use cooldown alone.

For a shower floor, enable **Hold usual target for drying** to skip price
setbacks, night reductions and away reductions while the source is on, hot
or cooling down. The thermostat keeps cycling at the usual target. HeatShift
does not force the relay on. Temperature and power limits remain in effect.
This option defaults to off and can be changed without resetting the model.

For sources with an on/off signal, the panel also reports the median peak
rise in the hour following switch-off. It requires three sessions with a
steady target, at least 30 minutes on, a full hour off and continuous readings.
The first five-minute sample after switch-off is the reference.

HeatShift rechecks every five minutes and skips price-driven boosts and new
timed pauses while the zone is affected. Comfort limits take priority. It
keeps actual energy and cost history, but excludes affected intervals and
unknown source coverage from thermal training. An unavailable source cannot
request reduced heating. A long gap can leave too little data for control.

With history import enabled HeatShift reads local Recorder events. It retains
up to 30 days of five-minute source flags for model fitting. The **External
heat** sensor and zone panel show the status. After three eligible sessions
and validation, the panel also shows the median difference between observed
probe temperature and the ordinary one-hour forecast, using one complete hour
at a stable target per session. This estimate can include other heat gains.
It is diagnostic only and never credited as electricity savings.

## Zone inputs

| Input | Meaning |
| --- | --- |
| Thermostat | A single-target Celsius climate entity with a heat mode, current temperature, target and device limits. A device step is preferred. The fallback is 0.5°C. |
| Floor | The controlled temperature and all three setpoint limits apply to the floor. Use an optional independent air sensor for separate air boundaries. |
| Room | Use when the thermostat targets air temperature, including an ambient-mode floor thermostat or radiator. |
| Heat pump | A room thermostat already in heating mode. Automatic control needs validated dedicated meter input and rated electric watts. Only temperature is adjusted. There is no compressor, fan, cooling or mode control. |
| Outdoor | The shared weather entity supplies outdoor temperature in °C and optional hourly forecasts. A dedicated outdoor sensor takes precedence for measurements. Without a forecast, the model uses the measured temperature. |
| Prices | Sensor with timestamped `raw_today` and optional `raw_tomorrow` lists. Each item must have timezone-aware start, end and numeric value. Supported durations are 15, 30 and 60 minutes. Supported units include c/kWh, EUR/kWh and EUR/MWh. The built-in Nord Pool current-only entity needs a compatible forecast sensor. |
| Fees | Add the per-kWh portion of fees missing from the source in cents. Include taxes only once. |
| Demand | Optional measured controller request in percent. It has no direct conversion to metered energy. |
| Meter | Optional dedicated electrical power in W or kW. Enter the circuit rating in W. Do not select a fixed nominal 0/1 W placeholder or the whole-house meter. |
| Capacity | Optional independently calibrated usable kWh per probe degree. The heat estimate multiplies this by positive probe excess above the lower bound. Zero hides the estimate. |
| Occupancy | Optional home zone, presence sensor, person, device tracker or boolean. A nonempty zone, home or on means occupied. Off, not_home or zero means away. Unrecognized or missing readings leave the usual profile in effect. |
| Household load | Select a W or kW meter once under Main power. With demand but no dedicated meter, resistive zones use matching phase sensors when available and otherwise the main meter. A positive household limit also requires rated circuit watts. Use the same meter and limit for coordinated zones. |
| Night | Local start and end hours can wrap midnight. A zero reduction disables the night schedule. Away reduction takes precedence. |

## Operating the integration

- **Learning** collects observations and presents a balanced forecast once validated. **Advisory** shows the balanced plan without controlling the device. **Manual** continues sampling with planning suspended.
- **Comfort**, **Balanced** and **Economy** progressively increase the weight of price relative to temperature deviation. **Away** applies the configured reduction. Each can be previewed with the switch off.
- **Retrain** refits the local model on demand. A normal refit runs every six hours and at startup. The status shows why suggestions may be held back. Prediction errors are mean absolute errors in °C, evaluated on historical windows conditional on the actual targets. They describe the model's response accuracy, not the accuracy of the proposed policy or a statistical confidence interval.
- The **Recommended target** sensor includes a proposed schedule. Each element contains UTC epoch seconds, the proposed target, the probe forecast at the end of the interval and the interval price with fees. Time above target estimates minutes until the probe reaches the usual target or the room reaches its lower bound while using the lowest allowed setpoint.
- Forecast electricity and cost require calibrated resistive demand or a rated circuit meter and a matching fitted model. Positive cost difference means the estimate for the plan is lower than for the usual profile over the current horizon. These are rolling projections. Do not sum successive forecasts.

## Opting into control

Review the sensor roles, comfort limits, device limits, normal target, historical errors and recommendations in different weather. Keep equipment protections enabled. One controller should own each target. Exclude that zone from other setpoint automations before testing live control. Do not arm a zone if you cannot verify its sensor placement or normal temperature.

Set the thermostat to heat at its usual target. Enable **Allow manual arming** in the entry settings, choose an active profile and then turn on **Automatic control** on the zone device. By default the integration changes only the temperature setpoint. Timed Off requires its own separate opt-in. A change to the target outside the integration disarms it on the next sample. Switching off, selecting a passive mode, unloading or stopping restores the prior target if it is still owned. Pending restoration is journaled and retried after temporary unavailability. Loss of communication or power can leave an applied target in place. Check it directly after an outage, particularly before removing an entry. Previously armed zones resume after startup checks. A manual override or an automatic disarm stays in effect across restarts.

The household limit is a planning aid. It reserves rated watts for competing increases in the same interval and can defer increases or request a setback. Comfort recovery takes priority. It cannot guarantee an electrical limit, observe every appliance transient or coordinate an EV charger directly.

## Optional dashboard

In Dashboard resources register `/heatshift-assets/heatshift-card.js` as a JavaScript module. Add a manual card using the actual Recommended target entity for the zone.

```yaml
type: custom:heatshift-card
entity: sensor.living_room_heating_recommended_target
title: Living room
```

The example entity ID depends on the zone name. Each bar represents a quarter hour. Orange marks a target above normal and teal a target below normal. Arrows group continuous runs. A power symbol marks an explicit pause. Tap the title for sensor details. Resources and existing dashboards are never edited automatically.

## Data handling

The integration has no telemetry client or external service. It uses existing HA entities and optionally requests the hourly forecast from the selected HA weather provider. That provider retains its own network behavior. The journal lives in `.storage/heatshift_<entry_id>.sqlite` under the HA config directory. It can contain occupancy, price, temperature and power history. Include it in your local privacy and backup policy. Home Assistant backups may include the file. Removing the entry deletes that entry's journal. The standard HA recorder is independent.

For implementation details, testing and reproducible evaluation, see [the engineering notes](docs/engineering.md).
