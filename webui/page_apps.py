#!/usr/bin/env python3
"""Apps (/apps): everything that runs beside the screen. One dense list of the Docker apps,
the containers that were there already and the web pages without Docker, then saved data and
clean-up. All of it comes from /api/server; every change is a fixed verb on /api/server/action.
"""

from ui_base import verdict

SEARCH = [("/apps#butik", "Tilføj app", "installér ny app katalog butik")]


def render(ctx):
    return (
        f'<div id="apVerdict">{verdict("", "Henter apps…")}</div>'
        '<div id="apNotes"></div>'
        '<div id="apBar" hidden><div class="tabs" id="apFilters" role="group" aria-label="Vis"></div>'
        '<input class="field" type="search" id="apFind" placeholder="Søg efter en app…" aria-label="Søg efter en app" hidden></div>'
        '<div id="apList" hidden><div class="ap-head" aria-hidden="true"><span>App</span><span>Tilstand</span>'
        '<span>Start</span><span>Forbrug</span><span></span></div><ul class="rows" id="apRows"></ul>'
        '<p class="muted ap-none" id="apNone" hidden>Ingen apps passer.</p></div>'
        '<div id="apMore"></div>'
        '<noscript><p>Siden kræver JavaScript.</p></noscript>'
    )


CSS = r"""
#apBar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;justify-content:space-between;margin-bottom:12px}
#apBar .tabs{margin:0}
#apFind{max-width:260px}
.ap-head,.ap-row{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr) 100px 100px 340px;gap:4px 14px;align-items:center}
.ap-head{min-height:30px;border-top:2px solid var(--ink);border-bottom:1px solid var(--line);font-size:12px;color:var(--ink2);padding:0 2px}
.ap-row{min-height:54px;padding:8px 2px;border-bottom:1px solid var(--line)}
.ap-row .state{align-items:flex-start;min-width:0}
.ap-row .state .st{margin-top:5px}
.ap-row .state small{display:block;color:var(--ink2);font-size:12.5px}
.ap-mode,.ap-use{font-size:13px;color:var(--ink2)}
.ap-use b{display:block;font-weight:400;white-space:nowrap}
.ap-acts{display:flex;gap:6px;justify-content:flex-end;align-items:center;flex-wrap:wrap}
.ap-acts .locked{border:0;padding:0}
.ap-row>.job{grid-column:1/-1;margin:2px 0 0}
.drop button.ap-red{color:var(--bad)}
.ap-acts .drop button{white-space:normal}
.ap-acts .drop{width:max-content;max-width:min(300px,calc(100vw - 32px))}
.menu.up>.drop{top:auto;bottom:calc(100% + 6px)}
.ap-none{padding:16px 2px}
#apMore{margin-top:34px}
.ap-clean{display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap;padding:12px 2px;border-bottom:1px solid var(--line)}
.ap-clean p{flex:1 1 260px;color:var(--ink2);font-size:13px}
.ap-cat{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:8px}
.ap-cat button{display:flex;gap:12px;align-items:flex-start;text-align:left;border:1px solid var(--line);border-radius:8px;background:var(--panel);padding:12px;min-height:64px}
.ap-cat button:hover{border-color:var(--accent)}
.ap-cat b,.ap-cat small{display:block}
.ap-cat small{color:var(--ink2);font-size:12.5px}
.ap-stepbar{display:flex;gap:4px;flex-wrap:wrap;margin:0 0 6px;padding:0;list-style:none}
.ap-stepbar button{display:flex;align-items:center;gap:7px;min-height:36px;padding:0 10px;border:0;border-bottom:3px solid var(--line);background:transparent;color:var(--ink2);font-weight:600;font-size:13px}
.ap-stepbar button[aria-current="step"]{border-bottom-color:var(--accent);color:var(--ink)}
.ap-stepbar button:disabled{cursor:default}
.ap-form h3{margin:18px 0 4px}
.ap-form p.hint{font-size:12.5px;color:var(--ink2);margin:2px 0 6px}
.ap-form .field{max-width:none}
.ap-line{display:grid;gap:8px;align-items:center;margin-bottom:8px;grid-template-columns:minmax(0,1fr) minmax(0,1fr) auto}
.ap-line.p{grid-template-columns:minmax(0,1fr) 14px minmax(0,1fr) 82px 44px}
.ap-line.f{grid-template-columns:minmax(0,1fr) minmax(0,1.3fr) auto 44px}
.ap-line.e{grid-template-columns:minmax(0,1fr) minmax(0,1fr) 44px}
.ap-ro,.ap-usb label{display:flex;gap:8px;align-items:center;min-height:44px}
.ap-ro{white-space:nowrap}
.ap-usb small{display:block;color:var(--ink2);font-size:12px;overflow-wrap:anywhere}
.ap-form details{margin-top:18px;border-top:1px solid var(--line)}
.ap-form summary{min-height:44px;display:flex;align-items:center;gap:8px;cursor:pointer;font-weight:600}
.ap-two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 14px}
.ap-sum{margin:0}
.ap-sum div{display:grid;grid-template-columns:150px minmax(0,1fr);gap:10px;padding:8px 0;border-bottom:1px solid var(--line)}
.ap-sum dt{color:var(--ink2)}
.ap-sum dd{margin:0;overflow-wrap:anywhere}
.ap-item{display:flex;gap:10px;align-items:center;justify-content:space-between;flex-wrap:wrap;padding:8px 0;border-bottom:1px solid var(--line)}
.ap-item>div{flex:1 1 180px;min-width:0;overflow-wrap:anywhere}
.ap-item small{display:block;color:var(--ink2);font-size:12.5px}
@media (max-width:1300px){
 .ap-head{display:none}
 #apRows{border-top:2px solid var(--ink)}
 .ap-row{grid-template-columns:minmax(0,1fr) auto;gap:6px 10px;padding:12px 0}
 .ap-row>.who{grid-column:1}
 .ap-row>.state{grid-column:2;grid-row:1;justify-self:end;max-width:44vw;font-size:13px}
 .ap-row>.ap-mode{grid-column:1;padding-left:44px}
 .ap-row>.ap-use{grid-column:2;justify-self:end;text-align:right}
 .ap-use b{display:inline}
 .ap-use b+b::before{content:" · "}
 .ap-acts{grid-column:1/-1;justify-content:flex-start;padding-left:44px}
 .ap-acts .menu{margin-left:auto}
}
@media (max-width:860px){
 #apFind{max-width:none}
 .ap-acts{padding-left:0}
 .ap-line.p{grid-template-columns:minmax(0,1fr) 14px minmax(0,1fr)}
 .ap-line.p>select{grid-column:1}
 .ap-line.p>.iconbtn{grid-column:3;justify-self:end}
 .ap-line.f,.ap-line.e{grid-template-columns:minmax(0,1fr) 44px}
 .ap-line.f>:nth-child(2),.ap-line.e>:nth-child(2){grid-column:1}
 .ap-line.f>.iconbtn,.ap-line.e>.iconbtn{grid-column:2;grid-row:1}
 .ap-two,.ap-sum div{grid-template-columns:minmax(0,1fr);gap:0}
 .ap-stepbar button{padding:0 6px}
}
"""

JS = r"""
var $=function(id){return document.getElementById(id)};
var S={d:null,err:'',stats:{},pending:{},filter:'all',find:'',was:{},shop:false};
var seen={};try{seen=JSON.parse(localStorage.getItem('kw-srv-seen')||'{}')||{}}catch(e){}

function list(v){return Array.isArray(v)?v:[]}
function ok(){return !!(S.d&&S.d.ok)}
function apps(){return ok()?list(S.d.apps):[]}
function jobs(){return ok()?list(S.d.jobs):[]}
function dock(){return (ok()&&S.d.docker)||{}}
function byId(id){return apps().filter(function(a){return a.id===id})[0]}
function appName(id){var a=byId(id);return a?(a.name||a.id):String(id||'')}
function containerOf(id){return list(dock().items).filter(function(c){return c.name===id&&c.app===id})[0]}
function reserveApp(a){var r=S.d&&S.d.reserve;return a.mode==='standby'||list(r&&r.items).some(function(i){return i.kind==='app'&&i.id===a.id})}
function busyState(j){return j.state==='running'||j.state==='queued'}
/* The newest job of an app, when it is still under way or failed and not dismissed. */
function jobFor(id){
  var mine=jobs().filter(function(j){return j.app===id}).sort(function(a,b){return (b.started||0)-(a.started||0)});
  var j=mine.filter(busyState)[0]||mine[0];
  return j&&(busyState(j)||(j.state==='failed'&&!seen[j.id]))?j:null;
}
function dismiss(j){seen[j.id]=1;try{localStorage.setItem('kw-srv-seen',JSON.stringify(seen))}catch(e){}render()}

/* ---------- talking to the machine ---------- */
function act(body){
  return KW.post('/api/server/action',body).then(function(r){
    if(!r||!r.ok)throw new Error(t((r&&r.error)||'Det lykkedes ikke.'));
    return r;
  });
}
function run(key,body,done){
  S.pending[key]=1;render();
  function end(){delete S.pending[key];render();KW.store.refresh()}
  return act(body).then(function(r){
    var failed=list(r.failed);
    if(failed.length)KW.toast(failed.map(function(x){return (x.image||x.id||'')+': '+t(x.error||'Det lykkedes ikke.')}).join(' · '),'bad');
    else KW.toast(r.job?t('Startet. Du kan følge med her på siden.'):(typeof done==='function'?done(r):done)||t('Færdig.'));
    end();return r;
  },function(e){KW.toast(e.message,'bad');end();return null});
}
function ask(q){return q?KW.confirm(q):Promise.resolve(true)}
var DONE={start:'{0} er startet.',stop:'{0} er stoppet.',restart:'{0} er genstartet.',remove:'{0} er fjernet. Dens data er gemt.',
  autostart:'{0} starter nu selv med maskinen.',manual:'{0} starter ikke længere selv.'};
function said(verb,name){return DONE[verb]?t(DONE[verb],name):null}
function restartQuestion(name){return {title:t('Genstart {0}?',name),text:t('Det, der bruger tjenesten, er væk et øjeblik.'),button:t('Genstart')}}
function stopQuestion(name){return {title:t('Stop {0}?',name),text:t('Det, der bruger tjenesten, holder op med at virke, indtil du starter den igen.'),button:t('Stop'),danger:true}}

function appVerb(a,verb){
  var name=a.name||a.id,q=null,reserve=reserveApp(a);
  if(verb==='stop')q={title:t('Stop {0}?',name),text:t('Appen stopper og starter ikke selv igen, før du trykker Start.'),button:t('Stop'),danger:true};
  if(verb==='restart')q=restartQuestion(name);
  if(verb==='update')q={title:t('Opdatér {0}?',name),text:t('Den nyeste udgave hentes og startes. Appen er væk et øjeblik. Virker den nye udgave ikke, kommer den gamle tilbage af sig selv.'),button:t('Opdatér')};
  if(verb==='remove')q={title:t('Fjern {0}?',name),text:t('Appen stoppes og fjernes. Dens data gemmes, så du kan hente dem eller slette dem senere under Gemte data.'),button:t('Fjern'),check:t('Ja, fjern appen'),danger:true};
  if(reserve&&(verb==='start'||verb==='restart'))q={title:verb==='start'?t('Start {0} alene, uden reserven?',name):t('Genstart {0}?',name),
    text:t('Den er en del af reserven og skal normalt kun startes fra siden Reserve. Kører den to steder samtidig, kan de forstyrre hinanden.'),
    button:verb==='start'?t('Start alligevel'):t('Genstart'),check:t('Jeg ved, at hovedserveren er nede'),danger:true};
  ask(q).then(function(yes){if(yes)run('a:'+a.id,{do:'app',verb:verb,name:a.id},said(verb,name))});
}
function containerVerb(c,verb){
  var q=verb==='restart'?restartQuestion(c.name):verb==='stop'?stopQuestion(c.name):null;
  ask(q).then(function(yes){if(yes)run('c:'+c.name,{do:'docker',verb:verb,name:c.name},said(verb,c.name))});
}
function serviceVerb(s,kind,verb){
  var name=s.name||s.unit,q=verb==='restart'?restartQuestion(name):verb==='stop'?stopQuestion(name):null;
  ask(q).then(function(yes){if(yes)run('s:'+s.unit,{do:kind,verb:verb,name:s.unit},said(verb,name))});
}

/* ---------- what each row is ---------- */
function crashed(code){return !!code&&[0,137,143].indexOf(Number(code))<0}
/* [shape, words] for a container state; `wanted` = it should be running by itself. */
function containerState(state,c,wanted){
  if(!dock().ok)return ['unk','Ukendt'];
  if(state==='running'){
    if(c&&c.health==='unhealthy')return ['warn','Kører, men svarer ikke rigtigt'];
    if(c&&c.health==='starting')return ['act','Starter op'];
    return ['ok','Kører'];
  }
  if(state==='restarting')return ['warn','Genstarter'];
  if(state==='paused')return ['warn','På pause'];
  if(state==='removing')return ['warn','Fjernes'];
  if(state==='dead')return ['bad','Fejlet'];
  if(state==='exited'&&c&&crashed(c.exit_code))return ['bad','Stoppet med fejl'];
  if(state==='exited'||state==='created')return wanted?['warn','Stoppet']:['off','Stoppet'];
  if(state==='missing')return wanted?['warn','Ikke oprettet']:['off','Ikke oprettet'];
  return ['unk','Ukendt'];
}
function restartsText(c){var n=c&&Number(c.restarts);return n>0?(n===1?t('genstartet 1 gang'):t('genstartet {0} gange',n)):''}
function webUrl(x){
  var port=parseInt(x&&x.web_port,10),path=String((x&&x.web_path)||'/');
  if(!(port>0&&port<65536))return null;
  if(!/^\/[^\s]*$/.test(path))path='/';
  return (x.web_https?'https:':location.protocol)+'//'+location.hostname+':'+port+path;
}
function portText(ports){return list(ports).map(function(p){return typeof p==='object'?p.host:p}).filter(Boolean).join(', ')}
function appRow(a){
  var c=containerOf(a.id),reserve=reserveApp(a),job=jobFor(a.id),name=a.name||a.id;
  var code=c&&c.exit_code!=null?c.exit_code:(/\((\d+)\)/.exec(a.status||'')||[])[1];
  var state=containerState(a.state,{health:c&&c.health,exit_code:code},a.mode==='always'&&!reserve);
  if(reserve&&state[0]==='off')state=['off','Venter som reserve'];
  if(a.conflict)state=['bad','Navnet er optaget'];
  var on=a.state==='running'||a.state==='restarting'||a.state==='paused';
  return {key:'a:'+a.id,kind:'app',order:a.order||0,name:name,sub:[a.image,a.web_port?t('port {0}',a.web_port):portText(a.ports)?t('port {0}',portText(a.ports)):''].filter(Boolean).join(' · '),
    state:state,note:[a.conflict?t('En anden container har samme navn'):'',restartsText(c)].filter(Boolean).join(' · '),
    mode:reserve?'Reserve':a.mode==='always'?'Starter selv':'Startes af dig',on:on,reserve:reserve,stat:a.id,job:job,a:a};
}
function containerRow(c){
  var on=c.state==='running'||c.state==='restarting'||c.state==='paused';
  return {key:'c:'+c.name,kind:'container',order:1e5,name:c.name,sub:[c.image,c.locked?t('Styres af en anden tjeneste'):t('Oprettet et andet sted'),portText(c.ports)?t('port {0}',portText(c.ports)):''].filter(Boolean).join(' · '),
    state:containerState(c.state,c,c.autostart),note:restartsText(c),mode:c.locked?'Låst':c.autostart?'Starter selv':'Startes af dig',on:on,stat:c.name,c:c};
}
function serviceRow(s,kind){
  var on=s.active==='active';
  var state=on?['ok','Kører']:s.active==='failed'?['bad','Fejlet']:/activating|reloading|deactivating/.test(s.active||'')?['act','Skifter']:s.active==='inactive'?['off','Stoppet']:['unk','Ukendt'];
  return {key:'s:'+s.unit,kind:'service',order:2e5,name:s.name||s.unit,sub:[s.unit,t('port {0}',s.web_port)].join(' · '),state:state,note:'',mode:'Uden Docker',on:on,s:s,sk:kind};
}
function rows(){
  if(!ok())return [];
  var out=apps().map(appRow);
  jobs().forEach(function(j){
    if(j.what!=='install'||byId(j.app)||out.some(function(r){return r.key==='j:'+j.app})||!jobFor(j.app))return;
    var job=jobFor(j.app);
    out.push({key:'j:'+j.app,kind:'pending',order:-1,name:j.app,sub:'',state:job.state==='failed'?['bad','Ikke installeret']:['act','Installeres'],note:'',mode:'',job:job});
  });
  list(dock().items).forEach(function(c){if(!c.app)out.push(containerRow(c))});
  list(S.d.services).forEach(function(s){if(s.web_port)out.push(serviceRow(s,'service'))});
  list(S.d.user_services).forEach(function(s){if(s.web_port)out.push(serviceRow(s,'user_service'))});
  return out.sort(function(a,b){return a.order-b.order||a.name.localeCompare(b.name)});
}

/* ---------- one row ---------- */
function button(label,icon,fn,cls,off){return el('button',{type:'button',class:'btn'+(cls?' '+cls:''),disabled:!!off,onclick:fn},icon?KW.icon(icon):null,label)}
function menu(name,items){
  var drop=el('div',{class:'drop'},items.filter(Boolean).map(function(i){
    return el('button',{type:'button',class:i.red?'ap-red':null,disabled:!!i.off,onclick:i.run},KW.icon(i.icon),i.label);
  }));
  var toggle=el('button',{type:'button',class:'iconbtn','data-menu-toggle':true,'aria-expanded':'false','aria-label':t('Flere handlinger for {0}',name)},KW.icon('dots'));
  var box=el('span',{class:'menu end'},toggle,drop);
  /* open upwards when there is no room below; runs before the frame's click handler shows it */
  toggle.addEventListener('click',function(){box.classList.toggle('up',toggle.getBoundingClientRect().bottom+items.length*46+90>window.innerHeight&&toggle.getBoundingClientRect().top>items.length*46+20)});
  return box;
}
function web(url,on){return on&&url?el('a',{class:'btn',href:url,target:'_blank',rel:'noopener'},KW.icon('external-link'),'WebUI'):null}
function logButton(kind,name,label){return button(t('Log'),null,function(){KW.log(kind,name,t('Log for {0}',label))},'quiet')}
function actions(r,off){
  if(r.kind==='pending')return [];
  if(r.kind==='service'){
    var s=r.s,name=r.name;
    return [web(webUrl(s),r.on),r.on?(s.stop?button(t('Stop'),'player-stop',function(){serviceVerb(s,r.sk,'stop')},'',off):null):button(t('Start'),'player-play',function(){serviceVerb(s,r.sk,'start')},'primary',off),
      logButton(r.sk,s.unit,name),r.on?menu(name,[{label:t('Genstart'),icon:'rotate-clockwise',off:off,run:function(){serviceVerb(s,r.sk,'restart')}}]):null];
  }
  if(r.kind==='container'){
    var c=r.c;
    if(c.locked)return [el('span',{class:'locked'},KW.icon('lock'),t('Kan ikke styres her'))];
    var no=off||!dock().ok;
    return [web(webUrl(c),r.on),r.on?button(t('Stop'),'player-stop',function(){containerVerb(c,'stop')},'',no):button(t('Start'),'player-play',function(){containerVerb(c,'start')},'primary',no),
      logButton('docker',c.name,c.name),
      menu(c.name,[r.on?{label:t('Genstart'),icon:'rotate-clockwise',off:no,run:function(){containerVerb(c,'restart')}}:null,
        c.autostart?{label:t('Start ikke selv'),icon:'player-stop',off:no,run:function(){containerVerb(c,'manual')}}
          :{label:t('Start selv med maskinen'),icon:'player-play',off:no,run:function(){containerVerb(c,'autostart')}},
        {label:t('Opsætning'),icon:'info-circle',run:function(){openContainer(c)}}])];
  }
  var a=r.a,label=r.name,busy=off||!!(r.job&&busyState(r.job))||!dock().ok,down=S.d.main_down===true;
  var main=r.reserve?el('a',{class:'btn',href:'/reserve'},t('Se reserven'))
    :r.on?button(t('Stop'),'player-stop',function(){appVerb(a,'stop')},'',busy)
    :button(t('Start'),'player-play',function(){appVerb(a,'start')},'primary',busy||!!a.conflict);
  var items=[];
  if(r.reserve&&r.on){
    items.push({label:t('Stop'),icon:'player-stop',off:busy,run:function(){appVerb(a,'stop')}});
    items.push({label:t('Genstart'),icon:'rotate-clockwise',off:busy||!down,run:function(){appVerb(a,'restart')}});
  }else if(r.reserve){
    items.push({label:down?t('Start alene'):t('Start alene (kun når hovedserveren er nede)'),icon:'player-play',off:busy||!down||!!a.conflict,run:function(){appVerb(a,'start')}});
  }else if(r.on)items.push({label:t('Genstart'),icon:'rotate-clockwise',off:busy,run:function(){appVerb(a,'restart')}});
  items.push({label:t('Opdatér'),icon:'download',off:busy,run:function(){appVerb(a,'update')}},
    {label:t('Backup og gendan'),icon:'archive',off:busy,run:function(){openBackups(a)}},
    {label:t('Redigér'),icon:'pencil',off:busy,run:function(){openEdit(a)}},
    {label:t('Fjern'),icon:'trash',red:true,off:busy,run:function(){appVerb(a,'remove')}});
  return [web(webUrl(a),r.on),main,logButton('docker',(containerOf(a.id)||{}).name||a.id,label),menu(label,items)];
}
function mark(name){return name.replace(/[^A-Za-z0-9ÆØÅæøå ]+/g,' ').trim().split(/\s+/).slice(0,2).map(function(w){return w.charAt(0)}).join('').toUpperCase()||'?'}
function usage(r){
  var s=r.on&&r.stat&&S.stats[r.stat];
  if(!s)return ['–'];
  var cpu=parseFloat(String(s.cpu||'').replace(',','.')),mem=/^\s*([0-9.]+)\s*([KMGT]?)i?B/i.exec(String(s.memory||''));
  var out=[];
  if(mem)out.push(KW.num(parseFloat(mem[1]),parseFloat(mem[1])<10?1:0)+' '+(mem[2].toUpperCase())+'B');
  if(isFinite(cpu))out.push(KW.num(cpu,1)+' % CPU');
  return out.length?out:['–'];
}
function useNodes(r){return usage(r).map(function(x){return el('b',null,x)})}
function build(r){
  var off=!!S.pending[r.key];
  return el('li',{class:'ap-row'},
    el('div',{class:'who'},el('span',{class:'mg','aria-hidden':'true'},mark(r.name)),el('div',null,el('b',null,r.name),el('small',null,r.sub))),
    el('span',{class:'state'},KW.shape(r.state[0]),el('span',null,t(r.state[1]),off?el('small',null,t('Arbejder…')):r.note?el('small',null,r.note):null)),
    el('span',{class:'ap-mode'},r.mode?t(r.mode):''),
    el('span',{class:'ap-use','data-use':r.stat||null,title:t('Hukommelse og processor')},useNodes(r)),
    el('div',{class:'ap-acts'},actions(r,off)),
    r.job?KW.job(r.job,r.name,{dismiss:function(){dismiss(r.job)}}):null);
}
/* Only a changed row is rebuilt, so an open menu and the focus stay put. */
function keyed(box,items){
  var old={};
  Array.prototype.forEach.call(box.children,function(c){old[c.dataset.key]=c});
  var prev=null;
  items.forEach(function(r){
    var sig=JSON.stringify([r,!!S.pending[r.key],ok()&&S.d.main_down,!!dock().ok]),node=old[r.key];
    delete old[r.key];
    if(!node||node.dataset.sig!==sig){
      var fresh=build(r);fresh.dataset.key=r.key;fresh.dataset.sig=sig;
      if(node)node.replaceWith(fresh);
      node=fresh;
    }
    var want=prev?prev.nextSibling:box.firstChild;
    if(want!==node)box.insertBefore(node,want);
    prev=node;
  });
  Object.keys(old).forEach(function(k){old[k].remove()});
}

/* ---------- filters and search ---------- */
var FILTERS=[['all','Alle',function(){return true}],['run','Kører',function(r){return !!r.on}],
  ['stop','Stoppet',function(r){return !r.on&&!r.reserve&&r.kind!=='pending'}],['reserve','Reserve',function(r){return !!r.reserve}]];
function filters(all){
  var bar=$('apFilters');
  if(!bar.firstChild)FILTERS.forEach(function(f){
    bar.appendChild(el('button',{type:'button','data-f':f[0],onclick:function(){S.filter=f[0];render()}}));
  });
  FILTERS.forEach(function(f,i){
    var b=bar.children[i],n=all.filter(f[2]).length;
    b.textContent=t(f[1])+' '+n;
    b.setAttribute('aria-pressed',String(S.filter===f[0]));
    b.hidden=f[0]==='reserve'&&!n;
    if(b.hidden&&S.filter===f[0])S.filter='all';
  });
}
$('apFind').addEventListener('input',function(){S.find=this.value.trim().toLowerCase();render()});

/* ---------- the sentence at the top ---------- */
function addButton(off){return el('button',{type:'button',class:'btn primary big',id:'apAdd',disabled:!!off,onclick:function(){openAdd()}},KW.icon('plus'),t('Tilføj app'))}
function retry(){return el('button',{type:'button',class:'btn big',onclick:function(){KW.store.refresh()}},KW.icon('refresh'),t('Prøv igen'))}
function sentence(all){
  var d=S.d;
  if(!d)return S.err?{kind:'unk',title:t('Vi ved ikke, hvad der kører'),text:S.err,actions:[retry()]}:{kind:'',title:t('Henter apps…')};
  if(!d.ok&&d.setup)return {kind:'off',title:d.reason==='old'?t('Serverdelen skal opdateres'):t('Apps er ikke sat op'),
    text:d.reason==='old'?t('Den del af Kiosk Warden, der styrer apps, er for gammel. Skærmen kører videre som før.'):t('Maskinen styrer kun skærmen. Den kan også køre små programmer, fx til dit smarte hjem.')};
  if(d.updating)return {kind:'act',title:t('Serverdelen opdaterer sig selv'),text:t('Det tager under et minut. Siden kommer frem af sig selv.')};
  if(!d.ok)return {kind:'unk',title:t('Maskinen svarer ikke lige nu'),text:t(d.error||''),actions:[retry()]};
  if(S.err)return {kind:'unk',title:t('Vi ved ikke, hvad der kører lige nu'),text:t('Det viste er det sidst kendte. {0}',S.err),actions:[retry()]};
  var docker=d.docker||{};
  if(docker.installed===false)return {kind:'off',title:t('Docker er ikke installeret'),text:t('Apps kan først bruges, når Docker er installeret på maskinen.'),actions:[retry()]};
  if(!docker.ok)return {kind:'bad',title:t('Docker kører ikke'),text:t('Ingen apps kan startes eller stoppes. Prøv at genstarte Docker under Maskine.'),
    actions:[el('a',{class:'btn big',href:'/machine'},t('Gå til Maskine'))]};
  var add=[addButton()];
  var bad=all.filter(function(r){return r.state[0]==='bad'||r.state[0]==='warn'||(r.job&&r.job.state==='failed')});
  var unknown=all.filter(function(r){return r.state[0]==='unk'});
  var running=all.filter(function(r){return r.on}).length,waiting=all.filter(function(r){return r.reserve&&!r.on}).length;
  if(bad.length)return {kind:bad.some(function(r){return r.state[0]==='bad'})?'bad':'warn',title:bad.length===1?t('{0} kræver opmærksomhed',bad[0].name):t('{0} apps kræver opmærksomhed',bad.length),
    text:(bad.length>1?bad.map(function(r){return r.name}).join(', ')+'. ':'')+(running===1?t('1 app kører.'):t('{0} apps kører.',running)),actions:add};
  if(unknown.length)return {kind:'unk',title:unknown.length===1?t('Tilstanden af {0} er ukendt',unknown[0].name):t('{0} apps har ukendt tilstand',unknown.length),actions:add};
  if(!all.length)return {kind:'off',title:t('Ingen apps endnu'),text:t('Tryk på Tilføj app for at vælge en fra listen.'),actions:add};
  var text=waiting?(waiting===1?t('1 venter som reserve og startes fra siden Reserve. Ingen har fejl.'):t('{0} venter som reserve og startes fra siden Reserve. Ingen har fejl.',waiting)):t('Ingen har fejl.');
  return {kind:running?'ok':'off',title:running?(running===1?t('1 app kører'):t('{0} apps kører',running)):t('Ingen apps kører'),text:text,actions:add};
}
function setupBox(d){
  if(!d||d.ok||!d.setup)return null;
  return el('div',{class:'empty'},el('h2',null,d.reason==='old'?t('Sådan opdaterer du serverdelen'):t('Sådan slår du apps til')),
    el('p',null,t('Kør denne kommando én gang i en terminal på maskinen. Den spørger om maskinens adgangskode. Resten af Kiosk Warden virker som før.')),
    el('div',{class:'cmd'},el('code',null,d.setup),el('button',{type:'button',class:'btn',onclick:function(){KW.copy(d.setup)}},KW.icon('copy'),t('Kopiér'))),
    el('button',{type:'button',class:'btn',onclick:function(){KW.store.refresh()}},KW.icon('refresh'),t('Tjek igen')));
}
function diskNote(){
  if(!ok())return null;
  var disk=S.d.disk||{},free=disk.free,min=disk.min_free||5e9;
  if(free==null)return el('div',{class:'banner warn'},KW.shape('unk'),el('div',null,t('Ledig plads på disken er ukendt.')));
  if(free>=min*2)return null;
  return el('div',{class:'banner '+(free<min?'bad':'warn')},KW.shape(free<min?'bad':'warn'),el('div',null,
    free<min?t('Kun {0} ledig. Nye apps og opdateringer venter, til der er over {1} ledig.',KW.size(free),KW.size(min)):t('Pladsen er ved at slippe op: {0} ledig.',KW.size(free))));
}

/* ---------- saved data and clean-up ---------- */
function savedRow(r){
  var name=String(r.name||''),app=String(r.app||name),a=byId(r.app),ready=!!a&&!a.running&&a.state!=='running';
  var info=[r.kind==='backup'?(r.backups===1?t('1 backup'):t('{0} backups',r.backups||0)):t('Appens data'),r.time?KW.clock(r.time):'',typeof r.size==='number'?KW.size(r.size):''].filter(Boolean).join(' · ');
  return el('li',{class:'r'},
    el('div',{class:'who'},el('div',null,el('b',null,app),el('small',null,info),
      r.kind==='data'&&!ready?el('small',null,t('Kan hentes tilbage, når appen er installeret og stoppet.')):null)),
    el('div',{class:'ap-acts'},
      r.kind==='data'?button(t('Hent tilbage'),'arrow-back-up',function(){
        ask({title:t('Hent data tilbage til {0}?',app),text:t('De nuværende data gemmes separat. Appen skal være installeret og stoppet.'),button:t('Hent tilbage'),check:t('Jeg vil skifte data')})
          .then(function(yes){if(yes)run('d:'+name,{do:'data',verb:'restore',name:name,app:r.app},t('Dataene er hentet tilbage.'))});
      },'',!ready||!!S.pending['d:'+name]):null,
      button(t('Slet for altid'),'trash',function(){
        ask({title:t('Slet data fra {0} for altid?',app),text:r.kind==='backup'?t('Alle backups af appen slettes. De kan ikke hentes tilbage bagefter.'):t('Dataene kan ikke hentes tilbage bagefter.'),
          button:t('Slet for altid'),check:t('Ja, slet dataene'),danger:true}).then(function(yes){if(yes)run('d:'+name,{do:'data',verb:'delete',name:name},t('Dataene er slettet.'))});
      },'danger quiet',!!S.pending['d:'+name])));
}
function more(){
  if(!ok())return null;
  var removed=list(S.d.removed),docker=dock();
  if(!docker.ok&&!removed.length)return null;
  return [removed.length?KW.section(t('Gemte data'),{note:t('Fra apps, der er fjernet. Gemmes, til du sletter dem.')},el('ul',{class:'rows'},removed.map(savedRow))):null,
    docker.ok?KW.section(t('Oprydning'),null,el('div',{class:'ap-clean'},
      el('p',null,t('Fjerner gamle appfiler, som ingen app bruger mere. Det giver plads. Data og indstillinger røres ikke.')),
      button(t('Ryd op'),'trash',function(){
        ask({title:t('Ryd op nu?'),text:t('Gamle appfiler, som ingen app bruger, slettes. De hentes igen, hvis de skal bruges.'),button:t('Ryd op')}).then(function(yes){
          if(yes)run('clean',{do:'images',verb:'clean'},function(r){var n=list(r.removed).length;return n===0?t('Der var intet at rydde op.'):n===1?t('1 gammel appfil er fjernet.'):t('{0} gamle appfiler er fjernet.',n)});
        });
      },'',!!S.pending.clean))):null];
}

/* ---------- drawing ---------- */
function render(){
  var d=S.d,all=rows();
  var v=sentence(all);
  KW.verdict($('apVerdict'),{kind:v.kind,title:v.title,text:v.text,actions:v.actions,key:[v.kind,v.title,v.text,(v.actions||[]).length]});
  KW.region($('apNotes'),[d&&d.ok,d&&d.reason,d&&d.setup,d&&d.ok&&d.disk],function(){return [setupBox(d),diskNote()]});
  filters(all);
  $('apBar').hidden=!all.length;
  $('apFind').hidden=all.length<=8&&!S.find;
  $('apList').hidden=!all.length;
  keyed($('apRows'),all);
  var test=FILTERS.filter(function(f){return f[0]===S.filter})[0][2],visible=0;
  Array.prototype.forEach.call($('apRows').children,function(li,i){
    var r=all[i],show=test(r)&&(!S.find||(r.name+' '+r.sub).toLowerCase().indexOf(S.find)>=0);
    li.hidden=!show;if(show)visible++;
  });
  $('apNone').hidden=!!visible;
  KW.region($('apMore'),[ok()&&d.removed,!!dock().ok,apps().map(function(a){return [a.id,a.state,a.name]}),Object.keys(S.pending)],more);
}
function notifyJobs(){
  var now={};
  jobs().forEach(function(j){
    if(S.was[j.id]&&j.state==='ok'&&j.warning)KW.toast(KW.jobTitle(j,appName(j.app))+': '+KW.say(j.warning),'bad');
    else if(S.was[j.id]&&j.state==='ok')KW.toast(t('{0}: færdig.',KW.jobTitle(j,appName(j.app))));
    if(S.was[j.id]&&j.state==='failed')KW.toast(t('{0}: mislykkedes. Læs hvorfor på listen.',KW.jobTitle(j,appName(j.app))),'bad');
    if(busyState(j))now[j.id]=1;
  });
  S.was=now;
}
var statTimer=0,statBusy=false;
function loadStats(){
  clearTimeout(statTimer);
  if(document.hidden||statBusy)return;
  var wanted=rows().some(function(r){return r.on&&r.stat});
  var next=function(){statBusy=false;statTimer=setTimeout(loadStats,10000)};
  if(!wanted){next();return}
  statBusy=true;
  KW.get('/api/server/stats').then(function(r){
    if(!r||r.ok===false)return;
    S.stats=r.stats&&typeof r.stats==='object'?r.stats:r;
    var all=rows();
    document.querySelectorAll('[data-use]').forEach(function(node){
      var row=all.filter(function(x){return x.stat===node.getAttribute('data-use')})[0];
      if(row){node.replaceChildren();KW.add(node,useNodes(row))}
    });
  },function(){S.stats={}}).then(next);
}
document.addEventListener('visibilitychange',function(){if(document.hidden)clearTimeout(statTimer);else loadStats()});

/* #butik opens "Tilføj app" (old address, and the search) */
function shop(){
  if(location.hash!=='#butik'||!S.d)return;
  if(!ok()||!dock().ok){if(!S.shop)KW.toast(t('Apps kan ikke tilføjes, før serverdelen og Docker virker.'),'bad');S.shop=true;return}
  S.shop=true;history.replaceState(null,'',location.pathname);openAdd();
}
window.addEventListener('hashchange',shop);

KW.store.on(function(data){
  var first=!S.d;
  S.d=data.server;S.err=data.error||'';
  notifyJobs();render();shop();
  if(first&&S.d)loadStats();
});

/* ---------- dialogs ---------- */
function openContainer(c){
  var line=function(k,v){return el('div',null,el('dt',null,k),el('dd',null,v||'–'))};
  KW.dialog({title:c.name,sub:t('Den var på maskinen i forvejen. Du kan styre den her, men dens opsætning ændres og opdateres dér, hvor den blev lavet.'),body:[
    el('dl',{class:'ap-sum'},line(t('Programpakke'),c.image),line(t('Tilstand'),t(containerState(c.state,c,c.autostart)[1])),
      line(t('Kører siden'),c.running&&c.started?KW.clock(c.started):''),line(t('Porte'),portText(c.ports)),
      line(t('Mapper'),list(c.folders).length?list(c.folders).map(function(f){return el('div',null,f.host+' → '+f.path+(f.ro?' ('+t('Kun læse')+')':''))}):t('Ingen mapper.')))]});
}
function openBackups(a){
  var name=a.name||a.id,box=el('div',null,el('p',{class:'muted'},t('Henter…')));
  var outside=list(a.folders).filter(function(f){return f.host}),none=outside.length>0&&outside.length===list(a.folders).length;
  var hosts=outside.map(function(f){return f.host}).join(', ');
  var note=outside.length?el('div',{class:'banner warn'},KW.shape('warn'),el('div',null,none?t('Alle appens data ligger i mapper på maskinen, som ikke kommer med i en backup: {0}',hosts):t('Disse mapper på maskinen kommer ikke med i backuppen: {0}',hosts))):null;
  var d=KW.dialog({title:t('Backup af {0}',name),sub:t('En backup er en kopi af appens data. De 3 nyeste gemmes på maskinen. Appen stopper kort, mens kopien tages.'),body:[note,box],
    foot:none?null:[button(t('Tag backup nu'),'archive',function(){d.close();run('a:'+a.id,{do:'app',verb:'backup',name:a.id})},'primary')]});
  KW.get('/api/server/backups?id='+encodeURIComponent(a.id)).then(function(r){
    if(!r.ok)throw new Error(t(r.error||'Det lykkedes ikke.'));
    var found=list(r.backups);
    box.replaceChildren();
    if(!found.length){box.appendChild(el('p',{class:'muted'},t('Der er ingen backup endnu.')));return}
    found.forEach(function(b){
      var file=String(b.file||''),when=b.time?KW.clock(b.time):file;
      box.appendChild(el('div',{class:'ap-item'},el('div',null,el('b',null,when),el('small',null,b.size!=null?KW.size(b.size):file)),
        button(t('Gendan'),'arrow-back-up',function(){
          ask({title:t('Gendan {0}?',name),text:t('Appen stoppes et øjeblik, og dens data skiftes ud med backuppen fra {0}. Det, der er sket siden, går tabt.',when),button:t('Gendan'),check:t('Ja, gendan backuppen'),danger:true})
            .then(function(yes){if(yes){d.close();run('a:'+a.id,{do:'app',verb:'restore',name:a.id,file:file})}});
        })));
    });
  }).catch(function(e){box.replaceChildren(el('div',{class:'msg error'},e.message))});
}

/* ---------- add and edit ---------- */
function envObject(env){
  if(Array.isArray(env)){var out={};env.forEach(function(e){if(e&&(e.key||e.name))out[e.key||e.name]=e.value!=null?e.value:(e['default']!=null?e['default']:'')});return out}
  return env&&typeof env==='object'?Object.assign({},env):{};
}
function copies(v){return list(v).map(function(x){return Object.assign({},x)})}
function freeId(base){var id=base,n=2;while(byId(id))id=base.slice(0,28)+'-'+n++;return id}
function slug(s){
  s=String(s||'').toLowerCase().replace(/æ/g,'ae').replace(/ø/g,'oe').replace(/å/g,'aa').replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'').slice(0,31).replace(/-+$/,'');
  return s.length>=2?s:(s+'-app').replace(/^-/,'');
}
function fromCatalog(c){
  return {catalog:c.id,id:freeId(String(c.id)),name:c.name||c.id,image:c.image||'',mode:c.mode||'always',network:c.network||'bridge',ports:copies(c.ports),folders:copies(c.folders),
    env:envObject(c.env),devices:[],memory_mb:c.memory_mb,web_port:c.web_port,web_path:c.web_path,user:c.user,order:c.order};
}
function openAdd(){
  if(!ok()||!dock().ok||document.querySelector('dialog.kw-dlg[open]:not(#kwFind)'))return;
  var box=el('div',{class:'ap-cat'},el('p',{class:'muted'},t('Henter…')));
  var d=KW.dialog({title:t('Tilføj app'),sub:t('Vælg en færdig app. Den er sat op på forhånd, så du kun skal tage stilling til få ting.'),body:[box],wide:true});
  var installed={};apps().forEach(function(a){if(a.catalog)installed[a.catalog]=1});
  function pick(spec){d.close();openForm(spec,false)}
  function custom(){
    if(S.d.allow_custom===false)return;
    box.appendChild(el('button',{type:'button',onclick:function(){pick({mode:'manual',network:'bridge',ports:[],folders:[],env:{},devices:[]})}},
      el('span',{class:'mg','aria-hidden':'true'},KW.icon('plus')),el('span',null,el('b',null,t('Egen app')),el('small',null,t('Til en app, der ikke står på listen. Du skal kende navnet på dens programpakke.')))));
  }
  KW.get('/api/server/catalog').then(function(r){
    if(!r.ok)throw new Error(t(r.error||'Det lykkedes ikke.'));
    box.replaceChildren();
    list(r.apps).forEach(function(c){
      box.appendChild(el('button',{type:'button',onclick:function(){pick(fromCatalog(c))}},el('span',{class:'mg','aria-hidden':'true'},mark(String(c.name||c.id))),
        el('span',null,el('b',null,String(c.name||c.id)),el('small',null,t(String(c.description||''))),installed[c.id]?el('small',{class:'t-ok'},t('Installeret')):null)));
    });
    custom();
    if(!box.firstChild)box.appendChild(el('p',{class:'muted'},t('Listen er tom.')));
  }).catch(function(e){box.replaceChildren(el('div',{class:'msg error'},e.message));custom()});
}
function openEdit(a){
  KW.get('/api/server/app?id='+encodeURIComponent(a.id)).then(function(r){
    if(!r.ok)throw new Error(t(r.error||'Det lykkedes ikke.'));
    var spec=r.app||{};
    openForm(Object.assign({},spec,{id:a.id,env:envObject(spec.env)}),true);
  }).catch(function(e){KW.toast(e.message,'bad')});
}

function input(type,value,props){
  var node=el('input',Object.assign({type:type,class:type==='checkbox'?null:'field'},props||{}));
  if(value!=null)node.value=String(value);
  return node;
}
function field(label,node,hint){return el('div',null,el('label',null,label,node),hint?el('p',{class:'hint'},hint):null)}
function lines(start,cls,make,addText){
  var box=el('div');
  function addLine(v){
    var line=el('div',{class:'ap-line '+cls});
    KW.add(line,make(v||{}),el('button',{type:'button',class:'iconbtn','aria-label':t('Fjern linjen'),onclick:function(){line.remove()}},KW.icon('trash')));
    box.appendChild(line);
    return line;
  }
  start.forEach(addLine);
  return {el:el('div',null,box,button(addText,'plus',function(){var f=addLine().querySelector('input');if(f)f.focus()},'quiet')),
    rows:function(){return Array.prototype.slice.call(box.children)}};
}
function val(line,k){var n=line.querySelector('[data-k="'+k+'"]');return n?(n.type==='checkbox'?n.checked:n.value.trim()):''}
var MODES=[['always','Starter selv','Kører altid, også efter at maskinen har været slukket.'],['manual','Startes af dig','Kører kun, når du trykker Start.'],
  ['standby','Kun som reserve','Står klar og startes først, når du overtager fra hovedserveren.']];
var MODE_WORD={always:'Starter selv',manual:'Startes af dig',standby:'Kun som reserve'};

/* A step-by-step form. New apps go through the steps in order; an existing app can jump between them and save anywhere. */
function openForm(spec,editing){
  var catalog=!!spec.catalog,step=0,idTouched=editing;
  var locked=editing&&list(S.d.reserve&&S.d.reserve.items).some(function(i){return i.kind==='app'&&i.id===spec.id});
  var err=el('div',{class:'msg error',role:'alert',hidden:true});
  var fName=input('text',spec.name,{maxlength:'60',autocomplete:'off'});
  var fId=input('text',spec.id,{maxlength:'31',autocomplete:'off',autocapitalize:'off',spellcheck:'false',readonly:editing});
  var fImage=input('text',spec.image,{autocomplete:'off',autocapitalize:'off',spellcheck:'false',placeholder:'ghcr.io/…/app:1.0'});
  var folderNote=el('p',{class:'hint'});
  function folderText(){folderNote.textContent=t('Gemmes på maskinen under /srv/kiosk-apps/{0}/ og kommer med i backup.',fId.value||'…')}
  fName.addEventListener('input',function(){if(!idTouched){fId.value=fName.value.trim()?freeId(slug(fName.value)):'';folderText()}});
  fId.addEventListener('input',function(){idTouched=true;folderText()});
  folderText();

  var group='ap-mode-'+Date.now();
  var modes=el('div',{role:'radiogroup','aria-label':t('Hvornår skal den køre?')},MODES.map(function(m){
    return el('label',{class:'choice'},el('input',{type:'radio',name:group,value:m[0],checked:(spec.mode||'always')===m[0],disabled:locked&&m[0]!=='standby'}),
      el('span',null,el('b',null,t(m[1])),el('small',null,t(m[2]))));
  }));
  function mode(){var n=modes.querySelector('input:checked');return n?n.value:'always'}

  var fNet=el('select',{class:'field'},el('option',{value:'bridge'},t('Eget netværk (anbefalet)')),el('option',{value:'host'},t('Samme netværk som maskinen')));
  fNet.value=spec.network==='host'?'host':'bridge';
  var ports=lines(copies(spec.ports),'p',function(p){
    var proto=el('select',{class:'field','data-k':'proto','aria-label':'TCP/UDP'},el('option',{value:'tcp'},'TCP'),el('option',{value:'udp'},'UDP'));
    proto.value=p.proto==='udp'?'udp':'tcp';
    return [input('number',p.host,{'data-k':'host',min:'1',max:'65535',inputmode:'numeric',placeholder:t('På maskinen'),'aria-label':t('Port på maskinen')}),
      el('span',{'aria-hidden':'true'},'→'),
      input('number',p.container,{'data-k':'container',min:'1',max:'65535',inputmode:'numeric',placeholder:t('I appen'),'aria-label':t('Port i appen'),readonly:catalog&&!!p.container}),proto];
  },t('Tilføj port'));
  var portNote=el('p',{class:'hint'});
  function syncNet(){
    var host=fNet.value==='host';
    ports.el.hidden=host;
    portNote.textContent=host?t('Appen bruger maskinens netværk direkte, så der skal ikke vælges porte.'):t('En port er det nummer, appen kan nås på, fx 8123. To apps kan ikke bruge samme nummer.');
  }
  fNet.addEventListener('change',syncNet);syncNet();

  var folders=lines(copies(spec.folders),'f',function(f){
    return [input('text',f.name,{'data-k':'name',placeholder:t('Navn, fx data'),'aria-label':t('Mappens navn'),autocapitalize:'off'}),
      input('text',f.path,{'data-k':'path',placeholder:t('Sti i appen, fx /data'),'aria-label':t('Sti i appen'),autocapitalize:'off'}),
      el('label',{class:'ap-ro'},el('input',{type:'checkbox','data-k':'ro',checked:!!f.ro}),t('Kun læse'))];
  },t('Tilføj mappe'));
  var env=lines(Object.keys(spec.env||{}).map(function(k){return {key:k,value:spec.env[k]}}),'e',function(e){
    var keep=editing&&!!e.key&&e.value===null,secret=keep||/pass|secret|token|key/i.test(e.key||'');
    return [input('text',e.key,{'data-k':'key',placeholder:t('Navn'),'aria-label':t('Indstillingens navn'),autocapitalize:'off',spellcheck:'false'}),
      input(secret?'password':'text',keep?'':e.value,{'data-k':'value','data-keep':keep?'1':null,placeholder:keep?t('Gemt. Lad stå tomt for at beholde'):t('Værdi'),'aria-label':t('Værdi'),autocomplete:'new-password'})];
  },t('Tilføj indstilling'));

  var usbBox=el('div',{class:'ap-usb'},el('p',{class:'hint'},t('Henter…'))),chosen=list(spec.devices).slice(),usbLoaded=false;
  function usb(path,label,missing){
    return el('label',null,el('input',{type:'checkbox',value:path,checked:chosen.indexOf(path)>=0}),
      el('span',null,label+(missing?' ('+t('ikke tilsluttet nu')+')':''),el('small',null,path)));
  }
  KW.get('/api/server/hardware').then(function(hw){
    if(!hw.ok)throw new Error(hw.error);
    var found={};usbBox.replaceChildren();
    list(hw.usb).forEach(function(u){var path=String(u.path||'');if(path&&!found[path]){found[path]=1;usbBox.appendChild(usb(path,String(u.name||path)))}});
    if(!usbBox.firstChild)usbBox.appendChild(el('p',{class:'hint'},t('Ingen USB-enheder fundet.')));
    chosen.forEach(function(p){if(!found[p]&&p!=='/dev/dri')usbBox.appendChild(usb(p,p,true))});
    usbBox.appendChild(usb('/dev/dri',t('Grafikkort (hurtigere video)')));
    usbLoaded=true;
  }).catch(function(){
    usbBox.replaceChildren(el('p',{class:'hint'},t('Kunne ikke hente listen over enheder.')));
    chosen.forEach(function(p){usbBox.appendChild(usb(p,p))});
    usbLoaded=true;
  });
  function devices(){
    if(!usbLoaded)return chosen;
    return Array.prototype.map.call(usbBox.querySelectorAll('input:checked'),function(c){return c.value});
  }

  var fMem=input('number',spec.memory_mb,{min:'16',inputmode:'numeric'}),fWebPort=input('number',spec.web_port,{min:'1',max:'65535',inputmode:'numeric'}),
    fWebPath=input('text',spec.web_path,{placeholder:'/',autocapitalize:'off'}),fUser=input('text',spec.user,{placeholder:'1000:1000',autocapitalize:'off'}),
    fOrder=input('number',spec.order,{inputmode:'numeric'});
  var advanced=el('details',null,el('summary',null,KW.icon('settings'),t('Avanceret')),el('div',{class:'ap-two'},
    field(t('Kort navn'),fId,t('Bruges i mapper og adresser. Små bogstaver, tal og bindestreg.')),field(t('Netværk'),fNet),
    field(t('Største hukommelse (MB)'),fMem,t('Tomt = ingen grænse.')),field(t('Port til appens webside'),fWebPort,t('Bruges af knappen WebUI.')),
    field(t('Sti på websiden'),fWebPath),field(t('Kør som bruger'),fUser,t('Fx 1000:1000. Tomt = appens eget valg.')),field(t('Rækkefølge'),fOrder,t('Lavest starter først.'))));

  var summary=el('dl',{class:'ap-sum'});
  var panes=[
    {title:'Om appen',node:el('div',null,field(t('Navn'),fName),
      catalog?(spec.image?el('p',{class:'hint'},t('Programpakke: {0}',spec.image)):null):field(t('Programpakke (Docker-image)'),fImage,t('Fx ghcr.io/navn/app:1.2. Spørg den, der laver appen, hvis du er i tvivl.')),
      el('h3',null,t('Hvornår skal den køre?')),locked?el('p',{class:'hint'},t('Appen er en del af reserven og skal blive ved med at være det.')):null,modes)},
    {title:'Adgang',node:el('div',null,el('h3',null,t('Porte')),portNote,ports.el,el('h3',null,t('USB-enheder')),el('p',{class:'hint'},t('Vælg de enheder, appen må bruge, fx en Zigbee-stick.')),usbBox)},
    {title:'Data',node:el('div',null,el('h3',null,t('Mapper til data')),folderNote,folders.el,el('h3',null,t('Indstillinger')),el('p',{class:'hint'},t('Værdier, appen skal have, fx en tidszone eller en adgangskode.')),env.el)},
    {title:editing?'Avanceret':'Tjek',node:el('div',null,editing?null:summary,advanced)}
  ];

  function int(v){var n=parseInt(v,10);return isFinite(n)?n:null}
  /* -> {spec} or {error,step} for the first thing that is wrong */
  function collect(){
    var out={id:fId.value.trim(),name:fName.value.trim(),mode:mode(),network:fNet.value,ports:[],folders:[],env:{},devices:devices(),memory_mb:int(fMem.value),web_port:int(fWebPort.value),
      web_path:fWebPath.value.trim()||null,user:fUser.value.trim()||null,order:int(fOrder.value)||0,catalog:spec.catalog||null,image:catalog?spec.image:fImage.value.trim()};
    var bad=null;
    function fail(at,text){if(!bad||at<bad.step)bad={error:text,step:at}}
    if(!out.name)fail(0,t('Skriv et navn.'));
    if(!catalog&&!out.image)fail(0,t('Skriv navnet på programpakken.'));
    else if(!catalog&&!/^[a-z0-9][a-z0-9._\/:@-]{0,250}$/i.test(out.image))fail(0,t('Navnet på programpakken ser forkert ud.'));
    var used={};
    if(out.network!=='host')ports.rows().forEach(function(line){
      var p={host:int(val(line,'host')),container:int(val(line,'container')),proto:val(line,'proto')||'tcp'};
      if(p.host==null&&p.container==null)return;
      if(!(p.host>0&&p.host<65536&&p.container>0&&p.container<65536)){fail(1,t('Porte skal være tal fra 1 til 65535.'));return}
      if(used[p.host+p.proto])fail(1,t('Port {0} er valgt to gange.',p.host));
      used[p.host+p.proto]=1;out.ports.push(p);
    });
    folders.rows().forEach(function(line){
      var f={name:val(line,'name'),path:val(line,'path'),ro:!!val(line,'ro')};
      if(!f.name&&!f.path)return;
      if(!/^[A-Za-z0-9][A-Za-z0-9._-]{0,60}$/.test(f.name))fail(2,t('Mappenavne må kun have bogstaver, tal, punktum og bindestreg.'));
      else if(f.path.charAt(0)!=='/')fail(2,t('Stien i appen skal starte med /.'));
      out.folders.push(f);
    });
    env.rows().forEach(function(line){
      var k=val(line,'key'),box=line.querySelector('[data-k="value"]');
      if(!k)return;
      if(!/^[A-Za-z_][A-Za-z0-9_]{0,100}$/.test(k)){fail(2,t('Navne på indstillinger må kun have bogstaver, tal og _.'));return}
      out.env[k]=(box.value===''&&box.getAttribute('data-keep'))?null:box.value;
    });
    /* the short name is made from the name; on a new app it sits under Avanceret on the last step */
    if(!editing&&out.name){
      if(!/^[a-z0-9][a-z0-9-]{1,30}$/.test(out.id))fail(3,t('Det korte navn må kun have små bogstaver, tal og bindestreg (2–31 tegn).'));
      else if(byId(out.id))fail(3,t('Der findes allerede en app med det korte navn.'));
    }
    if(bad){bad.spec=out;return bad}
    Object.keys(out).forEach(function(k){if(out[k]===null&&k!=='catalog')delete out[k]});
    return {spec:out};
  }
  function summarise(s){
    var line=function(k,v){return el('div',null,el('dt',null,k),el('dd',null,v||t('Ingen')))};
    summary.replaceChildren(line(t('Navn'),s.name),line(t('Programpakke'),s.image),line(t('Start'),t(MODE_WORD[s.mode])),
      line(t('Porte'),s.network==='host'?t('Samme netværk som maskinen'):s.ports.map(function(p){return p.host+' → '+p.container+'/'+p.proto}).join(', ')),
      line(t('USB-enheder'),s.devices.join(', ')),line(t('Mapper'),s.folders.map(function(f){return f.name+' → '+f.path}).join(', ')),
      line(t('Indstillinger'),Object.keys(s.env).join(', ')));
  }

  var bar=el('ol',{class:'ap-stepbar'},panes.map(function(p,i){
    return el('li',null,el('button',{type:'button',disabled:!editing,onclick:function(){show(i)}},(i+1)+'. '+t(p.title)));
  }));
  var back=button(t('Tilbage'),'chevron-left',function(){show(step-1)},'quiet left');
  var next=button(t('Næste'),null,function(){forward()},'primary');
  var save=button(editing?t('Gem ændringer'):t('Installér'),editing?'check':'download',function(){submit()},'primary');
  var form=el('form',{class:'form ap-form',novalidate:true},bar,err,panes.map(function(p){return p.node}));
  form.addEventListener('submit',function(e){e.preventDefault();if(!editing&&step<panes.length-1)forward();else submit()});
  /* a form without a submit button ignores Enter */
  form.appendChild(el('button',{type:'submit',hidden:true,tabindex:'-1','aria-hidden':'true'}));

  function problem(text){err.textContent=text;err.hidden=false;err.scrollIntoView({block:'nearest'})}
  function show(i){
    step=Math.max(0,Math.min(panes.length-1,i));
    panes.forEach(function(p,n){p.node.hidden=n!==step});
    Array.prototype.forEach.call(bar.querySelectorAll('button'),function(b,n){if(n===step)b.setAttribute('aria-current','step');else b.removeAttribute('aria-current')});
    back.hidden=editing||step===0;
    next.hidden=editing||step===panes.length-1;
    save.hidden=!editing&&step!==panes.length-1;
    err.hidden=true;
    d.body.scrollTop=0;
  }
  function forward(){
    var c=collect();
    if(c.error&&c.step<=step){problem(c.error);return}
    if(step+1===panes.length-1&&!editing){
      if(c.error&&c.step<panes.length-1){show(c.step);problem(c.error);return}
      summarise(c.spec);
    }
    show(step+1);
    if(c.error&&c.step===step){advanced.open=true;problem(c.error)}
  }
  function submit(){
    var c=collect();
    if(c.error){show(c.step);if(c.step===panes.length-1)advanced.open=true;problem(c.error);return}
    var out=c.spec;
    save.disabled=true;save.lastChild.textContent=t('Gemmer…');
    act({do:'app',verb:editing?'edit':'install',name:editing?out.id:'',spec:out}).then(function(){
      d.close();
      KW.toast(editing?t('Ændringerne gemmes. Du kan følge med på listen.'):t('{0} bliver installeret. Du kan følge med på listen.',out.name));
      S.filter='all';KW.store.refresh();
    },function(e){
      save.disabled=false;save.lastChild.textContent=editing?t('Gem ændringer'):t('Installér');
      problem(e.message);
    });
  }
  var d=KW.dialog({title:editing?t('Redigér {0}',spec.name||spec.id):spec.name?t('Tilføj {0}',spec.name):t('Egen app'),body:[form],
    foot:[back,el('button',{type:'button',class:'btn',onclick:function(){d.close()}},t('Annullér')),next,save],wide:true});
  show(0);
}
"""

EN = {
    "Programmer, der kører hver for sig på denne maskine.": "Programs that run separately on this machine.",
    "Henter apps…": "Fetching apps…", "Vis": "Show", "Søg efter en app…": "Search for an app…", "Søg efter en app": "Search for an app",
    "App": "App", "Tilstand": "State", "Start": "Start", "Forbrug": "Usage", "Ingen apps passer.": "No apps match.",
    "Siden kræver JavaScript.": "This page needs JavaScript.", "installér ny app katalog butik": "install new app catalog store",
    "Tilføj app": "Add app", "Alle": "All", "Kører": "Running", "Stoppet": "Stopped", "Reserve": "Standby",
    "Stop": "Stop", "Genstart": "Restart", "Log": "Log", "Log for {0}": "Log for {0}", "Se reserven": "See the standby",
    "Start alene": "Start on its own", "Start alene (kun når hovedserveren er nede)": "Start on its own (only when the main server is down)",
    "Opdatér": "Update", "Backup og gendan": "Backup and restore", "Redigér": "Edit", "Fjern": "Remove",
    "Start ikke selv": "Do not start by itself", "Start selv med maskinen": "Start with the machine", "Opsætning": "Setup",
    "Kan ikke styres her": "Cannot be controlled here", "Flere handlinger for {0}": "More actions for {0}", "Hukommelse og processor": "Memory and processor",
    "Det, der bruger tjenesten, er væk et øjeblik.": "Anything that uses the service is gone for a moment.",
    "Det, der bruger tjenesten, holder op med at virke, indtil du starter den igen.": "Anything that uses the service stops working until you start it again.",
    "Genstart {0}?": "Restart {0}?", "Stop {0}?": "Stop {0}?", "Opdatér {0}?": "Update {0}?", "Fjern {0}?": "Remove {0}?",
    "Appen stopper og starter ikke selv igen, før du trykker Start.": "The app stops and will not start again until you press Start.",
    "Den nyeste udgave hentes og startes. Appen er væk et øjeblik. Virker den nye udgave ikke, kommer den gamle tilbage af sig selv.":
        "The newest version is fetched and started. The app is gone for a moment. If the new version does not work, the old one comes back by itself.",
    "Appen stoppes og fjernes. Dens data gemmes, så du kan hente dem eller slette dem senere under Gemte data.":
        "The app is stopped and removed. Its data is kept, so you can get it back or delete it later under Saved data.",
    "Ja, fjern appen": "Yes, remove the app", "Start {0} alene, uden reserven?": "Start {0} on its own, without the standby?",
    "Den er en del af reserven og skal normalt kun startes fra siden Reserve. Kører den to steder samtidig, kan de forstyrre hinanden.":
        "It is part of the standby and should normally only be started from the Standby page. If it runs in two places at once, they can disturb each other.",
    "Start alligevel": "Start anyway", "Jeg ved, at hovedserveren er nede": "I know the main server is down",
    "{0} er startet.": "{0} has started.", "{0} er stoppet.": "{0} has stopped.", "{0} er genstartet.": "{0} has restarted.",
    "{0} er fjernet. Dens data er gemt.": "{0} has been removed. Its data is kept.",
    "{0} starter nu selv med maskinen.": "{0} now starts with the machine.", "{0} starter ikke længere selv.": "{0} no longer starts by itself.",
    "Startet. Du kan følge med her på siden.": "Started. You can follow along on this page.", "Færdig.": "Done.", "Arbejder…": "Working…",
    "Ukendt": "Unknown", "Kører, men svarer ikke rigtigt": "Running, but not responding properly", "Starter op": "Starting up", "Genstarter": "Restarting",
    "På pause": "Paused", "Fjernes": "Being removed", "Fejlet": "Failed", "Stoppet med fejl": "Stopped with an error", "Ikke oprettet": "Not created",
    "Venter som reserve": "Waiting as standby", "Navnet er optaget": "The name is taken", "En anden container har samme navn": "Another container has the same name",
    "genstartet 1 gang": "restarted 1 time", "genstartet {0} gange": "restarted {0} times", "port {0}": "port {0}",
    "Starter selv": "Starts by itself", "Startes af dig": "Started by you", "Låst": "Locked", "Uden Docker": "Without Docker", "Skifter": "Changing",
    "Styres af en anden tjeneste": "Managed by another service", "Oprettet et andet sted": "Made somewhere else",
    "Ikke installeret": "Not installed", "Installeres": "Installing",
    "Vi ved ikke, hvad der kører": "We do not know what is running", "Vi ved ikke, hvad der kører lige nu": "We do not know what is running right now",
    "Det viste er det sidst kendte. {0}": "What you see is the last known. {0}",
    "Serverdelen skal opdateres": "The server part needs an update", "Apps er ikke sat op": "Apps are not set up",
    "Den del af Kiosk Warden, der styrer apps, er for gammel. Skærmen kører videre som før.": "The part of Kiosk Warden that controls apps is too old. The screen keeps running as before.",
    "Maskinen styrer kun skærmen. Den kan også køre små programmer, fx til dit smarte hjem.": "The machine only runs the screen. It can also run small programs, for your smart home for example.",
    "Serverdelen opdaterer sig selv": "The server part is updating itself", "Det tager under et minut. Siden kommer frem af sig selv.": "It takes less than a minute. The page appears by itself.",
    "Maskinen svarer ikke lige nu": "The machine is not answering right now", "Prøv igen": "Try again",
    "Docker er ikke installeret": "Docker is not installed", "Apps kan først bruges, når Docker er installeret på maskinen.": "Apps can only be used once Docker is installed on the machine.",
    "Docker kører ikke": "Docker is not running",
    "Ingen apps kan startes eller stoppes. Prøv at genstarte Docker under Maskine.": "No apps can be started or stopped. Try restarting Docker under Machine.",
    "Gå til Maskine": "Go to Machine",
    "{0} kræver opmærksomhed": "{0} needs attention", "{0} apps kræver opmærksomhed": "{0} apps need attention",
    "1 app kører.": "1 app is running.", "{0} apps kører.": "{0} apps are running.",
    "Tilstanden af {0} er ukendt": "The state of {0} is unknown", "{0} apps har ukendt tilstand": "{0} apps have an unknown state",
    "Ingen apps endnu": "No apps yet", "Tryk på Tilføj app for at vælge en fra listen.": "Press Add app to pick one from the list.",
    "1 venter som reserve og startes fra siden Reserve. Ingen har fejl.": "1 waits as standby and is started from the Standby page. None have errors.",
    "{0} venter som reserve og startes fra siden Reserve. Ingen har fejl.": "{0} wait as standby and are started from the Standby page. None have errors.",
    "Ingen har fejl.": "None have errors.", "1 app kører": "1 app is running", "{0} apps kører": "{0} apps are running", "Ingen apps kører": "No apps are running",
    "Sådan opdaterer du serverdelen": "How to update the server part", "Sådan slår du apps til": "How to turn apps on",
    "Kør denne kommando én gang i en terminal på maskinen. Den spørger om maskinens adgangskode. Resten af Kiosk Warden virker som før.":
        "Run this command once in a terminal on the machine. It asks for the machine's password. The rest of Kiosk Warden works as before.",
    "Tjek igen": "Check again", "Ledig plads på disken er ukendt.": "The free disk space is unknown.",
    "Kun {0} ledig. Nye apps og opdateringer venter, til der er over {1} ledig.": "Only {0} free. New apps and updates wait until more than {1} is free.",
    "Pladsen er ved at slippe op: {0} ledig.": "Storage is running low: {0} free.",
    "1 backup": "1 backup", "{0} backups": "{0} backups", "Appens data": "The app's data",
    "Kan hentes tilbage, når appen er installeret og stoppet.": "Can be brought back once the app is installed and stopped.",
    "Hent tilbage": "Bring back", "Hent data tilbage til {0}?": "Bring the data back to {0}?",
    "De nuværende data gemmes separat. Appen skal være installeret og stoppet.": "The current data is saved separately. The app must be installed and stopped.",
    "Jeg vil skifte data": "Replace the current data", "Dataene er hentet tilbage.": "The data is back.",
    "Slet for altid": "Delete for good", "Slet data fra {0} for altid?": "Delete the data from {0} for good?",
    "Alle backups af appen slettes. De kan ikke hentes tilbage bagefter.": "All backups of the app are deleted. They cannot be recovered afterwards.",
    "Dataene kan ikke hentes tilbage bagefter.": "The data cannot be recovered afterwards.", "Ja, slet dataene": "Yes, delete the data", "Dataene er slettet.": "The data is deleted.",
    "Gemte data": "Saved data", "Fra apps, der er fjernet. Gemmes, til du sletter dem.": "From removed apps. Kept until you delete it.",
    "Oprydning": "Clean-up", "Ryd op": "Clean up", "Ryd op nu?": "Clean up now?",
    "Fjerner gamle appfiler, som ingen app bruger mere. Det giver plads. Data og indstillinger røres ikke.":
        "Removes old app files that no app uses any more. That frees up space. Data and settings are not touched.",
    "Gamle appfiler, som ingen app bruger, slettes. De hentes igen, hvis de skal bruges.": "Old app files no app uses are deleted. They are fetched again if needed.",
    "Der var intet at rydde op.": "There was nothing to clean up.", "1 gammel appfil er fjernet.": "1 old app file has been removed.",
    "{0} gamle appfiler er fjernet.": "{0} old app files have been removed.",
    "{0}: færdig.": "{0}: done.", "{0}: mislykkedes. Læs hvorfor på listen.": "{0}: failed. Read why in the list.",
    "Apps kan ikke tilføjes, før serverdelen og Docker virker.": "Apps cannot be added until the server part and Docker work.",
    "Den var på maskinen i forvejen. Du kan styre den her, men dens opsætning ændres og opdateres dér, hvor den blev lavet.":
        "It was already on the machine. You can manage it here, but its setup is changed and updated where it was made.",
    "Programpakke": "Program package", "Kører siden": "Running since", "Porte": "Ports", "Mapper": "Folders", "Ingen mapper.": "No folders.",
    "Backup af {0}": "Backup of {0}",
    "En backup er en kopi af appens data. De 3 nyeste gemmes på maskinen. Appen stopper kort, mens kopien tages.":
        "A backup is a copy of the app's data. The 3 newest are kept on the machine. The app stops briefly while the copy is made.",
    "Alle appens data ligger i mapper på maskinen, som ikke kommer med i en backup: {0}": "All the app's data is in folders on the machine that are not part of a backup: {0}",
    "Disse mapper på maskinen kommer ikke med i backuppen: {0}": "These folders on the machine are not part of the backup: {0}",
    "Ikke alt blev gendannet. Det mangler: {0} filer eller genveje. Se jobbets log.": "Not everything was restored. Missing: {0} files or links. See the job's log.",
    "Tag backup nu": "Back up now", "Der er ingen backup endnu.": "There is no backup yet.", "Gendan": "Restore", "Gendan {0}?": "Restore {0}?",
    "Appen stoppes et øjeblik, og dens data skiftes ud med backuppen fra {0}. Det, der er sket siden, går tabt.":
        "The app is stopped for a moment and its data is replaced with the backup from {0}. Anything since then is lost.",
    "Ja, gendan backuppen": "Yes, restore the backup",
    "Vælg en færdig app. Den er sat op på forhånd, så du kun skal tage stilling til få ting.": "Pick a ready-made app. It is set up in advance, so you only decide a few things.",
    "Egen app": "Custom app", "Til en app, der ikke står på listen. Du skal kende navnet på dens programpakke.": "For an app that is not on the list. You need to know the name of its program package.",
    "Installeret": "Installed", "Listen er tom.": "The list is empty.",
    "Postkasse for beskeder mellem smarthus-enheder.": "Mailbox for messages between smart home devices.",
    "Fjern linjen": "Remove line", "Kun læse": "Read only",
    "Kører altid, også efter at maskinen har været slukket.": "Always runs, also after the machine has been switched off.",
    "Kører kun, når du trykker Start.": "Only runs when you press Start.",
    "Kun som reserve": "Only as standby", "Står klar og startes først, når du overtager fra hovedserveren.": "Stands ready and is only started when you take over from the main server.",
    "Gemmes på maskinen under /srv/kiosk-apps/{0}/ og kommer med i backup.": "Kept on the machine under /srv/kiosk-apps/{0}/ and included in backups.",
    "Hvornår skal den køre?": "When should it run?", "Eget netværk (anbefalet)": "Own network (recommended)", "Samme netværk som maskinen": "Same network as the machine",
    "På maskinen": "On the machine", "I appen": "In the app", "Port på maskinen": "Port on the machine", "Port i appen": "Port in the app", "Tilføj port": "Add port",
    "Appen bruger maskinens netværk direkte, så der skal ikke vælges porte.": "The app uses the machine's network directly, so no ports need to be chosen.",
    "En port er det nummer, appen kan nås på, fx 8123. To apps kan ikke bruge samme nummer.": "A port is the number the app can be reached on, e.g. 8123. Two apps cannot use the same number.",
    "Navn, fx data": "Name, e.g. data", "Mappens navn": "Folder name", "Sti i appen, fx /data": "Path in the app, e.g. /data", "Sti i appen": "Path in the app", "Tilføj mappe": "Add folder",
    "Navn": "Name", "Indstillingens navn": "Setting name", "Gemt. Lad stå tomt for at beholde": "Saved. Leave empty to keep", "Værdi": "Value", "Tilføj indstilling": "Add setting",
    "ikke tilsluttet nu": "not connected now", "Ingen USB-enheder fundet.": "No USB devices found.", "Grafikkort (hurtigere video)": "Graphics (faster video)",
    "Kunne ikke hente listen over enheder.": "Could not fetch the list of devices.",
    "Avanceret": "Advanced", "Kort navn": "Short name", "Bruges i mapper og adresser. Små bogstaver, tal og bindestreg.": "Used in folders and addresses. Lowercase letters, digits and hyphens.",
    "Netværk": "Network", "Største hukommelse (MB)": "Maximum memory (MB)", "Tomt = ingen grænse.": "Empty = no limit.",
    "Port til appens webside": "Port of the app's web page", "Bruges af knappen WebUI.": "Used by the WebUI button.", "Sti på websiden": "Path on the web page",
    "Kør som bruger": "Run as user", "Fx 1000:1000. Tomt = appens eget valg.": "E.g. 1000:1000. Empty = the app's own choice.", "Rækkefølge": "Order", "Lavest starter først.": "Lowest starts first.",
    "Om appen": "About the app", "Programpakke: {0}": "Program package: {0}", "Programpakke (Docker-image)": "Program package (Docker image)",
    "Fx ghcr.io/navn/app:1.2. Spørg den, der laver appen, hvis du er i tvivl.": "E.g. ghcr.io/name/app:1.2. Ask whoever makes the app if in doubt.",
    "Appen er en del af reserven og skal blive ved med at være det.": "The app is part of the standby and has to stay so.",
    "Adgang": "Access", "Data": "Data", "Tjek": "Check", "USB-enheder": "USB devices", "Vælg de enheder, appen må bruge, fx en Zigbee-stick.": "Pick the devices the app may use, e.g. a Zigbee stick.",
    "Mapper til data": "Data folders", "Indstillinger": "Settings", "Værdier, appen skal have, fx en tidszone eller en adgangskode.": "Values the app needs, e.g. a time zone or a password.",
    "Skriv et navn.": "Enter a name.", "Skriv navnet på programpakken.": "Enter the name of the program package.", "Navnet på programpakken ser forkert ud.": "The program package name looks wrong.",
    "Porte skal være tal fra 1 til 65535.": "Ports must be numbers from 1 to 65535.", "Port {0} er valgt to gange.": "Port {0} is chosen twice.",
    "Mappenavne må kun have bogstaver, tal, punktum og bindestreg.": "Folder names may only contain letters, digits, dots and hyphens.",
    "Stien i appen skal starte med /.": "The path in the app must start with /.", "Navne på indstillinger må kun have bogstaver, tal og _.": "Setting names may only contain letters, digits and _.",
    "Det korte navn må kun have små bogstaver, tal og bindestreg (2–31 tegn).": "The short name may only contain lowercase letters, digits and hyphens (2–31 characters).",
    "Der findes allerede en app med det korte navn.": "An app with that short name already exists.", "Ingen": "None",
    "Tilbage": "Back", "Næste": "Next", "Gem ændringer": "Save changes", "Installér": "Install", "Gemmer…": "Saving…", "Redigér {0}": "Edit {0}", "Tilføj {0}": "Add {0}",
    "Ændringerne gemmes. Du kan følge med på listen.": "The changes are being saved. You can follow along in the list.",
    "{0} bliver installeret. Du kan følge med på listen.": "{0} is being installed. You can follow along in the list.",
    # Answers from the root helper and machine.py
    "Serverdelen er ikke sat op endnu.": "The server part is not set up yet.", "Serverdelen opdaterer sig selv.": "The server part is updating itself.",
    "Maskinen svarede ikke i tide. Prøv igen om lidt.": "The machine did not answer in time. Try again shortly.",
    "Maskinen gav et svar, siden ikke forstår.": "The machine gave an answer the page does not understand.", "Ukendt app.": "Unknown app.",
    "Loggen findes ikke.": "The log does not exist.", "Tjenesten må ikke stoppes herfra.": "The service may not be stopped from here.",
    "Containeren er låst, fordi en anden tjeneste styrer den": "The container is locked because another service manages it",
}
