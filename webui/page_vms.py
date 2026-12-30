"""The page "Maskiner": the Kiosk's own virtual machines, their screens, and how to make a new one.

Everything on it comes from /api/vms, /api/vms/options, /api/apps/budget and the job list; nothing is guessed. The
screen is noVNC from the system's package, opened in the window itself with a key that works once.
"""
import api_apps
import api_vms
from ui_base import icon


CSS = r"""
.vm-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;align-items:start}
.vm-grid:not(:empty){margin-bottom:26px}
.vm-card{background:var(--panel);border-radius:var(--r-card);padding:12px;min-width:0;display:flex;flex-direction:column;gap:12px}
.vm-pic{position:relative;display:block;width:100%;aspect-ratio:16/9;border-radius:10px;overflow:hidden;background:var(--sunk);border:0;padding:0;color:var(--ink2)}
.vm-pic.live{background:var(--screen-glass);color:var(--screen-ink)}
button.vm-pic:hover{box-shadow:0 0 0 2px var(--accent)}
.vm-pic img.vm-shot{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}
.vm-over{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;padding:14px;text-align:center;font-size:13.5px;line-height:1.4}
.vm-over img{width:58px;height:58px;opacity:.45;filter:saturate(.4)}
.vm-over .job{width:min(100%,320px);text-align:left;color:var(--ink);background:var(--panel)}
.vm-foot{display:flex;flex-wrap:wrap;align-items:center;gap:12px;min-width:0;padding:0 2px 2px}
.vm-foot>img{width:34px;height:34px;flex:none}
.vm-name{flex:1 1 150px;min-width:0}
.vm-name h3{font-size:16px;overflow-wrap:anywhere}
.vm-name p{font-size:13.5px;color:var(--ink2);overflow-wrap:anywhere}
.vm-acts{display:flex;gap:8px;flex:none;align-items:center;margin-left:auto}
.vm-acts .btn{min-height:44px}
.vm-acts .vm-sq{width:44px;padding:0}
.vm-acts .drop{min-width:250px}
.vm-acts .drop .vm-hint{margin-left:auto;font-size:12.5px;color:var(--ink2)}
.vm-acts .drop button[aria-checked="true"] svg.i{color:var(--accent)}
.vm-acts .drop button[aria-checked="false"] svg.i{visibility:hidden}
.vm-acts .drop button.vm-red{color:var(--bad)}
.vm-note{display:flex;gap:9px;align-items:flex-start;font-size:13.5px;color:var(--ink2);padding:0 2px;overflow-wrap:anywhere}
.vm-note .st{margin-top:4px}
.vm-note a{white-space:nowrap}
.vm-h{margin:0 0 10px}
.vm-tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:26px}
.vm-tile{display:flex;align-items:center;gap:14px;min-height:72px;padding:12px 14px;text-align:left;background:transparent;border:1px solid var(--line);border-radius:14px;min-width:0}
.vm-tile:hover{border-color:var(--accent);background:var(--panel)}
.vm-tile img,.vm-plus{width:42px;height:42px;flex:none}
.vm-plus{display:grid;place-items:center;border:2px dashed var(--line2);border-radius:12px}
.vm-tile b{display:block}
.vm-tile small{display:block;color:var(--ink2);font-size:13px;line-height:1.35}
.vm-mem{background:var(--panel);border-radius:var(--r-card);padding:18px 22px}
.vm-mem>p{color:var(--ink2)}
.vm-mem>p b{color:var(--ink)}
.vm-bar{display:flex;height:26px;border-radius:8px;overflow:hidden;margin:12px 0 10px;background:var(--sunk);gap:2px}
.vm-bar i{display:block;min-width:0;height:100%}
.vm-key{list-style:none;display:flex;flex-wrap:wrap;gap:5px 20px;margin:0;padding:0;font-size:13.5px;color:var(--ink2)}
.vm-key li{display:flex;align-items:center;gap:7px}
.vm-key i{width:13px;height:13px;border-radius:4px;flex:none}
.vm-key b{color:var(--ink);white-space:nowrap}
.vm-bar .system,.vm-key .system{background:var(--ink2)}
.vm-bar .apps,.vm-key .apps{background:var(--ok)}
.vm-bar .vms,.vm-key .vms{background:var(--alt)}
.vm-bar .reserve,.vm-key .reserve{background:repeating-linear-gradient(135deg,var(--bad) 0 5px,var(--ink) 5px 10px)}
.vm-key .free{background:var(--sunk);box-shadow:inset 0 0 0 1px var(--line2)}
.vm-removed{margin-top:28px}
.vm-removed .r .actions .btn{min-height:44px}
#vmTop .job,#vmTop .steps{margin-top:0}
.vm-setup{background:var(--panel);border-radius:var(--r-card);padding:14px 20px;margin-bottom:22px;max-width:680px}
.vm-banner-job{margin-bottom:18px}

/* dialogs */
.vm-sub{font-weight:650;margin:16px 0 6px;font-size:13.5px}
.vm-sub:first-child{margin-top:0}
.vm-help{color:var(--ink2);font-size:13.5px;margin:4px 0 10px}
.vm-err{margin:14px 0 0}
.vm-err:empty{display:none}
.vm-sl{margin:14px 0 0}
.vm-sl:first-child{margin-top:0}
.vm-sl-h{display:flex;justify-content:space-between;gap:12px;align-items:baseline}
.vm-sl-h label{font-weight:650;font-size:13.5px}
.vm-sl-h output{font-weight:700;white-space:nowrap}
.vm-sl .ctl{min-height:44px}
.vm-sl p{font-size:13px;color:var(--ink2);line-height:1.35}
.vm-check{display:flex;gap:10px;align-items:flex-start;min-height:44px;padding:11px 0;cursor:pointer}
.form .vm-check{display:flex;font-weight:400;font-size:15px;margin:4px 0 0}
.vm-check input{width:19px;height:19px;margin:1px 0 0;flex:none;accent-color:var(--accent)}
.vm-check small{display:block;color:var(--ink2);font-size:13px}
.vm-pw{display:flex;gap:8px}
.vm-pw .field{flex:1;min-width:0}
.vm-isos{list-style:none;margin:0 0 10px;padding:0}
.vm-isos li{display:flex;gap:8px;align-items:stretch;margin-bottom:8px}
.vm-isos li .choice{flex:1;min-width:0;margin:0;overflow-wrap:anywhere}
.vm-isos .iconbtn{align-self:center;border:1px solid var(--line)}
.vm-isos .iconbtn:disabled{opacity:.45;cursor:not-allowed}
.vm-up{border:1px dashed var(--line2);border-radius:14px;padding:14px}
.vm-up .meter{margin:10px 0 6px}
.vm-up .meter i{background:var(--accent)}
.vm-up .btn{min-height:44px}
.vm-sum{background:var(--panel);border-radius:14px;padding:12px 16px;margin-bottom:12px}
.vm-sum dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:4px 16px;margin:0}
.vm-sum dt{color:var(--ink2)}
.vm-sum dd{margin:0;overflow-wrap:anywhere}
.vm-snaps .r .actions{flex-wrap:nowrap}
.vm-snaps .btn{min-height:44px}
.vm-take{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}
.vm-take .field{flex:1 1 200px;max-width:none}
.vm-take .btn{min-height:44px}
.vm-paste{width:100%;max-width:none;min-height:130px;font-family:var(--mono)}

/* the screen of a machine, over the whole window */
.vm-screen{position:absolute;inset:0;z-index:8;display:flex;flex-direction:column;background:var(--bg);min-width:0;border-radius:inherit}
.kw-win:has(.vm-screen)>.kw-main{overflow:hidden}
.vm-screen.max{position:fixed;z-index:70;border-radius:0;padding:env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)}
.vm-screen:fullscreen{background:var(--bg)}
.vm-sbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:10px 12px;flex:none}
.vm-sbar h2{font-size:17px;min-width:0;margin-right:auto;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1 1 90px}
.vm-sbar h2 small{font-weight:400;color:var(--ink2);font-size:13.5px;margin-left:8px}
.vm-sbar .btn{min-height:44px;padding:0 13px}
.vm-area{position:relative;flex:1;min-height:0;margin:0 12px 12px;border-radius:12px;overflow:hidden;background:var(--screen-glass)}
.vm-vnc{position:absolute;inset:0}
.vm-msg{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;text-align:center;padding:24px;background:var(--screen-glass);color:var(--screen-ink)}
.vm-msg b{font-size:19px;max-width:30ch}
.vm-msg p{max-width:46ch}
.vm-msg .actions{justify-content:center}
.vm-msg .btn{min-height:44px}
.vm-keys{display:flex;gap:6px;flex-wrap:wrap;justify-content:center;padding:0 12px 10px;flex:none}
.vm-keys .btn{min-height:44px;min-width:48px;padding:0 10px}
.vm-keys .btn[aria-pressed="true"]{background:var(--ink);color:var(--bg)}
.vm-type{position:absolute;left:0;top:0;width:1px;height:1px;opacity:0;font-size:16px;border:0;padding:0;resize:none}
@media (min-width:761px) and (max-width:900px){
 .vm-sbar{gap:6px}
 .vm-sbar .btn{padding:0 9px}
 .vm-sbar h2 small{display:none}
}
@media (max-width:980px){
 .vm-tiles{grid-template-columns:repeat(2,minmax(0,1fr))}
}
@media (max-width:760px){
 .vm-grid{grid-template-columns:minmax(0,1fr)}
 .vm-mem{padding:16px}
 .vm-key{display:grid;gap:5px}
 .vm-key b{margin-left:auto}
 :root:has(.vm-screen) .kw-nav{display:none}
 .vm-screen{padding-bottom:env(safe-area-inset-bottom)}
 .vm-sbar{gap:6px;padding:8px}
 .vm-sbar h2{flex:1 1 0}
 .vm-sbar .btn{flex:1 1 auto;order:2}
 .vm-sbar .btn.vm-back,.vm-sbar .btn.vm-full{flex:0 0 44px;padding:0;order:0}
 .vm-sbar .btn.vm-full{order:1}
 .vm-sbar .btn.vm-full span{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
 .vm-sbar::after{content:"";order:1;flex-basis:100%;height:0}
 .vm-keys{display:grid;grid-template-columns:repeat(4,minmax(0,1fr))}
 .vm-area{margin:0 6px 6px}
}
@media (max-width:520px){
 .vm-tiles{grid-template-columns:minmax(0,1fr);gap:8px}
}
"""

JS = r"""
'use strict';
var box={};
['vmTop','vmCards','vmNew','vmMem','vmRemoved'].forEach(function(id){box[id]=document.getElementById(id)});
if(!box.vmTop)return;
var S={list:null,err:null,at:0,opt:null,budget:null,feat:undefined,jobs:[],server:null,asked:{},scr:null,listeners:[]};
var INSTALL_STEPS=['Holder de nye tjenester lukket','Henter pakkelisterne','Undersøger, hvad der skal installeres','Installerer pakkerne','Gør klar'];
var STATES={running:'Kører',off:'Slukket',paused:'På pause',stopping:'Lukker ned',suspended:'Sover',unknown:'Svarer ikke'};

/* A sentence from the machine, nested in an answer where the server does not translate it. */
var pieces=null;
function say(s){
  if(!s)return '';
  var step=/^(.*): (\d+) %$/.exec(s);
  if(step)return say(step[1])+': '+step[2]+' %';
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
function post(fields){
  return KW.post('/api/server/action',fields).then(function(r){
    if(!r||r.ok===false)throw new Error(say(r&&r.error||'Det lykkedes ikke.'));
    return r;
  });
}
function vm(verb,fields){var body={'do':'vm',verb:verb};Object.keys(fields||{}).forEach(function(k){body[k]=fields[k]});return post(body)}
/* A button's action: says what happened, and reads the machines again. */
function act(promise,okText){
  return promise.then(function(r){
    var msg=okText||(r.note?say(r.note):'');
    if(msg)KW.toast(msg);
    reload();return r;
  },function(e){KW.toast(e.message,'bad');reload();return null});
}

/* ---- small things to build with */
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
function errBox(){var n=el('div',{class:'vm-err',role:'alert'});return {el:n,set:function(text){n.replaceChildren();if(text)KW.add(n,el('div',{class:'msg error'},KW.icon('alert-triangle'),el('div',null,text)))}}}
function memText(mb){return KW.num(mb/1024,mb<10240&&mb%1024?2:1).replace(/([.,]\d*?)0+$/,'$1').replace(/[.,]$/,'')+' GB'}
function gbOf(mb){return KW.num(mb/1024,1)+' GB'}
function cores(n){return n===1?t('1 kerne'):t('{0} kerner',n)}

/* The systems' own marks, drawn as pictures so their colours stay theirs in every theme. */
function mark(os,cls){
  var kind=/^ubuntu/.test(os)?'ubuntu':/^debian/.test(os)?'debian':/^windows/.test(os)?'windows':'other';
  var art={
    ubuntu:'<circle cx="24" cy="24" r="14" fill="none" stroke="#e95420" stroke-width="6" stroke-dasharray="24 5.3" stroke-dashoffset="-2.6"/><g fill="#e95420" stroke="#fff" stroke-width="1.6"><circle cx="39.5" cy="24" r="5.6"/><circle cx="16.2" cy="10.6" r="5.6"/><circle cx="16.2" cy="37.4" r="5.6"/></g>',
    debian:'<path d="M29 39C15 42 6 31 8 20C10 9 22 4 31 8s11 17 3 23c-6 4-15 2-16-5s4-12 11-11c5 1 7 6 4 10" fill="none" stroke="#d70a53" stroke-width="3.8" stroke-linecap="round"/>',
    windows:'<path fill="#0a8fe0" d="M6 6h17v17H6zM25 6h17v17H25zM6 25h17v17H6zM25 25h17v17H25z"/>',
    other:'<rect x="5" y="8" width="38" height="28" rx="5" fill="#64748b"/><path d="M14 17l7 6-7 6M25 30h9" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/><path d="M18 41h12" stroke="#64748b" stroke-width="3.5" stroke-linecap="round"/>'
  }[kind];
  return el('img',{class:cls||null,alt:'',src:'data:image/svg+xml,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">'+art+'</svg>')});
}

/* ---- loading */
function once(url,done){
  var busy=false,again=false,waiting=[];
  return function load(){
    var p=new Promise(function(res){waiting.push(res)});
    if(busy){again=true;return p}
    busy=true;
    KW.get(url).then(function(r){done(r,null)},function(e){done(null,e)}).then(function(){
      busy=false;draw();
      if(again){again=false;load()}else waiting.splice(0).forEach(function(f){f()});
    });
    return p;
  };
}
var loadList=once('/api/vms',function(r,e){
  if(r&&r.ok){S.list=r;S.err=null;S.at=Date.now();track(r);if(!r.installed)loadFeatures()}
  else S.err=r?r:{error:e.message,net:true};
});
var loadBudget=once('/api/apps/budget',function(r){S.budget=r&&r.ok?r:null});
var loadOptions=once('/api/vms/options',function(r,e){S.opt=r&&r.ok?r:{ok:false,error:r?r.error:e.message}});
var loadFeatures=once('/api/apps/features',function(r){
  if(r&&r.ok&&r.features)S.feat=r.features.filter(function(f){return f.id==='vms'})[0]||null;
});
function reload(){loadList();loadBudget();KW.store.refresh()}

var timer=0,shotTimer=0;
function busyNow(){
  var l=S.list;
  return !!(l&&(l.machines.some(function(m){return m.job||m.state==='stopping'||S.asked[m.id]})||l.jobs.some(running)));
}
function tick(){
  clearTimeout(timer);
  if(document.hidden)return;
  Promise.all([loadList(),loadBudget()]).then(function(){
    clearTimeout(timer);
    if(!document.hidden)timer=setTimeout(tick,busyNow()?2500:6000);
  });
}
document.addEventListener('visibilitychange',function(){if(document.hidden){clearTimeout(timer);clearTimeout(shotTimer)}else{tick();shoot()}});

/* ---- the live pictures of the screens */
var pics={};
function shoot(){
  clearTimeout(shotTimer);
  if(document.hidden)return;
  if(!S.scr)((S.list&&S.list.machines)||[]).forEach(function(m){
    var p=pics[m.id];
    if(!p||m.state!=='running'||m.job||p.busy)return;
    p.busy=true;
    var img=new Image();
    img.className='vm-shot';img.alt='';
    img.onload=function(){p.busy=false;p.img=img;p.failed=false;place(m.id)};
    img.onerror=function(){p.busy=false;p.failed=true;place(m.id)};
    img.src='/api/vms/shot?id='+encodeURIComponent(m.id)+'&t='+Date.now();
  });
  shotTimer=setTimeout(shoot,5000);
}
function place(id){
  var p=pics[id],card=cards[id];
  if(!p||!card)return;
  var shot=card.pic.querySelector('img.vm-shot');
  if(p.img&&card.pic.classList.contains('live')){
    if(shot)shot.replaceWith(p.img);else card.pic.prepend(p.img);
    var over=card.pic.querySelector('.vm-over');if(over)over.hidden=true;
  }else if(p.failed&&!p.img){
    var text=card.pic.querySelector('.vm-over span');if(text)text.textContent=t('Intet billede af skærmen lige nu. Åbn den for at se den.');
  }
}

/* ---- jobs */
function running(j){return !!j&&(j.state==='queued'||j.state==='running')}
function recent(j){var v=j.finished||j.started,d=Date.parse(v);return !d||Date.now()-d<864e5}
function dismissed(id){return (kept('localStorage','kw-vms-dismissed')||[]).indexOf(id)>=0}
function dismiss(id){kept('localStorage','kw-vms-dismissed',(kept('localStorage','kw-vms-dismissed')||[]).concat(id).slice(-40));draw()}
var ENDED={'vm-create':'Maskinen {0} er lavet','vm-snapshot':'Øjebliksbilledet af {0} er taget','vm-snapshot-delete':'Øjebliksbilledet af {0} er slettet','vm-revert':'{0} er sat tilbage til øjebliksbilledet'};
var seen={},tracked=false;
/* A machine still being made is only known by its id; the name typed for it is remembered here. */
function nameOf(id){var m=((S.list&&S.list.machines)||[]).filter(function(x){return x.id===id})[0];return m?m.name:kept('sessionStorage','kw-vm-new:'+id)||id}
function track(list){
  var done=false;
  list.jobs.forEach(function(j){
    var was=seen[j.id];seen[j.id]=j.state;
    /* one never seen before was over within a second: it began after the page's first look */
    if((was==='queued'||was==='running'||was===undefined&&tracked)&&!running(j)){
      done=true;
      if(j.state==='ok'){
        if(j.warning)KW.toast(say(j.warning),'bad');
        else if(ENDED[j.what])KW.toast(t(ENDED[j.what],nameOf(j.machine)))
      }
    }
  });
  tracked=true;
  if(done){S.listeners.slice().forEach(function(f){f()});loadBudget()}
  list.machines.forEach(function(m){if(m.state!=='running')delete S.asked[m.id]});
}
function jobBox(job,name,o){
  return KW.job({id:job.id,what:job.what,state:job.state,step:say(job.step),error:say(job.error)},name,o);
}

/* ---- memory */
function standby(){
  var r=S.server&&S.server.reserve;
  if(!r||!r.configured)return false;
  return !!(r.run&&r.run.state==='running')||(r.items||[]).some(function(i){return i.running===true})||!!(r.main&&r.main.state==='down');
}
function holders(){
  var b=S.budget;
  if(!b)return '';
  var out=[];
  if(b.reserve_mb)out.push(t('reserven holder {0}',gbOf(b.reserve_mb)));
  out.push(t('Ubuntu og skærmen bruger {0}',gbOf(b.system_mb)));
  if(b.apps_mb)out.push(t('apps {0}',gbOf(b.apps_mb)));
  if(b.vms_mb)out.push(t('kørende maskiner {0}',gbOf(b.vms_mb)));
  return t('Ud af {0}: {1}.',gbOf(b.total_mb),out.join(', '));
}
function drawMem(){
  var b=S.budget,show=!!(b&&S.list&&S.list.installed);
  region(box.vmMem,[show,b],function(){
    if(!show)return null;
    var rest=Math.max(b.reserve_mb,b.total_mb-b.system_mb-b.apps_mb-b.vms_mb-b.free_mb);
    if(!b.reserve_mb)rest=0;
    var parts=[['system',t('Ubuntu og skærm'),b.system_mb],['apps',t('Apps'),b.apps_mb],['vms',t('Maskiner'),b.vms_mb],
      ['reserve',t('Holdes til reserven'),rest],['free',t('Ledig'),b.free_mb]];
    var little=b.free_mb<1024;
    var lead=little?t('Der er kun {0} ledig, ikke nok til en maskine mere.',gbOf(b.free_mb)):t('Du har {0} til flere maskiner.',gbOf(b.free_mb));
    var tail=rest?t('De stribede {0} bruges først, hvis reserven starter — de holdes blot fri til den.',gbOf(rest)):'';
    var bar=el('div',{class:'vm-bar',role:'img','aria-label':parts.filter(function(p){return p[2]}).map(function(p){return p[1]+' '+gbOf(p[2])}).join(', ')},
      parts.filter(function(p){return p[2]>0}).map(function(p){return el('i',{class:p[0],style:'flex:'+p[2]+' 1 0',title:p[1]+' '+gbOf(p[2])})}));
    return el('section',{class:'vm-mem','aria-label':t('Hukommelse')},el('p',null,el('b',null,lead),' ',tail),bar,
      el('ul',{class:'vm-key'},parts.filter(function(p){return p[2]>0||p[0]==='free'}).map(function(p){
        return el('li',null,el('i',{class:p[0],'aria-hidden':'true'}),p[1],el('b',null,gbOf(p[2])))})));
  });
}

/* ---- the page's top: only when there is something to say */
function helperState(){
  var e=S.err,s=S.server||{};
  if(!e)return '';
  if(s.updating)return 'updating';
  if(s.reason==='old'||/^(Ukendt handling|Unknown action)\.?$/.test(e.error||''))return 'old';
  if(e.missing||s.reason==='missing')return 'missing';
  return 'silent';
}
function commandLine(){
  var cmd=(S.server&&S.server.setup)||'sudo ~/kiosk/setup-machine.sh';
  return el('div',{class:'cmd'},el('code',null,cmd),el('button',{type:'button',class:'iconbtn','aria-label':t('Kopiér kommandoen'),title:t('Kopiér kommandoen'),'data-k':'cmd',onclick:function(){KW.copy(cmd)}},KW.icon('copy')));
}
function head(kind,title,text,action){
  return el('header',{class:'verdict'},el('div',null,el('h1',null,kind?el('span',{class:'mark'},KW.shape(kind)):null,el('span',null,title)),
    text?el('p',null,text):null),action?el('div',{class:'actions'},action):null);
}
function banner(kind,title,text,action){
  return el('div',{class:'banner '+kind,role:kind==='bad'?'alert':'status'},KW.shape(kind==='info'?'act':kind),
    el('div',null,el('b',null,title),text?el('div',null,text):null),action);
}
function installJob(){
  var id=(S.feat&&S.feat.job)||kept('sessionStorage','kw-vms-install');
  var job=S.jobs.filter(function(j){return j.id===id})[0];
  /* "partial": an install of this stopped halfway, so the newest failed install tells why, also in a new tab */
  if(!job&&S.feat&&S.feat.partial)job=S.jobs.filter(function(j){return j.what==='feature-install'&&j.state==='failed'})[0];
  return job||null;
}
function install(){
  act(post({'do':'feature',verb:'install',name:'vms'}).then(function(r){kept('sessionStorage','kw-vms-install',r.job);loadFeatures();return r}));
}
function installView(){
  var job=installJob(),other=S.jobs.filter(function(j){return j.what==='feature-install'&&running(j)&&(!job||j.id!==job.id)})[0];
  var log=job?btn(t('Vis log'),function(){KW.log('job',job.id,t('Log for {0}',t('Maskiner')))},'','ilog','file-text'):null;
  if(job&&running(job)){
    var at=Math.max(0,INSTALL_STEPS.indexOf(job.step));
    return [head('act',t('Gør klar til virtuelle maskiner…'),t('Det tager nogle minutter. Du kan lukke siden imens, det kører videre.'),log),
      el('div',{class:'vm-setup'},KW.steps(INSTALL_STEPS.map(function(name,i){
        return {title:t(name),state:i<at?'done':i>at?'':job.state==='queued'?'':'busy',note:i===at&&job.state==='queued'?t('Venter på tur'):undefined};
      })))];
  }
  if(other)return [head('unk',t('Der installeres noget andet'),t('Vent til det er færdigt, og gør så klar til virtuelle maskiner.'))];
  var failed=job&&job.state==='failed';
  return [head(failed?'bad':'off',failed?t('Det lykkedes ikke at gøre klar'):t('Virtuelle maskiner er ikke slået til'),
    failed?say(job.error):t('Kiosk henter programmerne til det én gang. Skærmen og reserven kører videre imens.'),
    [btn(failed?t('Prøv igen'):KW.lang==='en'?'Set up':t('Gør klar'),install,'primary big','install'),failed?log:null])];
}
function drawTop(){
  var l=S.list,kind=helperState(),res=standby();
  var failedNew=l?l.jobs.filter(function(j){return j.what==='vm-create'&&j.state==='failed'&&recent(j)&&!dismissed(j.id)&&!l.machines.some(function(m){return m.id===j.machine})}):[];
  var bad=(S.opt&&S.opt.bad_places)||[];
  var ij=l&&!l.installed?installJob():null;
  region(box.vmTop,[!!l,kind,S.err&&S.err.error,l&&l.installed,l&&l.problem,res,failedNew.map(function(j){return j.id}),bad,
    l&&l.installed&&!l.machines.length,ij&&[ij.state,ij.step],l&&!l.installed&&[S.feat&&S.feat.job,S.jobs.filter(running).length]],function(){
    var out=[];
    var retry=btn(t('Prøv igen'),function(){S.opt=null;reload();loadOptions()},'','retry','refresh');
    if(!l&&!S.err)out.push(head('unk',t('Henter maskinerne…'),''));
    else if(!l&&kind==='updating')out.push(head('act',t('Serverdelen opdaterer sig selv…'),t('Det tager under et minut. Siden kommer frem af sig selv.')));
    else if(!l&&kind==='old'&&(S.server||{}).helper_old)out.push(head('warn',t('Serverdelen er for gammel til virtuelle maskiner'),t('Den opdateres med et tryk under Opdateringer. Alt andet kører videre imens.'),el('a',{class:'btn primary',href:'/updates'},t('Gå til Opdateringer'))));
    else if(!l&&kind==='old')out.push(head('warn',t('Serverdelen er for gammel til virtuelle maskiner'),t('Kør kommandoen i en terminal på maskinen, og prøv så igen.'),retry),commandLine());
    else if(!l&&kind==='missing')out.push(head('warn',say(S.err.error).replace(/\.$/,''),t('Kør kommandoen i en terminal på maskinen, og prøv så igen.'),retry),commandLine());
    else if(!l)out.push(head('unk',t('Maskinerne kan ikke læses lige nu'),say(S.err.error),retry));
    else{
      if(S.err)out.push(banner('warn',say(S.err.error),t('Det viste er fra kl. {0}.',KW.clock(S.at)),retry));
      if(!l.installed)out.push(installView());
      else{
        if(l.problem)out.push(banner('bad',t('Maskinerne kan ikke styres lige nu'),say(l.problem),retry));
        if(res)out.push(banner('warn',t('Reserven er i brug. Dine egne maskiner venter'),t('Hukommelsen går til reserven først. Maskiner, der starter med Kiosk, starter af sig selv, når reserven er leveret tilbage.'),
          el('a',{class:'btn',href:'/reserve','data-k':'reserve'},t('Se reserven'))));
        bad.forEach(function(p){out.push(banner('warn',t('{0} kan ikke bruges',say(p.name||p.id)),say(p.error),el('a',{class:'btn',href:'/disks','data-k':'disks:'+p.id},t('Se drev'))))});
        failedNew.forEach(function(j){var named={id:j.id,what:j.what,state:j.state,step:j.step,error:nameOf(j.machine)+': '+say(j.error)};out.push(el('div',{class:'vm-banner-job'},jobBox(named,nameOf(j.machine),{dismiss:function(){dismiss(j.id)}})))});
        if(!l.machines.length&&!l.problem&&!creating(l).length)out.push(head('',t('Ingen maskiner endnu'),t('En virtuel maskine er en ekstra computer inde i Kiosk, med sit eget system og sin egen skærm.')));
      }
    }
    return out;
  });
}
function creating(l){return l.jobs.filter(function(j){return j.what==='vm-create'&&running(j)&&!l.machines.some(function(m){return m.id===j.machine})})}

/* ---- one card for each machine */
var cards={};
function buildCard(id){
  var c={el:el('article',{class:'vm-card','data-vm':id}),pic:null,picKey:'',picBox:el('div'),notes:el('div'),foot:el('div')};
  KW.add(c.el,[c.picBox,c.foot,c.notes]);
  c.notes.style.display='contents';
  return c;
}
function drawPic(c,m,job){
  var live=m.state==='running'&&!job;
  var key=JSON.stringify([m.state,job&&[job.id,job.state,job.step],m.name]);
  if(c.picKey===key)return;
  c.picKey=key;
  var over;
  if(job)over=el('div',{class:'vm-over'},mark(m.os),jobBox(job,m.name));
  else if(live)over=el('div',{class:'vm-over'},el('span',null,t('Henter billedet af skærmen…')));
  else over=el('div',{class:'vm-over'},mark(m.os),m.state==='off'?null:el('span',null,t(STATES[m.state]||STATES.unknown)));
  var opens=(live||m.state==='paused'||m.state==='stopping')&&!job;
  var pic=el(opens?'button':'div',{class:'vm-pic'+(live?' live':''),type:opens?'button':null,'aria-label':opens?t('Åbn skærmen på {0}',m.name):null,
    'data-k':opens?'pic:'+m.id:null,onclick:opens?function(){openScreen(m.id)}:null},over);
  c.pic=pic;
  c.picBox.replaceChildren(pic);
  if(!pics[m.id])pics[m.id]={};
  if(!live){pics[m.id].img=null;pics[m.id].failed=false}
  else if(pics[m.id].img)place(m.id);
  else setTimeout(shoot,0);
}
function menuItem(text,click,o){
  o=o||{};
  return el('button',{type:'button',role:o.check===undefined?'menuitem':'menuitemcheckbox','aria-checked':o.check===undefined?null:String(!!o.check),
    class:o.red?'vm-red':null,onclick:click},o.icon?KW.icon(o.icon):null,text,o.hint?el('span',{class:'vm-hint'},o.hint):null);
}
function menu(m){
  var on=m.state==='running',off=m.state==='off',known=m.state!=='unknown';
  var items=[
    on?menuItem(t('Genstart'),function(){KW.confirm({title:t('Genstart {0}?',m.name),text:t('Maskinen bliver bedt om at genstarte. Gem først dit arbejde inde i den.'),button:t('Genstart')}).then(function(ok){if(ok)act(vm('restart',{name:m.id}))})},{icon:'rotate-clockwise'}):null,
    known&&!off?menuItem(t('Sluk hårdt'),function(){KW.confirm({title:t('Sluk {0} hårdt?',m.name),text:t('Det svarer til at trække strømmen ud. Det, der ikke er gemt inde i maskinen, går tabt.'),button:t('Sluk hårdt'),danger:true}).then(function(ok){if(ok){delete S.asked[m.id];act(vm('kill',{name:m.id}))}})},{icon:'plug',red:true}):null,
    on||(known&&!off)?el('hr'):null,
    menuItem(t('Indstillinger'),function(){settings(m.id)},{icon:'settings'}),
    known?menuItem(t('Øjebliksbilleder'),function(){snapshots(m.id)},{icon:'history'}):null,
    menuItem(t('Start sammen med Kiosk'),function(){act(vm('autostart',{name:m.id,on:!m.autostart}),m.autostart?t('{0} starter ikke længere af sig selv',m.name):t('{0} starter sammen med Kiosk',m.name))},{icon:'check',check:m.autostart}),
    m.iso?menuItem(t('Skub ISO-filen ud'),function(){act(vm('eject',{name:m.id}))},{icon:'download'}):null,
    el('hr'),
    menuItem(t('Fjern maskinen'),function(){removeDialog(m.id)},{icon:'trash',red:true})];
  return el('span',{class:'menu end'},el('button',{type:'button',class:'btn vm-sq','data-menu-toggle':true,'aria-expanded':'false','aria-haspopup':'menu','aria-label':t('Mere om {0}',m.name),'data-k':'more:'+m.id,onclick:function(){
    var drop=this.nextSibling;setTimeout(function(){if(drop.offsetParent)drop.scrollIntoView({block:'nearest'})},0);
  }},KW.icon('dots')),el('div',{class:'drop',role:'menu'},items));
}
function powerOn(m){
  var b=S.budget;
  if(m.state==='off'&&b&&m.memory_mb>b.free_mb){tooLittle(m);return}
  act(vm('start',{name:m.id}));
}
function tooLittle(m){
  var b=S.budget;
  var d=KW.dialog({title:t('Der er ikke hukommelse nok'),body:[
    el('p',null,t('{0} skal bruge {1}, men der er kun {2} ledig.',m.name,gbOf(m.memory_mb),gbOf(b.free_mb))),
    el('p',{class:'vm-help'},holders()),
    el('p',{class:'vm-help'},b.reserve_mb?t('Reservens plads bliver aldrig lånt ud. Luk en anden maskine eller app, eller giv maskinen mindre hukommelse.'):t('Luk en anden maskine eller app, eller giv maskinen mindre hukommelse.'))],
    foot:[btn(t('Luk'),function(){d.close()}),btn(t('Giv mindre hukommelse'),function(){d.close();settings(m.id)},'primary')]});
}
function shutDown(m){S.asked[m.id]=Date.now();draw();act(vm('stop',{name:m.id}),t('{0} er bedt om at lukke ned',m.name))}
function subline(m,job){
  var asked=S.asked[m.id];
  var state=job?(job.state==='queued'?t('Venter på tur'):t('Arbejder')):asked&&m.state==='running'?t('Lukker ned'):t(STATES[m.state]||STATES.unknown);
  var parts=[state+'.',cores(m.cpus)+', '+memText(m.memory_mb)];
  return [parts.join(' '),m.state==='running'&&m.addresses.length?el('br'):null,m.state==='running'&&m.addresses.length?t('Adresse: {0}',m.addresses.join(', ')):null];
}
function drawCard(c,m,l){
  var job=l.jobs.filter(function(j){return j.machine===m.id&&running(j)})[0]||(m.job?{id:m.job.id,what:m.job.what,step:m.job.step,state:'running'}:null);
  var last=l.jobs.filter(function(j){return j.machine===m.id})[0];
  var failed=last&&last.state==='failed'&&recent(last)&&!dismissed(last.id)?last:null;
  var asked=S.asked[m.id]?Math.floor((Date.now()-S.asked[m.id])/1000):-1;
  var noRoom=m.state==='off'&&S.budget&&m.memory_mb>S.budget.free_mb;
  drawPic(c,m,job);
  region(c.foot,[m.name,m.os,m.state,m.cpus,m.memory_mb,m.autostart,m.iso,m.addresses,job&&job.state,asked>=0],function(){
    var acts=[];
    if(!job){
      if(m.state==='running'){
        acts.push(btn(t('Åbn'),function(){openScreen(m.id)},'primary','open:'+m.id));
        acts.push(el('button',{type:'button',class:'btn vm-sq','aria-label':t('Sluk {0}',m.name),title:t('Sluk pænt'),'data-k':'stop:'+m.id,disabled:asked>=0,onclick:function(){shutDown(m)}},KW.icon('power')));
      }else if(m.state==='off')acts.push(btn(t('Tænd'),function(){powerOn(m)},'','start:'+m.id));
      else if(m.state==='paused'){acts.push(btn(t('Fortsæt'),function(){act(vm('start',{name:m.id}))},'primary','start:'+m.id))}
      else if(m.state==='stopping'||m.state==='suspended')acts.push(btn(t('Åbn'),function(){openScreen(m.id)},'','open:'+m.id));
      acts.push(menu(m));
    }
    return el('div',{class:'vm-foot'},mark(m.os),el('div',{class:'vm-name'},el('h3',null,m.name),el('p',null,subline(m,job))),el('div',{class:'vm-acts'},acts));
  });
  var res=standby(),waiting=m.note==='waiting';
  region(c.notes,[m.warning,waiting,res,failed&&failed.id,asked>30,noRoom&&[m.memory_mb,S.budget.free_mb],m.state],function(){
    var out=[];
    var note=function(kind,content){out.push(el('p',{class:'vm-note'},KW.shape(kind),el('span',null,content)))};
    if(m.warning){
      var disk=/disk|drev|Sted|sted/i.test(m.warning);
      note('warn',[say(m.warning),disk?[' ',el('a',{href:'/disks'},t('Se drev'))]:null]);
    }
    if(m.state==='unknown'&&!m.warning)note('unk',t('Maskinen svarer ikke. Vent et øjeblik, eller genstart Kiosk.'));
    if(waiting)note('act',res?t('Lukket, mens reserven er i brug. Starter af sig selv bagefter.'):t('Venter på at starte af sig selv.'));
    else if(noRoom)note('warn',t('Kan ikke tændes lige nu: der er {0} ledig, og den skal bruge {1}.',gbOf(S.budget.free_mb),gbOf(m.memory_mb)));
    if(asked>30&&m.state==='running')note('warn',t('Den er ikke lukket endnu. Svarer den ikke, så vælg Sluk hårdt i menuen.'));
    if(failed)out.push(jobBox(failed,m.name,{dismiss:function(){dismiss(failed.id)}}));
    return out;
  });
}
function drawCards(){
  var l=S.list,keep={},order=[];
  if(l&&l.installed){
    l.machines.forEach(function(m){
      var c=cards[m.id]||(cards[m.id]=buildCard(m.id));
      drawCard(c,m,l);keep[m.id]=1;order.push(c.el);
    });
    creating(l).forEach(function(j){
      var id='new:'+j.machine,c=cards[id];
      if(!c){c=cards[id]=buildCard(id)}
      region(c.el,[j.id,j.state,j.step],function(){
        return [el('div',{class:'vm-pic'},el('div',{class:'vm-over'},jobBox(j,nameOf(j.machine)))),
          el('div',{class:'vm-foot'},el('div',{class:'vm-name'},el('h3',null,nameOf(j.machine)),el('p',null,j.state==='queued'?t('Venter på tur'):t('Bliver lavet'))),
            el('div',{class:'vm-acts'},btn(t('Vis log'),function(){KW.log('job',j.id,t('Log for {0}',nameOf(j.machine)))},'','clog:'+j.id,'file-text')))];
      });
      keep[id]=1;order.push(c.el);
    });
  }
  Object.keys(cards).forEach(function(id){if(!keep[id]){cards[id].el.remove();delete cards[id];delete pics[id]}});
  order.forEach(function(node,i){if(box.vmCards.children[i]!==node)box.vmCards.insertBefore(node,box.vmCards.children[i]||null)});
}
var TILES=[['ubuntu-26.04','Ubuntu','Klar på et par minutter'],['debian-13','Debian','Let og klar på få minutter'],['windows','Windows','Fra din egen ISO-fil'],['iso','Andet system','Fra en ISO-fil']];
function drawNew(){
  var l=S.list,show=!!(l&&l.installed&&!l.problem);
  region(box.vmNew,[show],function(){
    if(!show)return null;
    return el('section',{id:'ny','aria-labelledby':'vmNewH'},el('h2',{class:'vm-h',id:'vmNewH'},t('Lav en ny')),el('div',{class:'vm-tiles'},TILES.map(function(row){
      return el('button',{type:'button',class:'vm-tile','data-k':'new:'+row[0],onclick:function(){create(row[0])}},
        row[0]==='iso'?el('span',{class:'vm-plus','aria-hidden':'true'},KW.icon('plus')):mark(row[0]),
        el('span',null,el('b',null,t(row[1])),el('small',null,t(row[2]))));
    })));
  });
}
function drawRemoved(){
  var l=S.list,rows=l&&l.installed?l.removed:[];
  region(box.vmRemoved,rows,function(){
    if(!rows.length)return null;
    return KW.section(t('Fjernede maskiner'),{note:t('Disken er gemt, til du sletter den.')},el('ul',{class:'rows'},rows.map(function(row){
      var day=/-(\d{4})(\d{2})(\d{2})-\d{6}$/.exec(row.folder);
      var when=day?new Date(+day[1],day[2]-1,+day[3]).toLocaleDateString(KW.locale,{day:'numeric',month:'long'}):'';
      return el('li',{class:'r'},el('div',{class:'who'},el('div',null,el('b',null,row.name),el('small',null,[KW.size(row.bytes),when?t('fjernet {0}',when):null].filter(Boolean).join(', ')))),
        el('div',{class:'actions'},btn(t('Hent tilbage'),function(){act(vm('restore',{place:row.place,folder:row.folder}))},'','back:'+row.folder),
          el('button',{type:'button',class:'iconbtn','aria-label':t('Slet {0} for altid',row.name),title:t('Slet for altid'),'data-k':'purge:'+row.folder,onclick:function(){
            KW.confirm({title:t('Slet {0} for altid?',row.name),text:t('Maskinens disk og øjebliksbilleder bliver slettet. Det kan ikke fortrydes.'),check:t('Ja, slet disken for altid'),button:t('Slet for altid'),danger:true})
              .then(function(ok){if(ok)act(vm('purge',{place:row.place,folder:row.folder}))});
          }},KW.icon('trash'))));
    })));
  });
}
function draw(){drawTop();drawCards();drawNew();drawMem();drawRemoved();screenCheck()}

/* ---- parts shared by the dialogs */
function slider(o){
  var out=el('output'),input=el('input',{type:'range',id:o.id,min:o.min,max:o.max,step:o.step||1,'aria-label':o.label,disabled:o.disabled});
  var hint=el('p',null,o.hint||'');
  hint.hidden=!o.hint;
  function show(){var v=Number(input.value);out.textContent=o.format(v);input.setAttribute('aria-valuetext',o.format(v));
    input.style.setProperty('--p',(o.max>o.min?(v-o.min)/(o.max-o.min)*100:100)+'%')}
  input.value=o.value;show();
  input.addEventListener('input',function(){show();o.change(Number(input.value))});
  return el('div',{class:'vm-sl'},el('div',{class:'vm-sl-h'},el('label',{'for':o.id},o.label),out),el('div',{class:'ctl'},input),hint);
}
function field(label,input,help){
  return [el('label',{'for':input.id},label),input,help?el('p',{class:'vm-help'},help):null];
}
function choice(name,value,now,title,sub,change,off){
  var input=el('input',{type:'radio',name:name,value:value,disabled:off,onchange:function(){change(value)}});
  input.checked=value===now;
  return el('label',{class:'choice'},input,el('span',null,title,sub?el('small',null,sub):null));
}
function check(label,sub,value,change,off){
  var input=el('input',{type:'checkbox',disabled:off,onchange:function(){change(input.checked)}});
  input.checked=value;
  return el('label',{class:'vm-check'},input,el('span',null,label,sub?el('small',null,sub):null));
}
function placeRows(){return (S.opt&&S.opt.places)||[]}
function placeName(id){var p=placeRows().filter(function(x){return x.id===id})[0];return p?say(p.name):id}
function memStep(mb){return Math.floor(mb/256)*256}
function networkPart(value,change,off){
  var lan=S.opt.lan,help=el('p',{class:'vm-help',role:'status'});
  function explain(v){help.textContent=say(v==='lan'?S.opt.lan_note:S.opt.nat_note)}
  explain(value);
  var pick=function(v){explain(v);change(v)};
  return [el('div',{class:'vm-sub'},t('Netværk')),
    choice('vm-net','nat',value,t('Eget net bag denne maskine'),t('Det sikre valg, hvis du er i tvivl.'),pick,off),
    choice('vm-net','lan',value,t('Direkte på hjemmenettet'),lan.ok?t('Får sin egen adresse. Kiosk og maskinen kan ikke se hinanden.'):say(lan.why),pick,off||!lan.ok),help];
}
/* Options first: without them a dialog cannot say what is possible. */
function withOptions(title,then){
  var d=KW.dialog({title:title,body:el('p',{class:'muted',role:'status'},t('Henter…')),onclose:function(){d.gone=true;if(d.onend)d.onend()}});
  Promise.all([loadOptions(),loadBudget()]).then(function(){
    if(d.gone)return;
    if(!S.opt||!S.opt.ok||S.opt.problem){
      d.set('body',el('div',{class:'msg error'},KW.icon('alert-triangle'),el('div',null,say(S.opt&&(S.opt.problem||S.opt.error)||'Det lykkedes ikke.'))));
      d.set('foot',[btn(t('Luk'),function(){d.close()})]);
      return;
    }
    then(d);
  });
}

/* ---- make a new machine: a few short steps */
function slug(name){
  return name.toLowerCase().replace(/æ/g,'ae').replace(/ø/g,'oe').replace(/å/g,'aa').normalize('NFD').replace(/[\u0300-\u036f]/g,'')
    .replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'').slice(0,28).replace(/-+$/,'');
}
function freeId(name){
  var base=slug(name),taken={};
  S.list.machines.forEach(function(m){taken[m.id]=1});
  if(base.length<2)return '';
  var id=base,n=2;
  while(taken[id])id=base+'-'+(n++);
  return id;
}
var USER=/^[a-z][a-z0-9_-]{0,30}$/,TAKEN=['root','daemon','bin','sys','nobody','admin','sudo','adm','www-data'];
var SSH=/^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521)|sk-ssh-ed25519@openssh\.com|sk-ecdsa-sha2-nistp256@openssh\.com) [A-Za-z0-9+/=]{20,}( .*)?$/;
var KEYBOARDS={dk:'Dansk',us:'Engelsk (USA)',gb:'Engelsk (Storbritannien)',de:'Tysk',se:'Svensk',no:'Norsk',fr:'Fransk',es:'Spansk'};

function create(kind){
  var title={'ubuntu-26.04':t('Ny Ubuntu-maskine'),'debian-13':t('Ny Debian-maskine'),windows:t('Ny Windows-maskine'),iso:t('Ny maskine fra ISO-fil')}[kind];
  var upload=null;
  withOptions(title,function(d){
    var os=kind==='windows'?(S.opt.windows11_ok?'windows11':'windows'):kind;
    var places=placeRows().filter(function(p){return p.machines});
    var best=places.slice().sort(function(a,b){return (b.id!=='system')-(a.id!=='system')||b.free_gb-a.free_gb})[0];
    var C={os:os,name:'',place:best?best.id:'',memory:null,cpus:null,disk:null,network:'nat',user:'',password:'',key:'',keyboard:KW.lang==='en'?'us':'dk',
      autostart:false,start:true,anyway:false,iso:'',iso_place:''};
    var i=0,err=errBox();
    function sys(){return S.opt.systems.filter(function(s){return s.id===C.os})[0]}
    var image=!sys().iso;
    var steps=image?['size','net','login']:['iso','size','net','finish'];
    function taken(n){return S.list.machines.some(function(m){return m.name===n})}
    var base={'ubuntu-26.04':'Ubuntu','debian-13':'Debian',windows:'Windows',iso:t('Min maskine')}[kind],n=2;
    C.name=base;while(taken(C.name))C.name=base+' '+(n++);
    function limits(){
      var s=sys(),b=S.budget,host=S.opt.host;
      var top=memStep(host.max_memory_mb),free=b?memStep(Math.min(host.max_memory_mb,Math.max(0,b.free_mb))):top;
      var tight=free<s.min_mem;
      var memMax=tight?top:free;
      var p=places.filter(function(x){return x.id===C.place})[0];
      var room=p?Math.floor(p.free_gb*1e9/1073741824)-8:0;
      return {s:s,tight:tight,memMax:Math.max(s.min_mem,memMax),cpuMax:host.cpus,diskMax:Math.min(2000,room),room:room,hostSmall:top<s.min_mem};
    }
    function fit(){
      var l=limits(),s=l.s,win=/^windows/.test(C.os);
      var want={memory:{'ubuntu-26.04':2048,'debian-13':1024,windows11:8192,windows:4096,iso:2048}[C.os],cpus:win?4:2,disk:win?80:C.os==='iso'?32:24};
      if(C.memory===null||!C.touched)C.memory=want.memory;
      if(C.cpus===null)C.cpus=want.cpus;
      if(C.disk===null||!C.sized)C.disk=want.disk;
      C.memory=Math.max(s.min_mem,Math.min(l.memMax,C.memory));
      C.cpus=Math.max(s.min_cpus,Math.min(l.cpuMax,C.cpus));
      C.disk=Math.max(s.min_disk,Math.min(l.diskMax,C.disk));
    }

    function sizeStep(){
      fit();
      var l=limits(),s=l.s,p=places.filter(function(x){return x.id===C.place})[0];
      var name=el('input',{class:'field',id:'vmName',maxlength:40,autocomplete:'off',value:C.name,oninput:function(){C.name=name.value;err.set('')}});
      var where=el('select',{class:'field',id:'vmPlace',onchange:function(){C.place=where.value;render()}},placeRows().map(function(x){
        var o=el('option',{value:x.id,disabled:!x.machines},t('{0}, {1} GB ledig',say(x.name),KW.num(x.free_gb,0))+(x.machines?'':' '+t('(kan ikke bruges til maskiner)')));
        if(x.id===C.place)o.selected=true;return o;
      }),((S.opt.bad_places)||[]).map(function(x){return el('option',{disabled:true},say(x.name||x.id)+' '+t('(drevet mangler)'))}));
      var out=[field(t('Navn'),name)];
      if(l.tight&&!l.hostSmall){
        out.push(el('div',{class:'banner warn',style:'margin:14px 0 0'},KW.shape('warn'),el('div',null,
          el('b',null,t('Der er kun {0} ledig, og {1} skal bruge mindst {2}.',gbOf(S.budget.free_mb),say(s.name),memText(s.min_mem))),el('div',null,holders()),
          check(t('Lav den alligevel, uden at starte den'),null,C.anyway,function(v){C.anyway=v;render()}))));
      }
      if(l.hostSmall)out.push(el('div',{class:'msg error',style:'margin-top:14px'},KW.icon('alert-triangle'),el('div',null,t('Kiosk har ikke hukommelse nok til det system.'))));
      out.push(slider({id:'vmMemory',label:t('Hukommelse'),min:s.min_mem,max:l.memMax,step:256,value:C.memory,format:memText,change:function(v){C.memory=v;C.touched=true},
        hint:!S.budget?t('Ledig hukommelse kan ikke aflæses lige nu.'):l.tight?'':S.budget.reserve_mb?t('Højst {0} er ledig. Reservens {1} er holdt fri.',gbOf(S.budget.free_mb),gbOf(S.budget.reserve_mb)):t('Højst {0} er ledig.',gbOf(S.budget.free_mb))}),
        slider({id:'vmCpus',label:t('Processorkerner'),min:s.min_cpus,max:l.cpuMax,value:C.cpus,format:cores,change:function(v){C.cpus=v},hint:t('Kiosk har {0}. Skærmen deler dem med maskinen.',l.cpuMax)}),
        el('label',{'for':'vmPlace'},t('Disken skal ligge på')),where);
      if(!p||l.diskMax<s.min_disk)out.push(el('div',{class:'msg error',style:'margin-top:14px'},KW.icon('alert-triangle'),el('div',null,
        p?t('Der er ikke plads nok: {0} GB ledig, og disken skal være mindst {1} GB.',KW.num(p.free_gb,0),s.min_disk):t('Intet sted kan bruges til maskiner.'))));
      else out.push(slider({id:'vmDisk',label:t('Diskstørrelse'),min:s.min_disk,max:l.diskMax,value:C.disk,format:function(v){return v+' GB'},change:function(v){C.disk=v;C.sized=true},
        hint:t('Disken fylder kun det, maskinen har skrevet. Den kan gøres større senere, ikke mindre.')}));
      return out;
    }
    function netStep(){return networkPart(C.network,function(v){C.network=v})}
    function extras(){
      var l=limits(),out=[];
      out.push(check(t('Start maskinen med det samme'),l.tight?t('Ikke muligt, før der er ledig hukommelse.'):null,C.start&&!l.tight,function(v){C.start=v},l.tight));
      out.push(check(t('Start sammen med Kiosk'),t('Venter altid, til reserven ikke er i brug.'),C.autostart,function(v){C.autostart=v}));
      return out;
    }
    function loginStep(){
      var user=el('input',{class:'field',id:'vmUser',maxlength:31,autocomplete:'off',autocapitalize:'none',spellcheck:'false',value:C.user,oninput:function(){C.user=user.value;err.set('')}});
      var pw=el('input',{class:'field',id:'vmPw',type:'password',maxlength:128,autocomplete:'new-password',value:C.password,oninput:function(){C.password=pw.value;err.set('')}});
      var eye=el('button',{type:'button',class:'btn','aria-pressed':'false','aria-label':t('Vis adgangskoden'),onclick:function(){
        var on=pw.type==='password';pw.type=on?'text':'password';eye.setAttribute('aria-pressed',String(on))}},KW.icon('eye'));
      var key=el('textarea',{class:'field',id:'vmKey',rows:3,spellcheck:'false',autocapitalize:'none',placeholder:'ssh-ed25519 AAAA…',oninput:function(){C.key=key.value;err.set('')}});
      key.value=C.key;
      var kb=el('select',{class:'field',id:'vmKb',onchange:function(){C.keyboard=kb.value}},S.opt.keyboards.map(function(k){
        var o=el('option',{value:k},KEYBOARDS[k]?t(KEYBOARDS[k]):k);if(k===C.keyboard)o.selected=true;return o}));
      return [el('p',{class:'vm-help'},t('Med det logger du ind på maskinen. Vælg en adgangskode, en SSH-nøgle eller begge dele.')),
        field(t('Brugernavn'),user),
        el('label',{'for':'vmPw'},t('Adgangskode (mindst 8 tegn)')),el('div',{class:'vm-pw'},pw,eye),
        field(t('SSH-nøgle (valgfri)'),key,t('Indsæt hele linjen fra din .pub-fil.')),
        field(t('Tastatur'),kb),
        extras()];
    }
    function finishStep(){
      var rows=[[t('System'),say(sys().name)],[t('Navn'),C.name],[t('Hukommelse'),memText(C.memory)],[t('Kerner'),String(C.cpus)],
        [t('Disk'),t('{0} GB på {1}',C.disk,placeName(C.place))],[t('ISO-fil'),C.iso],[t('Netværk'),C.network==='lan'?t('Direkte på hjemmenettet'):t('Eget net bag denne maskine')]];
      return [el('div',{class:'vm-sum'},el('dl',null,rows.map(function(r){return [el('dt',null,r[0]),el('dd',null,r[1])]}))),
        /^windows/.test(C.os)?el('div',{class:'banner info'},KW.shape('act'),el('div',null,el('b',null,t('Når Windows spørger efter en disk')),el('div',null,say(S.opt.windows_note)))):null,
        extras()];
    }

    /* the ISO step: pick one that is there, or upload one */
    var upPlace=C.place;
    function isoStep(){
      var out=[];
      if(kind==='windows'){
        out.push(el('p',{class:'vm-help'},t('Hent din egen ISO-fil med Windows hos Microsoft, og læg den op her. Warden lægger selv driverne til disk og netkort på et ekstra drev.')));
        var version=el('select',{class:'field',id:'vmWin',onchange:function(){C.os=version.value;C.touched=C.sized=false;render()}},
          el('option',{value:'windows11',disabled:!S.opt.windows11_ok},'Windows 11'),el('option',{value:'windows'},t('Windows 10 eller Server')));
        version.value=C.os;
        out.push(field(t('Udgave'),version,S.opt.windows11_ok?null:t('Windows 11 kræver TPM-programmet, som ikke er installeret.')));
      }
      var isos=S.opt.isos;
      out.push(el('div',{class:'vm-sub'},t('ISO-fil')));
      if(!isos.length)out.push(el('p',{class:'vm-help'},t('Der ligger ingen ISO-filer endnu.')));
      else out.push(el('ul',{class:'vm-isos'},isos.map(function(f){
        var value=f.place+'/'+f.name;
        return el('li',null,choice('vm-iso',value,C.iso?C.iso_place+'/'+C.iso:'',f.name,KW.size(f.bytes)+', '+placeName(f.place)+(f.used?', '+t('sidder i en maskine'):''),function(){C.iso=f.name;C.iso_place=f.place;err.set('')},!!upload),
          el('button',{type:'button',class:'iconbtn','aria-label':t('Slet {0}',f.name),title:f.used?t('Sidder i en maskine. Skub den ud først.'):t('Slet ISO-filen'),disabled:f.used||!!upload,onclick:function(){
            KW.confirm({title:t('Slet {0}?',f.name),text:t('ISO-filen bliver slettet fra Kiosk. Maskiner, der er installeret fra den, virker stadig.'),button:t('Slet ISO-filen'),danger:true}).then(function(ok){
              if(!ok)return;
              vm('iso-delete',{place:f.place,iso:f.name}).then(function(){if(C.iso===f.name&&C.iso_place===f.place)C.iso='';return loadOptions()}).then(render,function(e){err.set(e.message)});
            });
          }},KW.icon('trash')));
      })));
      out.push(uploadBox());
      return out;
    }
    function uploadBox(){
      var up=el('div',{class:'vm-up'});
      if(upload){
        var pct=el('p',{class:'vm-help',role:'status'}),meter=KW.meter(0);
        upload.show=function(done,total){
          var p=total?done/total*100:0;
          meter.firstChild.style.width=p.toFixed(1)+'%';meter.setAttribute('aria-valuenow',Math.round(p));
          pct.textContent=done>=total&&total?t('Gemmer filen på drevet…'):t('{0} % ({1} af {2})',Math.floor(p),KW.size(done),KW.size(total));
        };
        upload.show(upload.done,upload.total);
        KW.add(up,[el('b',null,t('Lægger {0} op',upload.name)),meter,pct,btn(t('Stop overførslen'),function(){upload.xhr.abort()})]);
        return up;
      }
      var file=el('input',{type:'file',accept:'.iso',hidden:true,onchange:function(){if(file.files[0])start(file.files[0])}});
      var where=places.length>1?el('select',{class:'field',id:'vmUp','aria-label':t('Læg op på'),onchange:function(){upPlace=where.value}},places.map(function(x){
        var o=el('option',{value:x.id},t('{0}, {1} GB ledig',say(x.name),KW.num(x.free_gb,0)));if(x.id===upPlace)o.selected=true;return o})):null;
      KW.add(up,[where?[el('label',{'for':'vmUp'},t('Læg op på')),where,el('div',{style:'height:10px'})]:null,
        btn(t('Læg en ISO-fil op'),function(){file.click()},'',null,'plus'),file]);
      return up;
    }
    function start(f){
      err.set('');
      var name=f.name.normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/æ/gi,'ae').replace(/ø/gi,'oe').replace(/[^A-Za-z0-9 ._()+-]/g,'_').replace(/^[^A-Za-z0-9]+/,'');
      if(!/\.iso$/i.test(f.name)){err.set(t('Vælg en fil, der ender på .iso.'));return}
      if(name.length>125)name=name.slice(0,120)+'.iso';
      var target=places.filter(function(x){return x.id===upPlace})[0]||places[0];
      if(!target){err.set(t('Intet sted kan bruges til maskiner.'));return}
      if(S.opt.isos.some(function(x){return x.place===target.id&&x.name===name})){err.set(t('Der ligger allerede en ISO-fil med det navn.'));return}
      if(f.size>target.free_gb*1e9){err.set(t('Der er ikke plads: filen er {0}, og der er {1} GB ledig.',KW.size(f.size),KW.num(target.free_gb,0)));return}
      var xhr=new XMLHttpRequest();
      upload={xhr:xhr,name:name,done:0,total:f.size,show:function(){}};
      var guard=function(e){e.preventDefault();e.returnValue=''};
      window.addEventListener('beforeunload',guard);
      var end=function(text){
        window.removeEventListener('beforeunload',guard);
        upload=null;
        if(d.gone){KW.toast(text||t('ISO-filen er lagt op.'),text?'bad':null);return}
        loadOptions().then(function(){
          if(!text){C.iso=name;C.iso_place=target.id}
          render();if(text)err.set(text);
        });
      };
      xhr.upload.onprogress=function(e){if(upload){upload.done=e.loaded;upload.total=e.total||f.size;upload.show(upload.done,upload.total)}};
      xhr.onload=function(){
        var r=null;try{r=JSON.parse(xhr.responseText)}catch(e){}
        end(r&&r.ok?'':say(r&&r.error||'Overførslen blev afbrudt, før hele filen var modtaget. Prøv igen.'));
      };
      xhr.onerror=function(){end(t('Overførslen blev afbrudt, før hele filen var modtaget. Prøv igen.'))};
      xhr.onabort=function(){end(t('Overførslen er stoppet.'))};
      xhr.open('POST','/api/vms/iso?place='+encodeURIComponent(target.id)+'&name='+encodeURIComponent(name));
      var meta=document.querySelector('meta[name="warden-csrf"]');
      xhr.setRequestHeader('X-Warden-CSRF',meta?meta.content:'');
      xhr.setRequestHeader('Content-Type','application/octet-stream');
      xhr.send(f);
      render();
    }
    d.onend=function(){if(upload)upload.xhr.abort()};

    function problem(step){
      var l=limits();
      if(step==='iso'&&upload)return t('Vent, til ISO-filen er lagt op.');
      if(step==='iso'&&!C.iso)return t('Vælg en ISO-fil, eller læg en op.');
      if(step==='size'){
        if(!freeId(C.name))return t('Skriv et navn med mindst to bogstaver eller tal.');
        if(l.hostSmall)return t('Kiosk har ikke hukommelse nok til det system.');
        if(l.tight&&!C.anyway)return t('Der er ikke hukommelse nok til at starte den. Sæt hak, hvis den skal laves alligevel.');
        if(!C.place||l.diskMax<l.s.min_disk)return t('Der er ikke plads til disken dér.');
      }
      if(step==='login'){
        if(!USER.test(C.user)||TAKEN.indexOf(C.user)>=0)return t('Brugernavnet skal begynde med et lille bogstav og må ikke være root eller admin.');
        if(C.password&&C.password.length<8)return t('Adgangskoden skal være mindst 8 tegn.');
        if(C.key.trim()&&!SSH.test(C.key.trim()))return t('SSH-nøglen er ikke en offentlig nøgle. Indsæt hele linjen fra .pub-filen.');
        if(!C.password&&!C.key.trim())return t('Vælg en adgangskode eller indsæt en SSH-nøgle, så du kan logge ind.');
      }
      return '';
    }
    function send(button){
      var l=limits();
      var spec={id:freeId(C.name),name:C.name.trim(),os:C.os,place:C.place,cpus:C.cpus,memory_mb:C.memory,disk_gb:C.disk,network:C.network,autostart:C.autostart,start:C.start&&!l.tight};
      if(image){spec.user=C.user;spec.keyboard=C.keyboard;if(C.password)spec.password=C.password;if(C.key.trim())spec.ssh_key=C.key.trim();kept('localStorage','kw-vm-keyboard:'+spec.id,C.keyboard)}
      else{spec.iso=C.iso;spec.iso_place=C.iso_place}
      button.disabled=true;err.set('');
      vm('create',{spec:spec}).then(function(){kept('sessionStorage','kw-vm-new:'+spec.id,spec.name);d.close();KW.toast(t('{0} bliver lavet',spec.name));reload();document.getElementById('main').scrollTop=0},
        function(e){button.disabled=false;err.set(e.message)});
    }
    var last='';
    function render(){
      if(d.gone)return;
      var step=steps[i],build={iso:isoStep,size:sizeStep,net:netStep,login:loginStep,finish:finishStep}[step];
      var at=document.activeElement,fid=at&&d.body.contains(at)?at.id:'';
      var top=last===step?d.body.scrollTop:0;last=step;
      err.set('');
      d.set('body',el('div',{class:'form'},build(),err.el));
      var next=btn(i===steps.length-1?t('Lav maskinen'):t('Næste'),function(){
        var why=problem(step);
        if(why){err.set(why);err.el.scrollIntoView({block:'nearest'});return}
        if(i===steps.length-1)send(next);else{i++;render();d.body.parentNode.querySelector('h2').focus()}
      },'primary');
      d.set('foot',[el('span',{class:'left muted small'},t('Trin {0} af {1}',i+1,steps.length)),
        i?btn(t('Tilbage'),function(){i--;render()}):btn(t('Annullér'),function(){d.close()}),next]);
      d.body.scrollTop=top;
      if(fid&&document.getElementById(fid))document.getElementById(fid).focus();
    }
    render();
  });
}

/* ---- settings */
function machine(id){return S.list.machines.filter(function(m){return m.id===id})[0]}
function settings(id){
  var first=machine(id);if(!first)return;
  withOptions(t('Indstillinger for {0}',first.name),function(d){
    var m=machine(id);if(!m){d.close();return}
    var sys=S.opt.systems.filter(function(s){return s.id===m.os})[0],off=m.state==='off';
    var C={name:m.name,cpus:m.cpus,memory_mb:m.memory_mb,disk_gb:m.disk_gb,network:m.network,autostart:m.autostart,iso:m.iso,iso_place:m.iso_place};
    var err=errBox();
    var free=S.budget?Math.max(0,S.budget.free_mb)+(off?0:m.memory_mb):S.opt.host.max_memory_mb;
    var memMax=Math.max(m.memory_mb,memStep(Math.min(S.opt.host.max_memory_mb,free)));
    var p=placeRows().filter(function(x){return x.id===m.place})[0];
    var diskMax=Math.max(m.disk_gb,Math.min(4000,m.disk_gb+(p?Math.floor(p.free_gb*1e9/1073741824)-8:0)));
    var name=el('input',{class:'field',id:'vmSName',maxlength:40,value:C.name,oninput:function(){C.name=name.value}});
    var parts=[field(t('Navn'),name)];
    if(!off)parts.push(el('div',{class:'banner info',style:'margin:14px 0 0'},KW.shape('act'),el('div',null,t('Sluk maskinen for at ændre hukommelse, kerner, disk, net og ISO-fil.'))));
    parts.push(slider({id:'vmSMem',label:t('Hukommelse'),min:Math.min(sys.min_mem,m.memory_mb),max:memMax,step:256,value:C.memory_mb,format:memText,disabled:!off,change:function(v){C.memory_mb=v},
        hint:off&&S.budget?t('Højst {0} er ledig.',gbOf(S.budget.free_mb)):''}),
      slider({id:'vmSCpu',label:t('Processorkerner'),min:sys.min_cpus,max:Math.max(S.opt.host.cpus,m.cpus),value:C.cpus,format:cores,disabled:!off,change:function(v){C.cpus=v}}),
      slider({id:'vmSDisk',label:t('Diskstørrelse'),min:m.disk_gb,max:diskMax,value:C.disk_gb,format:function(v){return v+' GB'},disabled:!off,change:function(v){C.disk_gb=v},
        hint:t('Disken ligger på {0}. Den kan gøres større, ikke mindre. Slet øjebliksbillederne først.',placeName(m.place))}),
      networkPart(C.network,function(v){C.network=v},!off));
    if(sys.iso){
      var iso=el('select',{class:'field',id:'vmSIso',disabled:!off,onchange:function(){var v=iso.value.split('/');C.iso_place=v.shift();C.iso=v.join('/');if(!iso.value)C.iso_place=''}},
        el('option',{value:''},t('Ingen')),S.opt.isos.map(function(f){return el('option',{value:f.place+'/'+f.name},f.name+' ('+placeName(f.place)+')')}));
      iso.value=m.iso?m.iso_place+'/'+m.iso:'';
      parts.push(field(t('ISO-fil i drevet'),iso));
    }
    parts.push(check(t('Start sammen med Kiosk'),t('Venter altid, til reserven ikke er i brug.'),C.autostart,function(v){C.autostart=v}));
    var save=btn(t('Gem'),function(){
      var change={};
      ['name','cpus','memory_mb','disk_gb','network','autostart'].forEach(function(k){if(C[k]!==m[k])change[k]=C[k]});
      if(C.iso!==m.iso||C.iso_place!==m.iso_place){change.iso=C.iso;change.iso_place=C.iso_place}
      if(!C.name.trim()){err.set(t('Skriv et navn.'));return}
      if(!Object.keys(change).length){d.close();return}
      save.disabled=true;err.set('');
      vm('edit',{name:id,spec:change}).then(function(r){d.close();KW.toast(say(r.note||'Gemt.'));reload()},function(e){save.disabled=false;err.set(e.message);err.el.scrollIntoView({block:'nearest'});reload()});
    },'primary');
    d.set('body',el('div',{class:'form'},parts,err.el));
    d.set('foot',[btn(t('Annullér'),function(){d.close()}),save]);
  });
}

/* ---- snapshots */
function snapshots(id){
  var m=machine(id);if(!m)return;
  var err=errBox(),jobNode=el('div'),listNode=el('div'),data=null,label='';
  var input=el('input',{class:'field',maxlength:80,placeholder:t('Beskrivelse, f.eks. før opdatering'),'aria-label':t('Beskrivelse'),oninput:function(){label=input.value}});
  var take=btn(t('Tag øjebliksbillede'),function(){
    take.disabled=true;err.set('');
    vm('snapshot',{name:id,label:label.trim()}).then(function(){input.value=label='';reload();watch()},function(e){take.disabled=false;err.set(e.message)});
  },'primary');
  var d=KW.dialog({title:t('Øjebliksbilleder af {0}',m.name),sub:t('Et øjebliksbillede husker maskinen, som den er lige nu, så du kan gå tilbage.'),
    body:[jobNode,listNode,el('div',{class:'vm-take'},input,take),err.el],onclose:function(){
      var i=S.listeners.indexOf(load);if(i>=0)S.listeners.splice(i,1);clearInterval(poll);
    }});
  var poll=setInterval(watch,1500);
  function job(){return S.list.jobs.filter(function(j){return j.machine===id&&running(j)})[0]}
  function watch(){
    var j=job(),last=S.list.jobs.filter(function(x){return x.machine===id})[0];
    var show=j||(last&&last.state==='failed'&&!dismissed(last.id)&&recent(last)?last:null);
    region(jobNode,show&&[show.id,show.state,show.step],function(){return show?el('div',{class:'vm-banner-job'},jobBox(show,nameOf(id),{dismiss:function(){dismiss(show.id);watch()}})):null});
    take.disabled=!!j;
    listNode.querySelectorAll('button').forEach(function(b){b.disabled=!!j});
  }
  function start(verb,row){
    err.set('');
    vm(verb,{name:id,snapshot:row.name}).then(function(){reload();watch()},function(e){err.set(e.message)});
  }
  function rows(){
    if(!data)return el('p',{class:'muted',role:'status'},t('Henter…'));
    if(!data.ok)return el('div',{class:'msg error'},KW.icon('alert-triangle'),el('div',null,say(data.error)));
    if(!data.snapshots.length)return el('p',{class:'muted'},t('Der er ingen øjebliksbilleder endnu.'));
    return el('ul',{class:'rows vm-snaps'},data.snapshots.slice().reverse().map(function(row){
      var title=row.label||t('Uden beskrivelse'),when=row.created?KW.clock(row.created):'';
      return el('li',{class:'r'},el('div',{class:'who'},el('div',null,el('b',null,title),el('small',null,[when,row.state==='running'?t('taget, mens den kørte'):t('taget, mens den var slukket')].filter(Boolean).join(', ')))),
        el('div',{class:'actions'},btn(t('Gå tilbage'),function(){
          KW.confirm({title:t('Gå tilbage til "{0}"?',title),text:t('Alt, der er lavet inde i maskinen efter {0}, går tabt. Det kan ikke fortrydes. Tag et nyt øjebliksbillede først, hvis du vil kunne komme tilbage til nu.',when),
            check:t('Ja, det nyeste må gå tabt'),button:t('Gå tilbage'),danger:true}).then(function(ok){if(ok)start('revert',row)});
        }),el('button',{type:'button',class:'iconbtn','aria-label':t('Slet "{0}"',title),title:t('Slet'),onclick:function(){
          KW.confirm({title:t('Slet "{0}"?',title),text:t('Du kan ikke længere gå tilbage til det. Maskinen selv ændres ikke.'),button:t('Slet'),danger:true}).then(function(ok){if(ok)start('snapshot-delete',row)});
        }},KW.icon('trash'))));
    }));
  }
  function load(){
    KW.get('/api/vms/get?id='+encodeURIComponent(id)).then(function(r){data=r},function(e){data={ok:false,error:e.message}}).then(function(){
      listNode.replaceChildren();KW.add(listNode,rows());watch();
    });
  }
  listNode.replaceChildren(rows());
  S.listeners.push(load);
  load();
}

/* ---- remove: the disk is kept unless the other choice is made */
function removeDialog(id){
  var m=machine(id);if(!m)return;
  if(m.state!=='off'){
    var w=KW.dialog({title:t('Sluk {0} først',m.name),body:el('p',null,t('En maskine kan kun fjernes, når den er slukket.')),
      foot:[btn(t('Annullér'),function(){w.close()}),m.state==='running'?btn(t('Sluk pænt'),function(){w.close();shutDown(m)},'primary'):null]});
    return;
  }
  var del=false,sure=false,err=errBox();
  var yes=btn(t('Fjern maskinen'),function(){
    yes.disabled=true;err.set('');
    vm('remove',{name:id,delete_disk:del}).then(function(r){d.close();KW.toast(say(r.note||''));reload()},function(e){yes.disabled=false;err.set(e.message)});
  },'primary');
  var box2=el('div');
  function update(){
    yes.textContent=del?t('Slet for altid'):t('Fjern maskinen');
    yes.className='btn primary'+(del?' danger':'');
    yes.disabled=del&&!sure;
    box2.hidden=!del;
  }
  KW.add(box2,check(t('Ja, slet disken for altid'),null,false,function(v){sure=v;update()}));
  var d=KW.dialog({title:t('Fjern {0}?',m.name),body:[
    choice('vm-del','keep','keep',t('Fjern maskinen, gem disken'),t('Du kan hente den tilbage senere. Disken bliver ved med at fylde.'),function(){del=false;update()}),
    choice('vm-del','delete','keep',t('Slet maskinen og disken'),t('Alt inde i maskinen og dens øjebliksbilleder forsvinder for altid.'),function(){del=true;update()}),
    box2,err.el],foot:[btn(t('Annullér'),function(){d.close()}),yes]});
  update();
}

/* ---- the screen of a machine, in the window itself */
var US={},DK={};
function layout(map,codes,plain,shift,alt){
  codes.forEach(function(code,i){
    if(plain[i]!==' ')map[plain[i]]=[code,0,0];
    if(shift&&shift[i]!==' ')map[shift[i]]=[code,1,0];
    if(alt&&alt[i]&&alt[i]!==' ')map[alt[i]]=[code,0,1];
  });
}
var DIGITS=['Digit1','Digit2','Digit3','Digit4','Digit5','Digit6','Digit7','Digit8','Digit9','Digit0'];
var LETTERS='abcdefghijklmnopqrstuvwxyz'.split('').map(function(c){return 'Key'+c.toUpperCase()});
[US,DK].forEach(function(map){layout(map,LETTERS,'abcdefghijklmnopqrstuvwxyz','ABCDEFGHIJKLMNOPQRSTUVWXYZ');map[' ']=['Space',0,0]});
layout(US,DIGITS,'1234567890','!@#$%^&*()');
layout(US,['Backquote','Minus','Equal','BracketLeft','BracketRight','Backslash','Semicolon','Quote','Comma','Period','Slash'],"`-=[]\\;',./",'~_+{}|:"<>?');
layout(DK,DIGITS,'1234567890','!"#¤%&/()=',' @£$  {[]}');
layout(DK,['Backquote','Minus','Equal','BracketLeft','BracketRight','Semicolon','Quote','Backslash','IntlBackslash','Comma','Period','Slash'],"½+ å æø'<,.-",'§? Å ÆØ*>;:_','  |     \\   ');
DK['€']=['KeyE',0,1];  /* AltGr+5 is ½ on Linux */
var DEAD={'´':['Equal',0,0],'`':['Equal',1,0],'¨':['BracketRight',0,0],'^':['BracketRight',1,0],'~':['BracketRight',0,1]};
var SPECIAL={'\n':[0xff0d,'Enter'],'\t':[0xff09,'Tab'],'\b':[0xff08,'Backspace']};
function keysym(ch){var c=ch.codePointAt(0);return c<256?c:0x01000000+c}
function tap(rfb,ch,kb){
  if(SPECIAL[ch]){rfb.sendKey(SPECIAL[ch][0],SPECIAL[ch][1]);return}
  var map=kb==='us'?US:kb==='dk'?DK:null,key=map&&map[ch],dead=map===DK&&DEAD[ch];
  if(dead)key=dead;
  var shift=key?key[1]:/[A-ZÆØÅ!@#$%^&*()_+{}|:"<>?~]/.test(ch),alt=key&&key[2];
  if(shift)rfb.sendKey(0xffe1,'ShiftLeft',true);
  if(alt)rfb.sendKey(0xfe03,'AltRight',true);
  rfb.sendKey(keysym(ch),key?key[0]:null);
  if(alt)rfb.sendKey(0xfe03,'AltRight',false);
  if(shift)rfb.sendKey(0xffe1,'ShiftLeft',false);
  if(dead)rfb.sendKey(32,'Space');
}
function typeText(text){
  var s=S.scr;if(!s||!s.rfb)return;
  var chars=Array.from(text.replace(/\r\n?/g,'\n')),i=0;
  (function some(){
    if(S.scr!==s||!s.rfb)return;
    chars.slice(i,i+10).forEach(function(c){tap(s.rfb,c,s.kb)});
    i+=10;
    if(i<chars.length)setTimeout(some,30);
  })();
}

function openScreen(id){
  var m=machine(id),win=document.querySelector('.kw-win');
  if(!m||!win)return;
  if(S.scr)closeScreen(true);
  var s=S.scr={id:id,rfb:null,tries:0,kb:kept('localStorage','kw-vm-keyboard:'+id)||(KW.lang==='en'?'us':'dk'),ctrl:false,from:document.activeElement};
  if(s.kb!=='dk'&&s.kb!=='us')s.kb='';
  var title=el('h2',{tabindex:'-1'},m.name,el('small'));
  s.state=title.lastChild;
  s.area=el('div',{class:'vm-vnc'});
  s.msg=el('div',{class:'vm-msg',role:'status'});
  s.cad=btn('Ctrl+Alt+Del',function(){if(s.rfb){s.rfb.sendCtrlAltDel();s.rfb.focus()}},'','cad');
  s.paste=btn(t('Indsæt tekst'),function(){pasteDialog()},'','paste','copy');
  s.full=btn(el('span',null,t('Fuld skærm')),function(){fullScreen()},'vm-full','full','maximize');
  var touch=window.matchMedia('(pointer:coarse)').matches;
  var type=el('textarea',{class:'vm-type','aria-label':t('Skriv til maskinen'),autocomplete:'off',autocapitalize:'none',autocorrect:'off',spellcheck:'false'});
  s.keys=el('div',{class:'vm-keys',hidden:true});
  s.kbd=touch?btn(t('Tastatur'),function(){
    var show=s.keys.hidden;s.keys.hidden=!show;s.kbd.setAttribute('aria-pressed',String(show));
    if(show){type.value='  ';type.focus();type.setSelectionRange(2,2)}else type.blur();
  },'','kbd'):null;
  var key=function(label,sym,code){return btn(label,function(){if(s.rfb){s.rfb.sendKey(sym,code);if(s.ctrl)ctrl(false)}type.focus()})};
  var ctrlKey=btn('Ctrl',function(){ctrl(!s.ctrl);type.focus()});
  function ctrl(on){s.ctrl=on;ctrlKey.setAttribute('aria-pressed',String(on));if(s.rfb)s.rfb.sendKey(0xffe3,'ControlLeft',on)}
  KW.add(s.keys,[key('Esc',0xff1b,'Escape'),key('Tab',0xff09,'Tab'),ctrlKey,key('←',0xff51,'ArrowLeft'),key('↑',0xff52,'ArrowUp'),key('↓',0xff54,'ArrowDown'),key('→',0xff53,'ArrowRight'),key('Enter',0xff0d,'Enter')]);
  /* a phone keyboard only tells what changed in a field: two spaces are kept there, so Backspace has something to take */
  type.addEventListener('input',function(){
    var v=type.value;
    if(v.length<2)typeText('\b'.repeat(2-v.length));else typeText(v.slice(2));
    if(s.ctrl)setTimeout(function(){ctrl(false)},50);
    type.value='  ';type.setSelectionRange(2,2);
  });
  s.el=el('section',{class:'vm-screen','data-open':true,'aria-label':t('Skærmen på {0}',m.name)},
    el('div',{class:'vm-sbar'},el('button',{type:'button',class:'btn vm-back','aria-label':t('Tilbage til maskinerne'),title:t('Tilbage til maskinerne'),onclick:function(){closeScreen()}},KW.icon('chevron-left')),
      title,s.cad,s.paste,s.kbd,s.full),
    el('div',{class:'vm-area'},s.area,s.msg),s.keys,type);
  win.appendChild(s.el);
  win.querySelectorAll('.kw-winh,#main').forEach(function(n){n.inert=true});
  if(location.hash!=='#skaerm-'+id)history.pushState({vm:id},'','#skaerm-'+id);
  title.focus();
  connect();
}
function tools(on){var s=S.scr;[s.cad,s.paste,s.kbd].forEach(function(b){if(b)b.disabled=!on});if(!on&&s.kbd){s.keys.hidden=true;s.kbd.setAttribute('aria-pressed','false')}}
function message(title,text,actions){
  var s=S.scr;if(!s)return;
  s.msg.hidden=!title;
  s.msg.replaceChildren();
  if(title)KW.add(s.msg,[el('b',null,title),text?el('p',null,text):null,actions?el('div',{class:'actions'},actions):null]);
}
function drop(){var s=S.scr;if(s&&s.rfb){var r=s.rfb;s.rfb=null;try{r.disconnect()}catch(e){}}if(s)s.area.replaceChildren()}
function connect(){
  var s=S.scr;if(!s)return;
  drop();tools(false);
  var turn=++s.tries,mine=function(){return S.scr===s&&s.tries===turn};
  s.off=false;
  var m=machine(s.id);
  if(m&&(m.state==='off'||m.state==='unknown')){lost();return}
  message(t('Forbinder til skærmen…'));
  import('/novnc/core/rfb.js').then(function(mod){
    if(!mine())return;
    return vm('console',{name:s.id}).then(function(r){
      if(!mine())return;
      var rfb=new mod['default'](s.area,(location.protocol==='https:'?'wss://':'ws://')+location.host+r.console.path,{shared:true});
      var up=false;
      rfb.scaleViewport=true;
      rfb.background='transparent';
      s.rfb=rfb;
      rfb.addEventListener('connect',function(){if(!mine()||s.rfb!==rfb)return;up=true;tools(true);message('');rfb.focus()});
      rfb.addEventListener('disconnect',function(){if(!mine()||s.rfb!==rfb)return;s.rfb=null;s.area.replaceChildren();tools(false);lost(up)});
      rfb.addEventListener('securityfailure',function(){if(mine())message(t('Skærmen afviste forbindelsen'),t('Prøv igen. Virker det ikke, så sluk maskinen, og tænd den igen.'),again())});
    },function(e){if(mine())message(t('Skærmen kunne ikke åbnes'),e.message,again())});
  },function(){if(mine())message(t('Skærmprogrammet mangler'),t('noVNC kunne ikke hentes fra Kiosk. Installér virtuelle maskiner igen, eller genindlæs siden.'),again())});
}
function again(){return [btn(t('Prøv igen'),connect,'primary','again','refresh'),btn(t('Tilbage'),function(){closeScreen()})]}
/* The line went: ask the machines whether it was turned off, or only the connection was lost. */
function lost(up){
  var s=S.scr;if(!s)return;
  var turn=s.tries;
  message(t('Forbindelsen er afbrudt…'));
  loadList().then(function(){
    if(S.scr!==s||s.tries!==turn)return;
    var m=machine(s.id);
    if(!m){closeScreen();return}
    if(m.state==='off')offMessage(m);
    else if(up)message(t('Forbindelsen til skærmen blev afbrudt'),t('Maskinen kører stadig. Prøv at forbinde igen.'),again());
    else message(t('Skærmen kunne ikke åbnes'),t('Nøglen til skærmen virker kun én gang og kun i et minut. Prøv igen, så laves en ny.'),again());
  });
}
function offMessage(m){
  var s=S.scr;s.off=true;
  drop();tools(false);
  message(t('{0} er slukket',m.name),t('Der er ingen skærm at vise, før den er tændt igen.'),[btn(t('Tænd'),function(){
    vm('start',{name:m.id}).then(function(){message(t('Starter maskinen…'));setTimeout(function(){loadList().then(function(){if(S.scr===s){s.off=false;connect()}})},1500)},
      function(e){KW.toast(e.message,'bad')});
  },'primary','poweron','power'),btn(t('Tilbage'),function(){closeScreen()})]);
}
function screenCheck(){
  var s=S.scr;if(!s||!S.list)return;
  var m=machine(s.id);
  if(!m){closeScreen();return}
  s.state.textContent=t(STATES[m.state]||STATES.unknown);
  if(m.state==='off'&&!s.off)offMessage(m);
}
function fullScreen(){
  var s=S.scr,node=s.el;
  var label=function(on){s.full.lastChild.textContent=on?t('Afslut fuld skærm'):t('Fuld skærm')};
  if(document.fullscreenElement){document.exitFullscreen();return}
  if(node.requestFullscreen){
    node.requestFullscreen().then(function(){
      label(true);
      node.onfullscreenchange=function(){label(!!document.fullscreenElement)};
    },function(){label(node.classList.toggle('max'))});
  }else label(node.classList.toggle('max'));
}
function pasteDialog(){
  var s=S.scr;if(!s)return;
  var area=el('textarea',{class:'field vm-paste','aria-label':t('Tekst, der skal skrives i maskinen'),spellcheck:'false',autocapitalize:'none'});
  var kb=el('select',{class:'field',id:'vmPasteKb',onchange:function(){s.kb=kb.value;kept('localStorage','kw-vm-keyboard:'+s.id,kb.value)}},
    el('option',{value:'dk'},t('Dansk')),el('option',{value:'us'},t('Engelsk (USA)')),el('option',{value:''},t('Et andet')));
  kb.value=s.kb;
  var d=KW.dialog({title:t('Indsæt tekst'),sub:t('Teksten bliver tastet ind i maskinen, hvor markøren står.'),
    body:el('div',{class:'form'},area,el('label',{'for':'vmPasteKb'},t('Tastaturet inde i maskinen')),kb),
    foot:[btn(t('Annullér'),function(){d.close()}),btn(t('Skriv teksten'),function(){var v=area.value;d.close();if(s.rfb)s.rfb.focus();typeText(v)},'primary')]});
  area.focus();
}
function closeScreen(replacing){
  var s=S.scr;if(!s)return;
  drop();
  S.scr=null;
  if(document.fullscreenElement)document.exitFullscreen();
  s.el.remove();
  document.querySelectorAll('.kw-win>.kw-winh,.kw-win>#main').forEach(function(n){n.inert=false});
  if(replacing)return;
  if(location.hash.indexOf('#skaerm-')===0){
    if(history.state&&history.state.vm)history.back();else history.replaceState(null,'',location.pathname+location.search);
  }
  var back=s.from&&s.from.isConnected?s.from:box.vmCards.querySelector('[data-k="open:'+s.id+'"]');
  if(back&&back.focus)back.focus();
  shoot();
}
window.addEventListener('popstate',function(){if(S.scr&&location.hash!=='#skaerm-'+S.scr.id)closeScreen()});
window.addEventListener('keydown',function(e){
  if(e.key!=='Escape'||!S.scr||document.querySelector('dialog[open]')||S.scr.area.contains(document.activeElement))return;
  e.preventDefault();setTimeout(closeScreen,0);
});

/* ---- start */
var opened=false;
KW.store.on(function(data){
  S.server=data.server;
  var was=installJob();
  S.jobs=(data.server&&data.server.jobs)||[];
  var now=installJob();
  if(was&&running(was)&&now&&!running(now)){
    if(now.state==='ok'){KW.toast(t('Virtuelle maskiner er klar'));S.opt=null}
    loadFeatures();loadList();loadBudget();
  }
  if(S.list&&!S.list.installed&&S.jobs.some(function(j){return j.what==='feature-install'&&running(j)})&&!(S.feat&&S.feat.job))loadFeatures();
  draw();
});
S.listeners.push(function(){loadOptions()});
draw();
loadList().then(function(){
  if(opened)return;
  opened=true;
  var hash=/^#skaerm-([a-z0-9-]+)$/.exec(location.hash);
  if(hash&&S.list&&machine(hash[1])){history.replaceState(null,'',location.pathname);openScreen(hash[1])}
  else if(location.hash==='#ny'){var n=document.getElementById('ny');if(n)n.scrollIntoView()}
});
loadOptions();
tick();
shoot();
"""

EN = {**api_apps.EN, **api_vms.EN}  # what the helper says about installing and about the machines
EN.update({
    "(drevet mangler)": "(the drive is missing)", "(kan ikke bruges til maskiner)": "(cannot hold machines)", "1 kerne": "1 core", "{0} kerner": "{0} cores",
    "Adresse: {0}": "Address: {0}", "Afslut fuld skærm": "Leave full screen", "Fuld skærm": "Full screen",
    "Alt inde i maskinen og dens øjebliksbilleder forsvinder for altid.": "Everything inside the machine and its snapshots are gone for good.",
    "Alt, der er lavet inde i maskinen efter {0}, går tabt. Det kan ikke fortrydes. Tag et nyt øjebliksbillede først, hvis du vil kunne komme tilbage til nu.":
        "Everything done inside the machine after {0} is lost. This cannot be undone. Take a new snapshot first if you want to be able to come back to now.",
    "Andet system": "Another system", "Arbejder": "Working", "Beskrivelse": "Description", "Beskrivelse, f.eks. før opdatering": "Description, e.g. before the update",
    "Bliver lavet": "Being made", "De stribede {0} bruges først, hvis reserven starter — de holdes blot fri til den.": "The striped {0} is only used if the standby starts — it is simply kept free for it.",
    "Debian": "Debian", "Den er ikke lukket endnu. Svarer den ikke, så vælg Sluk hårdt i menuen.": "It has not shut down yet. If it does not answer, choose Force off in the menu.",
    "Der er ikke hukommelse nok": "There is not enough memory",
    "Der er ikke hukommelse nok til at starte den. Sæt hak, hvis den skal laves alligevel.": "There is not enough memory to start it. Tick the box to make it anyway.",
    "Der er ikke plads nok: {0} GB ledig, og disken skal være mindst {1} GB.": "Not enough room: {0} GB free, and the disk must be at least {1} GB.",
    "Der er ikke plads til disken dér.": "There is no room for the disk there.",
    "Der er ikke plads: filen er {0}, og der er {1} GB ledig.": "No room: the file is {0}, and {1} GB is free.",
    "Der er ingen skærm at vise, før den er tændt igen.": "There is no screen to show until it is turned on again.",
    "Der er ingen øjebliksbilleder endnu.": "There are no snapshots yet.",
    "Der er kun {0} ledig, ikke nok til en maskine mere.": "Only {0} is free, not enough for another machine.",
    "Der er kun {0} ledig, og {1} skal bruge mindst {2}.": "Only {0} is free, and {1} needs at least {2}.",
    "Der installeres noget andet": "Something else is being installed", "Der ligger ingen ISO-filer endnu.": "There are no ISO files yet.",
    "Det lykkedes ikke at gøre klar": "Getting ready failed", "Det sikre valg, hvis du er i tvivl.": "The safe choice if you are unsure.",
    "Det svarer til at trække strømmen ud. Det, der ikke er gemt inde i maskinen, går tabt.": "It is like pulling the plug. Whatever is not saved inside the machine is lost.",
    "Det tager nogle minutter. Du kan lukke siden imens, det kører videre.": "It takes a few minutes. You can close the page meanwhile, it carries on.",
    "Direkte på hjemmenettet": "Directly on the home network", "Disken er gemt, til du sletter den.": "The disk is kept until you delete it.",
    "Disken fylder kun det, maskinen har skrevet. Den kan gøres større senere, ikke mindre.": "The disk only takes what the machine has written. It can be made bigger later, not smaller.",
    "Disken ligger på {0}. Den kan gøres større, ikke mindre. Slet øjebliksbillederne først.": "The disk is on {0}. It can be made bigger, not smaller. Delete the snapshots first.",
    "Disken skal ligge på": "Put the disk on", "Diskstørrelse": "Disk size", "Du har {0} til flere maskiner.": "You have {0} for more machines.",
    "Du kan hente den tilbage senere. Disken bliver ved med at fylde.": "You can bring it back later. The disk keeps taking up room.",
    "Du kan ikke længere gå tilbage til det. Maskinen selv ændres ikke.": "You can no longer go back to it. The machine itself does not change.",
    "Eget net bag denne maskine": "Its own network behind this machine", "En maskine kan kun fjernes, når den er slukket.": "A machine can only be removed when it is off.",
    "En virtuel maskine er en ekstra computer inde i Kiosk, med sit eget system og sin egen skærm.": "A virtual machine is an extra computer inside the Kiosk, with its own system and its own screen.",
    "Engelsk (Storbritannien)": "English (UK)", "Engelsk (USA)": "English (US)", "Et andet": "Another",
    "Et øjebliksbillede husker maskinen, som den er lige nu, så du kan gå tilbage.": "A snapshot remembers the machine as it is now, so you can go back.",
    "Fjern maskinen": "Remove the machine", "Fjern maskinen, gem disken": "Remove the machine, keep the disk", "Fjernede maskiner": "Removed machines",
    "Forbindelsen er afbrudt…": "The connection is gone…", "Forbindelsen til skærmen blev afbrudt": "The connection to the screen was lost",
    "Forbinder til skærmen…": "Connecting to the screen…", "Fortsæt": "Resume", "Fra din egen ISO-fil": "From your own ISO file", "Fra en ISO-fil": "From an ISO file",
    "Fransk": "French", "Får sin egen adresse. Kiosk og maskinen kan ikke se hinanden.": "Gets its own address. The Kiosk and the machine cannot see each other.",
    "Gemmer filen på drevet…": "Saving the file to the drive…", "Giv mindre hukommelse": "Give it less memory", "Gå tilbage": "Go back",
    'Gå tilbage til "{0}"?': 'Go back to "{0}"?', "Gør klar til virtuelle maskiner…": "Getting ready for virtual machines…",
    "Hent din egen ISO-fil med Windows hos Microsoft, og læg den op her. Warden lægger selv driverne til disk og netkort på et ekstra drev.":
        "Get your own Windows ISO file from Microsoft and upload it here. Warden puts the disk and network drivers on an extra drive for you.",
    "Henter billedet af skærmen…": "Fetching the picture of the screen…", "Henter maskinerne…": "Fetching the machines…", "Holdes til reserven": "Held for the standby",
    "Hukommelsen går til reserven først. Maskiner, der starter med Kiosk, starter af sig selv, når reserven er leveret tilbage.":
        "The standby gets the memory first. Machines that start with the Kiosk start by themselves when the standby is handed back.",
    "Højst {0} er ledig.": "At most {0} is free.", "Højst {0} er ledig. Reservens {1} er holdt fri.": "At most {0} is free. The standby's {1} is kept aside.",
    "ISO-fil": "ISO file", "ISO-fil i drevet": "ISO file in the drive",
    "ISO-filen bliver slettet fra Kiosk. Maskiner, der er installeret fra den, virker stadig.": "The ISO file is deleted from the Kiosk. Machines installed from it still work.",
    "Ikke muligt, før der er ledig hukommelse.": "Not possible until there is free memory.", "Indstillinger for {0}": "Settings for {0}",
    "Indsæt hele linjen fra din .pub-fil.": "Paste the whole line from your .pub file.", "Indsæt tekst": "Paste text",
    "Ingen maskiner endnu": "No machines yet", "Intet billede af skærmen lige nu. Åbn den for at se den.": "No picture of the screen right now. Open it to see it.",
    "Intet sted kan bruges til maskiner.": "No place can hold machines.", "Ja, det nyeste må gå tabt": "Yes, the latest may be lost",
    "Ja, slet disken for altid": "Yes, delete the disk for good",
    "Kan ikke tændes lige nu: der er {0} ledig, og den skal bruge {1}.": "Cannot be turned on right now: {0} is free, and it needs {1}.",
    "Kerner": "Cores", "Kiosk har {0}. Skærmen deler dem med maskinen.": "The Kiosk has {0}. The screen shares them with the machine.",
    "Kiosk henter programmerne til det én gang. Skærmen og reserven kører videre imens.": "The Kiosk fetches the programs for it once. The screen and the standby keep running meanwhile.",
    "Klar på et par minutter": "Ready in a few minutes", "Lav den alligevel, uden at starte den": "Make it anyway, without starting it", "Lav en ny": "Make a new one",
    "Lav en ny virtuel maskine": "Make a new virtual machine", "Lav maskinen": "Make the machine", "Ledig": "Free",
    "Ledig hukommelse kan ikke aflæses lige nu.": "Free memory cannot be read right now.", "Let og klar på få minutter": "Light and ready in minutes",
    "Luk en anden maskine eller app, eller giv maskinen mindre hukommelse.": "Close another machine or app, or give the machine less memory.",
    "Lukker ned": "Shutting down", "Lukket, mens reserven er i brug. Starter af sig selv bagefter.": "Closed while the standby is in use. Starts by itself afterwards.",
    "Læg en ISO-fil op": "Upload an ISO file", "Læg op på": "Upload to", "Lægger {0} op": "Uploading {0}",
    "Maskinen bliver bedt om at genstarte. Gem først dit arbejde inde i den.": "The machine is asked to restart. Save your work inside it first.",
    "Maskinen kører stadig. Prøv at forbinde igen.": "The machine is still running. Try connecting again.",
    "Maskinen svarer ikke. Vent et øjeblik, eller genstart Kiosk.": "The machine does not answer. Wait a moment, or restart the Kiosk.",
    "Maskinen {0} er lavet": "The machine {0} is made", "Maskinens disk og øjebliksbilleder bliver slettet. Det kan ikke fortrydes.": "The machine's disk and snapshots are deleted. This cannot be undone.",
    "Maskinerne kan ikke læses lige nu": "The machines cannot be read right now", "Maskinerne kan ikke styres lige nu": "The machines cannot be controlled right now",
    "Med det logger du ind på maskinen. Vælg en adgangskode, en SSH-nøgle eller begge dele.": "You log in to the machine with it. Choose a password, an SSH key or both.",
    "Mere om {0}": "More about {0}", "Min maskine": "My machine", "Norsk": "Norwegian", "Ny Debian-maskine": "New Debian machine", "Ny Ubuntu-maskine": "New Ubuntu machine",
    "Ny Windows-maskine": "New Windows machine", "Ny maskine fra ISO-fil": "New machine from an ISO file",
    "Når Windows spørger efter en disk": "When Windows asks for a disk",
    "Nøglen til skærmen virker kun én gang og kun i et minut. Prøv igen, så laves en ny.": "The key for the screen works only once and only for a minute. Try again and a new one is made.",
    "Overførslen er stoppet.": "The upload is stopped.", "Processorkerner": "Processor cores",
    "Prøv igen. Virker det ikke, så sluk maskinen, og tænd den igen.": "Try again. If that does not work, turn the machine off and on again.",
    "Reserven er i brug. Dine egne maskiner venter": "The standby is in use. Your own machines wait",
    "Reservens plads bliver aldrig lånt ud. Luk en anden maskine eller app, eller giv maskinen mindre hukommelse.": "The standby's share is never lent out. Close another machine or app, or give the machine less memory.",
    "Den opdateres med et tryk under Opdateringer. Alt andet kører videre imens.":
        "It is updated with one press under Updates. Everything else keeps running meanwhile.",
    "Gå til Opdateringer": "Go to Updates",
    "SSH-nøgle (valgfri)": "SSH key (optional)", "Se drev": "See drives", "Serverdelen er for gammel til virtuelle maskiner": "The server part is too old for virtual machines",
    "Sidder i en maskine. Skub den ud først.": "It is in a machine. Eject it first.", "Skriv et navn med mindst to bogstaver eller tal.": "Write a name with at least two letters or digits.",
    "Skriv teksten": "Type the text", "Skriv til maskinen": "Type to the machine", "Skub ISO-filen ud": "Eject the ISO file",
    "Skærmen afviste forbindelsen": "The screen refused the connection", "Skærmen kunne ikke åbnes": "The screen could not be opened", "Skærmen på {0}": "The screen of {0}",
    "Skærmprogrammet mangler": "The screen program is missing", 'Slet "{0}"': 'Delete "{0}"', 'Slet "{0}"?': 'Delete "{0}"?', "Slet ISO-filen": "Delete the ISO file",
    "Slet maskinen og disken": "Delete the machine and the disk", "Slet {0}": "Delete {0}", "Slet {0} for altid": "Delete {0} for good", "Slet {0}?": "Delete {0}?",
    "Sluk hårdt": "Force off", "Sluk maskinen for at ændre hukommelse, kerner, disk, net og ISO-fil.": "Turn the machine off to change memory, cores, disk, network and ISO file.",
    "Sluk pænt": "Shut down", "Sluk {0}": "Shut down {0}", "Sluk {0} først": "Turn {0} off first", "Sluk {0} hårdt?": "Force {0} off?", "Spansk": "Spanish",
    "Start maskinen med det samme": "Start the machine right away", "Start sammen med Kiosk": "Start with the Kiosk", "Starter maskinen…": "Starting the machine…",
    "Stop overførslen": "Stop the upload", "Svensk": "Swedish", "Tag øjebliksbillede": "Take a snapshot", "Tastatur": "Keyboard", "Tastaturet inde i maskinen": "The keyboard inside the machine",
    "Tekst, der skal skrives i maskinen": "Text to type in the machine", "Teksten bliver tastet ind i maskinen, hvor markøren står.": "The text is typed into the machine where the cursor is.",
    "Tilbage til maskinerne": "Back to the machines", "Trin {0} af {1}": "Step {0} of {1}", "Tysk": "German", "Tænd": "Turn on", "Ubuntu": "Ubuntu",
    "Ubuntu og skærm": "Ubuntu and screen", "Ubuntu og skærmen bruger {0}": "Ubuntu and the screen use {0}", "Ud af {0}: {1}.": "Out of {0}: {1}.",
    "Uden beskrivelse": "No description", "Udgave": "Edition", "Vent til det er færdigt, og gør så klar til virtuelle maskiner.": "Wait until it is done, then get ready for virtual machines.",
    "Vent, til ISO-filen er lagt op.": "Wait until the ISO file is uploaded.", "Venter altid, til reserven ikke er i brug.": "Always waits until the standby is not in use.",
    "Venter på at starte af sig selv.": "Waiting to start by itself.", "Virtuelle maskiner er ikke slået til": "Virtual machines are not turned on",
    "Virtuelle maskiner er klar": "Virtual machines are ready", "Vis adgangskoden": "Show the password", "Vælg en ISO-fil, eller læg en op.": "Pick an ISO file, or upload one.",
    "Vælg en fil, der ender på .iso.": "Pick a file that ends in .iso.", "Windows": "Windows", "Windows 11 kræver TPM-programmet, som ikke er installeret.": "Windows 11 needs the TPM program, which is not installed.",
    "apps {0}": "apps {0}", "fjernet {0}": "removed {0}", "kørende maskiner {0}": "running machines {0}",
    "noVNC kunne ikke hentes fra Kiosk. Installér virtuelle maskiner igen, eller genindlæs siden.": "noVNC could not be fetched from the Kiosk. Install virtual machines again, or reload the page.",
    "reserven holder {0}": "the standby holds {0}", "sidder i en maskine": "in a machine", "taget, mens den kørte": "taken while it ran", "taget, mens den var slukket": "taken while it was off",
    "ubuntu debian windows vm virtuel iso": "ubuntu debian windows vm virtual iso", "{0} % ({1} af {2})": "{0} % ({1} of {2})", "{0} GB på {1}": "{0} GB on {1}",
    "{0} bliver lavet": "{0} is being made", "{0} er bedt om at lukke ned": "{0} is asked to shut down", "{0} er sat tilbage til øjebliksbilledet": "{0} is back at the snapshot",
    "{0} er slukket": "{0} is off", "{0} kan ikke bruges": "{0} cannot be used",
    "{0} skal bruge {1}, men der er kun {2} ledig.": "{0} needs {1}, but only {2} is free.",
    "{0} starter ikke længere af sig selv": "{0} no longer starts by itself", "{0} starter sammen med Kiosk": "{0} starts with the Kiosk",
    "{0}, {1} GB ledig": "{0}, {1} GB free", "Åbn skærmen på {0}": "Open the screen of {0}", "Øjebliksbilleder": "Snapshots", "Øjebliksbilleder af {0}": "Snapshots of {0}",
    "Øjebliksbilledet af {0} er slettet": "The snapshot of {0} is deleted", "Øjebliksbilledet af {0} er taget": "The snapshot of {0} is taken",
    "Sover": "Asleep", "På pause": "Paused", "Kører": "Running", "Slukket": "Off", "Svarer ikke": "Not answering", "Ingen": "None", "Åbn": "Open", "Genstart": "Restart",
    "Genstart {0}?": "Restart {0}?", "Indstillinger": "Settings", "Gem": "Save", "Gemt.": "Saved.", "Navn": "Name", "Hukommelse": "Memory", "Netværk": "Network",
    "Brugernavn": "User name", "Adgangskode (mindst 8 tegn)": "Password (at least 8 characters)", "System": "System", "Disk": "Disk", "Næste": "Next", "Tilbage": "Back",
    "Hent tilbage": "Bring back", "Slet for altid": "Delete for good", "Slet for altid?": "Delete for good?", "Slet": "Delete", "Luk": "Close", "Annullér": "Cancel",
    "Prøv igen": "Try again", "Log for {0}": "Log for {0}", "Maskiner": "Machines", "Apps": "Apps",
    "Venter på tur": "Waiting its turn", "Windows 10 eller Server": "Windows 10 or Server",
    "Se reserven": "See the standby", "Kopiér kommandoen": "Copy the command",
    "Kør kommandoen i en terminal på maskinen, og prøv så igen.": "Run the command in a terminal on the machine, then try again.",
    "Serverdelen opdaterer sig selv…": "The server part is updating itself…", "Det tager under et minut. Siden kommer frem af sig selv.": "It takes less than a minute. The page appears by itself.",
    "Det lykkedes ikke.": "That did not work.",
    "Holder de nye tjenester lukket": "Keeping the new services closed", "Henter pakkelisterne": "Fetching the package lists",
    "Installerer pakkerne": "Installing the packages",
    "Henter Ubuntu Server 26.04": "Downloading Ubuntu Server 26.04", "Henter Debian 13": "Downloading Debian 13",
    "Siden kræver JavaScript.": "This page needs JavaScript.",
    "ISO-filen er lagt op.": "The ISO file is uploaded.",
})

EN.pop("Docker svarer ikke", None)  # the apps page has its own words for it, and this page never says it

SEARCH = [("/vms#ny", "Lav en ny virtuel maskine", "ubuntu debian windows vm virtuel iso")]


def render(ctx):
    return ('<div id="vm"><div id="vmTop" aria-live="polite"><header class="verdict"><div><h1><span>Henter maskinerne…</span></h1></div></header></div>'
            '<div id="vmCards" class="vm-grid"></div><div id="vmNew"></div><div id="vmMem"></div><div id="vmRemoved" class="vm-removed"></div>'
            f'<noscript><p class="msg error">{icon("alert-triangle")}Siden kræver JavaScript.</p></noscript></div>')
