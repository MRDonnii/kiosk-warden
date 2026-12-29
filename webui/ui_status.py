"""The one sentence about the house: what is wrong, or that nothing is. Home, Overblik, the lamp in
the lighthouse and the pill in a window's title bar all say it from here.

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
  f.run=res&&res.run;
  f.dockerSetUp=ok&&!(sv.docker&&sv.docker.installed===false);
  f.apps=f.dockerSetUp?list(sv.apps):[];
  f.failed=[];f.failedServices=0;
  if(ok){
    var name=function(id){var a=f.apps.filter(function(x){return x.id===id})[0];return a?a.name||a.id:id};
    f.apps.forEach(function(a){
      var code=/\((\d+)\)/.exec(String(a.status||''));
      if(a.state==='dead'||a.state==='restarting'||(a.state==='exited'&&code&&['0','137','143'].indexOf(code[1])<0)||(a.mode==='always'&&a.state&&a.state!=='running'))f.failed.push(a.name||a.id);
    });
    list(sv.services).concat(list(sv.user_services)).forEach(function(s){if(s.active==='failed'){f.failed.push(s.name||s.unit);f.failedServices++}});
    list(sv.jobs).forEach(function(j){if(j.state==='failed'&&!seen[j.id]&&f.failed.indexOf(name(j.app))<0)f.failed.push(name(j.app))});
  }
  return f;
}

function link(href,text,cls){return el('a',{class:'btn big '+(cls||''),href:href},text)}

function sentence(f){
  var res=f.res,main=f.main,ov=f.ov,sv=f.sv;
  if(res&&res.danger)return ['bad',t('Stop reserven nu'),t('Hovedserveren svarer, mens reserven kører. De to må ikke arbejde oven i hinanden.'),[link('/reserve',t('Gå til Reserve'),'primary danger')]];
  if(f.run&&f.run.state==='running'){
    var now=list(f.run.steps).filter(function(s){return s.state==='running'})[0];
    return ['act',t(VERB[f.run.what]||'Reserven arbejder'),now?t('Lige nu: {0}',t(now.name)):'',[link('/reserve',t('Følg med'),'primary')]];
  }
  if(f.run&&(f.run.state==='failed'||f.run.state==='interrupted'))return ['warn',t('Reservens seneste handling gik ikke igennem'),t(f.run.error||'Se, hvor den stoppede.'),[link('/reserve',t('Se reserven'),'primary')]];
  if(f.screenFault)return ['bad',t('Skærmen har en fejl'),ov.chrome===false?t('Browseren kører ikke.'):t('Siden på skærmen svarer ikke, som den skal.'),[link('/control',t('Find fejlen'),'primary')]];
  if(main&&main.state==='down'&&f.running.length)return ['act',t('Reserven har taget over'),t('Hovedserveren er væk, og denne maskine kører i stedet. Giv tilbage, før hovedserveren starter igen.'),[link('/reserve',t('Se reserven'),'primary')]];
  if(main&&main.state==='down')return ['bad',t('Hovedserveren svarer ikke'),main.since?t('Den holdt op med at svare {0}. Reserven tager først over, når du trykker.',KW.ago(main.since)):t('Reserven tager først over, når du trykker.'),[link('/reserve',t('Se reserven'),'primary')]];
  if(main&&main.state==='unknown')return ['unk',t('Vi ved ikke, om hovedserveren kører'),t('Vagtposten, der holder øje med den, har ikke meldt noget for nylig. Skærmen her kører som normalt.'),[link('/reserve',t('Se reserven'))]];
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

/* The lighthouse: warm = fine, amber = needs attention, red = the main server is gone or two run at once,
   dim = we do not know. "Fine" is only said on a fresh answer. */
function lamp(d){
  var f=facts(d),s=d.overview?sentence(f):['unk',t('Vi ved ikke, om alt kører'),d.error||t('Kiosk Warden svarer ikke lige nu.'),[]];
  if(d.overview&&d.error&&s[0]==='ok')s=['unk',t('Vi ved ikke, om alt kører'),d.error,[]];
  var gone=f.res&&(f.res.danger||f.main&&f.main.state==='down');
  var colour=gone?'red':s[0]==='ok'?'warm':s[0]==='unk'?'dim':'amber';
  return {lamp:colour,facts:f,sentence:s};
}
KW.status={VERB:VERB,list:list,facts:facts,sentence:sentence,lamp:lamp};
})();
"""

EN = {
    'Reserven arbejder': 'The standby is working',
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
