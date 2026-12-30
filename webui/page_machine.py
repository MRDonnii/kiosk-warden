#!/usr/bin/env python3
"""Maskine (/machine): how the machine is doing now and over time, its disks and services,
and restart and power off. The graphs come from charts.py; the rest is filled by JS from the
shared store. Without the root helper or Docker only what exists is shown."""

import sys

import charts
import ui_charts
from ui_base import icon


def graphs(ctx):
    sv = ctx.sv
    wanted = ctx.extra.get("chart_range")
    wanted = wanted if wanted in charts.RANGE else charts.DEFAULT_RANGE
    charts._L.lang = "en" if ctx.conf.get("UI_LANGUAGE", "en") == "en" else "da"
    try:
        pane = sv.chart_pane(wanted, ctx.conf)
    except Exception as exc:  # a broken history file must never take the page down
        print(f"charts: {exc}", file=sys.stderr)
        pane = '<div class="kg-empty" style="height:120px">Graferne kunne ikke vises lige nu.</div>'
    return f'<div id="grafer">{charts.render_panel(wanted, pane)}</div>'


def render(ctx):
    power = (f'<button type="button" class="btn big" id="mcReboot">{icon("refresh")}<span>Genstart maskinen</span></button>'
             f'<button type="button" class="btn big danger" id="mcOff">{icon("power")}<span>Sluk</span></button>')
    head = ('<header class="verdict"><div><h1><span id="mcMark" class="mark" hidden></span><span id="mcTitle">Henter oplysninger om maskinen…</span></h1>'
            f'<p id="mcText"></p></div><div class="actions">{power}</div></header>')
    return (head + '<div id="mcPower"></div><div id="mcNote"></div><div id="mcGauges"></div>' + graphs(ctx)
            + '<div id="srv-machine"></div>'
            '<div class="two"><div id="srv-services"></div><div><div id="mcUsb"></div><div id="mcAbout"></div></div></div>'
            '<div id="mcJobs"></div><noscript><p>Siden kræver JavaScript.</p></noscript>')


CSS = ui_charts.CSS + r"""
#mcGauges .g .spark{margin-top:6px}
#srv-services,#srv-machine,#grafer{scroll-margin-top:72px}
.mc-svc{grid-template-columns:minmax(0,1fr) auto auto}
.mc-svc .state{font-size:13px;min-width:86px}
.mc-acts{display:flex;gap:4px;justify-content:flex-end;align-items:center}
.mc-acts>.spacer{width:40px}
.mc-acts>.btn:first-child{min-width:104px}
.mc-group{margin:14px 0 2px;font-size:12px;color:var(--ink2)}
.mc-bar{display:flex;height:14px;border-radius:4px;overflow:hidden;background:var(--sunk);margin:14px 0 8px}
.mc-bar i{background:var(--accent)}
.mc-bar i.warn{background:var(--warn)}.mc-bar i.bad{background:var(--bad)}
.mc-legend{display:flex;gap:4px 18px;flex-wrap:wrap;font-size:13px;color:var(--ink2);margin-bottom:6px}
.mc-more summary{cursor:pointer;min-height:44px;display:flex;align-items:center;font-weight:600;font-size:13.5px}
.mc-ports{width:100%;border-collapse:collapse;font-size:13px}
.mc-ports td{padding:5px 2px;border-bottom:1px solid var(--line)}
.mc-jobs{display:grid;gap:8px;padding-top:12px}
.mc-log{grid-template-columns:10px minmax(0,1fr) auto}
.mc-log small{display:block;color:var(--ink2);font-size:12.5px;overflow-wrap:anywhere}
.mc-kv{grid-template-columns:120px minmax(0,1fr) auto}
.mc-kv>:nth-child(2){overflow-wrap:anywhere}
@media (max-width:860px){
 .mc-svc{grid-template-columns:minmax(0,1fr) auto}
 .mc-svc>.mc-acts{grid-column:1/-1;justify-content:flex-start;flex-wrap:wrap}
 .mc-acts>.spacer{display:none}
 .mc-kv{grid-template-columns:96px minmax(0,1fr) auto}
}
"""

JS = ui_charts.JS + r"""
var $=function(id){return document.getElementById(id)};
if(!$('mcGauges'))return;
var list=function(v){return Array.isArray(v)?v:[]};
var say=KW.say;
var latest=null,hw=null,hwBusy=false,hwError='',working={},power=null,anchored=false;

function helperOk(){return !!(latest&&latest.server&&latest.server.ok)}
function diskOf(d){
  var sv=d.server,ov=d.overview&&d.overview.stats||{};
  if(sv&&sv.ok&&sv.disk&&sv.disk.total&&sv.disk.free!=null)return {total:sv.disk.total,free:sv.disk.free,min:sv.disk.min_free||null};
  if(ov.disk_total&&ov.disk_free!=null)return {total:ov.disk_total,free:ov.disk_free,min:null};
  return null;
}
function uptime(s){
  var d=Math.floor(s/86400),h=Math.floor(s/3600);
  return d>1?t('{0} dage',d):h>1?t('{0} timer',h):t('{0} min.',Math.max(1,Math.round(s/60)));
}
function services(d){
  var sv=d.server||{};
  return list(sv.services).map(function(s){return [s,'service']}).concat(list(sv.user_services).map(function(s){return [s,'user_service']}));
}

/* ---------- the sentence ---------- */
function judge(d){
  var ov=d.overview&&d.overview.stats,sv=d.server;
  if(!ov)return d.error?['unk',t('Vi ved ikke, hvordan maskinen har det'),d.error]:['',t('Henter oplysninger om maskinen…'),''];
  if(d.error)return ['unk',t('Vi har mistet forbindelsen'),t('Det viste er det seneste, vi så. Siden prøver selv igen.')];
  var disk=diskOf(d),bad=[],facts=[];
  if(disk&&(disk.min?disk.free<disk.min:disk.free/disk.total<0.05))bad.push(t('Disken er næsten fuld: {0} fri.',KW.size(disk.free)));
  else if(disk)facts.push(t('{0} fri plads',KW.size(disk.free)));
  if(ov.temp!=null&&ov.temp>=85)bad.push(t('Den er meget varm: {0} °C.',KW.num(ov.temp,0)));
  else if(ov.temp!=null)facts.push(t('{0} °C',KW.num(ov.temp,0)));
  if(ov.ram!=null&&ov.ram>=95)bad.push(t('Hukommelsen er næsten brugt op.'));
  var failed=services(d).filter(function(x){return x[0].active==='failed'}).map(function(x){return x[0].name||x[0].unit});
  if(failed.length)bad.push(t('Stoppet med fejl: {0}.',failed.join(', ')));
  if(sv&&sv.ok&&sv.docker&&sv.docker.installed!==false&&!sv.docker.ok)bad.push(t('Docker kører ikke.'));
  if(ov.uptime_s!=null)facts.push(t('tændt i {0}',uptime(ov.uptime_s)));
  var text=facts.join(', ');
  text=text?text.charAt(0).toUpperCase()+text.slice(1).replace(/\.$/,'')+'.':'';
  if(bad.length)return ['warn',t('Maskinen kræver noget af dig'),bad.join(' ')];
  if(ov.ram==null||!disk)return ['unk',t('Vi ved ikke, om alt er i orden'),t('Der mangler målinger lige nu.')];
  if(sv&&!sv.ok&&!sv.setup&&!sv.updating)return ['unk',t('Vi ved ikke, om alt er i orden'),t('Tjenesterne svarer ikke lige nu: {0}',say(sv.error||''))];
  return ['ok',t('Maskinen har det godt'),text];
}
function sentence(d){
  var v=judge(d),mark=$('mcMark');
  mark.hidden=!v[0];
  KW.region(mark,v[0]||'none',function(){return v[0]?KW.shape(v[0]):null});
  $('mcTitle').textContent=v[1];$('mcText').textContent=v[2];
}

/* ---------- restart and power off ---------- */
function powerAsk(what){
  var sv=latest&&latest.server||{},res=sv.reserve,off=what==='shutdown';
  var running=list(res&&res.items).some(function(i){return i.running})||!!(res&&res.run&&res.run.state==='running');
  var busy=list(sv.jobs).some(function(j){return j.state==='running'||j.state==='queued'});
  var text=off?t('Skærmen og alt, der kører på maskinen, stopper. Den skal tændes på knappen igen.'):t('Skærmen og alt, der kører på maskinen, stopper og starter igen. Det tager et par minutter.');
  if(running)text+=' '+t('Reserven kører her. Den stopper og starter ikke af sig selv bagefter.');
  if(busy)text+=' '+t('En installation eller opdatering er i gang og bliver afbrudt.');
  KW.confirm({title:off?t('Sluk maskinen?'):t('Genstart maskinen?'),text:text,button:off?t('Sluk maskinen'):t('Genstart maskinen'),danger:true,
    check:off?t('Ja, jeg kan tænde den på knappen igen'):running?t('Ja, også selv om reserven stopper'):null}).then(function(ok){
    if(!ok)return;
    KW.post('/action',new URLSearchParams({do:what})).then(function(r){
      if(!r||r.ok===false)throw new Error(say(r&&r.error||'Det lykkedes ikke.'));
      power={what:what,at:Date.now(),down:false};
      showPower();KW.store.refresh();
    }).catch(function(e){KW.toast(e.message,'bad')});
  });
}
function showPower(){
  var d=latest;
  if(power&&d){
    if(d.error&&d.at>power.at)power.down=true;
    else if(power.down&&!d.error&&power.what==='reboot'){power=null;KW.toast(t('Maskinen er startet igen'))}
  }
  var slow=power&&!power.down&&Date.now()-power.at>90000;
  var off=power&&power.what==='shutdown';
  KW.region($('mcPower'),power?[power.what,power.down,slow]:'none',function(){
    if(!power)return null;
    var title=slow?t('Maskinen svarer stadig'):off?t('Maskinen slukker'):t('Maskinen genstarter');
    var text=slow?(off?t('Det ser ikke ud til, at den er ved at slukke. Prøv igen, eller sluk den fra en terminal.'):t('Det ser ikke ud til, at genstarten er begyndt. Prøv igen, eller genstart den fra en terminal.'))
      :off?t('Den skal tændes på knappen igen.'):t('Siden kommer igen af sig selv om et par minutter.');
    return el('div',{class:'banner '+(slow?'warn':'info'),role:'status'},KW.shape(slow?'warn':'act'),el('div',null,el('b',null,title),el('div',{class:'small'},text)));
  });
  $('mcReboot').disabled=$('mcOff').disabled=!!power&&!slow;
}
$('mcReboot').addEventListener('click',function(){powerAsk('reboot')});
$('mcOff').addEventListener('click',function(){powerAsk('shutdown')});

/* ---------- now ---------- */
function gauges(d){
  var ov=d.overview&&d.overview.stats,samples=list(d.overview&&d.overview.samples),box=$('mcGauges');
  if(!ov){KW.region(box,'none',function(){return null});return}
  var series=function(k){return samples.map(function(s){return s[k]}).filter(function(v){return typeof v==='number'})};
  var cpu=list(d.overview.cpu),ram=series('ram'),temp=series('cpu_temp'),net=series('network_kbps');
  KW.region(box,[ov.cpu,ov.ram,ov.temp,cpu.slice(-1),net.slice(-1),!!d.error],function(){
    var g=function(name,value,unit,values,max){
      return el('div',{class:'g'},el('span',{class:'muted small'},name),el('div',{class:'n'},value,unit?el('em',null,unit):null),
        values.length>1?KW.spark(values,{max:max,label:t('{0} det seneste stykke tid',name)}):null);
    };
    var out=[g(t('Processor'),ov.cpu==null?'–':KW.num(ov.cpu,0),ov.cpu==null?'':'%',cpu,100),
      g(t('Hukommelse'),ov.ram==null?'–':KW.num(ov.ram,0),ov.ram==null?'':'%',ram,100)];
    if(ov.temp!=null)out.push(g(t('Temperatur'),KW.num(ov.temp,0),'°C',temp,100));
    if(net.length){var p=KW.size(net[net.length-1]*1024).split(' ');out.push(g(t('Netværk'),p[0],p[1]+'/s',net,null))}
    var grid=el('div',{class:'gauges'},out);
    if(out.length<4)grid.style.gridTemplateColumns='repeat('+out.length+',minmax(0,1fr))';
    return grid;
  });
}

/* ---------- disks ---------- */
function mounts(node){
  var own=list(node.mountpoints).concat(node.mountpoint?[node.mountpoint]:[]).filter(Boolean);
  return list(node.children).reduce(function(all,c){return all.concat(mounts(c))},own).filter(function(m,i,a){return !/^\/(snap|boot)\b/.test(m)&&m.charAt(0)==='/'&&a.indexOf(m)===i});
}
function disks(d){
  var disk=diskOf(d),sv=d.server||{},real=list(hw&&hw.disks).filter(function(x){return !x.type||x.type==='disk'}).filter(function(x){return !/^(loop|zram|ram)/.test(x.name||'')});
  var docker=sv.ok&&sv.docker&&sv.docker.ok;
  KW.region($('srv-machine'),[disk&&[KW.size(disk.free),KW.size(disk.total),disk.min],real,docker,working.clean],function(){
    if(!disk&&!real.length)return null;
    var out=[];
    if(disk){
      var used=Math.max(0,Math.min(100,100-disk.free/disk.total*100));
      var level=(disk.min?disk.free<disk.min:used>95)?'bad':(disk.min?disk.free<disk.min*2:used>85)?'warn':'';
      out.push(el('div',{class:'mc-bar',role:'meter','aria-valuemin':'0','aria-valuemax':'100','aria-valuenow':Math.round(used),'aria-label':t('Plads på disken')},el('i',{class:level||null,style:'width:'+used.toFixed(1)+'%'})));
      out.push(el('div',{class:'mc-legend'},el('span',null,t('{0} brugt af {1}',KW.size(disk.total-disk.free),KW.size(disk.total))),el('b',null,t('{0} fri',KW.size(disk.free))),
        disk.min?el('span',null,t('Der holdes mindst {0} fri til apps og opdateringer',KW.size(disk.min))):null));
    }
    if(real.length)out.push(el('ul',{class:'rows'},real.map(function(x){
      var where=mounts(x);
      var name=String(x.model||x.name||'').trim()||t('Disk');
      return el('li',{class:'r'},el('div',{class:'who'},el('div',null,el('b',null,name+(x.tran==='usb'?' (USB)':'')),
        el('small',null,[x.name&&x.name!==name?x.name:'',where.length?t('bruges til {0}',where.join(', ')):t('ikke i brug')].filter(Boolean).join(' · ')))),
        el('b',{class:'small'},KW.size(x.size!=null?x.size:x.total)));
    })));
    var clean=docker?el('button',{type:'button',class:'btn quiet',disabled:!!working.clean,onclick:cleanUp},KW.icon('trash'),working.clean?t('Rydder op…'):t('Ryd op i gamle programpakker')):null;
    return KW.section(t('Plads på disken'),{action:clean},out);
  });
}
function act(key,body,okText){
  working[key]=true;paint();
  return KW.post('/api/server/action',body).then(function(r){
    if(!r||!r.ok)throw new Error(say(r&&r.error||'Det lykkedes ikke.'));
    var failed=list(r.failed)[0];
    if(failed)throw new Error(say(failed.error||'Det lykkedes ikke.'));
    KW.toast(okText);
  }).catch(function(e){KW.toast(e.message,'bad')}).then(function(){delete working[key];KW.store.refresh();paint()});
}
function cleanUp(){
  KW.confirm({title:t('Ryd op nu?'),text:t('Programpakker, som ingen app bruger, slettes. De hentes igen, hvis de skal bruges.'),button:t('Ryd op')}).then(function(ok){
    if(ok)act('clean',{do:'images',verb:'clean'},t('Der er ryddet op.'));
  });
}

/* ---------- services ---------- */
function state(s){
  if(s.active==='active')return ['ok',t('Kører')];
  if(s.active==='failed')return ['bad',t('Fejlet')];
  if(/activating|reloading|deactivating/.test(s.active||''))return ['warn',s.active==='deactivating'?t('Stopper…'):t('Starter…')];
  if(s.active==='inactive')return ['off',t('Stoppet')];
  return ['unk',t('Ukendt')];
}
function webUrl(s){
  var port=parseInt(s.web_port,10);
  return port>0&&port<65536?location.protocol+'//'+location.hostname+':'+port+'/':null;
}
function verb(s,kind,v){
  var name=say(s.name||s.unit),self=s.unit==='kiosk-webui.service';
  var q=v==='restart'?{title:t('Genstart {0}?',name),text:self?t('Det er den side, du ser nu. Den er væk et øjeblik.'):t('Det, der bruger tjenesten, er væk et øjeblik.'),button:t('Genstart')}
    :v==='stop'?{title:t('Stop {0}?',name),text:t('Det, der bruger tjenesten, holder op med at virke, indtil du starter den igen.'),button:t('Stop'),danger:true}:null;
  (q?KW.confirm(q):Promise.resolve(true)).then(function(ok){
    if(ok)act(s.unit,{do:kind,verb:v,name:s.unit},v==='start'?t('{0} er startet.',name):v==='stop'?t('{0} stoppes.',name):t('{0} genstartes.',name));
  });
}
function serviceRow(s,kind,lost){
  var name=say(s.name||s.unit),st=state(s),on=s.active==='active',busy=working[s.unit],url=on&&webUrl(s);
  var drop=[];
  if(on&&s.stop)drop.push(el('button',{type:'button',role:'menuitem',disabled:!!busy||lost,onclick:function(){verb(s,kind,'stop')}},KW.icon('player-stop'),t('Stop')));
  if(url)drop.push(el('a',{role:'menuitem',href:url,target:'_blank',rel:'noopener'},KW.icon('external-link'),t('Åbn siden')));
  return el('li',{class:'r mc-svc','data-unit':s.unit},
    el('div',{class:'who'},el('div',null,el('b',null,name),name!==s.unit?el('small',null,s.unit):null)),
    KW.state(st[0],st[1]),
    el('div',{class:'mc-acts'},
      el('button',{type:'button',class:'btn',disabled:!!busy||lost,onclick:function(){verb(s,kind,on?'restart':'start')}},busy?t('Arbejder…'):on?t('Genstart'):t('Start')),
      el('button',{type:'button',class:'btn quiet',disabled:lost,'aria-label':t('Log for {0}',name),onclick:function(){KW.log(kind,s.unit,t('Log for {0}',name))}},t('Log')),
      drop.length?el('span',{class:'menu end'},el('button',{type:'button',class:'iconbtn','data-menu-toggle':true,'aria-expanded':'false','aria-label':t('Flere handlinger for {0}',name)},KW.icon('dots')),el('div',{class:'drop',role:'menu'},drop))
        :el('span',{class:'spacer'})));
}
function serviceBox(d){
  var box=$('srv-services'),sv=d.server;
  if(box.querySelector('.menu[data-open]'))return;
  var machine=list(sv&&sv.services),own=list(sv&&sv.user_services),lost=!!d.error;
  KW.region(box,sv?[machine,own,working,lost,sv.ok]:'none',function(){
    if(!sv)return null;
    var group=function(title,rows,kind){
      return rows.length?[el('h3',{class:'mc-group'},title),el('ul',{class:'rows'},rows.map(function(s){return serviceRow(s,kind,lost)}))]:null;
    };
    return KW.section(t('Tjenester'),null,group(t('Maskinens'),machine,'service'),group(t('Skærmens'),own,'user_service'),
      !machine.length&&!own.length?el('p',{class:'muted',style:'padding:14px 2px'},t('Ingen tjenester at vise.')):null);
  });
}

/* ---------- what is plugged in, and about the machine ---------- */
function loadHw(force){
  if(hwBusy||!helperOk()||hw&&!force)return;
  hwBusy=true;
  KW.get('/api/server/hardware').then(function(r){
    if(r.ok){hw=r;hwError=''}else hwError=say(r.error||'Det lykkedes ikke.');
  },function(e){hwError=e.message}).then(function(){hwBusy=false;if(force&&!hwError)KW.toast(t('Oplysningerne er hentet igen'));paint()});
}
function usedBy(path,d){
  return list(d.server&&d.server.apps).filter(function(a){return list(a.devices).indexOf(path)>=0}).map(function(a){return a.name||a.id}).join(', ');
}
function usbBox(d){
  var serial=list(hw&&hw.usb),other=list(hw&&hw.usb_devices).filter(function(n){return !/root hub/i.test(n)});
  var apps=serial.map(function(u){return usedBy(u.path,d)});
  KW.region($('mcUsb'),hw?[serial,other,apps]:'none',function(){
    if(!hw)return null;
    var row=function(name,sub){return el('li',{class:'r'},el('div',{class:'who'},KW.icon('usb'),el('div',null,el('b',null,name),sub?el('small',null,sub):null)))};
    var rows=serial.map(function(u,i){return row(u.name||u.path,[apps[i]?t('Bruges af {0}',apps[i]):'',u.path].filter(Boolean).join(' · '))})
      .concat(other.map(function(n){return row(n||t('Ukendt enhed'))}));
    return KW.section(t('Tilsluttet USB'),null,rows.length?el('ul',{class:'rows'},rows):el('p',{class:'muted',style:'padding:14px 2px'},t('Intet er tilsluttet.')));
  });
}
function aboutBox(d){
  var sv=d.server||{},ov=d.overview||{},s=ov.stats||{},dock=sv.docker,ports=list(hw&&hw.ports);
  var box=$('mcAbout'),open=!!box.querySelector('details[open]');
  KW.region(box,[hw&&[hw.os,hw.kernel,ports],dock&&[dock.installed,dock.ok],sv.version,ov.version,ov.update,s.ip,s.uptime_s!=null&&uptime(s.uptime_s),hwError],function(){
    var row=function(name,value,action){return value?el('li',{class:'r mc-kv'},el('span',null,name),el('span',{class:'muted'},value),action||el('span')):null};
    var rows=[
      row(t('System'),hw&&String(hw.os||'')),
      row(t('Kerne'),hw&&String(hw.kernel||'')),
      row('Kiosk Warden',ov.version?String(ov.version)+(ov.update?' · '+t('ny version klar'):''):'',el('a',{class:'btn quiet',href:'/updates'},t('Opdateringer'))),
      row(t('Serverdelen'),sv.ok?t('Version {0}',sv.version):''),
      row('Docker',dock?(dock.installed===false?t('Ikke installeret'):dock.ok?t('Kører'):t('Kører ikke')):''),
      row(t('Adresse'),s.ip&&s.ip!=='?'?s.ip:'',el('button',{type:'button',class:'iconbtn','aria-label':t('Kopiér adressen'),onclick:function(){KW.copy(s.ip)}},KW.icon('copy'))),
      row(t('Tændt i'),s.uptime_s!=null?uptime(s.uptime_s):'')];
    var more=hw&&ports.length?el('details',{class:'mc-more',open:open},el('summary',null,t('Porte i brug ({0})',ports.length)),
      el('table',{class:'mc-ports'},el('tbody',null,ports.map(function(p){return el('tr',null,el('td',{class:'mono'},String(p.port)+(p.proto?'/'+p.proto:'')),el('td',null,p.process||t('ukendt program')))})))):null;
    var again=hw||hwError?el('button',{type:'button',class:'btn quiet',onclick:function(){loadHw(true)}},KW.icon('refresh'),t('Hent igen')):null;
    return KW.section(t('Om maskinen'),{action:again},hwError?el('p',{class:'msg error'},hwError):null,el('ul',{class:'rows'},rows),more);
  });
}

/* ---------- what needs saying, and the latest jobs ---------- */
function note(d){
  var sv=d.server;
  KW.region($('mcNote'),sv?[sv.ok,sv.setup,sv.reason,sv.helper_old]:'none',function(){
    if(sv&&sv.ok&&sv.helper_old)return el('div',{class:'banner info'},KW.shape('off'),el('div',null,el('b',null,t('Serverdelen venter på en opdatering')),
      el('div',{class:'small'},el('a',{href:'/updates'},t('Opdater den under Opdateringer')))));
    if(!sv||sv.ok)return null;
    if(!sv.setup)return null;
    return [el('div',{class:'banner info'},KW.shape('off'),el('div',null,el('b',null,sv.reason==='old'?t('Serverdelen skal opdateres'):t('Serverdelen er ikke sat op')),
        el('div',{class:'small'},t('Diske, USB, porte og maskinens tjenester kan ikke vises, før denne kommando er kørt i en terminal på maskinen.')))),
      el('div',{class:'cmd',style:'margin-bottom:28px'},el('code',null,sv.setup),el('button',{type:'button',class:'btn',onclick:function(){KW.copy(sv.setup)}},KW.icon('copy'),t('Kopiér')))];
  });
}
var JOB_STATE={queued:'Venter på tur',running:'I gang',ok:'Færdig',failed:'Fejlet'};
function jobsBox(d){
  var sv=d.server||{},apps=list(sv.apps);
  var jobs=list(sv.jobs).slice().sort(function(a,b){return (b.started||0)-(a.started||0)}).slice(0,8);
  var name=function(j){var a=apps.filter(function(x){return x.id===j.app})[0];return a?a.name||a.id:j.app};
  KW.region($('mcJobs'),sv.ok?[jobs,apps.length]:'none',function(){
    if(!sv.ok||!jobs.length&&!(sv.docker&&sv.docker.installed!==false))return null;
    var live=jobs.filter(function(j){return j.state==='running'||j.state==='queued'}),done=jobs.filter(function(j){return live.indexOf(j)<0});
    return KW.section(t('Seneste opgaver'),null,
      live.length?el('div',{class:'mc-jobs'},live.map(function(j){return KW.job(j,name(j))})):null,
      done.length?el('ul',{class:'rows'},done.map(function(j){
        var title=KW.jobTitle(j,name(j));
        return el('li',{class:'r mc-log'},KW.shape(j.state==='ok'?'ok':'bad'),
          el('div',null,title,el('small',null,[KW.clock(j.started),t(JOB_STATE[j.state]||'Ukendt'),j.state==='failed'?say(j.error):''].filter(Boolean).join(' · '))),
          el('button',{type:'button',class:'btn quiet','aria-label':t('Log for {0}',title),onclick:function(){KW.log('job',j.id,t('Log for {0}',name(j)))}},t('Log')));
      })):!live.length?el('p',{class:'muted',style:'padding:14px 2px'},t('Ingen opgaver endnu.')):null);
  });
}

function paint(){
  var d=latest;
  if(!d)return;
  sentence(d);showPower();note(d);gauges(d);disks(d);serviceBox(d);usbBox(d);aboutBox(d);jobsBox(d);
}
KW.store.on(function(d){
  latest=d;
  loadHw();
  paint();
  /* The sections arrive with the data, so an address with an anchor is followed afterwards. */
  if(!anchored&&d.server){
    anchored=true;
    var target=location.hash&&$(location.hash.slice(1));
    if(target)target.scrollIntoView();
  }
});
"""

EN = {
    "Browseren på skærmen": "The browser on the screen", "Styring fra Home Assistant": "Control from Home Assistant",
    "Målinger til Home Assistant": "Readings for Home Assistant", "Vagt for skærm og browser": "Watchdog for screen and browser",
    "Sundhedstjek": "Health check", "Zigbee-reserven": "The Zigbee standby", "RustDesk (fjernskærm)": "RustDesk (remote screen)",
    "Glances (målinger)": "Glances (readings)",
    "Maskine": "Machine", "Henter oplysninger om maskinen…": "Fetching information about the machine…", "Siden kræver JavaScript.": "This page needs JavaScript.",
    "Genstart maskinen": "Restart the machine", "Sluk": "Power off", "Graferne kunne ikke vises lige nu.": "The graphs cannot be shown right now.",
    "Peg eller tryk på en graf for at se værdierne": "Point at or tap a graph to see the values",
    "{0} dage": "{0} days", "{0} timer": "{0} hours", "{0} min.": "{0} min",
    "Vi ved ikke, hvordan maskinen har det": "We do not know how the machine is doing", "Vi har mistet forbindelsen": "We lost the connection",
    "Det viste er det seneste, vi så. Siden prøver selv igen.": "What you see is the last we saw. The page tries again by itself.",
    "Disken er næsten fuld: {0} fri.": "The disk is almost full: {0} free.", "{0} fri plads": "{0} of free space",
    "Den er meget varm: {0} °C.": "It is very hot: {0} °C.", "{0} °C": "{0} °C", "Hukommelsen er næsten brugt op.": "The memory is almost used up.",
    "Stoppet med fejl: {0}.": "Stopped with an error: {0}.", "Docker kører ikke.": "Docker is not running.", "tændt i {0}": "on for {0}",
    "Maskinen kræver noget af dig": "The machine needs you", "Vi ved ikke, om alt er i orden": "We do not know whether all is well",
    "Der mangler målinger lige nu.": "Measurements are missing right now.", "Tjenesterne svarer ikke lige nu: {0}": "The services are not answering right now: {0}",
    "Maskinen har det godt": "The machine is fine",
    "Skærmen og alt, der kører på maskinen, stopper. Den skal tændes på knappen igen.": "The screen and everything running on the machine stops. It has to be turned on again with its button.",
    "Skærmen og alt, der kører på maskinen, stopper og starter igen. Det tager et par minutter.": "The screen and everything running on the machine stops and starts again. It takes a couple of minutes.",
    "Reserven kører her. Den stopper og starter ikke af sig selv bagefter.": "The standby is running here. It stops and does not start again by itself.",
    "En installation eller opdatering er i gang og bliver afbrudt.": "An installation or update is under way and will be interrupted.",
    "Sluk maskinen?": "Power off the machine?", "Genstart maskinen?": "Restart the machine?", "Sluk maskinen": "Power off the machine",
    "Ja, jeg kan tænde den på knappen igen": "Yes, I can turn it on again with its button", "Ja, også selv om reserven stopper": "Yes, even though the standby stops",
    "Maskinen er startet igen": "The machine is back", "Maskinen svarer stadig": "The machine is still answering",
    "Maskinen slukker": "The machine is powering off", "Maskinen genstarter": "The machine is restarting",
    "Det ser ikke ud til, at den er ved at slukke. Prøv igen, eller sluk den fra en terminal.": "It does not seem to be powering off. Try again, or power it off from a terminal.",
    "Det ser ikke ud til, at genstarten er begyndt. Prøv igen, eller genstart den fra en terminal.": "The restart does not seem to have begun. Try again, or restart it from a terminal.",
    "Den skal tændes på knappen igen.": "It has to be turned on again with its button.",
    "Siden kommer igen af sig selv om et par minutter.": "The page comes back by itself in a couple of minutes.",
    "{0} det seneste stykke tid": "{0} over the last while", "Processor": "Processor", "Hukommelse": "Memory", "Temperatur": "Temperature", "Netværk": "Network",
    "Disk": "Disk", "Plads på disken": "Space on the disk", "{0} brugt af {1}": "{0} used of {1}", "{0} fri": "{0} free",
    "Der holdes mindst {0} fri til apps og opdateringer": "At least {0} is kept free for apps and updates",
    "bruges til {0}": "used for {0}", "ikke i brug": "not in use", "Rydder op…": "Cleaning up…", "Ryd op i gamle programpakker": "Clean up old program images",
    "Ryd op nu?": "Clean up now?", "Programpakker, som ingen app bruger, slettes. De hentes igen, hvis de skal bruges.": "Images no app uses are deleted. They are downloaded again if needed.",
    "Ryd op": "Clean up", "Der er ryddet op.": "Cleaned up.",
    "Kører": "Running", "Fejlet": "Failed", "Stopper…": "Stopping…", "Starter…": "Starting…", "Stoppet": "Stopped", "Ukendt": "Unknown",
    "Genstart {0}?": "Restart {0}?", "Det er den side, du ser nu. Den er væk et øjeblik.": "This is the page you are looking at. It is gone for a moment.",
    "Det, der bruger tjenesten, er væk et øjeblik.": "Whatever uses the service is gone for a moment.", "Genstart": "Restart",
    "Stop {0}?": "Stop {0}?", "Det, der bruger tjenesten, holder op med at virke, indtil du starter den igen.": "Whatever uses the service stops working until you start it again.",
    "Stop": "Stop", "{0} er startet.": "{0} has been started.", "{0} stoppes.": "Stopping {0}.", "{0} genstartes.": "Restarting {0}.",
    "Åbn siden": "Open its page", "Arbejder…": "Working…", "Start": "Start", "Log": "Log", "Flere handlinger for {0}": "More actions for {0}",
    "Tjenester": "Services", "Maskinens": "The machine's", "Skærmens": "The screen's", "Ingen tjenester at vise.": "No services to show.",
    "Oplysningerne er hentet igen": "The information has been fetched again", "Bruges af {0}": "Used by {0}", "Ukendt enhed": "Unknown device",
    "Tilsluttet USB": "Plugged in over USB", "Intet er tilsluttet.": "Nothing is plugged in.",
    "System": "System", "Kerne": "Kernel", "ny version klar": "new version ready", "Opdateringer": "Updates", "Serverdelen": "Server part",
    "Version {0}": "Version {0}", "Ikke installeret": "Not installed", "Kører ikke": "Not running", "Adresse": "Address", "Kopiér adressen": "Copy the address",
    "Tændt i": "On for", "Porte i brug ({0})": "Ports in use ({0})", "ukendt program": "unknown program", "Om maskinen": "About the machine",
    "Serverdelen venter på en opdatering": "The server part is waiting for an update", "Opdater den under Opdateringer": "Update it under Updates",
    "Serverdelen skal opdateres": "The server part needs an update", "Serverdelen er ikke sat op": "The server part is not set up",
    "Diske, USB, porte og maskinens tjenester kan ikke vises, før denne kommando er kørt i en terminal på maskinen.": "Disks, USB, ports and the machine's services cannot be shown until this command has been run in a terminal on the machine.",
    "Venter på tur": "Waiting its turn", "I gang": "Working", "Færdig": "Done", "Seneste opgaver": "Latest tasks", "Ingen opgaver endnu.": "No tasks yet.",
    # what the root helper answers (scripts/machine-root.py)
    "Tjenesten må ikke stoppes herfra": "The service must not be stopped from here",
    "Tjenesten må ikke stoppes herfra.": "The service must not be stopped from here.",
    "Docker må ikke genstartes eller stoppes nu, fordi den låste container {0} kører og ville stoppe": "Docker must not be restarted or stopped now because the locked container {0} is running and would stop",
    "Docker må ikke genstartes eller stoppes nu, fordi reserven {0} kører og ville stoppe": "Docker must not be restarted or stopped now because the standby {0} is running and would stop",
    "Ukendt handling": "Unknown action", "Tjenesten kunne ikke udføre det.": "The service could not do it.",
}
