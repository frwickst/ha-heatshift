"""Offline responsive checks for the Lovelace card using an observed zone and price horizon."""

import argparse
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

from custom_components.heatshift.planner import Policy, make_slots, plan
from custom_components.heatshift.thermal import fit, initial, quarters
from tools.replay import load


def payload(path):
    tz = ZoneInfo("Europe/Helsinki")
    p = load(path)
    q = quarters(p)
    quotes = {x.ts: x.price for x in p if x.ts % 900 == 0 and x.price is not None}
    i = next(
        i
        for i, x in enumerate(q)
        if i >= len(q) * 0.75
        and datetime.fromtimestamp(x.ts, tz).hour == 0
        and len(make_slots(x.ts, quotes, x.outside, tz)) >= 32
    )
    x = q[i]
    model = fit(q[:i])
    slots = make_slots(x.ts, quotes, x.outside, tz)
    policy = Policy(23.5, 24.5, 26, air_low=19.0, air_high=23.0)
    d = plan(model, initial(x, q[i - 1]), slots, policy)
    return {
        "zone": "Living room",
        "kind": "floor",
        "status": "advisory",
        "probe": x.probe,
        "base": policy.base,
        "predicted": d.states[7].probe,
        "action": d.reason,
        "schedule": [
            {"price": s.price, "at": s.ts, "target": a, "probe": st.probe}
            for s, a, st in zip(slots, d.path, d.states, strict=True)
        ],
    }


def check(directory):
    data = payload(directory / "zone0.csv")
    script = Path("custom_components/heatshift/static/heatshift-card.js").read_text()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.getenv("BROWSER_BIN"), args=["--disable-background-networking"]
        )
        page = browser.new_page(offline=True, device_scale_factor=2)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_content("""<style>body{background:#101216;color:#f5f5f6;--secondary-text-color:#a2aab5;font:14px system-ui}
            ha-card{background:#17191e;border:1px solid #2c3036;border-radius:4px}</style>
            <heatshift-card></heatshift-card>""")
        page.add_script_tag(content=script)
        page.evaluate(
            """a=>{const c=document.querySelector('heatshift-card');c.setConfig({entity:'sensor.test'});
            c.hass={config:{time_zone:'Europe/Helsinki'},states:{'sensor.test':{attributes:a}}}}""",
            data,
        )
        card = page.locator("heatshift-card")
        assert page.locator(".bar").count() == len(data["schedule"])
        for width in [310, 390, 512, 1100]:
            page.set_viewport_size({"width": width, "height": 520})
            assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
            assert page.locator(".plot").evaluate("n=>n.scrollWidth<=n.clientWidth+1")
            if width == 512:
                card.screenshot(path=str(directory / "card.png"))
        page.evaluate(
            """a=>{
            const start=a.schedule[0].at
            a.schedule=Array.from({length:192},(_,i)=>({...a.schedule[0],at:start+900*i,target:a.base}))
            document.querySelector("heatshift-card").hass={config:{time_zone:"Europe/Helsinki"},states:{"sensor.test":{attributes:a}}}
        }""",
            data,
        )
        page.set_viewport_size({"width": 320, "height": 520})
        assert page.locator(".bar").count() == 192
        assert page.locator(".plot").evaluate("n=>n.scrollWidth<=n.clientWidth+1")
        # Synthetic coast overlay, independent of the recorded schedule.
        data["schedule"][0]["phase"] = "Coast"
        page.evaluate(
            """a=>{document.querySelector("heatshift-card").hass={config:{time_zone:"Europe/Helsinki"},states:{"sensor.test":{attributes:a}}}}""",
            data,
        )
        assert page.get_by_text("Off", exact=True).count() == 1
        assert page.locator(".run").first.inner_text() == "⏻"
        assert "Off" in page.locator(".bar").first.get_attribute("title")
        page.evaluate("document.querySelector('heatshift-card').hass={states:{}}")
        assert page.get_by_text("Check entity").count() == 1
        assert not errors, errors
        print("Card checked at four widths and missing input,", len(data["schedule"]), "bars")
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    check(parser.parse_args().directory)
