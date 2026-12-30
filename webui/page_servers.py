"""The page "Servere": every machine in the house in one place, and whether it answers. It only looks.

Everything comes from /api/servers/list. Names and addresses are the user's own and are only ever set as text.
"""
import api_servers  # noqa: F401 - the addresses this page asks
from ui_base import verdict


CSS = r"""
.sv-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,320px),1fr));gap:12px;margin-bottom:28px;align-items:start}
.sv-card{background:var(--panel);border-radius:var(--r-card);padding:18px 20px 14px;min-width:0;display:flex;flex-direction:column;gap:10px}
.sv-card.down{box-shadow:inset 0 0 0 2px var(--bad)}
.sv-card.trouble{box-shadow:inset 0 0 0 2px var(--warn)}
.sv-head{min-width:0}
.sv-head h2{overflow-wrap:anywhere;margin:0}
.sv-head p{color:var(--ink2);font-size:13px;overflow-wrap:anywhere;margin:0}
.sv-state{display:flex;gap:9px;align-items:center;font-weight:700;font-size:17px}
.sv-state .st{width:13px;height:13px}
.sv-when{color:var(--ink2);font-size:13.5px;margin:-6px 0 0}
.sv-strip{display:flex;align-items:flex-end;gap:1px;height:26px}
.sv-strip i{flex:1;height:4px;border-radius:2px;background:var(--line2)}
.sv-strip i.u{height:60%;background:var(--ok)}
.sv-strip i.t{height:80%;background:var(--warn)}
.sv-strip i.d{height:100%;background:var(--bad)}
.sv-strip-t{display:flex;justify-content:space-between;gap:10px;color:var(--ink2);font-size:12.5px;margin:-6px 0 0}
.sv-nums{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 18px}
.sv-nums>div>span{display:flex;justify-content:space-between;font-size:13px;color:var(--ink2);gap:6px}
.sv-nums b{color:var(--ink);white-space:nowrap}
.sv-checks{list-style:none;margin:0;padding:0}
.sv-checks li{display:grid;grid-template-columns:11px minmax(0,1fr) auto;gap:10px;align-items:center;min-height:36px;border-top:1px solid var(--line);padding:4px 0}
.sv-checks li>span:nth-child(2){overflow-wrap:anywhere;min-width:0}
.sv-checks small{color:var(--ink2);font-size:12.5px;text-align:right}
.sv-foot{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.sv-foot .btn{min-height:44px;padding:0 12px}
.sv-from{color:var(--ink2);font-size:13px;margin:0 auto 0 0}
.sv-opts{background:var(--panel);border-radius:var(--r-card);padding:4px 20px}
.sv-opt{display:flex;gap:16px;align-items:center;justify-content:space-between;padding:12px 0;border-top:1px solid var(--line)}
.sv-opt:first-child{border-top:0}
.sv-opt>div{min-width:0}
.sv-opt p{color:var(--ink2);font-size:13.5px;margin:2px 0 0;max-width:66ch}
.sv-opt .sw{min-width:50px}
.sv-row{border:1px solid var(--line);border-radius:14px;padding:4px 12px 12px;margin:8px 0;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:0 10px}
.sv-row .sv-wide{grid-column:1/-1}
.sv-row .btn{grid-column:1/-1;justify-self:end;margin-top:8px}
.sv-check{display:flex;gap:10px;align-items:center;min-height:44px;cursor:pointer}
.form .sv-check{display:flex;font-weight:400;font-size:15px;margin:6px 0 0}
.sv-check input{width:19px;height:19px;flex:none;accent-color:var(--accent)}
.sv-hint{font-size:13px;color:var(--ink2);margin:4px 0 0}
.sv-err{color:var(--bad);font-weight:650;margin:10px 0 0}
.sv-err:empty{display:none}
"""

JS = r"""
'use strict';
var top_=document.getElementById('svTop'),list=document.getElementById('svList'),opts=document.getElementById('svOpts');
if(!top_)return;
var D=null,failed='',busy=false;
var WHY={never:'Ikke tjekket endnu',stale:'Ikke tjekket for nylig',noname:'Navnet kan ikke slås op',public:'Adressen er ikke på hjemmenetværket',
  noping:'Ping kan ikke bruges herfra',standby:'Reserven kører, så svaret kan komme fra den',standby_unknown:'Det vides ikke, om reserven kører',refused:'Porten er lukket',noweb:'Svarer, men ikke som en webside',weberror:'Websiden melder fejl'};
var SHAPE={up:'ok',trouble:'warn',down:'bad',unknown:'unk'};
function word(m){
  if(m.state==='up')return t('Svarer');
  if(m.state==='down')return t('Svarer ikke');
  if(m.state==='trouble')return t('Svarer, men ikke på alt');
  if(m.answering)return t('Svarer, men noget er ukendt');
  return t('Ukendt');
}
function ms(v){return v==null?'':v<1?t('under 1 ms'):KW.num(v,v<10?1:0)+' ms'}
function checkName(c){
  if(c.label)return c.label;
  if(c.kind==='ping')return t('Ping');
  if(c.kind==='port')return t('Port {0}',c.port);
  return t('Webside på port {0}',c.port);
}
function checkWord(c){
  if(c.why)return t(WHY[c.why]||c.why);
  if(c.state==='up')return c.ms==null?t('Svarer'):ms(c.ms);
  return t(c.state==='down'?'Svarer ikke':'Ukendt');
}
function act(body,done){
  return KW.post('/api/server/action',body).then(function(r){
    if(!r||r.ok===false)throw new Error(t(r&&r.error||'Det lykkedes ikke.'));
    if(done)done(r);
    return load().then(function(){return r});
  });
}
function toastErr(e){KW.toast(e.message,'bad')}
function btn(text,click,cls,k){return el('button',{type:'button',class:'btn'+(cls?' '+cls:''),onclick:click,'data-k':k},text)}

/* ---- drawing without losing the keyboard's place */
function region(node,key,build){
  var at=document.activeElement,mark=at&&node.contains(at)?at.getAttribute('data-k'):null;
  var sig=JSON.stringify(key);
  if(node.dataset.sig===sig)return;
  node.dataset.sig=sig;node.replaceChildren();KW.add(node,build());
  if(mark){var again=node.querySelector('[data-k="'+mark+'"]');if(again)again.focus()}
}

function strip(cells){
  var down=0,part=0,known=0;
  var bars=el('div',{class:'sv-strip','aria-hidden':'true'},cells.map(function(c){
    if(c)known++;if(c==='d')down++;if(c==='t')part++;
    return el('i',{class:c||null});
  }));
  var hours=function(n){return KW.num(n/2,1)};
  var text=!known?t('Intet målt det seneste døgn'):down?t('Svarede ikke i ca. {0} t',hours(down)):part?t('Udfald i ca. {0} t',hours(part)):t('Ingen udfald, mens der blev tjekket');
  return [bars,el('p',{class:'sv-strip-t'},el('span',null,t('Seneste døgn')),el('span',null,text))];
}
function number(label,value,unit,warn){
  var known=value!=null;
  return el('div',null,el('span',null,t(label),el('b',null,known?KW.num(value,0)+unit:t('ukendt'))),
    unit===' %'&&known?KW.meter(value,value>=warn?'warn':null):null);
}
function numbers(v){
  return el('div',{class:'sv-nums'},number('Processor',v&&v.cpu,' %',90),number('Hukommelse',v&&v.ram,' %',90),
    number('Disk',v&&v.disk,' %',90),number('Temperatur',v&&v.temp,' °C',0));
}
function checkRows(m){
  if(m.checks.length<2&&!(m.checks[0]&&m.checks[0].label))return null;
  return el('ul',{class:'sv-checks'},m.checks.map(function(c){
    return el('li',null,KW.shape(SHAPE[c.state]),el('span',null,checkName(c)),el('small',null,checkWord(c)));
  }));
}
function whenLine(m){
  var parts=[];
  if(m.since)parts.push(t('siden {0}',KW.clock(m.since)));
  if(m.ms!=null&&m.state!=='down')parts.push(t('svartid {0}',ms(m.ms)));
  if(m.checked)parts.push(t('tjekket {0}',KW.ago(m.checked)));
  if(!parts.length){
    var why=m.checks.map(function(c){return c.why}).filter(Boolean)[0];
    parts.push(t(WHY[why]||'Ikke tjekket endnu'));
  }else if(m.checks.length===1&&m.checks[0].why)parts.unshift(t(WHY[m.checks[0].why]));
  return el('p',{class:'sv-when'},parts.join(' · '));
}
function openLink(m){return m.page?el('a',{class:'btn',href:m.page,target:'_blank',rel:'noopener noreferrer','data-k':'open-'+m.id},t('Åbn siden'),KW.icon('external-link')):null}
function card(m){
  var name=m.auto==='main'?t('Hovedserveren'):m.name;
  var foot=el('div',{class:'sv-foot'},
    m.auto?el('p',{class:'sv-from'},t('Fra reservens opsætning')):null,openLink(m),
    m.auto?null:btn(t('Ret'),function(){form(m)},'','edit-'+m.id),
    m.auto?null:btn(t('Fjern'),function(){remove(m)},'quiet danger','del-'+m.id));
  return el('article',{class:'sv-card '+m.state,'data-id':m.id},
    el('div',{class:'sv-head'},el('h2',null,name),el('p',{translate:'no'},m.host)),
    el('div',{class:'sv-state'},KW.shape(SHAPE[m.state]),el('span',null,word(m))),
    whenLine(m),strip(m.strip),
    m.stats.kind!=='none'?numbers(m.stats.values):null,
    m.stats.kind!=='none'&&m.stats.tried&&!m.stats.values?el('p',{class:'sv-hint'},t(m.stats.kind==='node'?'Tallene kan ikke hentes. Se, om node_exporter kører, og om porten er rigtig.':'Tallene kan ikke hentes. Se, om den anden Kiosk Warden deler dem, og om nøglen er rigtig.')):null,
    checkRows(m),foot);
}
function own(){
  return el('article',{class:'sv-card'},
    el('div',{class:'sv-head'},el('h2',null,t('Denne maskine')),el('p',null,list.getAttribute('data-name'))),
    el('div',{class:'sv-state'},KW.shape('ok'),el('span',null,t('Svarer'))),
    el('p',{class:'sv-when'},t('Det er den, der viser siden.')),
    numbers(D.local));
}
function heading(){
  if(!D)return {kind:failed?'unk':'',title:failed?t('Listen kan ikke hentes'):t('Henter maskinerne…'),text:failed};
  var rows=D.machines,n=function(s){return rows.filter(function(m){return m.state===s})};
  var down=n('down'),part=n('trouble'),unk=n('unknown');
  if(!rows.length)return {kind:'',title:t('Ingen andre maskiner endnu'),text:t('Tilføj en maskine, så kan du se her, om den svarer. Der bliver kun kigget – intet bliver styret herfra.')};
  var names=function(list){return list.map(function(m){return m.auto==='main'?t('Hovedserveren'):m.name}).join(', ')};
  var text=D.watching?t('Der tjekkes cirka en gang i minuttet.'):t('Overvågningen er slået fra, så her står kun det, der er tjekket med knappen.');
  if(down.length)return {kind:'bad',title:down.length===1?t('{0} svarer ikke',names(down)):t('{0} maskiner svarer ikke',down.length),text:(down.length>1?names(down)+'. ':'')+text};
  if(part.length)return {kind:'warn',title:part.length===1?t('{0} svarer ikke på alt',names(part)):t('{0} maskiner svarer ikke på alt',part.length),text:text};
  if(unk.length)return {kind:'unk',title:unk.length===rows.length?t('Det vides ikke, om maskinerne svarer'):t('{0} af {1} maskiner er ukendte',unk.length,rows.length),text:text};
  return {kind:'ok',title:rows.length===1?t('{0} svarer',names(rows)):t('Alle {0} maskiner svarer',rows.length),text:text};
}
function draw(){
  var h=heading();
  region(top_,[h,!!D,busy],function(){
    var check=btn(busy?t('Tjekker…'):t('Tjek nu'),checkNow,'','check');
    check.disabled=busy||!D||!D.machines.length;
    return el('header',{class:'verdict'},el('div',null,el('h1',null,h.kind?el('span',{class:'mark'},KW.shape(h.kind)):null,el('span',null,h.title)),h.text?el('p',null,h.text):null),
      D?el('div',{class:'actions'},D.machines.length&&!D.watching?btn(t('Slå overvågning til'),function(){setWatch(true)},'primary','watch-top'):null,check,
        btn(t('Tilføj maskine'),function(){form(null)},D.machines.length?'':'primary','add')):null);
  });
  if(!D)return;
  region(list,[D.broken,D.machines,D.local,Math.floor(Date.now()/60000)],function(){
    return [D.broken?el('div',{class:'banner warn'},el('div',null,t('Listen over maskiner kan ikke læses helt. Der gemmes ikke noget, før filen servers.json er rettet eller flyttet.'))):null,
      el('div',{class:'sv-grid'},own(),D.machines.map(card))];
  });
  region(opts,[D.watching,D.sharing],function(){
    var option=function(title,text,on,click,k){
      return el('div',{class:'sv-opt'},el('div',null,el('b',null,title),el('p',null,text)),
        el('button',{type:'button',class:'sw',role:'switch','aria-checked':String(on),'aria-label':title,'data-k':k,onclick:click}));
    };
    return KW.section(t('Valg'),null,el('div',{class:'sv-opts'},
      option(t('Hold øje i baggrunden'),t('Kiosk Warden spørger maskinerne cirka en gang i minuttet og sjældnere, når en ikke svarer. Uden det tjekkes der kun, når du trykker.'),D.watching,function(){setWatch(!D.watching)},'watch'),
      option(t('Lad en anden Kiosk Warden læse denne maskines tal'),t('Kun processor, hukommelse, disk og temperatur, kun på hjemmenetværket og kun med en nøgle. Nøglen sendes ukrypteret over dit eget net.'),D.sharing,function(){setShare(!D.sharing)},'share')));
  });
}
function setWatch(on){act({do:'servers',verb:'watch',on:on},function(){KW.toast(t(on?'Overvågningen er slået til':'Overvågningen er slået fra'));if(on)checkNow()}).catch(toastErr)}
function setShare(on){
  act({do:'servers',verb:'share',on:on},function(r){
    if(!on){KW.toast(t('Delingen er slået fra'));return}
    var key=r.key.value;
    var d=KW.dialog({title:t('Nøgle til den anden Kiosk Warden'),body:[el('p',null,t('Kopiér nøglen nu. Den vises kun denne ene gang.')),
      el('div',{class:'cmd'},el('code',null,key),el('button',{type:'button',class:'iconbtn','aria-label':t('Kopiér'),onclick:function(){KW.copy(key)}},KW.icon('copy'))),
      el('p',{class:'sv-hint'},t('På den anden: Servere, tilføj denne maskine, vælg tal fra Kiosk Warden, og sæt nøglen ind.'))],
      foot:[btn(t('Færdig'),function(){d.close()},'primary')]});
  }).catch(toastErr);
}
function checkNow(){
  if(busy)return;
  busy=true;draw();
  act({do:'servers',verb:'check'}).catch(toastErr).then(function(){busy=false;draw()});
}
function remove(m){
  KW.confirm({title:t('Fjern {0}?',m.name),text:t('Den forsvinder kun fra listen her. Der sker ikke noget med maskinen.'),button:t('Fjern'),danger:true}).then(function(yes){
    if(yes)act({do:'servers',verb:'remove',id:m.id}).catch(toastErr);
  });
}

/* ---- add and change */
var seq=0;
function field(label,value,attrs){
  var id='svf'+(++seq);
  var input=el('input',Object.assign({class:'field',id:id,type:'text',autocomplete:'off',autocapitalize:'off',spellcheck:'false'},attrs||{}));
  input.value=value==null?'':value;
  return {box:el('div',null,el('label',{for:id},label),input),input:input};
}
function select(label,value,options){
  var id='svf'+(++seq);
  var input=el('select',{class:'field',id:id},options.map(function(o){return el('option',{value:o[0]},o[1])}));
  input.value=value;
  return {box:el('div',null,el('label',{for:id},label),input),input:input};
}
function tick(label,on){
  var input=el('input',{type:'checkbox'});input.checked=!!on;
  return {box:el('label',{class:'sv-check'},input,el('span',null,label)),input:input};
}
function form(m){
  var name=field(t('Navn'),m&&m.name,{maxlength:'40',placeholder:t('fx NAS i kælderen')});
  var host=field(t('Adresse på hjemmenetværket'),m&&m.host,{maxlength:'253',placeholder:'192.168.1.20'});
  var page=field(t('Link til maskinens egen side (kan udelades)'),m&&m.page,{maxlength:'200',placeholder:'http://192.168.1.20'});
  var ping=tick(t('Se om den svarer på ping'),!m||m.checks.some(function(c){return c.kind==='ping'}));
  var rows=el('div',null),services=[];
  function addRow(c,focus){
    var kind=select(t('Slags'),c.kind||'web',[['web',t('Webside')],['port',t('Port')]]);
    var label=field(t('Navn på tjenesten'),c.label,{maxlength:'30'});
    var port=field(t('Port'),c.port,{inputmode:'numeric',maxlength:'5',placeholder:'80'});
    var path=field(t('Sti'),c.path||'/',{maxlength:'200'});
    var https=tick('https',c.https);
    https.box.classList.add('sv-wide');
    var row={kind:kind.input,label:label.input,port:port.input,path:path.input,https:https.input};
    var gone=btn(t('Fjern tjenesten'),function(){services.splice(services.indexOf(row),1);box.remove();more.focus()},'quiet');
    var box=el('div',{class:'sv-row'},kind.box,label.box,port.box,path.box,https.box,gone);
    function sync(){path.box.hidden=https.box.hidden=kind.input.value!=='web'}
    kind.input.addEventListener('change',sync);sync();
    services.push(row);rows.appendChild(box);
    if(focus)kind.input.focus();
  }
  (m?m.checks:[]).forEach(function(c){if(c.kind!=='ping')addRow(c)});
  var more=btn(t('Tilføj tjeneste'),function(){if(services.length<7)addRow({},true)},'');
  var source=select(t('Hent processor, hukommelse, disk og temperatur'),m?m.stats.kind:'none',
    [['none',t('Nej, kun om den svarer')],['warden',t('Fra en anden Kiosk Warden')],['node',t('Fra Prometheus node_exporter')]]);
  var sport=field(t('Port til tallene'),m&&m.stats.port,{inputmode:'numeric',maxlength:'5'});
  var key=field(t('Nøgle fra den anden Kiosk Warden'),'',{maxlength:'64',type:'password',placeholder:m&&m.stats.has_key?t('Gemt – skriv kun for at skifte'):''});
  function sync(){
    var k=source.input.value;
    sport.box.hidden=k==='none';key.box.hidden=k!=='warden';
    sport.input.placeholder=k==='node'?'9100':'8080';
  }
  source.input.addEventListener('change',sync);sync();
  var err=el('p',{class:'sv-err',role:'alert'});
  var save=el('button',{type:'submit',class:'btn primary',form:'svForm'},m?t('Gem'):t('Tilføj'));
  var f=el('form',{class:'form',id:'svForm',novalidate:true},name.box,host.box,ping.box,
    el('h3',{style:'margin-top:16px'},t('Tjenester på maskinen')),rows,more,source.box,sport.box,key.box,page.box,err);
  var d=KW.dialog({title:m?t('Ret maskinen'):t('Tilføj maskine'),body:[f],foot:[btn(t('Annullér'),function(){d.close()}),save]});
  f.addEventListener('submit',function(e){
    e.preventDefault();
    var checks=(ping.input.checked?[{kind:'ping'}]:[]).concat(services.map(function(r){
      return {kind:r.kind.value,label:r.label.value,port:r.port.value.trim(),path:r.path.value,https:r.https.checked};
    }));
    err.textContent='';save.disabled=true;save.textContent=t('Gemmer…');
    act({do:'servers',verb:m?'edit':'add',id:m?m.id:undefined,name:name.input.value,host:host.input.value,page:page.input.value,checks:checks,
      stats:{kind:source.input.value,port:sport.input.value.trim(),key:key.input.value.trim()}},function(){d.close();KW.toast(t('Gemt'))})
    .catch(function(x){err.textContent=x.message;err.scrollIntoView({block:'nearest'})})
    .then(function(){save.disabled=false;save.textContent=m?t('Gem'):t('Tilføj')});
  });
  name.input.focus();
}

var loading=null;
function load(){
  if(loading)return loading.then(load);
  loading=KW.get('/api/servers/list').then(function(r){
    if(!r||r.ok===false)throw new Error(t(r&&r.error||'Det lykkedes ikke.'));
    D=r;failed='';
  }).catch(function(e){D=null;failed=e.message;list.replaceChildren();opts.replaceChildren();delete list.dataset.sig;delete opts.dataset.sig})
    .then(function(){loading=null;draw()});
  return loading;
}
draw();load();
setInterval(function(){if(!document.hidden&&!loading)load()},10000);
"""

EN = {
    "Servere": "Servers", "Svarer": "Answering", "Svarer ikke": "Not answering", "Svarer, men ikke på alt": "Answering, but not on everything",
    "Svarer, men noget er ukendt": "Answering, but something is unknown", "Ukendt": "Unknown", "ukendt": "unknown",
    "under 1 ms": "under 1 ms", "Ping": "Ping", "Port {0}": "Port {0}", "Webside på port {0}": "Web page on port {0}",
    "Ikke tjekket endnu": "Not checked yet", "Ikke tjekket for nylig": "Not checked recently", "Navnet kan ikke slås op": "The name cannot be looked up",
    "Adressen er ikke på hjemmenetværket": "The address is not on the home network", "Ping kan ikke bruges herfra": "Ping cannot be used from here",
    "Reserven kører, så svaret kan komme fra den": "The standby is running, so the answer may come from it",
    "Porten er lukket": "The port is closed", "Svarer, men ikke som en webside": "Answers, but not like a web page",
    "Websiden melder fejl": "The web page reports an error",
    "Intet målt det seneste døgn": "Nothing measured in the last day", "Svarede ikke i ca. {0} t": "Did not answer for about {0} h",
    "Udfald i ca. {0} t": "Dropouts for about {0} h", "Ingen udfald, mens der blev tjekket": "No dropouts while it was checked",
    "Seneste døgn": "Last 24 hours", "Processor": "Processor", "Hukommelse": "Memory", "Disk": "Disk", "Temperatur": "Temperature",
    "siden {0}": "since {0}", "svartid {0}": "response time {0}", "tjekket {0}": "checked {0}", "Åbn siden": "Open its page",
    "Hovedserveren": "Main server", "Fra reservens opsætning": "From the standby's setup", "Ret": "Edit", "Fjern": "Remove",
    "Denne maskine": "This machine", "Det er den, der viser siden.": "It is the one showing this page.",
    "Listen kan ikke hentes": "The list cannot be fetched", "Henter maskinerne…": "Fetching the machines…",
    "Ingen andre maskiner endnu": "No other machines yet",
    "Tilføj en maskine, så kan du se her, om den svarer. Der bliver kun kigget – intet bliver styret herfra.":
        "Add a machine to see here whether it answers. It is only looked at – nothing is controlled from here.",
    "Der tjekkes cirka en gang i minuttet.": "Checked about once a minute.",
    "Overvågningen er slået fra, så her står kun det, der er tjekket med knappen.": "Watching is off, so this only shows what the button has checked.",
    "{0} svarer ikke": "{0} is not answering", "{0} maskiner svarer ikke": "{0} machines are not answering",
    "{0} svarer ikke på alt": "{0} is not answering on everything", "{0} maskiner svarer ikke på alt": "{0} machines are not answering on everything",
    "Det vides ikke, om maskinerne svarer": "It is not known whether the machines answer",
    "{0} af {1} maskiner er ukendte": "{0} of {1} machines are unknown", "{0} svarer": "{0} is answering",
    "Alle {0} maskiner svarer": "All {0} machines are answering",
    "Tjekker…": "Checking…", "Tjek nu": "Check now", "Slå overvågning til": "Turn watching on", "Tilføj maskine": "Add machine",
    "Listen over maskiner kan ikke læses helt. Der gemmes ikke noget, før filen servers.json er rettet eller flyttet.":
        "The list of machines cannot be read completely. Nothing is saved until the file servers.json is fixed or moved.",
    "Valg": "Options", "Hold øje i baggrunden": "Keep watch in the background",
    "Kiosk Warden spørger maskinerne cirka en gang i minuttet og sjældnere, når en ikke svarer. Uden det tjekkes der kun, når du trykker.":
        "Kiosk Warden asks the machines about once a minute, and less often when one does not answer. Without it, they are only checked when you press.",
    "Lad en anden Kiosk Warden læse denne maskines tal": "Let another Kiosk Warden read this machine's numbers",
    "Kun processor, hukommelse, disk og temperatur, kun på hjemmenetværket og kun med en nøgle. Nøglen sendes ukrypteret over dit eget net.":
        "Only processor, memory, disk and temperature, only on the home network and only with a key. The key is sent unencrypted over your own network.",
    "Overvågningen er slået til": "Watching is on", "Overvågningen er slået fra": "Watching is off", "Delingen er slået fra": "Sharing is off",
    "Nøgle til den anden Kiosk Warden": "Key for the other Kiosk Warden",
    "Kopiér nøglen nu. Den vises kun denne ene gang.": "Copy the key now. It is only shown this once.", "Kopiér": "Copy",
    "På den anden: Servere, tilføj denne maskine, vælg tal fra Kiosk Warden, og sæt nøglen ind.":
        "On the other one: Servers, add this machine, choose numbers from Kiosk Warden, and paste the key.",
    "Færdig": "Done", "Fjern {0}?": "Remove {0}?",
    "Den forsvinder kun fra listen her. Der sker ikke noget med maskinen.": "It only disappears from this list. Nothing happens to the machine.",
    "Navn": "Name", "fx NAS i kælderen": "e.g. NAS in the basement", "Adresse på hjemmenetværket": "Address on the home network",
    "Link til maskinens egen side (kan udelades)": "Link to the machine's own page (optional)", "Se om den svarer på ping": "See whether it answers ping",
    "Slags": "Kind", "Webside": "Web page", "Port": "Port", "Navn på tjenesten": "Name of the service", "Sti": "Path",
    "Fjern tjenesten": "Remove service", "Tilføj tjeneste": "Add service",
    "Hent processor, hukommelse, disk og temperatur": "Read processor, memory, disk and temperature",
    "Nej, kun om den svarer": "No, only whether it answers", "Fra en anden Kiosk Warden": "From another Kiosk Warden",
    "Fra Prometheus node_exporter": "From Prometheus node_exporter", "Port til tallene": "Port for the numbers",
    "Nøgle fra den anden Kiosk Warden": "Key from the other Kiosk Warden", "Gemt – skriv kun for at skifte": "Saved – type only to replace it",
    "Gem": "Save", "Tilføj": "Add", "Tjenester på maskinen": "Services on the machine", "Ret maskinen": "Edit machine",
    "Gemmer…": "Saving…", "Gemt": "Saved",
    "Tallene kan ikke hentes. Se, om node_exporter kører, og om porten er rigtig.":
        "The numbers cannot be read. Check that node_exporter is running and that the port is right.",
    "Tallene kan ikke hentes. Se, om den anden Kiosk Warden deler dem, og om nøglen er rigtig.":
        "The numbers cannot be read. Check that the other Kiosk Warden shares them and that the key is right.",
}

SEARCH = [("/servers", "Alle maskiner og servere", "server maskine nas ping svarer overvågning netværk")]
EN.update({"Alle maskiner og servere": "All machines and servers"})


def render(ctx):
    name = ctx.sv.esc(ctx.conf.get("KIOSK_NAME") or "Kiosk")
    return (f'<div id="svTop">{verdict("", "Henter maskinerne…")}</div>'
            f'<div id="svList" data-name="{name}"></div><div id="svOpts"></div>'
            '<noscript><p>Siden kræver JavaScript.</p></noscript>')
