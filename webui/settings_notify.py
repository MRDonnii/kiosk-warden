"""The "Besked på telefonen" part of Indstillinger. page_settings puts CSS, JS, EN and SEARCH in with its own."""
import api_notify
from ui_base import esc

SEARCH = [("/settings#besked", "Besked på telefonen", "besked beskeder telefon pushover ntfy alarm notifikation mobil")]


def render():
    return ('<section class="sec"><div class="sec-h"><h2>' + esc("Besked på telefonen") + '</h2></div>'
            '<p class="muted nt-lead">Kiosk skriver til din telefon, når noget vigtigt går galt, og igen, når det er godt. '
            'Der sendes intet, før du selv slår det til.</p></section>'
            '<div id="ntBox"><div id="ntState"><p class="muted">Henter indstillingerne…</p></div><div id="ntPhone"></div>'
            '<div id="ntKinds"></div><div id="ntQuiet"></div></div>'
            '<p class="hint nt-foot">Er Kiosk selv slukket eller uden strøm, kan den ikke sende noget.</p>')


CSS = r"""
.nt-lead{max-width:60ch}
.nt-head{display:flex;align-items:center;gap:14px;background:var(--panel);border-radius:var(--r-card);padding:14px 16px;margin-bottom:28px}
.nt-head>div{flex:1;min-width:0}
.nt-head b{display:block}
.nt-head .state{align-items:flex-start;margin-top:4px;color:var(--ink2);font-size:13.5px}
.nt-head .state .shape{margin-top:4px}
.nt-services{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.nt-services .choice{margin:0}
.nt-services .choice b{display:block}
.nt-fields{max-width:520px}
.nt-fields label{display:block;font-weight:650;font-size:13.5px;margin:12px 0 4px}
.nt-fields .field{max-width:none}
.nt-saved{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:12px}
.nt-go{margin-top:16px}
.nt-result{scroll-margin-bottom:110px}
.nt-result:not(:empty){margin-top:12px}
.nt-result .msg{margin:0}
.nt-row b{display:block}
.nt-row small{display:block;color:var(--ink2);font-size:13.5px}
.nt-row .state{font-size:13.5px;margin-top:4px;align-items:flex-start}
.nt-row .state .shape{margin-top:4px}
.nt-times{display:flex;gap:16px;flex-wrap:wrap}
.nt-times label{display:flex;align-items:center;gap:8px;font-weight:600}
.nt-times .field{width:130px}
.nt-foot{margin-top:0}
@media (max-width:520px){.nt-services{grid-template-columns:minmax(0,1fr)}}
@media (max-width:860px){.nt-fields .field,.nt-times .field{min-height:44px;font-size:16px}.nt-fields .field{max-width:none}}
"""

JS = r"""
(function(){
var box=document.getElementById('ntBox');
if(!box)return;
var data=null,timer=0,pick='',busy=false,result=null;
var KINDS={
  main:['Hovedserveren er væk','Den svarer ikke, eller dens tjenester gør ikke.'],
  standby:['Reserven har overtaget','Reserven kører, stopper igen, eller en overtagelse mislykkes.'],
  ready:['Reserven er ikke klar','Noget mangler, eller kopien er blevet for gammel.'],
  servers:['En maskine på siden Servere svarer ikke','Kræver, at der bliver holdt øje på siden Servere.'],
  care:['Automatisk pleje af apps','En backup eller opdatering lykkedes ikke, en app er opdateret, eller en ny udgave er klar.'],
  power:['Maskinen har været uden strøm','Du får det at vide, når den er startet igen.'],
  login:['Forkerte forsøg på at logge ind','Nogen har skrevet forkert så mange gange, at adgangen blev spærret.'],
  apps:['En app er nede','Noget, der skulle køre, har været nede i mere end 5 minutter.'],
  disks:['En disk er ved at fejle','Diskens eget helbredstjek melder fejl, eller den er meget varm.'],
  full:['Et drev er næsten fuldt','Der er snart ikke plads til mere.'],
  drive:['Et drev er forsvundet','Et drev, der er i brug, kan ikke ses.'],
  screen:['Skærmens side svarer ikke','Siden, kiosk-skærmen viser, har været væk i mere end 5 minutter.'],
  jobs:['En opgave mislykkedes','Fx en backup eller en anden fast opgave.']};
var $=function(id){return document.getElementById(id)};
var en=KW.lang==='en';
var say=function(pair){return pair?pair[en?1:0]:''};
var line=function(kind,text){return el('span',{class:'state'},KW.shape(kind),el('span',null,text))};
var problem=function(r){
  if(r&&r.error==='Ukendt handling')return t('Serverdelen på maskinen er for gammel til beskeder. Opdatér den først.');
  return t(r&&r.error||'Det lykkedes ikke.');
};
function sw(on,label,change){
  return el('button',{type:'button',class:'sw',role:'switch','aria-checked':on?'true':'false','aria-label':label,onclick:function(){
    if(busy)return;change(!on);
  }});
}
function send(spec){
  busy=true;
  return KW.post('/api/server/action',{do:'notify',verb:'set',spec:spec}).then(function(r){
    busy=false;
    if(!r.ok)throw new Error(problem(r));
    data=r;draw();return r;
  },function(e){busy=false;throw e});
}
function quick(spec,done){
  send(spec).then(function(){if(done)KW.toast(done)},function(e){KW.toast(e.message,'bad');load()});
}
function status(){
  var d=data;
  if(!d.enabled)return [d.service&&d[d.service].set?'off':'unk',d.service&&d[d.service].set?t('Slået fra. Der sendes ingen beskeder.'):t('Indsæt først dine nøgler herunder, og slå så beskeder til.')];
  if(d.stale)return ['bad',d.checked?t('Der bliver ikke holdt øje lige nu. Sidst tjekket {0}.',KW.ago(d.checked)):t('Der bliver ikke holdt øje lige nu. Slå fra og til igen.')];
  if(d.error)return ['warn',t('Den seneste besked kom ikke af sted: {0} Der prøves igen.',t(d.error.text,d.error.arg))];
  if(!d.checked)return ['unk',t('Slået til. Den første kontrol kommer om lidt.')];
  var text=t('Holder øje. Sidst tjekket {0}.',KW.ago(d.checked));
  if(d.sent_at)text+=' '+t('Seneste besked sendt {0}.',KW.ago(d.sent_at));
  if(d.waiting)text+=' '+t('Beskeder, der venter: {0}.',d.waiting);
  return ['ok',text];
}
function drawState(){
  var s=status(),can=data.enabled||(data.service&&data[data.service].set);
  KW.region($('ntState'),[data.enabled,can,s],function(){
    var button=sw(data.enabled,t('Send besked til telefonen'),function(on){quick({enabled:on},on?t('Beskeder er slået til.'):t('Beskeder er slået fra.'))});
    if(!can)button.disabled=true;
    return el('div',{class:'nt-head'},el('div',null,el('b',null,t('Send besked til telefonen')),line(s[0],s[1])),button);
  });
}
function field(id,label,attrs){
  var input=el('input',Object.assign({class:'field',id:id,type:'password',autocomplete:'new-password',spellcheck:'false',maxlength:'300'},attrs||{}));
  return [el('label',{for:id},label),input];
}
function value(id){var n=$(id);return n?n.value.trim():''}
function spec(){
  var out={service:pick};
  if(pick==='pushover'){
    var user=value('ntUser'),token=value('ntToken');
    if(user||token)out.pushover={user:user,token:token};
  }else{
    var address=value('ntAddress'),secret=value('ntSecret');
    if(address||secret)out.ntfy={address:address,token:secret};
  }
  return out;
}
function showResult(ok,text){
  result={ok:ok,text:text};
  var n=$('ntResult');if(n){n.replaceChildren(el('div',{class:'msg '+(ok?'ok':'error')},text));n.scrollIntoView({block:'nearest'})}
}
function save(then,failed){
  var s=spec();
  if(!data[pick].set&&!s[pick]){showResult(false,t('Indsæt først nøglerne til den tjeneste, du har valgt, og tryk Gem.'));return}
  send(s).then(function(){
    ['ntUser','ntToken','ntAddress','ntSecret'].forEach(function(id){if($(id))$(id).value=''});
    then();
  },function(e){showResult(false,e.message);if(failed)failed()});
}
function test(button){
  button.disabled=true;showResult(true,t('Sender…'));
  var go=function(){
    KW.post('/api/server/action',{do:'notify',verb:'test'}).then(function(r){
      button.disabled=false;
      if(!r.ok){showResult(false,problem(r));return}
      showResult(r.sent,t(r.text,r.arg));
    },function(e){button.disabled=false;showResult(false,e.message)});
  };
  var s=spec();
  if(s[pick]||data.service!==pick){
    if(!data[pick].set&&!s[pick]){button.disabled=false;showResult(false,t('Indsæt først nøglerne til den tjeneste, du har valgt, og tryk Gem.'));return}
    save(function(){button.disabled=false;var again=$('ntTest');if(again){button=again;button.disabled=true}showResult(true,t('Sender…'));go()},function(){button.disabled=false});
  }else go();
}
function hardName(){
  var letters='abcdefghjkmnpqrstuvwxyz23456789',raw=new Uint8Array(20),name='kiosk-';
  crypto.getRandomValues(raw);
  raw.forEach(function(n){name+=letters.charAt(n%letters.length)});
  return name;
}
function saved(service,text){
  return el('div',{class:'nt-saved'},line('ok',text),el('button',{type:'button',class:'btn quiet',onclick:function(){
    KW.confirm({title:t('Glem nøglerne?'),text:t('De slettes fra maskinen, og beskeder gennem tjenesten holder op.'),button:t('Glem'),danger:true}).then(function(yes){
      if(yes)quick({forget:service},t('Nøglerne er slettet.'));
    });
  }},t('Glem')));
}
function drawPhone(){
  pick=pick||data.service||'pushover';
  KW.region($('ntPhone'),[pick,data.pushover,data.ntfy,data.service],function(){
    var choice=function(id,name,note){
      var radio=el('input',{type:'radio',name:'ntService',value:id});
      radio.checked=pick===id;
      radio.addEventListener('change',function(){pick=id;result=null;drawPhone();var n=document.querySelector('input[name=ntService][value='+id+']');if(n)n.focus()});
      return el('label',{class:'choice'},radio,el('span',null,el('b',null,name),el('small',null,note)));
    };
    var fields=el('div',{class:'nt-fields'});
    if(pick==='pushover'){
      KW.add(fields,el('p',{class:'hint'},t('Hent appen Pushover på telefonen. Din brugernøgle står på pushover.net. Vælg Create an Application der for at få programnøglen.')),
        field('ntUser',t('Brugernøgle (User Key)'),{placeholder:data.pushover.set?t('Indsæt kun for at skifte'):''}),
        field('ntToken',t('Programnøgle (API Token)'),{placeholder:data.pushover.set?t('Indsæt kun for at skifte'):''}),
        data.pushover.set?saved('pushover',data.pushover.tail?t('Gemt, slutter på …{0}',data.pushover.tail):t('Gemt.')):null);
    }else{
      var address=field('ntAddress',t('Emnenavn eller adresse'),{type:'text',autocomplete:'off',placeholder:data.ntfy.set?t('Skriv kun for at skifte'):t('fx https://ntfy.sh/et-svært-navn')});
      KW.add(fields,el('p',{class:'hint'},t('Alle, der kender emnenavnet, kan læse beskederne. Vælg et, ingen kan gætte, og følg det samme navn i ntfy-appen.')),
        address,
        el('div',{class:'actions nt-go'},el('button',{type:'button',class:'btn quiet',onclick:function(){address[1].value=hardName()}},t('Find på et svært navn'))),
        field('ntSecret',t('Adgangsnøgle (kun hvis serveren kræver det)'),{placeholder:data.ntfy.token?t('Indsæt kun for at skifte'):''}),
        data.ntfy.set?saved('ntfy',data.ntfy.tail?t('Gemt. Emnet på {0} slutter på …{1}',data.ntfy.server,data.ntfy.tail):t('Gemt. Serveren er {0}.',data.ntfy.server)):null);
    }
    var testing=el('button',{type:'button',class:'btn',id:'ntTest'},KW.icon('bell'),el('span',null,t('Send en prøve')));
    testing.addEventListener('click',function(){test(testing)});
    fields.addEventListener('keydown',function(e){if(e.key==='Enter'&&e.target.tagName==='INPUT'){e.preventDefault();save(function(){KW.toast(t('Gemt.'))})}});
    var out=el('div',{class:'nt-result',id:'ntResult','aria-live':'polite'});
    if(result)out.appendChild(el('div',{class:'msg '+(result.ok?'ok':'error')},result.text));
    return KW.section(t('Telefonen'),null,
      el('div',{class:'nt-services',role:'radiogroup','aria-label':t('Tjeneste')},
        choice('pushover','Pushover',t('Anbefalet. Appen koster et engangsbeløb.')),
        choice('ntfy','ntfy',t('Gratis. Med ntfy.sh eller din egen server.'))),
      fields,
      el('div',{class:'actions nt-go'},el('button',{type:'button',class:'btn primary',onclick:function(){result=null;save(function(){showResult(true,t('Gemt.'))})}},t('Gem')),testing),
      out);
  });
}
function drawKinds(){
  KW.region($('ntKinds'),[data.enabled,data.checked===null,data.kinds],function(){
    return KW.section(t('Hvad vil du have besked om?'),null,el('ul',{class:'rows'},data.kinds.map(function(k){
      var words=KINDS[k.id];
      if(!words)return null;
      var state=null;
      if(data.enabled&&k.on){
        if(k.state==='bad')state=line('bad',t('Problem nu: {0}',k.problems.map(say).join(' · ')));
        else if(k.state==='ok')state=line('ok',t('I orden'));
        else if(k.state==='none')state=line('off',say(k.note));
        else if(k.state==='unknown')state=line('unk',say(k.note)||t('Ved ikke lige nu'));
        else state=line('unk',t('Ikke tjekket endnu'));
      }
      var row=el('li',{class:'r nt-row'},el('div',null,el('b',null,t(words[0])),
        el('small',null,t(words[1])+(k.important?' '+t('Sendes også om natten.'):'')),state),
        sw(k.on,t(words[0]),function(on){var s={};s[k.id]=on;quick({kinds:s})}));
      row.querySelector('.sw').id='ntKind-'+k.id;
      return row;
    })));
  });
}
function drawQuiet(){
  var q=data.quiet;
  KW.region($('ntQuiet'),q,function(){
    var time=function(id,label,key){
      var input=el('input',{class:'field',type:'time',id:id,value:q[key]});
      input.disabled=!q.on;
      input.addEventListener('change',function(){
        if(!input.value)return;
        var s={};s[key]=input.value.slice(0,5);quick({quiet:s},t('Gemt.'));
      });
      return el('label',{for:id},label,input);
    };
    var toggle=sw(q.on,t('Stille om natten'),function(on){quick({quiet:{on:on}})});
    toggle.id='ntQuietOn';
    return KW.section(t('Stille om natten'),null,el('ul',{class:'rows'},
      el('li',{class:'r nt-row'},el('div',null,el('b',null,t('Vent med det, der ikke haster')),
        el('small',null,t('Det vigtige kommer altid med det samme. Resten sendes, når stilletiden er slut.'))),toggle),
      el('li',{class:'r'},el('div',{class:'nt-times'},time('ntFrom',t('Fra'),'from'),time('ntTo',t('Til'),'to')))));
  });
}
function draw(){
  var focus=document.activeElement&&box.contains(document.activeElement)?document.activeElement.id:'';
  drawState();drawPhone();drawKinds();drawQuiet();
  if(focus&&$(focus)&&document.activeElement!==$(focus))$(focus).focus({preventScroll:true});
}
function visible(){var p=box.closest('[data-panel]');return !p||!p.hidden}
function load(){
  clearTimeout(timer);
  if(!visible())return;
  if(document.hidden){timer=setTimeout(load,30000);return}
  KW.get('/api/notify/status').then(function(r){
    if(!r.ok||!r.kinds){
      data=null;
      ['ntPhone','ntKinds','ntQuiet'].forEach(function(id){KW.region($(id),'none',function(){return null})});
      KW.region($('ntState'),['lost',r.error],function(){return el('div',{class:'msg error'},problem(r))});
    }else if(!busy){data=r;draw()}
    clearTimeout(timer);timer=setTimeout(load,20000);
  },function(e){
    KW.region($('ntState'),['lost',e.message],function(){return el('div',{class:'msg error'},e.message)});
    clearTimeout(timer);timer=setTimeout(load,20000);
  });
}
window.addEventListener('hashchange',load);
load();
})();
"""

EN = {
    **api_notify.EN,
    "Besked på telefonen": "Messages to your phone",
    "Kiosk skriver til din telefon, når noget vigtigt går galt, og igen, når det er godt. Der sendes intet, før du selv slår det til.":
        "Kiosk writes to your phone when something important goes wrong, and again when it is good. Nothing is sent until you turn it on.",
    "Henter indstillingerne…": "Fetching the settings…",
    "Er Kiosk selv slukket eller uden strøm, kan den ikke sende noget.": "If Kiosk itself is off or without power, it cannot send anything.",
    "Hovedserveren er væk": "The main server is gone",
    "Den svarer ikke, eller dens tjenester gør ikke.": "It does not answer, or its services do not.",
    "Reserven har overtaget": "The standby has taken over",
    "Reserven kører, stopper igen, eller en overtagelse mislykkes.": "The standby runs, stops again, or a takeover fails.",
    "Reserven er ikke klar": "The standby is not ready",
    "Noget mangler, eller kopien er blevet for gammel.": "Something is missing, or the copy has become too old.",
    "En maskine på siden Servere svarer ikke": "A machine on the Servers page does not answer",
    "Kræver, at der bliver holdt øje på siden Servere.": "Needs watching to be on on the Servers page.",
    "Automatisk pleje af apps": "Automatic care of apps",
    "En backup eller opdatering lykkedes ikke, en app er opdateret, eller en ny udgave er klar.":
        "A backup or update did not succeed, an app has been updated, or a new version is ready.",
    "Maskinen har været uden strøm": "The machine lost power",
    "Du får det at vide, når den er startet igen.": "You are told when it has started again.",
    "Forkerte forsøg på at logge ind": "Wrong attempts to sign in",
    "Nogen har skrevet forkert så mange gange, at adgangen blev spærret.": "Somebody got it wrong so many times that sign-in was blocked.",
    "En app er nede": "An app is down",
    "Noget, der skulle køre, har været nede i mere end 5 minutter.": "Something that should run has been down for more than 5 minutes.",
    "En disk er ved at fejle": "A disk is about to fail",
    "Diskens eget helbredstjek melder fejl, eller den er meget varm.": "The disk's own health check reports a fault, or it is very hot.",
    "Et drev er næsten fuldt": "A drive is nearly full",
    "Der er snart ikke plads til mere.": "There is soon no room for more.",
    "Et drev er forsvundet": "A drive has disappeared",
    "Et drev, der er i brug, kan ikke ses.": "A drive that is in use cannot be seen.",
    "Skærmens side svarer ikke": "The screen's page does not answer",
    "Siden, kiosk-skærmen viser, har været væk i mere end 5 minutter.": "The page the kiosk screen shows has been gone for more than 5 minutes.",
    "En opgave mislykkedes": "A task failed",
    "Fx en backup eller en anden fast opgave.": "For example a backup or another scheduled task.",
    "Slået fra. Der sendes ingen beskeder.": "Off. No messages are sent.",
    "Indsæt først dine nøgler herunder, og slå så beskeder til.": "First paste your keys below, then turn messages on.",
    "Der bliver ikke holdt øje lige nu. Sidst tjekket {0}.": "Nothing is being watched right now. Last checked {0}.",
    "Der bliver ikke holdt øje lige nu. Slå fra og til igen.": "Nothing is being watched right now. Turn it off and on again.",
    "Den seneste besked kom ikke af sted: {0} Der prøves igen.": "The latest message did not get away: {0} It will be tried again.",
    "Slået til. Den første kontrol kommer om lidt.": "On. The first check comes shortly.",
    "Holder øje. Sidst tjekket {0}.": "Watching. Last checked {0}.",
    "Seneste besked sendt {0}.": "Latest message sent {0}.",
    "Beskeder, der venter: {0}.": "Messages waiting: {0}.",
    "Send besked til telefonen": "Send messages to the phone",
    "Beskeder er slået til.": "Messages are on.",
    "Beskeder er slået fra.": "Messages are off.",
    "Sender…": "Sending…",
    "Glem nøglerne?": "Forget the keys?",
    "De slettes fra maskinen, og beskeder gennem tjenesten holder op.": "They are deleted from the machine, and messages through the service stop.",
    "Glem": "Forget",
    "Nøglerne er slettet.": "The keys are deleted.",
    "Hent appen Pushover på telefonen. Din brugernøgle står på pushover.net. Vælg Create an Application der for at få programnøglen.":
        "Get the Pushover app on your phone. Your user key is shown on pushover.net. Choose Create an Application there to get the API token.",
    "Brugernøgle (User Key)": "User key",
    "Programnøgle (API Token)": "API token",
    "Indsæt kun for at skifte": "Paste only to change",
    "Gemt, slutter på …{0}": "Saved, ends with …{0}",
    "Beskeder": "Messages",
    "Serverdelen på maskinen er for gammel til beskeder. Opdatér den først.":
        "The server part on the machine is too old for messages. Update it first.",
    "Gemt.": "Saved.",
    "Emnenavn eller adresse": "Topic name or address",
    "Skriv kun for at skifte": "Write only to change",
    "fx https://ntfy.sh/et-svært-navn": "e.g. https://ntfy.sh/a-hard-name",
    "Alle, der kender emnenavnet, kan læse beskederne. Vælg et, ingen kan gætte, og følg det samme navn i ntfy-appen.":
        "Anyone who knows the topic name can read the messages. Pick one nobody can guess, and follow the same name in the ntfy app.",
    "Find på et svært navn": "Make up a hard name",
    "Adgangsnøgle (kun hvis serveren kræver det)": "Access token (only if the server asks for it)",
    "Gemt. Emnet på {0} slutter på …{1}": "Saved. The topic on {0} ends with …{1}",
    "Gemt. Serveren er {0}.": "Saved. The server is {0}.",
    "Send en prøve": "Send a test",
    "Telefonen": "The phone",
    "Tjeneste": "Service",
    "Anbefalet. Appen koster et engangsbeløb.": "Recommended. The app is a one-time purchase.",
    "Gratis. Med ntfy.sh eller din egen server.": "Free. With ntfy.sh or your own server.",
    "Gem": "Save",
    "Hvad vil du have besked om?": "What do you want to hear about?",
    "Problem nu: {0}": "Problem now: {0}",
    "I orden": "Fine",
    "Ved ikke lige nu": "Not known right now",
    "Ikke tjekket endnu": "Not checked yet",
    "Sendes også om natten.": "Sent at night too.",
    "Stille om natten": "Quiet at night",
    "Vent med det, der ikke haster": "Hold back what is not urgent",
    "Det vigtige kommer altid med det samme. Resten sendes, når stilletiden er slut.":
        "What is important always arrives at once. The rest is sent when the quiet time is over.",
    "Fra": "From",
    "Til": "To",
}
