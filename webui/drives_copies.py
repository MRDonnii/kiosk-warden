"""The "Folder copies" part of the page "Drev" (page_disks puts it in). The list comes from /api/copies, which only reads
what is written down on the system disk; a drive is touched only when versions are browsed or a job runs.

The script runs inside the drives page's own function, so it uses that page's helpers (say, post, form, field, region …).
"""
import api_folderbackup


HTML = '<section class="dk-sec" id="kopier"><div class="dk-h" id="cpHead"></div><div id="cpList"></div></section>'

CSS = r"""
.cp-box h3{margin-bottom:2px}
.cp-lines{list-style:none;margin:10px 0 0;padding:0;display:grid;gap:6px;font-size:13.5px}
.cp-lines li{display:flex;gap:8px;align-items:baseline;min-width:0;overflow-wrap:anywhere}
.cp-lines .st{flex:none;align-self:center}
.cp-night{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:44px;margin-top:10px;border-top:1px solid var(--line);padding-top:10px}
.cp-night span{min-width:0}
.cp-night small{display:block;color:var(--ink2);font-size:13px}
.cp-box>.actions{align-items:center}
.cp-box .menu .iconbtn{border:1px solid var(--line)}
.cp-box .menu .drop{top:auto;bottom:calc(100% + 6px);scroll-margin-top:12px}
.cp-pick{border:1px solid var(--line);border-radius:14px;padding:10px 12px;margin-top:8px;background:var(--panel)}
.cp-pick .field{max-width:none}
.cp-rows{list-style:none;margin:8px 0 0;padding:0;max-height:230px;overflow:auto}
.cp-rows li{display:flex;align-items:center;gap:8px;min-height:44px;border-top:1px solid var(--line)}
.cp-rows li:first-child{border-top:0}
.cp-rows .cp-name{flex:1;min-width:0;overflow-wrap:anywhere;display:flex;gap:8px;align-items:center}
.cp-rows .cp-name svg.i{flex:none}
.cp-rows button.cp-name{border:0;background:none;text-align:left;min-height:44px;padding:0;font-weight:600}
.cp-rows small{color:var(--ink2);white-space:nowrap}
.cp-crumbs{display:flex;flex-wrap:wrap;gap:4px;align-items:center;margin-top:10px}
.cp-crumbs button{min-height:36px;padding:0 10px;border:1px solid var(--line);border-radius:var(--r);background:var(--panel);font-weight:600}
@media (max-width:760px){.cp-crumbs button{min-height:44px}.cp-rows small{display:none}}
"""

JS = r"""
(function(){
var head=document.getElementById('cpHead'),list=document.getElementById('cpList');
if(!head)return;
var C={d:null,err:null,jobs:[],busy:false,again:false},seen={};
function load(){
  if(C.busy){C.again=true;return}
  C.busy=true;
  KW.get('/api/copies').then(function(r){if(r&&r.ok){C.d=r;C.err=null}else C.err=r&&r.error||'Det lykkedes ikke.'},function(e){C.err=e.message})
    .then(function(){C.busy=false;show();if(C.again){C.again=false;load()}});
}
function act(body,done){
  post(Object.assign({do:'copies'},body)).then(function(r){if(done)done(r);KW.store.refresh();load()},function(e){KW.toast(e.message,'bad');load()});
}
var DOING={'fbackup-run':'Kopierer','fbackup-verify':'Læser kopien efter','fbackup-restore':'Gendanner'};
function hourText(h){return (h<10?'0':'')+h+':00'}
function when(version){
  var m=/^(\d{4})-(\d\d)-(\d\d)_(\d\d)(\d\d)/.exec(version);
  if(!m)return version;
  var d=new Date(+m[1],m[2]-1,+m[3],+m[4],+m[5]);
  return d.toLocaleDateString(KW.locale,{weekday:'short',day:'numeric',month:'short',year:'numeric'})+' '+hourText(d.getHours()).slice(0,2)+':'+m[5];
}
function line(kind,text){return el('li',null,KW.shape(kind),el('span',null,text))}
function lines(c){
  var out=[],newest=c.versions[0];
  if(c.ok_at)out.push(line(c.error?'warn':'ok',t('Sidste hele kopi {0}',KW.ago(c.ok_at))+(newest?' · '+t('{0} filer',KW.num(newest.files,0)):'')));
  else out.push(line('unk',t('Der er ikke lavet en hel kopi endnu')));
  if(c.error)out.push(line('bad',say(c.error)));
  if(c.hold)out.push(line('warn',say(c.hold)));
  if(c.waiting&&!c.job)out.push(line('warn',t('Venter: reserven går forud.')));
  var v=c.verify;
  if(v)out.push(line(v.bad?'bad':'ok',v.bad?t('Efterlæst {0}: {1} filer kunne ikke læses rigtigt',KW.ago(v.at),v.bad):t('Efterlæst {0}: alle {1} filer kunne læses',KW.ago(v.at),KW.num(v.files,0))));
  else if(c.ok_at)out.push(line('unk',t('Ikke efterlæst endnu. Det sker en gang om måneden.')));
  if(c.links===false)out.push(line('warn',t('Drevet kan ikke dele uændrede filer mellem udgaver, så hver udgave fylder det hele.')));
  if(c.cannot)out.push(line('warn',t('{0} filer kan ikke ligge på det drev (navnet eller størrelsen) og er ikke med.',c.cannot)));
  if(!c.dest_name)out.push(line('bad',t('Drevet til kopien er ikke til stede.')));
  return el('ul',{class:'cp-lines'},out);
}
function night(c){
  var sw=el('button',{type:'button',class:'sw',role:'switch','aria-checked':String(c.enabled),'aria-label':t('Kør {0} selv hver nat',c.title),'data-k':'cp-sw:'+c.name,disabled:C.d.standby||null,
    onclick:function(){sw.disabled=true;act({verb:'edit',name:c.name,enabled:!c.enabled})}});
  return el('div',{class:'cp-night'},el('span',null,el('b',null,c.enabled?t('Kører selv hver nat kl. {0}',hourText(c.hour)):t('Kører ikke selv')),
    el('small',null,t('Gemmer de seneste {0} udgaver og en for hver af {1} måneder',c.keep,c.months))),sw);
}
function removeCopy(c){
  form({title:t('Fjern {0}?',c.title),ok:t('Fjern'),busy:t('Fjerner…'),danger:true,
    body:[el('p',null,t('Kiosk holder op med at lave kopien. Det, der allerede ligger på drevet, bliver liggende.'))],
    submit:function(){return post({do:'copies',verb:'remove',name:c.name})},
    done:function(){KW.toast(t('{0} er fjernet',c.title));load();window.dispatchEvent(new Event('kw-copies-changed'))}});
}
function card(c){
  var job=C.jobs.filter(function(j){return c.job&&j.id===c.job.id})[0]||(c.job?{id:c.job.id,state:'running',step:''}:null);
  var item=function(text,ico,fn,k){return el('button',{type:'button','data-k':k,onclick:fn},KW.icon(ico),el('span',null,text))};
  var busy=!!job&&running(job),still=C.d.standby;
  return el('article',{class:'dk-box cp-box'+(c.error?' bad':'')},el('h3',null,c.title),
    el('p',null,t('{0} → {1}',c.folders.join(', '),c.dest_name?say(c.dest_name):t('ukendt drev'))),
    busy?el('div',{class:'job',role:'status'},el('div',null,el('b',null,t(DOING[c.job?c.job.what:job.what]||'Arbejder')),job.state==='queued'?t('Venter på tur'):job.step?say(job.step):t('Går i gang…')),
      el('div',{class:'bar',role:'progressbar'},el('i'))):null,
    lines(c),night(c),
    el('div',{class:'actions'},
      btn(t('Kopiér nu'),function(e){e.currentTarget.disabled=true;act({verb:'run',name:c.name},function(r){seen[r.job]=1;KW.toast(t('Kopien er startet'))})},'primary','cp-run:'+c.name),
      c.versions.length?btn(t('Gendan filer'),function(){restore(c)},'','cp-back:'+c.name,'arrow-back-up'):null,
      c.hold?btn(t('Det er i orden'),function(){act({verb:'edit',name:c.name,release:true})},'','cp-ok:'+c.name):null,
      busy?logButton(job,c.title):null,
      el('span',{class:'menu end'},el('button',{type:'button',class:'iconbtn','data-menu-toggle':true,'aria-expanded':'false','aria-label':t('Valg for {0}',c.title),'data-k':'cp-menu:'+c.name},KW.icon('dots')),
        el('div',{class:'drop'},c.ok_at&&!still?item(t('Læs kopien efter nu'),'check',function(){act({verb:'verify',name:c.name},function(){KW.toast(t('Efterlæsningen er startet'))})},'cp-verify:'+c.name):null,
          item(t('Indstillinger'),'settings',function(){settings(c)},'cp-set:'+c.name),item(t('Fjern'),'trash',function(){removeCopy(c)},'cp-del:'+c.name)))));
}
function choices(hour,keep,months){
  var at=field(t('Klokken'),{options:Array.from({length:24},function(_,h){return [String(h),hourText(h),h===hour]})});
  var k=field(t('Antal udgaver, der gemmes'),{type:'number',min:1,max:365,value:String(keep),inputmode:'numeric'});
  var m=field(t('Gem desuden en udgave for hver måned (antal måneder)'),{type:'number',min:0,max:120,value:String(months),inputmode:'numeric'});
  return {at:at,keep:k,months:m,
    ready:function(){var a=Number(k.input.value),b=Number(m.input.value);return k.input.value!==''&&a>=1&&a<=365&&m.input.value!==''&&b>=0&&b<=120},
    spec:function(){return {hour:Number(at.input.value),keep:Number(k.input.value),months:Number(m.input.value)}}};
}
function settings(c){
  var ch=choices(c.hour,c.keep,c.months);
  form({title:t('Indstillinger for {0}',c.title),ok:t('Gem'),busy:t('Gemmer…'),body:[ch.at.el,ch.keep.el,ch.months.el],ready:ch.ready,
    submit:function(){return post(Object.assign({do:'copies',verb:'edit',name:c.name},ch.spec()))},
    done:function(){KW.toast(t('Gemt'));load()}});
}

/* ---- choosing folders: the same folders as under Files, one level at a time */
function picker(add){
  var box=el('div',{class:'cp-pick'}),roots=[],at={root:'',path:''};
  var select=el('select',{class:'field','aria-label':t('Vælg fra')}),crumbs=el('div',{class:'cp-crumbs'}),rows=el('ul',{class:'cp-rows'});
  var choose=el('button',{type:'button',class:'btn',disabled:true},KW.icon('plus'),el('span',null,t('Tag denne mappe med')));
  KW.add(box,select,crumbs,rows,choose);
  function rootName(r){return r.kind==='place'?t(r.name):r.name}
  function open(path){
    at.path=path;choose.disabled=true;
    var root=roots.filter(function(r){return r.id===at.root})[0];
    var parts=path?path.split('/'):[];
    crumbs.replaceChildren();
    KW.add(crumbs,[rootName(root)].concat(parts).map(function(name,i){return el('button',{type:'button',onclick:function(){open(parts.slice(0,i).join('/'))}},name)}));
    rows.replaceChildren(el('li',{role:'status'},t('Henter…')));
    KW.get('/api/files/list?root='+encodeURIComponent(at.root)+'&path='+encodeURIComponent(path)).then(function(r){
      rows.replaceChildren();
      if(!r.ok){rows.appendChild(el('li',null,say(r.error)));return}
      choose.disabled=false;
      var folders=r.folder.entries.filter(function(e){return e.dir&&!e.link&&!e.unusable});
      KW.add(rows,folders.length?folders.map(function(e){
        return el('li',null,el('button',{type:'button',class:'cp-name',onclick:function(){open(path?path+'/'+e.name:e.name)}},KW.icon('folder'),el('span',null,e.name)));
      }):el('li',null,el('span',{class:'muted'},t('Ingen undermapper'))));
    },function(e){rows.replaceChildren(el('li',null,e.message))});
  }
  select.addEventListener('change',function(){at.root=select.value;open('')});
  choose.addEventListener('click',function(){
    var root=roots.filter(function(r){return r.id===at.root})[0];
    add({root:at.root,path:at.path,label:[rootName(root)].concat(at.path?at.path.split('/'):[]).join(' / ')});
  });
  KW.get('/api/files/roots').then(function(r){
    roots=(r.ok?r.roots:[]).filter(function(x){return !x.error});
    KW.add(select,roots.map(function(x){return el('option',{value:x.id},rootName(x))}));
    if(roots.length){at.root=roots[0].id;open('')}
    else rows.replaceChildren(el('li',null,r.ok?t('Der er ingen mapper at vælge fra endnu.'):say(r.error)));
  },function(e){rows.replaceChildren(el('li',null,e.message))});
  return box;
}
function newCopy(){
  var chosen=[],chosenList=el('ul',{class:'cp-rows'}),d;
  function drawChosen(){
    chosenList.replaceChildren();
    KW.add(chosenList,chosen.map(function(x,i){return el('li',null,el('span',{class:'cp-name'},KW.icon('folder'),el('span',null,x.label)),
      el('button',{type:'button',class:'iconbtn','aria-label':t('Fjern {0}',x.label),onclick:function(){chosen.splice(i,1);drawChosen();d.check()}},KW.icon('x')))}));
  }
  var name=field(t('Hvad skal kopien hedde?'),{type:'text',maxlength:40,autocomplete:'off',placeholder:t('fx Familiens billeder')});
  var dest=field(t('Hvor skal kopien ligge?'),{options:C.d.targets.map(function(x){return [x.type+':'+x.id,say(x.name)+(x.type==='net'?' ('+t('netværksdrev')+')':'')]})},
    t('Det skal være et andet drev end det, mapperne ligger på.'));
  var on=checkbox(t('Kør selv hver nat'),t('Uden flueben laves der kun en kopi, når du trykker Kopiér nu.'),false);
  var ch=choices(2,14,6);
  var pick=picker(function(item){
    if(!chosen.some(function(x){return x.root===item.root&&x.path===item.path}))chosen.push(item);
    drawChosen();d.check();
  });
  var made='';
  d=form({title:t('Ny kopi af mapper'),ok:t('Opret kopien'),busy:t('Opretter…'),
    body:[name.el,el('label',null,t('Mapper, der skal kopieres')),chosenList,pick,dest.el,on.el,
      el('details',null,el('summary',null,KW.icon('chevron-down'),t('Flere valg')),[ch.at.el,ch.keep.el,ch.months.el])],
    ready:function(){return !!(name.input.value.trim()&&chosen.length&&dest.input.value&&ch.ready())},
    submit:function(){
      made=name.input.value.trim();
      var taken=C.d.copies.map(function(x){return x.name}),base=slug(made).slice(0,20).replace(/-+$/,''),id,n=1;
      if(base.length<2)base='kopi';
      id=base;
      while(taken.indexOf(id)>=0)id=base+'-'+(++n);
      var at=dest.input.value.indexOf(':');
      return post(Object.assign({do:'copies',verb:'add',name:id,title:made,enabled:on.input.checked,
        sources:chosen.map(function(x){return {root:x.root,path:x.path}}),
        dest:{type:dest.input.value.slice(0,at),id:dest.input.value.slice(at+1)}},ch.spec()));
    },
    done:function(){KW.toast(t('{0} er oprettet. Tryk Kopiér nu for den første kopi.',made));load();window.dispatchEvent(new Event('kw-copies-changed'))}});
}

/* ---- restoring: browse an older version, take one file or folder back beside the original */
function restore(c){
  var version=el('select',{class:'field','aria-label':t('Udgave')},c.versions.map(function(v){
    return el('option',{value:v.version},when(v.version)+' · '+t('{0} filer',KW.num(v.files,0))+(v.complete?'':' · '+t('ikke hel')))}));
  var crumbs=el('div',{class:'cp-crumbs'}),rows=el('ul',{class:'cp-rows'}),path='',labels={},d;
  function back(rel,label){
    KW.confirm({title:t('Gendan {0}?',label),text:t('Den lægges ved siden af den nuværende med "gendannet" og datoen i navnet. Intet bliver skrevet over.'),button:t('Gendan')}).then(function(yes){
      if(yes)act({verb:'restore',name:c.name,version:version.value,path:rel},function(r){seen[r.job]=1;d.close();KW.toast(t('Gendannelsen er startet'))});
    });
  }
  function open(to){
    path=to;
    var parts=to?to.split('/'):[];
    crumbs.replaceChildren();
    KW.add(crumbs,[t('Kopien')].concat(parts.map(function(p,i){return i?p:labels[p]||p})).map(function(name,i){
      return el('button',{type:'button',onclick:function(){open(parts.slice(0,i).join('/'))}},name)}));
    rows.replaceChildren(el('li',{role:'status'},t('Henter…')));
    var asked=version.value+'/'+to;
    KW.get('/api/copies/browse?name='+encodeURIComponent(c.name)+'&version='+encodeURIComponent(version.value)+'&path='+encodeURIComponent(to)).then(function(r){
      if(asked!==version.value+'/'+path)return;
      rows.replaceChildren();
      if(!r.ok){rows.appendChild(el('li',null,say(r.error)));return}
      KW.add(rows,r.entries.length?r.entries.map(function(e){
        if(e.label)labels[e.name]=e.label;
        var label=e.label||e.name,rel=to?to+'/'+e.name:e.name;
        var title=[KW.icon(e.dir?'folder':'file-text'),el('span',null,label)];
        return el('li',null,e.dir&&!e.unusable?el('button',{type:'button',class:'cp-name',onclick:function(){open(rel)}},title):el('span',{class:'cp-name'},title),
          el('small',null,e.size!=null?KW.size(e.size):''),
          e.unusable?null:el('button',{type:'button',class:'btn','aria-label':t('Gendan {0}',label),onclick:function(){back(rel,label)}},t('Gendan')));
      }):el('li',null,el('span',{class:'muted'},t('Mappen er tom'))));
      if(r.total>r.entries.length)rows.appendChild(el('li',null,el('span',{class:'muted'},t('Kun de første {0} vises.',r.entries.length))));
    },function(e){rows.replaceChildren(el('li',null,e.message))});
  }
  version.addEventListener('change',function(){open('')});
  d=KW.dialog({title:t('Gendan fra {0}',c.title),sub:t('Vælg en udgave, og find filen eller mappen.'),body:[version,crumbs,rows],wide:true});
  open('');
}

function show(){
  var d=C.d,can=!!(d&&d.ready&&!d.standby&&d.targets.length);
  region(head,[can],function(){return [el('h2',null,t('Kopier af mapper')),can?btn(t('Ny kopi'),newCopy,'','cp-add','plus'):null]});
  var mine=C.jobs.filter(function(j){return String(j.what).indexOf('fbackup-')===0}).map(function(j){return [j.id,j.state,j.step]});
  region(list,[d,C.err,mine],function(){
    if(!d)return el('div',{class:'dk-box',role:'status'},el('p',null,C.err?say(C.err):t('Henter kopierne…')),
      C.err?el('div',{class:'actions'},btn(t('Prøv igen'),load,'','cp-retry','refresh')):null);
    var out=[];
    if(C.err)out.push(el('div',{class:'banner warn'},KW.shape('warn'),el('div',null,say(C.err))));
    if(d.standby&&d.copies.length)out.push(el('div',{class:'banner info',role:'status'},el('div',null,t('Reserven går forud: lige nu startes der ingen kopier.'))));
    if(d.copies.length)out=out.concat(d.copies.map(card));
    else out.push(el('div',{class:'dk-box'},el('h3',null,t('Ingen kopier endnu')),
      el('p',null,d.targets.length?t('Vælg mapper, der skal kopieres til et andet drev, med ældre udgaver gemt.')
        :t('Der skal være et drev mere at kopiere til: tag en disk i brug, eller forbind et netværksdrev, hvor Kiosk må gemme.'))));
    return out;
  });
}
KW.store.on(function(data){
  var was=JSON.stringify(C.jobs.filter(function(j){return String(j.what).indexOf('fbackup-')===0&&running(j)}).map(function(j){return j.id}));
  C.jobs=(data.server&&data.server.jobs)||[];
  C.jobs.forEach(function(j){
    if(String(j.what).indexOf('fbackup-')!==0)return;
    if(running(j)){seen[j.id]=1;return}
    if(seen[j.id]){
      delete seen[j.id];
      if(j.what==='fbackup-restore'&&j.state==='ok')KW.toast(t('Gendannet. Den ligger ved siden af den nuværende.'));
      else if(j.state==='failed')KW.toast(say(j.error),'bad');
      load();
    }
  });
  if(was!==JSON.stringify(C.jobs.filter(function(j){return String(j.what).indexOf('fbackup-')===0&&running(j)}).map(function(j){return j.id})))load();
  show();
});
window.addEventListener('kw-copies-changed',load);
setInterval(function(){if(!document.hidden)load()},30000);
show();
load();
})();
"""

SEARCH = [("/disks#kopier", "Kopier af mapper", "backup sikkerhedskopi gendan udgaver nat kopi")]

EN = dict(api_folderbackup.EN)
EN.update({
    "backup sikkerhedskopi gendan udgaver nat kopi": "backup copy restore versions night",
    "Det lykkedes ikke.": "It did not work.", "Kopierer": "Copying", "Læser kopien efter": "Reading the copy back", "Gendanner": "Restoring",
    "Arbejder": "Working", "Sidste hele kopi {0}": "Last complete copy {0}", "{0} filer": "{0} files",
    "Der er ikke lavet en hel kopi endnu": "No complete copy has been made yet", "Venter: reserven går forud.": "Waiting: the standby comes first.",
    "Efterlæst {0}: {1} filer kunne ikke læses rigtigt": "Read back {0}: {1} files could not be read correctly",
    "Efterlæst {0}: alle {1} filer kunne læses": "Read back {0}: all {1} files could be read",
    "Ikke efterlæst endnu. Det sker en gang om måneden.": "Not read back yet. That happens once a month.",
    "Drevet kan ikke dele uændrede filer mellem udgaver, så hver udgave fylder det hele.":
        "The drive cannot share unchanged files between versions, so every version takes the full space.",
    "{0} filer kan ikke ligge på det drev (navnet eller størrelsen) og er ikke med.": "{0} files cannot be kept on that drive (name or size) and are not included.",
    "Drevet til kopien er ikke til stede.": "The drive for the copy is not there.",
    "Kør {0} selv hver nat": "Run {0} by itself every night", "Kører selv hver nat kl. {0}": "Runs by itself every night at {0}",
    "Kører ikke selv": "Does not run by itself", "Gemmer de seneste {0} udgaver og en for hver af {1} måneder": "Keeps the latest {0} versions and one for each of {1} months",
    "Fjern {0}?": "Remove {0}?", "Fjern": "Remove", "Fjern {0}": "Remove {0}", "Fjerner…": "Removing…",
    "Kiosk holder op med at lave kopien. Det, der allerede ligger på drevet, bliver liggende.": "Kiosk stops making the copy. What is already on the drive stays there.",
    "{0} er fjernet": "{0} has been removed", "{0} → {1}": "{0} → {1}", "ukendt drev": "unknown drive", "Venter på tur": "Waiting its turn",
    "Går i gang…": "Starting…", "Kopiér nu": "Copy now", "Kopien er startet": "The copy has started", "Gendan filer": "Restore files",
    "Det er i orden": "That is all right", "Valg for {0}": "Choices for {0}", "Læs kopien efter nu": "Read the copy back now",
    "Efterlæsningen er startet": "The read-back has started", "Indstillinger": "Settings", "Klokken": "Time of day",
    "Antal udgaver, der gemmes": "Number of versions kept",
    "Gem desuden en udgave for hver måned (antal måneder)": "Also keep one version for each month (number of months)",
    "Indstillinger for {0}": "Settings for {0}", "Gem": "Save", "Gemmer…": "Saving…", "Gemt": "Saved", "Vælg fra": "Pick from",
    "Tag denne mappe med": "Include this folder", "Henter…": "Fetching…", "Ingen undermapper": "No subfolders",
    "Der er ingen mapper at vælge fra endnu.": "There are no folders to pick from yet.",
    "Hvad skal kopien hedde?": "What should the copy be called?", "fx Familiens billeder": "such as Family photos",
    "Hvor skal kopien ligge?": "Where should the copy be kept?", "netværksdrev": "network drive",
    "Det skal være et andet drev end det, mapperne ligger på.": "It must be another drive than the one the folders are on.",
    "Kør selv hver nat": "Run by itself every night",
    "Uden flueben laves der kun en kopi, når du trykker Kopiér nu.": "Without the tick a copy is only made when you press Copy now.",
    "Ny kopi af mapper": "New folder copy", "Opret kopien": "Create the copy", "Opretter…": "Creating…",
    "Mapper, der skal kopieres": "Folders to copy", "Flere valg": "More choices",
    "{0} er oprettet. Tryk Kopiér nu for den første kopi.": "{0} is created. Press Copy now for the first copy.",
    "Udgave": "Version", "ikke hel": "not complete", "Gendan {0}?": "Restore {0}?",
    "Den lægges ved siden af den nuværende med \"gendannet\" og datoen i navnet. Intet bliver skrevet over.":
        "It is put beside the current one, with \"gendannet\" and the date in its name. Nothing is overwritten.",
    "Gendan": "Restore", "Gendannelsen er startet": "The restore has started", "Kopien": "The copy", "Mappen er tom": "The folder is empty",
    "Kun de første {0} vises.": "Only the first {0} are shown.", "Gendan {0}": "Restore {0}",
    "Gendan fra {0}": "Restore from {0}", "Vælg en udgave, og find filen eller mappen.": "Pick a version and find the file or folder.",
    "Kopier af mapper": "Folder copies", "Ny kopi": "New copy", "Henter kopierne…": "Fetching the copies…",
    "Reserven går forud: lige nu startes der ingen kopier.": "The standby comes first: no copies are started right now.",
    "Ingen kopier endnu": "No copies yet",
    "Vælg mapper, der skal kopieres til et andet drev, med ældre udgaver gemt.": "Pick folders to copy to another drive, keeping older versions.",
    "Der skal være et drev mere at kopiere til: tag en disk i brug, eller forbind et netværksdrev, hvor Kiosk må gemme.":
        "Another drive is needed to copy to: take a disk into use, or connect a network drive that Kiosk may save on.",
    "Gendannet. Den ligger ved siden af den nuværende.": "Restored. It is beside the current one.",
    # sentences the helper stores about a copy, with numbers in them
    "Arbejder: {0} filer set": "Working: {0} files seen", "Tæller filerne og ser, om der er plads": "Counting the files and checking the room",
    "Kopierer filerne": "Copying the files", "Skriver det hele færdigt på drevet": "Finishing the writing on the drive",
    "Læser alle filer i den nyeste udgave": "Reading every file of the newest version",
    "Der er ikke plads: kopien skal bruge {0} GB, og der er {1} GB ledig, hvoraf {2} GB altid holdes fri. Intet gammelt er slettet. Gem færre udgaver, eller brug et større drev.":
        "There is no room: the copy needs {0} GB and there are {1} GB free, of which {2} GB are always kept free. Nothing old was deleted. Keep fewer versions, or use a larger drive.",
    "Kopien blev lavet, men {0} filer kunne ikke læses (se jobbets log). De gamle udgaver er beholdt.":
        "The copy was made, but {0} files could not be read (see the job's log). The old versions are kept.",
    "Der er kun {0} filer mod {1} sidst. Intet gammelt slettes, før du har set efter og trykket på, at det er i orden.":
        "There are only {0} files against {1} last time. Nothing old is deleted until you have looked and pressed that it is all right.",
    "{0} filer i kopien kunne ikke læses rigtigt. Intet gammelt bliver slettet. Tjek drevet, kør en ny kopi, og læs den efter.":
        "{0} files in the copy could not be read correctly. Nothing old is deleted. Check the drive, run a new copy, and read it back.",
})
