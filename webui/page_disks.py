"""The page "Drev": drives and what fills them, new and locked disks, shared folders and the people who may log in.

Everything on it comes from /api/disks, /api/shares and the job list; nothing is guessed. A disk is only erased after its
serial number has been typed again, and the helper checks it once more.
"""
import api_disks
import api_shares
import drives_copies
import drives_net
from ui_base import icon


CSS = r"""
.dk-sec{margin-bottom:28px;min-width:0}
#dkNew:not(:empty){margin-bottom:28px}
#delt{margin-top:28px}
#dkNew:not(:empty)+#dkOther:empty+#delt{margin-top:0}
.dk-sec:empty{margin:0}
.dk-card{display:grid;grid-template-columns:116px minmax(0,1fr) auto;gap:10px 26px;align-items:center;background:var(--panel);border-radius:var(--r-card);padding:20px 24px;margin-bottom:12px;min-width:0}
.dk-card.bad{box-shadow:inset 0 0 0 2px var(--bad)}
.dk-card h2,.dk-new h2,.dk-box h3{overflow-wrap:anywhere}
.dk-mid{min-width:0}
.dk-mid>p{color:var(--ink2);overflow-wrap:anywhere}
.dk-mid>p.dk-note{display:flex;gap:8px;align-items:center;margin-top:8px;font-size:13.5px}
.dk-note .st{flex:none}
.dk-ring{width:116px;height:116px;display:block}
.dk-ring circle{fill:none;stroke:var(--sunk);stroke-width:11}
.dk-ring .fy{stroke:var(--accent);stroke-linecap:round;transform:rotate(-90deg);transform-origin:50% 50%}
.dk-ring .fy.warn{stroke:var(--warn)}
.dk-ring .fy.bad{stroke:var(--bad)}
.dk-ring .dash{stroke:var(--line2);stroke-dasharray:6 8}
.dk-ring text{text-anchor:middle;font-size:25px;font-weight:700;fill:currentColor}
.dk-ring text.u{font-size:10.5px;font-weight:500;fill:var(--ink2)}
.dk-leg{list-style:none;display:flex;flex-wrap:wrap;gap:5px 20px;margin:10px 0 0;padding:0;font-size:13.5px;color:var(--ink2)}
.dk-leg li{display:flex;align-items:center;gap:7px;min-width:0}
.dk-leg i{width:13px;height:13px;border-radius:4px;flex:none;background:var(--ink2)}
.dk-leg b{color:var(--ink);white-space:nowrap}
.dk-leg .apps{background:var(--alt)}
.dk-leg .files{background:var(--ok)}
.dk-leg .backups{background:var(--accent)}
.dk-leg .vms{background:var(--warn)}
.dk-leg .trash{background:var(--sunk);box-shadow:inset 0 0 0 2px var(--line2)}
.dk-leg .reserve{background:repeating-linear-gradient(135deg,var(--bad) 0 4px,var(--panel) 4px 7px)}
.dk-side{display:grid;justify-items:end;gap:2px;text-align:right}
.dk-side>b{font-size:27px;letter-spacing:-.03em;line-height:1.1;white-space:nowrap}
.dk-side>span{color:var(--ink2)}
.dk-acts{display:flex;gap:8px;margin-top:10px;flex-wrap:wrap;justify-content:flex-end}
.dk-side .dk-lock{display:flex;gap:7px;align-items:center;margin-top:10px;font-weight:650}
.dk-lock svg.i{width:17px;height:17px}
.dk-side small{display:block;max-width:27ch;font-size:13px;color:var(--ink2);line-height:1.35}
.dk-new{display:flex;flex-wrap:wrap;align-items:center;gap:12px;border:2px solid var(--accent);border-radius:var(--r-card);padding:16px 20px;margin-bottom:12px;min-width:0}
.dk-new>div:first-child{flex:1 1 240px;min-width:0}
.dk-new p{color:var(--ink2);overflow-wrap:anywhere}
.dk-new p.small{margin-top:4px}
.dk-new .actions .btn{min-height:44px}
.dk-box{background:var(--panel);border-radius:var(--r-card);padding:18px 20px;margin-bottom:12px;min-width:0}
.dk-box>p{color:var(--ink2);margin:4px 0 0;max-width:62ch}
.dk-box>.actions{margin-top:14px}
.dk-box .steps{margin-top:8px}
.dk-box.bad{box-shadow:inset 0 0 0 2px var(--bad)}
.dk-h{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;min-height:44px;margin-bottom:12px}
.dk-h .btn{min-height:44px}
.dk-shares{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr));gap:12px}
.dk-share{position:relative;display:flex;flex-direction:column;gap:2px;background:var(--panel);border-radius:var(--r-card);padding:14px 10px 6px 18px;min-width:0}
.dk-share:hover{box-shadow:inset 0 0 0 1px var(--line2)}
.dk-open{border:0;background:none;padding:0 8px 0 0;text-align:left;min-width:0}
.dk-open::after{content:"";position:absolute;inset:0;border-radius:var(--r-card)}
.dk-open:focus-visible{outline:0}
.dk-open:focus-visible::after{outline:3px solid var(--accent);outline-offset:2px}
.dk-open b{display:block;font-size:15px;overflow-wrap:anywhere}
.dk-open span{display:block;font-size:13.5px;color:var(--ink2);overflow-wrap:anywhere}
.dk-share .dk-note{display:flex;gap:8px;align-items:center;font-size:13px;padding-right:8px;margin-top:4px}
.dk-addr{display:flex;align-items:center;justify-content:space-between;gap:6px;margin-top:auto;min-width:0}
.dk-addr code{font:13px var(--mono);color:var(--ink2);overflow-wrap:anywhere;min-width:0}
.dk-addr .iconbtn{position:relative;z-index:1}
.dk-people .r{grid-template-columns:minmax(0,1fr) auto}
.dk-people .menu .iconbtn{border:1px solid var(--line)}
.dk-people .menu .drop{top:auto;bottom:calc(100% + 6px);scroll-margin-top:12px}
.dk-ini{width:40px;height:40px;border-radius:50%;display:grid;place-items:center;flex:none;background:var(--sunk);font-weight:700;font-size:13px;text-transform:uppercase}
.dk-facts{margin:0 0 14px;padding:4px 14px;list-style:none;background:var(--panel);border-radius:14px}
.dk-facts li{display:grid;grid-template-columns:118px minmax(0,1fr) auto;gap:12px;align-items:center;min-height:44px;padding:6px 0;border-top:1px solid var(--line)}
.dk-facts li:first-child{border-top:0}
.dk-facts li>span:first-child{color:var(--ink2)}
.dk-facts li>span+span,.dk-facts code{overflow-wrap:anywhere;min-width:0}
.dk-facts code{font:13.5px var(--mono)}
.dk-facts .iconbtn{margin:-6px -10px -6px 0}
.dk-h3{margin:18px 0 8px}
.dk-h3:first-child{margin-top:0}
.dk-help{font-size:13.5px;color:var(--ink2);margin:0 0 6px}
.dk-err{margin:12px 0 0}
.dk-err:empty{display:none}
.dk-rights{border:0;margin:0 0 8px;padding:0}
.dk-person{display:flex;align-items:center;justify-content:space-between;gap:8px 14px;flex-wrap:wrap;padding:8px 0;border-top:1px solid var(--line)}
.dk-person:first-of-type{border-top:0}
.dk-person>b{overflow-wrap:anywhere;min-width:0}
.dk-seg{display:flex;background:var(--sunk);border-radius:var(--r);padding:3px;gap:2px}
.dk-seg label{position:relative;display:block;margin:0;cursor:pointer}
.dk-seg input{position:absolute;opacity:0;inset:0;margin:0;cursor:pointer}
.dk-seg span{display:grid;place-items:center;min-height:38px;padding:0 12px;border-radius:9px;font-weight:650;font-size:13.5px;color:var(--ink2);white-space:nowrap}
.dk-seg input:checked+span{background:var(--panel);color:var(--ink);box-shadow:0 1px 4px rgba(0,8,18,.25)}
.dk-seg input:focus-visible+span{outline:3px solid var(--accent);outline-offset:1px}
.dk-check{display:flex;gap:10px;align-items:flex-start;min-height:44px;padding:11px 0;cursor:pointer}
.form .dk-check{display:flex;font-weight:400;font-size:15px;margin:4px 0 0}
.dk-check input{width:19px;height:19px;margin:1px 0 0;flex:none;accent-color:var(--accent)}
.dk-check small{display:block;color:var(--ink2);font-size:13px}
.form .hint{font-size:13px;color:var(--ink2);margin-top:4px}
.kw-dlg summary{min-height:44px;display:flex;align-items:center;gap:6px;cursor:pointer;font-weight:650;color:var(--ink2);margin-top:4px;list-style:none}
.kw-dlg summary::-webkit-details-marker{display:none}
.kw-dlg details:not([open])>summary svg.i{transform:rotate(-90deg)}
.dk-pw{display:flex;gap:8px}
.dk-pw .field{flex:1;min-width:0}
.dk-serial{font-family:var(--mono)}
@media (max-width:760px){
 .dk-card{grid-template-columns:84px minmax(0,1fr);gap:12px 14px;padding:16px}
 .dk-ring{width:84px;height:84px}
 .dk-ring text{font-size:27px}
 .dk-ring text.u{font-size:12px}
 .dk-leg{display:grid;gap:5px}
 .dk-leg b{margin-left:auto}
 .dk-side{grid-column:1/-1;display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px;text-align:left}
 .dk-side .dk-acts{margin:0 0 0 auto}
 .dk-side .dk-lock{margin:0 0 0 auto}
 .dk-side small{flex-basis:100%;max-width:none}
 .dk-new .actions{width:100%}
 .dk-new .actions .btn{flex:1 1 auto}
 .dk-h .btn{padding:0 12px}
 .dk-facts li{grid-template-columns:minmax(0,1fr) auto;gap:0 10px}
 .dk-facts li>span:first-child{grid-column:1/-1;font-size:13px}
 .dk-person{flex-direction:column;align-items:stretch}
 .dk-seg label{flex:1}
 .dk-seg span{min-height:44px}
}
"""

JS = r"""
'use strict';
var box={};
['dkTop','dkPlaces','dkNew','dkOther','dkShareHead','dkShares','dkPeopleHead','dkPeople'].forEach(function(id){box[id]=document.getElementById(id)});
if(!box.dkTop)return;
var root=document.getElementById('dk'),hasFiles=root.getAttribute('data-files')==='1';
var S={d:null,dErr:null,dAt:0,sh:null,shErr:null,feat:undefined,jobs:[],server:null,setup:'',setupErr:''};
var DOTS='…';

/* A sentence from the machine, nested in an answer where the server does not translate it. */
var pieces=null;
function say(s){
  if(!s)return '';
  var out=KW.say(s);
  if(KW.lang!=='en'||out!==String(s))return out;
  var dict=window.KW_BUILD.dict;
  if(!pieces)pieces=Object.keys(dict).filter(function(k){return k.length>=12&&!/\{\d\}/.test(k)}).sort(function(a,b){return b.length-a.length});
  pieces.forEach(function(k){if(out.indexOf(k)>=0)out=out.split(k).join(dict[k])});
  return out;
}
function kept(store,key,value){
  try{
    if(value===undefined)return JSON.parse(window[store].getItem(key)||'null');
    if(value===null)window[store].removeItem(key);else window[store].setItem(key,JSON.stringify(value));
  }catch(e){}
  return null;
}
function post(body){
  return KW.post('/api/server/action',body).then(function(r){
    if(!r||r.ok===false)throw new Error(say(r&&r.error||'Det lykkedes ikke.'));
    if(r.warning)KW.toast(say(r.warning),'bad');
    return r;
  });
}

/* ---- drawing without losing the keyboard's place */
function region(node,key,build){
  var at=document.activeElement,mark=at&&node.contains(at)?at.getAttribute('data-k'):null;
  var sig=JSON.stringify(key);
  if(node.dataset.sig===sig)return;
  node.dataset.sig=sig;
  node.replaceChildren();
  KW.add(node,build());
  if(mark){var again=node.querySelector('[data-k="'+mark.replace(/["\\]/g,'\\$&')+'"]');if(again)again.focus()}
}
function btn(text,click,cls,k,ico){return el('button',{type:'button',class:'btn'+(cls?' '+cls:''),onclick:click,'data-k':k},ico?KW.icon(ico):null,text)}
function copyBtn(text,label,k){return el('button',{type:'button',class:'iconbtn','aria-label':label,title:label,'data-k':k,onclick:function(){KW.copy(text)}},KW.icon('copy'))}
function note(kind,text){return el('p',{class:'dk-note'},KW.shape(kind),el('span',null,text))}
function gb(bytes){return bytes==null?0:Math.round(bytes/2e8)}

/* ---- loading */
function once(url,done){
  var busy=false,again=false;
  return function load(){
    if(busy){again=true;return}
    busy=true;
    KW.get(url).then(function(r){done(r,null)},function(e){done(null,e)}).then(function(){busy=false;draw();if(again){again=false;load()}});
  };
}
var loadDisks=once('/api/disks/list',function(r,e){
  if(r&&r.ok){S.d=r;S.dErr=null;S.dAt=Date.now()}
  else S.dErr=r?r:{error:e.message,net:true};
});
var loadShares=once('/api/shares',function(r,e){
  if(r&&r.ok){S.sh=r;S.shErr=null;if(!r.installed||pending())loadFeatures();afterInstall()}
  else S.shErr=r?r:{error:e.message,net:true};
});
var loadFeatures=once('/api/apps/features',function(r,e){
  if(r&&r.ok&&r.features)S.feat=r.features.filter(function(f){return f.id==='shares'})[0]||null;
  else if(r)S.feat=null;
});
function reload(){loadDisks();loadShares()}

/* ---- jobs */
function running(j){return !!j&&(j.state==='queued'||j.state==='running')}
function recent(j){var v=j.finished||j.started,n=Number(v),d=isFinite(n)?n*1000:Date.parse(v);return !d||Date.now()-d<864e5}
function dismissed(id){return (kept('localStorage','kw-disks-dismissed')||[]).indexOf(id)>=0}
function dismiss(id){kept('localStorage','kw-disks-dismissed',(kept('localStorage','kw-disks-dismissed')||[]).concat(id).slice(-40));draw()}
var seen={};
var ENDED={'disk-format':'Drevet er klar til brug','share-rights':'Rettighederne er rettet','share-empty':'Papirkurven er tømt'};
function track(){
  S.jobs.forEach(function(j){
    var was=seen[j.id];
    seen[j.id]=j.state;
    /* disk-smart: the health check is fetched after a drive is taken into use; the disks then tell more. */
    if(!(j.what==='feature-install'||j.what==='disk-smart'||ENDED[j.what]))return;
    if((was==='queued'||was==='running')&&!running(j)){
      if(j.state==='ok'&&ENDED[j.what])KW.toast(t(ENDED[j.what]));
      reload();
      if(j.what==='feature-install')loadFeatures();
    }
  });
}
function logButton(job,title){return btn(t('Vis log'),function(){KW.log('job',job.id,title)},'','log:'+job.id,'file-text')}

/* The steps of a job; names are the helper's own, so the one it is at can be marked. */
function steps(names,job,extra){
  var at=job.state==='ok'?names.length:Math.max(0,names.indexOf(job.step));
  return KW.steps(names.concat(extra||[]).map(function(name,i){
    var state=i<at?'done':i>at?'':job.state==='failed'?'fail':job.state==='queued'?'':'busy';
    return {title:t(name),state:state,note:i===at&&job.state==='queued'?t('Venter på tur'):undefined};
  }));
}
var FORMAT_STEPS=['Tjekker disken igen','Sletter disken','Laver filsystemet (det kan tage nogle minutter)','Tager drevet i brug'];
var INSTALL_STEPS=['Holder de nye tjenester lukket','Henter pakkelisterne','Undersøger, hvad der skal installeres','Installerer pakkerne','Gør klar'];

/* ---- the page's top: only when there is something to say */
function helperState(){
  var e=S.dErr,s=S.server||{};
  if(!e)return '';
  if(s.updating)return 'updating';
  if(s.reason==='old'||/^(Ukendt handling|Unknown action)\.?$/.test(e.error||''))return 'old';
  if(e.missing)return 'missing';
  return 'silent';
}
function commandLine(){
  var cmd=(S.server&&S.server.setup)||'sudo ~/kiosk/setup-machine.sh';
  return el('div',{class:'cmd'},el('code',null,cmd),copyBtn(cmd,t('Kopiér kommandoen'),'cmd'));
}
function drawTop(){
  var d=S.d,kind=helperState();
  var sick=d?d.disks.filter(function(x){return x.health.state==='fail'}):[];
  region(box.dkTop,[!!d,kind,S.dErr&&S.dErr.error,sick.map(function(x){return x.id||x.kname}),S.server&&S.server.setup],function(){
    var out=[];
    var retry=btn(t('Prøv igen'),function(){reload();KW.store.refresh()},'','retry','refresh');
    var head=function(k,title,text,action){return el('header',{class:'verdict'},el('div',null,
      el('h1',null,el('span',{class:'mark'},KW.shape(k)),' ',title),text?el('p',null,text):null),action?el('div',{class:'actions'},action):null)};
    if(!d&&!S.dErr)out.push(head('unk',t('Henter drevene…'),t('Hver disk bliver spurgt om sit helbred. Det kan tage nogle sekunder.')));
    else if(!d&&kind==='updating')out.push(head('act',t('Serverdelen opdaterer sig selv…'),t('Siden henter drevene, så snart den er færdig. Sker der ikke noget, så kør kommandoen i en terminal på maskinen.'),retry),commandLine());
    else if(!d&&kind==='old'&&(S.server||{}).helper_old)out.push(head('warn',t('Serverdelen er for gammel til drevene'),t('Den opdateres med et tryk under Opdateringer. Alt andet kører videre imens.'),el('a',{class:'btn primary',href:'/updates'},t('Gå til Opdateringer'))));
    else if(!d&&kind==='old')out.push(head('warn',t('Serverdelen er for gammel til drevene'),t('Kør kommandoen i en terminal på maskinen, og prøv så igen.'),retry),commandLine());
    else if(!d&&kind==='missing')out.push(head('warn',say(S.dErr.error).replace(/\.$/,''),t('Kør kommandoen i en terminal på maskinen, og prøv så igen.'),retry),commandLine());
    else if(!d)out.push(head('unk',t('Drevene kan ikke læses lige nu'),say(S.dErr.error),retry));
    else{
      if(S.dErr)out.push(el('div',{class:'banner warn',role:'status'},KW.shape('warn'),el('div',null,
        el('b',null,say(S.dErr.error)),el('div',null,t('Det viste er fra kl. {0}.',KW.clock(S.dAt)))),retry));
      sick.forEach(function(x){out.push(el('div',{class:'banner bad',role:'alert'},KW.shape('bad'),el('div',null,
        el('b',null,t('{0} melder selv fejl',x.model||t('En disk'))),el('div',null,t('Tag en kopi af dine filer nu, og skift disken.')))))});
    }
    return out;
  });
}

/* ---- the places: one card each with the ring and what fills it */
function diskOf(p){
  return S.d.disks.filter(function(d){return d.parts.some(function(x){return x.places.indexOf(p.id)>=0||(p.drive&&x.drive===p.drive)})})[0];
}
function sharing(p,disk){
  if(!disk)return [];
  var part=disk.parts.filter(function(x){return x.places.indexOf(p.id)>=0})[0];
  if(!part)return [];
  return part.places.filter(function(id){return id!==p.id}).map(function(id){
    var other=S.d.places.filter(function(x){return x.id===id})[0];return other?say(other.name):id});
}
var SVG='http://www.w3.org/2000/svg';
function svg(name,attrs,text){
  var n=document.createElementNS(SVG,name);
  Object.keys(attrs).forEach(function(k){n.setAttribute(k,attrs[k])});
  if(text!=null)n.textContent=text;
  return n;
}
function ring(total,free){
  var known=total>0&&free!=null,pct=known?Math.round((total-free)/total*100):null;
  var s=svg('svg',{'class':'dk-ring',viewBox:'0 0 100 100',role:'img','aria-label':known?t('{0} procent brugt',pct):t('Pladsen er ukendt')});
  s.appendChild(svg('circle',{cx:50,cy:50,r:42,'class':known?'':'dash'}));
  if(known&&pct>0){
    var around=2*Math.PI*42;
    s.appendChild(svg('circle',{cx:50,cy:50,r:42,'class':'fy'+(pct>=95?' bad':pct>=85?' warn':''),'stroke-dasharray':(around*Math.min(pct,100)/100).toFixed(1)+' '+around.toFixed(1)}));
  }
  s.appendChild(svg('text',{x:50,y:known?49:58},known?String(pct):'?'));
  if(known)s.appendChild(svg('text',{x:50,y:63,'class':'u'},t('procent')));
  return s;
}
function legend(p,disk){
  var reserve=disk&&disk.protected&&/reserve/.test(disk.reason),system=p.kind==='system',sum={};
  (p.parts||[]).forEach(function(x){var what=x.what==='folders'?'apps':x.what;sum[what]=(sum[what]||0)+x.bytes});
  var names={apps:p.kind==='drive'?'Mapper og apps':'Apps og mapper',files:'Filer',backups:'Backupper',trash:'Papirkurv',vms:'Maskiner',
    other:reserve&&!system?'Reservens kopi og andet':system?'Ubuntu og andet':'Andet'};
  var rows=['other','apps','vms','files','backups','trash'].filter(function(k){return sum[k]>=5e7}).map(function(k){
    return el('li',null,el('i',{class:k==='other'&&reserve&&!system?'reserve':k,'aria-hidden':'true'}),t(names[k]),el('b',null,KW.size(sum[k])))});
  return rows.length?el('ul',{class:'dk-leg','aria-label':t('Det fylder')},rows):null;
}
var HEALTH={ok:'Sund',warn:'Hold øje med den',fail:'Melder fejl',sleeping:'Sover',unknown:'Helbred ukendt'};
function subtitle(disk,total){
  if(!disk)return total!=null?KW.size(total):'';
  var first=[disk.model||t('Disk'),KW.size(disk.size)].join(', ');
  var health=t(HEALTH[disk.health.state]||HEALTH.unknown);
  if(disk.health.temperature!=null)health+=', '+KW.num(disk.health.temperature,0)+'\u00a0°C';
  return first+'. '+health;
}
function healthNotes(disk){
  if(!disk)return [];
  var kind=disk.health.state==='fail'?'bad':disk.health.state==='warn'?'warn':'unk';
  return disk.health.notes.map(function(n){return note(kind,say(n))});
}
function placeCard(p){
  var disk=diskOf(p),mates=sharing(p,disk),name=say(p.name);
  var side=el('div',{class:'dk-side'},el('b',null,p.free!=null?KW.size(p.free):'–'),el('span',null,p.free!=null?t('ledig'):t('ledig plads ukendt')));
  var acts=[];
  if(hasFiles&&p.kind!=='system')acts.push(el('a',{class:'btn',href:'/files?root='+encodeURIComponent('place:'+p.id),'data-k':'open:'+p.id,'aria-label':t('Åbn {0}',name)},t('Åbn')));
  if(p.kind==='drive')acts.push(btn(t('Frigiv'),function(){release(p.drive,name)},'','rel:'+p.id));
  if(acts.length)side.appendChild(el('div',{class:'dk-acts'},acts));
  if(disk&&disk.protected){
    KW.add(side,el('span',{class:'dk-lock'},KW.icon('lock'),t('Beskyttet')),el('small',null,say(disk.reason)));
  }
  return el('article',{class:'dk-card'+(disk&&disk.health.state==='fail'?' bad':'')},ring(p.total,p.free),
    el('div',{class:'dk-mid'},el('h2',null,name),el('p',null,subtitle(disk,p.total)),legend(p,disk),healthNotes(disk),
      mates.length?el('p',{class:'dk-note'},el('span',null,t('Deler pladsen med {0}.',mates.join(', ')))):null,
      p.partial?el('p',{class:'dk-note'},el('span',null,t('Der er så mange filer, at ikke alt er talt med.'))):null),
    side);
}
function isDrive(p){return S.d.drives.some(function(x){return x.name===p.id})||String(p.path||'').indexOf('/srv/drev/')===0}
function badCard(p){
  var drive=isDrive(p),name=say(p.name||p.id);
  return el('article',{class:'dk-card'},ring(null,null),
    el('div',{class:'dk-mid'},el('h2',null,name),note('warn',say(p.error))),
    el('div',{class:'dk-side'},drive?el('div',{class:'dk-acts'},btn(t('Frigiv'),function(){release(p.id,name)},'','rel:'+p.id)):null));
}
function drawPlaces(){
  var d=S.d;
  if(!d){box.dkPlaces.replaceChildren();box.dkPlaces.dataset.sig='';return}
  var key=[d.places.map(function(p){return [p.id,p.name,p.kind,gb(p.total),gb(p.free),p.partial,(p.parts||[]).map(function(x){return [x.what,gb(x.bytes)]})]}),
    d.disks.map(function(x){return [x.id,x.model,x.health,x.protected,x.reason,x.parts.map(function(y){return [y.places,y.drive]})]}),d.bad_places,d.drives];
  region(box.dkPlaces,key,function(){
    var order=function(p){return p.kind==='system'?2:p.kind==='drive'?1:0};
    var good=d.places.slice().sort(function(a,b){return order(a)-order(b)});
    var cards=good.filter(function(p){return p.kind!=='system'}).map(placeCard).concat(d.bad_places.map(badCard),good.filter(function(p){return p.kind==='system'}).map(placeCard));
    return cards;
  });
}

/* ---- new disks, half finished drives and formats */
function used(disk){return disk.parts.some(function(x){return x.places.length||x.drive})}
function adoptable(disk){return disk.parts.filter(function(x){return x.adoptable})}
function diskName(disk){return [disk.model||t('Disk'),KW.size(disk.size)].join(', ')}
function formatJob(disk){
  return S.jobs.filter(function(j){return j.what==='disk-format'&&(j.id===disk.job||(disk.id&&j.app==='disk-'+disk.id&&running(j)))})[0]
    ||(disk.job?{id:disk.job,state:'running',step:''}:null);
}
function formatting(disk,job){
  return el('article',{class:'dk-box',role:'status'},el('h3',null,t('Klargør {0}',diskName(disk))),
    el('p',null,t('Tag ikke disken ud, og sluk ikke maskinen.')),steps(FORMAT_STEPS,job),
    el('div',{class:'actions'},logButton(job,t('Klargøring af disk'))));
}
function failedFormats(){return S.jobs.filter(function(j){return j.what==='disk-format'&&j.state==='failed'&&recent(j)&&!dismissed(j.id)}).slice(0,3)}
function failedCard(job){
  return el('article',{class:'dk-box bad',role:'alert'},el('h3',null,t('Klargøringen af disken mislykkedes')),
    el('p',null,say(job.error||job.step)),
    el('div',{class:'actions'},logButton(job,t('Klargøring af disk')),btn(t('Luk besked'),function(){dismiss(job.id)},'quiet','dis:'+job.id)));
}
function newCard(disk){
  var parts=adoptable(disk),usb=disk.transport==='usb',blank=!disk.parts.length;
  var title=usb?t('Der er sat et USB-drev i'):t('Der er en disk, der ikke er i brug');
  var text=parts.length?t('{0} med filer på. Vil du bruge det?',diskName(disk))
    :blank?t('{0}, tomt. Det skal klargøres, før det kan bruges.',diskName(disk)):diskName(disk)+'.';
  var why=!parts.length&&!blank?disk.parts.map(function(x){return say(x.adopt_reason)}).filter(function(x,i,a){return x&&a.indexOf(x)===i}):[];
  var id=disk.id||disk.kname;
  return el('article',{class:'dk-new','aria-label':title},
    el('div',null,el('h2',null,title),el('p',null,text),why.map(function(w){return el('p',{class:'small'},w)}),healthNotes(disk),
      disk.formattable?null:el('p',{class:'small'},say(disk.format_reason))),
    el('div',{class:'actions'},
      parts.length?btn(t('Brug filerne'),function(){adopt(disk,parts)},'primary','use:'+id):null,
      disk.formattable?btn(t('Slet og klargør'),function(){erase(disk)},parts.length?'danger':'primary danger','fmt:'+id):null));
}
function moreCard(disk,parts){
  return el('article',{class:'dk-new'},el('div',null,el('h2',null,t('Der er mere på {0}',disk.model||t('Disk'))),
    el('p',null,t('En del af disken på {0} med filer er ikke i brug.',KW.size(parts[0].size)))),
    el('div',{class:'actions'},btn(t('Brug filerne'),function(){adopt(disk,parts)},'primary','more:'+(disk.id||disk.kname))));
}
/* Drives Kiosk Warden set up that are neither a working place nor listed as broken. */
function halfDrives(){
  var d=S.d,known={};
  d.places.concat(d.bad_places).forEach(function(p){known[p.id]=1});
  return d.drives.filter(function(x){return !x.place&&!known[x.name]});
}
function halfCard(x){
  return el('article',{class:'dk-new'},el('div',null,el('h2',null,x.connected?t('Drevet {0} er ikke taget helt i brug',x.name):t('Drevet {0} er ikke sat i',x.name)),
    el('p',null,x.connected?t('Tag det i brug for at bruge filerne, eller frigiv det.'):t('Sæt det i igen, eller frigiv det.'))),
    el('div',{class:'actions'},
      x.connected?btn(t('Tag i brug'),function(){adopt(null,[{uuid:x.uuid}],x.name)},'primary','half:'+x.name):null,
      btn(t('Frigiv'),function(){release(x.name,x.name)},'','rel:'+x.name)));
}
function drawNew(){
  var d=S.d;
  if(!d){box.dkNew.replaceChildren();box.dkNew.dataset.sig='';return}
  var jobs=S.jobs.filter(function(j){return j.what==='disk-format'}).map(function(j){return [j.id,j.state,j.step,j.error,dismissed(j.id)]});
  var key=[d.disks.map(function(x){return [x.id,x.kname,x.model,x.size,x.protected,x.formattable,x.format_reason,x.job,x.health,x.parts.map(function(y){return [y.adoptable,y.adopt_reason,y.drive,y.places,y.uuid]})]}),d.drives,jobs];
  region(box.dkNew,key,function(){
    var out=failedFormats().map(failedCard);
    d.disks.forEach(function(disk){
      var job=formatJob(disk);
      if(job&&running(job))out.push(formatting(disk,job));
      else if(disk.protected)return;
      else if(!used(disk)){if(disk.formattable||adoptable(disk).length)out.push(newCard(disk))}
      else if(adoptable(disk).filter(function(x){return !x.drive}).length)out.push(moreCard(disk,adoptable(disk).filter(function(x){return !x.drive})));
    });
    return out.concat(halfDrives().map(halfCard));
  });
}

/* ---- disks nothing can be done with: named, with the lock and why */
function drawOther(){
  var d=S.d;
  var rest=d?d.disks.filter(function(x){return !x.job&&!used(x)&&(x.protected||(!x.formattable&&!adoptable(x).length))}):[];
  region(box.dkOther,rest.map(function(x){return [x.id,x.kname,x.model,x.size,x.protected,x.reason,x.format_reason,x.health.state]}),function(){
    if(!rest.length)return null;
    return [el('div',{class:'dk-h'},el('h2',null,t('Andre diske'))),el('ul',{class:'rows'},rest.map(function(x){
      return el('li',{class:'r'},el('div',{class:'who'},el('span',{class:'mg'},KW.icon('lock')),el('div',null,el('b',null,diskName(x)),
        el('small',null,say(x.protected?x.reason:x.format_reason)))),el('span',{class:'muted small'},t('Låst')));
    }))];
  });
}

/* ---- dialogs */
function form(o){
  /* o: {title,sub,body,ok,danger,busy,submit:function()->Promise,ready:function()->bool,done:function(result),left} */
  var err=el('div',{class:'msg error dk-err',role:'alert'});err.hidden=true;
  var go=el('button',{type:'submit',class:'btn primary'+(o.danger?' danger':'')},o.ok);
  var cancel=el('button',{type:'button',class:'btn'},t('Annullér'));
  var f=el('form',{class:'form',novalidate:true},o.body,err);
  var id='dk-f'+(++form.n);f.id=id;go.setAttribute('form',id);
  var d=KW.dialog({title:o.title,sub:o.sub,body:[f],foot:[cancel,go]}),busy=false;
  function check(){go.disabled=busy||!!(o.ready&&!o.ready())}
  cancel.addEventListener('click',d.close);
  f.addEventListener('input',function(){err.hidden=true;check()});
  f.addEventListener('change',check);
  f.addEventListener('submit',function(e){
    e.preventDefault();
    check();
    if(go.disabled)return;
    busy=true;check();go.textContent=o.busy;err.hidden=true;f.setAttribute('aria-busy','true');
    o.submit().then(function(r){d.close();o.done(r)},function(x){
      busy=false;go.textContent=o.ok;f.removeAttribute('aria-busy');check();
      if(!d.el.open){KW.toast(x.message,'bad');return}
      err.replaceChildren(KW.icon('alert-triangle'),el('div',null,x.message));err.hidden=false;err.scrollIntoView({block:'nearest'});
    });
  });
  check();
  d.check=check;
  return d;
}
form.n=0;
var fields=0;
function field(label,props,hint){
  var id='dk-i'+(++fields);
  var input=el(props.options?'select':'input',Object.assign({id:id,class:'field'},props,{options:null}),(props.options||[]).map(function(o){
    return el('option',{value:o[0],selected:o[2]||null},o[1])}));
  var help=hint?el('p',{class:'hint',id:id+'h'},hint):null;
  if(help)input.setAttribute('aria-describedby',id+'h');
  return {input:input,hint:help,el:el('div',null,el('label',{'for':id},label),input,help)};
}
function checkbox(text,sub,checked){
  var input=el('input',{type:'checkbox'});input.checked=!!checked;
  return {input:input,el:el('label',{class:'dk-check'},input,el('span',null,text,sub?el('small',null,sub):null))};
}

/* ---- taking a drive into use, erasing it, letting it go */
function slug(title,own){
  var s=title.toLowerCase().replace(/æ/g,'ae').replace(/ø/g,'oe').replace(/å/g,'aa').normalize('NFD').replace(/[\u0300-\u036f]/g,'')
    .replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'').slice(0,28).replace(/-+$/,'');
  if(s.length<2)s='drev';
  var taken={system:1};
  if(S.d){S.d.places.concat(S.d.bad_places).forEach(function(p){taken[p.id]=1});S.d.drives.forEach(function(x){if(x.name!==own)taken[x.name]=1})}
  var out=s,n=1;
  while(taken[out])out=s+'-'+(++n);
  return out;
}
function placeFields(title){
  var name=field(t('Hvad skal drevet hedde?'),{type:'text',maxlength:40,value:title,autocomplete:'off'});
  var free=field(t('Hold altid så meget fri (GB)'),{type:'number',min:0,max:100000,step:1,value:'5',inputmode:'numeric'},t('Apps og delte mapper stopper med at skrive, før drevet er helt fuldt.'));
  return {name:name,free:free,el:[name.el,el('details',null,el('summary',null,KW.icon('chevron-down'),t('Flere valg')),free.el)],
    ready:function(){var v=Number(free.input.value);return !!name.input.value.trim()&&free.input.value!==''&&v>=0&&v<=100000},
    spec:function(own){return {name:own||slug(name.input.value,own),title:name.input.value.trim(),min_free_gb:Number(free.input.value)}}};
}
function adopt(disk,parts,own){
  var usb=disk&&disk.transport==='usb';
  var title=own||(parts[0].label||'').slice(0,40)||(usb?t('USB-disken'):t('Ekstra disk'));
  var p=placeFields(title),picks=[];
  if(parts.length>1)picks=parts.map(function(x,i){
    var input=el('input',{type:'radio',name:'dk-part',value:x.uuid});input.checked=!i;
    return {input:input,el:el('label',{class:'choice'},input,el('span',null,(x.label||x.kname)+', '+KW.size(x.size),el('small',null,x.fstype)))};
  });
  form({title:t('Brug filerne på drevet'),sub:disk?diskName(disk):own,ok:t('Brug filerne'),busy:t('Tager drevet i brug…'),
    body:[el('p',null,t('Intet bliver slettet. Drevet får sit eget sted, som apps, delte mapper og filer kan bruge.')),
      picks.length?[el('label',null,t('Hvilken del?')),picks.map(function(x){return x.el})]:null,p.el],
    ready:p.ready,
    submit:function(){
      var chosen=picks.length?picks.filter(function(x){return x.input.checked})[0].input.value:parts[0].uuid;
      return post(Object.assign({do:'disks',verb:'adopt',uuid:chosen},p.spec(own)));
    },
    done:function(r){
      KW.toast(t('{0} er klar til brug',r.place&&r.place.name||title)+(r.chowned?' '+t('Ejeren af drevets øverste mappe er ændret til root.'):''));
      loadDisks();loadShares();
    }});
}
function erase(disk){
  var p=placeFields(disk.transport==='usb'?t('USB-disken'):t('Ekstra disk'));
  var serial=field(t('Skriv serienummeret for at bekræfte'),{type:'text',autocomplete:'off',autocapitalize:'off',autocorrect:'off',spellcheck:'false',class:'field dk-serial'},t('Præcis som det står herover, med store og små bogstaver.'));
  var on=disk.parts.map(function(x){return el('div',null,[x.label||x.kname,x.fstype||t('intet filsystem'),KW.size(x.size)].join(' · '))});
  form({title:t('Slet og klargør disken'),ok:t('Slet alt og klargør'),busy:t('Starter…'),danger:true,
    body:[el('div',{class:'msg error'},KW.icon('alert-triangle'),el('div',null,t('Alt på disken bliver slettet for altid. Det kan ikke fortrydes.'))),
      el('ul',{class:'dk-facts'},
        el('li',null,el('span',null,t('Model')),el('span',null,disk.model||t('ukendt'))),
        el('li',null,el('span',null,t('Størrelse')),el('span',null,KW.size(disk.size))),
        el('li',null,el('span',null,t('Serienummer')),el('code',null,disk.serial)),
        el('li',null,el('span',null,t('På disken nu')),el('span',null,on.length?on:t('Intet. Disken er tom.')))),
      p.el,serial.el],
    ready:function(){return p.ready()&&serial.input.value.trim()===disk.serial},
    submit:function(){return post(Object.assign({do:'disks',verb:'format',disk:disk.id,serial:serial.input.value.trim()},p.spec()))},
    done:function(r){KW.toast(t('Klargøringen er startet'));seen[r.job]='queued';KW.store.refresh();loadDisks()}});
}
function release(name,title){
  form({title:t('Frigiv {0}?',title),ok:t('Frigiv'),busy:t('Frigiver…'),
    body:[el('p',null,t('Filerne bliver liggende på drevet. Bagefter kan det tages ud af maskinen.'))],
    submit:function(){return post({do:'disks',verb:'release',name:name})},
    done:function(){KW.toast(t('{0} er frigivet',title));loadDisks();loadShares()}});
}

/* ---- shared folders */
function list(names){
  if(names.length<2)return names.join('');
  return t('{0} og {1}',names.slice(0,-1).join(', '),names[names.length-1]);
}
function who(s){
  if(s.time_machine)return t('Backup af Mac, højst {0}',KW.size(s.tm_gb*1e9));
  if(s.guest==='write')return t('Alle kan læse og skrive uden adgangskode');
  var out=[];
  var all=S.sh.users.length>1&&s.write.length===S.sh.users.length;
  if(all)out.push(t('Alle personer kan læse og skrive'));
  else if(s.write.length)out.push(t('{0} kan ændre',list(s.write)));
  if(s.guest==='read')out.push(t('alle andre kan se'));
  else if(s.read.length)out.push(t('{0} kan se',list(s.read)));
  return out.join(', ')||t('Ingen har adgang');
}
function stateNote(s){
  if(s.state!=='ok')return note(s.state==='nodrive'||s.state==='missing'||s.state==='link'?'bad':'warn',say(s.why));
  if(s.needs_rights)return note('warn',t('Nogle filer kan ikke åbnes af andre. Ret rettighederne.'));
  if(!s.writable&&(s.write.length||s.guest==='write'))return note('warn',t('Lige nu kan mappen kun læses.'));
  return null;
}
function shareCard(s){
  return el('article',{class:'dk-share'},
    el('button',{type:'button',class:'dk-open','data-k':'share:'+s.name,'aria-haspopup':'dialog',onclick:function(){details(s.name)}},el('b',null,s.name),el('span',null,who(s))),
    stateNote(s),
    el('div',{class:'dk-addr'},el('code',null,s.mac),copyBtn(s.mac,t('Kopiér adressen til {0}',s.name),'copy:'+s.name)));
}
function usable(){return S.sh.places.filter(function(p){return p.usable})}
function shareJobs(){
  return S.jobs.filter(function(j){return (j.what==='share-rights'||j.what==='share-empty')&&(running(j)||(j.state==='failed'&&recent(j)&&!dismissed(j.id)))}).slice(0,3);
}
function shareJob(j){
  var rights=j.what==='share-rights';
  if(running(j))return el('div',{class:'dk-box job',role:'status'},el('div',null,el('b',null,rights?t('Retter rettigheder'):t('Tømmer papirkurven')),
    j.state==='queued'?t('Venter på tur'):t('Det kan tage lidt, hvis mappen er stor.')),el('div',{class:'bar',role:'progressbar'},el('i')),el('div',{class:'actions'},logButton(j,t('Log'))));
  return el('div',{class:'dk-box bad',role:'alert'},el('h3',null,rights?t('Rettighederne blev ikke rettet'):t('Papirkurven blev ikke tømt')),el('p',null,say(j.error||j.step)),
    el('div',{class:'actions'},logButton(j,t('Log')),btn(t('Luk besked'),function(){dismiss(j.id)},'quiet','dis:'+j.id)));
}

/* installing Samba: one button, its progress, then the setup */
function pending(){return kept('sessionStorage','kw-share-install')}
function installJob(){
  var id=(S.feat&&S.feat.job)||(pending()&&pending().id);
  if(!id)return null;
  var j=S.jobs.filter(function(x){return x.id===id})[0];
  if(j)return j;
  return S.feat&&S.feat.job===id?{id:id,state:'queued',step:''}:pending()&&!pending().seen?{id:id,state:'queued',step:''}:null;
}
function install(button){
  button.disabled=true;
  post({do:'feature',verb:'install',name:'shares'}).then(function(r){
    kept('sessionStorage','kw-share-install',{id:r.job,at:Date.now()});S.setupErr='';draw();KW.store.refresh();loadFeatures();
  }).catch(function(e){button.disabled=false;KW.toast(e.message,'bad');loadShares();loadFeatures()});
}
function setup(){
  if(S.setup==='busy')return;
  S.setup='busy';S.setupErr='';draw();
  post({do:'share',verb:'setup'}).then(function(){S.setup='';kept('sessionStorage','kw-share-install',null);KW.toast(t('Deling er slået til'));loadShares()},
    function(e){S.setup='';S.setupErr=e.message;kept('sessionStorage','kw-share-install',null);loadShares()}).then(draw);
}
function afterInstall(){
  var j=installJob();
  if(pending()&&S.sh&&S.sh.installed&&!S.sh.ready&&!running(j)&&!(j&&j.state==='failed'))setup();
  else if(pending()&&S.sh&&S.sh.ready&&!running(j))kept('sessionStorage','kw-share-install',null);
}
var ABOUT='Del mapper med computere og telefoner i huset. Kiosk Warden henter det nødvendige (Samba) og sætter det sikkert op. Det tager et par minutter.';
function installView(){
  var j=installJob(),f=S.feat;
  if(S.setup==='busy')return el('div',{class:'dk-box',role:'status'},el('h3',null,t('Installerer deling')),steps(INSTALL_STEPS,{state:'running',step:'Sætter delingen op'},['Sætter delingen op']));
  if(j&&running(j))return el('div',{class:'dk-box',role:'status'},el('h3',null,t('Installerer deling')),el('p',null,t('Du kan godt lukke siden imens.')),
    steps(INSTALL_STEPS,j,['Sætter delingen op']),el('div',{class:'actions'},logButton(j,t('Installation af deling'))));
  if(j&&j.state==='failed'&&!S.sh.ready)return el('div',{class:'dk-box bad',role:'alert'},el('h3',null,t('Installationen mislykkedes')),el('p',null,say(j.error)),steps(INSTALL_STEPS,j),
    el('div',{class:'actions'},btn(t('Prøv igen'),function(e){install(e.currentTarget)},'primary','install'),logButton(j,t('Installation af deling'))));
  if(S.sh.installed){
    var again=S.sh.users.length||S.sh.shares.length;
    return el('div',{class:'dk-box'+(S.setupErr?' bad':'')},el('h3',null,again?t('Delingen kører ikke'):t('Deling er installeret, men ikke slået til')),
      el('p',null,S.setupErr||(again?t('Mapperne kan ikke åbnes fra andre maskiner lige nu.'):t('Tryk for at sætte den op. Intet bliver delt, før du selv vælger en mappe.'))),
      el('div',{class:'actions'},btn(again?t('Start deling igen'):t('Slå deling til'),setup,'primary','setup')));
  }
  return el('div',{class:'dk-box'},el('h3',null,t('Deling er ikke installeret endnu')),el('p',null,t(ABOUT)),
    f&&f.partial?el('p',null,t('En tidligere installation blev ikke færdig.')):null,
    f===null?el('p',null,t('Installationen kan ikke startes herfra på denne maskine. Opdater Kiosk Warden og serverdelen.'))
      :f?el('div',{class:'actions'},btn(f.partial?t('Gør installationen færdig'):t('Installér deling'),function(e){install(e.currentTarget)},'primary','install','download')):null);
}
function drawShares(){
  var sh=S.sh;
  var whole=!S.d&&S.dErr&&helperState()!=='silent';
  box.dkShares.parentNode.hidden=!!whole;
  var add=sh&&sh.ready&&!sh.broken&&usable().length&&!S.setup;
  region(box.dkShareHead,[!!add],function(){return [el('h2',null,t('Delt på netværket')),add?btn(t('Del en mappe'),function(){shareForm()},'','add-share','plus'):null]});
  var j=sh?installJob():null;
  var key=[!!sh,S.shErr&&S.shErr.error,S.setup,S.setupErr,sh&&[sh.installed,sh.ready,sh.broken,sh.shares,sh.users.length,sh.places.map(function(p){return [p.id,p.usable]})],
    S.feat===undefined?'?':S.feat,j&&[j.id,j.state,j.step,j.error],shareJobs().map(function(x){return [x.id,x.state,x.error]})];
  region(box.dkShares,key,function(){
    var retry=btn(t('Prøv igen'),loadShares,'','retry-shares','refresh');
    if(!sh&&!S.shErr)return el('div',{class:'dk-box',role:'status'},el('p',null,t('Henter delte mapper…')));
    if(!sh)return el('div',{class:'dk-box'},el('h3',null,t('Delte mapper kan ikke læses lige nu')),el('p',null,say(S.shErr.error)),el('div',{class:'actions'},retry));
    var out=[];
    if(S.shErr)out.push(el('div',{class:'banner warn'},KW.shape('warn'),el('div',null,say(S.shErr.error)),retry));
    if(sh.broken)out.push(el('div',{class:'banner bad',role:'alert'},KW.shape('bad'),el('div',null,say(sh.broken))));
    if(!sh.installed||!sh.ready||S.setup||(j&&running(j))){
      out.push(installView());
      if(!sh.shares.length||!sh.installed)return out;
    }
    out=out.concat(shareJobs().map(shareJob));
    if(sh.shares.length)out.push(el('div',{class:'dk-shares'},sh.shares.map(shareCard)));
    else if(!usable().length)out.push(el('div',{class:'dk-box'},el('h3',null,t('Der er intet sted at dele fra endnu')),
      el('p',null,t('Delte mapper kan ikke ligge på systemdisken. Sæt et drev i, og tag det i brug herover.'))));
    else out.push(el('div',{class:'dk-box'},el('h3',null,t('Ingen mapper er delt endnu')),
      el('p',null,t('Del en mappe, så computere og telefoner i huset kan gemme og hente filer.')),
      el('div',{class:'actions'},btn(t('Del din første mappe'),function(){shareForm()},'primary','first-share','plus'))));
    return out;
  });
}

function addressRow(label,value,k){
  return el('li',null,el('span',null,label),el('code',null,value),copyBtn(value,t('Kopiér adressen til {0}',label),k));
}
function details(name){
  var s=S.sh.shares.filter(function(x){return x.name===name})[0];
  if(!s)return;
  var trash=el('span',null,t('Henter…'));
  var emptyBtn=btn(t('Tøm'),function(){
    KW.confirm({title:t('Tøm papirkurven i {0}?',name),text:t('Filerne i papirkurven bliver slettet for altid.'),button:t('Tøm papirkurven'),danger:true}).then(function(yes){
      if(!yes)return;
      post({do:'share',verb:'empty',name:name}).then(function(r){seen[r.job]='queued';d.close();KW.store.refresh()},function(e){KW.toast(e.message,'bad')});
    });
  });
  emptyBtn.hidden=true;
  var access=[];
  s.write.forEach(function(u){access.push([u,t('Kan ændre')])});
  s.read.forEach(function(u){access.push([u,t('Kan se')])});
  if(s.guest)access.push([t('Alle uden adgangskode'),s.guest==='write'?t('Kan ændre'):t('Kan se')]);
  var reach=s.state==='ok'||s.state==='full'||s.state==='empty';
  var body=[
    stateNote(s)?el('div',{class:'banner '+(s.state==='nodrive'||s.state==='missing'||s.state==='link'?'bad':'warn')},el('div',null,s.state!=='ok'?say(s.why):s.needs_rights?t('Nogle filer i mappen kan ikke åbnes af dem, der deler den.'):t('Lige nu kan mappen kun læses.'))):null,
    s.needs_rights?el('p',null,btn(t('Ret rettigheder'),function(e){
      e.currentTarget.disabled=true;
      post({do:'share',verb:'rights',name:name}).then(function(r){seen[r.job]='queued';d.close();KW.store.refresh()},function(x){KW.toast(x.message,'bad')});
    },'primary')):null,
    el('h3',{class:'dk-h3'},t('Åbn mappen fra en computer')),
    el('p',{class:'dk-help'},t('Mac: Finder, Gå, Opret forbindelse til server. Windows: skriv adressen i adresselinjen i Stifinder.')),
    el('ul',{class:'dk-facts'},addressRow('Mac',s.mac,'mac'),addressRow('Windows',s.windows,'win')),
    s.mac_ip?el('details',null,el('summary',null,KW.icon('chevron-down'),t('Virker navnet ikke?')),
      el('ul',{class:'dk-facts'},addressRow('Mac',s.mac_ip,'mac-ip'),addressRow('Windows',s.windows_ip,'win-ip'))):null,
    el('h3',{class:'dk-h3'},t('Hvem har adgang')),
    access.length?el('ul',{class:'dk-facts'},access.map(function(a){return el('li',null,el('span',null,a[0]),el('span',null,a[1]))})):el('p',{class:'dk-help'},t('Ingen har adgang')),
    el('h3',{class:'dk-h3'},t('Mappen')),
    el('ul',{class:'dk-facts'},
      el('li',null,el('span',null,t('Ligger på')),el('span',null,say(s.place_name)+', '+(s.folder==='/'?t('hele drevet'):s.folder))),
      s.time_machine?el('li',null,el('span',null,'Time Machine'),el('span',null,t('Højst {0}',KW.size(s.tm_gb*1e9)))):null,
      s.recycle&&reach?el('li',null,el('span',null,t('Papirkurv')),trash,emptyBtn):null)
  ];
  var remove=el('button',{type:'button',class:'btn danger left'},t('Stop deling'));
  var edit=btn(t('Ret'),function(){d.close();shareForm(s)},'primary','edit');
  var open=hasFiles&&(s.read.length||s.write.length)&&(s.state==='ok'||s.state==='full')
    ?el('a',{class:'btn',href:'/files?root='+encodeURIComponent('share:'+name),'data-k':'open-share'},KW.icon('folder'),t('Åbn i Filer')):null;
  var d=KW.dialog({title:name,sub:who(s),body:body,foot:[remove,open,edit]});
  remove.addEventListener('click',function(){
    d.close();
    form({title:t('Stop med at dele {0}?',name),ok:t('Stop deling'),busy:t('Stopper…'),danger:true,
      body:[el('p',null,t('Filerne bliver liggende. Mappen kan bare ikke længere åbnes fra andre maskiner.'))],
      submit:function(){return post({do:'share',verb:'remove',name:name})},
      done:function(){KW.toast(t('{0} deles ikke længere',name));loadShares()}});
  });
  if(s.recycle&&reach)KW.get('/api/shares/get?name='+encodeURIComponent(name)).then(function(r){
    var n=r.ok&&r.share?r.share.trash_bytes:null;
    trash.textContent=n==null?t('Størrelsen kan ikke læses'):n?KW.size(n):t('Tom');
    emptyBtn.hidden=!n;
  },function(){trash.textContent=t('Størrelsen kan ikke læses')});
}

var rightsNo=0;
function rightsRow(user,value){
  var name='dk-r'+(++rightsNo),inputs=[];
  var seg=el('div',{class:'dk-seg',role:'radiogroup','aria-label':user},[['','Ingen'],['read','Se'],['write','Ændre']].map(function(o){
    var input=el('input',{type:'radio',name:name,value:o[0]});input.checked=value===o[0];inputs.push(input);
    return el('label',null,input,el('span',null,t(o[1])));
  }));
  return {user:user,value:function(){return inputs.filter(function(i){return i.checked})[0].value},el:el('div',{class:'dk-person'},el('b',null,user),seg)};
}
function shareForm(old){
  var places=usable(),rows={},d;
  var name=old?null:field(t('Navn'),{type:'text',maxlength:40,autocomplete:'off',placeholder:t('fx Familie')},t('Det navn ses på computerne.'));
  var place=old?null:field(t('Hvor skal mappen ligge?'),{options:places.map(function(p){
    return [p.id,say(p.name)+(p.free_gb!=null?' ('+t('{0} ledig',KW.size(p.free_gb*1e9))+')':'')]})});
  var folder=old?null:field(t('Mappe'),{type:'text',autocomplete:'off',autocapitalize:'off',spellcheck:'false'},' ');
  function folderHint(){
    var p=places.filter(function(x){return x.id===place.input.value})[0];
    var auto='delt/'+(name.input.value.trim()||t('navn'));
    folder.input.placeholder=auto;
    folder.hint.textContent=p&&p.drive?t('Lad feltet stå tomt for en ny mappe. Skriv / for at dele hele drevet.'):t('Lad feltet stå tomt for en ny mappe. En anden mappe skal ligge under delt/ eller filer/.');
  }
  var people=el('fieldset',{class:'dk-rights'});
  function drawPeople(){
    var keep={};
    Object.keys(rows).forEach(function(u){keep[u]=rows[u].value()});
    rows={};
    var users=S.sh.users.map(function(u){return u.name});
    people.replaceChildren();
    users.forEach(function(u){
      var was=u in keep?keep[u]:old?(old.write.indexOf(u)>=0?'write':old.read.indexOf(u)>=0?'read':''):users.length===1?'write':'';
      rows[u]=rightsRow(u,was);people.appendChild(rows[u].el);
    });
    KW.add(people,users.length?null:el('p',{class:'dk-help'},t('Der er ingen personer endnu. Opret en, der kan logge ind.')),
      btn(t('Tilføj en person'),function(){userForm(function(u){
        S.sh.users=S.sh.users.filter(function(x){return x.name!==u}).concat({name:u,login:u,enabled:true,password_set:true,shares:[]});
        drawPeople();d.check();loadShares();
      })},'quiet',null,'plus'));
  }
  drawPeople();
  var guest=field(t('Alle andre uden adgangskode'),{options:[['','Ingen adgang'],['read','Kan se'],['write','Kan ændre']].map(function(o){
    return [o[0],t(o[1]),old&&old.guest===o[0]]})});
  var accept=checkbox(t('Jeg ved, at alle på netværket så kan åbne mappen uden adgangskode'));
  var tm=checkbox(t('Brug til Time Machine'),t('Backup af en Mac. Kræver en person, der må ændre.'),old&&old.time_machine);
  var limit=field(t('Time Machine må højst fylde (GB)'),{type:'number',min:10,max:100000,step:10,value:String(old&&old.tm_gb||500),inputmode:'numeric'});
  var trash=checkbox(t('Gem slettede filer i en papirkurv'),null,old?old.recycle:true);
  function sync(){
    var g=guest.input.value;
    accept.el.hidden=!g||(old&&old.guest===g);
    limit.el.hidden=!tm.input.checked;
    trash.el.hidden=tm.input.checked;
  }
  if(!old){
    name.input.addEventListener('input',folderHint);
    place.input.addEventListener('change',folderHint);
    folderHint();
  }
  sync();
  d=form({title:old?t('Ret {0}',old.name):t('Del en mappe'),sub:old?say(old.place_name)+', '+old.folder:null,
    ok:old?t('Gem'):t('Del mappen'),busy:old?t('Gemmer…'):t('Deler mappen…'),
    body:[old?null:[name.el,place.el,folder.el],el('label',null,t('Hvem må bruge den?')),people,guest.el,accept.el,tm.el,limit.el,trash.el],
    ready:function(){sync();return (old||!!name.input.value.trim())&&(accept.el.hidden||accept.input.checked)&&(!tm.input.checked||Number(limit.input.value)>=10)},
    submit:function(){
      var spec={read:[],write:[],guest:guest.input.value,time_machine:tm.input.checked,tm_gb:tm.input.checked?Number(limit.input.value):0,recycle:!tm.input.checked&&trash.input.checked};
      Object.keys(rows).forEach(function(u){var v=rows[u].value();if(v)spec[v].push(u)});
      if(!accept.el.hidden&&accept.input.checked)spec.accept=true;
      if(old)return post({do:'share',verb:'edit',name:old.name,spec:spec});
      spec.place=place.input.value;
      if(folder.input.value.trim())spec.folder=folder.input.value.trim();
      return post({do:'share',verb:'add',name:name.input.value.trim(),spec:spec});
    },
    done:function(r){
      var made=old?old.name:name.input.value.trim();
      KW.toast(old?t('{0} er gemt',made):t('{0} er delt',made));
      KW.get('/api/shares').then(function(x){if(x.ok){S.sh=x;draw();details(made)}},function(){loadShares()});
    }});
}

/* ---- people */
function passwordField(label){
  var p=field(label,{type:'password',autocomplete:'new-password',maxlength:127},t('Mindst 8 tegn.'));
  var show=el('button',{type:'button',class:'btn','aria-pressed':'false'},t('Vis'));
  show.addEventListener('click',function(){var on=p.input.type==='password';p.input.type=on?'text':'password';show.setAttribute('aria-pressed',String(on));show.textContent=on?t('Skjul'):t('Vis')});
  var row=el('div',{class:'dk-pw'});
  p.el.insertBefore(row,p.hint);
  KW.add(row,p.input,show);
  return p;
}
function userForm(done){
  var name=field(t('Brugernavn'),{type:'text',maxlength:28,autocomplete:'off',autocapitalize:'none',spellcheck:'false'},t('Små bogstaver a-z, tal, - og _. Skrives på computeren, når den forbinder.'));
  var pw=passwordField(t('Adgangskode'));
  name.input.addEventListener('input',function(){var v=name.input.value.toLowerCase();if(v!==name.input.value)name.input.value=v});
  form({title:t('Tilføj en person'),ok:t('Tilføj'),busy:t('Opretter…'),body:[name.el,pw.el],
    ready:function(){return /^[a-z][a-z0-9_-]{0,27}$/.test(name.input.value)&&pw.input.value.length>=8},
    submit:function(){return post({do:'share-user',verb:'add',name:name.input.value,password:pw.input.value})},
    done:function(){var u=name.input.value;if(done)done(u);else{KW.toast(t('{0} kan nu logge ind',u));loadShares()}}});
}
function passwordForm(u){
  var pw=passwordField(t('Ny adgangskode'));
  form({title:t('Ny adgangskode til {0}',u.name),ok:t('Gem'),busy:t('Gemmer…'),body:[pw.el],
    ready:function(){return pw.input.value.length>=8},
    submit:function(){return post({do:'share-user',verb:'password',name:u.name,password:pw.input.value})},
    done:function(){KW.toast(t('Adgangskoden er ændret'));loadShares()}});
}
function removeUser(u){
  form({title:t('Fjern {0}?',u.name),ok:t('Fjern'),busy:t('Fjerner…'),danger:true,
    body:[el('p',null,t('Personen kan ikke længere logge ind. Filerne bliver liggende.'))],
    submit:function(){return post({do:'share-user',verb:'remove',name:u.name})},
    done:function(r){KW.toast(r.no_access&&r.no_access.length?t('{0} er fjernet. Ingen kan nu åbne: {1}',u.name,r.no_access.join(', ')):t('{0} er fjernet',u.name));loadShares()}});
}
function toggleUser(u){
  post({do:'share-user',verb:u.enabled?'disable':'enable',name:u.name}).then(function(){
    KW.toast(u.enabled?t('{0} er slået fra',u.name):t('{0} er slået til',u.name));loadShares();
  },function(e){KW.toast(e.message,'bad')});
}
function personRow(u){
  var info=[u.shares.length?t('Har adgang til {0}',list(u.shares)):t('Har ikke adgang til nogen mapper endnu')];
  if(u.login!==u.name)info.unshift(t('Logger ind som {0}',u.login));
  var item=function(text,ico,fn,k){return el('button',{type:'button','data-k':k,onclick:fn},KW.icon(ico),el('span',null,text))};
  return el('li',{class:'r'},el('div',{class:'who'},el('span',{class:'dk-ini','aria-hidden':'true'},u.name.slice(0,2)),
      el('div',null,el('b',null,u.name),el('small',null,info.join(' · ')),
        u.enabled?null:el('small',null,KW.state('off',t('Slået fra'))),
        u.password_set?null:el('small',null,KW.state('warn',t('Mangler en adgangskode'))))),
    el('span',{class:'menu end'},el('button',{type:'button',class:'iconbtn','data-menu-toggle':true,'aria-expanded':'false','aria-label':t('Valg for {0}',u.name),'data-k':'menu:'+u.name},KW.icon('dots')),
      el('div',{class:'drop'},item(t('Ny adgangskode'),'key',function(){passwordForm(u)},'pw:'+u.name),
        item(u.enabled?t('Slå fra'):t('Slå til'),'power',function(){toggleUser(u)},'toggle:'+u.name),
        item(t('Fjern'),'trash',function(){removeUser(u)},'del:'+u.name))));
}
function drawPeople(){
  var sh=S.sh,show=!!(sh&&sh.installed&&(sh.ready||sh.users.length));
  box.dkPeople.parentNode.hidden=!show||box.dkShares.parentNode.hidden;
  if(!show)return;
  region(box.dkPeopleHead,[sh.ready],function(){return [el('h2',null,t('Personer, der må logge ind')),sh.ready?btn(t('Tilføj en person'),function(){userForm()},'','add-user','plus'):null]});
  region(box.dkPeople,[sh.users],function(){
    return sh.users.length?el('ul',{class:'rows dk-people'},sh.users.map(personRow))
      :el('div',{class:'dk-box'},el('h3',null,t('Ingen personer endnu')),el('p',null,t('Opret en person med en adgangskode, så computeren kan logge ind på de delte mapper.')));
  });
}

/* The menu opens upwards, clear of the dock; scroll to it when it starts above the view. */
box.dkPeople.addEventListener('click',function(e){
  var menu=e.target.closest('[data-menu-toggle]')&&e.target.closest('.menu');
  if(menu)setTimeout(function(){if(menu.hasAttribute('data-open'))menu.querySelector('.drop').scrollIntoView({block:'nearest'})},0);
});

/* ---- together */
var anchored=false;
function draw(){
  drawTop();drawPlaces();drawNew();drawOther();drawShares();drawPeople();
  if(!anchored&&(S.d||S.dErr)&&(S.sh||S.shErr)){
    anchored=true;
    var to=/^#(delt|personer)$/.test(location.hash)&&document.getElementById(location.hash.slice(1));
    if(to)to.scrollIntoView();
  }
}
KW.store.on(function(data){
  S.server=data.server;
  S.jobs=(data.server&&data.server.jobs)||[];
  var p=pending();
  if(p&&!p.seen&&S.jobs.some(function(j){return j.id===p.id}))kept('sessionStorage','kw-share-install',{id:p.id,seen:true});
  else if(p&&!p.seen&&data.server&&data.server.jobs&&Date.now()-p.at>60000)kept('sessionStorage','kw-share-install',null);
  track();
  afterInstall();
  draw();
});
/* A drive that is plugged in shows up by itself. */
setInterval(function(){if(!document.hidden)reload()},20000);
document.addEventListener('visibilitychange',function(){if(!document.hidden)reload()});
draw();
reload();
"""

EN = {**api_disks.EN, **api_shares.EN}
EN.update({
    # the optional package, as the helper words it
    "Der er ikke plads nok på systemdisken: ": "There is not enough room on the system disk: ",
    " GB ledig, og der skal bruges ": " GB free, and this needs ",
    "Pakkerne kan ikke installeres: ": "The packages cannot be installed: ",
    "Installationen lykkedes ikke. Se jobbets log, og prøv igen.": "The installation did not succeed. See the job's log and try again.",
    " blev ikke installeret. Se jobbets log.": " was not installed. See the job's log.",
    "Installationen ville fjerne pakken ": "The installation would remove the package ",
    "Installationen ville nedgradere pakken ": "The installation would downgrade the package ",
    "Installationen ville også opdatere ": "The installation would also upgrade ",
    ", som huset bruger lige nu. Kør systemopdateringerne først, og prøv igen.": ", which the house is using right now. Run the system updates first and try again.",
    ". Intet er ændret.": ". Nothing has been changed.",
    "En tidligere installation er ikke færdig, og den kunne ikke færdiggøres. Se jobbets log.": "An earlier installation is not finished and could not be completed. See the job's log.",
    "Holder de nye tjenester lukket": "Keeping the new services closed",
    "Henter pakkelisterne": "Fetching the package lists",
    "Undersøger, hvad der skal installeres": "Checking what has to be installed",
    "Installerer pakkerne": "Installing the packages",
    "Færdiggør en afbrudt installation": "Finishing an interrupted installation",
    "Gør klar": "Getting ready",
    "Sætter delingen op": "Setting up sharing",
    # places
    "Stedet kan ikke bruges": "The place cannot be used",
    "Drevet er ikke sat i eller ikke monteret. Sæt det i, og prøv igen.": "The drive is not connected or not mounted. Connect it and try again.",
    "Mappen findes ikke eller går gennem en genvej": "The folder does not exist or goes through a link",
    "Mappen eller en mappe over den kan ændres af andre end root": "The folder or one above it can be changed by others than root",
    "Mappen kan ikke læses": "The folder cannot be read",
    "Systemdisken": "System disk",
    "Serverdelen har ikke lov til at køre endnu.": "The server part is not allowed to run yet.",
    "Serverdelen kunne ikke startes.": "The server part could not be started.",
    # the page
    "Henter drevene…": "Fetching the drives…",
    "Hver disk bliver spurgt om sit helbred. Det kan tage nogle sekunder.": "Every disk is asked about its health. This can take a few seconds.",
    "Serverdelen opdaterer sig selv…": "The server part is updating itself…",
    "Siden henter drevene, så snart den er færdig. Sker der ikke noget, så kør kommandoen i en terminal på maskinen.":
        "The page fetches the drives as soon as it is done. If nothing happens, run the command in a terminal on the machine.",
    "Den opdateres med et tryk under Opdateringer. Alt andet kører videre imens.":
        "It is updated with one press under Updates. Everything else keeps running meanwhile.",
    "Gå til Opdateringer": "Go to Updates",
    "Serverdelen er for gammel til drevene": "The server part is too old for the drives",
    "Kør kommandoen i en terminal på maskinen, og prøv så igen.": "Run the command in a terminal on the machine, then try again.",
    "Drevene kan ikke læses lige nu": "The drives cannot be read right now",
    "Kopiér kommandoen": "Copy the command", "Prøv igen": "Try again",
    "Det viste er fra kl. {0}.": "What you see is from {0}.",
    "{0} melder selv fejl": "{0} reports that it is failing", "En disk": "A disk",
    "Tag en kopi af dine filer nu, og skift disken.": "Copy your files now and replace the disk.",
    "{0} procent brugt": "{0} per cent used", "Pladsen er ukendt": "The space is unknown", "procent": "per cent",
    "Mapper og apps": "Folders and apps", "Apps og mapper": "Apps and folders", "Filer": "Files", "Backupper": "Backups",
    "Papirkurv": "Trash", "Maskiner": "Machines", "Reservens kopi og andet": "The standby's copy and other", "Ubuntu og andet": "Ubuntu and other",
    "Andet": "Other", "Det fylder": "What takes up the space",
    "Sund": "Healthy", "Hold øje med den": "Keep an eye on it", "Melder fejl": "Reports errors", "Sover": "Asleep",
    "Helbred ukendt": "Health unknown", "Disk": "Disk",
    "ledig": "free", "ledig plads ukendt": "free space unknown", "Åbn {0}": "Open {0}", "Åbn": "Open", "Frigiv": "Release",
    "Beskyttet": "Protected", "Deler pladsen med {0}.": "Shares the space with {0}.",
    "Der er så mange filer, at ikke alt er talt med.": "There are so many files that not everything is counted.",
    "Klargør {0}": "Preparing {0}", "Tag ikke disken ud, og sluk ikke maskinen.": "Do not unplug the disk or turn off the machine.",
    "Klargøring af disk": "Preparing a disk", "Klargøringen af disken mislykkedes": "Preparing the disk failed",
    "Vis log": "Show log", "Luk besked": "Dismiss", "Venter på tur": "Waiting its turn",
    "Der er sat et USB-drev i": "A USB drive has been plugged in", "Der er en disk, der ikke er i brug": "There is a disk that is not in use",
    "{0} med filer på. Vil du bruge det?": "{0} with files on it. Do you want to use it?",
    "{0}, tomt. Det skal klargøres, før det kan bruges.": "{0}, empty. It must be prepared before it can be used.",
    "Brug filerne": "Use the files", "Slet og klargør": "Erase and prepare", "Der er mere på {0}": "There is more on {0}",
    "En del af disken på {0} med filer er ikke i brug.": "A part of the disk of {0} with files is not in use.",
    "Drevet {0} er ikke taget helt i brug": "The drive {0} is not completely in use", "Drevet {0} er ikke sat i": "The drive {0} is not connected",
    "Tag det i brug for at bruge filerne, eller frigiv det.": "Take it into use to use the files, or release it.",
    "Sæt det i igen, eller frigiv det.": "Plug it in again, or release it.", "Tag i brug": "Use it",
    "Andre diske": "Other disks", "Låst": "Locked",
    "Annullér": "Cancel",
    "Hvad skal drevet hedde?": "What should the drive be called?", "Hold altid så meget fri (GB)": "Always keep this much free (GB)",
    "Apps og delte mapper stopper med at skrive, før drevet er helt fuldt.": "Apps and shared folders stop writing before the drive is completely full.",
    "Flere valg": "More options", "USB-disken": "The USB disk", "Ekstra disk": "Extra disk",
    "Brug filerne på drevet": "Use the files on the drive", "Tager drevet i brug…": "Taking the drive into use…",
    "Intet bliver slettet. Drevet får sit eget sted, som apps, delte mapper og filer kan bruge.": "Nothing is erased. The drive gets its own place, which apps, shared folders and files can use.",
    "Hvilken del?": "Which part?", "{0} er klar til brug": "{0} is ready to use",
    "Ejeren af drevets øverste mappe er ændret til root.": "The owner of the drive's top folder was changed to root.",
    "Skriv serienummeret for at bekræfte": "Type the serial number to confirm",
    "Præcis som det står herover, med store og små bogstaver.": "Exactly as shown above, with capital and small letters.",
    "intet filsystem": "no file system", "Slet og klargør disken": "Erase and prepare the disk", "Slet alt og klargør": "Erase everything and prepare",
    "Starter…": "Starting…", "Alt på disken bliver slettet for altid. Det kan ikke fortrydes.": "Everything on the disk is erased for good. It cannot be undone.",
    "Model": "Model", "ukendt": "unknown", "Størrelse": "Size", "Serienummer": "Serial number", "På disken nu": "On the disk now",
    "Intet. Disken er tom.": "Nothing. The disk is empty.", "Klargøringen er startet": "Preparing has started",
    "Frigiv {0}?": "Release {0}?", "Frigiver…": "Releasing…",
    "Filerne bliver liggende på drevet. Bagefter kan det tages ud af maskinen.": "The files stay on the drive. Afterwards it can be unplugged.",
    "{0} er frigivet": "{0} is released",
    "Drevet er klar til brug": "The drive is ready to use", "Rettighederne er rettet": "The permissions are fixed", "Papirkurven er tømt": "The trash is empty",
    "{0} og {1}": "{0} and {1}", "Backup af Mac, højst {0}": "Mac backup, at most {0}",
    "Alle kan læse og skrive uden adgangskode": "Everyone can read and write without a password",
    "Alle personer kan læse og skrive": "Everybody listed can read and write",
    "{0} kan ændre": "{0} can change", "{0} kan se": "{0} can view", "alle andre kan se": "everyone else can view", "Ingen har adgang": "Nobody has access",
    "Nogle filer kan ikke åbnes af andre. Ret rettighederne.": "Some files cannot be opened by others. Fix the permissions.",
    "Lige nu kan mappen kun læses.": "Right now the folder can only be read.",
    "Kopiér adressen til {0}": "Copy the address for {0}",
    "Det kan tage lidt, hvis mappen er stor.": "This can take a while if the folder is large.", "Log": "Log",
    "Rettighederne blev ikke rettet": "The permissions were not fixed", "Papirkurven blev ikke tømt": "The trash was not emptied",
    "Deling er slået til": "Sharing is on",
    "Del mapper med computere og telefoner i huset. Kiosk Warden henter det nødvendige (Samba) og sætter det sikkert op. Det tager et par minutter.":
        "Share folders with the computers and phones in the house. Kiosk Warden fetches what is needed (Samba) and sets it up safely. It takes a few minutes.",
    "Installerer deling": "Installing sharing", "Du kan godt lukke siden imens.": "You can close the page meanwhile.",
    "Installation af deling": "Installation of sharing", "Delingen kører ikke": "Sharing is not running",
    "Deling er installeret, men ikke slået til": "Sharing is installed but not turned on",
    "Mapperne kan ikke åbnes fra andre maskiner lige nu.": "The folders cannot be opened from other machines right now.",
    "Tryk for at sætte den op. Intet bliver delt, før du selv vælger en mappe.": "Press to set it up. Nothing is shared until you pick a folder.",
    "Start deling igen": "Start sharing again", "Slå deling til": "Turn sharing on", "Installationen mislykkedes": "The installation failed",
    "Deling er ikke installeret endnu": "Sharing is not installed yet", "En tidligere installation blev ikke færdig.": "An earlier installation was not finished.",
    "Installationen kan ikke startes herfra på denne maskine. Opdater Kiosk Warden og serverdelen.": "The installation cannot be started from here on this machine. Update Kiosk Warden and the server part.",
    "Gør installationen færdig": "Finish the installation", "Installér deling": "Install sharing",
    "Delt på netværket": "Shared on the network", "Del en mappe": "Share a folder", "Henter delte mapper…": "Fetching shared folders…",
    "Delte mapper kan ikke læses lige nu": "The shared folders cannot be read right now",
    "Der er intet sted at dele fra endnu": "There is nowhere to share from yet",
    "Delte mapper kan ikke ligge på systemdisken. Sæt et drev i, og tag det i brug herover.": "Shared folders cannot be on the system disk. Plug in a drive and take it into use above.",
    "Ingen mapper er delt endnu": "No folders are shared yet",
    "Del en mappe, så computere og telefoner i huset kan gemme og hente filer.": "Share a folder so the computers and phones in the house can save and fetch files.",
    "Del din første mappe": "Share your first folder",
    "Tøm": "Empty", "Tøm papirkurven i {0}?": "Empty the trash in {0}?", "Filerne i papirkurven bliver slettet for altid.": "The files in the trash are deleted for good.",
    "Tøm papirkurven": "Empty the trash", "Kan ændre": "Can change", "Kan se": "Can view", "Alle uden adgangskode": "Everyone without a password",
    "Nogle filer i mappen kan ikke åbnes af dem, der deler den.": "Some files in the folder cannot be opened by the people who share it.",
    "Ret rettigheder": "Fix the permissions", "Åbn mappen fra en computer": "Open the folder from a computer",
    "Mac: Finder, Gå, Opret forbindelse til server. Windows: skriv adressen i adresselinjen i Stifinder.": "Mac: Finder, Go, Connect to Server. Windows: type the address in the address bar of File Explorer.",
    "Virker navnet ikke?": "Does the name not work?", "Hvem har adgang": "Who has access", "Mappen": "The folder", "Ligger på": "Is on",
    "hele drevet": "the whole drive", "Højst {0}": "At most {0}", "Stop deling": "Stop sharing", "Åbn i Filer": "Open in Files", "Ret": "Edit",
    "Stop med at dele {0}?": "Stop sharing {0}?", "Stopper…": "Stopping…",
    "Filerne bliver liggende. Mappen kan bare ikke længere åbnes fra andre maskiner.": "The files stay. The folder just cannot be opened from other machines any more.",
    "{0} deles ikke længere": "{0} is no longer shared", "Størrelsen kan ikke læses": "The size cannot be read", "Tom": "Empty",
    "Ingen": "None", "Se": "View", "Ændre": "Change", "Navn": "Name", "fx Familie": "e.g. Family", "Det navn ses på computerne.": "The computers see this name.",
    "Hvor skal mappen ligge?": "Where should the folder be?", "{0} ledig": "{0} free", "navn": "name",
    "Lad feltet stå tomt for en ny mappe. Skriv / for at dele hele drevet.": "Leave the field empty for a new folder. Type / to share the whole drive.",
    "Lad feltet stå tomt for en ny mappe. En anden mappe skal ligge under delt/ eller filer/.": "Leave the field empty for a new folder. Another folder must be under delt/ or filer/.",
    "Der er ingen personer endnu. Opret en, der kan logge ind.": "There are no people yet. Add one who can log in.",
    "Tilføj en person": "Add a person", "Alle andre uden adgangskode": "Everyone else without a password", "Ingen adgang": "No access",
    "Jeg ved, at alle på netværket så kan åbne mappen uden adgangskode": "I know that everyone on the network can then open the folder without a password",
    "Brug til Time Machine": "Use for Time Machine", "Backup af en Mac. Kræver en person, der må ændre.": "Backup of a Mac. Needs a person who may change.",
    "Time Machine må højst fylde (GB)": "Time Machine may use at most (GB)", "Gem slettede filer i en papirkurv": "Keep deleted files in a trash",
    "Ret {0}": "Edit {0}", "Gem": "Save", "Del mappen": "Share the folder", "Gemmer…": "Saving…", "Deler mappen…": "Sharing the folder…",
    "Hvem må bruge den?": "Who may use it?", "{0} er gemt": "{0} is saved", "{0} er delt": "{0} is shared",
    "Mindst 8 tegn.": "At least 8 characters.", "Vis": "Show", "Skjul": "Hide", "Brugernavn": "User name", "Adgangskode": "Password",
    "Små bogstaver a-z, tal, - og _. Skrives på computeren, når den forbinder.": "Small letters a-z, digits, - and _. Typed on the computer when it connects.",
    "Tilføj": "Add", "Opretter…": "Creating…", "{0} kan nu logge ind": "{0} can now log in", "Ny adgangskode": "New password",
    "Ny adgangskode til {0}": "New password for {0}", "Adgangskoden er ændret": "The password is changed",
    "Fjern {0}?": "Remove {0}?", "Fjern": "Remove", "Fjerner…": "Removing…",
    "Personen kan ikke længere logge ind. Filerne bliver liggende.": "The person can no longer log in. The files stay.",
    "{0} er fjernet. Ingen kan nu åbne: {1}": "{0} is removed. Nobody can now open: {1}", "{0} er fjernet": "{0} is removed",
    "{0} er slået fra": "{0} is turned off", "{0} er slået til": "{0} is turned on",
    "Har adgang til {0}": "Has access to {0}", "Har ikke adgang til nogen mapper endnu": "Has no access to any folder yet",
    "Logger ind som {0}": "Logs in as {0}", "Slået fra": "Off", "Mangler en adgangskode": "Has no password", "Valg for {0}": "Choices for {0}",
    "Slå fra": "Turn off", "Slå til": "Turn on", "Personer, der må logge ind": "People who may log in", "Ingen personer endnu": "No people yet",
    "Opret en person med en adgangskode, så computeren kan logge ind på de delte mapper.": "Add a person with a password, so the computer can log in to the shared folders.",
    # static and search
    "Drev": "Drives", "Siden kræver JavaScript.": "This page needs JavaScript.",
    "Personer til delte mapper": "People for shared folders",
    "del mappe samba smb netværk time machine": "share folder samba smb network time machine",
    "bruger person adgangskode login samba": "user person password login samba",
})

SEARCH = [("/disks#delt", "Delt på netværket", "del mappe samba smb netværk time machine"),
          ("/disks#personer", "Personer til delte mapper", "bruger person adgangskode login samba")]


# Network drives and folder copies live in their own files and are put in here.
for _part in (drives_net, drives_copies):
    CSS += _part.CSS
    JS += _part.JS
    EN.update(_part.EN)
    SEARCH += _part.SEARCH


def render(ctx):
    files = int(any(page["key"] == "files" for page in ctx.extra.get("pages", [])))
    return (f'<div id="dk" data-files="{files}"><h1 class="sr-only">Drev</h1><div id="dkTop" aria-live="polite"></div>'
            '<div id="dkPlaces"></div><div id="dkNew"></div><div id="dkOther" class="dk-sec"></div>'
            f'{drives_net.HTML}{drives_copies.HTML}'
            '<section class="dk-sec" id="delt"><div class="dk-h" id="dkShareHead"></div><div id="dkShares"></div></section>'
            '<section class="dk-sec" id="personer" hidden><div class="dk-h" id="dkPeopleHead"></div><div id="dkPeople"></div></section>'
            f'<noscript><p class="msg error">{icon("alert-triangle")}Siden kræver JavaScript.</p></noscript></div>')
