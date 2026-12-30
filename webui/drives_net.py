"""The "Network drives" part of the page "Drev" (page_disks puts it in). Everything comes from /api/netdrives, which only
looks at what is written down and asks each server with a short deadline, so a server that is away never holds the page up.

The script runs inside the drives page's own function, so it uses that page's helpers (say, post, form, field, region …).
"""
import api_netdrives


HTML = '<section class="dk-sec" id="netdrev"><div class="dk-h" id="ndHead"></div><div id="ndList"></div></section>'

CSS = r"""
#netdrev,#kopier{margin-top:28px}
.nd-list .r{grid-template-columns:minmax(0,1fr) auto}
.nd-list .who small{overflow-wrap:anywhere}
.nd-acts{display:flex;gap:8px;align-items:center;justify-content:flex-end}
.nd-acts .menu .iconbtn{border:1px solid var(--line)}
.nd-acts .drop{top:auto;bottom:calc(100% + 6px);scroll-margin-top:12px}
.nd-find{margin-top:8px}
.nd-found{margin-top:10px;max-height:240px;overflow:auto}
.nd-found:empty{display:none}
.nd-kind{margin-top:4px}
.nd-kind label{flex:1}
@media (max-width:520px){
 .nd-list .r{grid-template-columns:minmax(0,1fr)}
 .nd-acts{justify-content:flex-start;padding-left:52px}
}
"""

JS = r"""
(function(){
var head=document.getElementById('ndHead'),list=document.getElementById('ndList');
if(!head)return;
var N={d:null,err:null,jobs:[],busy:false,again:false};
function load(){
  if(N.busy){N.again=true;return}
  N.busy=true;
  KW.get('/api/netdrives').then(function(r){if(r&&r.ok){N.d=r;N.err=null}else N.err=r&&r.error||'Det lykkedes ikke.'},function(e){N.err=e.message})
    .then(function(){N.busy=false;show();if(N.again){N.again=false;load()}});
}
var STATE={ok:['ok','Forbundet'],ready:['ok','Klar. Forbindes, når du åbner det'],down:['bad','Serveren svarer ikke'],
  off:['warn','Ikke sat til. Fjern det, og forbind det igen'],unknown:['unk','Tilstanden er ukendt']};
function installJob(){
  var id=N.d&&N.d.install_job;
  return N.jobs.filter(function(j){return j.what==='feature-install'&&j.id===(id||kept('sessionStorage','kw-net-install'))})[0]||(id?{id:id,state:'queued',step:''}:null);
}
function install(){
  post({do:'netdrive',verb:'install'}).then(function(r){kept('sessionStorage','kw-net-install',r.job);KW.store.refresh();load()},
    function(e){KW.toast(e.message,'bad')});
}
function installView(){
  var j=installJob();
  if(j&&running(j))return el('div',{class:'dk-box',role:'status'},el('h3',null,t('Installerer netværksdrev')),
    el('p',null,t('Du kan godt lukke siden imens.')),steps(INSTALL_STEPS,j),el('div',{class:'actions'},logButton(j,t('Installation af netværksdrev'))));
  var failed=j&&j.state==='failed';
  return el('div',{class:'dk-box'+(failed?' bad':'')},el('h3',null,failed?t('Installationen mislykkedes'):t('Netværksdrev er ikke installeret endnu')),
    el('p',null,failed?say(j.error):t('Brug en delt mappe fra en anden maskine i huset, fx en NAS. Kiosk henter det nødvendige med ét tryk.')),
    el('div',{class:'actions'},btn(failed?t('Prøv igen'):t('Installér netværksdrev'),install,'primary','nd-install','download'),
      failed?logButton(j,t('Installation af netværksdrev')):null));
}
function act(body,done){
  post(Object.assign({do:'netdrive'},body)).then(function(r){done(r);load()},function(e){KW.toast(e.message,'bad');load()});
}
function testDrive(x){
  KW.toast(t('Spørger {0}…',x.title));
  act({verb:'test',name:x.name},function(r){KW.toast(r.free!=null?t('{0} virker. {1} ledig',x.title,KW.size(r.free)):t('{0} virker',x.title))});
}
function writeToggle(x){
  KW.confirm({title:x.write?t('Sæt {0} til kun at læse?',x.title):t('Må Kiosk gemme på {0}?',x.title),
    text:x.write?t('Filer på drevet kan stadig åbnes, men ikke ændres herfra.')
      :t('Filer kan så også ændres og slettes herfra. Går forbindelsen væk midt i en gemning, kan den fil blive halv.'),
    button:x.write?t('Kun læse'):t('Tillad at gemme')}).then(function(yes){
      if(yes)act({verb:'write',name:x.name,write:!x.write},function(){KW.toast(t('Gemt'))});
    });
}
function removeDrive(x){
  form({title:t('Fjern {0}?',x.title),ok:t('Fjern'),busy:t('Fjerner…'),danger:true,
    body:[el('p',null,t('Forbindelsen og adgangskoden slettes her. Filerne på den anden maskine røres ikke.'))],
    submit:function(){return post({do:'netdrive',verb:'remove',name:x.name})},
    done:function(){KW.toast(t('{0} er fjernet',x.title));load()}});
}
function row(x){
  var s=STATE[x.state]||STATE.unknown;
  var line=[x.address,x.write?t('Læse og gemme'):t('Kun læse')];
  if(x.free!=null)line.push(t('{0} ledig',KW.size(x.free)));
  var item=function(text,ico,fn,k){return el('button',{type:'button','data-k':k,onclick:fn},KW.icon(ico),el('span',null,text))};
  return el('li',{class:'r'},el('div',{class:'who'},el('span',{class:'mg'},KW.icon('server')),el('div',null,el('b',null,x.title),
      el('small',null,KW.state(s[0],t(s[1]))),el('small',null,line.join(' · ')),
      x.used_by.length?el('small',null,t('Bruges af kopien {0}',x.used_by.join(', '))):null)),
    el('span',{class:'nd-acts'},
      hasFiles&&(x.state==='ok'||x.state==='ready')?el('a',{class:'btn',href:'/files?root='+encodeURIComponent('share:net:'+x.name),'data-k':'nd-open:'+x.name,'aria-label':t('Åbn {0}',x.title)},t('Åbn')):null,
      el('span',{class:'menu end'},el('button',{type:'button',class:'iconbtn','data-menu-toggle':true,'aria-expanded':'false','aria-label':t('Valg for {0}',x.title),'data-k':'nd-menu:'+x.name},KW.icon('dots')),
        el('div',{class:'drop'},item(t('Prøv forbindelsen'),'refresh',function(){testDrive(x)},'nd-test:'+x.name),
          item(x.write?t('Sæt til kun at læse'):t('Tillad at gemme'),x.write?'lock':'pencil',function(){writeToggle(x)},'nd-write:'+x.name),
          item(t('Fjern'),'trash',function(){removeDrive(x)},'nd-del:'+x.name)))));
}

function connect(){
  var picked=null;
  var kind=el('div',{class:'dk-seg nd-kind',role:'radiogroup','aria-label':t('Slags deling')},[['smb','Windows og NAS (SMB)'],['nfs','Linux (NFS)']].map(function(o){
    var input=el('input',{type:'radio',name:'nd-kind',value:o[0]});input.checked=o[0]==='smb';
    return el('label',null,input,el('span',null,t(o[1])));
  }));
  var chosenKind=function(){return kind.querySelector('input:checked').value};
  var server=field(t('Maskinens navn eller IP-adresse'),{type:'text',autocomplete:'off',autocapitalize:'none',spellcheck:'false',placeholder:'192.168.1.20'});
  var found=el('div',{class:'nd-found'}),shareList=el('div',{class:'nd-found'});
  var findButton=el('button',{type:'button',class:'btn nd-find'},KW.icon('search'),el('span',null,t('Find maskiner i huset')));
  var user=field(t('Brugernavn'),{type:'text',autocomplete:'off',autocapitalize:'none',spellcheck:'false'},t('Tomt, hvis mappen er åben uden adgangskode.'));
  var pass=field(t('Adgangskode'),{type:'password',autocomplete:'new-password',maxlength:127});
  var share=field(t('Delt mappe'),{type:'text',autocomplete:'off',autocapitalize:'none',spellcheck:'false'},' ');
  var listButton=el('button',{type:'button',class:'btn nd-find'},KW.icon('folder'),el('span',null,t('Vis maskinens delte mapper')));
  var name=field(t('Hvad skal drevet hedde?'),{type:'text',maxlength:40,autocomplete:'off'});
  var write=checkbox(t('Kiosk må også ændre og gemme filer der'),t('Uden flueben kan filerne kun læses. Vælg det, hvis drevet skal tage imod kopier.'));
  var named=false;
  name.input.addEventListener('input',function(){named=!!name.input.value});
  function suggest(){if(!named)name.input.value=share.input.value.split('/').filter(Boolean).pop()||''}
  share.input.addEventListener('input',suggest);
  function sync(){
    var smb=chosenKind()==='smb';
    user.el.hidden=pass.el.hidden=!smb;
    share.hint.textContent=smb?t('Mappens navn, som det står på den anden maskine, fx backup.'):t('Stien på serveren, fx /srv/backup. NFS har ingen adgangskode: serveren skal tillade denne maskine.');
  }
  kind.addEventListener('change',function(){shareList.replaceChildren();share.input.value='';sync()});
  sync();
  function ask(button,box,waiting,body,done){
    button.disabled=true;
    box.replaceChildren(el('p',{class:'dk-help',role:'status'},waiting));
    post(body).then(function(r){box.replaceChildren();KW.add(box,done(r))},function(e){box.replaceChildren();KW.toast(e.message,'bad')})
      .then(function(){button.disabled=false});
  }
  function choice(group,title,sub,pick){
    var input=el('input',{type:'radio',name:group});
    input.addEventListener('change',pick);
    return el('label',{class:'choice'},input,el('span',null,title,sub?el('small',null,sub):null));
  }
  findButton.addEventListener('click',function(){
    ask(findButton,found,t('Leder… det tager op til et halvt minut.'),{do:'netdrive',verb:'find'},function(r){
      if(!r.servers.length)return el('p',{class:'dk-help'},t('Ingen maskiner med delte mapper svarede. Skriv adressen selv.'));
      return r.servers.map(function(s){
        var kinds=[s.smb?'SMB':null,s.nfs?'NFS':null].filter(Boolean).join(' + ');
        return choice('nd-server',s.name||s.address,s.address+' · '+kinds,function(){
          server.input.value=s.name||s.address;
          kind.querySelector('input[value="'+(s.smb?'smb':'nfs')+'"]').checked=true;shareList.replaceChildren();sync();d.check();
        });
      });
    });
  });
  listButton.addEventListener('click',function(){
    if(!server.input.value.trim()){KW.toast(t('Skriv først maskinens navn eller adresse.'),'bad');return}
    ask(listButton,shareList,t('Spørger…'),{do:'netdrive',verb:'shares',kind:chosenKind(),server:server.input.value.trim(),user:user.input.value,password:pass.input.value},function(r){
      if(!r.shares.length)return el('p',{class:'dk-help'},r.listed?t('Maskinen viser ingen delte mapper.'):t('Maskinen viser ikke sin liste. Skriv navnet selv.'));
      return r.shares.map(function(s){
        return choice('nd-share',s.name,s.note,function(){share.input.value=s.name;suggest();d.check()});
      });
    });
  });
  var d=form({title:t('Forbind en delt mappe'),ok:t('Forbind'),busy:t('Forbinder…'),
    body:[el('label',null,t('Slags deling')),kind,server.el,findButton,found,user.el,pass.el,listButton,shareList,share.el,name.el,write.el],
    ready:function(){return !!(server.input.value.trim()&&share.input.value.trim()&&name.input.value.trim())},
    submit:function(){
      var taken=(N.d?N.d.drives:[]).map(function(x){return x.name}),title=name.input.value.trim();
      var base=slug(title).slice(0,20).replace(/-+$/,'')||'drev',id=base,n=1;
      if(id.length<2)id='drev';
      while(taken.indexOf(id)>=0)id=base+'-'+(++n);
      picked=title;
      return post({do:'netdrive',verb:'add',name:id,title:title,kind:chosenKind(),server:server.input.value.trim(),share:share.input.value.trim(),
        user:chosenKind()==='smb'?user.input.value:'',password:chosenKind()==='smb'?pass.input.value:'',write:write.input.checked});
    },
    done:function(){KW.toast(t('{0} er forbundet',picked));load()}});
}

function show(){
  var d=N.d;
  var can=!!(d&&d.installed&&!d.standby);
  region(head,[can],function(){return [el('h2',null,t('Netværksdrev')),can?btn(t('Forbind en delt mappe'),connect,'','nd-add','plus'):null]});
  var j=installJob();
  region(list,[d&&[d.installed,d.standby,d.drives],N.err,j&&[j.state,j.step,j.error],hasFiles],function(){
    if(!d)return el('div',{class:'dk-box',role:'status'},el('p',null,N.err?say(N.err):t('Henter netværksdrevene…')),
      N.err?el('div',{class:'actions'},btn(t('Prøv igen'),load,'','nd-retry','refresh')):null);
    var out=[];
    if(N.err)out.push(el('div',{class:'banner warn'},KW.shape('warn'),el('div',null,say(N.err))));
    if(d.standby)out.push(el('div',{class:'banner info',role:'status'},el('div',null,t('Reserven kører, eller det kan ikke ses. Lige nu kan netværksdrev kun bruges, ikke ændres.'))));
    if(!d.installed)out.push(installView());
    if(d.drives.length)out.push(el('ul',{class:'rows nd-list'},d.drives.map(row)));
    else if(d.installed)out.push(el('div',{class:'dk-box'},el('h3',null,t('Ingen netværksdrev endnu')),
      el('p',null,t('Forbind en delt mappe fra en NAS eller en computer i huset. Den kan bruges under Filer og til kopier.'))));
    return out;
  });
}
var seen='';
KW.store.on(function(data){
  N.jobs=(data.server&&data.server.jobs)||[];
  var j=installJob(),now=j?j.id+j.state:'';
  if(seen&&now!==seen&&j&&!running(j))load();
  seen=now;
  show();
});
window.addEventListener('kw-copies-changed',load);
setInterval(function(){if(!document.hidden)load()},30000);
show();
load();
})();
"""

SEARCH = [("/disks#netdrev", "Netværksdrev", "nas smb cifs nfs delt mappe forbind server netværk")]

EN = dict(api_netdrives.EN)
EN.update({
    "nas smb cifs nfs delt mappe forbind server netværk": "nas smb cifs nfs shared folder connect server network",
    "Forbundet": "Connected", "Klar. Forbindes, når du åbner det": "Ready. Connects when you open it",
    "Serveren svarer ikke": "The server does not answer", "Ikke sat til. Fjern det, og forbind det igen": "Not set up. Remove it and connect it again",
    "Tilstanden er ukendt": "The state is unknown", "Det lykkedes ikke.": "It did not work.",
    "Installerer netværksdrev": "Installing network drives", "Du kan godt lukke siden imens.": "You can close the page meanwhile.",
    "Installation af netværksdrev": "Installing network drives", "Installationen mislykkedes": "The installation failed",
    "Netværksdrev er ikke installeret endnu": "Network drives are not installed yet",
    "Brug en delt mappe fra en anden maskine i huset, fx en NAS. Kiosk henter det nødvendige med ét tryk.":
        "Use a shared folder from another machine at home, such as a NAS. Kiosk fetches what is needed with one press.",
    "Prøv igen": "Try again", "Installér netværksdrev": "Install network drives",
    "Spørger {0}…": "Asking {0}…", "{0} virker. {1} ledig": "{0} works. {1} free", "{0} virker": "{0} works",
    "Sæt {0} til kun at læse?": "Set {0} to read only?", "Må Kiosk gemme på {0}?": "May Kiosk save on {0}?",
    "Filer på drevet kan stadig åbnes, men ikke ændres herfra.": "Files on the drive can still be opened, but not changed from here.",
    "Filer kan så også ændres og slettes herfra. Går forbindelsen væk midt i en gemning, kan den fil blive halv.":
        "Files can then also be changed and deleted from here. If the connection is lost in the middle of a save, that file may be left half written.",
    "Kun læse": "Read only", "Tillad at gemme": "Allow saving", "Gemt": "Saved", "Fjern {0}?": "Remove {0}?",
    "Fjern": "Remove", "Fjerner…": "Removing…",
    "Forbindelsen og adgangskoden slettes her. Filerne på den anden maskine røres ikke.":
        "The connection and the password are deleted here. The files on the other machine are not touched.",
    "{0} er fjernet": "{0} has been removed", "Læse og gemme": "Read and save", "{0} ledig": "{0} free",
    "Bruges af kopien {0}": "Used by the copy {0}", "Åbn {0}": "Open {0}", "Åbn": "Open", "Valg for {0}": "Choices for {0}",
    "Prøv forbindelsen": "Test the connection", "Sæt til kun at læse": "Set to read only",
    "Slags deling": "Kind of sharing", "Windows og NAS (SMB)": "Windows and NAS (SMB)", "Linux (NFS)": "Linux (NFS)",
    "Maskinens navn eller IP-adresse": "The machine's name or IP address", "Find maskiner i huset": "Find machines at home",
    "Brugernavn": "User name", "Tomt, hvis mappen er åben uden adgangskode.": "Empty if the folder is open without a password.",
    "Adgangskode": "Password", "Delt mappe": "Shared folder", "Vis maskinens delte mapper": "Show the machine's shared folders",
    "Hvad skal drevet hedde?": "What should the drive be called?",
    "Kiosk må også ændre og gemme filer der": "Kiosk may also change and save files there",
    "Uden flueben kan filerne kun læses. Vælg det, hvis drevet skal tage imod kopier.":
        "Without the tick the files can only be read. Tick it if the drive is to receive copies.",
    "Mappens navn, som det står på den anden maskine, fx backup.": "The folder's name as the other machine shows it, such as backup.",
    "Stien på serveren, fx /srv/backup. NFS har ingen adgangskode: serveren skal tillade denne maskine.":
        "The path on the server, such as /srv/backup. NFS has no password: the server must allow this machine.",
    "Leder… det tager op til et halvt minut.": "Looking… this takes up to half a minute.",
    "Ingen maskiner med delte mapper svarede. Skriv adressen selv.": "No machines with shared folders answered. Type the address yourself.",
    "Skriv først maskinens navn eller adresse.": "Type the machine's name or address first.", "Spørger…": "Asking…",
    "Maskinen viser ingen delte mapper.": "The machine shows no shared folders.",
    "Maskinen viser ikke sin liste. Skriv navnet selv.": "The machine does not show its list. Type the name yourself.",
    "Forbind en delt mappe": "Connect a shared folder", "Forbind": "Connect", "Forbinder…": "Connecting…",
    "{0} er forbundet": "{0} is connected", "Netværksdrev": "Network drives",
    "Henter netværksdrevene…": "Fetching the network drives…",
    "Reserven kører, eller det kan ikke ses. Lige nu kan netværksdrev kun bruges, ikke ændres.":
        "The standby is running, or that cannot be seen. Right now network drives can only be used, not changed.",
    "Ingen netværksdrev endnu": "No network drives yet",
    "Forbind en delt mappe fra en NAS eller en computer i huset. Den kan bruges under Filer og til kopier.":
        "Connect a shared folder from a NAS or a computer at home. It can be used under Files and for copies.",
})
