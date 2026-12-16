// Self-contained Lovelace resource. Only consumes HA state already in the frontend.
class HeatShiftCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode:"open"});
  }

  setConfig(config) {
    if (!config.entity?.startsWith("sensor.")) throw new Error("Choose a Recommended target sensor");
    this.config = config;
    this.previous = null;
    if (this.latest) this.hass = this.latest;
  }

  getCardSize() { return 5; }

  set hass(hass) {
    this.latest = hass;
    if (!this.config) return;
    const entity = hass.states[this.config.entity];
    if (entity && entity === this.previous) return;
    this.previous = entity;
    const a = entity?.attributes ?? {};
    const plan = Array.isArray(a.schedule) ? a.schedule.filter(s =>
      [s.at,s.price,s.target,s.probe].every(Number.isFinite)).slice(0,192) : [];
    const el = (parent, tag, cls, content) => {
      const n = document.createElement(tag);
      if (cls) n.className = cls;
      if (content !== undefined) n.textContent = content;
      parent.append(n);
      return n;
    };
    const view = document.createDocumentFragment();
    el(view,"style","",`
      :host{display:block;color:var(--primary-text-color,#f3f4f6)}
      ha-card{display:block;box-sizing:border-box;padding:17px 18px 14px;container-type:inline-size}
      header,footer,.row{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
      header{margin-bottom:19px}
      button{color:inherit;background:none;border:none;padding:0;cursor:pointer;font:600 16px/1.35 var(--primary-font-family,system-ui);overflow-wrap:anywhere;text-align:left}
      small,label,footer,.axis{font:500 11px/1.4 var(--primary-font-family,system-ui);color:var(--secondary-text-color,#a3a8b2)}
      small,label{text-transform:uppercase;letter-spacing:1.35px}
      small{border-left:3px solid #78b4a3;padding-left:7px;letter-spacing:1px}
      .metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
      .number{font:500 clamp(20px,6.2cqw,26px)/1.45 var(--primary-font-family,system-ui);font-variant-numeric:tabular-nums}
      .accent,.up{color:var(--heatshift-accent,#ff8739)}
      .down{color:var(--heatshift-cool,#79b6a4)}
      .plot{height:94px;display:grid;gap:min(1px,.17cqw);align-items:end;position:relative;margin:25px 0 6px}
      .bar{position:relative;background:currentColor;opacity:.92;min-height:1px}
      .run{position:absolute;top:-21px;line-height:16px;text-align:center;border-bottom:1.5px solid currentColor;font-size:14px;font-weight:600;white-space:nowrap;display:flex;justify-content:center}
      .flat{color:var(--secondary-text-color,#989fab);opacity:.55}
      .axis{display:flex;justify-content:space-between;font-variant-numeric:tabular-nums}
      .row{margin-top:16px;border-top:1px solid var(--divider-color,#2b2e33);padding-top:12px}
      .row span{letter-spacing:.1px;font-size:12px}
      footer{margin-top:14px;font-size:12px}
      p{font-size:14px;color:var(--secondary-text-color);line-height:1.55}
      @container(max-width:300px){small,label{font-size:10px;letter-spacing:.6px}.row{align-items:flex-start}}
    `);
    const card = el(view,"ha-card");
    const header = el(card,"header");
    const title = el(header,"button","",this.config.title || a.zone || "Heating");
    title.onclick = () => this.dispatchEvent(new CustomEvent("hass-more-info",{
      bubbles:true,composed:true,detail:{entityId:this.config.entity}
    }));
    el(header,"small","",a.status || (entity ? "Waiting" : "Check entity"));
    const temp = v => Number.isFinite(v) ? v.toFixed(1)+"°" : "—";
    const metrics = el(card,"div","metrics");
    for (const [label,v] of [[a.kind==="floor" ? "Floor" : "Room",a.probe],["Suggested",plan[0]?.target],["In 2 hours",a.predicted]]) {
      const box = el(metrics,"div");
      el(box,"label","",label);
      el(box,"div","number"+(label==="Suggested"?" accent":""),plan[0]?.phase==="Coast"&&label==="Suggested"?"Off":temp(v));
    }
    if (plan.length) {
      const row = el(card,"div","row");
      el(row,"label","","Price · c/kWh · "+plan.length/4+" h");
      const key = el(row,"div");
      const values = plan.map(s=>s.price);
      el(key,"span","",Math.min(...values).toFixed(1)+" – "+Math.max(...values).toFixed(1));
      const chart = el(card,"div","plot");
      chart.style.gridTemplateColumns="repeat("+plan.length+",minmax(0,1fr))";
      const top=Math.max(.1,...plan.map(s=>s.price)),bottom=Math.min(0,...plan.map(s=>s.price));
      const day = t => new Date(t*1000).toLocaleDateString("en-GB",{day:"numeric",month:"short",timeZone:hass.config?.time_zone});
      const hour = t => new Date(t*1000).toLocaleTimeString("en-GB",{hour:"2-digit",minute:"2-digit",timeZone:hass.config?.time_zone});
      chart.setAttribute("role","img");
      chart.setAttribute("aria-label","Electricity price and proposed heating adjustments, one bar every 15 minutes");
      const directionOf=s=>s.phase==="Coast"?-2:Math.sign(s.target-a.base)
      const display=s=>s.phase==="Coast"?"Off":temp(s.target)
      for (const slot of plan) {
        const bar=el(chart,"div","bar "+(slot.phase==="Coast"?"down":slot.target>a.base?"up":slot.target<a.base?"down":"flat"));
        bar.style.height=Math.max(1,100*Math.abs(slot.price)/(top-bottom))+"%";
        bar.style.bottom=100*(Math.min(0,slot.price)-bottom)/(top-bottom)+"%";
        bar.title=day(slot.at)+" "+hour(slot.at)+" · "+slot.price.toFixed(2)+" c/kWh · "+display(slot);
      }
      for(let i=0;i<plan.length;){
        const direction = directionOf(plan[i]);
        let j=i+1;
        while(j<plan.length && directionOf(plan[j])===direction) j++;
        if(direction){
          const marker=el(chart,"div",direction>0?"run up":"run down",direction===-2?"⏻":direction>0?"↑":"↓");
          marker.style.left=(100*i/plan.length)+"%";
          marker.style.width="calc("+(100*(j-i)/plan.length)+"% - 1px)";
        }
        i=j;
      }
      const axis=el(card,"div","axis");
      for (let i=0;i<5;i++) {
        const at=plan[0].at+Math.round(plan.length*i/4)*900;
        const tick=el(axis,"span","",hour(at));
        el(tick,"br");
        el(tick,"span","",day(at));
      }
      const footer=el(card,"footer");
      const next=plan.find(s=>display(s)!==display(plan[0]));
      const reason=a.action || "Forecast";
      el(footer,"span","",reason.charAt(0).toUpperCase()+reason.slice(1));
      if (next) el(footer,"span","","Next "+day(next.at)+" "+hour(next.at)+" · "+display(next));
    } else {
      el(card,"p","",entity?"Recommendations appear when temperatures, prices and validation are available.":"Select the zone’s Recommended target sensor.");
    }
    this.shadowRoot.replaceChildren(view);
  }
}
if (!customElements.get("heatshift-card")) {
  customElements.define("heatshift-card", HeatShiftCard);
  window.customCards = window.customCards || [];
  window.customCards.push({type:"heatshift-card",name:"HeatShift",description:"Temperature and quarter-hour heating plan"});
}
