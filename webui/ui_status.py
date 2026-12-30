"""The one sentence about the house: what is wrong, or that nothing is. Home, Overblik, the tinted sheet
behind the pages and the pill in a window's title bar all say it from here.

KW.status.facts(data) reads what KW.store fetched; KW.status.sentence(facts) gives
[kind, title, text, actions]; KW.status.lamp(data) gives {lamp, facts, sentence}."""

JS = r"""
(function(){
'use strict';
var KW=window.KW,t=KW.t,el=KW.el;
var VERB={takeover:'Reserven overtager',giveback:'Reserven giver tilbage',test:'Reserven afprøves'};
var list=function(v){return Array.isArray(v)?v:[]};

/* ---------- what the data says ---------- */
function facts(d){
  var seen={};try{seen=JSON.parse(localStorage.getItem('kw-srv-seen')||'{}')||{}}catch(e){}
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
  /* every app and container; null until it has been read */
  f.all=f.dockerSetUp&&d.apps?list(d.apps):null;
  f.appsUnread=!!(f.dockerSetUp&&d.appsErr&&!sv.helper_old);
  f.failed=[];f.failedServices=0;
  if(ok){
    var name=function(id){var a=f.apps.filter(function(x){return x.id===id})[0];return a?a.name||a.id:id};
    f.apps.forEach(function(a){
      var code=/\((\d+)\)/.exec(String(a.status||''));
      if(a.state==='dead'||a.state==='restarting'||(a.state==='exited'&&code&&['0','137','143'].indexOf(code[1])<0)||(a.mode==='always'&&a.state&&a.state!=='running'&&a.state!=='unknown'))f.failed.push(a.name||a.id);
    });
    list(sv.services).concat(list(sv.user_services)).forEach(function(s){if(s.active==='failed'){f.failed.push(KW.say(s.name||s.unit));f.failedServices++}});
    var working=list(sv.jobs).filter(function(j){return j.state==='running'||j.state==='queued'}).map(function(j){return j.app});
    /* an app of several containers that only runs in part is as broken as a single one */
    list(f.all).forEach(function(a){
      if(a.kind==='stack'&&!a.job&&working.indexOf(a.id)<0&&['partial','restarting','missing'].indexOf(a.state)>=0)f.failed.push(a.name||a.id);
    });
    list(sv.jobs).forEach(function(j){if(j.state==='failed'&&j.app!=='disk-kw:care'&&!seen[j.id]&&f.failed.indexOf(name(j.app))<0)f.failed.push(name(j.app))});
  }
  /* what the page Servere watches, and the automatic care of apps */
  var away=f.ov.servers&&f.ov.servers.watching?f.ov.servers:{};
  f.away=list(away.own_down);f.awayUnknown=list(away.own_unknown);
  f.care=f.ov.care&&f.ov.care.enabled?list(f.ov.care.wrong):[];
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
  var wrong=f.failed.concat(f.away.map(function(n){return t('{0} svarer ikke',n)}),f.care.map(function(n){return t('den automatiske pleje af {0}',n)}));
  if(wrong.length)return ['warn',wrong.length===1?t('1 ting kræver noget af dig'):t('{0} ting kræver noget af dig',wrong.length),wrong.join(', '),[
    !f.failed.length?f.away.length?link('/servers',t('Se servere'),'primary'):link('/store#mine',t('Se apps'),'primary'):f.failedServices===f.failed.length?link('/machine#srv-services',t('Se tjenester'),'primary'):link('/apps',t('Se apps'),'primary')]];
  if(!f.ov.health||(f.ov.health!=='ON'&&f.screen!=='off'))return ['unk',t('Vi ved ikke, om alt kører'),t('Der er ikke kommet en frisk melding fra skærmen endnu.'),[]];
  if(sv&&!sv.ok&&!sv.setup&&!sv.updating)return ['unk',t('Vi ved ikke, om alt kører'),t('Apps og tjenester svarer ikke lige nu: {0}',t(sv.error||'')),[link('/machine',t('Se maskinen'))]];
  if(sv&&sv.ok&&sv.helper_old)return ['act',t('Serverdelen venter på en opdatering'),t('Alt kører videre imens, men nye funktioner virker først, når den er opdateret.'),[link('/updates',t('Gå til Opdateringer'),'primary')]];
  if(f.appsUnread)return ['unk',t('Vi ved ikke, om alt kører'),t('Appene kan ikke læses lige nu.'),[link('/apps',t('Se apps'))]];
  if(f.awayUnknown.length)return ['unk',t('Vi ved ikke, om alt kører'),t('Det kan ikke ses lige nu for: {0}.',f.awayUnknown.join(', ')),[link('/servers',t('Se servere'))]];
  var parts=[f.screen==='off'?t('Skærmen er slukket'):f.screen==='on'?t('Skærmen er tændt'):t('Skærmsiden virker')];
  if(main&&main.state==='up')parts.push(t('hovedserveren svarer'));
  if(res&&res.ready===true)parts.push(t('reserven kan tage over'));
  var text=parts.length>1?parts.slice(0,-1).join(', ')+' '+t('og')+' '+parts[parts.length-1]:parts[0];
  var title=res||f.apps.length?t('Alt kører, som det skal'):f.screen==='off'?t('Skærmen er slukket, og alt er i orden'):t('Skærmen kører, som den skal');
  if(parts.length===1&&f.screen==='off')text=t('Tryk på kontakten herunder for at tænde den');
  else if(parts.length===1&&f.screen==='on'&&f.profile)text=t('Den viser {0}',f.profile);
  return ['ok',title,text+'.',[]];
}

/* The tinted sheet and the status line follow one set of rules.
   red: the main server is down, two run at once, the reserve stopped with a restart, or it is held and nothing runs
   amber: it is coming back, its services are dead, or anything else that needs a look
   dim: we do not know. "Fine" is only said on a fresh answer. */
var known=null; /* what was last known of the reserve: a machine that stops answering must not make the danger disappear */
function lamp(d){
  var sv=d.server,f=facts(d);
  if(sv&&(sv.ok||sv.setup))known=f.res;
  var old=sv&&!sv.ok&&!sv.setup?known:null,res=f.res||old;
  var danger=!!(res&&res.danger)&&!KW.returning(res);
  var down=!!(res&&res.main&&res.main.state==='down');
  var s=d.overview?sentence(f):['unk',t('Vi ved ikke, om alt kører'),d.error||t('Kiosk Warden svarer ikke lige nu.'),[]];
  if(d.overview&&d.error&&s[0]==='ok')s=['unk',t('Vi ved ikke, om alt kører'),d.error,[]];
  if(danger&&(old||!d.overview))s=['bad',t('Stop reserven nu'),t('Hovedserveren svarer, mens reserven kører. De to må ikke arbejde oven i hinanden.'),[link('/reserve',t('Gå til Reserve'),'primary danger')]];
  else if(old&&down)s=['bad',t('Hovedserveren svarer ikke'),t('Det er det seneste, vi så. Maskinen svarer ikke lige nu.'),[link('/reserve',t('Se reserven'),'primary')]];
  var busy=!!(f.run&&f.run.state==='running');
  var dropped=f.dropped&&!busy&&!(f.run&&f.run.what==='giveback');
  var empty=!!(f.res&&f.res.hold)&&!busy&&!f.running.length&&!f.unread.length;
  var colour=danger||down||dropped||empty?'red':s[0]==='ok'?'warm':s[0]==='unk'?'dim':'amber';
  var kind=colour==='red'?'bad':colour==='warm'?'ok':colour==='dim'?'unk':s[0]==='act'?'act':'warn';
  return {lamp:colour,kind:kind,facts:f,sentence:s,reserve:res,danger:danger};
}
KW.status={VERB:VERB,list:list,facts:facts,sentence:sentence,lamp:lamp};
})();
"""

EN = {
    "{0} svarer ikke": "{0} does not answer", "den automatiske pleje af {0}": "the automatic care of {0}", "Se servere": "See servers",
    "Det kan ikke ses lige nu for: {0}.": "It cannot be seen right now for: {0}.",
    'Reserven arbejder': 'The standby is working',
    'Appene kan ikke læses lige nu.': 'The apps cannot be read right now.',
    "Vi ved ikke, om reserven kører": "We do not know whether the standby is running", "Det kan ikke læses lige nu for: {0}.": "It cannot be read right now for: {0}.",
    "Reserven stoppede, da maskinen genstartede": "The standby stopped when this machine restarted",
    "Den starter ikke igen af sig selv. Du skal selv overtage igen.": "It does not start again by itself. You have to take over again.",
    "Reserven er holdt, men intet kører her": "The standby is held, but nothing is running here",
    "Hovedserveren må starte sine egne igen.": "The main server may start its own again.",
    "Hovedserveren er ved at komme tilbage": "The main server is coming back", 
    "Den henter selv tingene om lidt, så lad reserven køre.": "It takes things back by itself in a moment, so let the standby run.",
    "Reserven er holdt": "The standby is held", "Den bliver ved med at køre her, også når hovedserveren kommer igen.": "It keeps running here, also when the main server comes back.",
    "Reserven kører, men ikke alt virker": "The standby is running, but not everything works",
    "Hovedserveren svarer, men dens tjenester er døde": "The main server answers, but its services are dead", "hovedserveren": "the main server",
    "Ingen af dem har svaret siden {0}. Sluk {1} på knappen, så låses Overtag op.": "None of them has answered since {0}. Switch off {1} with its button to unlock Take over.",
    "Hovedserveren svarer ikke lige nu": "The main server is not answering right now",
    "Det kan være netværket eller en genstart. Reserven tager først over, når du trykker.": "It may be the network or a restart. The standby only takes over when you press.",
    "Apps kan ikke startes eller stoppes lige nu.": "Apps cannot be started or stopped right now.",
        "Hovedserveren svarer, mens reserven kører. De to må ikke arbejde oven i hinanden.": "The main server is answering while the standby runs. The two must not work on top of each other.",
    "Det er det seneste, vi så. Maskinen svarer ikke lige nu.": "This is the latest we saw. The machine is not answering right now.",
    'Stop reserven nu': 'Stop the standby now',
    'Hovedserveren svarer, mens reserven kører. De to må ikke arbejde oven i hinanden.': 'The main server is answering while the standby runs. The two must not work on top of each other.',
    'Tryk på kontakten herunder for at tænde den': 'Use the switch below to turn it on',
    'Den viser {0}': 'It shows {0}',
    'Lige nu: {0}': 'Right now: {0}',
    'Følg med': 'Follow along',
    'Reservens seneste handling gik ikke igennem': "The standby's last action did not complete",
    'Se, hvor den stoppede.': 'See where it stopped.',
    'Se reserven': 'See the standby',
    'Skærmen har en fejl': 'The screen has a fault',
    'Browseren kører ikke.': 'The browser is not running.',
    'Siden på skærmen svarer ikke, som den skal.': 'The page on the screen is not responding properly.',
    'Find fejlen': 'Find the fault',
    'Reserven har taget over': 'The standby has taken over',
    'Hovedserveren er væk, og denne maskine kører i stedet. Giv tilbage, før hovedserveren starter igen.': 'The main server is gone and this machine is running instead. Hand back before the main server starts again.',
    'Hovedserveren svarer ikke': 'The main server is not answering',
    'Den holdt op med at svare {0}. Reserven tager først over, når du trykker.': 'It stopped answering {0}. The standby only takes over when you press.',
    'Reserven tager først over, når du trykker.': 'The standby only takes over when you press.',
    'Vi ved ikke, om hovedserveren kører': 'We do not know whether the main server is running',
    'Vagtposten, der holder øje med den, har ikke meldt noget for nylig. Skærmen her kører som normalt.': 'The watcher that keeps an eye on it has not reported recently. The screen here runs as normal.',
    'Reserven er ikke klar': 'The standby is not ready',
    'Alt kører lige nu, men reserven kan ikke tage helt over, hvis hovedserveren går ned.': 'Everything runs now, but the standby cannot fully take over if the main server goes down.',
    'Se hvad der mangler': 'See what is missing',
    '1 ting kræver noget af dig': '1 thing needs you',
    '{0} ting kræver noget af dig': '{0} things need you',
    'Se apps': 'See apps',
    'Se tjenester': 'See services',
    'Vi ved ikke, om alt kører': 'We do not know whether everything runs',
    'Der er ikke kommet en frisk melding fra skærmen endnu.': 'No fresh report has come from the screen yet.',
    'Apps og tjenester svarer ikke lige nu: {0}': 'Apps and services are not answering right now: {0}',
    'Se maskinen': 'See the machine',
    'Serverdelen venter på en opdatering': 'The server part is waiting for an update',
    'Alt kører videre imens, men nye funktioner virker først, når den er opdateret.': 'Everything keeps running meanwhile, but new features only work once it is updated.',
    'Gå til Opdateringer': 'Go to Updates',
    'Skærmen er slukket': 'The screen is off',
    'Skærmen er tændt': 'The screen is on',
    'Skærmsiden virker': 'The screen page works',
    'hovedserveren svarer': 'the main server is answering',
    'reserven kan tage over': 'the standby can take over',
    'og': 'and',
    'Alt kører, som det skal': 'Everything runs as it should',
    'Skærmen er slukket, og alt er i orden': 'The screen is off and all is well',
    'Skærmen kører, som den skal': 'The screen runs as it should',
    "Kiosk Warden svarer ikke lige nu.": "Kiosk Warden is not answering right now.",
}
