#!/usr/bin/env python3
"""Reserve (/reserve): one sentence about the standby, what it starts and in which order, and the
dialogs that take over and hand back step by step. Everything comes from list.reserve and
list.standby (SERVER.md 3.3-3.6); the root helper decides, the page only shows and asks.
It is used on a phone in the middle of a breakdown, so an old picture is never shown as news."""

from ui_base import verdict

def render(ctx):
    return (f'<div id="rsVerdict">{verdict("", "Henter reservens tilstand…")}</div>'
            '<div id="rsNotes"></div><div id="rsWatch"></div><div id="rsItems"></div><div id="rsFacts"></div>'
            '<div id="rsAi"></div><div id="rsHistory"></div>'
            '<noscript><p>Siden kræver JavaScript.</p></noscript>')

CSS = r"""
/* the verdict says it here, with the button that fixes it */
#kwDanger{display:none}
#rsVerdict .verdict{flex-direction:column;text-align:center;gap:16px;padding:6px 0 4px}
#rsVerdict .verdict>div:first-child{flex:0 1 auto}
#rsVerdict .verdict p{margin-inline:auto;max-width:48ch}
#rsVerdict .verdict .actions{justify-content:center}
#rsVerdict .locked{border:0;padding:0;max-width:44ch}
#rsVerdict.danger .verdict{background:var(--bad-soft);border:1px solid var(--bad);border-radius:18px;padding:20px 16px}
/* who watches the main server: this machine - main server - the witness, in the overview's boxes and wires */
.wit{margin-top:4px}
.wit-line{display:grid;grid-template-columns:180px minmax(60px,1fr) 180px minmax(60px,1fr) 180px;align-items:stretch;position:relative}
.wit-node{--c:var(--line2);display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:3px;padding:14px 8px;background:var(--panel);border:2px solid var(--c);border-radius:18px;min-width:0;overflow-wrap:anywhere}
.wit-node>svg.i{width:26px;height:26px;stroke-width:1.5}
.wit-node b{font-size:15px}
.wit-node small{display:block;font-size:12.5px;color:var(--ink2);line-height:1.35}
.wit .ok{--c:var(--ok)}.wit .warn,.wit .unk{--c:var(--warn)}.wit .bad{--c:var(--bad)}.wit .act{--c:var(--accent)}
.steps .warn .dot{background:var(--warn);border-color:var(--warn);color:var(--panel)}
.wit-node.unk,.wit-node.off{border-style:dashed}
.wit-link{--c:var(--line2);position:relative;min-height:56px}
.wit-wire{position:absolute;left:0;right:0;top:50%;height:3px;margin-top:-1.5px;background:var(--c)}
.wit-link.unk .wit-wire,.wit-link.warn .wit-wire{background:repeating-linear-gradient(90deg,var(--c) 0 9px,transparent 0 15px)}
.wit-link.off .wit-wire{background:repeating-linear-gradient(90deg,var(--c) 0 4px,transparent 0 9px)}
.wit-link.bad .wit-wire{background:linear-gradient(90deg,var(--c) calc(50% - 14px),transparent 0,transparent calc(50% + 14px),var(--c) 0)}
.wit-cut{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);color:var(--c);display:grid}
.wit-cut svg.i{width:22px;height:22px;stroke-width:2.6}
.wit-lbl{position:absolute;left:0;right:0;top:calc(50% + 12px);text-align:center;font-size:12px;color:var(--ink2);line-height:1.3}
.wit-tie{--c:var(--line2);grid-column:1/-1;height:22px;margin:0 90px;border:solid var(--c);border-width:0 3px 3px;border-radius:0 0 3px 3px}
.wit-tie.unk,.wit-tie.warn{border-style:dashed}
.wit-agree{display:flex;justify-content:center;margin-top:-13px;position:relative}
.wit-agree .state{background:var(--bg);padding:0 12px;font-weight:650;font-size:13.5px;text-align:center}
.wit-text{margin:12px 0 0;text-align:center;overflow-wrap:anywhere}
.rs-grid{display:grid;grid-template-columns:30px minmax(120px,1.2fr) minmax(0,1fr) minmax(0,1.3fr) minmax(0,1fr) 40px;gap:4px 14px;align-items:center}
.rs-head{font-size:12.5px;color:var(--ink2);padding:4px 16px 8px}
.rs-row{padding:9px 2px;border-bottom:1px solid var(--line);min-height:56px}
.rs-list{list-style:none;margin:0;padding:0 14px;background:var(--panel);border-radius:var(--r-card)}
.rs-list>li:last-child{border-bottom:0}
.rs-ord{width:24px;height:24px;border-radius:50%;border:1.5px solid var(--line2);display:grid;place-items:center;font-size:12px;font-weight:650}
.rs-cell{min-width:0}
.rs-cell small{display:block;font-size:12.5px;color:var(--ink2);padding-left:18px}
.rs-cell .state{align-items:baseline}
.rs-l{display:none;font-size:12px;color:var(--ink2)}
.rs-problems{grid-column:2/-1;list-style:none;margin:0;padding:0;font-size:13px}
.rs-problems li{display:flex;gap:8px;align-items:baseline;padding:2px 0;overflow-wrap:anywhere}
.rs-note{font-size:13px;color:var(--ink2);padding:12px 2px 0}
.rs-stale .rs-list{opacity:.6}
.rs-why{padding:2px 10px 6px;font-size:12px;color:var(--ink2);max-width:250px;white-space:normal}
.rs-menu .drop{min-width:230px}
.rs-dlg-note{margin-bottom:12px}
.rs-logs{display:flex;gap:8px;flex-wrap:wrap;margin-top:6px}
.rs-warn{list-style:none;margin:10px 0 0;padding:0}
.rs-warn li{display:flex;gap:8px;align-items:baseline;padding:3px 0}
.rs-hist .r{grid-template-columns:minmax(64px,auto) 10px minmax(0,1fr)}
.rs-hist small{display:block;font-size:12.5px;color:var(--ink2);overflow-wrap:anywhere}
.rs-more summary{cursor:pointer;min-height:44px;display:flex;align-items:center;font-weight:600;font-size:13.5px}
@media (max-width:860px){
 .wit{padding:14px 12px}
 .wit-line{display:block;padding-left:22px}
 .wit-node{display:grid;grid-template-columns:28px minmax(0,1fr);justify-items:start;text-align:left;column-gap:12px;row-gap:1px;padding:10px 12px}
 .wit-node>svg.i{grid-row:1/span 4;align-self:center}
 .wit-link{min-height:46px}
 .wit-wire{left:29px;right:auto;top:0;bottom:0;width:3px;height:auto;margin:0}
 .wit-link.unk .wit-wire,.wit-link.warn .wit-wire{background:repeating-linear-gradient(var(--c) 0 8px,transparent 0 13px)}
 .wit-link.off .wit-wire{background:repeating-linear-gradient(var(--c) 0 4px,transparent 0 9px)}
 .wit-link.bad .wit-wire{background:linear-gradient(var(--c) calc(50% - 12px),transparent 0,transparent calc(50% + 12px),var(--c) 0)}
 .wit-cut{left:30.5px}
 .wit-lbl{left:56px;top:50%;transform:translateY(-50%);text-align:left}
 .wit-tie{position:absolute;left:0;top:40px;bottom:40px;width:22px;height:auto;margin:0;border-width:3px 0 3px 3px;border-radius:3px 0 0 3px}
 .wit-agree{margin-top:12px}
 .rs-head{display:none}
 .rs-grid{grid-template-columns:28px minmax(0,1fr) minmax(0,1fr) 44px;align-items:start}
 .rs-ord{grid-column:1;grid-row:1;margin-top:8px}
 .rs-what{grid-column:2/4;grid-row:1;align-self:center}
 .rs-menu{grid-column:4;grid-row:1}
 .rs-copy{grid-column:2;grid-row:2}
 .rs-test{grid-column:3/5;grid-row:2}
 .rs-here{grid-column:2/5;grid-row:3}
 #rsAi .r{grid-template-columns:minmax(0,1fr)}
 #rsAi .r .btn{width:100%}
 .rs-problems{grid-column:2/-1}
 .rs-l{display:block}
}
"""

JS = r"""
var $=function(id){return document.getElementById(id)};
if(!$('rsVerdict'))return;
var list=function(v){return Array.isArray(v)?v:[]};
var say=KW.say;
var good=null,goodAt=0,latest=null,dlg=null,first=true,wasTesting=null,starting={};

/* ---------- what the data says ---------- */
function facts(d){
  var sv=d.server;
  if(sv&&sv.ok){if(good!==sv){good=sv;goodAt=d.at}}
  /* A helper that is away for a moment must not wipe the steps; setup and self-update are real states. */
  var use=sv&&!sv.ok&&!sv.setup&&!sv.updating&&good?good:sv;
  var lost=!!d.error||!!(sv&&sv!==use);
  var res=use&&use.ok&&use.reserve||null;
  var items=list(res&&res.items);
  var main=res&&res.main||{state:'unknown'};
  var run=res&&res.run||null;
  return {sv:use,d:d,lost:lost,res:res,items:items,main:main,run:run,
    busy:!!(run&&run.state==='running'),
    running:items.filter(function(i){return i.running}),
    /* running===null: it could not be read, which is not the same as stopped */
    unread:items.filter(function(i){return i.state==='unknown'}),
    hold:res&&res.hold||null,
    /* a server part older than 10 knows nothing of hold, so the page does not offer it */
    old:!!(use&&use.ok&&use.helper_old),
    danger:!!(res&&res.danger)&&!KW.returning(res),
    /* the reserve was in use when this machine restarted, and nothing of it runs now */
    dropped:!!(res&&res.active&&res.active.restarted)&&items.length>0&&items.every(function(i){return i.running===false}),
    testing:res&&res.testing||null,
    ai:use&&use.ok&&use.standby||null,
    witness:res&&res.witness||null};
}
function blocked(item){return list(item.problems).filter(function(p){return p.level==='block'})[0]||null}
function warnings(item){return list(item.problems).filter(function(p){return p.level==='warn'})}
function step(run,id){return list(run&&run.steps).filter(function(s){return s.id===id})[0]||null}
function itemName(f,id){var i=f.items.filter(function(x){return x.id===id})[0];return i?i.name:id}
/* Why "Overtag" is locked, or '' when it can be pressed. */
function lockTake(f){
  if(f.lost)return t('Der er ikke forbindelse til maskinen lige nu.');
  if(f.busy)return t('Vent, til det, der er i gang, er færdigt.');
  if(f.main.dead_since)return t('Overtag er låst, til hovedserveren er slukket.');
  if(f.main.state==='up')return t('Overtag er låst, så længe hovedserveren svarer.');
  if(f.main.state==='unknown')return t('Overtag er låst, til vi ved, at hovedserveren er nede.');
  var idle=f.items.filter(function(i){return !i.running});
  if(idle.length&&idle.every(blocked))return t('Intet kan startes endnu. Se, hvad der mangler herunder.');
  return '';
}
/* The step list of a finished handback only counts while nothing has been started here since. */
function handedBack(f){
  var run=f.run;
  if(!run||run.what!=='giveback'||run.state!=='ok'||f.running.length||f.unread.length||f.main.state==='up')return false;
  var clear=step(run,'clear');
  if(!clear||clear.state!=='ok')return false;
  if(f.main.since&&f.main.since>run.finished)return false;
  return Date.now()/1000-run.finished<(f.main.state==='unset'?3600:86400);
}

/* The witness only adds a sentence to the verdict; it never locks a button. */
function doubt(f){return f.witness&&f.witness.state!=='ok'?' '+say(f.witness.text):''}
function itemsReady(f){return f.items.length>0&&f.items.every(function(i){return i.ready})}

function judge(f){
  var sv=f.sv,res=f.res,run=f.run,n=f.running.length,all=f.items.length,main=f.main.state;
  var unread=f.unread.map(function(i){return i.name}).join(', ');
  if(!sv)return f.d.error?{code:'error',kind:'unk',title:t('Vi ved ikke, hvordan reserven har det'),text:f.d.error}:{code:'loading',kind:'',title:t('Henter reservens tilstand…')};
  if(sv.updating)return {code:'updating',kind:'unk',title:t('Serverdelen opdaterer sig selv'),text:t('Det tager under et minut. Siden kommer frem af sig selv.')};
  if(!sv.ok&&sv.setup)return sv.reason==='old'?{code:'setup',kind:'warn',title:t('Serverdelen skal opdateres'),text:t('Reserven kan først bruges, når den er opdateret.')}
    :{code:'setup',kind:'off',title:t('Reserven er ikke sat op'),text:t('Maskinen kan stå klar til at tage over, hvis din hovedserver går ned.')};
  if(!sv.ok)return {code:'error',kind:'unk',title:t('Vi ved ikke, hvordan reserven har det'),text:say(sv.error||'Maskinen svarer ikke lige nu.')};
  if(!res||!res.configured)return {code:'none',kind:'off',title:t('Reserven er ikke sat op'),text:t('Maskinen kan stå klar til at tage over, hvis din hovedserver går ned.')};
  var now=list(run&&run.steps).filter(function(s){return s.state==='running'})[0];
  var doing=now?t('Lige nu: {0}.',t(now.name))+' ':'';
  if(f.busy&&run.what==='giveback')return {code:'giveback',kind:'act',title:t('Reserven giver tilbage'),
    text:doing+t('Start ikke noget på hovedserveren, før trinnet "Reserven er helt stoppet" er grønt.')};
  if(KW.returning(res))return {code:'returning',kind:'warn',title:t('Hovedserveren er ved at komme tilbage'),
    text:t('Den henter selv tingene om lidt, så lad reserven køre. Sker det ikke inden for et kvarter, siger siden til.')};
  if(res.danger)return {code:'danger',kind:'bad',title:t('Fare: stop reserven nu'),text:t('Hovedserveren svarer, mens reserven kører. Samme ting må aldrig køre to steder.')};
  if(f.busy)return {code:'takeover',kind:'act',title:t('Reserven overtager'),text:doing+t('Tænd ikke hovedserverens tjenester, mens reserven kører.')};
  if(!n&&unread)return {code:'unread',kind:'unk',title:t('Vi ved ikke, om reserven kører'),
    text:t('Det kan ikke læses lige nu for: {0}.',unread)+(main==='up'?'':' '+t('Start ikke noget på hovedserveren endnu.'))};
  if(f.dropped&&main!=='up'&&!(run&&run.what==='giveback'))return {code:'dropped',kind:'bad',title:t('Reserven stoppede, da maskinen genstartede'),
    text:t('Den kørte for hovedserveren, men starter aldrig igen af sig selv.')+' '+(lockTake(f)?t('Du kan overtage igen, når det er sikkert, at hovedserveren er nede.'):t('Tryk på Overtag for at starte den igen.'))};
  /* With nothing running here and the main server answering, a run that went wrong is only history. */
  var moot=!n&&main==='up'&&!/machine\.json/.test(run&&run.error||'');
  if(!moot&&run&&run.state==='interrupted'&&run.what==='takeover')return {code:'interrupted',kind:'warn',title:t('Overtagelsen blev afbrudt'),text:t('Se, hvad der kører, og prøv igen, eller stop reserven.')};
  if(!moot&&run&&run.state==='interrupted'&&run.what==='giveback')return {code:'stuck',kind:'bad',title:t('Tilbageleveringen blev afbrudt'),text:t('Start ikke noget på hovedserveren endnu. Giv tilbage igen.')};
  if(!moot&&run&&run.state==='failed'&&run.what==='giveback'&&!handedBack(f))return {code:'stuck',kind:'bad',title:n?t('Reserven er ikke helt stoppet'):t('Tilbageleveringen gik ikke igennem'),
    text:say(run.error)+' '+t('Start ikke noget på hovedserveren endnu.')};
  if(f.hold&&!n)return {code:'heldempty',kind:'bad',title:t('Reserven er holdt, men intet kører her'),
    text:t('Hovedserveren må starte sine egne igen. Lige nu kører tingene måske ingen steder.')};
  if(run&&run.state==='failed'&&run.what==='takeover'&&n&&n<all)return {code:'partial',kind:'warn',title:t('Reserven kører kun delvist'),text:say(run.error)};
  if(run&&run.state==='failed'&&run.what==='takeover'&&!n&&main==='down')return {code:'failed',kind:'bad',title:t('Overtagelsen mislykkedes'),text:say(run.error)};
  if(n){
    var text=t('{0} af {1} kører her og må ikke køre to steder på én gang.',n,all);
    if(unread)text+=' '+t('Det kan ikke læses lige nu for: {0}.',unread);
    if(f.hold)return {code:'held',kind:'warn',title:t('Reserven bliver ved med at køre'),
      text:t('Du har valgt at beholde den, også når hovedserveren kommer igen. Hovedserveren starter ikke sine egne imens.')+' '+text};
    var trouble=f.running.map(function(i){return warnings(i).map(function(p){return say(p.text)}).join(' ')}).filter(Boolean).join(' ');
    if(trouble)return {code:'running',kind:'warn',title:t('Reserven kører, men ikke alt virker'),text:trouble+' '+text};
    if(main==='unknown')text+=' '+t('Vi ved ikke, om hovedserveren kører.');
    return {code:'running',kind:n<all||main==='unknown'?'warn':'act',title:n<all?t('Reserven kører delvist'):t('Reserven kører'),text:text+doubt(f)};
  }
  if(handedBack(f))return {code:'handedback',kind:'warn',title:t('Reserven er stoppet. Start hovedserveren nu'),text:t('Intet fra reserven kører her mere. Hovedserveren har ikke meldt sig endnu.')};
  if(main==='down')return {code:'down',kind:'bad',title:t('Hovedserveren er nede'),
    text:(f.main.since?t('Den har ikke svaret siden {0}.',KW.clock(f.main.since))+' ':'')+(itemsReady(f)?t('Reserven er klar, men gør intet, før du trykker.'):t('Der mangler noget, se herunder. Reserven gør intet, før du trykker.'))+doubt(f)};
  if(f.main.dead_since)return {code:'sick',kind:'bad',title:t('Hovedserveren svarer, men dens tjenester er døde'),
    text:t('Ingen af dem har svaret siden {0}. Sluk {1} på knappen, så låses Overtag op.',KW.clock(f.main.dead_since),f.main.name||t('hovedserveren'))};
  if(main==='unknown'&&f.main.alive===false)return {code:'unknown',kind:'unk',title:t('Hovedserveren svarer ikke lige nu'),
    text:t('Det kan være netværket eller en genstart. Overtag låses op, når det er sikkert, at den er nede.')+(itemsReady(f)?'':' '+t('Reserven har også mangler.'))};
  if(main==='unknown')return {code:'unknown',kind:'unk',title:t('Vi ved ikke, om hovedserveren kører'),
    text:(f.main.checked?t('Sidste melding om den kom {0}.',KW.clock(f.main.checked)):t('Der er ingen melding om den.'))+' '+t('Den kan godt køre, så overtagelse er spærret.')+(itemsReady(f)?'':' '+t('Reserven har også mangler.'))};
  if(itemsReady(f)&&res.ready===false&&f.witness)return {code:'witness',kind:'warn',title:t('Reserven kræver opmærksomhed'),
    text:say(f.witness.text)+' '+t('Tingene her er klar til at tage over.')};
  if(res.ready===true)return {code:'ready',kind:'ok',title:t('Reserven er klar'),
    text:main==='up'?t('Hovedserveren svarer. Går den ned, kan denne maskine tage over.'):t('Intet holder øje med hovedserveren. Se selv efter, før du overtager.')};
  return {code:'notready',kind:'warn',title:t('Reserven er ikke klar'),
    text:main==='up'?t('Hovedserveren svarer, så intet er galt lige nu. Ret det, der mangler, før du får brug for reserven.'):t('Intet holder øje med hovedserveren. Ret det, der mangler herunder.')};
}

/* ---------- the verdict and its buttons ---------- */
function button(label,cls,ico,fn,props){
  var p={type:'button',class:'btn '+(cls||''),onclick:fn};
  Object.keys(props||{}).forEach(function(k){p[k]=props[k]});
  return el('button',p,ico?KW.icon(ico):null,el('span',null,label));
}
function lockNote(text){return el('div',{class:'locked'},KW.icon('lock'),el('span',null,text))}
function actions(f,v){
  if(f.lost)return f.res?[lockNote(t('Knapperne er låst, til forbindelsen er tilbage.'))]:[button(t('Prøv igen'),'big','refresh',function(){KW.store.refresh()})];
  var take=function(label){var why=lockTake(f);return why?lockNote(why):button(label,'primary big','shield-check',function(){ask('takeover')})};
  var back=function(label,cls){return button(label,cls||'big','arrow-back-up',function(){ask('giveback')})};
  var keep=function(){return f.old?null:f.hold?letGo():button(t('Behold reserven…'),'big','lock',function(){holdOn(f)})};
  var letGo=function(){return f.old?null:button(t('Slip reserven…'),'big',null,holdOff)};
  var follow=function(label,cls){return button(label,cls||'big',null,function(){openRun(f.run.what)})};
  switch(v.code){
    case 'error':return [button(t('Prøv igen'),'big','refresh',function(){KW.store.refresh()})];
    case 'setup':return [button(t('Tjek igen'),'big','refresh',function(){KW.store.refresh()})];
    case 'danger':return [back(t('Stop reserven…'),'primary danger big'),f.busy?follow(t('Se trinene')):null,keep()];
    case 'returning':return [f.busy?follow(t('Se trinene')):null,back(t('Giv tilbage…')),keep()];
    case 'takeover':return [follow(t('Følg med'),'primary big'),back(t('Stop reserven…'))];
    case 'giveback':return [follow(t('Følg med'),'primary big')];
    case 'interrupted':case 'partial':return [take(t('Prøv igen…')),back(t('Stop reserven…')),follow(t('Se trinene')),f.running.length?keep():null];
    case 'failed':return [take(t('Prøv igen…')),follow(t('Se trinene')),back(t('Stop reserven…'))];
    case 'stuck':return [back(t('Giv tilbage igen…'),'primary big'),follow(t('Se trinene'))];
    case 'running':case 'held':return [back(t('Giv tilbage…'),'primary big'),f.running.length<f.items.length&&!lockTake(f)?take(t('Overtag resten…')):null,keep()];
    case 'unread':return [button(t('Prøv igen'),'big','refresh',function(){KW.store.refresh()}),back(t('Stop reserven…'))];
    case 'heldempty':return [take(t('Overtag…')),letGo()];
    case 'handedback':return [follow(t('Se trinene'))];
    case 'down':case 'dropped':return [take(t('Overtag…')),f.hold?letGo():null];
    case 'unknown':case 'sick':case 'ready':case 'notready':case 'witness':return [take(t('Overtag…'))];
    default:return [];
  }
}
function verdictBox(f){
  var v=judge(f);
  if(f.lost&&f.res)v={code:v.code,kind:'unk',title:t('Vi har mistet forbindelsen'),
    text:t('{0} var det seneste, vi så: {1}. Det, der er sat i gang, kører videre på maskinen. Siden prøver selv igen.',KW.clock(goodAt/1000),v.title)};
  var box=$('rsVerdict'),acts=actions(f,v).filter(Boolean);
  box.classList.toggle('danger',v.code==='danger'&&!f.lost);
  KW.verdict(box,{kind:v.kind,title:v.title,text:v.text,actions:acts,key:[v.kind,v.title,v.text,v.code,acts.map(function(a){return a.textContent})]});
}

/* ---------- banners, setup help ---------- */
function banner(kind,title,text,action){
  return el('div',{class:'banner '+kind},KW.shape(kind==='info'?'act':kind),el('div',null,el('b',null,title),text?el('div',{class:'small'},text):null),action);
}
function command(cmd){
  return el('div',{class:'cmd'},el('code',null,cmd),button(t('Kopiér'),'',  'copy',function(){KW.copy(cmd)}));
}
function notes(f){
  var sv=f.sv,v=judge(f),run=f.run;
  var key=[v.code,f.lost,f.old,!!f.hold,!!f.ai,sv&&sv.setup,sv&&sv.reason,run&&[run.what,run.state,run.started,run.error]];
  KW.region($('rsNotes'),key,function(){
    var out=[];
    if(f.old)out.push(el('div',{class:'banner info'},KW.shape('off'),el('div',null,el('b',null,t('Serverdelen venter på en opdatering')),
      el('div',{class:'small'},el('a',{href:'/updates'},t('Opdater den under Opdateringer'))))));
    if(v.code==='setup')out.push(el('div',{class:'empty'},el('h2',null,t('Sådan slår du det til')),
      el('p',null,t('Kør denne kommando én gang i en terminal på maskinen. Den spørger om maskinens adgangskode. Skærmen kører videre imens.')),command(sv.setup)));
    if(v.code==='none'&&!f.ai)out.push(el('div',{class:'empty'},el('h2',null,t('Sådan sætter du den op')),
      el('p',null,t('Læg de apps ind, der skal kunne tage over, under Apps, og vælg "Kun som reserve". Tjenester og kontrol af kopierne skrives i /etc/kiosk-warden/machine.json.')),
      el('a',{class:'btn primary',href:'/apps'},t('Gå til Apps'))));
    if(f.hold&&['held','heldempty'].indexOf(v.code)<0&&(f.running.length||f.unread.length||f.busy)&&!f.lost)out.push(banner('warn',t('Reserven er holdt'),t('Hovedserveren starter ikke sine egne, før du slipper eller giver tilbage.'),
      f.old?null:button(t('Slip reserven…'),'',null,holdOff)));
    if(v.code==='running')out.push(banner('bad',t('Start ikke noget på hovedserveren endnu'),
      t('Kommer den tilbage, skal reserven stoppes her først. "Giv tilbage" gør det i den rigtige rækkefølge. Ændringer lavet på reserven følger ikke med tilbage.')));
    if(run&&(run.state==='failed'||run.state==='interrupted')&&(v.code==='ready'||v.code==='notready'||v.code==='unknown'||v.code==='witness'))out.push(banner('warn',
      run.what==='takeover'?t('Seneste overtagelse gik ikke igennem'):t('Seneste tilbagelevering gik ikke igennem'),say(run.error),
      button(t('Se trinene'),'',null,function(){openRun(run.what)})));
    return out;
  });
}

/* ---------- who watches the main server (only with a witness) ---------- */
function node(kind,ico,name,state,lines){
  return el('div',{class:'wit-node '+kind},KW.icon(ico),el('b',null,name),KW.state(kind,state),lines.map(function(x){return x?el('small',null,x):null}));
}
function wire(kind,label){
  return el('div',{class:'wit-link '+kind},el('div',{class:'wit-wire'}),kind==='bad'?el('span',{class:'wit-cut'},KW.icon('x')):null,
    el('div',{class:'wit-lbl'},label));
}
var REACH={up:['ok','Får svar'],down:['bad','Intet svar'],unset:['off','Tjekker ikke']};
function watchBox(f){
  var w=f.witness,m=f.main,lost=f.lost;
  /* The verdict above may already say the witness's sentence; once is enough. */
  var told=!!w&&String(judge(f).text||'').indexOf(say(w.text))>=0;
  var key=[w,m,lost,told,itemsReady(f),f.running.length,f.items.length,Math.floor(Date.now()/10000)];
  KW.region($('rsWatch'),w?key:'none',function(){
    if(!w)return null;
    var checked=function(at){return at?t('Tjekkede {0}',KW.ago(at)):''};
    var reach=function(state){var r=!lost&&REACH[state]||['unk','Ved ikke'];return wire(r[0],t(r[1]))};
    var me=f.unread.length&&!f.running.length?['unk',t('Ukendt')]:f.running.length?['act',t('Reserven kører')]:!f.items.length?['off',t('Ingen reserve')]:itemsReady(f)?['ok',t('Står klar')]:['warn',t('Mangler noget')];
    var main=w.state==='disagree'?['warn',t('De er uenige')]:m.state==='up'?['ok',t('Svarer')]:m.state==='down'?['bad',t('Nede')]:m.state==='unset'?['off',t('Overvåges ikke')]:['unk',t('Ukendt')];
    var seen={ok:['ok',t('Enig')],disagree:['warn',t('Uenig')],unsure:['unk',t('I tvivl')],silent:['bad',t('Svarer ikke')],config:['warn',t('Sat forkert op')]}[w.state]||['unk',t('Ukendt')];
    var tie={ok:['ok',t('De to er enige')],disagree:['warn',t('De to er uenige')],unsure:['unk',t('Kan ikke sammenlignes')],
      silent:['bad',t('Intet svar fra dommeren')],config:['warn',t('Dommeren er sat forkert op')]}[w.state]||['unk',t('Ukendt')];
    if(lost)me=main=seen=tie=['unk',t('Ukendt lige nu.')];
    return KW.section(t('Vagten om hovedserveren'),{note:t('Dommeren er kun til oplysning. Reserven tager aldrig over af sig selv.')},
      el('div',{class:'wit'},
        el('div',{class:'wit-line'},
          node(me[0],'cpu',t('Denne maskine'),me[1],[m.state==='unset'?'':checked(m.checked)]),
          reach(m.state),
          node(main[0],'server',m.name||t('Hovedserveren'),main[1],[]),
          reach(w.state==='silent'||w.state==='config'?'unknown':w.main),
          node(seen[0],'eye',w.name,seen[1],[t('Dommer'),checked(w.checked)]),
          el('div',{class:'wit-tie '+tie[0],'aria-hidden':'true'})),
        el('div',{class:'wit-agree'},KW.state(tie[0],tie[1])),
        told?null:el('p',{class:'wit-text'},say(w.text))));
  });
}

/* ---------- what the reserve starts, in order ---------- */
function cap(s){return s.charAt(0).toUpperCase()+s.slice(1)}
function age(at){
  var s=Math.max(0,Date.now()/1000-at);
  if(s<5400)return t('{0} min. gammel',Math.round(s/60));
  if(s<172800)return t('{0} timer gammel',Math.round(s/3600));
  return t('{0} dage gammel',Math.round(s/86400));
}
function cell(cls,label,kind,text,sub){
  return el('div',{class:'rs-cell '+cls},el('span',{class:'rs-l'},label),KW.state(kind,text),sub?el('small',null,sub):null);
}
function copyCell(item){
  var label=t('Kopi af data'),copy=item.copy,codes=list(item.problems).map(function(p){return p.code});
  if(codes.indexOf('copy_unreadable')>=0)return cell('rs-copy',label,'unk',t('Kan ikke læses'));
  if(!copy)return cell('rs-copy',label,'off',t('Følges ikke'));
  if(!copy.ok_at)return cell('rs-copy',label,'bad',t('Ingen brugbar kopi'),say(copy.text));
  var warn=codes.indexOf('copy_old')>=0||codes.indexOf('copy_failed')>=0;
  return cell('rs-copy',label,warn?'warn':'ok',age(copy.ok_at),copy.state==='failed'?t('Seneste hentning fejlede'):copy.state==='skipped'?t('Seneste hentning blev sprunget over'):'');
}
function testCell(f,item){
  var label=t('Sidst prøvet'),test=item.test;
  if(f.testing===item.id)return cell('rs-test',label,'act',t('Prøves nu…'));
  if(!test)return cell('rs-test',label,'off',t('Aldrig'));
  if(test.expired)return cell('rs-test',label,'warn',t('Skal prøves igen'),t('Programmet er ændret siden {0}',KW.clock(test.at)));
  if(!test.ok)return cell('rs-test',label,'bad',t('Fejlede'),cap(KW.ago(test.at)));
  var old=Date.now()/1000-test.at>180*86400;
  return cell('rs-test',label,old?'warn':'ok',cap(KW.ago(test.at)),test.source==='takeover'?t('ved en start her'):'');
}
function hereCell(f,item){
  var label=t('På denne maskine'),s=f.busy&&step(f.run,item.id);
  if(s&&s.state==='running')return cell('rs-here',label,'act',f.run.what==='takeover'?t('Starter…'):t('Stopper…'));
  if(starting[item.id])return cell('rs-here',label,'act',t('Starter…'));
  if(item.state==='deactivating')return cell('rs-here',label,'act',t('Stopper…'));
  if(item.running)return cell('rs-here',label,f.danger?'bad':'act',t('Kører her'));
  if(item.state==='unknown')return cell('rs-here',label,'unk',t('Ukendt'));
  if(item.state==='missing')return cell('rs-here',label,'bad',t('Findes ikke her'));
  if(item.state==='failed'||item.state==='dead')return cell('rs-here',label,'bad',t('Stoppet med fejl'));
  return cell('rs-here',label,'off',t('Venter'));
}
function openLog(item){KW.log(item.kind==='app'?'docker':'service',item.id,t('Log for {0}',item.name))}
/* Why this one thing cannot be started alone, or ''. */
function lockOne(f,item){
  if(blocked(item))return say(blocked(item).text);
  if(f.lost)return t('Der er ikke forbindelse til maskinen lige nu.');
  if(f.busy)return t('Vent, til det, der er i gang, er færdigt.');
  if(f.main.state==='up')return t('Låst, så længe hovedserveren svarer.');
  if(f.main.state==='unknown')return t('Låst, til vi ved, at hovedserveren er nede.');
  if(f.testing===item.id)return t('Den prøves lige nu.');
  return '';
}
function lockTest(f,item){
  if(f.lost)return t('Der er ikke forbindelse til maskinen lige nu.');
  if(item.running)return t('Den kører. Den kan først prøves, når den er stoppet.');
  if(f.busy)return t('Vent, til det, der er i gang, er færdigt.');
  if(f.testing)return t('Der er allerede en prøve i gang.');
  return '';
}
function rowMenu(f,item){
  var drop=el('div',{class:'drop',role:'menu'});
  var add=function(label,ico,fn,why){
    drop.appendChild(button(label,'',ico,fn,{role:'menuitem',disabled:!!why}));
    if(why)drop.appendChild(el('div',{class:'rs-why'},why));
  };
  if(!item.running)add(t('Start kun denne'),'player-play',function(){startOne(f,item)},lockOne(f,item));
  if(item.can_test)add(t('Prøv'),'flask',function(){testOne(item)},lockTest(f,item));
  add(t('Se log'),'file-text',function(){openLog(item)},f.lost?t('Der er ikke forbindelse til maskinen lige nu.'):'');
  return el('span',{class:'menu end rs-menu'},el('button',{type:'button',class:'iconbtn','data-menu-toggle':true,'aria-expanded':'false','aria-label':t('Handlinger for {0}',item.name)},KW.icon('dots')),drop);
}
function itemsBox(f){
  var box=$('rsItems');
  box.classList.toggle('rs-stale',f.lost);
  if(box.querySelector('.menu[data-open]'))return;
  var key=[f.items,f.run&&[f.run.state,f.run.steps],f.testing,f.lost,f.main.state,starting,Math.floor(Date.now()/60000),f.danger];
  KW.region(box,f.items.length?key:'none',function(){
    if(!f.items.length)return null;
    var rows=f.items.map(function(item,i){
      var problems=list(item.problems).filter(function(p){return p.level!=='note'});
      return el('li',{class:'rs-grid rs-row','data-id':item.id},
        el('span',{class:'rs-ord',title:t('Starter som nummer {0}',i+1)},String(i+1)),
        el('div',{class:'who rs-what'},el('div',null,el('b',null,item.name),el('small',null,item.kind==='app'?t('App'):t('Tjeneste på maskinen')))),
        copyCell(item),testCell(f,item),hereCell(f,item),rowMenu(f,item),
        problems.length?el('ul',{class:'rs-problems'},problems.map(function(p){return el('li',null,KW.shape(p.level==='block'?'bad':'warn'),el('span',null,say(p.text)))})):null);
    });
    return KW.section(t('Det tager reserven over'),null,
      el('div',{class:'rs-grid rs-head','aria-hidden':'true'},el('span',null,t('Nr.')),el('span',null,t('Ting')),el('span',null,t('Kopi af data')),el('span',null,t('Sidst prøvet')),el('span',null,t('På denne maskine'))),
      el('ol',{class:'rs-list'},rows),
      el('p',{class:'rs-note'},t('Startes oppefra og ned og stoppes i omvendt rækkefølge. Ændringer lavet på reserven følger ikke med tilbage.')));
  });
}

/* ---------- the two things everything rests on ---------- */
function factsBox(f){
  var box=$('rsFacts');
  if(!f.items.length){KW.region(box,'none',function(){return null});return}
  var m=f.main,free=f.items.map(function(i){return i.free_gb}).filter(function(x){return typeof x==='number'});
  var low=f.items.some(function(i){return list(i.problems).some(function(p){return p.code==='space'})});
  var kind=f.lost?'unk':m.dead_since?'bad':m.state==='up'?'ok':m.state==='down'?'bad':'unk';
  var text=m.dead_since?t('Svarer, men ingen af dens tjenester gør.'):m.state==='unknown'&&m.alive===false?t('Svarer ikke lige nu, men det er ikke sikkert, at den er nede.')
    :m.state==='up'?(m.checked?t('Svarer. Sidst hørt {0}.',KW.clock(m.checked)):t('Svarer.'))
    :m.state==='down'?(m.since?t('Svarer ikke. Sidste svar før {0}.',KW.clock(m.since)):t('Svarer ikke.'))
    :m.state==='unset'?t('Intet holder øje med den. Se selv efter, før du overtager.')
    :(m.checked?t('Ukendt. Sidste melding {0} er for gammel.',KW.clock(m.checked)):t('Ukendt. Der er ingen melding.'));
  KW.region(box,[kind,text,free.length?Math.min.apply(null,free):null,low,f.lost],function(){
    var row=function(shape,name,value){return el('li',{class:'r r-set'},el('span',{class:'state'},KW.shape(shape),el('b',null,name)),el('span',{class:'muted'},value),el('span'))};
    return KW.section(t('Forudsætninger'),null,el('ul',{class:'rows'},
      row(kind,t('Hovedserveren'),f.lost?t('Ukendt lige nu.'):text),
      free.length?row(low?'warn':f.lost?'unk':'ok',t('Plads'),t('{0} GB fri',KW.num(Math.min.apply(null,free),0))):null));
  });
}

/* ---------- the AI standby: its own thing, it takes over by itself ---------- */
function aiBox(f){
  var sb=f.ai,box=$('rsAi');
  KW.region(box,[sb,f.lost,f.main.state,f.sv&&f.sv.main_down],function(){
    if(!sb)return null;
    var active=/^(active|aktiv|overtaget|takeover|primary)$/i.test(String(sb.mode||''));
    var why=sb.ready===false?say(sb.error||''):typeof sb.ready==='string'?say(sb.ready):'';
    var ready=sb.ready===true||sb.ready==='';
    var state=!sb.ok?['unk',t('AI-reserven svarer ikke')]:active?['act',t('AI-reserven har overtaget')]:ready?['ok',t('AI-reserven er klar')]:why||sb.ready===false?['warn',t('AI-reserven er ikke klar')]:['unk',t('Ukendt, om den er klar')];
    if(f.lost)state=['unk',t('Ukendt lige nu.')];
    var down=f.sv.main_down===true||f.main.state==='down',unset=f.main.state==='unset';
    var lock=f.lost?t('Der er ikke forbindelse til maskinen lige nu.'):!sb.ok?t('AI-reserven svarer ikke, så der kan ikke trykkes.'):!active&&!down&&!unset?t('Låst, til vi ved, at hovedserveren er nede.'):'';
    var action=button(active?t('Giv AI-reserven tilbage'):t('Overtag AI-reserven'),'',active?'arrow-back-up':'shield-check',function(){aiAct(active,!down)},{disabled:!!lock});
    var lines=[why,sb.step?say(sb.step):'',sb.pending?t('Venter på: {0}',say(sb.pending)):'',sb.error&&sb.error!==why?say(sb.error):'',sb.last_ok?t('Sidste kontakt med hovedserveren: {0}',KW.clock(sb.last_ok)):''].filter(Boolean);
    return KW.section(t('AI-reserven'),{note:t('Overtager selv. Den er ikke en del af listen ovenfor.')},
      el('ul',{class:'rows'},el('li',{class:'r'},el('div',{class:'who'},KW.shape(state[0]),el('div',null,el('b',null,state[1]),lines.map(function(x){return el('small',null,x)}))),action)),
      lock?el('p',{class:'rs-note'},lock):null);
  });
}
function aiAct(back,unseen){
  KW.confirm(back?{title:t('Giv AI-reserven tilbage?'),text:t('AI-reserven får besked om at stoppe og lade hovedserveren køre videre. Ændringer lavet på reserven følger ikke med tilbage.'),button:t('Giv tilbage nu')}
    :{title:t('Overtag AI-reserven?'),text:t('AI-reserven begynder at køre i stedet for hovedserveren.'),button:t('Overtag nu'),check:unseen?t('Jeg har selv set, at hovedserveren er slukket'):t('Ja, hovedserveren er nede')}).then(function(ok){
    if(ok)send({do:'standby',verb:back?'tilbage':'overtag'},t('AI-reserven har fået besked.'));
  });
}
function send(body,okText){
  return KW.post('/api/server/action',body).then(function(r){
    if(!r||!r.ok)throw new Error(say(r&&r.error||'Det lykkedes ikke.'));
    var failed=list(r.failed)[0];
    if(failed)throw new Error(say(failed.error||'Det lykkedes ikke.'));
    if(okText)KW.toast(okText);
    KW.store.refresh();
    return true;
  }).catch(function(e){KW.toast(e.message,'bad');KW.store.refresh();return false});
}

/* ---------- one thing alone, and trying it ---------- */
function startOne(f,item){
  var missing=warnings(item).map(function(p){return say(p.text)}).join(' ');
  var text=t('Kun denne startes, resten bliver, som den er. Tænd ikke den samme på hovedserveren, mens den kører her.')+(missing?' '+t('Det mangler: {0}',missing):'');
  var check=f.main.state==='unset'?t('Jeg har selv set, at hovedserveren er slukket'):missing?t('Start alligevel'):null;
  KW.confirm({title:t('Start kun {0}?',item.name),text:text,button:t('Start'),check:check}).then(function(ok){
    if(!ok)return;
    starting[item.id]=true;paint();
    send({do:item.kind==='app'?'app':'service',verb:'start',name:item.id},t('{0} er sat i gang.',item.name)).then(function(){delete starting[item.id];paint()});
  });
}
function testOne(item){
  KW.confirm({title:t('Prøv {0}?',item.name),text:t('Den startes på prøve og stoppes igen. Hovedserveren røres ikke. Det kan tage op til 30 minutter, og du kan godt forlade siden.'),button:t('Prøv')}).then(function(ok){
    if(ok)send({do:'reserve',verb:'test',name:item.id},t('Prøven er sat i gang.'));
  });
}
function testDone(f){
  if(f.lost||!f.res)return;
  if(wasTesting&&f.testing!==wasTesting){
    var item=f.items.filter(function(i){return i.id===wasTesting})[0];
    if(item&&item.test&&item.test.source==='test')KW.toast(item.test.ok?t('Prøven af {0} lykkedes.',item.name):t('Prøven af {0} mislykkedes.',item.name),item.test.ok?'':'bad');
  }
  wasTesting=f.testing;
}

/* ---------- take over and hand back ---------- */
var TITLE={takeover:'Overtag fra hovedserveren',giveback:'Giv tilbage til hovedserveren'};
var SUB={takeover:'Denne maskine starter tingene i fast rækkefølge',giveback:'Reserven stoppes her, før hovedserveren starter noget'};
var STATE={ok:'done',running:'busy',failed:'fail',warn:'warn',waiting:''};

/* Keeping the reserve while the main server is back but sick. The main server asks here before it starts its own. */
function holdOn(f){
  KW.confirm({title:t('Behold reserven?'),text:t('Reserven bliver ved med at køre her, også når hovedserveren kommer igen, og hovedserveren starter ikke sine egne. Brug det, når hovedserveren er syg.'),
    button:t('Behold reserven'),check:f.main.state==='down'?null:t('Hovedserverens egne tjenester er stoppet')}).then(function(ok){
    if(ok)send({do:'reserve',verb:'hold'},t('Reserven bliver ved med at køre.'));
  });
}
function holdOff(){
  KW.confirm({title:t('Slip reserven?'),text:t('Når hovedserveren er i gang igen, stopper den reserven her og starter sine egne.'),button:t('Slip reserven')}).then(function(ok){
    if(ok)send({do:'reserve',verb:'unhold'},t('Reserven er sluppet.'));
  });
}
function openDialog(what){
  if(dlg)dlg.d.close();
  var me={what:what};
  me.d=KW.dialog({title:t(TITLE[what]),sub:t(SUB[what]),foot:[],onclose:function(){if(dlg===me)dlg=null}});
  dlg=me;
  return me;
}
function preview(what,items){
  var rows=items.map(function(i){return {title:what==='takeover'?t('Start {0}',i.name):t('Stop {0}',i.name),text:what==='takeover'&&blocked(i)?t('Kan ikke startes: {0}',say(blocked(i).text)):''}});
  if(what==='takeover')rows.unshift({title:t('Se efter, at hovedserveren er nede')});
  else rows.reverse().push({title:t('Reserven er helt stoppet'),text:t('Først derefter må hovedserveren starte sine')},{title:t('Hovedserveren svarer')});
  return KW.steps(rows);
}
/* The question before anything happens. */
function ask(what){
  var f=latest,me=openDialog(what),unset=f.main.state==='unset',boxes=[];
  var missing=what==='takeover'?f.items.filter(function(i){return !i.running&&!blocked(i)&&warnings(i).length}):[];
  var body=[what==='takeover'?banner('warn',t('Tænd ikke hovedserverens tjenester, mens reserven kører'),t('Samme ting må ikke køre to steder.'))
    :banner('warn',t('Start ikke noget på hovedserveren endnu'),t('Vent, til trinnet "Reserven er helt stoppet" er grønt.')),
    banner('warn',t('Ændringer lavet på reserven følger ikke med tilbage'),what==='takeover'?t('Nye enheder, ændrede automatikker og andet, du laver, mens reserven kører, går tabt, når du giver tilbage.')
      :t('Nye enheder, ændrede automatikker og andet, du har lavet på reserven, skal laves igen på hovedserveren.')),
    preview(what,f.items)];
  if(what==='takeover'&&f.witness&&f.witness.state==='disagree')body.unshift(banner('warn',t('Dommeren er uenig'),say(f.witness.text)));
  var check=function(label){
    var input=el('input',{type:'checkbox'});
    boxes.push(input);input.addEventListener('change',ready);
    body.push(el('label',{class:'choice',style:'margin-top:10px'},input,el('span',null,label)));
  };
  if(missing.length){
    body.push(el('h3',{style:'margin-top:12px'},t('Det mangler')),el('ul',{class:'rs-warn'},missing.map(function(i){
      return el('li',null,KW.shape('warn'),el('span',null,i.name+': '+warnings(i).map(function(p){return say(p.text)}).join(' ')))})));
    check(t('Start alligevel. En gammel kopi er bedre end ingen.'));
  }
  if(what==='takeover'&&unset)check(t('Jeg har selv set, at hovedserveren er slukket'));
  var go=button(what==='takeover'?t('Overtag nu'):t('Giv tilbage nu'),'primary',null,function(){start(me,what)});
  var why=el('span',{class:'left small muted',role:'status'});
  var error=el('div',{class:'msg error',role:'alert',hidden:true});
  function ready(){
    var f=latest,lock=what==='takeover'?lockTake(f):f.lost?t('Der er ikke forbindelse til maskinen lige nu.'):'';
    why.textContent=lock;
    go.disabled=!!lock||me.sending===true||!boxes.every(function(b){return b.checked});
  }
  body.unshift(error);
  me.ask={ready:ready,error:function(text){error.replaceChildren(KW.icon('alert-triangle'),el('div',null,text));error.hidden=false;me.d.body.scrollTop=0}};
  me.d.set('body',body);
  me.d.set('foot',[why,button(t('Annullér'),'',null,function(){me.d.close()}),go]);
  ready();
}
function runKey(run){return run?run.what+':'+run.started+':'+run.state:''}
function start(me,what){
  var f=latest,before=runKey(f.run);
  me.sending=true;me.ask.ready();
  KW.post('/api/server/action',{do:'reserve',verb:what}).then(function(r){
    me.sending=false;
    if(!r||!r.ok){me.ask.error(say(r&&r.error||'Det lykkedes ikke.'));me.ask.ready();KW.store.refresh();return}
    watch(me,before,false);
  },function(){
    /* The request may or may not have arrived: only the machine knows. */
    me.sending=false;watch(me,before,true);
  });
}
function watch(me,before,unsure){
  me.ask=null;me.before=before;me.pending=true;me.unsure=unsure;me.sent=Date.now();
  KW.store.refresh();
  paint();
}
function openRun(what){var me=openDialog(what);me.ask=null;me.pending=false;paintRun(latest)}

function retry(f){
  return button(t('Prøv igen…'),'primary',null,function(){ask('takeover')},{disabled:!!lockTake(f)});
}
function paintRun(f){
  var me=dlg;
  if(!me||me.ask)return;
  /* Somebody else started the other direction: show that one instead. */
  if(!me.pending&&f.run&&f.run.what!==me.what){openRun(f.run.what);return}
  var run=f.run&&f.run.what===me.what?f.run:null;
  if(me.pending){
    if(run&&runKey(run)!==me.before)me.pending=false;
    else if(!f.lost&&f.d.at>me.sent+10000){
      KW.region(me.d.body,'none-'+me.sent,function(){return banner('warn',t('Det blev ikke sat i gang'),t('Maskinen har ikke noget i gang. Luk vinduet, og prøv igen.'))});
      KW.region(me.d.foot,'none',function(){return button(t('Prøv igen…'),'primary',null,function(){ask(me.what)})});
      return;
    }
  }
  if(!me.pending&&!run){
    KW.region(me.d.body,'gone',function(){return el('p',null,t('Der er ingen trin at vise.'))});
    KW.region(me.d.foot,'gone',function(){return button(t('Luk'),'',null,function(){me.d.close()})});
    return;
  }
  if(me.pending){
    KW.region(me.d.body,['pending',f.lost,me.unsure],function(){
      return [me.unsure||f.lost?banner('warn',t('Ingen forbindelse lige nu'),t('Vi ved ikke endnu, om det blev sat i gang. Vent, til forbindelsen er tilbage. Så viser vinduet trinene.'))
        :banner('info',t('Sætter i gang…'),''),preview(me.what,f.items)];
    });
    KW.region(me.d.foot,'pending',function(){return button(t('Luk'),'',null,function(){me.d.close()})});
    return;
  }
  var live=run.state==='running',take=run.what==='takeover',clear=step(run,'clear'),mainStep=step(run,'main');
  var stopped=run.state==='interrupted';
  var head;
  if(f.lost)head=['warn',t('Ingen forbindelse lige nu'),t('Det kører videre på maskinen. Vinduet opdaterer selv, når forbindelsen er tilbage. Det viste er fra {0}.',KW.clock(goodAt/1000))];
  else if(f.danger&&!(live&&!take))head=['bad',t('Stop reserven nu'),t('Hovedserveren svarer, mens reserven kører.')];
  else if(live)head=take?['info',t('Det kører på maskinen'),t('Du kan lukke vinduet og åbne det igen. Tænd ikke hovedserverens tjenester, mens reserven kører.')]
    :['warn',t('Start ikke noget på hovedserveren endnu'),t('Vent, til trinnet "Reserven er helt stoppet" er grønt. Du kan lukke vinduet og åbne det igen.')];
  else if(take&&run.state==='ok'&&f.unread.length)head=['warn',t('Vi ved ikke, om reserven kører'),t('Tænd ikke hovedserverens tjenester, før du har givet tilbage.')];
  else if(take&&run.state==='ok'&&f.running.length&&list(run.steps).some(function(s){return s.state==='warn'}))head=['warn',t('Reserven har taget over, men ikke alt virker'),t('Se det gule trin. Tænd ikke hovedserverens tjenester, før du har givet tilbage.')];
  else if(take&&run.state==='ok')head=f.running.length?['ok',t('Reserven har taget over'),t('Tænd ikke hovedserverens tjenester, før du har givet tilbage.')]
    :['info',t('Overtagelsen lykkedes {0}',KW.clock(run.finished)),t('Intet fra den kører her længere.')];
  else if(take)head=['bad',stopped?t('Overtagelsen blev afbrudt'):say(run.error),/Hovedserveren svarer igen|Det er ikke længere sikkert/.test(run.error||'')
    ?t('Gør sådan: tryk "Stop reserven".'):t('Gør sådan: se loggen ved det røde trin, og tryk "Prøv igen". Det, der kører, startes ikke forfra. Eller stop reserven.')];
  else if(run.state==='ok'&&clear&&clear.state==='ok')head=f.running.length?['bad',t('Start ikke noget på hovedserveren'),t('Siden da er noget startet her igen. Giv tilbage en gang til.')]
    :['ok',t('Reserven er helt stoppet'),f.main.state==='up'?t('Hovedserveren svarer.'):mainStep&&mainStep.state!=='ok'?t('Nu må hovedserveren startes.'):''];
  else head=['bad',t('Start ikke noget på hovedserveren endnu'),(stopped?t('Tilbageleveringen blev afbrudt.'):say(run.error))+' '+t('Gør sådan: se loggen ved det røde trin, og tryk "Giv tilbage igen".')];
  var steps=list(run.steps).map(function(s){
    var item=f.items.filter(function(i){return i.id===s.id})[0];
    var title=item?(take?t('Start {0}',s.name):t('Stop {0}',s.name)):s.id==='main'&&take?t('Se efter, at hovedserveren er nede'):t(s.name);
    var broke=stopped&&s.state==='running';
    return {title:title,text:say(s.text),state:broke?'fail':STATE[s.state]||'',note:broke?t('Afbrudt'):s.state==='warn'?t('Virker ikke helt'):s.state==='waiting'&&!live?(s.id==='main'&&!take?t('Venter'):t('Ikke gjort')):''};
  });
  var failed=list(run.steps).filter(function(s){return (s.state==='failed'||(stopped&&s.state==='running'))&&f.items.some(function(i){return i.id===s.id})});
  KW.region(me.d.body,['run',head,steps,f.lost],function(){
    return [banner(head[0],head[1],head[2]),KW.steps(steps),
      failed.length?el('div',{class:'rs-logs'},failed.map(function(s){
        var item=f.items.filter(function(i){return i.id===s.id})[0];
        return button(t('Log for {0}',item.name),'','file-text',function(){openLog(item)},{disabled:f.lost});
      })):null];
  });
  var back=function(label,cls){return button(label,cls,'arrow-back-up',function(){ask('giveback')},{disabled:f.lost})};
  var close=button(run.state==='ok'&&!f.lost?t('Færdig'):t('Luk'),run.state==='ok'?'primary':'',null,function(){me.d.close()});
  var bad=run.state==='failed'||stopped;
  var foot=[];
  if(take&&(live||bad))foot.push(back(t('Stop reserven…'),'left'));
  if(!take&&(bad||run.state==='ok'&&f.running.length))foot.push(back(t('Giv tilbage igen…'),'primary'));
  foot.push(close);
  if(take&&bad){
    if(lockTake(f))foot.unshift(el('span',{class:'left small muted'},lockTake(f)));
    foot.push(retry(f));
  }
  KW.region(me.d.foot,['run',run.state,run.what,f.lost,lockTake(f),f.running.length>0],function(){return foot});
}

/* ---------- history ---------- */
function historyBox(f){
  var all=list(f.res&&f.res.history),run=f.run;
  KW.region($('rsHistory'),[all,run&&run.what,f.items.length],function(){
    if(!f.items.length&&!all.length)return null;
    var row=function(h){
      var take=h.what==='takeover';
      var text=h.state==='ok'?(take?t('Reserven tog over'):t('Reserven gav tilbage'))
        :h.state==='interrupted'?(take?t('Overtagelsen blev afbrudt'):t('Tilbageleveringen blev afbrudt'))
        :(take?t('Overtagelsen mislykkedes'):t('Tilbageleveringen mislykkedes'));
      var took=h.finished&&h.started?h.finished-h.started:null;
      var sub=[h.by==='web'?t('Fra siden'):t('Fra kommandolinjen'),took==null?'':took<90?t('tog {0} sek.',took):t('tog {0} min.',Math.round(took/60)),say(h.error)].filter(Boolean).join(' · ');
      return el('li',{class:'r r-log'},el('time',null,KW.clock(h.started)),KW.shape(h.state==='ok'?'ok':h.state==='interrupted'?'warn':'bad'),el('div',null,text,el('small',null,sub)));
    };
    var newest=all.slice(0,3),older=all.slice(3);
    return el('div',{class:'rs-hist'},KW.section(t('Historik'),{action:run?button(t('Seneste trin'),'quiet','history',function(){openRun(latest.run.what)}):null},
      all.length?el('ul',{class:'rows'},newest.map(row)):el('p',{class:'rs-note'},t('Reserven har ikke været i brug endnu.')),
      older.length?el('details',{class:'rs-more'},el('summary',null,t('Vis ældre ({0})',older.length)),el('ul',{class:'rows'},older.map(row))):null));
  });
}

/* ---------- loop ---------- */
function paint(){
  if(!latest)return;
  var f=latest=facts(latest.d);
  verdictBox(f);notes(f);watchBox(f);itemsBox(f);factsBox(f);aiBox(f);historyBox(f);
  if(dlg){if(dlg.ask)dlg.ask.ready();else paintRun(f)}
}
KW.store.on(function(d){
  latest={d:d};
  paint();
  testDone(latest);
  /* Reloading in the middle of a takeover or handback shows the same steps again. */
  if(first&&latest.res){
    first=false;
    if(latest.busy&&!dlg)openRun(latest.run.what);
  }
});
"""

EN = {
    "Serverdelen venter på en opdatering": "The server part is waiting for an update", "Opdater den under Opdateringer": "Update it under Updates",
    "Henter reservens tilstand…": "Fetching the state of the standby…", "Siden kræver JavaScript.": "This page needs JavaScript.",
    "Der er ikke forbindelse til maskinen lige nu.": "There is no connection to the machine right now.",
    "Vent, til det, der er i gang, er færdigt.": "Wait until what is under way has finished.",
    "Overtag er låst, så længe hovedserveren svarer.": "Take over is locked as long as the main server answers.",
    "Overtag er låst, til vi ved, at hovedserveren er nede.": "Take over is locked until we know the main server is down.",
    "Intet kan startes endnu. Se, hvad der mangler herunder.": "Nothing can be started yet. See what is missing below.",
    "Vi ved ikke, hvordan reserven har det": "We do not know how the standby is doing",
    "Serverdelen opdaterer sig selv": "The server part is updating itself",
    "Det tager under et minut. Siden kommer frem af sig selv.": "It takes less than a minute. The page appears by itself.",
    "Serverdelen skal opdateres": "The server part needs an update",
    "Reserven kan først bruges, når den er opdateret.": "The standby can be used once it is updated.",
    "Reserven er ikke sat op": "The standby is not set up",
    "Maskinen kan stå klar til at tage over, hvis din hovedserver går ned.": "This machine can stand ready to take over if your main server goes down.",
    "Maskinen svarer ikke lige nu.": "The machine is not answering right now.",
    "Lige nu: {0}.": "Right now: {0}.", "Reserven giver tilbage": "The standby is handing back",
    "Start ikke noget på hovedserveren, før trinnet \"Reserven er helt stoppet\" er grønt.": "Do not start anything on the main server before the step \"The standby is completely stopped\" is green.",
    "Fare: stop reserven nu": "Danger: stop the standby now",
    "Hovedserveren svarer, mens reserven kører. Samme ting må aldrig køre to steder.": "The main server is answering while the standby runs. The same thing must never run in two places.",
    "Reserven overtager": "The standby is taking over",
    "Tænd ikke hovedserverens tjenester, mens reserven kører.": "Do not start the main server's services while the standby runs.",
    "Overtagelsen blev afbrudt": "The takeover was interrupted",
    "Se, hvad der kører, og prøv igen, eller stop reserven.": "See what is running and try again, or stop the standby.",
    "Tilbageleveringen blev afbrudt": "The handback was interrupted",
    "Start ikke noget på hovedserveren endnu. Giv tilbage igen.": "Do not start anything on the main server yet. Hand back again.",
    "Reserven er ikke helt stoppet": "The standby is not completely stopped",
    "Tilbageleveringen gik ikke igennem": "The handback did not go through",
    "Start ikke noget på hovedserveren endnu.": "Do not start anything on the main server yet.",
    "Reserven kører kun delvist": "The standby is only partly running", "Overtagelsen mislykkedes": "The takeover failed",
    "{0} af {1} kører her og må ikke køre to steder på én gang.": "{0} of {1} are running here and must not run in two places at once.",
    "Vi ved ikke, om hovedserveren kører.": "We do not know whether the main server is running.",
    "Reserven kører delvist": "The standby is partly running", "Reserven kører": "The standby is running",
    "Reserven er stoppet. Start hovedserveren nu": "The standby is stopped. Start the main server now",
    "Intet fra reserven kører her mere. Hovedserveren har ikke meldt sig endnu.": "Nothing from the standby runs here any more. The main server has not reported in yet.",
    "Hovedserveren er nede": "The main server is down", "Den har ikke svaret siden {0}.": "It has not answered since {0}.",
    "Reserven er klar, men gør intet, før du trykker.": "The standby is ready but does nothing until you press.",
    "Der mangler noget, se herunder. Reserven gør intet, før du trykker.": "Something is missing, see below. The standby does nothing until you press.",
    "Vi ved ikke, om hovedserveren kører": "We do not know whether the main server is running",
    "Sidste melding om den kom {0}.": "The last word about it came {0}.", "Der er ingen melding om den.": "There is no word about it.",
    "Den kan godt køre, så overtagelse er spærret.": "It may well be running, so taking over is blocked.",
    "Reserven har også mangler.": "The standby is also missing something.",
    "Reserven er klar": "The standby is ready",
    "Hovedserveren svarer. Går den ned, kan denne maskine tage over.": "The main server is answering. If it goes down, this machine can take over.",
    "Intet holder øje med hovedserveren. Se selv efter, før du overtager.": "Nothing watches the main server. Check it yourself before you take over.",
    "Reserven er ikke klar": "The standby is not ready",
    "Hovedserveren svarer, så intet er galt lige nu. Ret det, der mangler, før du får brug for reserven.": "The main server is answering, so nothing is wrong right now. Fix what is missing before you need the standby.",
    "Intet holder øje med hovedserveren. Ret det, der mangler herunder.": "Nothing watches the main server. Fix what is missing below.",
    "Knapperne er låst, til forbindelsen er tilbage.": "The buttons are locked until the connection is back.",
    "Prøv igen": "Try again", "Tjek igen": "Check again", "Stop reserven…": "Stop the standby…", "Se trinene": "Show the steps",
    "Følg med": "Follow", "Prøv igen…": "Try again…", "Giv tilbage igen…": "Hand back again…", "Giv tilbage…": "Hand back…",
    "Overtag resten…": "Take over the rest…", "Overtag…": "Take over…", "Vi har mistet forbindelsen": "We lost the connection",
    "{0} var det seneste, vi så: {1}. Det, der er sat i gang, kører videre på maskinen. Siden prøver selv igen.": "{0} was the last we saw: {1}. What has been started keeps running on the machine. The page tries again by itself.",
    "Sådan slår du det til": "How to turn it on",
    "Kør denne kommando én gang i en terminal på maskinen. Den spørger om maskinens adgangskode. Skærmen kører videre imens.": "Run this command once in a terminal on the machine. It asks for the machine's password. The screen keeps running meanwhile.",
    "Sådan sætter du den op": "How to set it up",
    "Læg de apps ind, der skal kunne tage over, under Apps, og vælg \"Kun som reserve\". Tjenester og kontrol af kopierne skrives i /etc/kiosk-warden/machine.json.": "Add the apps that should be able to take over under Apps and choose \"Standby only\". Services and the checks of the copies are written in /etc/kiosk-warden/machine.json.",
    "Gå til Apps": "Go to Apps", "Start ikke noget på hovedserveren endnu": "Do not start anything on the main server yet",
    "Kommer den tilbage, skal reserven stoppes her først. \"Giv tilbage\" gør det i den rigtige rækkefølge. Ændringer lavet på reserven følger ikke med tilbage.": "If it comes back, the standby must be stopped here first. \"Hand back\" does that in the right order. Changes made on the standby do not go back with it.",
    "Seneste overtagelse gik ikke igennem": "The latest takeover did not go through", "Seneste tilbagelevering gik ikke igennem": "The latest handback did not go through",
    "{0} min. gammel": "{0} min old", "{0} timer gammel": "{0} hours old", "{0} dage gammel": "{0} days old",
    "Kopi af data": "Copy of the data", "Kan ikke læses": "Cannot be read", "Følges ikke": "Not tracked",
    "Ingen brugbar kopi": "No usable copy", "Seneste hentning fejlede": "The latest fetch failed",
    "Seneste hentning blev sprunget over": "The latest fetch was skipped", "Sidst prøvet": "Last tried", "Prøves nu…": "Being tried…",
    "Aldrig": "Never", "Fejlede": "Failed", "ved en start her": "by a start here", "På denne maskine": "On this machine",
    "Starter…": "Starting…", "Stopper…": "Stopping…", "Kører her": "Running here", "Findes ikke her": "Not on this machine",
    "Stoppet med fejl": "Stopped with an error", "Venter": "Waiting",
    "Låst, så længe hovedserveren svarer.": "Locked as long as the main server answers.",
    "Låst, til vi ved, at hovedserveren er nede.": "Locked until we know the main server is down.",
    "Den prøves lige nu.": "It is being tried right now.",
    "Den kører. Den kan først prøves, når den er stoppet.": "It is running. It can only be tried once it is stopped.",
    "Start kun denne": "Start only this one", "Prøv": "Try", "Se log": "Show log", "Handlinger for {0}": "Actions for {0}",
    "Starter som nummer {0}": "Starts as number {0}", "App": "App", "Tjeneste på maskinen": "Service on the machine",
    "Det tager reserven over": "What the standby takes over", "Nr.": "No.", "Ting": "Thing",
    "Startes oppefra og ned og stoppes i omvendt rækkefølge. Ændringer lavet på reserven følger ikke med tilbage.": "Started from the top down and stopped in reverse order. Changes made on the standby do not go back with it.",
    "Svarer. Sidst hørt {0}.": "Answering. Last heard {0}.", "Svarer.": "Answering.",
    "Svarer ikke. Sidste svar før {0}.": "Not answering. Last answer before {0}.", "Svarer ikke.": "Not answering.",
    "Intet holder øje med den. Se selv efter, før du overtager.": "Nothing watches it. Check it yourself before you take over.",
    "Ukendt. Sidste melding {0} er for gammel.": "Unknown. The last word, {0}, is too old.", "Ukendt. Der er ingen melding.": "Unknown. There is no word.",
    "Forudsætninger": "What it rests on", "Hovedserveren": "Main server", "Ukendt lige nu.": "Unknown right now.", "Plads": "Space", "{0} GB fri": "{0} GB free",
    "Reserven kræver opmærksomhed": "The standby needs attention", "Tingene her er klar til at tage over.": "The things here are ready to take over.",
    "Vagten om hovedserveren": "Who watches the main server",
    "Dommeren er kun til oplysning. Reserven tager aldrig over af sig selv.": "The witness is only information. The standby never takes over by itself.",
    "Tjekkede {0}": "Checked {0}", "Får svar": "Gets an answer", "Intet svar": "No answer", "Tjekker ikke": "Does not check", "Ved ikke": "Does not know",
    "Ingen reserve": "No standby", "Står klar": "Standing by", "Mangler noget": "Missing something", "De er uenige": "They disagree",
    "Nede": "Down", "Overvåges ikke": "Not watched", "Enig": "Agrees", "Uenig": "Disagrees", "I tvivl": "In doubt",
    "Sat forkert op": "Set up wrongly", "De to er enige": "The two agree", "De to er uenige": "The two disagree",
    "Kan ikke sammenlignes": "Cannot be compared", "Intet svar fra dommeren": "No answer from the witness",
    "Dommeren er sat forkert op": "The witness is set up wrongly", "Dommer": "Witness", "Dommeren er uenig": "The witness disagrees",
    "Opsætningen af dommeren er ikke gyldig. Ret den i machine.json.": "The setup of the witness is not valid. Fix it in machine.json.",
    "{0} svarer ikke, så den holder måske ikke øje.": "{0} is not answering, so it may not be watching.",
    "{0} kan ikke nå routeren, så dens vurdering tæller ikke.": "{0} cannot reach the router, so its judgement does not count.",
    "{0} har ikke tjekket hovedserveren for nylig.": "{0} has not checked the main server lately.",
    "{0} ved ikke, om hovedserveren kører.": "{0} does not know whether the main server is running.",
    "{0} kan ikke sammenlignes med denne maskine, som ikke selv ved, om hovedserveren kører.": "{0} cannot be compared with this machine, which does not know itself whether the main server is running.",
    "{0} er enig: hovedserveren svarer.": "{0} agrees: the main server is answering.",
    "{0} er enig: hovedserveren er nede.": "{0} agrees: the main server is down.",
    "{0} mener, at hovedserveren er nede, men denne maskine får svar fra den.": "{0} thinks the main server is down, but this machine gets an answer from it.",
    "{0} får svar fra hovedserveren, men det gør denne maskine ikke.": "{0} gets an answer from the main server, but this machine does not.",
    "AI-reserven svarer ikke": "The AI standby is not answering", "AI-reserven har overtaget": "The AI standby has taken over",
    "AI-reserven er klar": "The AI standby is ready", "AI-reserven er ikke klar": "The AI standby is not ready",
    "Ukendt, om den er klar": "Unknown whether it is ready",
    "AI-reserven svarer ikke, så der kan ikke trykkes.": "The AI standby is not answering, so the buttons are off.",
    "Giv AI-reserven tilbage": "Hand back the AI standby", "Overtag AI-reserven": "Take over with the AI standby",
    "Venter på: {0}": "Waiting for: {0}", "Sidste kontakt med hovedserveren: {0}": "Last contact with the main server: {0}",
    "AI-reserven": "The AI standby", "Overtager selv. Den er ikke en del af listen ovenfor.": "Takes over by itself. It is not part of the list above.",
    "Holder øje med hovedserveren": "Watching the main server",
    "Giv AI-reserven tilbage?": "Hand back the AI standby?",
    "AI-reserven får besked om at stoppe og lade hovedserveren køre videre. Ændringer lavet på reserven følger ikke med tilbage.": "The AI standby is told to stop and let the main server carry on. Changes made on the standby do not go back with it.",
    "Giv tilbage nu": "Hand back now", "Overtag AI-reserven?": "Take over with the AI standby?",
    "AI-reserven begynder at køre i stedet for hovedserveren.": "The AI standby starts running instead of the main server.",
    "Overtag nu": "Take over now", "Jeg har selv set, at hovedserveren er slukket": "I have checked myself that the main server is off",
    "Ja, hovedserveren er nede": "Yes, the main server is down", "AI-reserven har fået besked.": "The AI standby has been told.",
    "Kun denne startes, resten bliver, som den er. Tænd ikke den samme på hovedserveren, mens den kører her.": "Only this one is started, the rest stays as it is. Do not start the same one on the main server while it runs here.",
    "Det mangler: {0}": "Missing: {0}", "Start alligevel": "Start anyway", "Start kun {0}?": "Start only {0}?", "Start": "Start",
    "{0} er sat i gang.": "{0} has been started.", "Prøv {0}?": "Try {0}?",
    "Den startes på prøve og stoppes igen. Hovedserveren røres ikke. Det kan tage op til 30 minutter, og du kan godt forlade siden.": "It is started as a trial and stopped again. The main server is not touched. It can take up to 30 minutes, and you may leave the page.",
    "Prøven er sat i gang.": "The trial has started.", "Prøven af {0} lykkedes.": "The trial of {0} passed.", "Prøven af {0} mislykkedes.": "The trial of {0} failed.",
    "Overtag fra hovedserveren": "Take over from the main server", "Giv tilbage til hovedserveren": "Hand back to the main server",
    "Denne maskine starter tingene i fast rækkefølge": "This machine starts the things in a fixed order",
    "Reserven stoppes her, før hovedserveren starter noget": "The standby is stopped here before the main server starts anything",
    "Start {0}": "Start {0}", "Stop {0}": "Stop {0}", "Kan ikke startes: {0}": "Cannot be started: {0}",
    "Se efter, at hovedserveren er nede": "Check that the main server is down", "Reserven er helt stoppet": "The standby is completely stopped",
    "Først derefter må hovedserveren starte sine": "Only then may the main server start its own", "Hovedserveren svarer": "The main server answers",
    "Tænd ikke hovedserverens tjenester, mens reserven kører": "Do not start the main server's services while the standby runs",
    "Samme ting må ikke køre to steder.": "The same thing must not run in two places.",
    "Ændringer lavet på reserven følger ikke med tilbage": "Changes made on the standby do not go back with it",
    "Nye enheder, ændrede automatikker og andet, du laver, mens reserven kører, går tabt, når du giver tilbage.": "New devices, changed automations and anything else you do while the standby runs are lost when you hand back.",
    "Nye enheder, ændrede automatikker og andet, du har lavet på reserven, skal laves igen på hovedserveren.": "New devices, changed automations and anything else you did on the standby must be done again on the main server.",
    "Vent, til trinnet \"Reserven er helt stoppet\" er grønt.": "Wait until the step \"The standby is completely stopped\" is green.",
    "Det mangler": "What is missing", "Start alligevel. En gammel kopi er bedre end ingen.": "Start anyway. An old copy is better than none.",
    "Det blev ikke sat i gang": "It was not started",
    "Maskinen har ikke noget i gang. Luk vinduet, og prøv igen.": "The machine has nothing under way. Close the window and try again.",
    "Ingen forbindelse lige nu": "No connection right now",
    "Vi ved ikke endnu, om det blev sat i gang. Vent, til forbindelsen er tilbage. Så viser vinduet trinene.": "We do not know yet whether it was started. Wait for the connection to come back; then the window shows the steps.",
    "Sætter i gang…": "Starting…",
    "Det kører videre på maskinen. Vinduet opdaterer selv, når forbindelsen er tilbage. Det viste er fra {0}.": "It keeps running on the machine. The window updates by itself when the connection is back. What you see is from {0}.",
    "Stop reserven nu": "Stop the standby now", "Hovedserveren svarer, mens reserven kører.": "The main server is answering while the standby runs.",
    "Det kører på maskinen": "It is running on the machine",
    "Du kan lukke vinduet og åbne det igen. Tænd ikke hovedserverens tjenester, mens reserven kører.": "You can close the window and open it again. Do not start the main server's services while the standby runs.",
    "Vent, til trinnet \"Reserven er helt stoppet\" er grønt. Du kan lukke vinduet og åbne det igen.": "Wait until the step \"The standby is completely stopped\" is green. You can close the window and open it again.",
    "Reserven har taget over": "The standby has taken over",
    "Tænd ikke hovedserverens tjenester, før du har givet tilbage.": "Do not start the main server's services before you have handed back.",
    "Overtagelsen lykkedes {0}": "The takeover succeeded {0}", "Intet fra den kører her længere.": "Nothing from it runs here any more.",
    "Gør sådan: tryk \"Stop reserven\".": "What to do: press \"Stop the standby\".",
    "Gør sådan: se loggen ved det røde trin, og tryk \"Prøv igen\". Det, der kører, startes ikke forfra. Eller stop reserven.": "What to do: read the log for the red step and press \"Try again\". What already runs is not restarted. Or stop the standby.",
    "Start ikke noget på hovedserveren": "Do not start anything on the main server",
    "Siden da er noget startet her igen. Giv tilbage en gang til.": "Since then something has been started here again. Hand back once more.",
    "Hovedserveren svarer.": "The main server answers.", "Nu må hovedserveren startes.": "The main server may be started now.",
    "Tilbageleveringen blev afbrudt.": "The handback was interrupted.",
    "Gør sådan: se loggen ved det røde trin, og tryk \"Giv tilbage igen\".": "What to do: read the log for the red step and press \"Hand back again\".",
    "Afbrudt": "Interrupted", "Der er ingen trin at vise.": "There are no steps to show.", "Ikke gjort": "Not done",
    "Reserven tog over": "The standby took over", "Reserven gav tilbage": "The standby handed back",
    "Tilbageleveringen mislykkedes": "The handback failed", "Fra siden": "From the page", "Fra kommandolinjen": "From the command line",
    "tog {0} sek.": "took {0} s", "tog {0} min.": "took {0} min", "Seneste trin": "Latest steps",
    "Historik": "History", "Reserven har ikke været i brug endnu.": "The standby has not been used yet.", "Vis ældre ({0})": "Show older ({0})",
    "Overtag er låst, til hovedserveren er slukket.": "Take over is locked until the main server is switched off.",
    "Vi ved ikke, om reserven kører": "We do not know whether the standby is running", "Ukendt": "Unknown",
    "Det kan ikke læses lige nu for: {0}.": "It cannot be read right now for: {0}.",
    "Reserven stoppede, da maskinen genstartede": "The standby stopped when this machine restarted",
    "Den kørte for hovedserveren, men starter aldrig igen af sig selv.": "It was running for the main server but never starts again by itself.",
    "Du kan overtage igen, når det er sikkert, at hovedserveren er nede.": "You can take over again once it is certain that the main server is down.",
    "Tryk på Overtag for at starte den igen.": "Press Take over to start it again.",
    "Reserven er holdt, men intet kører her": "The standby is held, but nothing is running here",
    "Hovedserveren må starte sine egne igen. Lige nu kører tingene måske ingen steder.": "The main server may start its own again. Right now the things may not be running anywhere.",
    "Hovedserveren er ved at komme tilbage": "The main server is coming back",
    "Den henter selv tingene om lidt, så lad reserven køre. Sker det ikke inden for et kvarter, siger siden til.": "It takes things back by itself in a moment, so let the standby run. If that does not happen within 15 minutes, this page will tell you.",
    "Reserven bliver ved med at køre": "The standby keeps running",
    "Du har valgt at beholde den, også når hovedserveren kommer igen. Hovedserveren starter ikke sine egne imens.": "You chose to keep it, also when the main server comes back. The main server does not start its own meanwhile.",
    "Reserven kører, men ikke alt virker": "The standby is running, but not everything works",
    "Hovedserveren svarer, men dens tjenester er døde": "The main server answers, but its services are dead",
    "Ingen af dem har svaret siden {0}. Sluk {1} på knappen, så låses Overtag op.": "None of them has answered since {0}. Switch off {1} with its button to unlock Take over.",
    "hovedserveren": "the main server", "Hovedserveren svarer ikke lige nu": "The main server is not answering right now",
    "Det kan være netværket eller en genstart. Overtag låses op, når det er sikkert, at den er nede.": "It may be the network or a restart. Take over is unlocked once it is certain that it is down.",
    "Svarer, men ingen af dens tjenester gør.": "Answering, but none of its services are.",
    "Svarer ikke lige nu, men det er ikke sikkert, at den er nede.": "Not answering right now, but it is not certain that it is down.",
    "Behold reserven…": "Keep the standby…", "Slip reserven…": "Let go of the standby…", "Reserven er holdt": "The standby is held",
    "Hovedserveren starter ikke sine egne, før du slipper eller giver tilbage.": "The main server does not start its own until you let go or hand back.",
    "Behold reserven?": "Keep the standby?", "Behold reserven": "Keep the standby",
    "Reserven bliver ved med at køre her, også når hovedserveren kommer igen, og hovedserveren starter ikke sine egne. Brug det, når hovedserveren er syg.": "The standby keeps running here, also when the main server comes back, and the main server does not start its own. Use it when the main server is sick.",
    "Hovedserverens egne tjenester er stoppet": "The main server's own services are stopped", "Reserven bliver ved med at køre.": "The standby keeps running.",
    "Slip reserven?": "Let go of the standby?", "Slip reserven": "Let go of the standby", "Reserven er sluppet.": "The standby has been let go.",
    "Når hovedserveren er i gang igen, stopper den reserven her og starter sine egne.": "Once the main server is running again, it stops the standby here and starts its own.",
    "Skal prøves igen": "Needs a new trial", "Programmet er ændret siden {0}": "The program changed since {0}",
    "Reserven har taget over, men ikke alt virker": "The standby has taken over, but not everything works",
    "Se det gule trin. Tænd ikke hovedserverens tjenester, før du har givet tilbage.": "See the yellow step. Do not start the main server's services before you have handed back.",
    "Virker ikke helt": "Not fully working",
    # what the root helper answers (scripts/machine-root.py); {0} marks a name or a number
    "Hovedserveren kører, så reserven må ikke startes": "The main server is running, so the standby must not be started",
    "Det er ikke sikkert, at hovedserveren er nede (ingen ny besked), så reserven må ikke startes": "It is not certain that the main server is down (no new word), so the standby must not be started",
    "Hovedserveren svarer ikke, men det kan være netværket. Reserven må først startes, når det er sikkert, at den er nede": "The main server is not answering, but it may be the network. The standby must not be started until it is certain that it is down",
    "Reserven holdes i gang på denne maskine. Den skal slippes eller gives tilbage på siden Reserve, før hovedserveren må starte sine egne.": "The standby is kept running on this machine. Let go of it or hand it back on the Standby page before the main server may start its own.",
    "Der kører intet fra reserven, så der er ikke noget at beholde.": "Nothing from the standby is running, so there is nothing to keep.",
    "Det kan ikke læses, om {0} kører.": "It cannot be read whether {0} is running.",
    "{0} kører, men dens egen status kan ikke læses.": "{0} is running, but its own status cannot be read.",
    "{0} kører, men ikke alt virker: {1}": "{0} is running, but not everything works: {1}",
    "MQTT-adressen blev ikke rettet.": "The MQTT address was not changed.", "Databasen kunne ikke rettes.": "The database could not be changed.",
    "Programmet er ændret siden sidste prøve.": "The program has changed since the last trial.",
    "Reserven er allerede i gang med noget. Vent til det er færdigt.": "The standby is already busy. Wait until it has finished.",
    "Hovedserveren svarer igen. Resten er ikke startet. Stop reserven.": "The main server answers again. The rest was not started. Stop the standby.",
    "Det er ikke længere sikkert, at hovedserveren er nede. Resten er ikke startet.": "It is no longer certain that the main server is down. The rest was not started.",
    "machine.json kan ikke læses, så det vides ikke, hvad reserven består af. Ret filen.": "machine.json cannot be read, so it is not known what the standby consists of. Fix the file.",
    "Tjenestens tilstand kan ikke læses": "The state of the service cannot be read",
    "Opsætningen af {0} er ikke gyldig. Ret den i machine.json.": "The setup of {0} is not valid. Fix it in machine.json.",
    "{0} er ikke sat op på denne maskine.": "{0} is not set up on this machine.",
    "Mappen {0} findes ikke. Er drevet sat til?": "The folder {0} does not exist. Is the drive connected?",
    "Kopiens tilstand kan ikke læses.": "The state of the copy cannot be read.",
    "Der er ingen brugbar kopi af {0} endnu.": "There is no usable copy of {0} yet.",
    "Kopien er {0} timer gammel.": "The copy is {0} hours old.", "Seneste kopi fejlede: {0}": "The latest copy failed: {0}",
    "Hovedserveren bruger en anden udgave ({0}).": "The main server uses another version ({0}).",
    "Der er kun {0} GB ledig plads.": "Only {0} GB of space left.", "Seneste prøve fejlede.": "The latest trial failed.",
    "Ikke prøvet i over et halvt år.": "Not tried for more than half a year.", "Aldrig prøvet.": "Never tried.",
    "{0} er ved at blive prøvet. Vent, til prøven er færdig.": "{0} is being tried. Wait until the trial has finished.",
    "{0} svarer stadig på hovedserveren. Der må aldrig køre to.": "{0} still answers on the main server. There must never be two running.",
    "{0} er ved at lukke ned. Vent lidt, og prøv igen.": "{0} is shutting down. Wait a moment and try again.",
    "{0} startede, men stoppede igen. Se loggen.": "{0} started but stopped again. Read the log.",
    "{0} startede, men svarer ikke efter {1} sekunder.": "{0} started but does not answer after {1} seconds.",
    "{0} kunne ikke stoppes. Hovedserveren må ikke starte sin egen endnu. ({1})": "{0} could not be stopped. The main server must not start its own yet. ({1})",
    "Den lukker ikke ned": "It does not shut down", "Overtagelsen er ikke bestilt eller blev afbrudt.": "The takeover was not ordered or was interrupted.",
    "Uventet fejl. Se, hvad der kører, og prøv igen.": "Unexpected error. See what is running and try again.",
    "Ikke undersøgt (--uanset)": "Not checked (--uanset)", "Intet signal er sat op": "No signal is set up",
    "Venter på, at den virker": "Waiting for it to work", "Kørte allerede": "Already running", "Virker efter {0} sekunder": "Working after {0} seconds",
    "{0} af {1} kører. {2}": "{0} of {1} running. {2}", "Lukker pænt ned": "Shutting down cleanly", "Stoppet": "Stopped",
    "{0} kører igen. Hovedserveren må ikke starte sin egen endnu.": "{0} is running again. The main server must not start its own yet.",
    "Noget kører stadig": "Something is still running", "Hovedserveren må startes nu": "The main server may be started now",
    "Det kunne ikke startes: {0}": "It could not be started: {0}", "Der er ikke sat nogen reserve op.": "No standby has been set up.",
    "{0} kan ikke prøves herfra.": "{0} cannot be tried from here.",
    "Prøven er ikke sat rigtigt op (tjenesten skal findes og være af typen oneshot).": "The trial is not set up correctly (the service must exist and be of type oneshot).",
    "{0} kører. Den kan først prøves, når den er stoppet.": "{0} is running. It can only be tried once it is stopped.",
    "Der er allerede en prøve i gang.": "A trial is already under way.",
    "Overtagelsen blev afbrudt. Se, hvad der kører, og prøv igen.": "The takeover was interrupted. See what is running and try again.",
    "Tilbageleveringen blev afbrudt. Se, hvad der kører, og prøv igen.": "The handback was interrupted. See what is running and try again.",
    "Appen findes ikke": "The app does not exist", "Appens container findes ikke": "The app's container does not exist",
    "Containeren er låst": "The container is locked", "Docker svarer ikke": "Docker is not answering", "Docker er ikke installeret": "Docker is not installed",
    "Docker kunne ikke udføre det": "Docker could not do it", "Tjenesten kunne ikke udføre det": "The service could not do it",
    "Tjenesten er låst, fordi en anden tjeneste styrer den": "The service is locked because another service controls it",
    "Maskinen svarede ikke i tide. Prøv igen om lidt.": "The machine did not answer in time. Try again in a moment.",
    "Serverdelen er ikke sat op endnu.": "The server part is not set up yet.", "Loggen findes ikke": "The log does not exist",
}
