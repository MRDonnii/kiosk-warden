#!/usr/bin/env python3
"""Overblik (/): the verdict sentence, the watch line, the live screen with its
quick controls, what happened, and how the machine is doing.

The pattern for the other pages: render() gives the empty places, JS fills them
from KW.store and only rebuilds a part when its data changed (KW.region)."""

from ui_base import esc, icon, verdict


def render(ctx):
    return (
        f'<div id="ovVerdict">{verdict("", "Henter status…")}</div>'
        '<div id="ovUpdate"></div>'
        '<div id="ovWatch"></div>'
        '<section class="sec"><div class="sec-h"><h2>Skærmen nu</h2><span class="note" id="ovShotAt"></span>'
        '<a class="btn quiet" href="/control">Alt om skærmen</a></div>'
        '<div class="ov-live"><a class="ov-shot" href="/vnc" title="Fjernstyr">'
        f'<img id="ovShot" alt="Det, skærmen viser lige nu" hidden><span id="ovNoShot">{icon("device-desktop")}<span>Henter billede…</span></span></a>'
        '<div class="ov-ctl"><div class="ctls" id="ovCtl"></div><p class="muted small" id="ovNoCtl" hidden>Skærmen kan ikke styres herfra på denne maskine.</p>'
        '<div id="ovProfile"></div>'
        f'<div class="actions"><button type="button" class="btn" id="ovReload" hidden>{icon("refresh")}<span>Genindlæs siden</span></button>'
        f'<a class="btn" href="/vnc">{icon("external-link")}<span>Fjernstyr</span></a></div></div></div></section>'
        '<div class="two"><div id="ovEvents"></div><div id="ovNow"></div></div>'
        '<div id="ovApps"></div>'
        '<div id="ovDays"></div>'
    )


CSS = r"""
/* the verdict says it here, so the frame's warning bar is left to the other pages */
#kwDanger{display:none}
#ovVerdict.danger .verdict{background:var(--bad-soft);border-left:4px solid var(--bad);border-radius:0 8px 8px 0;padding:16px}
@media (max-width:400px){#ovShotAt{display:none}}
/* watch line: main server – this machine – what runs here */
.watch{display:grid;grid-template-columns:150px minmax(90px,1fr) 150px 34px minmax(0,1.6fr);align-items:center;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:18px 22px;margin-bottom:32px}
.watch.solo{grid-template-columns:150px 34px minmax(0,1fr)}
.watch.judged{grid-template-columns:116px minmax(56px,1fr) 116px minmax(56px,1fr) 116px 34px minmax(0,2.3fr)}
.watch.judged .link .wire{left:-20px;right:-20px}
.watch.judged .link .lbl{left:-10px;right:-10px}
.watch.judged .stub{margin-left:-20px}
.stn{display:flex;flex-direction:column;align-items:center;text-align:center;gap:10px;padding-top:50px;min-width:0;color:inherit;text-decoration:none}
.stn b{display:block;font-size:14.5px}
.stn span{display:block;font-size:12.5px;color:var(--ink2);line-height:1.35}
.stn .ring{width:76px;height:76px;border-radius:50%;border:3px solid var(--c,var(--line2));display:grid;place-items:center;background:var(--panel);color:var(--ink)}
.ring svg.i{width:30px;height:30px;stroke-width:1.5}
.stn.ok{--c:var(--ok)}.stn.warn{--c:var(--warn)}.stn.bad{--c:var(--bad)}.stn.unk{--c:var(--warn)}
.stn.off .ring,.stn.unk .ring{border-style:dashed}
.link{position:relative;height:76px;--c:var(--line2)}
.link.ok{--c:var(--ok)}.link.bad{--c:var(--bad)}.link.unk{--c:var(--warn)}
.link .wire{position:absolute;left:-37px;right:-37px;top:37px;height:3px;background:var(--c)}
.link.ok .wire::after{content:"";position:absolute;top:-3px;left:0;width:9px;height:9px;border-radius:50%;background:var(--c);animation:ov-beat 3.2s cubic-bezier(.4,0,.6,1) infinite}
.link.bad .wire{background:linear-gradient(90deg,var(--c) calc(50% - 17px),transparent 0,transparent calc(50% + 17px),var(--c) 0)}
.link.unk .wire{background:repeating-linear-gradient(90deg,var(--c) 0 9px,transparent 0 15px)}
.link .cut{position:absolute;left:50%;top:38px;transform:translate(-50%,-50%);color:var(--c);display:grid}
.link .cut svg.i{width:24px;height:24px;stroke-width:2.6}
.link .lbl{position:absolute;left:-30px;right:-30px;top:50px;text-align:center;font-size:12px;color:var(--ink2);line-height:1.3}
@keyframes ov-beat{0%{left:0;opacity:0}10%{opacity:1}55%{left:calc(100% - 9px);opacity:1}70%,100%{left:calc(100% - 9px);opacity:0}}
@keyframes ov-beatv{0%{top:0;opacity:0}10%{opacity:1}55%{top:calc(100% - 9px);opacity:1}70%,100%{top:calc(100% - 9px);opacity:0}}
.stub{height:3px;background:var(--line2);align-self:center;margin-left:-37px}
.tree{display:flex;flex-direction:column;min-width:0}
.br{--c:var(--line2);position:relative;display:grid;grid-template-columns:28px minmax(0,1fr) 16px;align-items:center;gap:12px;min-height:72px;padding:8px 6px 8px 34px;border-bottom:1px solid var(--line);color:inherit;text-decoration:none}
.br:last-child{border-bottom:0}
.br:hover{background:var(--sunk)}
.br.ok{--c:var(--ok)}.br.warn,.br.unk{--c:var(--warn)}.br.bad{--c:var(--bad)}.br.act{--c:var(--accent)}
.br::before{content:"";position:absolute;left:0;top:0;bottom:-1px;width:3px;background:var(--line2)}
.br:first-child::before{top:calc(50% - 1px)}
.br:last-child::before{bottom:calc(50% - 1px)}
.br::after{content:"";position:absolute;left:0;width:28px;top:calc(50% - 1.5px);height:3px;background:var(--c)}
.br.warn::after,.br.unk::after{background:repeating-linear-gradient(90deg,var(--c) 0 8px,transparent 0 12px)}
.br.off::after{background:repeating-linear-gradient(90deg,var(--c) 0 4px,transparent 0 8px)}
.br>svg.i{width:24px;height:24px;justify-self:center}
.br>svg.i:last-child{width:16px;height:16px;color:var(--ink2)}
.br b{display:flex;align-items:center;gap:8px;font-size:15px}
.br small{display:block;font-size:13px;color:var(--ink2);overflow-wrap:anywhere}
.br.off b,.br.off>svg.i{color:var(--ink2)}

/* the screen, live */
.ov-live{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:28px;align-items:start;padding-top:16px}
.ov-shot{display:grid;place-items:center;aspect-ratio:16/9;background:#05080a;border:10px solid #05080a;outline:1px solid var(--line2);border-radius:12px;overflow:hidden;color:#9fb0ba;text-decoration:none}
.ov-shot img{display:block;width:100%;height:100%;object-fit:contain}
.ov-shot>span{display:flex;flex-direction:column;align-items:center;gap:10px;text-align:center;padding:12px;font-size:13px}
.ov-shot>span svg.i{width:28px;height:28px}
.ov-ctl{min-width:0}
.ov-ctl .actions{margin-top:12px}
.ov-ctl .actions>*{flex:1 1 130px}
.ov-profile{display:flex;align-items:center;gap:12px;min-height:52px;border-top:1px solid var(--line)}
.ov-profile label{flex:0 0 92px;font-weight:600;font-size:13.5px}
.ov-profile .field{flex:1;max-width:none;min-width:0}

/* app shortcuts */
.ov-apps{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:8px;padding-top:12px}
.ov-apps a{display:flex;align-items:center;gap:12px;min-height:52px;padding:0 12px;border:1px solid var(--line);border-radius:var(--r);background:var(--panel);color:var(--ink);text-decoration:none;font-weight:600;min-width:0}
.ov-apps a:hover{border-color:var(--ink)}
.ov-apps a>span:last-child{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}

/* the last 24 hours: 96 quarters */
.day{display:grid;grid-template-columns:110px minmax(0,1fr) 190px;gap:14px;align-items:center;min-height:38px;border-bottom:1px solid var(--line)}
.ticks{display:flex;gap:1px;height:18px}
.ticks i{flex:1;min-width:0;background:var(--ok);opacity:.6}
.ticks i.o{background:var(--line2);opacity:.7}.ticks i.b{background:var(--bad);opacity:1}
.ticks i.n{background:var(--sunk);opacity:1;height:6px;align-self:center}
.day>span:last-child{font-size:12.5px;color:var(--ink2);text-align:right}
.day.axis{border:0;min-height:22px;font-size:11.5px;color:var(--ink2)}
.day.axis div{display:flex;justify-content:space-between}

@media (max-width:1100px) and (min-width:861px){
 .watch{grid-template-columns:120px minmax(70px,1fr) 120px 34px minmax(0,1.6fr);padding:16px}
}
@media (min-width:861px) and (max-width:1180px){
 .watch.judged{grid-template-columns:92px minmax(30px,1fr) 92px minmax(30px,1fr) 92px 24px minmax(0,2.6fr)}
 .watch.judged .link .wire{left:-8px;right:-8px}
 .watch.judged .stub{margin-left:-8px}
}
@media (max-width:860px){
 .watch.judged .link .wire{left:25px;right:auto}
 .watch.judged .link .lbl{left:66px;right:0}
 .watch,.watch.solo,.watch.judged{display:block;padding:14px 12px 4px}
 .stn{flex-direction:row;text-align:left;gap:14px;padding-top:0}
 .stn .ring{width:52px;height:52px;flex:none}
 .ring svg.i{width:23px;height:23px}
 .link{margin:0;height:56px}
 .link .wire{left:25px;right:auto;top:0;bottom:0;width:3px;height:auto}
 .link.ok .wire::after{left:-3px;top:0;animation-name:ov-beatv}
 .link.bad .wire{background:linear-gradient(var(--c) calc(50% - 15px),transparent 0,transparent calc(50% + 15px),var(--c) 0)}
 .link.unk .wire{background:repeating-linear-gradient(var(--c) 0 8px,transparent 0 13px)}
 .link .cut{left:26.5px;top:50%}
 .link .lbl{left:66px;right:0;top:50%;transform:translateY(-50%);text-align:left}
 .stub{display:none}
 .tree{position:relative;padding-top:8px}
 .tree::before{content:"";position:absolute;left:25px;top:0;height:8px;width:3px;background:var(--line2)}
 .br{margin-left:25px;padding:8px 0 8px 28px;gap:10px;min-height:66px}
 .br::after{width:22px}
 .br:first-child::before{top:0}
 .ov-live{grid-template-columns:minmax(0,1fr);gap:12px}
 .day{grid-template-columns:minmax(0,1fr) auto;gap:2px 10px;padding:8px 0}
 .day>b{grid-row:1;grid-column:1}
 .day>span:last-child{grid-row:1;grid-column:2}
 .day .ticks{grid-column:1/-1;grid-row:2;gap:0;height:14px}
 .day.axis{display:block;padding:2px 0}
 .day.axis>span{display:none}
}
"""

JS = r"""
var $=function(id){return document.getElementById(id)};
if(!$('ovVerdict'))return;
var VERB={takeover:'Reserven overtager',giveback:'Reserven giver tilbage',test:'Reserven afprøves'};
var seen={};try{seen=JSON.parse(localStorage.getItem('kw-srv-seen')||'{}')||{}}catch(e){}
var list=function(v){return Array.isArray(v)?v:[]};

/* ---------- what the data says ---------- */
function facts(d){
  var sv=d.server,ov=d.overview||{},k=d.kiosk,ok=!!(sv&&sv.ok);
  var res=ok&&sv.reserve&&sv.reserve.configured?sv.reserve:null,main=res&&res.main&&res.main.state!=='unset'?res.main:null;
  var f={sv:sv,ov:ov,k:k,ok:ok,res:res,main:main};
  f.screen=(k&&k.screen)||ov.screen||'unknown';
  f.profile=(ov.profile&&ov.profile.name)||(k&&k.profile)||'';
  f.screenFault=f.screen!=='off'&&(ov.health==='OFF'||ov.chrome===false);
  f.running=res?list(res.items).filter(function(i){return i.running}):[];
  f.unread=res?list(res.items).filter(function(i){return i.state==='unknown'}):[];
  f.dropped=!!(res&&res.active&&res.active.restarted)&&list(res.items).every(function(i){return i.running===false})&&!(main&&main.state==='up');
  f.run=res&&res.run;
  f.dockerSetUp=ok&&!(sv.docker&&sv.docker.installed===false);
  f.apps=f.dockerSetUp?list(sv.apps):[];
  f.failed=[];f.failedServices=0;
  if(ok){
    var name=function(id){var a=f.apps.filter(function(x){return x.id===id})[0];return a?a.name||a.id:id};
    f.apps.forEach(function(a){
      var code=/\((\d+)\)/.exec(String(a.status||''));
      if(a.state==='dead'||a.state==='restarting'||(a.state==='exited'&&code&&['0','137','143'].indexOf(code[1])<0)||(a.mode==='always'&&a.state&&a.state!=='running'&&a.state!=='unknown'))f.failed.push(a.name||a.id);
    });
    list(sv.services).concat(list(sv.user_services)).forEach(function(s){if(s.active==='failed'){f.failed.push(s.name||s.unit);f.failedServices++}});
    list(sv.jobs).forEach(function(j){if(j.state==='failed'&&!seen[j.id]&&f.failed.indexOf(name(j.app))<0)f.failed.push(name(j.app))});
  }
  return f;
}

function link(href,text,cls){return el('a',{class:'btn big '+(cls||''),href:href},text)}

function why(items){return items.map(function(i){return list(i.problems).filter(function(p){return p.level!=='note'}).map(function(p){return KW.say(p.text)}).join(' ')}).filter(Boolean).join(' ')}
function sentence(f){
  var res=f.res,main=f.main,ov=f.ov,sv=f.sv;
  var coming=KW.returning(res);
  if(res&&res.danger&&!coming)return ['bad',t('Stop reserven nu'),t('Hovedserveren svarer, mens reserven kører. De to må ikke arbejde oven i hinanden.'),[link('/reserve',t('Gå til Reserve'),'primary danger')]];
  if(f.run&&f.run.state==='running'){
    var now=list(f.run.steps).filter(function(s){return s.state==='running'})[0];
    return ['act',t(VERB[f.run.what]||'Reserven arbejder'),now?t('Lige nu: {0}',t(now.name)):'',[link('/reserve',t('Følg med'),'primary')]];
  }
  if(coming)return ['warn',t('Hovedserveren er ved at komme tilbage'),t('Den henter selv tingene om lidt, så lad reserven køre.'),[link('/reserve',t('Se reserven'),'primary')]];
  if(!f.running.length&&f.unread.length)return ['unk',t('Vi ved ikke, om reserven kører'),t('Det kan ikke læses lige nu for: {0}.',f.unread.map(function(i){return i.name}).join(', ')),[link('/reserve',t('Se reserven'),'primary')]];
  if(f.dropped&&!(f.run&&f.run.what==='giveback'))return ['bad',t('Reserven stoppede, da maskinen genstartede'),t('Den starter ikke igen af sig selv. Du skal selv overtage igen.'),[link('/reserve',t('Gå til Reserve'),'primary')]];
  if(res&&res.hold&&!f.running.length)return ['bad',t('Reserven er holdt, men intet kører her'),t('Hovedserveren må starte sine egne igen.'),[link('/reserve',t('Gå til Reserve'),'primary')]];
  if(f.run&&(f.run.state==='failed'||f.run.state==='interrupted'))return ['warn',t('Reservens seneste handling gik ikke igennem'),t(f.run.error||'Se, hvor den stoppede.'),[link('/reserve',t('Se reserven'),'primary')]];
  if(f.screenFault)return ['bad',t('Skærmen har en fejl'),ov.chrome===false?t('Browseren kører ikke.'):t('Siden på skærmen svarer ikke, som den skal.'),[link('/control',t('Find fejlen'),'primary')]];
  if(res&&res.hold)return ['warn',t('Reserven er holdt'),t('Den bliver ved med at køre her, også når hovedserveren kommer igen.'),[link('/reserve',t('Se reserven'),'primary')]];
  if(f.running.some(function(i){return i.ready===false}))return ['warn',t('Reserven kører, men ikke alt virker'),why(f.running),[link('/reserve',t('Se reserven'),'primary')]];
  if(main&&main.state==='down'&&f.running.length)return ['act',t('Reserven har taget over'),t('Hovedserveren er væk, og denne maskine kører i stedet. Giv tilbage, før hovedserveren starter igen.'),[link('/reserve',t('Se reserven'),'primary')]];
  if(main&&main.state==='down')return ['bad',t('Hovedserveren svarer ikke'),main.since?t('Den holdt op med at svare {0}. Reserven tager først over, når du trykker.',KW.ago(main.since)):t('Reserven tager først over, når du trykker.'),[link('/reserve',t('Se reserven'),'primary')]];
  if(main&&main.dead_since)return ['bad',t('Hovedserveren svarer, men dens tjenester er døde'),t('Ingen af dem har svaret siden {0}. Sluk {1} på knappen, så låses Overtag op.',KW.clock(main.dead_since),main.name||t('hovedserveren')),[link('/reserve',t('Se reserven'),'primary')]];
  if(main&&main.state==='unknown'&&main.alive===false)return ['unk',t('Hovedserveren svarer ikke lige nu'),t('Det kan være netværket eller en genstart. Reserven tager først over, når du trykker.'),[link('/reserve',t('Se reserven'))]];
  if(main&&main.state==='unknown')return ['unk',t('Vi ved ikke, om hovedserveren kører'),t('Vagtposten, der holder øje med den, har ikke meldt noget for nylig. Skærmen her kører som normalt.'),[link('/reserve',t('Se reserven'))]];
  if(f.ok&&!f.sv.docker.ok&&f.dockerSetUp)return ['bad',t('Docker kører ikke'),t('Apps kan ikke startes eller stoppes lige nu.'),[link('/machine',t('Se maskinen'),'primary')]];
  var w=res&&res.witness;
  if(w&&w.state!=='ok'&&list(res.items).every(function(i){return i.ready}))return ['warn',t('Reserven kræver opmærksomhed'),KW.say(w.text),[link('/reserve',t('Se reserven'),'primary')]];
  if(res&&res.ready===false)return ['warn',t('Reserven er ikke klar'),t('Alt kører lige nu, men reserven kan ikke tage helt over, hvis hovedserveren går ned.'),[link('/reserve',t('Se hvad der mangler'),'primary')]];
  if(f.failed.length)return ['warn',f.failed.length===1?t('1 ting kræver noget af dig'):t('{0} ting kræver noget af dig',f.failed.length),f.failed.join(', '),[f.failedServices===f.failed.length?link('/machine#srv-services',t('Se tjenester'),'primary'):link('/apps',t('Se apps'),'primary')]];
  if(!f.ov.health||(f.ov.health!=='ON'&&f.screen!=='off'))return ['unk',t('Vi ved ikke, om alt kører'),t('Der er ikke kommet en frisk melding fra skærmen endnu.'),[]];
  if(sv&&!sv.ok&&!sv.setup&&!sv.updating)return ['unk',t('Vi ved ikke, om alt kører'),t('Apps og tjenester svarer ikke lige nu: {0}',t(sv.error||'')),[link('/machine',t('Se maskinen'))]];
  var parts=[f.screen==='off'?t('Skærmen er slukket'):f.screen==='on'?t('Skærmen er tændt'):t('Skærmsiden virker')];
  if(main&&main.state==='up')parts.push(t('hovedserveren svarer'));
  if(res&&res.ready===true)parts.push(t('reserven kan tage over'));
  var text=parts.length>1?parts.slice(0,-1).join(', ')+' '+t('og')+' '+parts[parts.length-1]:parts[0];
  var title=res||f.apps.length?t('Alt kører, som det skal'):f.screen==='off'?t('Skærmen er slukket, og alt er i orden'):t('Skærmen kører, som den skal');
  if(parts.length===1&&f.screen==='off')text=t('Tryk på kontakten herunder for at tænde den');
  else if(parts.length===1&&f.screen==='on'&&f.profile)text=t('Den viser {0}',f.profile);
  return ['ok',title,text+'.',[]];
}

/* ---------- the watch line ---------- */
function station(kind,ico,name,text){return el('div',{class:'stn '+kind},el('span',{class:'ring'},KW.icon(ico)),el('div',null,el('b',null,name),el('span',null,text)))}
function branch(href,ico,kind,name,text){
  return el('a',{class:'br '+kind,href:href},KW.icon(ico),el('span',null,el('b',null,name,kind==='off'?null:KW.shape(kind)),el('small',null,text)),KW.icon('chevron-right'));
}
function uptime(s){
  if(s==null)return t('Tændt');
  var d=Math.floor(s/86400),h=Math.floor(s/3600);
  return d>1?t('Tændt i {0} dage',d):h>1?t('Tændt i {0} timer',h):t('Tændt i {0} min.',Math.max(1,Math.round(s/60)));
}
function screenBranch(f){
  if(f.screenFault)return branch('/control','device-desktop','bad',t('Skærm'),f.ov.chrome===false?t('Browseren kører ikke'):t('Siden har en fejl'));
  var text=f.screen==='off'?t('Slukket'):f.screen==='on'?(f.profile?t('Tændt og viser {0}',f.profile):t('Tændt')):t('Ukendt tilstand');
  return branch('/control','device-desktop',f.screen==='unknown'?'unk':'ok',t('Skærm'),text);
}
function appsBranch(f){
  var sv=f.sv;
  if(!sv)return branch('/apps','apps','unk',t('Apps'),t('Henter…'));
  if(!sv.ok&&sv.setup||f.ok&&!f.dockerSetUp)return branch('/apps','apps','off',t('Apps'),t('Ikke sat op'));
  if(!f.ok)return branch('/apps','apps','unk',t('Apps'),sv.updating?t('Serverdelen opdaterer sig selv'):t('Svarer ikke lige nu'));
  if(sv.docker&&!sv.docker.ok)return branch('/apps','apps','bad',t('Apps'),t('Docker kører ikke'));
  if(!f.apps.length)return branch('/apps','apps','ok',t('Apps'),t('Ingen apps endnu'));
  var running=f.apps.filter(function(a){return a.state==='running'}).length;
  var waiting=f.apps.filter(function(a){return a.mode==='standby'&&a.state!=='running'}).length;
  var broken=f.failed.length-f.failedServices;
  var text=t('{0} kører',running)+(waiting?', '+t('{0} venter som reserve',waiting):'')+(broken?', '+t('{0} kræver noget af dig',broken):'');
  return branch('/apps','apps',broken?'warn':'ok',t('Apps'),text);
}
function reserveBranch(f){
  var res=f.res,sb=f.ok&&f.sv.standby,name=t('Reserve');
  if(!res&&sb){
    var active=/^(active|aktiv|overtaget|takeover|primary)$/i.test(String(sb.mode||''));
    return branch('/reserve','shield-check',!sb.ok?'bad':active?'act':sb.ready===false?'warn':'ok',name,
      !sb.ok?t('Reserven svarer ikke'):active?t('Reserven har overtaget'):sb.ready===false?t('Ikke klar'):t('Klar'));
  }
  if(!res)return branch('/reserve','shield-check',!f.sv||(!f.ok&&!f.sv.setup)?'unk':'off',name,!f.sv||(!f.ok&&!f.sv.setup)?t('Ukendt'):t('Ikke sat op'));
  var coming=KW.returning(res);
  if(res.danger&&!coming)return branch('/reserve','shield-check','bad',name,t('Kører samtidig med hovedserveren'));
  if(f.run&&f.run.state==='running')return branch('/reserve','shield-check','act',name,t(VERB[f.run.what]||'Reserven arbejder'));
  if(coming)return branch('/reserve','shield-check','warn',name,t('Hovedserveren er på vej tilbage'));
  if(res.hold)return branch('/reserve','shield-check',f.running.length?'warn':'bad',name,f.running.length?t('Holdt i gang her'):t('Holdt, men intet kører'));
  if(!f.running.length&&f.unread.length)return branch('/reserve','shield-check','unk',name,t('Ukendt, om den kører'));
  if(f.dropped)return branch('/reserve','shield-check','bad',name,t('Stoppet af en genstart'));
  if(f.running.length)return branch('/reserve','shield-check',f.running.some(function(i){return i.ready===false})?'warn':'act',name,f.running.length===1?t('Kører 1 ting lige nu'):t('Kører {0} ting lige nu',f.running.length));
  var w=res.witness;
  if(w&&w.state!=='ok'&&list(res.items).every(function(i){return i.ready}))return branch('/reserve','shield-check','warn',name,KW.say(w.text));
  if(res.ready===false){
    var lack='';list(res.items).some(function(i){return list(i.problems).some(function(p){if(p.level==='block'||i.ready===false){lack=i.name+': '+KW.say(p.text);return true}return false})});
    return branch('/reserve','shield-check','warn',name,lack?t('Ikke klar. {0}',lack):t('Ikke klar'));
  }
  if(!f.main)return branch('/reserve','shield-check','unk',name,t('Hovedserveren overvåges ikke'));
  if(f.main.state==='unknown')return branch('/reserve','shield-check','unk',name,t('Venter, til vi ved, om hovedserveren kører'));
  if(f.main.state==='down')return branch('/reserve','shield-check','act',name,t('Klar. Venter på, at du trykker'));
  if(res.ready!==true)return branch('/reserve','shield-check','unk',name,t('Ukendt'));
  var n=list(res.items).length;
  var ready=n===1?t('Klar til at tage over, 1 ting'):t('Klar til at tage over, {0} ting',n);
  return branch('/reserve','shield-check','ok',name,w?ready+'. '+t('{0} er enig',w.name):ready);
}
function cable(kind,label){return el('div',{class:'link '+kind},el('div',{class:'wire'}),kind==='bad'?el('span',{class:'cut'},KW.icon('x')):null,el('div',{class:'lbl'},label))}
/* The second pair of eyes on the main server, drawn on its other side: [its circle, its wire, the wire's words] */
function judge(w){
  var seen={ok:['ok',t('Dommer, enig')],disagree:['warn',t('Dommer, uenig')],unsure:['unk',t('Dommer, i tvivl')],silent:['bad',t('Svarer ikke')],config:['warn',t('Sat forkert op')]}[w.state]||['unk',t('Ukendt')];
  var heard=w.state!=='silent'&&w.state!=='config',kind=heard&&w.main==='up'?'ok':heard&&w.main==='down'?'bad':'unk';
  var label=kind==='ok'?(w.checked?t('hørt {0}',KW.ago(w.checked)):''):kind==='bad'?(w.since?t('intet svar siden {0}',KW.clock(w.since)):t('intet svar')):t('ingen melding');
  return [station(seen[0],'eye',w.name,seen[1]),cable(kind,label),label];
}
/* Only rebuilt when something in it changed, so the pulse on the wire keeps running. */
function watch(f){
  var real=$('ovWatch'),main=f.main,stats=f.ov.stats||{},w=f.res&&f.res.witness,labels=[],nodes;
  var me=station(f.screenFault?'warn':'ok','cpu',t('Denne maskine'),uptime(stats.uptime_s));
  var tree=el('div',{class:'tree'},screenBranch(f),appsBranch(f),reserveBranch(f));
  if(!main)nodes=[me,el('div',{class:'stub'}),tree];
  else{
    var kind=main.state==='up'?'ok':main.state==='down'?'bad':'unk';
    var label=kind==='ok'?(main.checked?t('hørt {0}',KW.ago(main.checked)):''):kind==='bad'?(main.since?t('intet svar siden {0}',KW.clock(main.since)):t('intet svar')):(main.checked?t('sidste melding {0}',KW.ago(main.checked)):t('ingen melding'));
    nodes=[station(kind,'server',t('Hovedserver'),kind==='ok'?t('Svarer'):kind==='bad'?t('Svarer ikke'):t('Ukendt')),
      cable(kind,label),
      me,el('div',{class:'stub'}),tree];
    labels=[label];
    if(w){var j=judge(w);nodes.unshift(j[0],j[1]);labels.unshift(j[2])}
  }
  var sig=nodes.map(function(n){return n.outerHTML.replace(/<div class="lbl">[^<]*<\/div>/g,'')}).join('');
  if(real.dataset.sig===sig){real.querySelectorAll('.lbl').forEach(function(n,i){n.textContent=labels[i]});return}
  real.dataset.sig=sig;
  real.className='watch'+(!main?' solo':w?' judged':'');
  real.replaceChildren.apply(real,nodes);
}

/* ---------- the screen: picture and quick controls ---------- */
var shotBusy=false,shotTimer=0,screenState=null;
function noShot(text){$('ovShot').hidden=true;$('ovNoShot').hidden=false;$('ovNoShot').lastElementChild.textContent=text;$('ovShotAt').textContent=''}
function shot(){
  clearTimeout(shotTimer);
  if(document.hidden||shotBusy)return;
  if(screenState==='off'){noShot(t('Skærmen er slukket'));return}
  shotBusy=true;
  fetch('/api/screen.jpg',{cache:'no-store',credentials:'same-origin'}).then(function(r){
    if(!r.ok||r.redirected)throw new Error();
    if((r.headers.get('Content-Type')||'').indexOf('image/')!==0)return r.json().then(function(j){noShot(t(j.reason||'Skærmbilledet kan ikke hentes lige nu.'))});
    return r.blob().then(function(blob){
      return new Promise(function(done){
        var reader=new FileReader();
        reader.onload=function(){$('ovShot').src=reader.result;$('ovShot').hidden=false;$('ovNoShot').hidden=true;$('ovShotAt').textContent=t('billede fra {0}',new Date().toLocaleTimeString(KW.locale,{hour:'2-digit',minute:'2-digit'}));done()};
        reader.readAsDataURL(blob);
      });
    });
  }).catch(function(){noShot(t('Skærmbilledet kan ikke hentes lige nu.'))}).then(function(){shotBusy=false;shotTimer=setTimeout(shot,10000)});
}
document.addEventListener('visibilitychange',function(){if(!document.hidden)shot();else clearTimeout(shotTimer)});

function after(ok){if(ok)setTimeout(shot,1500);return ok}
var power=KW['switch']({label:t('Skærm'),icon:'device-desktop',change:function(on){return KW.kiosk(on?'screen_on':'screen_off').then(after)}});
var light=KW.slider({label:t('Lysstyrke'),icon:'sun',step:5,change:function(v){return KW.kiosk('brightness',v)}});
var sound=KW.slider({label:t('Lydstyrke'),icon:'volume',step:5,change:function(v){return KW.kiosk('volume',v)}});
KW.add($('ovCtl'),power.el,light.el,sound.el);
$('ovReload').addEventListener('click',function(){
  var b=this;b.disabled=true;
  KW.kiosk('reload').then(function(ok){b.disabled=false;if(ok){KW.toast(t('Siden genindlæses'));after(true)}});
});

function controls(f){
  var k=f.k;
  $('ovNoCtl').hidden=!!k||!KW.store.data.at;
  $('ovCtl').hidden=!k;
  $('ovReload').hidden=!k;
  if(k){
    power.set(k.screen==='on',k.screen==='on'?t('Tændt'):k.screen==='off'?t('Slukket'):t('Ukendt tilstand'));
    light.set(k.brightness);
    sound.set(k.volume);
  }
  var profiles=list(f.ov.profiles),box=$('ovProfile');
  if(box.contains(document.activeElement))return;
  KW.region(box,[profiles,f.profile],function(){
    if(profiles.length<2)return null;
    var pick=el('select',{class:'field',id:'ovPick'},profiles.map(function(p){return el('option',{value:p,selected:p===f.profile},p)}));
    pick.addEventListener('change',function(){
      pick.disabled=true;
      KW.action('/profile-switch',{name:pick.value},t('Skærmen skifter til {0}',pick.value)).then(function(r){pick.disabled=false;if(!r)pick.value=f.profile;else{pick.blur();after(true)}});
    });
    return el('div',{class:'ov-profile'},el('label',{'for':'ovPick'},t('Viser')),pick);
  });
}

/* ---------- what happened ---------- */
var RECOVERY={resize:'Skærmstørrelsen blev rettet',resume:'Siden blev vækket',reload:'Siden blev genindlæst',restart:'Browseren blev genstartet',
  'chrome-restart':'Browseren blev startet igen',fallback:'Offlinesiden blev vist',lightdm:'Skærmsystemet blev genstartet',failed:'Gendannelsen mislykkedes'};
var STATE={'health:ON':['ok','Skærmsiden virker igen'],'health:OFF':['bad','Skærmsiden fejlede'],'chrome:up':['ok','Browseren startede'],
  'chrome:down':['warn','Browseren stoppede'],'screen:ON':['ok','Skærmen tændte'],'screen:OFF':['off','Skærmen slukkede']};
function events(f){
  var all=list(f.ov.events).map(function(e){
    if(e.kind==='recovery')return {at:e.t,kind:e.step==='failed'?'bad':'warn',text:t(RECOVERY[e.step]||'Skærmen blev gendannet')};
    var s=STATE[e.kind+':'+e.value];
    return s?{at:e.t,kind:s[0],text:t(s[1])}:null;
  }).filter(Boolean);
  list(f.res&&f.res.history).forEach(function(h){
    var text={takeover:['Reserven tog over','Overtagelsen mislykkedes'],giveback:['Reserven gav tilbage','Tilbagegivelsen mislykkedes'],test:['Reserven blev afprøvet','Prøven af reserven mislykkedes']}[h.what];
    if(text)all.push({at:h.finished||h.started,kind:h.state==='ok'?'ok':'bad',text:t(text[h.state==='ok'?0:1])});
  });
  all.sort(function(a,b){return b.at-a.at});
  all=all.slice(0,6);
  KW.region($('ovEvents'),all,function(){
    return KW.section(t('Senest sket'),{action:el('a',{class:'btn quiet',href:'/control'},t('Fejlfinding'))},
      all.length?el('ul',{class:'rows'},all.map(function(e){return el('li',{class:'r r-log'},el('time',null,KW.clock(e.at)),KW.shape(e.kind),el('span',null,e.text))}))
      :el('p',{class:'muted',style:'padding:14px 2px'},t('Intet at melde det sidste døgn.')));
  });
}

/* ---------- the machine right now ---------- */
function now(f){
  var s=f.ov.stats||{},cpu=list(f.ov.cpu);
  var used=s.disk_total?100-s.disk_free/s.disk_total*100:s.disk;
  KW.region($('ovNow'),[s,cpu.slice(-1)],function(){
    var row=function(name,percent,level,text){return el('li',{class:'r r-kv'},el('span',null,name),percent==null?el('span'):KW.meter(percent,level),el('b',{class:'small'},text))};
    var level=function(v,warn,bad){return v>=bad?'bad':v>=warn?'warn':null};
    var rows=[];
    rows.push(el('li',{class:'r r-kv'},el('span',null,t('Processor')),cpu.length>1?KW.spark(cpu,{max:100,label:t('Processor det sidste stykke tid')}):el('span'),el('b',{class:'small'},s.cpu==null?'–':KW.num(s.cpu,0)+' %')));
    rows.push(row(t('Hukommelse'),s.ram,level(s.ram,85,95),s.ram==null?'–':KW.num(s.ram,0)+' %'));
    rows.push(row(t('Disk'),used,level(used,85,95),s.disk_free!=null?t('{0} fri',KW.size(s.disk_free)):s.disk==null?'–':KW.num(s.disk,0)+' %'));
    if(s.temp!=null)rows.push(row(t('Temperatur'),s.temp,level(s.temp,75,85),KW.num(s.temp,0)+' °C'));
    if(s.ip&&s.ip!=='?')rows.push(el('li',{class:'r r-kv'},el('span',null,t('Adresse')),el('span',{class:'mono small'},s.ip),el('button',{type:'button',class:'iconbtn','aria-label':t('Kopiér adressen'),onclick:function(){KW.copy(s.ip)}},KW.icon('copy'))));
    return KW.section(t('Maskinen lige nu'),{action:el('a',{class:'btn quiet',href:'/machine'},t('Detaljer'))},el('ul',{class:'rows'},rows));
  });
}

/* ---------- shortcuts to the apps' own pages ---------- */
function shortcuts(f){
  var items=[];
  if(f.ok){
    f.apps.forEach(function(a){if(a.state==='running')items.push([a.name||a.id,a])});
    list(f.sv.services).concat(list(f.sv.user_services)).forEach(function(s){if(s.active==='active'&&s.web_port)items.push([s.name||s.unit,s])});
  }
  items=items.filter(function(x){var p=parseInt(x[1].web_port,10);return p>0&&p<65536}).slice(0,9);
  KW.region($('ovApps'),items.map(function(x){return [x[0],x[1].web_port,x[1].web_path]}),function(){
    if(!items.length)return null;
    return KW.section(t('Genveje'),null,el('div',{class:'ov-apps'},items.map(function(x){
      var a=x[1],path=String(a.web_path||'/');if(!/^\/[^\s]*$/.test(path))path='/';
      return el('a',{href:(a.web_https?'https:':location.protocol)+'//'+location.hostname+':'+parseInt(a.web_port,10)+path,target:'_blank',rel:'noopener'},
        el('span',{class:'mg','aria-hidden':'true'},String(x[0]).charAt(0).toUpperCase()),el('span',null,x[0]));
    })));
  });
}

/* ---------- the last 24 hours ---------- */
function days(f){
  var day=f.ov.day;
  if(!day){return}
  var step=(day.to-day.from)/96;
  function at(spans,middle){var hit=list(spans).filter(function(s){return s[0]<=middle&&middle<s[1]})[0];return hit?hit[2]:null}
  function row(name,classOf,summary){
    var ticks=[],count={};
    for(var i=0;i<96;i++){var c=classOf(day.from+step*(i+.5));count[c]=(count[c]||0)+1;ticks.push(el('i',{class:c||null}))}
    var text=summary(count);
    return el('div',{class:'day'},el('b',{class:'small'},name),el('div',{class:'ticks',role:'img','aria-label':name+': '+text},ticks),el('span',null,text));
  }
  function time(quarters){var m=quarters*15;return m<60?t('{0} min.',m):t('{0} timer',KW.num(m/60,m%60&&m<600?1:0))}
  KW.region($('ovDays'),[day.health,day.chrome,day.screen,Math.floor(day.to/900)],function(){
    if(!list(day.health).length&&!list(day.screen).length&&!list(day.chrome).length)return null;
    var kiosk=row(t('Kiosken'),function(m){var h=at(day.health,m),c=at(day.chrome,m);return h==='OFF'||(c==='down'&&at(day.screen,m)!=='OFF')?'b':h==null&&c==null?'n':''},
      function(n){return n.n>=96?t('Ikke målt'):n.b?t('Fejl i {0}',time(n.b)):n.n>8?t('Ingen fejl, {0} ikke målt',time(n.n)):t('Ingen fejl')});
    var screen=row(t('Skærm'),function(m){var s=at(day.screen,m);return s==null?'n':s==='OFF'?'o':''},
      function(n){return n.n>=96?t('Ikke målt'):n.o?t('Slukket i {0}',time(n.o)):t('Tændt hele tiden, der er målt')});
    var axis=[];for(var i=0;i<4;i++)axis.push(el('span',null,KW.clock(day.from+i*21600).slice(-5)));
    axis.push(el('span',null,t('Nu')));
    return KW.section(t('Det sidste døgn'),{action:el('a',{class:'btn quiet',href:'/machine#grafer'},t('Grafer'))},kiosk,screen,el('div',{class:'day axis'},el('span'),el('div',null,axis),el('span')));
  });
}

KW.store.on(function(d){
  if(!d.at)return;
  var f=facts(d),ov=f.ov;
  var s=d.overview?sentence(f):['unk',t('Vi ved ikke, om alt kører'),d.error||t('Kiosk Warden svarer ikke lige nu.'),[]];
  if(d.overview&&d.error&&s[0]==='ok')s=['unk',t('Vi ved ikke, om alt kører'),d.error,[]];
  KW.verdict($('ovVerdict'),{kind:s[0],title:s[1],text:s[2],actions:s[3],key:[s[0],s[1],s[2],s[3].map(function(a){return a.textContent})]});
  $('ovVerdict').classList.toggle('danger',!!(f.res&&f.res.danger)&&!KW.returning(f.res));
  if(!d.overview)return;
  KW.region($('ovUpdate'),ov.update||'',function(){
    return ov.update?el('div',{class:'banner info'},el('div',null,el('b',null,t('Kiosk Warden {0} er klar',ov.update))),el('a',{class:'btn',href:'/updates'},t('Se opdateringen'))):null;
  });
  watch(f);controls(f);events(f);now(f);shortcuts(f);days(f);
  if(screenState!==f.screen){screenState=f.screen;shot()}
});
"""

EN = {
    "Henter status…": "Fetching status…", "Skærmen nu": "The screen now", "Alt om skærmen": "Everything about the screen",
    "Fjernstyr": "Remote control", "Det, skærmen viser lige nu": "What the screen shows right now", "Henter billede…": "Fetching picture…",
    "Skærmen kan ikke styres herfra på denne maskine.": "The screen cannot be controlled from here on this machine.",
    "Genindlæs siden": "Reload page", "Reserven overtager": "The standby is taking over", "Reserven giver tilbage": "The standby is handing back",
    "Reserven afprøves": "The standby is being tested", "Reserven arbejder": "The standby is working",
    "Stop reserven nu": "Stop the standby now",
    "Vi ved ikke, om reserven kører": "We do not know whether the standby is running", "Det kan ikke læses lige nu for: {0}.": "It cannot be read right now for: {0}.",
    "Reserven stoppede, da maskinen genstartede": "The standby stopped when this machine restarted",
    "Den starter ikke igen af sig selv. Du skal selv overtage igen.": "It does not start again by itself. You have to take over again.",
    "Reserven er holdt, men intet kører her": "The standby is held, but nothing is running here",
    "Hovedserveren må starte sine egne igen.": "The main server may start its own again.",
    "Hovedserveren er ved at komme tilbage": "The main server is coming back", "Hovedserveren er på vej tilbage": "The main server is coming back",
    "Den henter selv tingene om lidt, så lad reserven køre.": "It takes things back by itself in a moment, so let the standby run.",
    "Reserven er holdt": "The standby is held", "Den bliver ved med at køre her, også når hovedserveren kommer igen.": "It keeps running here, also when the main server comes back.",
    "Reserven kører, men ikke alt virker": "The standby is running, but not everything works",
    "Hovedserveren svarer, men dens tjenester er døde": "The main server answers, but its services are dead", "hovedserveren": "the main server",
    "Ingen af dem har svaret siden {0}. Sluk {1} på knappen, så låses Overtag op.": "None of them has answered since {0}. Switch off {1} with its button to unlock Take over.",
    "Hovedserveren svarer ikke lige nu": "The main server is not answering right now",
    "Det kan være netværket eller en genstart. Reserven tager først over, når du trykker.": "It may be the network or a restart. The standby only takes over when you press.",
    "Apps kan ikke startes eller stoppes lige nu.": "Apps cannot be started or stopped right now.",
    "Holdt i gang her": "Kept running here", "Holdt, men intet kører": "Held, but nothing is running",
    "Ukendt, om den kører": "Unknown whether it runs", "Stoppet af en genstart": "Stopped by a restart",
    "Hovedserveren svarer, mens reserven kører. De to må ikke arbejde oven i hinanden.": "The main server is answering while the standby runs. The two must not work on top of each other.",
    "Tryk på kontakten herunder for at tænde den": "Use the switch below to turn it on", "Den viser {0}": "It shows {0}",
    
    "Lige nu: {0}": "Right now: {0}", "Følg med": "Follow along", "Reservens seneste handling gik ikke igennem": "The standby's last action did not complete",
    "Se, hvor den stoppede.": "See where it stopped.", "Se reserven": "See the standby", "Skærmen har en fejl": "The screen has a fault",
    "Browseren kører ikke.": "The browser is not running.", "Siden på skærmen svarer ikke, som den skal.": "The page on the screen is not responding properly.",
    "Find fejlen": "Find the fault", "Reserven har taget over": "The standby has taken over",
    "Hovedserveren er væk, og denne maskine kører i stedet. Giv tilbage, før hovedserveren starter igen.": "The main server is gone and this machine is running instead. Hand back before the main server starts again.",
    "Hovedserveren svarer ikke": "The main server is not answering",
    "Den holdt op med at svare {0}. Reserven tager først over, når du trykker.": "It stopped answering {0}. The standby only takes over when you press.",
    "Reserven tager først over, når du trykker.": "The standby only takes over when you press.",
    "Vi ved ikke, om hovedserveren kører": "We do not know whether the main server is running",
    "Vagtposten, der holder øje med den, har ikke meldt noget for nylig. Skærmen her kører som normalt.": "The watcher that keeps an eye on it has not reported recently. The screen here runs as normal.",
    "Reserven er ikke klar": "The standby is not ready",
    "Alt kører lige nu, men reserven kan ikke tage helt over, hvis hovedserveren går ned.": "Everything runs now, but the standby cannot fully take over if the main server goes down.",
    "Se hvad der mangler": "See what is missing", "1 ting kræver noget af dig": "1 thing needs you", "{0} ting kræver noget af dig": "{0} things need you",
    "Se apps": "See apps", "Se tjenester": "See services", "Vi ved ikke, om alt kører": "We do not know whether everything runs",
    "Der er ikke kommet en frisk melding fra skærmen endnu.": "No fresh report has come from the screen yet.",
    "Apps og tjenester svarer ikke lige nu: {0}": "Apps and services are not answering right now: {0}", "Se maskinen": "See the machine",
    "Skærmen er slukket": "The screen is off", "Skærmen er tændt": "The screen is on", "Skærmsiden virker": "The screen page works",
    "hovedserveren svarer": "the main server is answering", "reserven kan tage over": "the standby can take over", "og": "and",
    "Alt kører, som det skal": "Everything runs as it should", "Skærmen er slukket, og alt er i orden": "The screen is off and all is well",
    "Skærmen kører, som den skal": "The screen runs as it should",
    "Tændt": "On", "Tændt i {0} dage": "Up for {0} days", "Tændt i {0} timer": "Up for {0} hours", "Tændt i {0} min.": "Up for {0} min",
    "Skærm": "Screen", "Browseren kører ikke": "The browser is not running", "Siden har en fejl": "The page has a fault", "Slukket": "Off",
    "Tændt og viser {0}": "On, showing {0}", "Ukendt tilstand": "Unknown state", "Apps": "Apps", "Henter…": "Loading…", "Ikke sat op": "Not set up",
    "Serverdelen opdaterer sig selv": "The server part is updating itself", "Svarer ikke lige nu": "Not answering right now",
    "Docker kører ikke": "Docker is not running", "Ingen apps endnu": "No apps yet", "{0} kører": "{0} running",
    "{0} venter som reserve": "{0} waiting as standby", "{0} kræver noget af dig": "{0} need you",
    "Reserve": "Standby", "Reserven svarer ikke": "The standby is not answering", "Reserven har overtaget": "The standby has taken over",
    "Ikke klar": "Not ready", "Klar": "Ready", "Ukendt": "Unknown", "Kører samtidig med hovedserveren": "Running at the same time as the main server",
    "Kører 1 ting lige nu": "Running 1 thing right now", "Kører {0} ting lige nu": "Running {0} things right now", "Ikke klar. {0}": "Not ready. {0}",
    "Hovedserveren overvåges ikke": "The main server is not watched",
    "Venter, til vi ved, om hovedserveren kører": "Waiting until we know whether the main server runs",
    "Klar. Venter på, at du trykker": "Ready. Waiting for you to press", "Klar til at tage over, 1 ting": "Ready to take over, 1 thing",
    "Dommer, enig": "Witness, agrees", "Dommer, uenig": "Witness, disagrees", "Dommer, i tvivl": "Witness, in doubt",
    "Sat forkert op": "Set up wrongly",
    "Klar til at tage over, {0} ting": "Ready to take over, {0} things", "Denne maskine": "This machine", "{0} er enig": "{0} agrees",
    "hørt {0}": "heard {0}", "intet svar siden {0}": "no answer since {0}", "intet svar": "no answer",
    "sidste melding {0}": "last report {0}", "ingen melding": "no report", "Hovedserver": "Main server", "Svarer": "Answering",
    "Svarer ikke": "Not answering", "Skærmbilledet kan ikke hentes lige nu.": "The screen picture cannot be fetched right now.",
    "billede fra {0}": "picture from {0}", "Lysstyrke": "Brightness", "Lydstyrke": "Volume", "Siden genindlæses": "The page is reloading",
    "Skærmen skifter til {0}": "The screen switches to {0}", "Viser": "Showing",
    "Skærmstørrelsen blev rettet": "The screen size was corrected", "Siden blev vækket": "The page was woken",
    "Siden blev genindlæst": "The page was reloaded", "Browseren blev genstartet": "The browser was restarted",
    "Browseren blev startet igen": "The browser was started again", "Offlinesiden blev vist": "The offline page was shown",
    "Skærmsystemet blev genstartet": "The display system was restarted", "Gendannelsen mislykkedes": "The recovery failed",
    "Skærmen blev gendannet": "The screen was recovered", "Skærmsiden virker igen": "The screen page works again",
    "Skærmsiden fejlede": "The screen page failed", "Browseren startede": "The browser started", "Browseren stoppede": "The browser stopped",
    "Skærmen tændte": "The screen turned on", "Skærmen slukkede": "The screen turned off",
    "Reserven tog over": "The standby took over", "Overtagelsen mislykkedes": "The takeover failed", "Reserven gav tilbage": "The standby handed back",
    "Tilbagegivelsen mislykkedes": "The handback failed", "Reserven blev afprøvet": "The standby was tested",
    "Prøven af reserven mislykkedes": "The standby test failed", "Senest sket": "Latest events", "Fejlfinding": "Troubleshooting",
    "Intet at melde det sidste døgn.": "Nothing to report in the last day.", "Processor": "Processor",
    "Processor det sidste stykke tid": "Processor over the last while", "Hukommelse": "Memory", "{0} fri": "{0} free", "Disk": "Disk",
    "Temperatur": "Temperature", "Adresse": "Address", "Kopiér adressen": "Copy the address", "Maskinen lige nu": "The machine right now",
    "Detaljer": "Details", "Genveje": "Shortcuts", "{0} min.": "{0} min", "{0} timer": "{0} hours", "Kiosken": "The kiosk",
    "Ikke målt": "Not measured", "Fejl i {0}": "Fault for {0}", "Ingen fejl, {0} ikke målt": "No faults, {0} not measured",
    "Ingen fejl": "No faults", "Slukket i {0}": "Off for {0}", "Tændt hele tiden, der er målt": "On the whole measured time",
    "Nu": "Now", "Det sidste døgn": "The last 24 hours", "Grafer": "Graphs", "Kiosk Warden svarer ikke lige nu.": "Kiosk Warden is not answering right now.",
    "Kiosk Warden {0} er klar": "Kiosk Warden {0} is ready", "Se opdateringen": "See the update",
}
