"""Automatic care of apps, as part of "Mine apps" on the store page (not a page of its own).

page_store puts CSS, JS and EN into its own. The JavaScript runs inside that page's scope and uses its S, get, act, run,
button, ask and appName; it draws one calm section (#apCare), a line under each cared-for app and the two dialogs.
"""

import api_apps
import api_areas

CSS = r"""
/* automatic care */
.ca-lead{margin:0 0 12px;max-width:68ch}
.ca-acts{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}
.ca-night{border-top:1px solid var(--line)}
.ca-night summary{display:flex;gap:10px;align-items:center;min-height:44px;cursor:pointer;list-style:none;flex-wrap:wrap}
.ca-night summary::-webkit-details-marker{display:none}
.ca-night summary b{font-weight:650}
.ca-night summary small{color:var(--ink2);font-size:13px}
.ca-night ul{list-style:none;margin:0 0 10px;padding:0 0 0 24px;font-size:13.5px}
.ca-night li{display:flex;gap:10px;align-items:baseline;padding:3px 0;overflow-wrap:anywhere}
.ca-night li>span:last-child{min-width:0}
.ca-row .state small.ca-bad{color:var(--bad)}
.ca-set{display:flex;gap:14px;align-items:flex-start;justify-content:space-between;margin-bottom:16px}
.ca-set>div{min-width:0}
.ca-set small,.ca-pick small,.ca-f small{display:block;color:var(--ink2);font-size:12.5px}
.ca-pick{border:0;margin:0 0 8px;padding:0}
.ca-pick legend{font-weight:700;padding:0;margin-bottom:4px}
.ca-pick label.choice{min-height:44px}
.ca-facts{margin:8px 0 0;padding:0;list-style:none}
.ca-facts li{border-top:1px solid var(--line);padding:8px 0;overflow-wrap:anywhere}
.ca-facts b{display:block;font-size:13px}
.ca-f{margin-bottom:14px}
.ca-f label{display:block;font-weight:650;font-size:13.5px;margin-bottom:4px}
.ca-f .field{max-width:100%}
.ca-two{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:0 14px}
"""

JS = r"""
/* ---------- automatic care ---------- */
function careLoad(){load('care','/api/care/status',function(r,e){if(r){S.care=r;S.careErr=''}else{S.careErr=e.message}})}
function careOf(id){return list(S.care&&S.care.apps).filter(function(a){return a.id===id})[0]}
function careName(id){var a=careOf(id);return a?a.name:appName(id)}
/* what the server part wrote: whole sentences first, then the known pieces around names and numbers */
var carePieces=null;
function careSay(s){
  var out=KW.say(s);
  if(!s||KW.lang!=='en')return out;
  var dict=window.KW_BUILD.dict;
  if(!carePieces)carePieces=Object.keys(dict).filter(function(k){return k.length>=12&&!/\{\d\}/.test(k)}).sort(function(a,b){return b.length-a.length});
  carePieces.forEach(function(k){if(out.indexOf(k)>=0)out=out.split(k).join(dict[k])});
  return out;
}
function careWhen(at){return at?KW.clock(at):t('ukendt tidspunkt')}
/* the line under an app's state: only for apps somebody has turned something on for */
function careNote(r){
  var a=careOf(r.id);
  if(!a||!a.eligible||(r.kind!=='stack'&&r.kind!=='app'))return null;
  var out=[];
  if(a.available===true&&!r.fresh)out.push(el('small',{class:'new'},t('Ny udgave klar')));
  if(a.backup){
    var good=a.last_good;
    if(!good)out.push(el('small',{class:'ca-bad'},t('Ingen god backup endnu')));
    else if(!good.there)out.push(el('small',{class:'ca-bad'},t('Sidste gode backup kan ikke findes')));
    else out.push(el('small',null,t('Sidste gode backup: {0}',careWhen(good.at))));
    if(a.last_result&&!a.last_result.ok)out.push(el('small',{class:'ca-bad'},t('Sidste forsøg lykkedes ikke')));
  }
  return out;
}
function careItem(r){
  if(!careOf(r.id))return null;
  return {label:t('Automatisk pleje'),icon:'shield-check',run:function(){careDialog(r.id)}};
}
function careSave(body,done){
  return act(body).then(function(r){KW.toast(done);careLoad();return r},function(e){KW.toast(e.message,'bad');return null});
}
function careStart(verb,done){
  act({do:'care',verb:verb}).then(function(){KW.toast(done);KW.store.refresh();careLoad()},function(e){KW.toast(e.message,'bad')});
}

function careDialog(id){
  var a=careOf(id);
  if(!a)return;
  if(!a.eligible){
    var box=el('div',null,el('p',null,careSay(a.why)));
    var done=el('button',{type:'button',class:'btn'},t('Luk'));
    var no=KW.dialog({title:t('Automatisk pleje af {0}',a.name),body:[box],foot:[done]});
    done.addEventListener('click',no.close);
    return;
  }
  var on=a.backup,mode=a.update;
  var sw=el('button',{type:'button',class:'sw',role:'switch','aria-checked':String(on),'aria-label':t('Backup hver nat'),onclick:function(){on=!on;sw.setAttribute('aria-checked',String(on))}});
  var picks=[['off','Gør ingenting','Kiosk Warden ser ikke efter nye udgaver.'],
    ['tell','Sig til, når der er en ny','Der bliver kun set efter. Intet hentes.'],
    ['auto','Opdatér om natten','Der tages altid en backup først. Bliver den nye udgave ikke ved med at køre, kommer den gamle tilbage.']];
  var group=el('fieldset',{class:'ca-pick'},el('legend',null,t('Nye udgaver')),picks.map(function(p){
    var radio=el('input',{type:'radio',name:'caUpdate',value:p[0],checked:mode===p[0],onchange:function(){mode=p[0]}});
    return el('label',{class:'choice'},radio,el('span',null,el('b',null,t(p[1])),el('small',null,t(p[2]))));
  }));
  var good=a.last_good;
  var facts=el('ul',{class:'ca-facts'},
    el('li',null,el('b',null,t('Sidste gode backup')),!good?t('Der er ingen endnu.'):!good.there?t('Backuppen fra {0} kan ikke findes. Er drevet sat i?',careWhen(good.at)):
      t(good.second?'{0}, {1} på {2} og en ekstra backup':'{0}, {1} på {2}',careWhen(good.at),KW.size(good.size),good.place_name)),
    a.last_result?el('li',null,el('b',null,t('Sidste forsøg')),careWhen(a.last_result.at)+': '+careSay(a.last_result.text)):null,
    a.update!=='off'?el('li',null,el('b',null,t('Sidst set efter')),!a.checked?t('Vi ved ikke, om der er en ny udgave.'):
      careWhen(a.checked)+': '+(a.available===true?t('Ny udgave klar'):a.available===false?t('Ingen ny udgave'):t('Vi ved ikke, om der er en ny udgave.'))+(a.note?'. '+careSay(a.note):'')):null,
    a.proof?el('li',null,el('b',null,t('Læseprøve')),careWhen(a.proof.at)+': '+careSay(a.proof.text)):null);
  var copies=el('div',null,checking(t('Henter backupperne…')));
  var yes=el('button',{type:'button',class:'btn primary'},t('Gem'));
  var cancel=el('button',{type:'button',class:'btn'},t('Annullér'));
  var d=KW.dialog({title:t('Automatisk pleje af {0}',a.name),body:[
    el('div',{class:'ca-set'},el('div',null,el('b',null,t('Backup hver nat')),el('small',null,t('Appen stopper kort, mens backuppen tages. Dine egne filer i delte mapper er ikke med.'))),sw),
    group,facts,el('div',{class:'st-part'},el('h3',null,t('Backups fra natten')),copies)],foot:[cancel,yes]});
  cancel.addEventListener('click',d.close);
  yes.addEventListener('click',function(){
    d.close();
    careSave({do:'care',verb:'app',name:id,backup:on,update:mode},t('Gemt.'));
  });
  get('/api/care/backups?id='+encodeURIComponent(id)).then(function(r){
    var found=list(r.backups);
    copies.replaceChildren();
    if(!found.length){copies.appendChild(el('p',{class:'muted'},t('Der er ingen backups endnu.')));return}
    found.forEach(function(b){
      copies.appendChild(el('div',{class:'ap-item'},el('div',null,el('b',null,careWhen(b.time)),el('small',null,KW.size(b.size)+' · '+b.place_name)),
        button(t('Gendan'),'arrow-back-up',function(){
          ask({title:t('Gendan {0}?',a.name),text:t('Appen stoppes et øjeblik, og dens data skiftes ud med backuppen fra {0}. Det, der er sket siden, går tabt.',careWhen(b.time)),button:t('Gendan'),check:t('Ja, gendan backuppen'),danger:true})
            .then(function(sure){if(sure){d.close();run(a.kind==='stack'?'t:'+id:'a:'+id,{do:'care',verb:'restore',name:id,file:b.file,place:b.place})}});
        })));
    });
  }).catch(function(e){copies.replaceChildren(el('div',{class:'msg error'},el('div',null,e.message)))});
}

function careSettings(){
  var c=S.care,s=c.settings;
  function select(id,value,rows){
    var box=el('select',{class:'field',id:id},rows.map(function(r){return el('option',{value:String(r[0]),selected:String(r[0])===String(value)},r[1])}));
    return box;
  }
  function field(label,input,hint){return el('div',{class:'ca-f'},el('label',{for:input.id},label),input,hint?el('small',null,hint):null)}
  var places=list(c.places).map(function(p){return [p.id,p.name]});
  var numbers=function(from,to){var out=[];for(var i=from;i<=to;i++)out.push([i,String(i)]);return out};
  var withCurrent=function(rows,v){if(!rows.some(function(r){return r[0]===v}))rows.push([v,String(v)]);return rows};
  var where=select('caPlace',s.place,[['',t('Samme drev som appen')]].concat(places));
  var second=select('caSecond',s.second,[['',t('Ingen')]].concat(places));
  var daily=select('caDaily',s.daily,withCurrent(numbers(1,14),s.daily));
  var weekly=select('caWeekly',s.weekly,withCurrent(numbers(0,8),s.weekly));
  var hour=select('caHour',s.hour,numbers(0,23).map(function(r){return [r[0],(r[0]<10?'0':'')+r[0]+':00']}));
  var proof=el('input',{type:'checkbox',checked:s.proof});
  var yes=el('button',{type:'button',class:'btn primary'},t('Gem'));
  var cancel=el('button',{type:'button',class:'btn'},t('Annullér'));
  var orphans=list(c.orphans);
  var d=KW.dialog({title:t('Indstillinger for plejen'),sub:t('Gælder alle apps, der passes automatisk.'),body:[
    field(t('Hvor skal backupperne ligge?'),where,t('En backup på samme drev som appen hjælper ikke, hvis det drev går i stykker.')),
    field(t('Ekstra backup på et andet drev'),second),
    el('div',{class:'ca-two'},field(t('Gem en backup pr. dag i'),daily,t('dage')),field(t('Og en pr. uge i'),weekly,t('uger')),field(t('Start klokken'),hour)),
    el('label',{class:'choice'},proof,el('span',null,el('b',null,t('Læseprøve hver måned')),el('small',null,t('Den nyeste backup læses igennem, så det vises, hvis den er ødelagt. Der gendannes ikke noget på prøve.')))),
    orphans.length?el('div',{class:'st-part'},el('h3',null,t('Backups fra fjernede apps')),orphans.map(function(o){
      return el('div',{class:'ap-item'},el('div',null,el('b',null,o.id),el('small',null,t('{0} på {1}, {2}',KW.size(o.size),o.place,careWhen(o.time)))),
        button(t('Slet for altid'),'trash',function(){
          ask({title:t('Slet backupperne af {0} for altid?',o.id),text:t('Dataene kan ikke hentes tilbage bagefter.'),button:t('Slet for altid'),check:t('Ja, slet dataene'),danger:true})
            .then(function(sure){if(sure){d.close();careSave({do:'care',verb:'forget',name:o.id},t('Dataene er slettet.'))}});
        },'danger quiet'));
    })):null],foot:[cancel,yes]});
  cancel.addEventListener('click',d.close);
  yes.addEventListener('click',function(){
    d.close();
    careSave({do:'care',verb:'settings',place:where.value,second:second.value,daily:Number(daily.value),weekly:Number(weekly.value),hour:Number(hour.value),proof:proof.checked},t('Gemt.'));
  });
}

function carePick(){
  var rows=list(S.care.apps);
  var d=KW.dialog({title:t('Vælg apps til automatisk pleje'),sub:t('Alt er slået fra, indtil du slår det til.'),body:[
    rows.length?rows.map(function(a){
      var what=[a.backup?t('Backup hver nat'):'',a.update==='auto'?t('Opdateres om natten'):a.update==='tell'?t('Siger til om nye udgaver'):''].filter(Boolean).join(' · ');
      return el('div',{class:'ap-item'},el('div',null,el('b',null,a.name),el('small',null,!a.eligible?careSay(a.why):what||t('Slået fra'))),
        a.eligible?button(t('Vælg'),null,function(){d.close();careDialog(a.id)}):null);
    }):el('p',{class:'muted'},t('Der er ingen apps, der kan passes endnu.'))]});
}

function careNight(n,first){
  var rows=list(n.results),bad=rows.filter(function(r){return !r.ok}).length;
  var head=rows.length===0?t('Intet at gøre'):!bad?t('Alt lykkedes'):bad===1?t('1 ting lykkedes ikke'):t('{0} ting lykkedes ikke',bad);
  if(!n.finished&&!(S.care.running&&first))head=t('Blev ikke færdig');
  var kind=bad?'warn':!n.finished?'unk':'ok';
  return el('details',{class:'ca-night',open:first&&bad>0},el('summary',null,KW.shape(kind),el('b',null,careWhen(n.started)),el('small',null,head)),
    el('ul',null,rows.map(function(r){
      return el('li',null,KW.shape(r.ok?'ok':'bad'),el('span',null,r.app?careName(r.app)+': ':'',careSay(r.text)));
    })));
}
function careSection(){
  var c=S.care;
  if(!c)return S.careErr&&!S.appsOld?KW.section(t('Automatisk pleje'),null,el('div',{class:'banner warn'},KW.shape('unk'),el('div',null,t('Vi ved ikke, hvordan plejen står: {0}',S.careErr)))):null;
  var apps=list(c.apps);
  if(!apps.length&&!c.enabled&&!list(c.orphans).length)return null;
  var names=function(test){return apps.filter(test).map(function(a){return a.name}).join(', ')};
  var head={action:c.enabled||list(c.orphans).length?button(t('Indstillinger'),'settings',careSettings):null};
  if(!c.enabled)return KW.section(t('Automatisk pleje'),head,
    el('p',{class:'ca-lead'},t('Slået fra. Kiosk Warden kan tage en backup af dine apps hver nat, sige til, når der er en ny udgave, og opdatere om natten.')),
    el('div',{class:'ca-acts'},button(t('Vælg apps'),'shield-check',carePick)));
  var copies=names(function(a){return a.eligible&&a.backup}),autos=names(function(a){return a.eligible&&a.update==='auto'});
  var lacking=names(function(a){return a.eligible&&a.backup&&(!a.last_good||!a.last_good.there)});
  var banners=[
    c.running?el('div',{class:'banner info'},KW.shape('act'),el('div',{role:'status'},el('b',null,t(c.running.what==='care-check'?'Der ses efter nye udgaver':'Plejen kører nu')),
      el('div',null,(c.running.app?careName(c.running.app)+': ':'')+careSay(c.running.step)))):null,
    c.blocked&&!c.running?el('div',{class:'banner info'},KW.shape('off'),el('div',null,t('Plejen venter: {0}.',careSay(c.blocked)))):null,
    c.timer!=='ok'?el('div',{class:'banner bad'},KW.shape('bad'),el('div',null,t('Natplanen kører ikke, så der tages ingen backups af sig selv. Åbn en app under Vælg apps, og tryk Gem.'))):null,
    lacking?el('div',{class:'banner warn'},KW.shape('warn'),el('div',null,t('Ingen god backup endnu af: {0}',lacking))):null,
    list(c.missing).length?el('div',{class:'banner warn'},KW.shape('warn'),el('div',null,t('Et sted er væk: {0}. Er drevet sat i?',list(c.missing).map(function(p){return p.name||p.id}).join(', ')))):null];
  var nights=list(c.nights);
  return KW.section(t('Automatisk pleje'),head,
    el('p',{class:'ca-lead'},[c.late?t('En nat mangler. Den tages, så snart der er ro.'):c.next?t('Næste gang: {0}.',careWhen(c.next)):'',
      copies?t('Backup hver nat: {0}.',copies):'',autos?t('Opdateres om natten: {0}.',autos):''].filter(Boolean).join(' ')),
    banners,
    el('div',{class:'ca-acts'},button(t('Vælg apps'),'shield-check',carePick),
      button(t('Kør nu'),'player-play',function(){ask({title:t('Kør plejen nu?'),text:t('Apps med backup stopper kort, en ad gangen. Apps, der opdateres om natten, opdateres også nu.'),button:t('Kør nu')}).then(function(y){if(y)careStart('run',t('Startet. Du kan følge med her på siden.'))})},'',!!c.running||!!c.blocked),
      button(t('Se efter nye udgaver'),'refresh',function(){careStart('check',t('Startet. Du kan følge med her på siden.'))},'',!!c.running||!!c.blocked)),
    nights.length?nights.map(function(n,i){return careNight(n,i===0)}):el('p',{class:'muted'},t('Der er ikke kørt nogen nat endnu.')));
}
function care(){KW.region($('apCare'),[S.care,S.careErr,S.appsOld],careSection)}
"""

EN = {
    "ukendt tidspunkt": "unknown time",
    "Ny udgave klar": "New version ready",
    "Ingen god backup endnu": "No good backup yet",
    "Sidste gode backup kan ikke findes": "The last good backup cannot be found",
    "Sidste gode backup: {0}": "Last good backup: {0}",
    "Sidste forsøg lykkedes ikke": "The last attempt did not succeed",
    "Automatisk pleje": "Automatic care",
    "Automatisk pleje af {0}": "Automatic care of {0}",
    "Luk": "Close",
    "Backup hver nat": "Backup every night",
    "Gør ingenting": "Do nothing",
    "Kiosk Warden ser ikke efter nye udgaver.": "Kiosk Warden does not look for new versions.",
    "Sig til, når der er en ny": "Tell me when there is a new one",
    "Der bliver kun set efter. Intet hentes.": "It only looks. Nothing is downloaded.",
    "Opdatér om natten": "Update at night",
    "Der tages altid en backup først. Bliver den nye udgave ikke ved med at køre, kommer den gamle tilbage.":
        "A backup is always taken first. If the new version does not keep running, the old one comes back.",
    "Nye udgaver": "New versions",
    "Sidste gode backup": "Last good backup",
    "Der er ingen endnu.": "There is none yet.",
    "Backuppen fra {0} kan ikke findes. Er drevet sat i?": "The backup from {0} cannot be found. Is the drive connected?",
    "{0}, {1} på {2} og en ekstra backup": "{0}, {1} on {2} and an extra backup",
    "{0}, {1} på {2}": "{0}, {1} on {2}",
    "Sidste forsøg": "Last attempt",
    "Sidst set efter": "Last looked",
    "Vi ved ikke, om der er en ny udgave.": "We do not know whether there is a new version.",
    "Ingen ny udgave": "No new version",
    "Læseprøve": "Read test",
    "Henter backupperne…": "Loading the backups…",
    "Gem": "Save",
    "Annullér": "Cancel",
    "Appen stopper kort, mens backuppen tages. Dine egne filer i delte mapper er ikke med.":
        "The app stops briefly while the backup is made. Your own files in shared folders are not included.",
    "Backups fra natten": "Backups from the night",
    "Gemt.": "Saved.",
    "Der er ingen backups endnu.": "There are no backups yet.",
    "Gendan": "Restore",
    "Gendan {0}?": "Restore {0}?",
    "Appen stoppes et øjeblik, og dens data skiftes ud med backuppen fra {0}. Det, der er sket siden, går tabt.":
        "The app is stopped for a moment and its data is replaced with the backup from {0}. What happened since is lost.",
    "Ja, gendan backuppen": "Yes, restore the backup",
    "Samme drev som appen": "Same drive as the app",
    "Ingen": "None",
    "Indstillinger": "Settings",
    "Indstillinger for plejen": "Settings for automatic care",
    "Gælder alle apps, der passes automatisk.": "Applies to all apps that are cared for automatically.",
    "Hvor skal backupperne ligge?": "Where should the backups be kept?",
    "En backup på samme drev som appen hjælper ikke, hvis det drev går i stykker.":
        "A backup on the same drive as the app does not help if that drive breaks.",
    "Ekstra backup på et andet drev": "Extra backup on another drive",
    "Gem en backup pr. dag i": "Keep one backup a day for",
    "dage": "days",
    "Og en pr. uge i": "And one a week for",
    "uger": "weeks",
    "Start klokken": "Start at",
    "Læseprøve hver måned": "Read test every month",
    "Den nyeste backup læses igennem, så det vises, hvis den er ødelagt. Der gendannes ikke noget på prøve.":
        "The newest backup is read through, so it shows if it is damaged. Nothing is restored as a trial.",
    "Backups fra fjernede apps": "Backups from removed apps",
    "{0} på {1}, {2}": "{0} on {1}, {2}",
    "Slet for altid": "Delete for good",
    "Slet backupperne af {0} for altid?": "Delete the backups of {0} for good?",
    "Dataene kan ikke hentes tilbage bagefter.": "The data cannot be brought back afterwards.",
    "Ja, slet dataene": "Yes, delete the data",
    "Dataene er slettet.": "The data has been deleted.",
    "Vælg apps til automatisk pleje": "Choose apps for automatic care",
    "Alt er slået fra, indtil du slår det til.": "Everything is off until you turn it on.",
    "Opdateres om natten": "Updated at night",
    "Siger til om nye udgaver": "Tells about new versions",
    "Slået fra": "Turned off",
    "Vælg": "Choose",
    "Der er ingen apps, der kan passes endnu.": "There are no apps that can be cared for yet.",
    "Intet at gøre": "Nothing to do",
    "Alt lykkedes": "Everything succeeded",
    "1 ting lykkedes ikke": "1 thing did not succeed",
    "{0} ting lykkedes ikke": "{0} things did not succeed",
    "Blev ikke færdig": "Did not finish",
    "Vi ved ikke, hvordan plejen står: {0}": "We do not know how automatic care stands: {0}",
    "Slået fra. Kiosk Warden kan tage en backup af dine apps hver nat, sige til, når der er en ny udgave, og opdatere om natten.":
        "Turned off. Kiosk Warden can back up your apps every night, tell you when there is a new version, and update at night.",
    "Vælg apps": "Choose apps",
    "Der ses efter nye udgaver": "Looking for new versions",
    "Plejen kører nu": "Automatic care is running",
    "Plejen venter: {0}.": "Automatic care is waiting: {0}.",
    "Natplanen kører ikke, så der tages ingen backups af sig selv. Åbn en app under Vælg apps, og tryk Gem.":
        "The nightly schedule is not running, so no backups are made by themselves. Open an app under Choose apps, and press Save.",
    "Ingen god backup endnu af: {0}": "No good backup yet of: {0}",
    "Et sted er væk: {0}. Er drevet sat i?": "A place is missing: {0}. Is the drive connected?",
    "En nat mangler. Den tages, så snart der er ro.": "A night is missing. It is made up as soon as things are calm.",
    "Næste gang: {0}.": "Next time: {0}.",
    "Backup hver nat: {0}.": "Backup every night: {0}.",
    "Opdateres om natten: {0}.": "Updated at night: {0}.",
    "Kør nu": "Run now",
    "Kør plejen nu?": "Run automatic care now?",
    "Apps med backup stopper kort, en ad gangen. Apps, der opdateres om natten, opdateres også nu.":
        "Apps with backups stop briefly, one at a time. Apps that are updated at night are updated now too.",
    "Startet. Du kan følge med her på siden.": "Started. You can follow it on this page.",
    "Se efter nye udgaver": "Look for new versions",
    "Der er ikke kørt nogen nat endnu.": "No night has run yet.",
    # what the helper wrote about a night
    "Backup gemt på {0}": "Backup saved on {0}",
    "Backup gemt på {0} og {1}": "Backup saved on {0} and {1}",
    "Backup gemt på {0}, men den ekstra backup lykkedes ikke: {1}": "Backup saved on {0}, but the extra backup did not succeed: {1}",
    "{0} er det samme drev som {1}": "{0} is the same drive as {1}",
    "Ingen backup: {0}": "No backup made: {0}",
    "Ikke opdateret, fordi der ikke kunne tages en backup først": "Not updated, because a backup could not be made first",
    "Ikke opdateret: appen kører ikke, så en ny udgave kan ikke afprøves": "Not updated: the app is not running, so a new version cannot be tried",
    "Ikke opdateret: der er ikke ledig hukommelse ud over reservens plads": "Not updated: there is no free memory beyond the standby's share",
    "Opdateret og kører": "Updated and running",
    "Opdateringen blev ikke gennemført: {0}": "The update was not completed: {0}",
    "Den nye udgave virkede ikke sidst og prøves ikke igen. Opdatér selv, hvis du vil.":
        "The new version did not work last time and is not tried again. Update it yourself if you want to.",
    "Der er en ny udgave klar": "There is a new version ready",
    "Sprunget over: en anden opgave kørte": "Skipped: another task was running",
    "Sprunget over: appen var i gang med noget andet": "Skipped: the app was busy with something else",
    "Sprunget over: der skal først ryddes op efter en afbrudt kørsel": "Skipped: an interrupted run has to be cleaned up first",
    "Stoppet, fordi reserven skal bruge maskinen. Resten tages, når reserven er i ro igen.":
        "Stopped, because the standby needs the machine. The rest is done when the standby is quiet again.",
    "Uventet fejl. Se jobbets log.": "Unexpected error. See the job's log.",
    "Backuppen kunne læses igennem og er uændret": "The backup could be read through and is unchanged",
    "Backuppen kunne læses igennem": "The backup could be read through",
    "Backuppen på {0} kunne ikke læses: {1}": "The backup on {0} could not be read: {1}",
    "Backuppen er ændret eller beskadiget": "The backup has been changed or is damaged",
    "Backuppen er ændret eller beskadiget. Vælg en anden.": "The backup has been changed or is damaged. Choose another.",
    "Backuppen kan ikke læses": "The backup cannot be read",
    "Docker svarer ikke": "Docker does not answer",
    "Kilden svarede ikke med en udgave": "The source did not answer with a version",
    "Kilden siger, at der er spurgt for tit": "The source says it was asked too often",
    "Backuppen blev ikke magen til originalen": "The backup did not turn out identical to the original",
    "Backuppen kunne ikke skrives": "The backup could not be written",
    "Disken blev fuld under kopieringen": "The disk filled up while copying",
    "Der ligger allerede en anden fil med samme navn": "Another file with the same name is already there",
    "Der kom ingen ny sikkerhedskopi": "No new backup came out of it",
    "Stedet {0} kan ikke læses": "The place {0} cannot be read",
    "Det kan ikke ses, om der er en nyere udgave": "It cannot be seen whether there is a newer version",
    "Kilden siger, at der er spurgt for tit. Der prøves igen i morgen.": "The source says it was asked too often. It is tried again tomorrow.",
    "Appen er låst til en bestemt udgave": "The app is locked to one particular version",
    "Appen har ingen container at sammenligne med": "The app has no container to compare with",
    "Ser efter en ny udgave": "Looking for a new version",
    "Læser backuppen igennem": "Reading the backup through",
    "Henter backuppen frem": "Fetching the backup",
    "Ikke alt lykkedes. Se Automatisk pleje.": "Not everything succeeded. See Automatic care.",
}
# why a backup or an update was refused: the words the apps already have
for _words in (api_areas.EN, api_apps.EN):
    EN.update({k: v for k, v in _words.items() if k not in EN})
