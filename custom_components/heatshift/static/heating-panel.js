const css=`*{box-sizing:border-box}
:host{display:block;color-scheme:dark;font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;color:#f5f5f6;--ink:#ff8a40;--mint:#8dc7b6;--sub:#adb3be;--border:#303338;--panel:#191b1f;background:#101215;height:100%;overflow:auto}
main{max-width:1320px;margin:auto;padding:20px clamp(14px,3vw,44px) 60px}
header,.row,.pair,nav,.tools{display:flex;align-items:center;gap:12px}
.row,nav,.tools{justify-content:space-between}
header{margin-bottom:16px;flex-wrap:wrap}
.master{background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:14px 16px;margin-bottom:16px;display:flex;align-items:center;gap:14px}
.master>div{flex:1}
.master button{padding:0 6px;min-width:52px;min-height:44px;border:0}
.master button span{display:block;width:44px;border-radius:20px;padding:4px;background:#51545c}
.master button span:after{content:"";display:block;width:18px;height:18px;border-radius:50%;background:white}
.master button[aria-checked=true] span{background:#31735e}
.master button[aria-checked=true] span:after{margin-left:auto}
.standby{max-width:660px;margin:32px auto}
.standby .row{padding:14px 0;border-bottom:1px solid var(--border);overflow-wrap:anywhere}
.standby .row small{flex-shrink:0}
.standby a{display:inline-block;margin-top:18px}
header a:first-of-type{margin-left:auto}
h1,h2,h3,p{margin:0}h1{font-size:23px;font-weight:550;letter-spacing:-.7px}h2{font-size:28px;letter-spacing:-.7px;font-weight:550;overflow-wrap:anywhere}h3{font-size:17px;font-weight:550}p,small,summary{color:var(--sub);font-size:13px}
button,input,select,a{font:inherit;text-decoration:none;color:inherit;cursor:pointer;padding:9px 14px;border:1px solid var(--border);border-radius:6px;background:transparent;min-height:42px}
button:hover,a:hover,select:hover{background:#24272b}
:focus-visible{outline:2px solid var(--ink);outline-offset:3px}
a,button,select{font-size:14px}button:disabled{opacity:.5;cursor:default}
.primary{color:#141519;background:var(--ink);border:0;font-weight:600}.primary:hover{background:#ffab70}
.shell{display:grid;grid-template-columns:235px minmax(0,1fr);gap:clamp(16px,2.6vw,36px)}
aside{border-right:1px solid var(--border);padding-right:20px}
.group{padding:10px 0 15px 10px;margin-bottom:8px;border-bottom:1px solid var(--border)}.group .pair{display:block}.group b{font-size:26px;font-weight:500;display:block;margin:4px 0}.group .tag{padding:0}.zone{width:100%;margin:2px 0;text-align:left;border:1px solid transparent;padding:13px 10px}
.zone[aria-pressed=true]{background:#22252a;border-color:#393c42;box-shadow:inset 3px 0 var(--ink)}
.zone span{overflow-wrap:anywhere}.zone small{display:block;margin-top:3px}
.tag,dt{font-size:11px;color:var(--sub);font-weight:550;letter-spacing:1.55px;text-transform:uppercase}
aside .tag{padding:9px 10px}aside a{margin-top:16px;display:block;text-align:center}
.mint{color:var(--mint)}.orange{color:var(--ink)}
.tabs{display:flex;background:#111316;padding:3px;gap:2px;border-radius:7px;border:1px solid #2b2e33}
.tabs button{flex:1;white-space:nowrap;min-height:36px;border:none;color:var(--sub);padding:7px 14px}
.tabs button[aria-pressed=true]{background:#30343a;color:white}
nav{margin:22px 0 14px;flex-wrap:wrap}
.metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
.box{background:var(--panel);border:1px solid var(--border);border-radius:7px;padding:18px}
.metric strong{display:block;font-size:clamp(24px,2.25vw,35px);font-weight:500;line-height:1.4;margin:6px 0;letter-spacing:-1px}
.compare{margin-top:12px}.chart{margin:12px 0}.tools{flex-wrap:wrap}.tools select{background:#14161a}
svg{display:block;width:100%;touch-action:pan-y}svg text{font:12px system-ui;fill:var(--sub)}
.detail{display:flex;gap:7px 18px;align-items:center;flex-wrap:wrap;border-top:1px solid var(--border);padding-top:13px;font-size:13px}
.detail span{color:var(--sub)}.detail b{font-weight:500;color:#fff}
.explain{display:grid;grid-template-columns:1fr 1fr;gap:12px}.explain p{margin-top:6px}
summary{cursor:pointer;padding:10px 0}
.choice{display:block;color:#fff;background:#23262b;padding:12px;border-radius:6px;margin:12px 0}
.choice input{accent-color:var(--ink);width:20px;min-height:20px;margin:0}
form details{border-top:1px solid var(--border)}form summary{font-size:15px;color:#fff;padding:14px 0}
dialog{scroll-padding-bottom:85px}form > .row:last-child{position:sticky;bottom:-22px;background:var(--panel);padding:12px 0}
.profile{margin:12px 0;border-left:3px solid var(--ink);padding:13px 16px}
.profile p{margin-top:5px}.profile .row{flex-wrap:wrap}
dialog{background:var(--panel);border:1px solid #41454a;border-radius:10px;color:inherit;width:min(470px,94vw);padding:22px;max-height:85dvh}
dialog::backdrop{background:#000a}label{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:12px 0}
input{width:100px;background:#111316;cursor:text}dialog p{margin:14px 0}
#err{color:#ffb194}.notice{padding:10px 0}
.mobile{display:none}[data-action=tune]{white-space:nowrap}.hamb{border:0;padding:5px;font-size:22px}
.sources{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:6px 0 22px}
.sources button{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:3px 8px;align-items:center;text-align:left;background:var(--panel)}
.sources button:hover,.matches button:hover{background:#24272b}
.sources button:after{content:"›";grid-area:1/2/3/3;color:var(--sub);font-size:20px}
.sources button span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#picker input,#picker .matches button{width:100%}
.matches{overflow:auto;max-height:min(32dvh,290px);margin:10px 0}
.matches button{display:block;text-align:left;overflow-wrap:anywhere;border-color:transparent}
.matches button[aria-pressed=true]{background:#24272b;border-color:var(--ink)}
.matches small{display:block}
#picker [role=alert]{color:#ffb194;overflow-wrap:anywhere}
@media(max-width:650px){.sources{grid-template-columns:1fr;gap:5px}.sources button{grid-template-columns:112px minmax(0,1fr) auto;min-height:44px}.sources button:after{grid-area:1/3}.sources button span:nth-child(2){text-align:right}}
@media(max-width:950px){.sep{display:none}.shell{grid-template-columns:minmax(0,1fr);gap:14px}.mobile{display:flex}.mobile select{flex:1;min-width:0;background:#191b1f}aside{display:none}header{margin-bottom:14px}}
@media(max-width:600px){main{padding-top:10px}.box{padding:13px}.metrics,.explain{gap:7px}.explain{grid-template-columns:1fr}h1{font-size:19px}h2{font-size:24px}.row,header{gap:8px}.metrics{grid-template-columns:1fr 1fr}.metric:first-child{grid-column:span 2;display:grid;grid-template-columns:1fr auto;align-items:center}.metric:first-child strong{grid-row:span 2;margin:0;font-size:32px}.tag{font-size:10px}.tabs{width:100%}nav{gap:10px;margin-top:15px}.detail{display:grid;grid-template-columns:1fr 1fr;gap:6px}.detail .date{grid-column:span 2}button,a,select{padding:9px 10px}.tools{gap:6px}.tools h3{font-size:15px}p,small{font-size:12px}.tabs button{padding:7px 9px}.metric strong{font-size:23px}.metric{padding:11px}header a{font-size:13px}}
@media(max-width:365px){.tools select{width:100%}.tag{letter-spacing:1px}.metric:first-child strong{font-size:26px}.row{flex-wrap:wrap}}`
const html = s => String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))
const num=(v,n=1,unit="")=>Number.isFinite(v)?v.toFixed(n)+unit:"—"
const eur=v=>Number.isFinite(v)?`${v<0?"−":""}€${Math.abs(v).toFixed(2)}`:"—"
const labels={cost:"Cost · €",plan_cost:"Compare costs · €",energy:"Energy · kWh",probe:"Temperature · °C",price:"Price · c/kWh",outside:"Outside range · min"}
const settings={low:"Lowest target · °C",base:"Usual target · °C",high:"Highest target · °C",air_low:"Minimum air · °C",air_high:"Maximum air · °C",spread:"Price spread · c/kWh"}
const prefs={ideal:"Preferred · °C",normal_min:"Normal minimum · °C",normal_max:"Normal maximum · °C",boost_max:"Preheat up to · °C",peak_margin:"Peak above average · c/kWh",mild_min:"Mild minimum · °C",mild_eur:"Extra saving · €",deep_min:"Deep minimum · °C",deep_eur:"Extra saving · €"}
const field=(key,label,value)=>`<label>${label}<input type="number" step="any" name="${key}" required value="${value}"></label>`
const add="/config/integrations/dashboard/add?domain=heatshift"
const manage="/config/integrations/integration/heatshift"
const tile=(label,value,info,color="")=>`<div class="metric box"><div class="tag">${label}</div><strong class="${color}">${value}</strong><small>${info}</small></div>`
const tab=(k,active,text)=>`<button data-action="${k}" aria-pressed="${active}">${text}</button>`
const shared={
 load:["Main power","Select the whole-home meter in W or kW. Individual circuit meters stay with their zones."],
 weather:["Weather","Select a weather provider in °C. Zones with their own outdoor thermometer keep using it for measurements."],
 price:["Electricity price","Select a price sensor with timestamped prices for today or tomorrow, such as Nord Pool."]
}
class HeatShiftPanel extends HTMLElement{
 constructor(){
  super()
  this.attachShadow({mode:"open"})
  this.days=1
  this.metric="cost"
  this.seq=0
  this.root=this.shadowRoot
  this.root.addEventListener("click",e=>this.clickAction(e.target.closest("button")?.dataset.action))
  this.root.addEventListener("change",e=>{
    if(e.target.id==="savings")this.root.querySelector("#bands").open=e.target.checked
    if(e.target.id==="zone") this.load(e.target.value)
    if(e.target.id==="metric"){this.metric=e.target.value;this.chart()}
  })
  this.root.addEventListener("submit",e=>this.save(e))
  this.observer=new ResizeObserver(()=>this.chart())
 }
 connectedCallback(){
   this.observer.observe(this)
   this.timer=setInterval(()=>{if(!document.hidden&&!this.root.querySelector("dialog[open]"))this.load(this.zone?.id)},60000)
   if(this.h)this.load(this.zone?.id)
 }
 disconnectedCallback(){clearInterval(this.timer);this.observer.disconnect();this.seq++}
 set hass(v){const init=!this.h;this.h=v;if(init&&this.isConnected)this.load()}
 async load(id){
  const n=++this.seq
  if(!this.zone)this.root.innerHTML=`<style>${css}</style><main>Reading local history…</main>`
  try{
    const r=await this.h.callWS({type:"heatshift/overview",zone:id,days:this.days})
    if(n!==this.seq)return
    this.r=r
    this.zone=r.zones.find(z=>z.id===r.selected)
    this.render()
  }catch(err){
    if(n===this.seq)this.root.innerHTML=`<style>${css}</style><main><p>${html(err.message||"Unable to load heating data.")}</p><button data-action="retry">Retry</button></main>`
  }
 }
 async toggleMaster(){
   const value=!this.r.enabled
   if(value&&!window.confirm("Start HeatShift observation for all configured zones? Automatic control stays off."))return
   const button=this.root.querySelector('[data-action="master"]')
   button.disabled=true
   try{
     await this.h.callWS({type:"heatshift/master",enabled:value})
     await this.load(this.zone?.id)
   }catch(err){
     button.disabled=false
     window.alert(err.message||"Unable to change HeatShift. Refresh to check its state.")
     await this.load(this.zone?.id)
   }
 }
 clickAction(a){
   if(a==="master")return this.toggleMaster()
   if(!a)return
   if(a.startsWith("source-"))return this.pickSource(a.slice(7))
   if(a==="menu")this.dispatchEvent(new CustomEvent("hass-toggle-menu",{bubbles:true,composed:true}))
   if(a==="retry")this.load()
   if(a.startsWith("id-"))this.load(a.slice(3))
   if(a==="tune"){this.seq++;this.root.querySelector("dialog").showModal()}
   if(a==="close")this.root.querySelector("dialog").close()
   if(a==="future"||a==="past"){this.future=a==="future";if(this.metric==="plan_cost")this.metric="cost";this.render()}
   if(a.startsWith("days-")){this.days=Number(a.slice(5));this.load(this.zone.id)}
 }
 sourceSettings(){
   const sources=this.r.sources
   return `<div class="tag">Shared by all zones</div><div class="sources">${Object.entries(shared).map(([key,[name]])=>{
     const id=sources[key],label=id?(this.h.states?.[id]?.attributes.friendly_name||id):(key in sources?"Choose source":"Varies by zone")
     return `<button data-action="source-${key}"><span class="tag">${name}</span><span class="${id?"":"orange"}">${html(label)}</span></button>`
   }).join("")}</div>`
 }
 pickSource(key){
   this.seq++
   const [name,hint]=shared[key],previous=this.r.sources[key]??null
   const picker=document.createElement("dialog")
   picker.id="picker"
   picker.setAttribute("aria-labelledby","source-name")
   picker.innerHTML=`<h2 id="source-name">${name}</h2><p>${hint} Changes apply to all zones.</p>
     <input type="search" aria-label="Search entities" placeholder="Search by name or entity ID">
     <div class="matches"></div><p role="alert"></p>
     <div class="row"><button>Cancel</button><button class="primary" disabled>Save</button></div>`
   const search=picker.querySelector("input"),list=picker.querySelector(".matches"),save=picker.querySelector(".primary")
   const candidates=Object.values(this.h.states||{}).filter(({entity_id:id,attributes:a})=>{
     if(id===previous)return true
     if(key==="weather")return id.startsWith("weather.")&&["°C","C"].includes(a.temperature_unit)
     return id.startsWith("sensor.")&&(key==="load"?["W","kW"].includes(a.unit_of_measurement):a.raw_today?.length||a.raw_tomorrow?.length)
   }).map(({entity_id:id,attributes:a})=>[id,a.friendly_name||id])
   if(previous&&!this.h.states?.[previous])candidates.push([previous,"Unavailable"])
   candidates.sort(([a,x],[b,y])=>Number(b===previous)-Number(a===previous)||x.localeCompare(y))
   if(previous)candidates.push([null,"Remove shared source"])
   let chosen=previous
   const show=()=>{
     const q=search.value.trim().toLowerCase()
     const matches=candidates.filter(([id,label])=>(label+" "+(id||"")).toLowerCase().includes(q))
     list.innerHTML=matches.map(([id,label])=>`<button data-id="${html(id)}" aria-pressed="${id===chosen}">${html(label)}${id&&id!==label?`<small>${html(id)}</small>`:""}</button>`).join("")||"<p>No matching entities</p>"
   }
   search.oninput=show
   list.onclick=e=>{
     const b=e.target.closest("button")
     if(!b)return
     chosen=b.dataset.id||null
     save.disabled=chosen===previous
     list.querySelector('[aria-pressed=true]')?.setAttribute("aria-pressed","false")
     b.setAttribute("aria-pressed","true")
   }
   picker.querySelector(".row button").onclick=()=>picker.close()
   picker.onclose=()=>picker.remove()
   save.onclick=async()=>{
     picker.inert=true
     picker.oncancel=e=>e.preventDefault()
     try{
       await this.h.callWS({type:"heatshift/source",key,entity_id:chosen,previous})
       picker.close()
       await this.load(this.zone?.id)
     }catch(err){
       picker.inert=false
       picker.oncancel=null
       picker.querySelector("[role=alert]").textContent=err.message||"Unable to save. Refresh and try again."
     }
   }
   this.root.append(picker)
   show()
   picker.showModal()
 }
 async save(e){
  e.preventDefault()
  const form=e.target
  const values=Object.fromEntries([...new FormData(form)].map(([k,v])=>[k,Number(v)]))
  form.querySelector(".primary").disabled=true
  try{
    await this.h.callWS({type:"heatshift/tune",zone:this.zone.id,settings:values,original:this.zone.settings,savings:form.querySelector("#savings").checked,original_mode:this.zone.mode})
    await this.load(this.zone.id)
    const msg=this.root.querySelector("#notice")
    if(msg)msg.textContent="Settings saved. Recommendations updated."
  }catch(err){
    form.querySelector("#err").textContent=err.message||"Unable to save. Try again."
    form.querySelector(".primary").disabled=false
  }
 }
 when(t,date=true,time=true){
   return new Date(t*1000).toLocaleString("en-GB",{timeZone:this.r.timezone,...(date?{day:"numeric",month:"short"}:{}),...(time?{hour:"2-digit",minute:"2-digit"}:{})})
 }
 render(){
  const {zones,history:h}=this.r,z=this.zone,f=this.future
  let header=`<style>${css}</style><main><header><button class="hamb" aria-label="Menu" data-action="menu">☰</button><h1>HeatShift</h1><a href="${manage}">Settings</a><a href="/heatshift-assets/guide.html">Guide</a></header>`
  const on=this.r.enabled===true
  const arming=zones.filter(item=>item.armed).length
  header+=`<section class="master"><div><strong>HeatShift · ${on?"On":"Off"}</strong><p>${on?(arming?arming+" zones under automatic control":"Observation only · Automatic control is off"):"All zones paused. No learning or scheduled heating changes."}</p></div><button role="switch" aria-label="Enable HeatShift" aria-checked="${on}" data-action="master"><span></span></button></section>`
  if(this.r.sources)header+=this.sourceSettings()
  if(!on){
    this.rows=[]
    this.root.innerHTML=header+`<section class="standby"><h2>Configured zones</h2><p>Turning on HeatShift starts observation. Thermostat control requires separate permission and arming for each zone.</p>${zones.map(item=>`<div class="row"><span>${html(item.name)}</span><small>${item.data.status==="disabled · restoration pending"?"Restoration pending":"Off"}</small></div>`).join("")}<a href="${add}">Add zone</a></section></main>`
    return
  }
  if(!z){this.root.innerHTML=header+`<h2>Connect a thermostat</h2><p class="notice">Add a zone to start learning from local history.</p><a href="${add}">Add zone</a></main>`;return}
  const d=z.data,s=z.settings,c=z.cal
  const reporting=zones.filter(item=>item.data.cost_today!=null)
  const total=reporting.length?reporting.reduce((sum,item)=>sum+item.data.cost_today,0):null
  const headroom=reporting.length?Math.min(...reporting.map(item=>item.data.coverage_today??0)):0
  const group=`<div class="group"><div class="tag">Heating today</div><div class="pair"><b class="orange">${eur(total)}</b><small>${reporting.length} of ${zones.length} zones · ${num(headroom,0,"%+ priced")}</small></div></div>`
  const rows=this.rows=f?(d.schedule||[]).map(r=>({...r,plan_cost:r.cost})):h.points
  const x=f?d:h.totals,diff=d.vs_timed
  const comp=f?d:(h.comparison||{}),planned=f?d.cost:comp.plan_cost
  const delta=v=>Number.isFinite(v)?(Math.abs(v)<.005?"Level":eur(Math.abs(v))+(v>0?" less":" more")):"—"
  const start=f?rows[0]?.at:h.start,end=f?rows.at(-1)?.at+900:h.end
  this.step=f?900:h.step
  const span=rows.length?`${this.when(start)} – ${this.when(end)}`:"Waiting for a plan"
  const money=f?`Static ${eur(d.static_cost)}`:num(x.coverage,0,"% priced")
  const minutes=f?d.outside_forecast:x.outside
  const message=!d.schedule?.length?`Plan pending · ${html(d.status)}. Check the sensor inputs and recent target changes. A forecast needs a validated temperature response and two hours of prices.`:
   `${html(d.action)} · ${d.phase==="Coast"?"Heating off":num(d.target,1,"°C")} recommended now. ${d.weather?"Hourly weather included.":"Outdoor temperature held constant."}`
  this.root.innerHTML=header+`<div class="shell">
    <aside>${group}<div class="tag">Zones · ${zones.length}</div>${zones.map(v=>`<button class="zone" aria-pressed="${z.id===v.id}" data-action="id-${html(v.id)}"><div class="row"><span>${html(v.name)}</span><span>${num(v.data.probe,1,"°")}</span></div><small>${eur(v.data.cost_today)} today · ${html(v.data.status)}</small></button>`).join("")}<a href="${add}">＋ Add zone</a></aside>
    <section>
    <div class="mobile pair"><select id="zone" aria-label="Zone">${zones.map(v=>`<option value="${html(v.id)}" ${v.id===z.id?"selected":""}>${html(v.name)}</option>`).join("")}</select><a href="${add}">＋ Add zone</a></div>
    <div class="row" style="margin-top:10px"><div><h2>${html(z.name)}</h2><p><span class="mint">${html(d.status)}</span> · ${z.armed?"Control on":"Control off"}<br class="mobile"><span class="sep"> · </span>${z.kind==="floor"?"Floor":"Room"} ${num(d.probe,1,"°C")}${d.air!=null?` · Air ${num(d.air,1,"°C")}`:""}</p></div><button data-action="tune">Tune zone</button></div>
    <div id="notice" role="status" class="mint"></div>
    <nav><div class="tabs">${tab("past",!f,"History")}${tab("future",!!f,"Forecast")}</div>${f?`<p>${span}</p>`:`<div class="tabs">${[1,7,30].map(day=>tab("days-"+day,this.days===day,day===1?"24 h":day+" days")).join("")}</div>`}</nav>
    <div class="metrics">${tile(f?"Forecast cost":"Estimated cost",eur(x.cost),money,"orange")}${tile("Electricity",num(x.energy,2," kWh"),html(d.power_method||"No data"))}${f?tile(diff<0?"Extra cost":"Potential saving",eur(diff==null?null:Math.abs(diff)),"vs 4 + 4 hours",diff>0?"mint":""):tile("Outside range",num(minutes,0," min"),num(x.observed/60,1," h observed"))}</div>
    <div class="box compare"><div class="row"><h3>Cost comparison</h3><span class="tag">${f?"Forecast":num(comp.comparison_minutes/60,1," h matched")}</span></div>
    ${planned!=null?`<div style="display:grid;grid-template-columns:1fr auto auto;gap:8px 14px;align-items:center;margin:14px 0;font-size:13px;font-variant-numeric:tabular-nums">
    <small>Strategy</small><small style="text-align:right">Cost</small><small style="text-align:right">Plan difference</small>
    ${[["Static",comp.static_cost,comp.vs_static],["4 + 4 hours",comp.timed_cost,comp.vs_timed],["Integration",planned,null]].map(([label,v,diff],i)=>`<span class="${i===2?"orange":""}">${label}</span><b style="text-align:right">${eur(v)}</b><span style="text-align:right" class="${diff>0?"mint":diff<0?"orange":""}">${delta(diff)}</span>`).join("")}</div>
    <p>${f?"Same price intervals, before any end-of-plan recovery reserve.":"First recommendation per completed quarter. These modeled costs are separate from recorded usage."} ${comp.timed_cost==null?"Full daily prices needed for 4 + 4 hours.":""}</p>`:`<p>${f?"Waiting for a calibrated plan.":"Comparison starts with the first complete quarter with a plan and full daily prices. Missing intervals are excluded."}</p>`}
    <details><summary>How the estimates work</summary><p>Static holds the usual target. The current schedule adds 1.5°C in four cheap hours and subtracts 1°C in four expensive hours. The integration uses the selected profile. Each path tracks its own temperature. History resets at midnight, after a gap or when the profile or usual target changes. Savings are estimates.</p></details></div>
    ${z.mode==="tariff"?`<div class="box profile"><div class="row"><h3>Tariff · preview only</h3><span class="mint">Control disabled</span></div><p>${d.published_quarters?num(d.published_quarters/4,2," h")+" of published prices available. The comparison covers up to 24 h.":html(d.status)} Targets are simulated at 15-minute intervals within your configured limits.</p></div>`:""}
    ${z.mode==="savings"?`<div class="box profile">
    <div class="row"><h3>Savings · ${html(d.tier||"Waiting for data")}</h3><span class="mint">${num(s.ideal,1,"°C")} preferred</span></div>
    ${d.tier?`<p>Forecast room air ${num(d.coolest)}–${num(d.warmest)}°C · ${num(d.below_normal,0," min")} below ${num(s.normal_min)}°C · ${num(d.charging/60,1," h")} preheating</p>
    <p>${d.tier==="normal"?"No extra cooling selected.":eur(d.incremental)+" extra vs a warmer plan."} Recovery allowance ${eur(d.recovery)}. After recovery vs usual targets ${eur(d.net)}.${d.status==="review room limits"?" Check the room sensor and limits. Automatic control is blocked.":""}</p>`:`<p>${html(d.status)}. Review room air, calibrated power and prices in Settings.</p>`}
    ${f?`<div style="border-top:1px solid #34383e;margin-top:12px;padding-top:12px">
    <div class="row"><h3>${d.pause_status==="active"?"Coasting":d.pause_start?"Planned pause":"Stored heat"}</h3><span class="mint">${!z.armed?"Preview only":d.pause_enabled&&s.pause_limit?"Pauses allowed":"Setpoints only"}</span></div>
    ${d.pause_start?`<p><b>${this.when(d.pause_start)} – ${this.when(d.resume_at,false)}</b> · ${num(d.remaining??d.pause_minutes,0,d.remaining!=null?" min left":" min off")} · ${eur(d.pause_gain)} extra saving after recovery</p>
    <p>${num(d.shifted_kwh,3," kWh")} shifted out of the peak · ${num(d.precharge_kwh,3," kWh")} extra before · ${num(d.payback_kwh,3," kWh")} extra after${d.remaining!=null?" · "+html(d.pause_check):""}</p>`:`<p>${html(({"outside cooling history":"Current conditions fall outside the learned range.","no profitable pause within limits":"No pause clears the savings and comfort checks.","learning cooling":"Learning how the zone cools when demand stops.","savings needs room air":"Connect a room air sensor to preview pauses.","review room limits":"Check room air and limits before pausing.","setpoints only":"Timed Off is disabled in zone settings."})[d.pause_status]||d.pause_status||"Waiting for data")}</p>`}
    ${d.pause_available!=null&&d.remaining==null?`<p>Estimated time to coast now · ${num(d.pause_available,0," min")} with restart margin. Limit ${s.pause_limit} min.</p>`:""}
    <details id="cooling"><summary>Cooling forecast · ${num(d.cooling_range,0," min")} validated</summary>
    <p>${d.cooling_runs??0} zero-demand runs${d.cooling_range?` · ${num(d.cooling_error,2,"°C")} mean error across ${d.cooling_windows} checks at ${d.cooling_range} min. Restart allowance ${num(d.restart_lead,0," min")} ${d.restart_samples>=5?"from "+d.restart_samples+" observed restarts":"(default)"}.`:" · Waiting for enough consistent readings."}</p>
    ${d.off_curve?.length?`<p>If heat stopped at the forecast start, the first predicted crossing of each lower limit would be</p>
    <p>${z.kind==="floor"?"Floor "+(d.probe_limit_in?d.probe_limit_in+" min":"beyond forecast")+" · ":""}Room ${d.air_limit_in?d.air_limit_in+" min":"beyond forecast"}</p>
    <div class="row tag"><span>Elapsed</span>${z.kind==="floor"?"<span>Floor</span>":""}<span>Room</span></div>
    ${d.off_curve.map(a=>`<div class="row"><span>${a.minutes} min</span>${z.kind==="floor"?"<span>"+num(a.probe,2,"°C")+"</span>":""}<span>${num(a.room,2,"°C")}</span></div>`).join("")}
    <p>Expected electricity over the available window · ${num(d.coast_energy,3," kWh")}${d.stored!=null?" · Estimated heat above floor minimum "+num(d.stored,2," kWh"):""}</p>`:""}
    <p>Planning stops at the last supported interval. Pauses require separate permission in Advanced settings and a thermostat that can recover independently if Home Assistant stops.</p></details></div>`:""}
    </div>`:""}
    <div class="box chart"><div class="tools"><h3>${f?"Planned heating":"Recorded history"}</h3><select id="metric" aria-label="Graph metric">${Object.entries(labels).filter(([v])=>v!=="plan_cost"||!f).map(([v,n])=>`<option value="${v}" ${v===this.metric?"selected":""}>${n}</option>`).join("")}</select></div>
    <p class="notice">${f?`15 min intervals · ${num(minutes,0," min")} outside range`:span}</p>
    <div id="plot"></div><div class="detail" id="detail"></div></div>
    <div class="explain"><div class="box"><h3>Comfort</h3><p>${z.kind==="floor"?"Floor":"Room"} ${num(s.low)}–${num(s.high)}°C · Usual ${num(s.base)}°C${s.air_low!=null?`<br>Air ${num(s.air_low)}–${num(s.air_high)}°C`:""}</p><p>${message}</p>
    <p>2 h prediction error ${num(d.error,2,"°C")}</p>
    <details><summary>Learning progress</summary><p>${d.model_samples??0} training intervals · ${d.validation_count??0} validation windows. The probe needs 48 windows and a lower error than holding the last reading (${num(d.persistence,2,"°C")}).</p><p>${d.horizon??rows.length} price intervals available. Recommendations require eight or more.</p></details></div>
    <div class="box"><h3>${html(d.power_method||"Awaiting data")}${d.circuit_w?` · ${num(d.circuit_w,0," W")}`:""}</h3>
    <p>${d.power_method==="Uncalibrated"?"Select heating demand and phase power in Settings, or choose a dedicated meter.":`Costs use available readings and configured fees. ${f?"The comparison uses your normal targets, including setbacks. Savings are simulated.":"Gaps are excluded. History uses the current calibration and comfort limits."}`}</p>
    ${c?`<details><summary>${c.hits} of ${c.tested} validation pulses matched</summary><p>${html(c.meter)} · ${c.period} s cycle · ×${num(c.scale,3)} demand. ${c.shifted} matches with demand shifted six hours.</p></details>`:""}
    </div></div>
    </section></div>
    <dialog aria-label="Tune zone"><form><div class="row"><h3>Tune ${html(z.name)}</h3><button data-action="close" type="button">Close</button></div>
    <label class="choice"><span class="row">Savings profile<input type="checkbox" id="savings" ${z.mode==="savings"?"checked":""}></span></label>
    <p>Preview the cheapest plan within your room limits. Control stays off. Turning Savings off returns to Advisory.</p>
    <details id="bands" ${z.mode==="savings"?"open":""}><summary>Room comfort and savings</summary>
    <p>Room limits · ${z.kind==="floor"&&s.air_low==null?"connect an air sensor":num(s.air_low??s.low)+"–"+num(s.air_high??s.high)+"°C"}. These limits take priority. Review them under Thermostat limits below.</p>
    ${Object.entries(prefs).slice(0,5).map(([k,label])=>field(k,label,s[k])).join("")}
    <p>Only allow cooler rooms above the peak threshold. Each step must earn this much extra per zone over the forecast, after reheating.</p>
    <div class="tag">Mild</div>${field("mild_min",prefs.mild_min,s.mild_min)}${field("mild_eur",prefs.mild_eur,s.mild_eur)}
    <div class="tag">Deep</div>${field("deep_min",prefs.deep_min,s.deep_min)}${field("deep_eur",prefs.deep_eur,s.deep_eur)}
    </details><details id="pauses"><summary>Heating pauses</summary>
    <p>Savings can preview a complete stop during a price peak. Set a multiple of 15 up to 120 minutes, or zero to disable. These settings never enable device control.</p>
    ${field("pause_limit","Maximum pause · min",s.pause_limit)}
    ${field("pause_buffer","Extra margin · °C",s.pause_buffer)}
    ${field("pause_cents","Minimum extra saving · cents",s.pause_cents)}
    </details><details id="bounds" ${z.mode==="savings"?"":"open"}><summary>Thermostat limits and price spread</summary>
    <p>Keep at least ${num(z.step,2)}°C on both sides of the usual target. A larger price spread means fewer price-driven changes.</p>
    ${Object.keys(settings).filter(k=>k in s).map(k=>`<label>${settings[k]}<input type="number" step="any" name="${k}" required value="${s[k]}"></label>`).join("")}
    </details><p id="err" role="alert">${z.armed?"Disarm before editing.":"Saving updates this zone and recalculates its plan."}</p>
    <div class="row"><a href="${manage}">All settings</a><button type="submit" class="primary" ${z.armed?"disabled":""}>Save changes</button></div></form></dialog></main>`
  this.chart()
 }
 chart(){
  const box=this.root.querySelector("#plot"),r=this.rows,k=this.metric
  if(!box||!box.clientWidth)return
  const detail=this.root.querySelector("#detail")
  const vals=r.map(p=>p[k]).filter(Number.isFinite)
  if(!vals.length){
    box.innerHTML=`<p class="notice">${!r.length?"Waiting for a validated forecast.":"No readings for this metric. Try Temperature or check your power and price sources."}</p>`
    detail.innerHTML=""
    return
  }
  const temp=k==="probe",compare=k==="plan_cost"||this.future&&k==="cost"
  const series=temp?["probe","target","air"]:compare?["plan_cost","static_cost","timed_cost"]:[k]
  const all=r.flatMap(p=>series.map(key=>p[key])).filter(Number.isFinite)
  const w=box.clientWidth,h=w>520?228:194,left=47,right=w-6,dx=(right-left)/r.length
  const lo=temp?Math.min(...all)-.4:Math.min(...all,0),hi=temp?Math.max(...all)+.4:Math.max(...all,0)||1
  const y=v=>12+(hi-v)*(h-12)/(hi-lo),x=i=>left+dx*(i+.5)
  const coast=p=>p.phase==="Coast"||p.pause_minutes>0
  let svg=r.map((p,i)=>coast(p)?`<rect x="${left+i*dx}" y="7" width="${dx}" height="${h-7}" fill="#bfc9ff" opacity=".14"/><rect x="${left+i*dx}" y="5" width="${dx}" height="3" fill="#bfc9ff"/>`:"").join("")
  for(let i=0;i<5;i++){
    const v=lo+(hi-lo)*i/4
    svg+=`<path stroke="#33373e" d="M${left} ${y(v)}H${right}"/><text x="${left-7}" y="${y(v)+4}" text-anchor="end">${num(v,hi-lo<.1?3:hi-lo<1?2:1)}</text>`
  }
  const n=Math.min(r.length,this.step===900?(w>810?9:w>470?5:3):Math.max(3,Math.floor((w-left)/92)))
  for(let j=0;j<n;j++){
    const i=Math.floor(j*r.length/(n-1)),date=this.step>900
    svg+=`<text x="${j===n-1?right:left+i*dx}" y="${h+23}" text-anchor="${j===0?"start":j===n-1?"end":"middle"}">${this.when(r[0].at+i*this.step,date,!date)}</text>`
  }
  const colors=["#ff8b42","#8dc7b6","#bfc9ff"]
  series.forEach((key,j)=>{
   let line="",gap=true
   r.forEach((p,i)=>{
    const v=key==="target"&&coast(p)?null:p[key]
    if(!j&&!this.future&&v==null)svg+=`<rect x="${left+i*dx}" y="12" width="${dx+.1}" height="${h-12}" fill="#9ea8b6" opacity=".09"/>`
    if(v==null){gap=true;return}
    if(!temp&&!j){
     svg+=`<rect x="${x(i)-dx*.4}" y="${Math.min(y(v),y(0))}" width="${dx*.8}" height="${Math.max(1,Math.abs(y(v)-y(0)))}" fill="${v<0?colors[1]:colors[0]}"/>`
    }else{
     line+=`${gap?"M":"L"}${x(i)} ${y(v)} `
     gap=false
    }
   })
   if(line)svg+=`<path d="${line}" fill="none" stroke="${colors[j]}" stroke-width="2" ${key==="target"?'stroke-dasharray="5 4"':""}/>`
  })
  const gaps=!this.future&&r.some(p=>p[k]==null)
  const legend=temp?["Probe","Target","Room air"]:compare?["Plan","Static","4 + 4"]:[]
  box.innerHTML=`<svg tabindex="0" role="slider" aria-label="${labels[k]}" aria-valuemin="1" aria-valuemax="${r.length}" viewBox="0 0 ${w} ${h+38}">${svg}<path id="cursor" stroke="#f4f4f4" stroke-width="1.5"/></svg>${r.some(coast)?'<p style="color:#bfc9ff;padding-bottom:8px">━ '+(this.future?"Coast · heating off":"Pause recorded in interval")+"</p>":""}${gaps?'<p style="padding-bottom:8px">Shaded intervals have no readings.</p>':""}${legend.length?`<div class="pair" style="padding-bottom:10px;font-size:13px">${legend.map((name,j)=>r.some(p=>p[series[j]]!=null)?`<span style="color:${colors[j]}">━ ${name}</span>`:"").join("")}</div>`:""}`
  let index
  const chart=box.querySelector("svg")
  const show=i=>{
   index=Math.min(r.length-1,Math.max(0,i))
   const p=r[index]
   box.querySelector("#cursor").setAttribute("d",`M${x(index)} 8V${h}`)
   detail.innerHTML=`<b class="date">${this.when(p.at)} – ${this.when(p.at+this.step,false)}</b>`+
    [["Cost",num(p.cost,3," €")],["Energy",num(p.energy,3," kWh")],["Price",num(p.price,2," c/kWh")],["Probe",num(p.probe,1,"°")],["Target",p.phase==="Coast"?"Off":num(p.target,1,"°")],...(p.phase?[["Plan",html(p.phase)]]:p.pause_minutes?[["Paused",num(p.pause_minutes,0," min")]]:[]),...(p.air!=null?[["Air",num(p.air,1,"°")]]:[]),["Outside",num(p.outside,0," min")],...(p.room_min!=null?[["Room limits",num(p.room_min)+"–"+num(p.room_max)+"°C"]]:[]),...(compare?[["Static",num(p.static_cost,3," €")],["4 + 4",num(p.timed_cost,3," €")],["Integration",num(p.plan_cost,3," €")]]:[])].map(([key,v])=>`<span>${key} <b>${v}</b></span>`).join("")
   chart.setAttribute("aria-valuenow",index+1)
   chart.setAttribute("aria-valuetext",detail.innerText)
  }
  chart.onpointerdown=chart.onpointermove=e=>show(Math.floor((e.clientX-chart.getBoundingClientRect().left-left)/dx))
  chart.onkeydown=e=>{if(["ArrowLeft","ArrowRight"].includes(e.key)){e.preventDefault();show(index+(e.key==="ArrowLeft"?-1:1))}}
  show(this.future?0:r.length-1)
 }
}
if(!customElements.get("heatshift-panel"))customElements.define("heatshift-panel",HeatShiftPanel)
