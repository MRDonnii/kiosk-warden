#!/usr/bin/env python3
"""The home screen (/): the clock, one sentence about the house, the apps, and four small views of
the screen, the standby, the memory and the disk. Only what the machine really says is shown. The user arranges
it (ui_arrange.py); what was arranged is kept by api_home.py and comes with the page, so nothing jumps."""

import json

import api_home
import ui_arrange
from ui_base import esc, icon

# Tile adresses of the parts that are not there on every machine, filled in by render().
APPS_API, BUDGET_API = "/api/apps", "/api/apps/budget"


def _apis():
    """The other parts' addresses that this build answers, so the page does not ask for what is not there."""
    try:
        import api_areas
    except ImportError:
        return {}
    return {name: path for name, path in (("apps", APPS_API), ("budget", BUDGET_API), ("vms", "/api/vms"), ("events", "/api/events/latest"))
            if path in api_areas.GET}


def _tile(href, picture, label, cls="", ident=""):
    return (f'<a class="hm-app{cls}" href="{esc(href)}"{ident}><span class="hm-ic">{picture}</span>'
            f'<span class="hm-name">{label}</span></a>')


def render(ctx):
    pages = ctx.extra.get("pages", [])
    square = ctx.extra.get("square", lambda name: "")
    keys = {page["key"] for page in pages}
    crowded = sum(page["dock"] is not None for page in pages) > 5
    saved = api_home.load()
    cards = saved["layout"]["cards"]

    def picture(name):
        return f'<img src="{square(name)}" alt="" width="66" height="66">'

    def off(card):
        return "" if cards[card] else " hidden"

    tiles = ""
    if crowded:  # what the phone's dock has no room for
        tiles += "".join(_tile(page["path"], picture(page["square"]), page["label"], " hm-phone hm-page", f' data-key="page:{page["key"]}"')
                         for page in pages if page["dock"] is not None and not page["phone"])
    # a page that is not in the dock has its icon here on every screen (home and the overview are always at hand)
    tiles += "".join(_tile(page["path"], picture(page["square"]), page["label"], " hm-page", f' data-key="page:{page["key"]}"')
                     for page in pages if page["dock"] is None and page["key"] not in ("home", "overview"))
    tiles += _tile("/store", f'<span class="hm-plus">{icon("plus")}</span>', "Hent flere")
    apis = "".join(f' data-{name}="{path}"' for name, path in _apis().items())
    disk = "/disks" if "disks" in keys else "/machine"
    broken = "" if saved["broken"] else " hidden"
    return (
        f'<div class="hm" id="hm"{apis}>'
        f'<input type="hidden" id="hmLayout" value="{esc(json.dumps(saved, ensure_ascii=False))}">'
        '<section class="hm-now"><h1 class="sr-only">Kiosk Warden</h1>'
        '<time class="hm-clock" id="hmClock">&nbsp;</time><p class="hm-date" id="hmDate">&nbsp;</p>'
        '<a class="hm-status" id="hmStatus" href="/overview" role="status"><span class="st unk" aria-hidden="true"></span>'
        f'<span>Henter status…</span>{icon("chevron-right")}</a>'
        '<a class="hm-status hm-update" id="hmUpdate" href="/updates" hidden></a>'
        f'<p class="hm-status" id="hmBroken" role="alert"{broken}><span class="st warn" aria-hidden="true"></span>'
        '<span>Den gemte opsætning kunne ikke læses helt. Det, der ikke kunne læses, vises som standard.</span></p></section>'
        '<section class="hm-apps glass" aria-label="Apps">'
        f'<div class="hm-list" id="hmApps"></div>{tiles}<div class="hm-hidden" id="hmHidden" hidden></div></section>'
        '<aside class="hm-widgets" aria-label="Overblik">'
        f'<a class="hm-w glass" href="/control" id="hmScreenBox"{off("screen")}><span class="hm-mini" aria-hidden="true"><img id="hmShot" alt="" hidden></span>'
        '<span><b id="hmScreen">Skærm</b><span id="hmScreenSub">Henter…</span></span></a>'
        f'<a class="hm-w glass" href="/reserve" id="hmReserveBox"{off("reserve")}><span class="hm-pair lamp-dim" id="hmPair" aria-hidden="true"><i></i></span>'
        '<span><b id="hmReserve">Reserve</b><span id="hmReserveSub">Henter…</span></span></a>'
        '<a class="hm-w glass col" href="/machine" id="hmMemory" hidden><b>Hukommelse</b><span class="hm-bar" id="hmMemBar" aria-hidden="true"></span><span id="hmMemText"></span></a>'
        f'<a class="hm-w glass col" href="{disk}" id="hmDisk" hidden><b>Plads</b><span class="hm-bar" id="hmDiskBar" aria-hidden="true"></span><span id="hmDiskText"></span></a>'
        f'<a class="hm-w glass col" href="/machine" id="hmLoad"{off("load")}><b>Processor og temperatur</b><span id="hmLoadText">Henter…</span></a>'
        f'<a class="hm-w glass col" href="/vms" id="hmVms"{off("vms")}><b>Maskiner, der kører</b><span id="hmVmsText">Henter…</span></a>'
        '<a class="hm-w glass col" href="/servers" id="hmServers" hidden><b>Servere</b><span id="hmServersText"></span></a>'
        '<a class="hm-w glass col" href="/store#mine" id="hmCare" hidden><b>Automatisk pleje</b><span id="hmCareText"></span></a>'
        f'<a class="hm-w glass col" href="/overview#haendelser" id="hmEvents"{off("events")}><b>Seneste hændelser</b><span id="hmEventsText">Henter…</span></a>'
        f'<button type="button" class="hm-custom glass" id="hmCustom">{icon("pencil")}<span>Tilpas hjemmeskærmen</span></button>'
        '</aside><p class="sr-only" id="hmLive" aria-live="polite"></p>'
        '<div class="hm-bar-edit" id="hmEdit" hidden><p id="hmHint">Træk ikonerne på plads. Slip et ikon oven på et andet for at lave en mappe. '
        'Tryk på et ikon for flere valg.<span class="sr-only"> Med tastaturet: flyt med piletasterne, og tryk Enter for flere valg.</span></p><div>'
        f'<button type="button" class="btn" id="hmAdd">{icon("plus")}<span>Ny genvej</span></button>'
        f'<button type="button" class="btn" id="hmCards">{icon("layout-dashboard")}<span>Kort</span></button>'
        f'<button type="button" class="btn" id="hmReset">{icon("arrow-back-up")}<span>Gendan standard</span></button>'
        f'<button type="button" class="btn primary" id="hmDone">{icon("check")}<span>Færdig</span></button></div></div>'
        '</div>'
    )


SEARCH = [("/#ordne", "Tilpas hjemmeskærmen", "ikoner mappe genvej skjul kort rækkefølge")]


CSS = r"""
.kw-home{position:fixed;inset:0;z-index:5;overflow:auto;color:var(--scene-ink);overscroll-behavior:contain}
.kw-home:focus,.kw-home:focus-visible{outline:0}
body[data-page="home"] .kw-tools{position:fixed;z-index:25;top:12px;right:16px;color:var(--scene-ink)}
body[data-page="home"] .kw-tools>.iconbtn:hover{background:var(--glass)}
.hm{display:grid;grid-template-columns:minmax(300px,1fr) minmax(0,560px) minmax(270px,1fr);gap:0 36px;align-items:start;padding:66px 48px 130px;max-width:1720px;margin:0 auto}
.hm :focus-visible{outline-color:var(--scene-ink)}
.glass{background:var(--glass);border:1px solid var(--glass-line);-webkit-backdrop-filter:blur(22px) saturate(1.2);backdrop-filter:blur(22px) saturate(1.2)}
.hm-clock{display:block;min-height:101px;font-size:112px;font-weight:500;line-height:.9;letter-spacing:-.04em;margin-left:-6px;white-space:nowrap}
.hm-date{font-size:21px;margin:14px 0 20px}
.hm-date::first-letter{text-transform:uppercase}
.hm-status{display:flex;width:fit-content;max-width:100%;align-items:center;gap:11px;min-height:46px;padding:10px 14px 10px 16px;margin-bottom:10px;border-radius:12px;font-weight:650;color:inherit;text-decoration:none;
 background:var(--glass);border:1px solid var(--glass-line);-webkit-backdrop-filter:blur(18px);backdrop-filter:blur(18px)}
.hm-status .st{width:12px;height:12px}
.hm-status .st.ok{background:var(--glass-ok)}
.hm-status .st.warn{background:var(--glass-warn)}
.hm-status .st.bad{background:var(--glass-bad)}
.hm-status .st.unk{border-color:var(--scene-ink)}
.hm-status .st.act{background:var(--scene-ink)}
.hm-status svg.i{width:16px;height:16px;opacity:.7;margin-left:2px}
.hm-status.alarm{background:var(--alarm);border-color:var(--alarm);color:var(--on-alarm)}
.hm-status.alarm .st{background:var(--on-alarm)}
.hm-status.alarm:focus-visible{outline-color:var(--scene-ink)}
.hm-apps{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px 4px;align-content:start;border-radius:26px;padding:22px 14px 16px}
.hm-list{display:contents}
.hm-app{display:grid;justify-items:center;align-content:start;gap:9px;padding:9px 3px;border-radius:16px;font-weight:650;font-size:14px;text-align:center;min-width:0;color:inherit;text-decoration:none}
.hm-ic{position:relative;display:block;width:66px;height:66px;transition:transform .18s cubic-bezier(.2,.8,.3,1.3)}
.hm-app:hover .hm-ic{transform:translateY(-4px)}
.hm-ic>img{display:block;width:66px;height:66px;border-radius:17px}
.hm-ic>img.pic{padding:10px;background:#fff;object-fit:contain;box-shadow:0 1px 2px rgba(0,0,0,.2)}
.hm-letter{display:grid;place-items:center;width:66px;height:66px;border-radius:17px;font-size:29px;font-weight:700;color:var(--tile-ink);box-shadow:0 1px 2px rgba(0,0,0,.2)}
.hm-letter.c0{background:var(--tile0)}.hm-letter.c1{background:var(--tile1)}.hm-letter.c2{background:var(--tile2)}
.hm-letter.c3{background:var(--tile3)}.hm-letter.c4{background:var(--tile4)}.hm-letter.c5{background:var(--tile5)}
.hm-plus{display:grid;place-items:center;width:66px;height:66px;border-radius:17px;border:2px dashed var(--scene-ink);opacity:.6}
.hm-plus svg.i{width:28px;height:28px}
.hm-name{max-width:100%;overflow:hidden;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;line-clamp:3;line-height:1.25;overflow-wrap:anywhere;text-wrap:balance}
.hm-name small{display:block;font-weight:500;font-size:12px}
.hm-app.off .hm-ic>img,.hm-app.off .hm-letter{filter:grayscale(1);opacity:.55}
.hm-mark{position:absolute;top:-5px;right:-5px;display:grid;place-items:center;width:22px;height:22px;border-radius:50%;background:var(--panel);box-shadow:0 1px 4px rgba(0,0,0,.35)}
.hm-phone{display:none}
/* an app being installed or changed: how far it is, on its own icon */
.hm-ring{position:absolute;inset:0;display:grid;place-items:center;border-radius:17px;background:color-mix(in srgb,var(--screen-glass) 62%,transparent)}
.hm-ring i{width:42px;height:42px;border-radius:50%;background:conic-gradient(var(--tile-ink) calc(var(--p)*1%),color-mix(in srgb,var(--tile-ink) 28%,transparent) 0);
 -webkit-mask:radial-gradient(farthest-side,transparent calc(100% - 6px),#000 calc(100% - 5px));mask:radial-gradient(farthest-side,transparent calc(100% - 6px),#000 calc(100% - 5px))}
.hm-ring.spin i{animation:kw-spin 1.1s linear infinite}
/* the small menu on an app: right click, long press or the menu key */
.hm-menu{position:fixed;z-index:60;min-width:210px;max-width:calc(100vw - 16px);max-height:calc(100dvh - 16px);overflow:auto;background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:14px;padding:6px;box-shadow:0 18px 44px rgba(0,8,18,.4);display:flex;flex-direction:column}
.hm-menu b{padding:7px 10px 5px;font-size:13.5px;overflow-wrap:anywhere}
.hm-menu a,.hm-menu button{display:flex;align-items:center;gap:10px;min-height:44px;padding:0 10px;border:0;border-radius:9px;background:transparent;color:var(--ink);text-decoration:none;text-align:left;font-weight:500}
.hm-menu a:hover,.hm-menu button:hover,.hm-menu a:focus-visible,.hm-menu button:focus-visible{background:var(--sunk);outline:0}
.hm-menu a:focus-visible,.hm-menu button:focus-visible{box-shadow:inset 0 0 0 2px var(--accent)}
.hm-menu p{padding:4px 10px 8px;font-size:12.5px;color:var(--ink2);max-width:240px}
.hm-widgets{display:grid;gap:12px;justify-self:end;width:100%;max-width:330px}
.hm-w[hidden],#hm [hidden],.hm-status[hidden],.hm-custom[hidden],.hm-bar-edit[hidden],.hm-hidden[hidden]{display:none}
.hm-w{display:flex;gap:14px;align-items:center;min-height:78px;border-radius:18px;padding:14px 16px;font-size:13.5px;color:inherit;text-decoration:none;min-width:0}
.hm-w>span{min-width:0;overflow-wrap:anywhere}
.hm-w b{display:block;font-size:15px}
.hm-w span>span{display:block}
.hm-w.col{flex-direction:column;align-items:stretch;gap:8px}
.hm-mini{flex:none;width:76px;height:48px;border-radius:7px;background:var(--screen-glass);border:3px solid #2a3740;overflow:hidden}
.hm-mini img{display:block;width:100%;height:100%;object-fit:cover}
/* the reserve: two sheets, one behind the other; the front one takes the colour of its state */
.hm-pair{flex:none;position:relative;width:76px;height:48px;border-radius:7px;background:linear-gradient(160deg,#061a1a,#0f3a37);overflow:hidden}
.hm-pair::before,.hm-pair i{content:"";position:absolute;width:34px;height:28px;clip-path:polygon(0 14%,100% 0,100% 86%,0 100%)}
.hm-pair::before{left:30px;top:6px;background:linear-gradient(127deg,#5fb5a2 56%,#3f9484 56.5%)}
.hm-pair i{left:14px;top:14px;background:linear-gradient(127deg,var(--lamp) 56%,color-mix(in srgb,var(--lamp) 76%,#7a3d10) 56.5%)}
.hm-bar{display:flex;gap:2px;height:12px;border-radius:6px;overflow:hidden;background:rgba(127,145,160,.28)}
.hm-bar i{flex-basis:0;min-width:3px}
.hm-bar .sys{background:#8298a5}.hm-bar .app{background:#2f8fce}.hm-bar .vm{background:#8b6bd8}
.hm-bar .res{background:repeating-linear-gradient(135deg,#e0412f 0 5px,#f7f3ea 5px 10px)}
.hm-bar .used{background:#2f8fce}.hm-bar .used.low{background:#e0412f}
.hm-bar .free{background:transparent}

@media (max-width:1180px){
 .hm{grid-template-columns:minmax(260px,1fr) minmax(0,460px) minmax(220px,290px);gap:0 20px;padding:62px 24px 122px}
 .hm-clock{font-size:88px;min-height:80px}
 .hm-status{font-size:14px}
 .hm-w{gap:10px;padding:12px}
 .hm-mini,.hm-pair{width:60px;height:40px}
 .hm-pair::before,.hm-pair i{width:28px;height:23px}
 .hm-pair::before{left:23px;top:5px}.hm-pair i{left:10px;top:12px}
}
@media (max-width:959px){
 .hm{grid-template-columns:minmax(0,1fr) minmax(0,330px);padding:58px 24px 122px}
 .hm-apps{grid-column:1/-1;order:3;margin-top:24px;grid-template-columns:repeat(auto-fill,minmax(112px,1fr))}
}
@media (min-width:700px) and (max-width:959px) and (max-aspect-ratio:1/1){.hm-apps{margin-top:max(24px,calc(52lvh - 400px))}}
@media (max-width:760px){
 body[data-page="home"] .kw-tools{position:absolute;top:calc(6px + env(safe-area-inset-top));right:8px}
 .hm{display:block;padding:calc(48px + env(safe-area-inset-top)) max(14px,env(safe-area-inset-right)) calc(112px + env(safe-area-inset-bottom)) max(14px,env(safe-area-inset-left))}
 .hm-clock{font-size:84px;min-height:76px}
 .hm-date{font-size:18px;margin:10px 0 16px}
 .hm-apps{margin:max(20px,calc(58lvh - 330px)) 0 12px;grid-template-columns:repeat(4,minmax(0,1fr));padding:14px 4px 10px;gap:6px 0;border-radius:22px}
 .hm-app{font-size:12.5px;gap:7px;padding:8px 2px}
 .hm-ic,.hm-ic>img,.hm-letter,.hm-plus{width:58px;height:58px}
 .hm-ic>img,.hm-letter,.hm-plus{border-radius:15px}
 .hm-letter{font-size:25px}
 .hm-phone{display:grid}
 .hm-widgets{max-width:none}
}
@media (min-width:761px) and (max-height:640px){.hm{padding-top:28px}.hm-clock{font-size:80px;min-height:72px}.hm-date{margin:8px 0 12px}}
"""

JS = r"""
var $=function(id){return document.getElementById(id)};
var box=$('hm');
if(!box)return;
var list=KW.status.list,apps=null,budget=null;

/* ---------- the clock ---------- */
function clock(){
  var d=new Date();
  $('hmClock').textContent=d.toLocaleTimeString(KW.locale,{hour:'2-digit',minute:'2-digit'});
  $('hmDate').textContent=d.toLocaleDateString(KW.locale,{weekday:'long',day:'numeric',month:'long'});
}
clock();setInterval(clock,2000);

/* ---------- the sentence: always the way to the overview, which has the button for what is wrong ---------- */
function status(state){
  var s=state.sentence,a=$('hmStatus');
  a.classList.toggle('alarm',state.lamp==='red');
  KW.region(a,[state.kind,s[1],state.lamp],function(){return [KW.shape(state.kind),el('span',null,s[1]),KW.icon('chevron-right')]});
  a.title=s[2]||'';
}

/* ---------- the apps ---------- */
function hue(name){var n=0;for(var i=0;i<name.length;i++)n=(n*31+name.charCodeAt(i))>>>0;return n%6}
function letter(name){return el('span',{class:'hm-letter c'+hue(name),'aria-hidden':'true'},name.charAt(0).toUpperCase())}
/* An app's page: a port, an address or {port,path,scheme}; only http(s), and a port means this machine. */
function address(web,https,path){
  if(web&&typeof web==='object'){https=web.https||web.scheme==='https';path=web.path;web=web.port||web.url}
  if(typeof web==='string'&&/^https?:\/\/[^\s]+$/i.test(web))return web;
  if(typeof web==='string'&&/^\/(?!\/)[^\s]*$/.test(web))return web;
  var port=parseInt(web,10);
  if(!(port>0&&port<65536))return null;
  path=String(path||'/');if(!/^\/[^\s]*$/.test(path))path='/';
  return (https?'https:':location.protocol)+'//'+location.hostname+':'+port+path;
}
/* The one list from /api/apps; until it answers, the same from what /api/server already says. */
function appList(sv){
  var out=[];
  if(apps){
    out=apps.map(function(a){
      return {id:String(a.id||''),kind:a.kind,name:String(a.name||a.id),icon:a.icon,web:address(a.web),running:a.state==='running'||a.state==='active'||a.state==='partial',
        unknown:a.state==='unknown',stopped:!!a.state&&['running','active','partial','restarting','updating','unknown'].indexOf(a.state)<0,update:!!a.update,locked:!!a.locked};
    });
  }else if(sv&&sv.ok){
    var docker=!(sv.docker&&sv.docker.installed===false);
    out=(docker?list(sv.apps):[]).map(function(a){
      return {id:String(a.id||''),kind:'app',name:String(a.name||a.id),icon:a.icon,web:a.state==='running'?address(a.web_port,a.web_https,a.web_path):null,running:a.state==='running',unknown:a.state==='unknown',stopped:a.state!=='running'&&a.state!=='unknown'};
    });
  }
  if(sv&&sv.ok){
    var seen={};out.forEach(function(a){seen[a.id]=1});
    list(sv.services).concat(list(sv.user_services)).forEach(function(s){
      if(s.web_port&&s.active==='active'&&!seen[String(s.unit)])out.push({id:String(s.unit),kind:'service',name:String(s.name||s.unit),icon:s.icon,web:address(s.web_port,s.web_https,s.web_path),running:true});
    });
  }
  return out;
}

/* ---------- apps being installed or changed ---------- */
var WORK={'install':1,'stack-install':1,'update':1,'stack-update':1,'edit':1,'stack-edit':1,'restore':1,'stack-restore':1};
var FAR={'Venter':4,'Kontrollerer':10,'Henter programmet':45,'Opretter appen':70,'Gør appen klar':75,'Starter appen':80,
  'Starter appen og holder øje i 15 sekunder':88,'Holder øje med, at appen bliver ved med at køre':90};
function working(sv){
  var out={};
  list(sv&&sv.ok&&sv.jobs).forEach(function(j){if(WORK[j.what]&&(j.state==='running'||j.state==='queued')&&!out[j.app])out[j.app]=j});
  return out;
}
function pretty(id){return String(id).replace(/-/g,' ').replace(/^./,function(c){return c.toUpperCase()})}
function withJobs(items,sv){
  var busy=working(sv);
  items.forEach(function(a){
    var j=busy[a.id];
    if(!j||a.kind==='service'||a.kind==='other')return;
    a.job={install:/install/.test(j.what),percent:FAR[j.step]||null,step:String(j.step||'')};
    delete busy[a.id];
  });
  Object.keys(busy).forEach(function(id){
    var j=busy[id];
    if(/install/.test(j.what))items.push({id:id,kind:'pending',name:pretty(id),job:{install:true,percent:FAR[j.step]||null,step:String(j.step||'')}});
  });
  return items;
}

/* ---------- one tile ---------- */
function picture(a){
  var pic=letter(a.name);
  if(typeof a.icon==='string'&&/^(\/(?!\/)[^\s\\]*|data:image\/(png|webp|svg\+xml);base64,[A-Za-z0-9+\/=]+)$/.test(a.icon)){
    pic=el('img',{class:'pic',src:a.icon,alt:'',width:66,height:66});
    pic.addEventListener('error',function(){pic.replaceWith(letter(a.name))});
  }
  return pic;
}
/*ARRANGE*/
/* ---------- the small views ---------- */
var shotAt=0,shotBusy=false;
function shot(state){
  var img=$('hmShot');
  if(state!=='on'){img.hidden=true;shotAt=0;return}
  if(!L.cards.screen||shotBusy||document.hidden||Date.now()-shotAt<30000)return;
  shotBusy=true;shotAt=Date.now();
  fetch('/api/screen.jpg',{cache:'no-store',credentials:'same-origin'}).then(function(r){
    if(!r.ok||r.redirected||(r.headers.get('Content-Type')||'').indexOf('image/')!==0)throw new Error();
    return r.blob().then(function(blob){
      var reader=new FileReader();
      reader.onload=function(){img.src=reader.result;img.hidden=false};
      reader.readAsDataURL(blob);
    });
  }).catch(function(){img.hidden=true}).then(function(){shotBusy=false});
}
function screen(f){
  var fault=f.screenFault,state=f.screen;
  $('hmScreen').textContent=fault?t('Skærmen har en fejl'):state==='on'?t('Skærmen er tændt'):state==='off'?t('Skærmen er slukket'):t('Skærmen: ukendt tilstand');
  $('hmScreenSub').textContent=f.profile?t('Viser {0}',f.profile):fault?t('Find fejlen'):'';
  shot(state);
}
function reserve(state){
  var f=state.facts,res=state.reserve,sv=f.sv,title,sub='',colour='dim';
  if(res){
    var items=list(res.items),oldest=null,missing=0,main=res.main&&res.main.state!=='unset'?res.main:null;
    items.forEach(function(i){var at=i.copy&&i.copy.ok_at;if(i.kind!==undefined&&i.copy){if(!at)missing++;else if(oldest==null||at<oldest)oldest=at}});
    sub=missing?t('Kopi mangler'):oldest!=null?t('Ældste kopi {0}',KW.ago(oldest)):'';
    var run=res.run,busy=!!(run&&run.state==='running'),running=items.filter(function(i){return i.running}).length;
    var unread=!running&&items.some(function(i){return i.state==='unknown'});
    var dropped=!!(res.active&&res.active.restarted)&&items.length>0&&items.every(function(i){return i.running===false})&&!(main&&main.state==='up')&&!(run&&run.what==='giveback');
    var down=!!(main&&main.state==='down');
    if(state.danger){title=t('Stop reserven nu');colour='red'}
    else if(busy){title=t(KW.status.VERB[run.what]||'Reserven arbejder');colour='amber'}
    else if(KW.returning(res)){title=t('Hovedserveren er på vej tilbage');colour='amber'}
    else if(unread){title=t('Reserven: ukendt')}
    else if(dropped){title=t('Stoppet af en genstart');colour='red'}
    else if(res.hold){title=running?t('Holdt i gang her'):t('Holdt, men intet kører');colour=running?'amber':'red'}
    else if(running){title=t('Reserven kører');colour='amber'}
    else if(down){title=t('Hovedserveren svarer ikke')}
    else if(main&&main.dead_since){title=t('Hovedserverens tjenester er døde');colour='amber'}
    else if(res.ready===false){title=t('Reserven er ikke klar');colour='amber'}
    else if(res.ready===true&&main&&main.state==='up'){title=t('Reserven er klar');colour='warm'}
    else title=t('Reserven: ukendt');
    if(down)colour='red';
    if(!f.res){sub=t('Svarer ikke lige nu');if(colour!=='red')colour='dim'}
  }else if(sv&&(f.ok||sv.setup)){title=t('Reserven er ikke sat op');sub=t('Valgfrit')}
  else{title=t('Reserven: ukendt');sub=sv&&sv.updating?t('Serverdelen opdaterer sig selv'):t('Svarer ikke lige nu')}
  $('hmReserve').textContent=title;
  $('hmReserveSub').textContent=sub;
  $('hmPair').className='hm-pair lamp-'+colour;
}
function bar(node,parts){
  KW.region(node,parts,function(){return parts.filter(function(p){return p[1]>0}).map(function(p){return el('i',{class:p[0],style:'flex-grow:'+p[1]})})});
}
function memory(){
  var b=budget,num=function(k){return b&&typeof b[k]==='number'&&isFinite(b[k])&&b[k]>=0?b[k]:null};
  var total=num('total_mb'),free=num('free_mb');
  $('hmMemory').hidden=!L.cards.memory||!total||free==null;
  if($('hmMemory').hidden)return;
  var sys=num('system_mb')||0,app=num('apps_mb')||0,vm=num('vms_mb')||0,reserved=num('reserve_mb')||0;
  var used=sys+app+vm;
  bar($('hmMemBar'),[['sys',sys],['app',app],['vm',vm],['res',reserved],['free',free]]);
  var gb=function(mb){return KW.num(mb/1024,mb<10240?1:0)+' GB'};
  $('hmMemText').textContent=reserved?t('{0} brugt nu · {1} sat af til reserven · {2} fri',gb(used),gb(reserved),gb(free)):t('{0} brugt nu · {1} fri af {2}',gb(used),gb(free),gb(total));
  $('hmMemory').title=reserved?t('Reserven bruger først hukommelse, når den starter. Pladsen holdes blot fri til den.'):'';
}
function disk(f){
  var d=f.ok&&f.sv.disk,stats=f.ov.stats||{};
  var total=d&&d.total||stats.disk_total,free=d&&d.total?d.free:stats.disk_free;
  $('hmDisk').hidden=!L.cards.disk||!(total>0&&free>=0);
  if($('hmDisk').hidden)return;
  var low=d&&d.min_free?free<d.min_free:free<total*.05;
  bar($('hmDiskBar'),[['used'+(low?' low':''),total-free],['free',free]]);
  $('hmDiskText').textContent=t('{0} ledig af {1}',KW.size(free),KW.size(total));
}

/* ---------- the cards that are off until they are chosen ---------- */
var vms=null,vmsAsked=false,lastState=null;
function lines(id,rows){
  var node=$(id);
  KW.region(node,rows,function(){return rows.map(function(r){return el('span',{style:'display:block'},r)})});
}
function load(f){
  var s=f&&f.ok&&f.ov.stats;
  if(!s){lines('hmLoadText',[t('Ukendt')]);return}
  var v=function(x,unit){return typeof x==='number'&&isFinite(x)?KW.num(x,0)+unit:t('ukendt')};
  lines('hmLoadText',[t('Processor: {0}',v(s.cpu,' %')),t('Hukommelse: {0}',v(s.ram,' %')),t('Temperatur: {0}',v(s.temp,' °C'))]);
}
function machines(){
  if(!vmsAsked){lines('hmVmsText',[t('Henter…')]);return}
  if(!vms){lines('hmVmsText',[t('Ukendt')]);return}
  var on=vms.filter(function(m){return m.state==='running'}),unknown=vms.filter(function(m){return !m.state||m.state==='unknown'}).length;
  var rows=on.slice(0,4).map(function(m){return String(m.name||m.id)});
  if(on.length>4)rows.push(t('og {0} mere',on.length-4));
  if(unknown)rows.push(t('{0} med ukendt tilstand',unknown));
  if(!rows.length)rows=[vms.length?t('Ingen maskiner kører'):t('Der er ingen maskiner endnu')];
  lines('hmVmsText',rows);
}
/* what the page Servere and the automatic care say, once they are turned on */
function away(f){
  var s=f&&f.ov.servers,on=!!(L.cards.servers&&s&&s.watching&&s.total);
  $('hmServers').hidden=!on;
  if(!on)return;
  var down=list(s.down),rows=down.slice(0,3).map(function(n){return t('{0} svarer ikke',n)});
  if(down.length>3)rows.push(t('og {0} mere',down.length-3));
  if(s.trouble)rows.push(t('{0} svarer kun på noget',s.trouble));
  rows.push(s.up===s.total?t('Alle {0} svarer',s.total):t('{0} af {1} svarer',s.up,s.total));
  if(s.unknown)rows.push(t('{0} ved vi ikke noget om',s.unknown));
  lines('hmServersText',rows);
}
function cared(f){
  var c=f&&f.ov.care,on=!!(L.cards.care&&c&&c.enabled);
  $('hmCare').hidden=!on;
  if(!on)return;
  var rows=list(c.wrong).slice(0,3).map(function(n){return t('Noget lykkedes ikke for {0}',n)});
  if(c.backups&&!rows.length)rows.push(c.none_yet?t('Den første backup er ikke taget endnu'):t('Ældste backup {0}',KW.ago(c.oldest)));
  if(c.late)rows.push(t('En nat mangler og tages, så snart der er ro'));
  if(list(c.new).length)rows.push(t('Ny udgave klar: {0}',c.new.join(', ')));
  if(!rows.length)rows.push(c.unsure?t('Det vides ikke, om der er nye udgaver'):t('Ingen nye udgaver'));
  lines('hmCareText',rows);
}
var news=null,newsAt=0,newsBusy=false;
function latest(){
  if(box.dataset.events&&!newsBusy&&!document.hidden&&Date.now()-newsAt>60000){
    newsBusy=true;
    KW.get(box.dataset.events).then(function(d){news=d&&d.ok&&Array.isArray(d.events)?d:null},function(){news=null}).then(function(){newsBusy=false;newsAt=Date.now();latest()});
  }
  if(!newsAt)return;
  if(!news){lines('hmEventsText',[t('Ukendt')]);return}
  var rows=news.events.slice(0,3).map(function(e){return KW.clock(e.t)+'  '+(KW.lang==='en'?e.en:e.da)});
  if(!rows.length)rows=[t('Der er ikke registreret noget endnu.')];
  if(news.missing)rows.push(t('Ikke alt kunne læses.'));
  lines('hmEventsText',rows);
}
function cards(){
  $('hmScreenBox').hidden=!L.cards.screen;
  $('hmReserveBox').hidden=!L.cards.reserve;
  $('hmLoad').hidden=!L.cards.load;
  $('hmVms').hidden=!L.cards.vms||!box.dataset.vms;
  $('hmEvents').hidden=!L.cards.events;
  var f=lastState&&lastState.facts;
  if(f){screen(f);disk(f);away(f);cared(f);if(L.cards.load)load(f)}
  if(L.cards.events)latest();
  memory();
  if(L.cards.vms){machines();if(!vmsAsked)extras()}
}

/* ---------- the parts that are not on every machine ---------- */
var extraTimer=0;
function extras(){
  clearTimeout(extraTimer);
  if(document.hidden)return;
  var jobs=[];
  if(box.dataset.apps)jobs.push(KW.get(box.dataset.apps).then(function(d){apps=d&&d.ok&&Array.isArray(d.apps)?d.apps:null},function(){apps=null}));
  if(box.dataset.budget)jobs.push(KW.get(box.dataset.budget).then(function(d){budget=d&&d.ok!==false?d:null},function(){budget=null}));
  if(box.dataset.vms&&L.cards.vms)jobs.push(KW.get(box.dataset.vms).then(function(d){vms=d&&d.ok&&Array.isArray(d.machines)?d.machines:null;vmsAsked=true;machines()},function(){vms=null;vmsAsked=true;machines()}));
  if(!jobs.length)return;
  Promise.all(jobs).then(function(){tiles(KW.store.data.server);memory();extraTimer=setTimeout(extras,15000)});
}
document.addEventListener('visibilitychange',extras);
draw();cards();hash();
extras();

var was='';
KW.store.on(function(d){
  if(!d.at)return;
  /* a job began or ended: the list has changed */
  var now=Object.keys(working(d.server)).sort().join(' ');
  if(now!==was){was=now;extras()}
  var state=KW.status.lamp(d),f=state.facts;
  lastState=state;
  status(state);
  tiles(d.server);
  screen(f);reserve(state);disk(f);
  if(L.cards.load)load(f);
  away(f);cared(f);
  if(L.cards.events)latest();
  var update=f.ov.update,u=$('hmUpdate');
  u.hidden=!update;
  if(update)KW.region(u,update,function(){return [KW.shape('act'),el('span',null,t('Kiosk Warden {0} er klar',update)),KW.icon('chevron-right')]});
});
"""

EN = {
    "Installeres": "Installing", "Arbejder": "Working", "Handlinger for {0}": "Actions for {0}", "Åbn": "Open",
    "Se, hvor langt den er": "See how far it is", "Se reserven": "See the standby",
    "Styres af en anden tjeneste og kan ikke styres her.": "Managed by another service and cannot be controlled here.",
    "Genstart": "Restart", "Stop": "Stop", "Start": "Start", "Log": "Log", "Log for {0}": "Log for {0}", "Indstillinger": "Settings",
    "Genstart {0}?": "Restart {0}?", "Stop {0}?": "Stop {0}?",
    "Det, der bruger tjenesten, er væk et øjeblik.": "Whatever uses the service is gone for a moment.",
    "Det, der bruger tjenesten, holder op med at virke, indtil du starter den igen.": "Whatever uses the service stops working until you start it again.",
    "Starter {0}…": "Starting {0}…", "Stopper {0}…": "Stopping {0}…", "Genstarter {0}…": "Restarting {0}…",
    "{0} er startet.": "{0} has been started.", "{0} er stoppet.": "{0} has stopped.", "{0} er genstartet.": "{0} has restarted.",
    "Hent flere": "Get more", "Plads": "Space", "Hukommelse": "Memory", "Henter status…": "Fetching status…",
    "Henter…": "Loading…", "Stoppet": "Stopped", "Ny opdatering": "New update",
    "Skærmen har en fejl": "The screen has a fault", "Skærmen er tændt": "The screen is on", "Skærmen er slukket": "The screen is off",
    "Skærmen: ukendt tilstand": "The screen: unknown state", "Viser {0}": "Showing {0}", "Find fejlen": "Find the fault",
    "Kopi mangler": "A copy is missing", "Ældste kopi {0}": "Oldest copy {0}", "Reserven kører": "The standby is running",
    "Reserven er klar": "The standby is ready", "Reserven: ukendt": "Standby: unknown", "Reserven er ikke sat op": "The standby is not set up",
    "Valgfrit": "Optional",
    "{0} ledig af {1}": "{0} free of {1}",
    "{0} brugt nu · {1} sat af til reserven · {2} fri": "{0} used now · {1} set aside for the standby · {2} free",
    "{0} brugt nu · {1} fri af {2}": "{0} used now · {1} free of {2}",
    "Reserven bruger først hukommelse, når den starter. Pladsen holdes blot fri til den.": "The standby only uses memory when it starts. This space is simply kept free for it.",
    "Kiosk Warden {0} er klar": "Kiosk Warden {0} is ready", "Ukendt tilstand": "Unknown state",
    "Hovedserveren er på vej tilbage": "The main server is coming back", "Stoppet af en genstart": "Stopped by a restart",
    "Holdt i gang her": "Kept running here", "Holdt, men intet kører": "Held, but nothing is running",
    "Hovedserverens tjenester er døde": "The main server's services are dead",
}

CSS += ui_arrange.CSS
JS = JS.replace("/*ARRANGE*/", ui_arrange.JS)
EN.update(ui_arrange.EN)
EN.update({
    "Ukendt": "Unknown", "ukendt": "unknown", "Processor: {0}": "Processor: {0}", "Hukommelse: {0}": "Memory: {0}", "Temperatur: {0}": "Temperature: {0}",
    "og {0} mere": "and {0} more", "{0} med ukendt tilstand": "{0} in an unknown state", "Ingen maskiner kører": "No machines are running",
    "Der er ingen maskiner endnu": "There are no machines yet", "Seneste hændelser": "Latest events",
    "{0} svarer ikke": "{0} does not answer", "{0} svarer kun på noget": "{0} only partly", "Alle {0} svarer": "All {0} answer",
    "{0} af {1} svarer": "{0} of {1} answer", "{0} ved vi ikke noget om": "{0} we know nothing about",
    "Noget lykkedes ikke for {0}": "Something did not succeed for {0}", "Den første backup er ikke taget endnu": "The first backup has not been made yet",
    "Ældste backup {0}": "Oldest backup {0}", "En nat mangler og tages, så snart der er ro": "A night is missing and is made up when it is quiet",
    "Ny udgave klar: {0}": "New version ready: {0}", "Ingen nye udgaver": "No new versions", "Det vides ikke, om der er nye udgaver": "It is not known whether there are new versions", "Ikke alt kunne læses.": "Not everything could be read.",
    "Der er ikke registreret noget endnu.": "Nothing has been recorded yet.", "Servere": "Servers", "Automatisk pleje": "Automatic care",
    "Vises, når der bliver holdt øje på siden Servere.": "Shown when watching is on on the Servers page.",
    "Vises, når mindst én app passes automatisk.": "Shown when at least one app is cared for automatically.",
    "Skærm": "Screen", "Reserve": "Standby",
})
