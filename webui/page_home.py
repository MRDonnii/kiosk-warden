#!/usr/bin/env python3
"""The home screen (/): the clock, one sentence about the house, the apps, and four small views of
the screen, the standby, the memory and the disk. Only what the machine really says is shown."""

from ui_base import esc, icon

# Tile adresses of the parts that are not there on every machine, filled in by render().
APPS_API, BUDGET_API = "/api/apps", "/api/budget"


def _apis():
    """The other parts' addresses that this build answers, so the page does not ask for what is not there."""
    try:
        import api_areas
    except ImportError:
        return {}
    return {name: path for name, path in (("apps", APPS_API), ("budget", BUDGET_API)) if path in api_areas.GET}


def _tile(href, picture, label, cls="", ident=""):
    return (f'<a class="hm-app{cls}" href="{esc(href)}"{ident}><span class="hm-ic">{picture}</span>'
            f'<span class="hm-name">{label}</span></a>')


def render(ctx):
    pages = ctx.extra.get("pages", [])
    square = ctx.extra.get("square", lambda name: "")
    keys = {page["key"] for page in pages}
    crowded = sum(page["dock"] is not None for page in pages) > 5

    def picture(name):
        return f'<img src="{square(name)}" alt="" width="66" height="66">'

    tiles = ""
    if crowded:  # what the phone's dock has no room for
        tiles += "".join(_tile(page["path"], picture(page["square"]), page["label"], " hm-phone")
                         for page in pages if page["dock"] is not None and not page["phone"])
    if "store" not in keys:
        tiles += _tile("/apps", picture("apps"), "Alle apps")
    more = "/store" if "store" in keys else "/apps#butik"
    tiles += _tile(more, f'<span class="hm-plus">{icon("plus")}</span>', "Hent flere")
    apis = "".join(f' data-{name}="{path}"' for name, path in _apis().items())
    disk = "/disks" if "disks" in keys else "/machine"
    return (
        f'<div class="hm" id="hm"{apis}>'
        '<section class="hm-now"><h1 class="sr-only">Kiosk Warden</h1>'
        '<time class="hm-clock" id="hmClock">&nbsp;</time><p class="hm-date" id="hmDate">&nbsp;</p>'
        '<a class="hm-status" id="hmStatus" href="/overview" role="status"><span class="st unk" aria-hidden="true"></span>'
        f'<span>Henter status…</span>{icon("chevron-right")}</a>'
        '<a class="hm-status hm-update" id="hmUpdate" href="/updates" hidden></a></section>'
        f'<section class="hm-apps glass" aria-label="Apps"><div class="hm-list" id="hmApps"></div>{tiles}</section>'
        '<aside class="hm-widgets" aria-label="Overblik">'
        '<a class="hm-w glass" href="/control"><span class="hm-mini" aria-hidden="true"><img id="hmShot" alt="" hidden></span>'
        '<span><b id="hmScreen">Skærm</b><span id="hmScreenSub">Henter…</span></span></a>'
        '<a class="hm-w glass" href="/reserve" id="hmReserveBox"><span class="hm-mast lamp-dim" id="hmMast" aria-hidden="true"><i></i></span>'
        '<span><b id="hmReserve">Reserve</b><span id="hmReserveSub">Henter…</span></span></a>'
        '<a class="hm-w glass col" href="/machine" id="hmMemory" hidden><b>Hukommelse</b><span class="hm-bar" id="hmMemBar" aria-hidden="true"></span><span id="hmMemText"></span></a>'
        f'<a class="hm-w glass col" href="{disk}" id="hmDisk" hidden><b>Plads</b><span class="hm-bar" id="hmDiskBar" aria-hidden="true"></span><span id="hmDiskText"></span></a>'
        '</aside></div>'
    )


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
.hm-name{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hm-name small{display:block;font-weight:500;font-size:12px}
.hm-app.off .hm-ic>img,.hm-app.off .hm-letter{filter:grayscale(1);opacity:.55}
.hm-mark{position:absolute;top:-5px;right:-5px;display:grid;place-items:center;width:22px;height:22px;border-radius:50%;background:var(--panel);box-shadow:0 1px 4px rgba(0,0,0,.35)}
.hm-phone{display:none}
.hm-widgets{display:grid;gap:12px;justify-self:end;width:100%;max-width:330px}
.hm-w{display:flex;gap:14px;align-items:center;min-height:78px;border-radius:18px;padding:14px 16px;font-size:13.5px;color:inherit;text-decoration:none;min-width:0}
.hm-w>span{min-width:0;overflow-wrap:anywhere}
.hm-w b{display:block;font-size:15px}
.hm-w span>span{display:block}
.hm-w.col{flex-direction:column;align-items:stretch;gap:8px}
.hm-mini{flex:none;width:76px;height:48px;border-radius:7px;background:var(--screen-glass);border:3px solid #2a3740;overflow:hidden}
.hm-mini img{display:block;width:100%;height:100%;object-fit:cover}
.hm-mast{flex:none;position:relative;width:76px;height:48px;border-radius:7px;background:#0e2c42;overflow:hidden}
.hm-mast::before{content:"";position:absolute;left:32px;bottom:0;width:12px;height:32px;background:repeating-linear-gradient(#fff 0 7px,#e0412f 7px 14px);clip-path:polygon(18% 0,82% 0,100% 100%,0 100%)}
.hm-mast::after{content:"";position:absolute;left:38px;top:8px;width:60px;height:16px;background:linear-gradient(90deg,var(--lamp),transparent);clip-path:polygon(0 50%,100% 0,100% 100%)}
.hm-mast i{position:absolute;left:33px;top:10px;width:10px;height:9px;border-radius:2px;background:var(--lamp)}
.hm-mast.lamp-dim::after{display:none}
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
 .hm-mini,.hm-mast{width:60px;height:40px}
 .hm-mast::before{left:24px;height:26px}.hm-mast::after{left:30px;top:6px}.hm-mast i{left:25px;top:8px}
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

/* ---------- the sentence ---------- */
function status(state){
  var s=state.sentence,a=$('hmStatus');
  var href=s[3].length?s[3][0].getAttribute('href'):'/overview';
  a.setAttribute('href',href);
  a.classList.toggle('alarm',state.lamp==='red');
  KW.region(a,[state.kind,s[1],state.lamp],function(){return [KW.shape(state.kind),el('span',null,s[1]),KW.icon('chevron-right')]});
  a.title=s[2]||'';
}

/* ---------- the apps ---------- */
function hue(name){var n=0;for(var i=0;i<name.length;i++)n=(n*31+name.charCodeAt(i))>>>0;return n%6}
function letter(name){return el('span',{class:'hm-letter c'+hue(name),'aria-hidden':'true'},name.charAt(0).toUpperCase())}
/* An app's page: a port, an address or {port,path,https}; only http(s), and a port means this machine. */
function address(web,https,path){
  if(web&&typeof web==='object'){https=web.https;path=web.path;web=web.port||web.url}
  if(typeof web==='string'&&/^https?:\/\/[^\s]+$/i.test(web))return web;
  if(typeof web==='string'&&/^\/(?!\/)[^\s]*$/.test(web))return web;
  var port=parseInt(web,10);
  if(!(port>0&&port<65536))return null;
  path=String(path||'/');if(!/^\/[^\s]*$/.test(path))path='/';
  return (https?'https:':location.protocol)+'//'+location.hostname+':'+port+path;
}
/* The one list from /api/apps; until it answers, the same from what /api/server already says. */
function appList(sv){
  if(apps)return apps.map(function(a){
    return {name:String(a.name||a.id),icon:a.icon,web:address(a.web),running:a.state==='running'||a.state==='active',
      unknown:a.state==='unknown',stopped:!!a.state&&['running','active','restarting','updating','unknown'].indexOf(a.state)<0,update:!!a.update};
  });
  if(!sv||!sv.ok)return [];
  var docker=!(sv.docker&&sv.docker.installed===false);
  var out=(docker?list(sv.apps):[]).map(function(a){
    return {name:String(a.name||a.id),web:a.state==='running'?address(a.web_port,a.web_https,a.web_path):null,running:a.state==='running',unknown:a.state==='unknown',stopped:a.state!=='running'&&a.state!=='unknown'};
  });
  list(sv.services).concat(list(sv.user_services)).forEach(function(s){
    if(s.web_port&&s.active==='active')out.push({name:String(s.name||s.unit),web:address(s.web_port,s.web_https,s.web_path),running:true});
  });
  return out;
}
function tile(a){
  var pic=letter(a.name);
  if(typeof a.icon==='string'&&/^\/(?!\/)[^\s\\]*$/.test(a.icon)){
    pic=el('img',{class:'pic',src:a.icon,alt:'',width:66,height:66});
    pic.addEventListener('error',function(){pic.replaceWith(letter(a.name))});
  }
  var note=a.stopped?t('Stoppet'):a.unknown?t('Ukendt tilstand'):'';
  var mark=a.update?el('span',{class:'hm-mark',role:'img','aria-label':t('Ny opdatering'),title:t('Ny opdatering')},KW.shape('act')):null;
  var props={class:'hm-app'+(a.stopped?' off':''),href:a.web||'/apps',title:note?a.name+', '+note:a.name};
  if(a.web){props.target='_blank';props.rel='noopener'}
  return el('a',props,el('span',{class:'hm-ic'},pic,mark),el('span',{class:'hm-name'},a.name,note?el('span',{class:'sr-only'},', '+note):null));
}
function tiles(sv){
  var items=appList(sv);
  items.sort(function(a,b){return a.name.localeCompare(b.name,KW.locale)});
  KW.region($('hmApps'),items,function(){return items.map(tile)});
}

/* ---------- the small views ---------- */
var shotAt=0,shotBusy=false;
function shot(state){
  var img=$('hmShot');
  if(state!=='on'){img.hidden=true;shotAt=0;return}
  if(shotBusy||document.hidden||Date.now()-shotAt<30000)return;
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
  $('hmMast').className='hm-mast lamp-'+colour;
}
function bar(node,parts){
  KW.region(node,parts,function(){return parts.filter(function(p){return p[1]>0}).map(function(p){return el('i',{class:p[0],style:'flex-grow:'+p[1]})})});
}
function memory(){
  var b=budget,num=function(k){return b&&typeof b[k]==='number'&&isFinite(b[k])&&b[k]>=0?b[k]:null};
  var total=num('total_mb'),free=num('free_mb');
  $('hmMemory').hidden=!total||free==null;
  if($('hmMemory').hidden)return;
  var reserved=num('reserve_mb')||0;
  bar($('hmMemBar'),[['sys',num('system_mb')||0],['app',num('apps_mb')||0],['vm',num('vms_mb')||0],['res',reserved],['free',free]]);
  var gb=function(mb){return KW.num(mb/1024,mb<10240?1:0)+' GB'};
  $('hmMemText').textContent=reserved?t('{0} ledig, {1} holdes til reserven',gb(free),gb(reserved)):t('{0} ledig af {1}',gb(free),gb(total));
}
function disk(f){
  var d=f.ok&&f.sv.disk,stats=f.ov.stats||{};
  var total=d&&d.total||stats.disk_total,free=d&&d.total?d.free:stats.disk_free;
  $('hmDisk').hidden=!(total>0&&free>=0);
  if($('hmDisk').hidden)return;
  var low=d&&d.min_free?free<d.min_free:free<total*.05;
  bar($('hmDiskBar'),[['used'+(low?' low':''),total-free],['free',free]]);
  $('hmDiskText').textContent=t('{0} ledig af {1}',KW.size(free),KW.size(total));
}

/* ---------- the parts that are not on every machine ---------- */
var extraTimer=0;
function extras(){
  clearTimeout(extraTimer);
  if(document.hidden)return;
  var jobs=[];
  if(box.dataset.apps)jobs.push(KW.get(box.dataset.apps).then(function(d){apps=d&&d.ok&&Array.isArray(d.apps)?d.apps:null},function(){apps=null}));
  if(box.dataset.budget)jobs.push(KW.get(box.dataset.budget).then(function(d){budget=d&&d.ok!==false?d:null},function(){budget=null}));
  if(!jobs.length)return;
  Promise.all(jobs).then(function(){tiles(KW.store.data.server);memory();extraTimer=setTimeout(extras,15000)});
}
document.addEventListener('visibilitychange',extras);
extras();

KW.store.on(function(d){
  if(!d.at)return;
  var state=KW.status.lamp(d),f=state.facts;
  status(state);
  tiles(d.server);
  screen(f);reserve(state);disk(f);
  var update=f.ov.update,u=$('hmUpdate');
  u.hidden=!update;
  if(update)KW.region(u,update,function(){return [KW.shape('act'),el('span',null,t('Kiosk Warden {0} er klar',update)),KW.icon('chevron-right')]});
});
"""

EN = {
    "Alle apps": "All apps", "Hent flere": "Get more", "Plads": "Space", "Hukommelse": "Memory", "Henter status…": "Fetching status…",
    "Henter…": "Loading…", "Stoppet": "Stopped", "Ny opdatering": "New update",
    "Skærmen har en fejl": "The screen has a fault", "Skærmen er tændt": "The screen is on", "Skærmen er slukket": "The screen is off",
    "Skærmen: ukendt tilstand": "The screen: unknown state", "Viser {0}": "Showing {0}", "Find fejlen": "Find the fault",
    "Kopi mangler": "A copy is missing", "Ældste kopi {0}": "Oldest copy {0}", "Reserven kører": "The standby is running",
    "Reserven er klar": "The standby is ready", "Reserven: ukendt": "Standby: unknown", "Reserven er ikke sat op": "The standby is not set up",
    "Valgfrit": "Optional", "{0} ledig, {1} holdes til reserven": "{0} free, {1} kept for the standby", "{0} ledig af {1}": "{0} free of {1}",
    "Kiosk Warden {0} er klar": "Kiosk Warden {0} is ready", "Ukendt tilstand": "Unknown state",
    "Hovedserveren er på vej tilbage": "The main server is coming back", "Stoppet af en genstart": "Stopped by a restart",
    "Holdt i gang her": "Kept running here", "Holdt, men intet kører": "Held, but nothing is running",
    "Hovedserverens tjenester er døde": "The main server's services are dead",
}
