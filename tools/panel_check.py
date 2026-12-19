"""Check the panel offline with a local replay or anonymized fixture."""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def run(folder):
    script = Path("custom_components/heatshift/static/heating-panel.js").read_text()
    fixture = json.loads((folder / "fixture14.json").read_text())
    from zoneinfo import ZoneInfo

    from custom_components.heatshift.dashboard import boundaries, load_profile, price_days
    from custom_components.heatshift.house import LIMITS, PREFERENCES

    tz = ZoneInfo(fixture["timezone"])
    now = fixture["now"]
    start, _, end = boundaries(now, tz)
    quotes = {ts: 9 + ((ts - start) // 3600 * 11) % 16 for ts in range(start, end, 900)}
    values = {ts: 1000 + (ts // 3600 * 317) % 2500 for ts in range(start - 7 * 86400, now, 300)}
    fixture.update(
        appliances=[],
        defaults=PREFERENCES,
        factory=PREFERENCES,
        limits=LIMITS,
        prices=price_days(quotes, now, tz),
        electricity=dict(watts=1300, **load_profile(values, now, tz, quotes)),
    )
    for i, bar in enumerate(fixture["electricity"]["hours"]):
        bar["prediction_source"] = "reconstructed" if i < 2 else "saved"
    for z in fixture["zones"]:
        z["data"]["checks"] = dict(
            temperature=dict(steady=dict(n=20, mae=0.1, flat=0.2)),
            checks=90,
            valid=True,
            mae=0.025,
            cost_bias=0.02,
            bias=0.4,
        )
        z["room_sensor"] = "sensor.room"
        z["data"].update(power_method="Relay estimate", air=21.4)
        z["settings"].update(air_low=19, air_high=24)
        z["settings"] = {**PREFERENCES, **z["settings"]}
        z["external"] = dict(
            external_heat="climate.sauna",
            external_threshold=35,
            external_tail=60,
            external_drying=False,
        )
        z["data"].update(external_status="Residual heat", external_temperature=52)
        z["relay"] = dict(
            state="Heating",
            watts=600,
            rated=600,
            periods={
                period: dict(runtime=83, energy=0.83, cost=0.067, priced=270)
                for period in ("today", "month", "year")
            },
            calibration=dict(pairs=8, confidence="Validated", watts=600),
            response=dict(windows=36),
        )
    # Exercise the historical comparison metric even before a fresh install has its first quarter.
    for histories in fixture["histories"].values():
        for h in histories.values():
            h["observed"] = dict(minutes=45, static=0.145, actual=0.091, vs_static=0.054)
            for point in h["points"][::2]:
                t = point["at"]
                point.update(
                    tracked=15,
                    runtime=5,
                    runs=[[t + 90, t + 390]],
                    tracked_at=[t, t + 300, t + 600],
                )
            if "comparison" not in h:
                h["comparison"] = dict(
                    static_cost=2.2,
                    plan_cost=2.0,
                    vs_static=0.2,
                    comparison_minutes=30,
                )
                for p in h["points"][:2]:
                    p.update(static_cost=1.1, plan_cost=1.0)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.getenv("BROWSER_BIN"), args=["--disable-background-networking"]
        )
        page = browser.new_page(offline=True)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(2500)
        page.set_content(
            '<body style="margin:0;height:100dvh;background:#101215"><heatshift-panel></heatshift-panel>'
        )
        page.add_script_tag(content=script)
        page.evaluate(
            """r=>{
          r.sources={load:null,weather:"weather.home",price:"sensor.price"}
          const states={}
          for(const [entity_id,attributes] of [
            ["climate.sauna",{friendly_name:"Sauna"}],["switch.stove",{friendly_name:"Stove"}],
            ["sensor.power",{unit_of_measurement:"W",friendly_name:"House meter"}],
            ["sensor.charger",{unit_of_measurement:"kW"}],["sensor.next_charge",{device_class:"timestamp"}],
            ["sensor.price",{raw_today:[{}]}],["weather.home",{temperature_unit:"°C"}]
          ])states[entity_id]={entity_id,attributes}
          document.querySelector("heatshift-panel").hass={states,callWS:async msg=>{
            if(msg.type==="heatshift/source"){
              window.edit=msg
              r.sources[msg.key]=msg.entity_id
              return true
            }
            if(msg.type==="heatshift/master"){window.gate=msg.enabled;return msg.enabled}
            if(msg.type==="heatshift/appliances"){r.appliances=msg.items;window.loads=msg.items;return true}
            if(msg.type==="heatshift/defaults"){r.defaults=msg.settings;return true}
            let selected=msg.zone||r.selected
            if(msg.settings){window.airMode=msg.air_on_change;window.tuned=msg.external;r.zones.find(z=>z.id===selected).settings=msg.settings;return true}
            return {...r,enabled:!!window.gate,selected,history:r.histories[selected][msg.days]}
          }}
        }""",
            fixture,
        )
        page.set_viewport_size(dict(width=320, height=800))
        toggle = page.get_by_role("switch", name="Enable HeatShift")
        assert toggle.get_attribute("aria-checked") == "false"
        page.locator("#plot svg").wait_for()
        assert not page.locator(".sources").count()
        assert page.locator(".home-day").count() == 2
        assert page.locator(".hour").count() >= 47
        tomorrow = page.locator(".home-day").last
        tomorrow.locator(".hour").first.click()
        assert "00:00" in tomorrow.locator(".inspect").inner_text()
        page.evaluate("""() => {
            const panel=document.querySelector("heatshift-panel")
            const z=panel.zone
            window.original=z.data
            z.data={status:"learning",observed_target:23}
            panel.render()
        }""")
        assert not page.locator(".price-strip,.period").count()
        assert "23.0°C" in page.locator(".timing").inner_text()
        page.evaluate("""() => {
            const panel=document.querySelector("heatshift-panel")
            window.originalArmed=panel.zone.armed
            panel.zone.armed=false
            panel.r.enabled=true
            panel.zone.data.learning={observations:62, quarters:19, examples:15, windows:0,
              earliest:panel.r.now+177300,next_fit:panel.r.now+2400,relay_windows:7,
              changes:0, eligible:true}
            panel.render()
        }""")
        assert "62 readings" in page.locator(".learning").inner_text()
        assert page.locator(".learning progress").count() == 2
        assert page.locator(".learning").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        page.once("dialog", lambda dialog: dialog.dismiss())
        page.locator("[data-action=guide-start]").click()
        page.locator(".learning").screenshot(path=folder / "learning-320.png")
        page.evaluate("""() => {
            const panel=document.querySelector("heatshift-panel")
            panel.zone.guided={attempts:1}
            panel.render()
        }""")
        assert page.locator("[data-action=guide-stop]").count() == 1
        page.evaluate("""() => {
            const panel=document.querySelector("heatshift-panel")
            delete panel.zone.guided
            panel.zone.armed=window.originalArmed
            panel.r.enabled=false
        }""")
        page.evaluate("""() => {
            const panel=document.querySelector("heatshift-panel")
            const z=panel.zone
            const base=z.settings.base
            z.data={...window.original,energy:5.76,cost:0.576,schedule:Array.from({length:192},(_,i)=>({
                at:Math.floor(panel.r.now/900)*900+i*900,price:i===0?-3:10,
                target:base+(i<4?1:i>=100&&i<109?-0.5:0),phase:i===150?"Coast":"Maintain"}))}
            panel.render()
        }""")
        assert not page.locator(".price-strip").count()
        assert page.locator(".period .up").count() == 1
        assert page.locator(".period .down").count() == 1
        assert page.locator(".period .pause").count() == 1
        assert page.locator(".period").count() == 3
        assert "48 h" in page.locator(".timing").inner_text()
        assert page.locator(".timing").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        page.locator(".timing").screenshot(path=folder / "plan-320.png")
        page.evaluate("""() => {
            const panel=document.querySelector("heatshift-panel")
            panel.zone.data=window.original
            panel.render()
        }""")
        page.locator("[data-action=settings]").click()
        assert page.locator(".sources button").count() == 3
        assert page.locator(".sources .tag").evaluate_all(
            "labels=>labels.every(el=>el.scrollWidth<=el.clientWidth+1)"
        )
        page.locator("[data-action=source-load]").click()
        page.get_by_role("searchbox").fill("meter")
        page.locator("#picker").get_by_text("House meter", exact=False).click()
        page.locator("#picker .primary").click()
        page.locator(".sources").get_by_text("House meter").wait_for()
        assert page.evaluate("window.edit") == dict(
            type="heatshift/source", key="load", previous=None, entity_id="sensor.power"
        )
        assert not toggle.count()
        for key in ["price", "weather"]:
            page.locator(f"[data-action=source-{key}]").click()
            assert page.locator("#picker .matches button[aria-pressed=true]").count() == 1
            assert page.locator("#picker").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
            page.get_by_text("Cancel", exact=True).click()
        assert page.locator(".sources").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        assert page.locator("main").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        page.locator("#appliances summary").click()
        load = page.locator("#appliances fieldset").first
        load.locator("[name=meter]").select_option("sensor.charger")
        load.locator("[name=start]").select_option("sensor.next_charge")
        load.locator("[name=watts]").fill("5000")
        load.locator("[name=minutes]").fill("90")
        page.locator("#appliances .primary").click()
        page.get_by_text("Forecast settings saved.").wait_for()
        assert page.evaluate("window.loads")[0]["minutes"] == 90
        assert page.locator("main").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        page.locator("#defaults input[name=ideal]").fill("21.5")
        page.locator("#defaults .primary").click()
        page.get_by_text("Defaults saved.").wait_for()
        assert page.locator("#defaults input[name=ideal]").input_value() == "21.5"
        page.locator("[data-action=back]").click()
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        page.once("dialog", lambda dialog: dialog.dismiss())
        toggle.click()
        assert toggle.get_attribute("aria-checked") == "false"
        page.once("dialog", lambda dialog: dialog.accept())
        toggle.click()
        page.locator("[role=switch][aria-checked=true]").wait_for()
        for width in [1440, 1024, 768, 390, 320]:
            page.set_viewport_size(dict(width=width, height=950))
            page.locator("[data-action=settings]").click()
            assert page.locator("main").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
            if width in (1440, 390):
                page.screenshot(path=folder / f"settings-{width}.png")
            page.locator("[data-action=back]").click()
            assert page.locator(".power").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
            assert page.locator(".hour .mark").count() > 2
            assert page.locator(".hour .mark.reconstructed").count() == 2
            page.locator(".hour").nth(2).focus()
            assert "kWh vs estimate" in page.locator(".inspect").first.inner_text()
            assert page.locator(".explain").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
            if width in (1440, 390):
                page.locator(".explain").screenshot(path=folder / f"cards-{width}.png")
                page.locator(".power").screenshot(path=folder / f"home-{width}.png")
            page.locator('[data-action="past"]').click()
            for days in [7, 30, 1]:
                page.locator(f'[data-action="days-{days}"]').click()
                page.locator("svg").wait_for()
            page.locator("#relay-info summary").click()
            assert "6.70¢" in page.locator("#relay-info").inner_text()
            assert "matched cycles" in page.locator("#relay-info").inner_text()
            assert page.locator("main").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
            if width in (1440, 390):
                page.locator(".relays").first.screenshot(path=folder / f"relay-{width}.png")
            page.locator("#relay-info summary").click()
            assert "Grey idle" in page.locator("#plot").inner_text()
            assert "Insufficient evidence" in page.locator("main").inner_text()
            assert "Controlled heating" in page.locator("main").inner_text()
            for action in ["past", "future"]:
                page.locator(f'[data-action="{action}"]').click()
                if action == "past":
                    page.locator("#metric").select_option("plan_cost")
                    page.locator("svg").press("Home")
                    assert "HeatShift" in page.locator("#detail").inner_text()
                    page.locator("#metric").select_option("cost")
                else:
                    assert "4 + 4" not in page.locator("main").inner_text()
                for metric in ["probe", "price", "outside", "energy", "cost"]:
                    page.locator("#metric").select_option(metric)
                    page.locator("svg").press("ArrowLeft")
                    assert page.locator("main").evaluate("el=>el.scrollWidth<=el.clientWidth+1"), (
                        width,
                        metric,
                    )
                page.locator("h2").click()
                page.locator("heatshift-panel").evaluate("e=>e.scrollTop=0")
                if width in (1440, 390):
                    page.screenshot(path=folder / f"{action}-{width}.png")
            if page.locator("#cooling").count():
                page.locator("#cooling summary").click()
                assert page.locator("main").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
                page.locator("#cooling summary").click()
            page.locator('[data-action="tune"]').click()
            assert page.locator("dialog").is_visible()
            page.locator("#external summary").click()
            assert page.locator("#heat-source").input_value() == "climate.sauna"
            page.locator("#heat-source").select_option("switch.stove")
            assert not page.locator("#heat-temp").is_visible()
            page.locator("#heat-source").select_option("climate.sauna")
            page.locator("#heat-temp").fill("36")
            drying = page.locator("#heat-drying")
            is_floor = page.locator("heatshift-panel").evaluate("el=>el.zone.kind==='floor'")
            assert bool(drying.count()) == is_floor
            if is_floor:
                drying.check()
            assert page.locator("dialog").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
            page.locator("#external summary").click()
            if page.locator("#bands").evaluate("el=>el.open"):
                if width in (1440, 390):
                    page.screenshot(path=folder / f"tune-{width}.png")
                assert page.locator("dialog").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
                page.locator("input[name=mild_eur]").fill("0.1")
                page.locator("#bands summary").click()
                page.locator("#bounds summary").click()
            page.locator("#pauses summary").click()
            for key, value in (
                ("pause_limit", "30"),
                ("pause_buffer", "0.3"),
                ("pause_cents", "2"),
            ):
                page.locator(f"input[name={key}]").fill(value)
            assert page.locator("dialog").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
            page.locator("#pauses summary").click()
            page.locator("#air-on-change").check()
            page.locator("input[name=spread]").fill("4")
            page.locator("dialog .primary").click()
            page.locator("#notice").get_by_text("Settings saved", exact=False).wait_for()
            assert page.evaluate("window.airMode") is True
            assert page.evaluate("window.tuned.external_threshold") == 36
            assert page.evaluate("window.tuned.external_drying") == is_floor
            if width < 950:
                page.locator("#zone").select_option("1")
                page.locator("#zone").select_option("0")
            print(width, "ok")
        page.evaluate("""() => {
            const panel=document.querySelector("heatshift-panel")
            panel.zone.mode="tariff"
            panel.zone.data.published_quarters=135
            panel.render()
        }""")
        page.get_by_text("Tariff · preview only").wait_for()
        assert "33.75 h" in page.locator(".profile").inner_text()
        toggle.click()
        page.locator("[role=switch][aria-checked=false]").wait_for()
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    run(Path(sys.argv[1]))
