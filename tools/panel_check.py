"""Check the panel offline with a local replay or anonymized fixture."""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def check_navigation(page, url, script, setup):
    def action(name):
        return page.locator(f'[data-action="{name}"]')

    def visit(link):
        page.goto(link)
        page.add_script_tag(content=script)
        page.evaluate(*setup)

    page.evaluate("history.replaceState({from:'/dashboard'}, '', '?keep=1')")
    page.locator(".roomtile").first.click()
    page.locator("#plot svg").wait_for()
    room = page.url
    assert "room=" in room and "keep=1" in room
    assert page.evaluate("history.state.from") == "/dashboard"
    action("days-7").click()
    week = page.url
    assert "days=7" in week
    action("future").click()
    page.locator("#metric").select_option("price")
    page.wait_for_url("**metric=price")
    forecast = page.url
    assert "view=forecast" in forecast and "metric=price" in forecast
    action("future").click()
    page.go_back()
    page.wait_for_url(week)
    assert action("days-7").get_attribute("aria-pressed") == "true"
    page.go_forward()
    page.wait_for_url(forecast)
    assert page.locator("#metric").input_value() == "price"
    action("settings").click()
    modes = page.url
    action("prefs-sources").click()
    sources = page.url
    action("source-load").click()
    page.locator("#picker").wait_for()
    page.go_back()
    page.wait_for_url(sources)
    page.locator("#picker").wait_for(state="hidden")
    page.go_back()
    page.wait_for_url(modes)
    field = page.locator("#mode-preferences [name=away_hours]")
    field.select_option("2")
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.go_back()
    page.wait_for_url(modes)
    assert field.input_value() == "2"
    page.once("dialog", lambda dialog: dialog.accept())
    page.go_back()
    page.wait_for_url(forecast)
    action("tune").click()
    page.locator("dialog[open]").wait_for()
    page.keyboard.press("Escape")
    page.wait_for_url(forecast)
    page.locator("dialog[open]").wait_for(state="hidden")
    action("book-open").click()
    action("book-30").click()
    action("book-earlier").click()
    selected = page.locator(".day-bars button").nth(2)
    selected.click()
    page.wait_for_url("**date=20*")
    link = page.url
    assert "savings=30" in link and "until=" in link and "date=" in link
    page.reload()
    page.add_script_tag(content=script)
    page.evaluate(*setup)
    selected.wait_for()
    assert selected.get_attribute("aria-pressed") == "true"
    assert page.evaluate("window.bookQuery.zone") == setup[1]["zones"][0]["id"]
    page.go_back()
    page.wait_for_url(forecast)
    page.go_back()
    page.wait_for_url(week)
    page.go_back()
    page.wait_for_url(url + "?keep=1")
    page.locator(".roomtile").first.wait_for()
    visit(forecast)
    assert page.locator("#metric").input_value() == "price"
    assert action("future").get_attribute("aria-pressed") == "true"
    action("rooms").click()
    page.wait_for_url(url + "?keep=1")
    visit(url + "?dialog=stay-vacation")
    page.locator(".staydialog").wait_for()
    assert page.evaluate("window.stay===undefined && window.gate===undefined")
    page.locator(".dismiss").first.click()
    page.wait_for_url(url)
    visit(url + "?room=removed&dialog=tune")
    page.locator(".roomtile").first.wait_for()
    assert page.url == url
    assert not page.locator("dialog[open]").count()
    print("Navigation, deep links, unsaved settings and removed zones ok")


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
        household=dict(
            plan=dict(mode="auto", follow=False, start=None, end=None, lead=0), occupied=True
        ),
        appliances=[],
        observations=dict(config={}, latest=None),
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
        engine = getattr(pw, os.getenv("BROWSER_ENGINE", "chromium"))
        browser = engine.launch(executable_path=os.getenv("BROWSER_BIN"))
        page = browser.new_page()
        page.route("**/*", lambda route: route.abort())
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(2500)
        # A real same-origin address lets the browser handle Back, Forward and refresh.
        url = "https://ha.test/heatshift"
        page.route(
            url + "**",
            lambda route: route.fulfill(
                content_type="text/html",
                body='<body style="margin:0;height:100dvh;background:#101215"><heatshift-panel></heatshift-panel>',
            ),
        )
        page.goto(url)
        page.add_script_tag(content=script)
        setup = (
            """r=>{
          r.sources={load:null,weather:"weather.home",price:"sensor.price"}
          const states={}
          r.mode_defaults={home_hours:0,home_night:true,away_hours:0,away_drop:null,vacation_drop:null,lead:2,smart:false}
          const amount=(x,n=1,m=630,e=660)=>({difference:x,minutes:m,expected:e,rooms:n,through:r.now-900,usual:x==null?null:1.04+x,plan:x==null?null:1.04,relay:x==null?null:1.09})
          r.savings={today:amount(.142,2,1950,2040),remaining:amount(.075,2,600,600),tomorrow:amount(-.04,2,2880,2880)}
          const data=[.09,.08,-.03,.12,.19,.05,.14]
          for(const z of r.zones){
            z.settings.low=z.settings.base-1
            z.settings.away_drop=1
            z.away_target=z.settings.base-1
            z.reduction_targets=Array.from({length:21},(_,j)=>Math.max(z.settings.low,z.settings.base-.5*j))
            z.savings=z.armed?r.savings:{today:amount(null,0,0,0),remaining:amount(null,0,0,0),tomorrow:amount(null,0,0,0)}
          }
          window.report=msg=>{window.bookQuery=msg;let t=Date.parse(msg.until||'2026-12-22'),str=i=>new Date(t-i*86400000).toISOString().slice(0,10)
            return {today:'2026-12-22',forecast:r.savings,earlier:str(msg.days),later:msg.until?'2026-12-22':null,days:Array.from({length:msg.days},(_,i)=>({date:str(msg.days-i-1),...(msg.days===30&&[1,2,5,11].includes(i)?amount(null,0,0,0):amount(i===15?0:data[(i+35-msg.days)%7],msg.zone?1:2))}))}
          }
          for(const [entity_id,attributes] of [
            ["climate.sauna",{friendly_name:"Sauna"}],["switch.stove",{friendly_name:"Stove"}],
            ["sensor.wall",{unit_of_measurement:"°C",friendly_name:"Long fireplace name in the living room"}],
            ["sensor.reference",{unit_of_measurement:"°C"}],
            ["sensor.pumps",{unit_of_measurement:"kWh",state_class:"total_increasing"}],
            ["sensor.power",{unit_of_measurement:"W",friendly_name:"House meter"}],
            ["sensor.charger",{unit_of_measurement:"kW"}],["sensor.next_charge",{device_class:"timestamp"}],
            ["sensor.price",{raw_today:[{}]}],["weather.home",{temperature_unit:"°C"}]
          ])states[entity_id]={entity_id,attributes}
          document.querySelector("heatshift-panel").hass={states,callWS:async msg=>{
            if(msg.type==="heatshift/savings")return window.report(msg)
            if(msg.type==="heatshift/mode_defaults"){r.mode_defaults=msg.settings;window.modes=msg;return true}
            if(msg.type==="heatshift/source"){
              window.edit=msg
              r.sources[msg.key]=msg.entity_id
              return true
            }
            if(msg.type==="heatshift/presence"){window.stay=msg;return true}
            if(msg.type==="heatshift/master"){window.gate=msg.enabled;return msg.enabled}
            if(msg.type==="heatshift/observations"){
              window.observed=msg
              return r.observations={config:msg.config,latest:{at:r.now,samples:4,values:{hearth:{value:27},room:{value:20},ac_energy:{value:230},ac_power:{value:430}},
                fire:{phase:"likely",since:r.now-300},meters:{ac_energy:{kwh:2.41,through:r.now,cost:.26,minutes:120}}}}
            }
            if(msg.type==="heatshift/appliances"){r.appliances=msg.items;window.loads=msg.items;return true}
            if(msg.type==="heatshift/defaults"){r.defaults=msg.settings;return true}
            let selected=r.histories[msg.zone]?msg.zone:r.selected
            if(msg.settings){window.airMode=msg.air_on_change;window.tuned=msg.external;r.zones.find(z=>z.id===selected).settings=msg.settings;return true}
            return {...r,enabled:!!window.gate,selected,history:r.histories[selected][msg.days]}
          }}
        }""",
            fixture,
        )
        page.evaluate(*setup)
        page.set_viewport_size(dict(width=320, height=800))
        toggle = page.get_by_role("switch", name="Enable HeatShift")
        assert toggle.get_attribute("aria-checked") == "false"
        page.locator(".roomtile").first.wait_for()
        assert page.locator(".roomtile").count() == len(fixture["zones"])
        assert not page.locator("#zone,aside,#plot").count()
        assert not page.locator(".sources").count()
        assert page.locator(".home-day").count() == 2
        assert page.locator(".hour").count() >= 47
        tomorrow = page.locator(".home-day").last
        tomorrow.locator(".hour").first.click()
        assert "00:00" in tomorrow.locator(".inspect").inner_text()
        page.locator("[data-action=book-open]").click()
        assert page.locator(".day-bars button").count() == 7
        assert "zone" not in page.evaluate("window.bookQuery")
        assert page.locator(".bar-amount").count() == 7
        selected = page.locator(".day-bars [aria-pressed=true]")
        page.locator("#outlook summary").click()
        assert "excluded from the history total" in page.locator("#outlook").inner_text()
        selected.press("Home")
        assert selected.get_attribute("data-action") == "book-2026-12-16"
        assert not page.locator("#outlook").count()
        page.locator("heatshift-panel").evaluate("panel=>panel.refresh()")
        assert selected.get_attribute("data-action") == "book-2026-12-16"
        assert selected.evaluate("el=>el===el.getRootNode().activeElement")
        selected.press("End")
        selected.press("ArrowLeft")
        assert selected.get_attribute("data-action") == "book-2026-12-21"
        page.locator("[data-action=book-30]").click()
        assert page.locator(".day-bars button").count() == 30
        assert page.locator(".day-bars small").evaluate_all(
            "labels=>labels.length===6 && labels.every(el=>el.offsetHeight<22)"
        )
        page.locator("[data-action=book-2026-11-24]").click()
        assert "Excluded from the total" in page.locator(".empty").inner_text()
        page.locator("[data-action=book-2026-12-08]").click()
        assert "€0.00" in page.locator(".figures").inner_text()
        page.locator(".day-bars button:has(.loss)").first.click()
        assert "Extra cost" in page.locator(".figures").inner_text()
        page.locator("[data-action=book-earlier]").click()
        assert page.evaluate("window.bookQuery.until") == "2026-11-22"
        page.locator("[data-action=book-later]").click()
        assert "until" not in page.evaluate("window.bookQuery")
        page.locator("[data-action=book-back]").click()
        page.locator(".roomtile").first.click()
        page.locator("#plot svg").wait_for()
        assert not page.locator(".roomtile").count()
        plot = page.locator("#plot svg[tabindex]").first
        plot.press("Home")
        plot.press("ArrowRight")
        chosen = plot.get_attribute("aria-valuenow")
        page.locator("heatshift-panel").evaluate("panel=>panel.refresh()")
        assert plot.get_attribute("aria-valuenow") == chosen
        assert plot.evaluate("el=>el===el.getRootNode().activeElement")
        page.locator(".room-saving").click()
        assert page.evaluate("window.bookQuery.zone") == fixture["zones"][0]["id"]
        page.locator("[data-action=book-back]").click()
        page.evaluate("""() => {
            const panel=document.querySelector("heatshift-panel")
            const z=panel.zone
            window.original=z.data
            z.data={status:"learning",observed_target:23}
            panel.render()
        }""")
        assert not page.locator(".price-strip,.period").count()
        page.locator("#plan").evaluate("el=>el.open=true")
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
        page.locator("#plan").evaluate("el=>el.open=true")
        assert "48 h" in page.locator(".timing").inner_text()
        assert page.locator(".timing").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        page.locator(".timing").screenshot(path=folder / "plan-320.png")
        page.evaluate("""() => {
            const panel=document.querySelector("heatshift-panel")
            const now=Math.floor(panel.r.now/900)*900, base=panel.zone.settings.base
            window.oldHouse=panel.r.household
            panel.r.household={plan:{mode:"vacation",smart:true,start:now-7200,end:now+14400,lead:3}}
            panel.zone.data={action:"away",status:"controlling",away:true,
              arrival:{start:now+7200,end:now+14400,air:21,probe:base-.1,method:"smart"},
              schedule:Array.from({length:24},(_,i)=>({at:now+i*900,away:i<8,target:base-(i<8?1:0)}))}
            panel.r.history.changes=["away","using stored heat","maintaining"].map((action,i)=>({
                at:now-3600*(i+1),decision:{action,target:[base-1,base-.5,base][i],status:"controlling"}
            }))
            panel.render()
        }""")
        page.locator("#decisions summary").click()
        assert "Expected at" in page.locator(".arrival").inner_text()
        assert page.locator(".logrow").count() == 3
        assert page.locator(".timing").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        page.locator(".timing").screenshot(path=folder / "return-320.png")
        page.evaluate("""() => {
            const panel=document.querySelector("heatshift-panel")
            panel.r.household=window.oldHouse
            delete panel.r.history.changes
            panel.zone.data=window.original
            panel.render()
        }""")
        page.locator("[data-action=settings]").click()
        modes = page.locator("#mode-preferences")
        modes.locator("[name=away_hours]").select_option("2")
        page.once("dialog", lambda dialog: dialog.dismiss())
        page.locator("[data-action=prefs-sources]").click()
        assert modes.locator("[name=away_hours]").input_value() == "2"
        page.locator("[data-action=discard-modes]").click()
        assert modes.locator("[name=away_hours]").input_value() == "0"
        modes.locator("[name=away_hours]").select_option("8")
        modes.locator("[name=vacation_drop]").select_option("2")
        assert "Limited" in modes.locator("#target-table").inner_text()
        assert modes.locator("#target-table td").first.evaluate(
            "e=>getComputedStyle(e).color===getComputedStyle(e.closest('main')).color"
        )
        modes.locator("[name=home_night]").uncheck()
        modes.locator(".primary").click()
        assert page.evaluate("window.modes.settings.away_hours") == 8
        assert not page.evaluate("window.modes.settings.home_night")
        assert page.evaluate("window.stay===undefined&&window.gate===undefined")
        assert modes.locator("[name=away_hours]").input_value() == "8"
        page.locator("[data-action=prefs-sources]").click()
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
        observe = page.locator("#observe")
        observe.locator("summary").first.click()
        chosen = dict(
            hearth="sensor.wall",
            room="sensor.reference",
            ac_energy="sensor.pumps",
            ac_power="sensor.power",
        )
        for key, eid in chosen.items():
            observe.locator(f"[name={key}]").select_option(eid)
        assert observe.evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        observe.locator(".primary").click()
        observe.get_by_text("Saved · Sampling starts when HeatShift is on").wait_for()
        assert page.evaluate("window.observed.config") == chosen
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
        page.locator("[data-action=prefs-heating]").click()
        page.locator("#defaults input[name=ideal]").fill("21.5")
        page.locator("#defaults .primary").click()
        page.get_by_text("Defaults saved.").wait_for()
        assert page.locator("#defaults input[name=ideal]").input_value() == "21.5"
        page.locator("[data-action=back]").click()
        page.locator("[data-action=rooms]").click()
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        page.once("dialog", lambda dialog: dialog.dismiss())
        toggle.click()
        assert toggle.get_attribute("aria-checked") == "false"
        page.once("dialog", lambda dialog: dialog.accept())
        toggle.click()
        page.locator("[role=switch][aria-checked=true]").wait_for()
        page.locator(".observed").get_by_text("Likely fire").wait_for()
        assert "2.41 kWh" in page.locator(".observed").inner_text()
        for mode in ("home", "away", "auto", "vacation"):
            page.locator(f"[data-action=stay-{mode}]").click()
            form = page.locator("#stay")
            if mode != "auto":
                assert form.locator("select").bounding_box()["height"] >= 44
            if mode == "vacation":
                form.locator("[name=end]").fill("2031-02-25T18:00")
                form.locator("[name=lead]").select_option("0")
                form.locator("[name=smart]").check()
                assert form.locator("[name=lead]").input_value() == "2"
                form.locator("[name=lead]").select_option("3")
            if mode == "away":
                assert form.locator("[name=hours]").input_value() == "8"
                form.locator("[name=hours]").select_option("4")
            if mode == "auto":
                form.locator("[name=follow]").check()
                form.locator("[name=delay]").select_option("60")
            assert form.evaluate("el=>el.scrollWidth<=el.clientWidth+1")
            form.locator(".primary").click()
            sent = page.evaluate("window.stay.settings")
            assert sent["mode"] == mode
            if mode == "vacation":
                assert sent["smart"] and sent["lead"] == 3 and sent["end"] == "2031-02-25T18:00"
            if mode == "away":
                assert sent["hours"] == 4
            if mode == "auto":
                assert sent["follow"] and sent["delay"] == 60
        for width in [1440, 1024, 768, 390, 320]:
            page.set_viewport_size(dict(width=width, height=920))
            page.locator(".roomtile").first.wait_for()
            for selector in (".housebar", ".glance", ".staytabs", ".observed"):
                assert page.locator(selector).evaluate("el=>el.scrollWidth<=el.clientWidth+1")
            if width in (1440, 390):
                page.evaluate("""() => {
                  const panel=document.querySelector("heatshift-panel")
                  window.oldZones=panel.r.zones
                  panel.r.zones=structuredClone(window.oldZones)
                  panel.r.household.plan.follow=true
                  panel.r.zones.forEach((z,i)=>{
                    z.armed=i===0||i===2
                    z.data.status=z.armed?"controlling":"learning"
                    z.data.observed_target=z.settings.base
                    z.away_target=z.settings.base-1
                    z.data.schedule=[{at:panel.r.now,target:z.settings.base},{at:panel.r.now+7200,target:z.settings.base-.5}]
                  })
                  panel.render()
                }""")
                page.evaluate("document.querySelector('heatshift-panel').scrollTop=0")
                page.screenshot(path=folder / f"household-{width}.png")
                page.locator("[data-action=stay-vacation]").click()
                page.locator("#stay [name=start]").fill("2031-02-19T13:00")
                page.locator("#stay [name=end]").fill("2031-02-25T18:00")
                page.locator("#stay [name=smart]").check()
                page.locator(".staydialog").screenshot(path=folder / f"vacation-{width}.png")
                page.locator(".dismiss").first.click()
                page.evaluate("""() => {
                  const panel=document.querySelector("heatshift-panel")
                  panel.r.zones=window.oldZones
                  panel.render()
                }""")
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
            if width in (1440, 390):
                page.locator(".power").screenshot(path=folder / f"home-{width}.png")
            page.locator(".roomtile").first.click()
            assert page.locator(".explain").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
            if width in (1440, 390):
                page.locator(".explain").screenshot(path=folder / f"cards-{width}.png")
            page.locator('[data-action="past"]').click()
            for days in [7, 30, 1]:
                page.locator(f'[data-action="days-{days}"]').click()
                page.locator("#plot svg").wait_for()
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
                    page.locator("#plot svg").press("Home")
                    assert "HeatShift" in page.locator("#detail").inner_text()
                    page.locator("#metric").select_option("cost")
                else:
                    assert "4 + 4" not in page.locator("main").inner_text()
                for metric in ["probe", "price", "outside", "energy", "cost"]:
                    page.locator("#metric").select_option(metric)
                    page.locator("#plot svg").press("ArrowLeft")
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
            page.locator("[data-action=rooms]").click()
            if width < 950:
                page.locator(".roomtile").nth(1).click()
                page.locator("[data-action=rooms]").click()
            print(width, "ok")
        page.locator(".roomtile").first.click()
        page.evaluate("""() => {
            const panel=document.querySelector("heatshift-panel")
            panel.zone.mode="tariff"
            panel.zone.data.published_quarters=135
            panel.render()
        }""")
        page.get_by_text("Tariff · preview only").wait_for()
        assert "33.75 h" in page.locator(".profile").inner_text()
        page.locator("[data-action=rooms]").click()
        toggle.click()
        page.locator("[role=switch][aria-checked=false]").wait_for()
        check_navigation(page, url, script, setup)
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    run(Path(sys.argv[1]))
