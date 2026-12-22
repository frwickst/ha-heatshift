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
.compare{margin-top:12px}.audit .row,.audit p{flex-wrap:wrap;gap:6px;overflow-wrap:anywhere}
#appliances select,#appliances input{display:block;width:100%;min-width:0;margin:5px 0 10px}
#appliances fieldset{margin:12px 0;border:1px solid var(--border);min-width:0}
#appliances label{display:block}#appliances summary{cursor:pointer}.chart{margin:12px 0}.tools{flex-wrap:wrap}.tools select{background:#14161a}
svg{display:block;width:100%;touch-action:pan-y}svg text{font:12px system-ui;fill:var(--sub)}
.detail{display:flex;gap:7px 18px;align-items:center;flex-wrap:wrap;border-top:1px solid var(--border);padding-top:13px;font-size:13px}
.detail span{color:var(--sub)}.detail b{font-weight:500;color:#fff}
.explain{margin-top:18px;display:grid;grid-template-columns:1fr 1fr;gap:12px}.explain p{margin-top:6px}
.explain .box{margin:0;min-width:0}
.explain .row{gap:6px;flex-wrap:wrap}
.explain h3{font-size:15px}
.explain .row b{font-weight:500;font-size:14px}
.explain .facts{display:grid;grid-template-columns:1fr auto;align-items:baseline;gap:6px 12px;margin-top:12px}
.facts span:nth-child(even){text-align:right}
.facts small{color:var(--sub)}
.explain details{margin-top:12px;font-size:13px;color:var(--sub)}
.explain .lit{color:var(--ink)}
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
@media(max-width:650px){.sources{grid-template-columns:1fr;gap:5px}.sources button{padding:7px 10px;gap:2px 6px}.sources button span:nth-child(2){white-space:normal;overflow-wrap:anywhere}}
.preferences{max-width:1024px;margin:auto}.preferences .box>p{margin:5px 0 12px}.preferences .row a{font-size:13px}
.pref-grid,.day-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.pref-grid label,.edit-zone{font-size:14px;border:0;border-bottom:1px solid var(--border);padding:7px 0;margin:0;min-height:44px}
.edit-zone{width:100%;text-align:left;overflow-wrap:anywhere}
.pref-grid label:last-child,.edit-zone:last-child{border:0}.pref-grid small{display:block;color:var(--mint);overflow-wrap:anywhere}
.pref-grid input{width:84px;min-height:36px;padding:6px 8px;font-size:16px;text-align:right}
.pref-grid [type=checkbox]{accent-color:var(--ink);width:22px;min-height:22px}
.unit{display:flex;align-items:center;gap:6px;color:var(--sub);white-space:nowrap;min-width:139px;font-size:12px}
.unit input{color:white}
.save-bar{position:sticky;bottom:0;background:#101215;padding:12px 0 calc(12px + env(safe-area-inset-bottom));border-top:1px solid var(--border);margin-top:14px}
.save-bar p:not(:empty){padding-bottom:10px;color:var(--ink)}
header [data-action=settings],header [data-action=back]{margin-left:auto}header button+a:first-of-type{margin-left:0}
main .box h3,main section{min-width:0;overflow-wrap:anywhere}
@media(max-width:800px){.pref-grid,.day-grid{grid-template-columns:minmax(0,1fr)}}
@media(max-width:420px){.unit{min-width:115px}.pref-grid input[type=number]{width:65px}.pref-grid label{gap:4px;font-size:13px}.save-bar button{font-size:13px}}
.power{margin-bottom:16px}
.home-title{flex-wrap:wrap;border-bottom:1px solid var(--border);padding-bottom:12px}
.home-title span{font-size:17px;font-weight:500}.home-title small{margin-right:5px}
.day-grid{gap:0;margin-top:16px}.home-day{min-width:0;padding-right:24px}
.home-day+.home-day{padding:0 0 0 24px;border-left:1px solid var(--border)}
.home-day h3{font-size:15px}.home-day h3 small{margin-left:4px;font-weight:400}
.day-total{margin:3px 0 18px;flex-wrap:wrap}
.day-total strong{font-size:clamp(20px,1.9vw,26px);font-weight:500;letter-spacing:-.6px}
.load-chart{display:grid;grid-template-columns:24px minmax(0,1fr);gap:0 5px}
.load-scale{display:flex;flex-direction:column;justify-content:space-between;align-items:end;margin:-7px 0}
.load-axis{position:relative;grid-column:2;display:flex;justify-content:space-between;margin:5px 0 9px}
.load-axis small[style]{position:absolute;transform:translateX(-50%)}
.load-chart small{font-size:11px}
.hourly{display:flex;gap:clamp(1px,.27vw,4px);height:122px;background:linear-gradient(to bottom,var(--border) 1px,transparent 1px,transparent calc(50% - .5px),var(--border) 50%,transparent calc(50% + .5px));border-bottom:1px solid var(--border)}
.hour{flex:1;display:flex;flex-direction:column-reverse;height:100%;cursor:pointer;position:relative}
.hour i{display:block;background:var(--mint)}.hour i+i{background:repeating-linear-gradient(130deg,#ff994c 0 3px,#b96635 3px 6px)}
.hour .mark{position:absolute;left:0;right:0;transform:translateY(50%);border-top:3px solid var(--ink);filter:drop-shadow(0 1px #17191c) drop-shadow(0 -1px #17191c);z-index:1}
.hour .mark.reconstructed{border:0;height:3px;background:repeating-linear-gradient(90deg,var(--ink) 0 3px,transparent 3px 5px)}
.day-grid .gap{background:repeating-linear-gradient(130deg,transparent 0 4px,#33363b 4px 6px)}
.hour.now-hour:after{content:"";position:absolute;left:0;right:0;bottom:-1px;height:3px;background:white}
.hour:hover,.hour:focus{outline:1px solid white;outline-offset:0}
.energy-key{flex-wrap:wrap;gap:2px 6px}.energy-key small:last-child{margin-left:auto}
.inspect{margin-top:8px;color:#ddd}.load-help{border-top:1px solid var(--border);padding-top:10px;margin-top:14px}
.learn-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,225px),1fr));gap:12px 24px;margin:16px 0}
.learn-meter{font-size:13px}.learn-meter progress{display:block;width:100%;height:6px;margin-top:8px;appearance:none;border:0;border-radius:3px;background:var(--border);accent-color:#8dc7b6}
.learn-meter progress::-webkit-progress-bar{background:var(--border);border-radius:3px}
.learn-meter progress::-webkit-progress-value{background:#8dc7b6;border-radius:3px}
.learn-action{margin-top:14px;border-top:1px solid var(--border);padding-top:12px;font-size:14px}
.learn-action button{display:block;margin-top:10px}.learning strong{font-size:14px}
.load-help p{margin:6px 0}.timing{margin-top:14px}.timing>.row{flex-wrap:wrap}.timing p{margin-top:6px}
@media(max-width:800px){.home-day{padding-right:0}.home-day+.home-day{padding:14px 0 0;margin-top:14px;border:0;border-top:1px solid var(--border)}.hourly{height:92px}}
@media(max-width:400px){.energy-key small{font-size:11px}.load-chart{grid-template-columns:16px minmax(0,1fr)}}
.period{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;font-size:13px;gap:8px;padding:4px 0}
.period b{font-weight:500;text-align:right}.current{background:#ffffff0b;box-shadow:-5px 0 var(--ink)}
.plan-title{border-top:1px solid var(--border);margin-top:11px;padding-top:12px}
.timing .period{grid-template-columns:1fr minmax(0,2fr) 1fr}.period span:nth-child(2){text-align:center}.period span span{display:inline-block}
.period .up{color:var(--mint)}.period .down{color:var(--ink)}.period .pause{color:#bfc9ff}
.timing .plan-title{margin-bottom:6px}.timing .tag{white-space:nowrap}
@media(max-width:500px){.day-grid .box{padding:12px}.timing>.row{flex-wrap:wrap}.period{font-size:12px;gap:4px}.hourly{height:90px}}
@media(max-width:950px){.sep{display:none}.shell{grid-template-columns:minmax(0,1fr);gap:14px}.mobile{display:flex}.mobile select{flex:1;min-width:0;background:#191b1f}aside{display:none}header{margin-bottom:14px}}
@media(max-width:600px){main{padding-top:10px}.box{padding:13px}.metrics,.explain{gap:7px}.explain{grid-template-columns:1fr}h1{font-size:19px}h2{font-size:24px}.row,header{gap:8px}.metrics{grid-template-columns:1fr 1fr}.metric:first-child{grid-column:span 2;display:grid;grid-template-columns:1fr auto;align-items:center}.metric:first-child strong{grid-row:span 2;margin:0;font-size:32px}.tag{font-size:10px}.tabs{width:100%}nav{gap:10px;margin-top:15px}.detail{display:grid;grid-template-columns:1fr 1fr;gap:6px}.detail .date{grid-column:span 2}button,a,select{padding:9px 10px}.tools{gap:6px}.tools h3{font-size:15px}p,small{font-size:12px}.tabs button{padding:7px 9px}.metric strong{font-size:23px}.metric{padding:11px}header a{font-size:13px}}
.relays{margin:12px 0;container-type:inline-size}
.relays .row{margin-bottom:8px;flex-wrap:wrap}
.relayline{width:100%;display:grid;grid-template-columns:minmax(0,1.8fr) 1fr 1fr 1fr .9fr;gap:8px;align-items:center;text-align:right;font-size:13px;border:0;border-bottom:1px solid var(--border);padding:10px 0;background:none;border-radius:0}
.relayline>:first-child{text-align:left;overflow-wrap:anywhere}
.relayline[aria-pressed=true]>:first-child{color:var(--mint)}
.relayline .lit{color:var(--ink)}
.relayline small{font-size:12px}
.relays p,.relays details{margin-top:10px}
.relays summary{cursor:pointer;color:var(--mint);font-size:13px}
.relay-detail{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin-top:12px}
.relay-detail section{border-top:1px solid var(--border);padding-top:10px}
@container(max-width:530px){.relayline{grid-template-columns:minmax(0,1.4fr) 1fr .9fr .9fr;gap:4px;font-size:12px}.relayline>:nth-child(2){display:none}.relay-detail{grid-template-columns:1fr}}
.housebar{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;margin:18px 0 12px}
.housebar h3{margin:3px 0;font-size:19px;letter-spacing:-.3px;font-weight:500}
.staytabs{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:5px;width:min(100%,480px)}
.staytabs button{color:var(--sub);display:flex;align-items:center;justify-content:center;gap:7px;min-height:48px;padding:8px 4px;background:var(--panel);border-radius:4px}
.staytabs button:hover,.roomtile:hover{background:#24272b}
.staytabs button[aria-pressed=true]{color:var(--ink);border-color:var(--ink);background:#271e18}
.staytabs svg{width:19px;flex-shrink:0}
.staydialog{border-radius:6px;max-height:calc(100dvh - 60px - env(safe-area-inset-top) - env(safe-area-inset-bottom))}
.staydialog label:not(.choice){display:block;font-size:14px}
.staydialog input:not([type=checkbox]),.staydialog select{display:block;width:100%;min-width:0;margin:6px 0 12px;min-height:44px;background:#111316}
.staydialog select{appearance:none;height:46px;padding-right:32px;background:linear-gradient(45deg,transparent 50%,var(--sub) 50%) right 17px center/6px 6px no-repeat,linear-gradient(135deg,var(--sub) 50%,transparent 50%) right 11px center/6px 6px no-repeat,#111316}
.staydialog .choice{display:flex;justify-content:space-between;align-items:center}
.staydialog .tag{margin:18px 0 5px}
.stayrow{display:flex;justify-content:space-between;gap:10px;font-size:14px;padding:8px 0;border-bottom:1px solid var(--border)}
.logrow{display:grid;grid-template-columns:6em minmax(0,1fr) auto;align-items:baseline;gap:8px;font-size:14px;border-top:1px solid var(--border);padding:10px 0}
.logrow small{display:block;font-size:12px}
.logrow time{font-size:12px;color:var(--sub)}
.arrival{border-left:2px solid var(--ink);padding-left:12px;margin:12px 0;font-size:14px}
.arrival small{display:block;margin-top:4px}
.stayrow span:first-child{overflow-wrap:anywhere}
.stayrow span:last-child{flex-shrink:0}
.staydialog [role=alert]{color:var(--ink)}
.saved-mode{margin:0 0 12px;color:var(--mint)}
.glance{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(178px,100%),1fr));gap:8px;margin-bottom:16px}
.roomtile{display:flex;flex-direction:column;align-items:stretch;text-align:left;background:var(--panel);padding:13px 15px;gap:4px;overflow-wrap:anywhere;border-radius:4px}
.roomtile[aria-pressed=true]{box-shadow:inset 0 2px var(--ink)}
.roomtitle{font-weight:550;font-size:15px}
.roomvalue{font-size:23px;font-weight:500;letter-spacing:-.4px;margin-top:3px}
.roomvalue small{font-weight:400;letter-spacing:0}
.roomstate{font-size:13px;padding-top:8px;border-top:1px solid var(--border);margin-top:5px;color:var(--sub)}
.roomstate::first-letter{text-transform:uppercase}
.roomstate.mint{color:var(--mint)}
@media(max-width:850px){
.housebar{gap:9px}.staytabs{width:100%}.housebar h3{font-size:17px}
.glance{grid-template-columns:1fr;gap:4px}
.roomtile{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr) minmax(0,1fr);align-items:center;gap:3px 6px;padding:10px 12px}
.roomtile[aria-pressed=true]{box-shadow:inset 2px 0 var(--ink)}
.roomtitle{font-size:14px;grid-row:1/3}
.roomvalue{font-size:16px;grid-area:1/2;margin:0}
.roomtarget{grid-area:2/2}
.roomstate{text-align:right;grid-area:1/3/3;border:0;margin:0;padding:0}
.roomstate:has(+.roomnext){grid-row:1}
.roomnext{grid-area:2/3;text-align:right}
.roomtile small{font-size:12px}
}
@media(max-width:510px){.staytabs button{flex-direction:column;gap:4px;font-size:12px}.roomtile{padding:9px}.roomtile small{font-size:11px}.roomstate{font-size:12px}}
@media(max-width:365px){.tools select{width:100%}.tag{letter-spacing:1px}.metric:first-child strong{font-size:26px}.row{flex-wrap:wrap}}`
const html = s => String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))
const num=(v,n=1,unit="")=>Number.isFinite(v)?v.toFixed(n)+unit:"—"
const eur=v=>Number.isFinite(v)?`${v<0?"−":""}€${Math.abs(v).toFixed(2)}`:"—"
const relayCost=v=>Number.isFinite(v)&&v!==0&&Math.abs(v)<.1?(v<0?"−":"")+(Math.abs(v)<.00005?"<0.01":num(Math.abs(v)*100,2))+"¢":eur(v)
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
  this.metric="probe"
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
   this.timer=setInterval(()=>{if(!document.hidden&&!this.preferences&&!this.root.querySelector("dialog[open]"))this.load(this.zone?.id)},60000)
   if(this.h)this.load(this.zone?.id)
 }
 disconnectedCallback(){clearInterval(this.timer);this.observer.disconnect();this.seq++}
 set hass(v){const init=!this.h;this.h=v;if(init&&this.isConnected)this.load()
   if(!init&&this.r?.enabled){
     for(const el of this.root.querySelectorAll("[data-relay]")){
       const st=v.states?.[el.dataset.relay]
       if(!st)continue
       const w=Number(st.state),active=w>0
       const label=active?"Heating":w===0?"Idle":"Unknown"
       if(el.children[1].textContent!==label)el.children[1].textContent=label
       el.children[2].textContent=num(w,0," W")
       for(const i of [1,2])el.children[i].classList.toggle("lit",active)
     }
   }}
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
   if(value&&!window.confirm("Start HeatShift observation for all configured zones? Automatic control stays off until you arm a zone. HeatShift remembers these choices after restarts."))return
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
 async guided(start){
   const z=this.zone
   if(start&&!window.confirm(`Start guided learning for ${z.name}? HeatShift may adjust this floor target by 0.5°C for up to one hour at a time, twice. Balanced automatic control starts once validation passes. You can stop it with the zone’s Automatic control switch.`))return
   const b=this.root.querySelector("[data-action^=guide-]")
   if(b)b.disabled=true
   try{
     await this.h.callWS({type:"heatshift/guided_learning",zone:z.id,enabled:start})
   }catch(err){
     window.alert(err.message||"Unable to change guided learning.")
   }finally{await this.load(z.id)}
 }
 learning(d,z){
   const l=d.learning,g=z.guided
   if(!l)return g?`<div class="box timing"><h3>Guided learning</h3><button data-action="guide-stop">Stop guided learning</button></div>`:""
   const meter=(title,count,goal)=>`<div class="learn-meter"><div class="row"><span>${title}</span><b>${count} / ${goal}</b></div><progress aria-label="${title}" value="${Math.min(goal,count)}" max="${goal}"></progress></div>`
   const enough=l.earliest!=null&&l.earliest<=this.r.now
   const pending=[]
   if(!l.excited){
     if(l.changes<4)pending.push("Waiting for target changes. One rise and one fall can suffice with a validated relay response.")
     else if(l.training_changes<4)pending.push("Some changes are still in the validation period. They can enter training as more readings arrive.")
     else pending.push("The model still needs a clearer response to higher and lower targets.")
   }
   if(d.validation_count>=48&&!l.probe_valid&&!(d.error<=.6&&d.error<d.persistence))pending.push("The floor prediction needs to beat holding the last reading and stay within 0.60°C mean error.")
   if(l.air_checks>=48&&l.air_valid===false)pending.push("Room air error must be at most 0.60°C and within 0.05°C of holding the last reading or better.")
   const active=g?.until?`Test at ${num(d.observed_target,1,"°C")} · ends by ${this.when(g.until)}`:g?`${g.attempts} of 2 tests started · automatic control after validation`:"Observation only"
   const when=enough?"Enough history for a validation attempt":l.earliest?"Earliest validation · "+this.when(l.earliest):"Waiting for continuous readings"
   return `<section class="box timing learning">
     <div class="row"><h3>Learning progress</h3><small>${num(l.observations/12,1," h")} observed</small></div>
     <p>${l.observations} readings · ${l.quarters} complete 15 min intervals</p>
     ${l.recovered?`<p>Includes ${num(l.recovered/12,1," h")} from Recorder with the current room sensor.</p>`:""}
     <div class="learn-grid">${meter("Training examples",l.examples,96)}${meter("Two-hour windows",l.windows,48)}</div>
     <strong>${when}</strong>
     <p>Next model check · ${this.when(l.next_fit)}. Gaps and accuracy checks can delay completion.</p>
     <p>${l.changes} target changes · ${l.relay_valid?"Relay response validated":l.relay_windows+" relay windows"} · ${d.validation_count||0} predictions checked</p>
     ${pending.map(x=>`<p>${x}</p>`).join("")}
     <div class="learn-action"><b class="${g?"mint":""}">${active}</b>
     ${g?`<button data-action="guide-stop">Stop guided learning</button>`:l.eligible&&!z.armed&&!z.resuming?`<p>Up to two one-hour tests at ±0.5°C, followed by Balanced control once validated.</p><button data-action="guide-start">Start guided learning</button>`:""}</div>
    </section>`
 }
 clickAction(a){
   if(a==="guide-start"||a==="guide-stop")return this.guided(a==="guide-start")
   if(a==="master")return this.toggleMaster()
   if(!a)return
   if(a.startsWith("stay-"))return this.showStay(a.slice(5))
   if(a.startsWith("room-"))return this.load(a.slice(5)).then(()=>this.root.querySelector(".shell")?.scrollIntoView({block:"start"}))
   if(a==="settings"||a==="back"||a.startsWith("edit-")){
     if(this.dirty&&!window.confirm("Discard unsaved household changes?"))return
     this.seq++
     this.dirty=false
     this.preferences=a==="settings"
     this.scrollTop=0
     if(this.preferences)return this.render()
     return this.load(a.startsWith("edit-")?a.slice(5):this.zone?.id).then(()=>{
       if(a.startsWith("edit-"))this.root.querySelector("dialog")?.showModal()
     })
   }
   if(a==="factory"||a==="inherit"){
     const form=this.root.querySelector(a==="factory"?"#defaults":"dialog form")
     for(const [key,value] of Object.entries(a==="factory"?this.r.factory:this.r.defaults)){
       const input=form.elements.namedItem(key)
       if(!input)continue
       if(input.type==="checkbox")input.checked=value
       else input.value=value
     }
     form.dispatchEvent(new Event("input"))
     return
   }
   if(a.startsWith("source-"))return this.pickSource(a.slice(7))
   if(a==="menu")this.dispatchEvent(new CustomEvent("hass-toggle-menu",{bubbles:true,composed:true}))
   if(a==="retry")this.load()
   if(a.startsWith("id-"))this.load(a.slice(3))
   if(a==="tune"){this.seq++;this.root.querySelector("dialog").showModal()}
   if(a==="close")this.root.querySelector("dialog").close()
   if(a==="future"||a==="past"){this.future=a==="future";if(this.metric==="plan_cost")this.metric="cost";this.render()}
   if(a.startsWith("days-")){this.days=Number(a.slice(5));this.load(this.zone.id)}
 }
 loadSettings(){
   if(!this.r.appliances)return ""
   const states=Object.values(this.h.states||{})
   const options=(value,ok)=>{
     const choices=states.filter(ok)
     if(value&&!choices.some(s=>s.entity_id===value))choices.unshift({entity_id:value,attributes:{}})
     return '<option value="">None</option>'+choices.map(({entity_id:id,attributes:a})=>`<option value="${html(id)}" ${id===value?"selected":""}>${html(a.friendly_name||id)} · ${html(id)}</option>`).join("")
   }
   return `<form id="appliances" class="box"><details><summary>Scheduled loads · ${this.r.appliances.length} configured</summary>
     <p>Forecast charging, sauna use or another appliance. Choose its own power meter and a date and time for the next run. Use average watts while running. This never switches a device on.</p>
     <p>Use separate meters with no overlapping loads. Clear both selectors to remove an entry.</p>
     ${[0,1,2].map(i=>{
       const item=this.r.appliances[i]||{}
       return `<fieldset><legend>Load ${i+1}</legend>
       <label>Power sensor<select name="meter">${options(item.meter,s=>s.entity_id!==this.r.sources.load&&s.entity_id.startsWith("sensor.")&&["W","kW"].includes(s.attributes.unit_of_measurement))}</select></label>
       <label>Scheduled start<select name="start">${options(item.start,s=>s.attributes.device_class==="timestamp"||s.entity_id.startsWith("datetime.")||s.attributes.has_date&&s.attributes.has_time)}</select></label>
       <label>Average power · W<input type="number" min="1" max="50000" name="watts" value="${item.watts??""}"></label>
       <label>Duration · min<input type="number" min="1" max="2880" name="minutes" value="${item.minutes??""}"></label></fieldset>`
     }).join("")}
     <button type="submit" class="primary">Save loads</button><p role="status"></p></details></form>`
 }
 async saveLoads(form){
   const msg=form.querySelector("[role=status]")
   const items=[...form.querySelectorAll("fieldset")].map(f=>{
     const {meter,start,watts,minutes}=f.elements
     return {meter:meter.value,start:start.value,watts:Number(watts.value),minutes:Number(minutes.value)}
   }).filter(x=>x.meter||x.start)
   if(items.some(x=>!x.start||!x.meter||!x.watts||!x.minutes)){msg.textContent="Fill in all four fields for each selected load.";return}
   const submit=form.querySelector("button")
   submit.disabled=true
   try{
     await this.h.callWS({type:"heatshift/appliances",previous:this.r.appliances,items})
     this.r.appliances=items
     this.dirty=false
     form.querySelector("summary").textContent="Scheduled loads · "+items.length+" configured"
     msg.textContent="Forecast settings saved."
     this.root.querySelectorAll("#defaults button,#defaults input,.sources button").forEach(b=>b.disabled=false)
   }catch(e){msg.textContent=e.message||"Unable to save loads."}
   finally{submit.disabled=false}
 }
 settingsPage(header){
   const {defaults:v,limits,zones}=this.r
   const line=(key,label,unit="",step="any")=>{
     const custom=zones.filter(z=>z.overrides?.includes(key)).map(z=>html(z.name))
     const control=key==="no_late_boost"?`<input type="checkbox" name="${key}" ${v[key]?"checked":""}>`:
       `<input type="number" step="${step}" min="${limits[key][0]}" max="${limits[key][1]}" name="${key}" required value="${v[key]}">`
     return `<label><span>${label}${custom.length?`<small>Custom · ${custom.join(", ")}</small>`:""}</span><span class="unit">${control} ${unit}</span></label>`
   }
   this.root.innerHTML=header+`<div class="preferences">
     <div class="row"><h2>Settings</h2><a href="${manage}">Manage thermostats ↗</a></div>
     <p class="notice">Choose a source to update it for all zones. You can edit settings with HeatShift off.</p>
     ${this.sourceSettings()}
     ${this.loadSettings()}
     <h3>Household defaults</h3>
     <p class="notice">Applies to new and existing zones. Custom values stay in place. Thermostat and room limits always take priority.</p>
     <form id="defaults">
     <div class="pref-grid">
     <section class="box"><h3>Room comfort</h3><p>Air temperatures for the Savings profile. Floor targets stay in each zone.</p>
     ${line("ideal","Preferred","°C")}${line("normal_min","Normal minimum","°C")}${line("normal_max","Normal maximum","°C")}${line("boost_max","Preheat ceiling","°C")}
     </section>
     <section class="box"><h3>Price peaks</h3><p>Allow cooler rooms only when the extra saving per zone covers reheating.</p>
     ${line("peak_margin","Above daily average","c/kWh")}${line("mild_min","Mild minimum","°C")}${line("mild_eur","Mild saving required","€")}${line("deep_min","Deep minimum","°C")}${line("deep_eur","Deep saving required","€")}
     </section>
     <section class="box"><h3>Price and timing</h3><p>Include only fees missing from the price source.</p>
     ${line("fee","Extra variable fee","c/kWh")}${line("spread","Minimum price spread","c/kWh")}${line("minimum","Hold between changes","× 15 min",1)}${line("no_late_boost","Skip boosts from 23:00")}
     </section>
     <section class="box"><h3>Night and away</h3><p>Local hours from 0 to 23. A reduction of zero keeps the usual temperature.</p>
     ${line("night_start","Night starts","h",1)}${line("night_end","Night ends","h",1)}${line("night_drop","Night reduction","°C")}${line("away_drop","Away reduction","°C")}
     </section>
     <section class="box"><h3>Heating pauses</h3><p>Zero minutes disables pauses. Permission to turn a thermostat off is separate.</p>
     ${line("pause_limit","Maximum pause","min",15)}${line("pause_buffer","Restart margin","°C")}${line("pause_cents","Extra saving","c")}
     </section>
     <section class="box"><h3>Zones</h3><p>Review room limits and override individual defaults. Custom values appear next to each setting.</p>
     ${zones.map(z=>`<button class="edit-zone row" type="button" data-action="edit-${html(z.id)}"><span>${html(z.name)}</span><small>${z.overrides?.length?z.overrides.length+" custom":"Inherited"} ›</small></button>`).join("")}</section>
     </div>
     <div class="save-bar"><p role="status" id="feedback">${this.saved?"Defaults saved.":""}</p><div class="row"><button type="button" data-action="factory">Reset defaults</button><button type="submit" class="primary">Save defaults</button></div></div>
     </form></div></main>`
   this.saved=false
   this.root.querySelector("#appliances")?.addEventListener("input",()=>{
     this.dirty=true
     this.root.querySelectorAll("#defaults button,#defaults input,.sources button").forEach(b=>b.disabled=true)
   })
   const form=this.root.querySelector("#defaults")
   form.oninput=()=>{
     this.dirty=true
     form.querySelector("#feedback").textContent="Save or discard changes before editing sources."
     this.root.querySelectorAll(".sources button,#appliances button,#appliances input,#appliances select").forEach(b=>b.disabled=true)
   }
 }
 async saveDefaults(form){
   const values=Object.fromEntries([...new FormData(form)].map(([k,v])=>[k,Number(v)]))
   values.no_late_boost=form.elements.no_late_boost.checked
   const button=form.querySelector(".primary")
   button.disabled=true
   try{
     await this.h.callWS({type:"heatshift/defaults",settings:values,original:this.r.defaults})
     this.dirty=false
     this.saved=true
     await this.load(this.zone?.id)
   }catch(err){
     button.disabled=false
     form.querySelector("#feedback").textContent=err.message||"Unable to save settings."
   }
 }
 householdBar(){
   const {plan:p,occupied,away_at}=this.r.household, now=this.r.now
   const modes={
     auto:["Auto","M3 12a9 9 0 1 1 18 0 9 9 0 0 1-18 0 M8 16l4-9 4 9m-6-3h4"],
     home:["Home","M2 11l10-8 10 8M5 9v12h5v-7h4v7h5V9"],
     away:["Away","M10 4H4v16h6M9 12h12m-5-5 5 5-5 5"],
     vacation:["Vacation","M3 7h18v13H3zM9 7V4h6v3M7 7v13M17 7v13"]
   }
   const until=p.end?" until "+this.when(p.end):""
   const auto=p.follow?(occupied==null?"Presence unavailable · usual settings":occupied?"Someone home":away_at>now?"Empty · Away from "+this.when(away_at,false):"House empty"):"Automatic"
   const back=p.end-p.lead*3600
   const label=p.mode==="auto"?auto:p.mode==="home"?"Home"+until:p.mode==="away"?"Away"+until:
     now<p.start?"Vacation from "+this.when(p.start):p.smart?"Vacation · back "+this.when(p.end):now<back?"Vacation · resume "+this.when(back):"Returning "+this.when(p.end)
   const description=p.mode==="vacation"?(now<p.start?"Now · "+auto:p.smart?"Smart return · up to "+p.lead+" h per room":now<back?"Back "+this.when(p.end):"Usual schedule resumed"):
     p.mode==="auto"?(p.follow?"Following Home Assistant presence":"Using each room’s settings"):p.mode==="home"?"Ignore absence while guests are home":"Use each zone’s away reduction"
   const tabs=Object.entries(modes).map(([id,[name,path]])=>`<button data-action="stay-${id}" aria-pressed="${p.mode===id}"><svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24"><path d="${path}" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"/></svg>${name}</button>`).join("")
   return `<section class="housebar"><div><div class="tag">Household</div><h3>${label}</h3><small>${description}</small></div><div class="staytabs" role="group" aria-label="Household mode">${tabs}</div></section>
   ${this.savedMode?`<p class="saved-mode" role="status">${this.savedMode}</p>`:""}`
 }
 glance(){
   return `<div class="glance">${this.r.zones.map(z=>{
     const d=z.data, floor=z.kind==="floor", first=d.schedule?.[0]
     const change=this.r.enabled&&z.armed&&first&&d.schedule.find(r=>r.target!==first.target||((r.phase==="Coast")!==(first.phase==="Coast")))
     const temp=z.current??d.probe, target=this.h.states?.[z.thermostat]?.attributes.temperature??d.observed_target
     const next=change?`${this.when(change.at,this.when(change.at,true,false)!==this.when(this.r.now,true,false))} → ${change.phase==="Coast"?"Off":num(change.target,1,"°")}`:""
     const status=z.guided?"Guided learning":z.resuming?"Resuming":!this.r.enabled?"Read only":z.armed&&d.status==="controlling"?(d.action==="floor drying"?"Drying":first?.phase==="Coast"?"Coasting":d.action==="return heating"?"Returning":d.away?"Away":first?.target>z.settings.base?"Preheating":first?.target<z.settings.base?"Setback":"Maintaining"):d.status||"Waiting"
     return `<button class="roomtile" data-action="room-${html(z.id)}" aria-pressed="${z.id===this.zone.id}">
       <span class="roomtitle">${html(z.name)}</span><span class="roomvalue">${num(temp,1,"°")} <small>${floor?"floor":"room"}</small></span>
       <small class="roomtarget">${this.h.states?.[z.thermostat]?.state==="off"?"Heat off":"Target "+num(target,1,"°")}</small>
       <span class="roomstate ${z.armed?"mint":""}">${html(status)}</span>${next?`<small class="roomnext">${next}</small>`:""}</button>`
   }).join("")}</div>`
 }
 showStay(mode){
   this.seq++
   const {plan:p}=this.r.household, vacation=mode==="vacation", auto=mode==="auto"
   const local=t=>{
     if(!t)return ""
     const parts=new Intl.DateTimeFormat("sv-SE",{timeZone:this.r.timezone,year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).formatToParts(new Date(t*1000))
     const v=Object.fromEntries(parts.map(x=>[x.type,x.value]))
     return v.year+"-"+v.month+"-"+v.day+"T"+v.hour+":"+v.minute
   }
   const titles={auto:"Automatic presence",home:"Stay home",away:"Away from home",vacation:"Plan a vacation"}
   const detail={auto:"Use each room’s presence sensor. Optionally follow zone.home for rooms without one. Unknown presence keeps the usual schedule.",home:"Keep normal heating for guests even if everyone tracked by Home Assistant leaves. Night settings still apply.",away:"Use the configured absence reduction in each room. Select Auto when you return early.",vacation:"Use away settings during the trip, then give the floors time to warm up before you return."}
   const trip=p.mode==="vacation"
   const dialog=document.createElement("dialog")
   dialog.setAttribute("aria-labelledby","stay-title")
   dialog.className="staydialog"
   const participants=this.r.zones.filter(z=>z.armed&&!z.guided&&z.mode!=="away")
   const count=participants.length
   dialog.innerHTML=`<form id="stay">
     <div class="row"><h3 id="stay-title">${titles[mode]}</h3><button type="button" class="dismiss">Close</button></div>
     <p>${detail[mode]}</p>
     ${auto?`<label class="choice"><span>Use household presence<br><small>Home Assistant · zone.home</small></span><input name="follow" type="checkbox" ${p.follow?"checked":""}></label>
     <div class="delay"><label>Wait after everyone leaves<select name="delay">${[0,15,30,60,120].map(v=>`<option value="${v}" ${v===(p.delay??30)?"selected":""}>${v?v+" min":"Next quarter hour"}</option>`).join("")}</select></label>
     <small>Only use this if Home Assistant tracks everyone. The delay applies to zone.home only.</small></div>`:vacation?`
     <label>Departure <small>· Leave blank to start now</small><input type="datetime-local" name="start" step="900" value="${trip?local(p.start):""}"></label>
     <label>Return<input type="datetime-local" name="end" step="900" value="${trip?local(p.end):""}" required></label>
     <label class="choice"><span>Smart return<br><small>Choose a start time per room</small></span><input name="smart" type="checkbox" ${trip&&p.smart?"checked":""}></label>
     <label><span class="leadtext">Resume normal schedule</span><select name="lead">${Array.from({length:25},(_,i)=>`<option value="${i}" ${i===(trip?p.lead:2)?"selected":""}>${i?i+" h before return":"At return"}</option>`).join("")}</select></label>
     <div class="smarthelp" hidden><small>HeatShift can start later if the room should recover in time at a lower cost. Without enough data it uses the full window.</small></div>
     <small>${html(this.r.timezone)} · 15-minute steps. Auto resumes at return.</small>`:`
     <label>Duration<select name="hours"><option value="0">Until I change it</option>${[2,4,8,24].map(h=>`<option value="${h}">${h} hours</option>`).join("")}</select></label>`}
     ${!auto&&mode!=="home"&&count?`<div class="tag">Usual → Away · before price adjustments</div>${participants.map(z=>{
       const s=z.settings,reduced=z.away_target
       return `<div class="stayrow"><span>${html(z.name)}</span><span>${num(s.base,1,"°")} → ${num(reduced,1,"°")}</span></div>`
     }).join("")}`:""}
     <p>${!this.r.enabled?"HeatShift is off. This will apply when enabled.":count?count+" controlled "+(count===1?"zone":"zones")+" · Thermostat holds, comfort limits and drying take priority.":"No eligible zones under automatic control."} ${p.mode!=="auto"&&mode!==p.mode?"Replaces the current "+p.mode+" setting.":""}</p>
     <div role="alert"></div>
     <div class="row"><button type="button" class="dismiss">Cancel</button><button class="primary" type="submit">${auto?"Use Auto":vacation?"Save vacation":mode==="home"?"Set Home":"Set Away"}</button></div>
   </form>`
   if(auto){
     const follow=dialog.querySelector("[name=follow]")
     follow.onchange=()=>dialog.querySelector(".delay").hidden=!follow.checked
     follow.onchange()
   }
   if(vacation){
     const smart=dialog.querySelector("[name=smart]"), lead=dialog.querySelector("[name=lead]")
     smart.onchange=()=>{
       dialog.querySelector(".leadtext").textContent=smart.checked?"Earliest return heating":"Resume normal schedule"
       dialog.querySelector(".smarthelp").hidden=!smart.checked
       lead.options[0].disabled=smart.checked
       if(smart.checked&&lead.value==="0")lead.value="2"
     }
     smart.onchange()
   }
   dialog.querySelectorAll(".dismiss").forEach(el=>el.onclick=()=>dialog.close())
   dialog.onclose=()=>dialog.remove()
   dialog.querySelector("form").onsubmit=async e=>{
     e.stopPropagation()
     e.preventDefault()
     const form=e.target, fields=new FormData(form)
     const settings={mode,follow:auto?fields.has("follow"):p.follow,delay:auto?Number(fields.get("delay")):(p.delay??30)}
     if(vacation)Object.assign(settings,{start:fields.get("start"),end:fields.get("end"),lead:Number(fields.get("lead")),smart:fields.has("smart")})
     else if(!auto)settings.hours=Number(fields.get("hours"))
     form.querySelector(".primary").disabled=true
     try{
       await this.h.callWS({type:"heatshift/presence",previous:p,settings})
       dialog.close()
       this.savedMode=this.r.enabled?"Saved · Forecast refreshes within 5 minutes. Targets are reviewed every quarter hour.":"Saved · HeatShift remains off."
       await this.load(this.zone?.id)
     }catch(err){
       form.querySelector("[role=alert]").textContent=err.message||"Unable to save. Please retry."
       form.querySelector(".primary").disabled=false
     }
   }
   this.root.append(dialog)
   dialog.showModal()
 }
 homeElectricity(){
   const el=this.r.electricity
   if(!el)return ""
   const days=[el,el.tomorrow].filter(Boolean)
   const top=Math.max(1,...days.flatMap(day=>day.hours.map(h=>Math.max(h.actual+h.forecast,h.recorded_minutes?(h.prediction??0):0))))
   const scale=Math.ceil(top/2)*2
   const energy=v=>num(v,1," kWh")
   const clock=t=>this.when(t,false)
   const dayBlock=(day,index)=>{
     const hours=day.hours,first=hours[0].at
     const name=index?"Tomorrow":"Today"
     const peak=hours.filter(h=>!h.missing).sort((a,b)=>b.actual+b.forecast-a.actual-a.forecast)[0]
     const labels=hours.map(h=>clock(h.at))
     const time=(h,i)=>labels.indexOf(labels[i])===labels.lastIndexOf(labels[i])?labels[i]:new Date(h.at*1000).toLocaleTimeString("en-GB",{timeZone:this.r.timezone,hour:"2-digit",minute:"2-digit",timeZoneName:"shortOffset"})
     const comparable=h=>h.recorded_minutes>0&&Number.isFinite(h.prediction)
     const saved=hours.some(h=>comparable(h)&&h.prediction_source==="saved")
     const rebuilt=hours.some(h=>comparable(h)&&h.prediction_source==="reconstructed")
     const bars=hours.map((h,i)=>{
       const current=h.at<=this.r.now&&this.r.now<h.at+3600
       const overlay=comparable(h),reconstructed=h.prediction_source==="reconstructed"
       const diff=h.actual-h.prediction
       const title=[time(h,i),h.recorded_minutes?num(h.actual,2," kWh recorded")+(h.recorded_minutes<60?" ("+h.recorded_minutes+" min)":""):"",
         overlay?num(h.prediction,2,reconstructed?" kWh reconstructed":" kWh predicted"):"",
         overlay&&h.recorded_minutes===60?(diff>0?"+":"")+num(diff,2," kWh vs estimate"):"",
         h.recorded_minutes+h.missing<60?num(h.forecast,2," kWh estimated")+(h.recorded_minutes?" for remainder":""):"",
         h.missing?h.missing+" min missing":"",h.cost!=null?eur(h.cost):""].filter(Boolean).join(" · ")
       const mark=overlay?`<b class="mark ${reconstructed?"reconstructed":""}" style="bottom:${100*h.prediction/scale}%"></b>`:""
       return `<span class="hour ${h.missing?"gap":""} ${current?"now-hour":""}" tabindex="0" role="img" aria-label="${name} ${title}" title="${title}"><i style="height:${100*h.actual/scale}%"></i><i style="height:${100*h.forecast/scale}%"></i>${mark}</span>`
     }).join("")
     const ticks=[6,12,18].map(hr=>`<small style="left:${100*labels.indexOf(String(hr).padStart(2,"0")+":00")/hours.length}%">${String(hr).padStart(2,"0")}:00</small>`).join("")
     return `<section class="home-day" aria-label="${name} electricity">
       <div class="row"><h3>${name} <small>${this.when(first,true,false)}</small></h3><small>Estimated cost</small></div>
       <div class="row day-total"><strong>${energy(day.projected)}</strong>${day.projected_cost!=null?`<strong class="orange">${eur(day.projected_cost)}</strong>`:`<small>${day.missing_minutes?"Incomplete data":"Waiting for prices"}</small>`}</div>
       <div class="load-chart">
        <div class="load-scale"><small>${scale}</small><small>${scale/2}</small><small>0</small></div>
        <div class="hourly">${bars}</div>
        <div class="load-axis"><small>00:00</small>${ticks}<small>24:00</small></div>
       </div>
       <div class="row energy-key">${index?"":`<small class="mint">■ Recorded ${energy(day.used)}</small>`}${saved?'<small class="orange">━ Predicted</small>':""}${rebuilt?'<small class="orange">┄ Reconstructed</small>':""}${day.estimated!=null?`<small class="orange">▧ Estimated ${energy(day.estimated)}</small>`:""}</div>
       <p class="inspect" aria-live="polite">${peak&&day.projected!=null?"Peak · "+time(peak,hours.indexOf(peak))+" · "+energy(peak.actual+peak.forecast)+(peak.cost!=null?" · "+eur(peak.cost):""):"Incomplete meter history"}</p>
       ${day.split_minutes?`<p>${num(day.split_minutes/60,1," h")} itemised · Other ${energy(day.components.base)} · Heating ${energy(day.components.heating)} · Scheduled ${energy(day.components.appliances)}</p>`:""}
       ${day.missing_minutes?`<p>${day.missing_minutes} min without enough data for a full estimate.</p>`:""}
     </section>`
   }
   return `<section class="box power"><div class="row home-title"><h3>Home electricity</h3><span><small>Now</small> ${num(el.watts==null?null:el.watts/1000,2," kW")}</span></div>
     <div class="day-grid">${days.map(dayBlock).join("")}</div>
     ${el.warnings?.length?`<p>${el.warnings.map(html).join(" · ")}</p>`:""}
     <details class="load-help"><summary>How the estimate works</summary>
     <p>Bars show hourly household use in kWh, including heating. Solid bars show meter readings. Stripes estimate use from the previous seven days. Where histories match, we subtract tracked loads before taking the hourly median, then add scheduled loads and controlled heating once. Other use includes any untracked loads. The two days use the same scale.</p>
     <p>Orange lines show the last prediction saved before each hour. Dashed lines reconstruct it from prior days when no prediction was saved. Select a completed hour to see recorded minus predicted use.</p>
     <p>Costs use the selected zone’s 15-minute prices and variable fees. A daily cost appears once every interval has a price. Select a bar for its energy and cost.</p>
     ${el.gap_minutes?`<p>Today’s meter history is missing ${el.gap_minutes} min.</p>`:""}</details></section>`
 }
 reason(d){
   if(!d)return ""
   const why={"floor drying":"Drying the floor","power limit":"Power limit","comfort limit":"Protecting comfort","external heat":"External heat","away":"Away reduction","night":"Night schedule","preheating":"Heating before a price rise","using stored heat":"Using stored heat","small price spread":"Prices too close to shift","maintaining":"Usual schedule","return heating":"Return heating","deferred by shared power limit":"Deferred by power limit"}
   return html(why[d.action]||(d.phase==="Coast"?"Coasting":d.action||d.status||"Waiting"))
 }
 decisions(){
   const changes=this.r.history?.changes
   if(!changes?.length)return ""
   return `<details id="decisions" ${this.logOpen?"open":""}><summary>Recent decisions · 24 h</summary>
     <p>Latest recommendations. Targets don’t confirm that the relay switched.</p>
     ${changes.map(({at,decision:d})=>`<div class="logrow"><time>${this.when(at)}</time><span>${this.reason(d)}${d.status&&d.action?`<small>${html(d.status)}</small>`:""}</span><b>${d.phase==="Coast"?"Off":d.target!=null?num(d.target,1,"°"):"—"}</b></div>`).join("")}</details>`
 }
 arrival(d,z){
   const a=d.arrival
   if(!a||!this.r.household?.plan.smart||a.end!==this.r.household.plan.end)return ""
   const why={waiting:"Waiting for prices through return",fixed:"Full window · no calibrated power",started:"Return period started",smart:"Later start costs less in the forecast",full:"Using the full available window"}
   return `<div class="arrival"><b>Smart return · ${this.when(a.start)}</b>
     <small>${why[a.method]}</small>
     ${a.probe!=null?`<small>Expected at ${this.when(a.end)} · ${num(a.probe,1,"°")} ${z.kind==="floor"?"floor":"room"}${a.air!=null?" · "+num(a.air,1,"°")+" air":""}</small>`:""}</div>`
 }
 zonePlan(d,z){
   const now=this.r.now
   const clock=t=>this.when(t,false)
   const energy=v=>num(v,1," kWh")
   const plan=d.schedule||[]
   const base=z.settings.base
   const target=p=>p.phase==="Coast"?"Off":num(p.target,1,"°C")
   const type=p=>p.phase==="Coast"?"pause":p.target>base?"up":p.target<base?"down":"flat"
   const duration=plan.length/4
   const heading=!this.r.enabled?"Preview":z.resuming?"Resuming":z.armed?"Automatic":d.status==="learning"?"Learning":"Advisory"
   const summary=`<div class="row"><h3>Thermostat plan</h3><span class="tag">${heading}</span></div>`
   const forecast=()=>{
     if(!plan.length){
       const observed=d.observed_target
       const waiting=d.status==="learning"?"Learning how this zone responds to heating. A forecast will appear once the model is validated.":html(d.status||"Waiting for a forecast")
       return `<p>${waiting}</p>${Number.isFinite(observed)?`<div class="row plan-title"><small>Thermostat target</small><b>${num(observed,1,"°C")}</b></div>`:""}`
     }
     const start=plan[0].at,end=plan.at(-1).at+900
     const changes=[]
     for(const p of plan){
       if(type(p)==="flat")continue
       const last=changes.at(-1)
       if(last&&last.end===p.at&&last.target===p.target&&last.away===p.away&&type(last)===type(p))last.end+=900
       else changes.push({...p,end:p.at+900})
     }
     const period=p=>{
       const label={up:"↑ Boost",down:p.away?"↓ Away":"↓ Setback",pause:"Ⅱ Pause"}[type(p)]
       const active=p.at<=now&&now<p.end
       const same=this.when(p.at,true,false)===this.when(p.end,true,false)
       const stop=same?clock(p.end):clock(p.end)==="00:00"&&p.end-p.at<=86400?"24:00":this.when(p.end)
       return `<div class="period ${active?"current":""}"><span class="${type(p)}">${label}</span><span>${this.when(p.at,true,false)} <span>${clock(p.at)} – ${stop}</span></span><b>${target(p)}</b></div>`
     }
     const drying=plan.filter(p=>p.drying)
     const first=plan[0]
     const held=first.drying?`<p>Drying at the usual target while the source is warm. Rechecked every five minutes. The current plan reserves time through ${this.when(drying.at(-1).at+900)}.</p>`:""
     return `<p>${duration} h · ${this.when(start)} – ${this.when(end)}${d.energy!=null?" · "+energy(d.energy)+" estimated":""}${d.cost!=null?" · "+eur(d.cost):""}</p>
       <div class="row plan-title"><b>${z.kind==="floor"?"Floor":"Room"} target now · ${target(first)}</b><small>Usual ${num(base,1,"°C")}</small></div>
       ${d.action?`<small>${this.reason(d)}</small>`:""}
       ${this.arrival(d,z)}
       ${held}
       ${changes.length?changes.slice(0,3).map(period).join(""):`<p>No target changes planned.${d.action==="small price spread"?" Prices are within your spread setting.":""}</p>`}
       ${changes.length>3?`<details><summary>${changes.length-3} more changes</summary>${changes.slice(3).map(period).join("")}</details>`:""}`
   }
   return `<section class="box timing">${summary}${forecast()}${this.decisions()}</section>`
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
 heatSettings(z){
   const x=z.external
   if(!x)return ""
   return `<details id="external"><summary>External heat${x.external_heat?" · Connected":""}</summary>
    <p>Optional. Choose a nearby sauna, stove thermometer or on/off indicator. HeatShift only reads this device.</p>
    <label style="display:block">Heat source<select style="display:block;width:100%;max-width:100%;margin-top:8px" id="heat-source"></select></label>
    <label id="heat-threshold">Hot at · °C<input id="heat-temp" type="number" step="any" min="0" max="500" required value="${x.external_threshold}"></label>
    <label id="heat-delay">Cooldown · min<input id="heat-tail" type="number" min="0" max="360" required value="${x.external_tail}"></label>
    ${z.kind==="floor"?`<label class="choice" id="drying-row"><span class="row">Hold usual target for drying<input type="checkbox" id="heat-drying" ${x.external_drying?"checked":""}></span></label>
    <p id="drying-note">Keep the usual floor target instead of price, night or away reductions. The thermostat still cycles normally. Power and temperature limits apply.</p>`:""}
    <p>While on or hot, and during cooldown, HeatShift skips price boosts and excludes these readings from normal learning. Comfort limits still apply. Changing the source or thresholds retrains this zone.</p></details>`
 }
 setupHeat(z){
   const select=this.root.querySelector("#heat-source")
   if(!select)return
   const current=z.external.external_heat
   const label=id=>this.h.states?.[id]?.attributes?.friendly_name||id
   select.add(new Option("None", ""))
   if(current)select.add(new Option(label(current), current,true,true))
   const sync=()=>{
     this.root.querySelector("#heat-threshold").style.display=/^(climate|sensor)\./.test(select.value)?"":"none"
     this.root.querySelector("#heat-delay").style.display=select.value?"":"none"
     for(const el of this.root.querySelectorAll("#drying-row,#drying-note"))el.style.display=select.value?"":"none"
   }
   sync()
   select.onchange=sync
   this.root.querySelector("#external").ontoggle=e=>{
     if(!e.target.open)return
     e.target.ontoggle=null
     const ids=Object.keys(this.h.states||{}).filter(id=>id!==current&&id!==z.thermostat&&id!==z.room_sensor&&
       (/^(climate|switch|input_boolean|binary_sensor)\./.test(id)||id.startsWith("sensor.")&&this.h.states[id].attributes?.unit_of_measurement==="°C"))
     for(const id of ids.sort((a,b)=>label(a).localeCompare(label(b))))select.add(new Option(label(id)+" · "+id,id))
   }
 }
 async save(e){
  e.preventDefault()
  const form=e.target
  if(form.id==="appliances")return this.saveLoads(form)
  if(form.id==="defaults")return this.saveDefaults(form)
  const values=Object.fromEntries([...new FormData(form)].map(([k,v])=>[k,Number(v)]))
  if(form.elements.no_late_boost)values.no_late_boost=form.elements.no_late_boost.checked
  form.querySelector(".primary").disabled=true
  try{
    const ext=this.zone.external?{previous_external:this.zone.external,external:{
      external_heat:form.querySelector("#heat-source").value,
      external_threshold:form.querySelector("#heat-temp").valueAsNumber,
      external_tail:form.querySelector("#heat-tail").valueAsNumber,
      external_drying:Boolean(form.querySelector("#heat-source").value&&form.querySelector("#heat-drying")?.checked)
    }}:{}
    await this.h.callWS({type:"heatshift/tune",zone:this.zone.id,...ext,...(this.zone.room_sensor?{air_on_change:form.querySelector("#air-on-change").checked,room_sensor:this.zone.room_sensor}:{}),settings:values,original:this.zone.settings,savings:form.querySelector("#savings").checked,original_mode:this.zone.mode})
    await this.load(this.zone.id)
    const msg=this.root.querySelector("#notice")
    if(msg)msg.textContent="Zone settings saved."
  }catch(err){
    form.querySelector("#err").textContent=err.message||"Unable to save. Try again."
    form.querySelector(".primary").disabled=false
  }
 }
 when(t,date=true,time=true){
   return new Date(t*1000).toLocaleString("en-GB",{timeZone:this.r.timezone,...(date?{day:"numeric",month:"short"}:{}),...(time?{hour:"2-digit",minute:"2-digit"}:{})})
 }
 summaryCards(z,d){
   const s=z.settings,c=z.cal,r=z.relay||{},today=r.periods?.today
   const floor=z.kind==="floor"
   const readings=[[floor?"Floor":"Room",d.probe,s.low,s.high]]
   if(floor&&z.room_sensor)readings.unshift(["Room",d.air,s.air_low,s.air_high])
   const outside=readings.find(([,v,lo,hi])=>[v,lo,hi].every(Number.isFinite)&&(v<lo||v>hi))
   const valid=readings.every(row=>row.slice(1).every(Number.isFinite))
   const status=outside?outside[0]+(outside[1]<outside[2]?" below range":" above range"):valid?"In range":"Waiting for data"
   const limit=v=>Number.isFinite(v)?Number(v.toFixed(1)):"—"
   const relay=this.r.enabled&&r.state&&d.power_method==="Relay estimate"
   const minutes=today?.runtime
   const duration=Number.isFinite(minutes)?Math.floor(Math.round(minutes)/60)+" h "+Math.round(minutes)%60+" min":"—"
   const watts=relay?r.watts:d.heating_w
   return `<div class="explain">
     <div class="box"><div class="row"><h3>Comfort</h3><b class="${outside?"orange":valid?"mint":""}">${status}</b></div>
       <div class="facts">${readings.map(([label,v,lo,hi])=>`<span>${label} <small>${limit(lo)}–${limit(hi)}°C</small></span><span>${num(v,1,"°C")}</span>`).join("")}</div>
       <details><summary>Learning progress</summary><p>Usual target ${num(s.base,1,"°C")} · 2 h error ${num(d.error,2,"°C")}</p>
         <p>${d.model_samples??0} intervals · ${d.validation_count??0} validation windows · Baseline error ${num(d.persistence,2,"°C")}</p></details>
     </div>
     <div class="box"><div class="row" ${relay&&z.relay_entity?`data-relay="${html(z.relay_entity)}"`:""}><h3>${html(d.power_method||"Heating power")}</h3><small class="${watts>0?"lit":""}">${relay?html(r.state):"Now"}</small><b class="${watts>0?"lit":""}">${num(watts,0," W")}</b></div>
       <div class="facts">
         ${relay?`<small>On today</small><span>${duration}</span>`:`<small>Circuit power</small><span>${num(d.circuit_w,0," W")}</span>`}
         <small>Energy today</small><span>${num(relay?today?.energy:d.energy_today,2," kWh")}</span>
       </div>
       ${relay||c||d.power_method==="Uncalibrated"?`<details><summary>How it’s estimated</summary>
       ${relay?`<p>Tracked on time × ${num(r.rated??d.circuit_w,0," W")} circuit power.</p>`:""}
       ${c?`<p>${c.hits} of ${c.tested} pulses matched · ${html(c.meter)} · ${c.period} s cycle · ×${num(c.scale,3)} demand.</p>`:""}
       ${d.power_method==="Uncalibrated"?"<p>Check power inputs under Manage thermostats.</p>":""}</details>`:""}
     </div></div>`
 }
 relayTable(z){
  const zones=this.r.zones.filter(v=>v.relay?.state)
  if(!this.r.enabled||!zones.length)return ""
  const r=z.relay||{},cal=r.calibration,m=r.response||{},period=r.periods
  const runtime=v=>Number.isFinite(v)?(v<60?num(v,1," min"):num(v/60,1," h")):"—"
  return `<section class="box relays"><div class="row"><h3>Heating relays</h3><span class="tag">Today</span></div>
    <div class="relayline"><small>Zone</small><small>Relay</small><small>Now</small><small>On time</small><small>Cost</small></div>
    ${zones.map(v=>{
      const a=v.relay,t=a.periods?.today,lit=a.watts>0?"lit":""
      return `<button class="relayline" data-action="id-${html(v.id)}" data-relay="${html(v.relay_entity)}" aria-pressed="${v.id===z.id}"><span>${html(v.name)}</span><span class="${lit}">${html(a.state)}</span><span class="${lit}">${num(a.watts,0," W")}</span><span>${runtime(t?.runtime)}</span><span>${relayCost(t?.cost)}</span></button>`
    }).join("")}
    <p>Relay time × estimated load · Tracked intervals only. The history chart fills gaps with demand estimates when available.</p>
    ${period?`<details id="relay-info" ${this.relayOpen?"open":""}><summary>${html(z.name)} · ${num(r.rated,0," W")} · ${runtime(period.today.priced)} priced</summary>
      <div class="relay-detail"><section><div class="tag">Relay estimates</div>
      ${[["Today","today"],["Month","month"],["Year","year"]].map(([label,key])=>`<p class="row"><span>${label}</span><span>${num(period[key].energy,2," kWh")} · ${relayCost(period[key].cost)}</span></p>`).join("")}
      <p>${html(cal.confidence)} · ${cal.pairs} matched cycles${cal.watts?` · ${cal.watts} W from meter`:""}</p>
      ${r.counter_delta!=null?`<p>Device counter · ${num(r.counter_delta,2," kWh")} in ${num(r.counter_hours,1," h")}${r.counter_estimate!=null?" · Relay "+num(r.counter_estimate,2," kWh"):""}. Reports may lag.</p>`:""}</section>
      <section><div class="tag">Thermal response · preview</div>
      ${m.gain?`<p>${num(m.gain,2,"°C/kWh")} · ${num(m.delayed,0,"%")} delayed</p>
        <p>Cooling ${num(m.cooling,2,"°C/h")} · Reserve ${num(m.reserve,2," kWh")}</p>
        <p>${m.limit!=null?`Lower probe limit in about ${m.limit} min`:m.reserve!=null?"Above probe limit for the next 2 h":"Waiting for recent readings"}</p>`:
        `<p>${m.windows??0} half-hour samples. Learning from heating and cooling. Estimates appear after a validation check.</p>`}
        <p>For comparison only. Heating decisions are unchanged.</p></section></div></details>`:""}
    </section>`
 }
 forecastAccuracy(){
  const c=this.r.forecast_check
  if(!c)return ""
  const error=c.count?`2 h mean absolute error · ${num(c.probe,2,"°C")} probe${c.air!=null?" · "+num(c.air,2,"°C")+" air":""} (${c.count} checks)`:"Waiting for paired two-hour forecasts and readings."
  const energy=c.matched_minutes?`<p>First-quarter forecasts totalled ${num(c.predicted,2," kWh")}. Relay runtime indicates ${num(c.observed,2," kWh")} over the same ${num(c.matched_minutes/60,2," h")} of automatic operation.</p>`:""
  return `<details class="load-help"><summary>Forecast checks · last 24 h</summary><p>${error}</p>${Object.entries(c.by_target||{}).map(([k,v])=>`<p>${k==="steady"?"Steady target":"Target changed"} · ${num(v.mae,2,"°C")} mean error · ${v.n} forecasts</p>`).join("")}${energy}<p>Power estimate · ${this.zone.data.weather_duty?"includes a validated outdoor temperature adjustment":"no separate weather adjustment"}. Relay estimates use the configured circuit power.</p></details>`
 }
 research(d){
   const c=d.checks,a=d.shadow
   if(!c&&!a)return ""
   const errors=groups=>Object.entries(groups||{}).map(([k,v])=>`<p>${k==="steady"?"Steady target":"Target changed"} · ${v.n} checks · ${num(v.mae,2,"°C")} vs ${num(v.flat,2,"°C")} unchanged</p>`).join("")
   return `<details class="box audit"><summary>Model checks · observation only</summary>
     <p>${html(a?.reason||"Waiting for a validated plan")}${a?.net!=null?` · ${relayCost(a.net)} after reserve and error · ${num(a.target,1,"°C")} initially, recovered by ${this.when(a.until)}`:""}</p>
     ${a?.steady?.length?`<p>With the current target held for ${num(a.steady.length/4,2," h")} · ${num(a.steady.reduce((s,r)=>s+r.energy,0),2," kWh")} · ending probe ${num(a.steady.at(-1).probe,1,"°C")}</p>`:""}
     <p>${c?.start?this.when(c.start):"Last complete day"} · ${c?.checks||0} matched quarters · ${c?.valid?"beat average runtime":"collecting evidence"}</p>
     ${c?.mae!=null?`<p>Mean error ${num(c.mae,3," kWh")} per quarter · overall bias ${num(c.bias,2," kWh")} (${relayCost(c.cost_bias)})</p>`:""}
     ${errors(c?.temperature)}
     ${c?.groups?.length?`<details><summary>By target and outdoor temperature</summary>${c.groups.map(g=>`<p>${g.target}° · ${g.outside} to &lt;${g.outside+5}° outdoors · ${html(g.source)} · ${g.n} quarters · bias ${num(g.bias,3," kWh")} / ${relayCost(g.cost_bias)}</p>`).join("")}</details>`:""}
     ${Object.entries(c?.warmth||{}).map(([key,v])=>`<p>${html(key)} · extra probe rise ${num(v,2,"°C")} per quarter</p>`).join("")}
     <p>Bias is predicted minus recorded. Temperature checks replay the actual targets for two hours. These tests never change a thermostat.</p></details>`
 }
 observed(o){
  if(!o)return ""
  const hours=n=>num((n||0)/60,2," h")
  return `<div class="box relays audit"><div class="row"><h3>Controlled heating</h3><span class="tag">${hours(o.minutes)} matched</span></div>
    <p class="row"><b>${html(o.evidence||"Insufficient evidence")}</b>${o.evidence&&o.vs_static!=null?`<strong>${relayCost(Math.abs(o.vs_static))}</strong>`:""}</p>
    ${o.minutes?`<p>Relay estimate ${relayCost(o.actual)} · usual target model ${relayCost(o.static)}</p>`:""}
    <p>Advisory ${hours(o.advisory)} · Unverified ${hours(o.unverified)} · No plan ${hours(o.missing)}</p>
    <details><summary>Coverage and baseline error</summary>
    <p>Only fully priced, confirmed automatic quarters count. Savings need recovered temperatures and a difference larger than the fixed-target error allowance (${relayCost(o.uncertainty)}).</p>
    ${o.advisory?`<p>Advisory simulation · usual minus proposed ${relayCost(o.advisory_delta)}. Excluded from savings.</p>`:""}
    ${(o.reference||[]).map(g=>`<p>${g.target}° · ${g.outside} to &lt;${g.outside+5}° outdoors · ${html(g.external)} · ${g.quarters} quarters · bias ${num(g.bias,3," kWh")} / ${relayCost(g.cost_bias)}</p>`).join("")}</details></div>`
 }
 render(){
  this.logOpen=this.root.querySelector("#decisions")?.open??this.logOpen
  this.relayOpen=this.root.querySelector("#relay-info")?.open??this.relayOpen
  const {zones,history:h}=this.r,z=this.zone,f=this.future
  let header=`<style>${css}</style><main><header><button class="hamb" aria-label="Menu" data-action="menu">☰</button><h1>HeatShift</h1>${this.r.defaults?tab(this.preferences?"back":"settings",!!this.preferences,this.preferences?"Overview":"Settings"):`<a href="${manage}">Settings</a>`}<a href="/heatshift-assets/guide.html">Guide</a></header>`
  if(this.preferences&&this.r.defaults)return this.settingsPage(header)
  const on=this.r.enabled===true
  const arming=zones.filter(item=>item.armed).length,pending=zones.filter(item=>item.resuming).length
  const guided=zones.filter(item=>item.guided).length
  const summary=[guided?guided+" in guided learning":"",arming?arming+(arming===1?" zone":" zones")+" under automatic control":"",pending?pending+" waiting to resume":""].filter(Boolean).join(" · ")
  header+=`<section class="master"><div><strong>HeatShift · ${on?"On":"Off"}</strong><p>${on?(summary||"Observation only · Automatic control is off"):"Read-only preview · No background learning or thermostat commands."}</p></div><button role="switch" aria-label="Enable HeatShift" aria-checked="${on}" data-action="master"><span></span></button></section>`
  if(!z&&zones.length){this.root.innerHTML=header+`<p>Restart Home Assistant to finish updating HeatShift, then refresh this page.</p></main>`;return}
  if(!z){this.root.innerHTML=header+`<h2>Connect a thermostat</h2><p class="notice">Add a zone to start learning from local history.</p><a href="${add}">Add zone</a></main>`;return}
  const d=this.r.preview||z.data,s=z.settings
  if(this.r.household){
    header+=this.householdBar()+this.glance()
    this.savedMode=""
  }
  header+=this.homeElectricity()+this.relayTable(z)
  const reporting=zones.filter(item=>item.data.cost_today!=null)
  const total=reporting.length?reporting.reduce((sum,item)=>sum+item.data.cost_today,0):null
  const headroom=reporting.length?Math.min(...reporting.map(item=>item.data.coverage_today??0)):0
  const group=`<div class="group"><div class="tag">Heating today</div><div class="pair"><b class="orange">${eur(total)}</b><small>${reporting.length} of ${zones.length} zones · ${num(headroom,0,"%+ priced")}</small></div></div>`
  const rows=this.rows=f?(d.schedule||[]).map(r=>({...r,plan_cost:r.cost})):h.points
  if(!rows.some(p=>Number.isFinite(p[this.metric]))){
    this.metric=["probe","price","energy","cost"].find(k=>rows.some(p=>Number.isFinite(p[k])))||"probe"
  }
  const x=f?d:h.totals,diff=d.vs_static
  const comp=f?d:(h.comparison||{}),planned=f?d.cost:comp.plan_cost
  const delta=v=>Number.isFinite(v)?(Math.abs(v)<.005?"Level":eur(Math.abs(v))+(v>0?" less":" more")):"—"
  const start=f?rows[0]?.at:h.start,end=f?rows.at(-1)?.at+900:h.end
  this.step=f?900:h.step
  const span=rows.length?`${this.when(start)} – ${this.when(end)}`:"Waiting for a plan"
  const money=f?`Static ${eur(d.static_cost)}`:num(x.coverage,0,"% priced")
  const minutes=f?d.outside_forecast:x.outside
  this.root.innerHTML=header+`<div class="shell">
    <aside>${on?group:""}<div class="tag">Zones · ${zones.length}</div>${zones.map(v=>`<button class="zone" aria-pressed="${z.id===v.id}" data-action="id-${html(v.id)}"><div class="row"><span>${html(v.name)}</span><span>${num(v.data.probe??v.current,1,"°")}</span></div><small>${on?eur(v.data.cost_today)+" today · ":""}${v.guided?"Guided learning":v.data.status==="disabled"?"Read only":html(v.data.status)}</small></button>`).join("")}<a href="${add}">＋ Add zone</a></aside>
    <section>
    <div class="mobile pair"><select id="zone" aria-label="Zone">${zones.map(v=>`<option value="${html(v.id)}" ${v.id===z.id?"selected":""}>${html(v.name)}</option>`).join("")}</select><a href="${add}">＋ Add zone</a></div>
    <div class="row" style="margin-top:10px"><div><h2>${html(z.name)}</h2><p><span class="mint">${html(d.status)}</span> · ${z.guided?"Guided learning":z.armed?"Control on":z.resuming?"Resume pending":"Control off"}<br class="mobile"><span class="sep"> · </span>${z.kind==="floor"?"Floor":"Room"} ${num(d.probe,1,"°C")}${d.air!=null?` · Air ${num(d.air,1,"°C")}`:""}</p></div><button data-action="tune" ${z.guided?"disabled":""}>Tune zone</button></div>
    ${!on?`<p class="notice">${this.r.recorder_history?"Includes local Recorder history. ":""}Read-only setpoint simulation · Outdoor temperature held constant, with no timed pauses or thermostat commands.</p>`:""}
    ${z.external?.external_heat?`<details class="notice"><summary>${html(this.h.states?.[z.external.external_heat]?.attributes?.friendly_name||z.external.external_heat)} · ${html(d.external_status||"Waiting")}${d.external_temperature!=null?" · "+num(d.external_temperature,1,"°C"):""}</summary>
    <p>${["Heating","Residual heat"].includes(d.external_status)?z.external.external_drying?"Floor drying · Usual target "+num(s.base,1,"°C")+". Temperature and power limits apply.":"Price boosts paused. Comfort limits still apply.":d.external_status==="Unavailable"?"No heat assumed. Missing readings are excluded from learning.":"Boosts follow the normal plan."}</p>
    <p>${num((d.external_minutes??0)/60,1," h")} excluded for external heat in the last fit · ${d.external_sessions||0} eligible sessions</p>
    ${d.external_peak_rise!=null?`<p>Median peak rise within an hour after switch-off · ${num(d.external_peak_rise,2,"°C")} across ${d.external_stops} sessions with a steady target. Other heat gains can contribute.</p>`:""}
    <p>${d.external_delta!=null?"Median difference from forecast in the first eligible hour · "+(Math.abs(d.external_delta)<0.005?"under 0.01°C":(d.external_delta>0?"+":"")+num(d.external_delta,2,"°C"))+". Other heat gains can contribute.":"A validated model and three sessions with a stable target are needed for a one-hour estimate."}</p></details>`:""}
    <div id="notice" role="status" class="mint"></div>
    ${on&&(z.guided||d.learning&&(!d.learning.probe_valid||d.learning.air_valid===false)&&["learning","room model uncertain"].includes(d.status))?this.learning(d,z):this.zonePlan(d,z)}
    <nav><div class="tabs">${tab("past",!f,"History")}${tab("future",!!f,"Forecast")}</div>${f?`<p>${span}</p>`:`<div class="tabs">${[1,7,30].map(day=>tab("days-"+day,this.days===day,day===1?"24 h":day+" days")).join("")}</div>`}</nav>
    ${x.energy==null?`<div class="metrics">${tile("Usual target",num(s.base,1,"°C"),z.kind==="floor"?"Floor":"Room")}${tile(f?"In 2 hours":"Current probe",num(f?rows[7]?.probe:d.probe,1,"°C"),f?"Temperature forecast":"Thermostat")}${tile("Outside range",num(minutes,0," min"),f?"Forecast":num(x.observed/60,1," h observed"))}</div><p class="notice">${d.power_method==="Uncalibrated"?"Zone kWh and cost need a circuit meter or a calibrated power estimate. The home graph uses the main meter.":"No zone power data for this interval."}</p>`:`<div class="metrics">${tile(f?"Forecast cost":"Estimated cost",eur(x.cost),money,"orange")}${tile("Electricity",num(x.energy,2," kWh"),html(d.power_method||"No data"))}${f?tile(diff<0?"Extra cost":"Potential saving",eur(diff==null?null:Math.abs(diff)),"vs usual target",diff>0?"mint":""):tile("Outside range",num(minutes,0," min"),num(x.observed/60,1," h observed"))}</div>`}
    <div class="box chart"><div class="tools"><h3>${f?"Planned heating":"Recorded history"}</h3><select id="metric" aria-label="Graph metric">${Object.entries(labels).filter(([v])=>v!=="plan_cost"||!f).map(([v,n])=>`<option value="${v}" ${v===this.metric?"selected":""}>${n}</option>`).join("")}</select></div>
    <p class="notice">${f?`15 min intervals · ${num(minutes,0," min")} outside range`:span+(this.r.recorder_history?" · Includes Recorder history":"")}</p>
    <div id="plot"></div><div class="detail" id="detail"></div>${f&&rows.length?this.forecastAccuracy():""}</div>
    ${!f?this.observed(h.observed):this.research(d)}
    <div class="box compare"><div class="row"><h3>Cost comparison</h3><span class="tag">${f?"Forecast":num(comp.comparison_minutes/60,1," h matched")}</span></div>
    ${planned!=null?`<div style="display:grid;grid-template-columns:1fr auto auto;gap:8px 14px;align-items:center;margin:14px 0;font-size:13px;font-variant-numeric:tabular-nums">
    <small>Strategy</small><small style="text-align:right">Cost</small><small style="text-align:right">Plan difference</small>
    ${[["Static",comp.static_cost,comp.vs_static],["HeatShift",planned,null]].map(([label,v,diff],i)=>`<span class="${i===1?"orange":""}">${label}</span><b style="text-align:right">${eur(v)}</b><span style="text-align:right" class="${diff>0?"mint":diff<0?"orange":""}">${delta(diff)}</span>`).join("")}</div>
    <p>${f?"Same price intervals, before any end-of-plan recovery reserve.":"Simulation only. Includes advisory recommendations while the zone was disarmed."}</p>`:`<p>${f?"Waiting for a calibrated plan.":"Comparison starts after the first complete quarter with a plan. Missing intervals are excluded."}</p>`}
    <details><summary>How the estimates work</summary><p>HeatShift estimates the cost of holding the usual target and the cost of following your selected profile. Each forecast tracks its own temperature. New simulations carry across midnight and restart after gaps or profile or usual target changes.</p></details></div>
    ${on&&z.mode==="tariff"?`<div class="box profile"><div class="row"><h3>Tariff · preview only</h3><span class="mint">Control disabled</span></div><p>${d.published_quarters?num(d.published_quarters/4,2," h")+" of published prices available. The forecast covers up to 48 h.":html(d.status)} Targets are simulated at 15-minute intervals within your configured limits.</p></div>`:""}
    ${on&&z.mode==="savings"?`<div class="box profile">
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
    ${this.summaryCards(z,d)}
    </section></div>
    <dialog aria-label="Tune zone"><form><div class="row"><h3>Tune ${html(z.name)}</h3><button data-action="close" type="button">Close</button></div>
    ${this.r.defaults?`<p>${z.overrides?.length?"Custom settings · "+z.overrides.map(k=>html(k.replaceAll("_"," "))).join(", "):"Using household defaults"}</p><button type="button" data-action="inherit">Use household defaults</button><p>Resets comfort, pauses, fees and timing when saved. Thermostat limits stay unchanged.</p>`:""}
    <label class="choice"><span class="row">Savings profile<input type="checkbox" id="savings" ${z.mode==="savings"?"checked":z.kind==="floor"&&s.air_low==null?"disabled":""}></span></label>
    <p>${z.kind==="floor"&&s.air_low==null?"Savings needs an independent room sensor. Add one under Manage thermostats.":"Savings uses your room limits and calibrated heating power. Turning it off returns to Advisory."}</p>
    ${z.room_sensor?`<label class="choice"><span class="row">Room thermometer reports only changes<input type="checkbox" id="air-on-change" ${z.air_on_change?"checked":""}></span></label>
    <p>Keep its last valid reading while Home Assistant reports it available. Full heating pauses still require a recent reading.</p>`:""}
    ${this.heatSettings(z)}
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
    </details>
    ${"minimum" in s?`<details><summary>Price and timing</summary>
    ${Object.entries({minimum:"Hold · 15 min intervals",fee:"Extra fee · c/kWh",night_start:"Night starts · hour",night_end:"Night ends · hour",night_drop:"Night reduction · °C",away_drop:"Away reduction · °C"}).map(([k,v])=>field(k,v,s[k])).join("")}
    <label class="choice"><span class="row">Skip boosts from 23:00<input type="checkbox" name="no_late_boost" ${s.no_late_boost?"checked":""}></span></label></details>`:""}<p id="err" role="alert">${z.armed?"Disarm before editing.":"Saving updates this zone. It does not enable heating."}</p>
    <div class="row"><a href="${manage}">Thermostats ↗</a><button type="submit" class="primary" ${z.guided||z.armed||z.resuming?"disabled":""}>Save changes</button></div></form></dialog></main>`
  this.setupHeat(z)
  for(const bar of this.root.querySelectorAll(".hour")){
    bar.onfocus=bar.onpointerenter=bar.onclick=()=>bar.closest(".home-day").querySelector(".inspect").textContent=bar.title
  }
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
  const series=temp?["probe","target","air"]:compare?["plan_cost","static_cost"]:[k]
  const all=r.flatMap(p=>series.map(key=>p[key])).filter(Number.isFinite)
  const w=box.clientWidth,h=w>520?228:194,left=47,right=w-6,dx=(right-left)/r.length
  const lo=temp?Math.min(...all)-.4:Math.min(...all,0),hi=temp?Math.max(...all)+.4:Math.max(...all,0)||1
  const y=v=>12+(hi-v)*(h-12)/(hi-lo),x=i=>left+dx*(i+.5)
  const coast=p=>p.phase==="Coast"||p.pause_minutes>0
  let svg=r.map((p,i)=>coast(p)?`<rect x="${left+i*dx}" y="7" width="${dx}" height="${h-7}" fill="#bfc9ff" opacity=".14"/><rect x="${left+i*dx}" y="5" width="${dx}" height="3" fill="#bfc9ff"/>`:"").join("")
  const extended=this.future&&temp&&r.length>8
  if(extended)svg+=`<rect x="${left+8*dx}" y="12" width="${(r.length-8)*dx}" height="${h-12}" fill="#bfc9ff" opacity=".055"/>`
  for(let i=0;i<5;i++){
    const v=lo+(hi-lo)*i/4
    svg+=`<path stroke="#33373e" d="M${left} ${y(v)}H${right}"/><text x="${left-7}" y="${y(v)+4}" text-anchor="end">${num(v,hi-lo<.1?3:hi-lo<1?2:1)}</text>`
  }
  const n=Math.min(r.length,this.step===900?(w>810?9:w>470?5:3):Math.max(3,Math.floor((w-left)/92)))
  for(let j=0;j<n;j++){
    const i=n===1?0:Math.floor(j*r.length/(n-1)),date=this.step>900
    svg+=`<text x="${j===n-1?right:left+i*dx}" y="${h+28}" text-anchor="${j===0?"start":j===n-1?"end":"middle"}">${this.when(r[0].at+i*this.step,date,!date)}</text>`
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
     if(this.future&&key==="target")line+=`${gap?"M"+(left+i*dx)+" ":"V"}${y(v)}H${left+(i+1)*dx} `
     else line+=`${gap?"M":"L"}${this.future?left+(i+1)*dx:x(i)} ${y(v)} `
     gap=false
    }
   })
   if(line)svg+=`<path d="${line}" fill="none" stroke="${colors[j]}" stroke-width="2" ${key==="target"?'stroke-dasharray="5 4"':""}/>`
  })
  const tracked=!this.future&&r.some(p=>p.tracked)
  if(tracked){
   const stripe=(x,width,c)=>`<rect x="${x}" width="${width}" y="${h+4}" height="6" fill="${c}"/>`
   r.forEach((p,i)=>{
    const start=left+i*dx,pos=t=>start+(t-p.at)*dx/this.step
    if(!p.tracked)return
    if(p.tracked_at){
     for(const t of p.tracked_at)svg+=stripe(pos(t),dx/3,"#535963")
     for(const [a,b] of p.runs)svg+=stripe(pos(a),pos(b)-pos(a),"#8dc7b6")
    }else{
     svg+=stripe(start,dx*p.tracked*60/this.step,"#535963")
     svg+=stripe(start,dx*p.runtime*60/this.step,"#8dc7b6")
    }
   })
  }
  const gaps=!this.future&&r.some(p=>p[k]==null)
  const legend=temp?(this.future?[this.zone.kind==="floor"?"Est. floor":"Est. probe","Setpoint","Est. air"]:["Probe","Target","Room air"]):compare?["HeatShift","Static"]:[]
  box.innerHTML=`<svg tabindex="0" role="slider" aria-label="${labels[k]}" aria-valuemin="1" aria-valuemax="${r.length}" viewBox="0 0 ${w} ${h+38}">${svg}<path id="cursor" stroke="#f4f4f4" stroke-width="1.5"/></svg>${tracked?`<p><span class="mint">━ Heating</span> · Grey idle · Blank unknown${this.step>900?" · Share per interval":""}</p>`:""}${r.some(coast)?'<p style="color:#bfc9ff;padding-bottom:8px">━ '+(this.future?"Coast · heating off":"Pause recorded in interval")+"</p>":""}${gaps?'<p style="padding-bottom:8px">Shaded intervals have no readings.</p>':""}${legend.length?`<div class="pair" style="padding-bottom:10px;font-size:13px;flex-wrap:wrap">${legend.map((name,j)=>r.some(p=>p[series[j]]!=null)?`<span style="color:${colors[j]}">━ ${name}</span>`:"").join("")}</div>`:""}`
  if(extended)box.insertAdjacentHTML("beforeend",'<p class="notice">Shading marks projections beyond 2 h. Lines show estimated temperatures under the plan. Individual relay cycles can vary.</p>')
  let index
  const chart=box.querySelector("svg")
  const show=i=>{
   index=Math.min(r.length-1,Math.max(0,i))
   const p=r[index]
   box.querySelector("#cursor").setAttribute("d",`M${x(index)} 8V${h}`)
   detail.innerHTML=`<b class="date">${this.when(p.at)} – ${this.when(p.at+this.step,false)}</b>`+
    [...(tracked?[["Heating",num(p.runtime,1," min")],["Tracked",num(p.tracked,0," min")]]:[]),["Cost",num(p.cost,3," €")],["Energy",num(p.energy,3," kWh")],["Price",num(p.price,2," c/kWh")],["Probe",num(p.probe,1,"°")],["Target",p.phase==="Coast"?"Off":num(p.target,1,"°")],...(p.phase?[["Plan",(p.away?"Away · ":"")+html(p.phase)]]:p.pause_minutes?[["Paused",num(p.pause_minutes,0," min")]]:[]),...(p.air!=null?[["Air",num(p.air,1,"°")]]:[]),["Outside limits",num(p.outside,0," min")],...(p.room_min!=null?[["Room limits",num(p.room_min)+"–"+num(p.room_max)+"°C"]]:[]),...(compare?[["Static",num(p.static_cost,3," €")],["HeatShift",num(p.plan_cost,3," €")]]:[])].map(([key,v])=>`<span>${key} <b>${v}</b></span>`).join("")
   chart.setAttribute("aria-valuenow",index+1)
   chart.setAttribute("aria-valuetext",detail.innerText)
  }
  chart.onpointerdown=chart.onpointermove=e=>show(Math.floor((e.clientX-chart.getBoundingClientRect().left-left)/dx))
  chart.onkeydown=e=>{if(["ArrowLeft","ArrowRight"].includes(e.key)){e.preventDefault();show(index+(e.key==="ArrowLeft"?-1:1))}}
  show(this.future?0:r.length-1)
 }
}
if(!customElements.get("heatshift-panel"))customElements.define("heatshift-panel",HeatShiftPanel)
