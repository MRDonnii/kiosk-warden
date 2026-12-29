#!/usr/bin/env python3
"""The part of the page "Butik" about apps made of one program, containers made elsewhere and services with a web page:
their words, questions and dialogs (what the old page "Apps" did). It has no address of its own: page_store puts this
script inside its own, after its helpers (el, t, S, act, run, ask, taken, goMine ...), so nothing here runs by itself.
"""

CSS = r"""
.ap-form .field{max-width:none}
.ap-form h3{margin:18px 0 4px}
.ap-form p.hint{font-size:12.5px;color:var(--ink2);margin:2px 0 6px}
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
.ap-sum>div{display:grid;grid-template-columns:150px minmax(0,1fr);gap:10px;padding:8px 0;border-bottom:1px solid var(--line)}
.ap-sum dt{color:var(--ink2)}
.ap-sum dd{margin:0;overflow-wrap:anywhere}
.ap-item{display:flex;gap:10px;align-items:center;justify-content:space-between;flex-wrap:wrap;padding:8px 0;border-bottom:1px solid var(--line)}
.ap-item>div{flex:1 1 180px;min-width:0;overflow-wrap:anywhere}
.ap-item small{display:block;color:var(--ink2);font-size:12.5px}
.ap-stepbar{display:flex;gap:4px;flex-wrap:wrap;margin:0 0 6px;padding:0;list-style:none}
.ap-stepbar button{display:flex;align-items:center;gap:7px;min-height:44px;padding:0 10px;border:0;border-bottom:3px solid var(--line);background:transparent;color:var(--ink2);font-weight:600;font-size:13px}
.ap-stepbar button[aria-current="step"]{border-bottom-color:var(--accent);color:var(--ink)}
.ap-stepbar button:disabled{cursor:default}
@media (max-width:860px){
 .ap-line.p{grid-template-columns:minmax(0,1fr) 14px minmax(0,1fr)}
 .ap-line.p>select{grid-column:1}
 .ap-line.p>.iconbtn{grid-column:3;justify-self:end}
 .ap-line.f,.ap-line.e{grid-template-columns:minmax(0,1fr) 44px}
 .ap-line.f>:nth-child(2),.ap-line.e>:nth-child(2){grid-column:1}
 .ap-line.f>.iconbtn,.ap-line.e>.iconbtn{grid-column:2;grid-row:1}
 .ap-two,.ap-sum>div{grid-template-columns:minmax(0,1fr);gap:0}
 .ap-stepbar button{padding:0 6px}
}
"""

JS = r"""
function containerOf(id){return list(dock().items).filter(function(c){return c.name===id&&c.app===id})[0]}
function reserveApp(a){var r=S.d&&S.d.reserve;return a.mode==='standby'||list(r&&r.items).some(function(i){return i.kind==='app'&&i.id===a.id})}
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

/* ---------- dialogs: setup, backup ---------- */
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
function freeId(base){var id=base,n=2;while(taken(id))id=base.slice(0,28)+'-'+n++;return id}
function slug(s){
  s=String(s||'').toLowerCase().replace(/æ/g,'ae').replace(/ø/g,'oe').replace(/å/g,'aa').replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'').slice(0,31).replace(/-+$/,'');
  return s.length>=2?s:(s+'-app').replace(/^-/,'');
}
function fromCatalog(c){
  return {catalog:c.id,id:freeId(String(c.id)),name:c.name||c.id,image:c.image||'',mode:c.mode||'always',network:c.network||'bridge',ports:copies(c.ports),folders:copies(c.folders),
    env:envObject(c.env),devices:[],memory_mb:c.memory_mb,web_port:c.web_port,web_path:c.web_path,user:c.user,order:c.order};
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
      else if(taken(out.id))fail(3,t('Der findes allerede en app med det korte navn.'));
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
      KW.toast(editing?t('Ændringerne gemmes. Du kan følge med under Mine apps.'):t('{0} bliver installeret. Du kan følge med under Mine apps.',out.name));
      goMine();KW.store.refresh();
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
    "Henter apps…": "Fetching apps…", "Vis": "Show", "Søg efter en app…": "Search for an app…", "Søg efter en app": "Search for an app",
    "App": "App", "Tilstand": "State", "Start": "Start", "Ingen apps passer.": "No apps match.",
    "Siden kræver JavaScript.": "This page needs JavaScript.",
    "Alle": "All", "Kører": "Running", "Stoppet": "Stopped", "Reserve": "Standby",
    "Stop": "Stop", "Genstart": "Restart", "Log": "Log", "Log for {0}": "Log for {0}", "Se reserven": "See the standby",
    "Start alene": "Start on its own", "Start alene (kun når hovedserveren er nede)": "Start on its own (only when the main server is down)",
    "Opdatér": "Update", "Backup og gendan": "Backup and restore", "Redigér": "Edit", "Fjern": "Remove",
    "Start ikke selv": "Do not start by itself", "Start selv med maskinen": "Start with the machine", "Opsætning": "Setup",
    "Kan ikke styres her": "Cannot be controlled here", "Flere handlinger for {0}": "More actions for {0}", "Hukommelse og processor": "Memory and processor",
    "Det, der bruger tjenesten, er væk et øjeblik.": "Whatever uses the service is gone for a moment.",
    "Det, der bruger tjenesten, holder op med at virke, indtil du starter den igen.": "Whatever uses the service stops working until you start it again.",
    "Genstart {0}?": "Restart {0}?", "Stop {0}?": "Stop {0}?", "Opdatér {0}?": "Update {0}?", "Fjern {0}?": "Remove {0}?",
    "Appen stopper og starter ikke selv igen, før du trykker Start.": "The app stops and will not start again until you press Start.",
    "Den nyeste udgave hentes og startes. Appen er væk et øjeblik. Virker den nye udgave ikke, kommer den gamle tilbage af sig selv.":
        "The newest version is fetched and started. The app is gone for a moment. If the new version does not work, the old one comes back by itself.",
    "Start {0} alene, uden reserven?": "Start {0} on its own, without the standby?",
    "Den er en del af reserven og skal normalt kun startes fra siden Reserve. Kører den to steder samtidig, kan de forstyrre hinanden.":
        "It is part of the standby and should normally only be started from the Standby page. If it runs in two places at once, they can disturb each other.",
    "Start alligevel": "Start anyway", "Jeg ved, at hovedserveren er nede": "I know the main server is down",
    "{0} er startet.": "{0} has been started.", "{0} er stoppet.": "{0} has stopped.", "{0} er genstartet.": "{0} has restarted.",
    "{0} er fjernet. Dens data er gemt.": "{0} has been removed. Its data is kept.",
    "{0} starter nu selv med maskinen.": "{0} now starts with the machine.", "{0} starter ikke længere selv.": "{0} no longer starts by itself.",
    "Startet. Du kan følge med her på siden.": "Started. You can follow along on this page.", "Færdig.": "Done.", "Arbejder…": "Working…",
    "Ukendt": "Unknown", "Kører, men svarer ikke rigtigt": "Running, but not responding properly", "Starter op": "Starting up", "Genstarter": "Restarting",
    "På pause": "Paused", "Fjernes": "Being removed", "Fejlet": "Failed", "Stoppet med fejl": "Stopped with an error", "Ikke oprettet": "Not created",
    "Venter som reserve": "Waiting as standby", "Navnet er optaget": "The name is taken", "En anden container har samme navn": "Another container has the same name",
    "genstartet 1 gang": "restarted 1 time", "genstartet {0} gange": "restarted {0} times", "port {0}": "port {0}",
    "Starter selv": "Starts by itself", "Startes af dig": "Started by you", "Uden Docker": "Without Docker", "Skifter": "Changing",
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
    "{0} kræver opmærksomhed": "{0} needs attention", "{0} apps kræver opmærksomhed": "{0} apps need attention",
    "1 app kører.": "1 app is running.", "{0} apps kører.": "{0} apps are running.",
    "Tilstanden af {0} er ukendt": "The state of {0} is unknown", "{0} apps har ukendt tilstand": "{0} apps have an unknown state",
    "Ingen apps endnu": "No apps yet",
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
    "{0}: færdig.": "{0}: done.",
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
    "Egen app": "Custom app",
    "Installeret": "Installed",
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
    "Ændringerne gemmes. Du kan følge med under Mine apps.": "The changes are being saved. You can follow along under My apps.",
    "{0} bliver installeret. Du kan følge med under Mine apps.": "{0} is being installed. You can follow along under My apps.",
    # Answers from the root helper and machine.py
    "Serverdelen er ikke sat op endnu.": "The server part is not set up yet.", "Serverdelen opdaterer sig selv.": "The server part is updating itself.",
    "Maskinen svarede ikke i tide. Prøv igen om lidt.": "The machine did not answer in time. Try again shortly.",
    "Maskinen gav et svar, siden ikke forstår.": "The machine gave an answer the page does not understand.", "Ukendt app.": "Unknown app.",
    "Loggen findes ikke.": "The log does not exist.", "Tjenesten må ikke stoppes herfra.": "The service must not be stopped from here.",
    "Containeren er låst, fordi en anden tjeneste styrer den": "The container is locked because another service manages it",
}
