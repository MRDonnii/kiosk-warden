"""The tab "Hændelser" on Overblik: what happened, newest first, grouped by day; filter, search and the help report."""
from ui_base import icon

SEARCH = [("/overview#haendelser", "Hændelser", "hændelser historik strømsvigt genstart fejl log hvad skete hjælp")]


def panel():
    return (
        '<div id="evNote"></div>'
        '<div class="ev-help"><div><b>Virker noget ikke?</b><span class="muted small">Få en tekst, du kan kopiere og sende til den, der hjælper dig.</span></div>'
        f'<button type="button" class="btn primary" id="evReport">{icon("file-text")}<span>Hjælp mig med at finde fejlen</span></button></div>'
        '<div class="ev-filters">'
        '<input class="field" type="search" id="evSearch" placeholder="Søg i hændelser…" aria-label="Søg i hændelser" autocomplete="off">'
        '<select class="field" id="evArea" aria-label="Vis område"><option value="">Alle områder</option></select>'
        '<label class="choice"><input type="checkbox" id="evWrong"><span>Kun det, der var galt</span></label></div>'
        '<p class="muted small" id="evCount" role="status"></p>'
        '<div id="evList"><p class="muted">Henter hændelser…</p></div>'
        '<div class="actions"><button type="button" class="btn" id="evMore" hidden>Vis flere</button></div>'
        '<div class="ev-help ev-watch"><div><b id="evWatchName">Hold også øje, når ingen kigger</b>'
        '<span class="muted small">Ser hvert 5. minut efter, om hovedserveren er væk eller tilbage, så det kommer med på listen. '
        'Kun læsning; intet bliver startet eller stoppet.</span></div>'
        '<button type="button" class="sw" id="evWatch" role="switch" aria-checked="false" aria-labelledby="evWatchName" disabled></button></div>'
    )


CSS = r"""
.ev-help{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;background:var(--panel);border-radius:16px;padding:14px 18px;margin-bottom:18px}
.ev-help b,.ev-help span.muted{display:block}
.ev-help .btn{white-space:normal}
.ev-filters{display:flex;gap:10px 16px;flex-wrap:wrap;align-items:center}
.ev-filters .field{flex:1 1 220px;max-width:340px}
.ev-filters select.field{flex:0 1 250px}
.ev-day{font-size:15px;margin:22px 0 4px}
.ev-day::first-letter{text-transform:uppercase}
.ev-list{list-style:none;margin:0;padding:0}
.ev-row{display:grid;grid-template-columns:46px 12px minmax(0,1fr);gap:0 12px;align-items:baseline;padding:10px 2px;border-top:1px solid var(--line)}
.ev-row time{font-size:13.5px;color:var(--ink2)}
.ev-row .st{align-self:center}
.ev-row p{margin:0;overflow-wrap:anywhere}
.ev-row small{display:block;color:var(--ink2);font-size:12.5px}
.ev-group{border:1px solid var(--line2);border-radius:14px;padding:2px 12px 4px;margin:10px 0}
.ev-group>p{margin:10px 0;font-weight:650;font-size:14px}
.ev-watch{margin-top:28px;flex-wrap:nowrap}
.ev-filters .choice{margin:0}
@media (max-width:520px){.ev-filters .field,.ev-filters select.field{flex:1 1 100%;max-width:none}}
.ev-report{width:100%;max-width:none;height:min(52vh,460px);font:12.5px/1.5 ui-monospace,monospace;resize:vertical;white-space:pre-wrap}
/* this tab has no verdict of its own, so the frame's warning bar is shown here */
body[data-page="overview"]:has(#haendelser:not([hidden])) #kwDanger:not([hidden]){display:flex}
"""

JS = r"""
var box=document.getElementById('evList');
if(!box)return;
var en=KW.lang==='en',$=function(id){return document.getElementById(id)},data=null,shown=100,busy=false,last=0;
var SHAPE={ok:'ok',info:'off',warn:'warn',bad:'bad',unk:'unk'};
var LEVEL={ok:'I orden',info:'Til orientering',warn:'Værd at se på',bad:'Fejl',unk:'Ukendt'};
function words(pair){return pair[en?1:0]}
function dayName(d){
  var today=new Date(),yesterday=new Date(today.getFullYear(),today.getMonth(),today.getDate()-1);
  if(d.toDateString()===today.toDateString())return t('I dag');
  if(d.toDateString()===yesterday.toDateString())return t('I går');
  return d.toLocaleDateString(KW.locale,{weekday:'long',day:'numeric',month:'long'});
}
function clock(s){return new Date(s*1000).toLocaleTimeString(KW.locale,{hour:'2-digit',minute:'2-digit'})}
function row(e){
  var area=data.areas[e.area]?words(data.areas[e.area]):e.area;
  return el('li',{class:'ev-row'},el('time',null,clock(e.t)),
    el('span',{class:'st '+SHAPE[e.level],role:'img','aria-label':t(LEVEL[e.level]),title:t(LEVEL[e.level])}),
    el('p',null,en?e.en:e.da,el('small',null,area+(e.ended?' · '+t('Sidste livstegn før: {0}',KW.clock(e.ended)):''))));
}
function wanted(){
  var q=$('evSearch').value.trim().toLowerCase(),area=$('evArea').value,wrong=$('evWrong').checked;
  return data.events.filter(function(e){
    if(area&&e.area!==area)return false;
    if(wrong&&e.level!=='warn'&&e.level!=='bad'&&e.level!=='unk')return false;
    return !q||((en?e.en:e.da)+' '+(data.areas[e.area]?words(data.areas[e.area]):'')).toLowerCase().indexOf(q)>=0;
  });
}
function draw(){
  if(!data)return;
  var all=wanted(),list=all.slice(0,shown),out=[],day='',ul=null,i=0;
  while(i<list.length){
    var e=list[i],d=new Date(e.t*1000),name=d.toDateString(),j=i+1;
    if(name!==day){day=name;ul=null;out.push(el('h3',{class:'ev-day'},dayName(d)))}
    if(e.group)while(j<list.length&&list[j].group===e.group&&new Date(list[j].t*1000).toDateString()===name)j++;
    if(e.group&&j-i>1&&data.groups[e.group]){
      out.push(el('div',{class:'ev-group'},el('p',null,words(data.groups[e.group])),el('ul',{class:'ev-list'},list.slice(i,j).map(row))));
      ul=null;
    }else{
      if(!ul){ul=el('ul',{class:'ev-list'});out.push(ul)}
      for(var k=i;k<j;k++)ul.appendChild(row(list[k]));
    }
    i=j;
  }
  if(!all.length)out=[el('p',{class:'muted empty'},data.events.length?t('Intet passer til det, du har valgt.')
    :data.missing.length?t('Intet at vise, men ikke alt kunne læses.'):t('Der er ikke registreret noget endnu.'))];
  box.replaceChildren.apply(box,out);
  $('evMore').hidden=all.length<=shown;
  $('evCount').textContent=all.length===1?t('1 hændelse'):all.length?t('{0} hændelser',all.length):'';
}
function note(){
  var parts=[];
  if(data.missing.length)parts.push(el('div',{class:'banner warn'},el('div',null,el('b',null,t('Listen er ikke komplet.')),' ',
    t('Det her kunne ikke læses, så det er ukendt, om der er sket noget: {0}.',data.missing.map(words).join(', ')))));
  $('evNote').replaceChildren.apply($('evNote'),parts);
}
function areas(){
  var pick=$('evArea');
  if(pick.options.length>1)return;
  Object.keys(data.areas).forEach(function(k){pick.appendChild(el('option',{value:k},words(data.areas[k])))});
}
function load(){
  if(busy||$('haendelser').hidden||document.hidden)return;
  busy=true;last=Date.now();
  KW.get('/api/events/list').then(function(r){
    if(!r.ok)throw new Error(t(r.error||'Det lykkedes ikke.'));
    var same=data&&JSON.stringify([data.events,data.missing])===JSON.stringify([r.events,r.missing]);
    data=r;areas();note();
    var sw=$('evWatch');sw.disabled=false;sw.setAttribute('aria-checked',String(!!r.watch));
    if(!same)draw();
  }).catch(function(e){
    if(!data)box.replaceChildren(el('div',{class:'banner warn'},el('div',null,t('Hændelserne kan ikke hentes lige nu.'),' ',e.message)));
  }).then(function(){busy=false});
}
['evSearch','evArea','evWrong'].forEach(function(id){$(id).addEventListener(id==='evSearch'?'input':'change',function(){shown=100;draw()})});
$('evMore').addEventListener('click',function(){shown+=200;draw()});
$('evWatch').addEventListener('click',function(){
  var sw=this,on=sw.getAttribute('aria-checked')!=='true';
  sw.disabled=true;
  KW.post('/api/server/action',{do:'events',verb:'watch',name:on?'on':'off'}).then(function(r){
    if(!r.ok)throw new Error(t(r.error||'Det lykkedes ikke.'));
    sw.setAttribute('aria-checked',String(on));if(data)data.watch=on;
    KW.toast(on?t('Holder nu øje'):t('Holder ikke længere øje'));
  }).catch(function(e){KW.toast(e.message,'bad')}).then(function(){sw.disabled=false});
});
$('evReport').addEventListener('click',function(){
  var area=el('textarea',{class:'field ev-report',readonly:true,'aria-label':t('Fejlrapporten')},t('Samler oplysninger. Det kan tage op til et minut…'));
  var copy=el('button',{type:'button',class:'btn primary',disabled:true,onclick:function(){KW.copy(area.value)}},KW.icon('copy'),t('Kopiér'));
  KW.dialog({title:t('Hjælp mig med at finde fejlen'),sub:t('Adgangskoder, nøgler og adresser udefra er fjernet. Læs teksten igennem, før du sender den.'),body:[area],foot:[copy],wide:true});
  KW.post('/api/server/action',{do:'events',verb:'report',name:KW.lang}).then(function(r){
    if(!r.ok)throw new Error(t(r.error||'Det lykkedes ikke.'));
    area.value=r.report.text;copy.disabled=false;
  }).catch(function(e){area.value=e.message});
});
window.addEventListener('hashchange',load);
document.querySelectorAll('[data-tabs="overview"] [role=tab]').forEach(function(b){b.addEventListener('click',function(){setTimeout(load,0)})});
document.addEventListener('visibilitychange',load);
setInterval(function(){if(Date.now()-last>55000)load()},15000);
load();
"""

EN = {
    "Hændelser": "Events",
    "hændelser historik strømsvigt genstart fejl log hvad skete hjælp": "events history power cut restart fault log what happened help",
    "Virker noget ikke?": "Is something not working?",
    "Få en tekst, du kan kopiere og sende til den, der hjælper dig.": "Get a text you can copy and send to whoever helps you.",
    "Hjælp mig med at finde fejlen": "Help me find the fault",
    "Søg i hændelser…": "Search events…", "Søg i hændelser": "Search events", "Vis område": "Show area", "Alle områder": "All areas",
    "Kun det, der var galt": "Only what was wrong", "Henter hændelser…": "Fetching events…", "Vis flere": "Show more",
    "Hold også øje, når ingen kigger": "Keep watching when nobody is looking",
    "Ser hvert 5. minut efter, om hovedserveren er væk eller tilbage, så det kommer med på listen. ":
        "Checks every 5 minutes whether the main server is gone or back, so it gets on the list. ",
    "Kun læsning; intet bliver startet eller stoppet.": "Reading only; nothing is started or stopped.",
    "I orden": "Fine", "Til orientering": "For information", "Værd at se på": "Worth a look", "Fejl": "Error", "Ukendt": "Unknown",
    "I dag": "Today", "I går": "Yesterday", "Sidste livstegn før: {0}": "Last sign of life before: {0}",
    "Intet passer til det, du har valgt.": "Nothing matches what you picked.",
    "Intet at vise, men ikke alt kunne læses.": "Nothing to show, but not everything could be read.",
    "Der er ikke registreret noget endnu.": "Nothing has been recorded yet.",
    "1 hændelse": "1 event", "{0} hændelser": "{0} events", "Listen er ikke komplet.": "The list is not complete.",
    "Det her kunne ikke læses, så det er ukendt, om der er sket noget: {0}.":
        "This could not be read, so it is unknown whether anything happened: {0}.",
    "Hændelserne kan ikke hentes lige nu.": "The events cannot be fetched right now.",
    "Holder nu øje": "Watching now", "Holder ikke længere øje": "No longer watching", "Fejlrapporten": "The fault report",
    "Samler oplysninger. Det kan tage op til et minut…": "Collecting information. This can take up to a minute…",
    "Adgangskoder, nøgler og adresser udefra er fjernet. Læs teksten igennem, før du sender den.":
        "Passwords, keys and outside addresses have been removed. Read the text before you send it.",
}
