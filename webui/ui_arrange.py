"""The arranging part of the home screen: the icons in the user's own order, folders, own shortcuts and names,
hidden icons, the switches for the small cards and the search. Part of page_home: its JS runs in the same
function, after the list of apps and before the page listens to the store."""

CSS = r"""
.hm-list .hm-app,.hm-app[data-key]{-webkit-touch-callout:none;-webkit-user-select:none;user-select:none;touch-action:manipulation}
.hm-app img{-webkit-user-drag:none}
button.hm-app{border:0;background:transparent;font:inherit;font-weight:650;font-size:14px;cursor:pointer}
.hm-apps>.hm-app[href="/store"]{order:9999}
.hm-fold{display:grid;grid-template-columns:repeat(2,26px);grid-auto-rows:26px;gap:4px;place-content:center;width:66px;height:66px;border-radius:17px;background:var(--glass);border:1px solid var(--glass-line)}
.hm-fold>*{width:26px;height:26px}
.hm-fold>img{display:block}
.hm-fold>.hm-letter{display:grid;place-items:center;line-height:1}
.hm-ghost .hm-name{visibility:hidden}
:root:has(.hm.edit) .kw-toast{top:16px;bottom:auto}
.hm-ic .hm-fold>img,.hm-ic .hm-fold>.hm-letter{width:26px;height:26px;border-radius:7px;font-size:13px;padding:0;box-shadow:none}
.hm-ic .hm-fold>img.pic{padding:3px}
.hm-ic>img.own{width:66px;height:66px;object-fit:cover;background:var(--panel)}
.hm-app.drag-src{visibility:hidden}
.hm-app.into .hm-ic{transform:scale(1.18);outline:3px solid var(--scene-ink);outline-offset:3px;border-radius:17px}
.hm-ghost{position:fixed;left:0;top:0;z-index:70;pointer-events:none;margin:0;color:var(--scene-ink);opacity:.95;will-change:transform;filter:drop-shadow(0 12px 14px rgba(0,8,18,.45))}
dialog .hm-ghost{color:var(--ink)}
.hm-ghost .hm-ic{transform:scale(1.12)}
.hm.edit .hm-app{cursor:grab}
.hm.edit .hm-app[data-key]{-webkit-user-select:none;user-select:none}
@media (prefers-reduced-motion:no-preference){
 .hm.edit .hm-app[data-key] .hm-ic{animation:hm-wiggle .5s ease-in-out infinite alternate}
 .hm.edit .hm-app[data-key]:nth-child(even) .hm-ic{animation-delay:-.25s}
 .hm.edit .hm-app:focus-visible .hm-ic,.hm.edit .hm-app.into .hm-ic{animation:none}
}
@keyframes hm-wiggle{from{transform:rotate(-1.4deg)}to{transform:rotate(1.4deg)}}
.hm-hidden{grid-column:1/-1;order:10000;background:var(--panel);color:var(--ink);border-radius:16px;padding:10px 12px}
.hm-bar-edit{position:fixed;z-index:26;left:50%;transform:translateX(-50%);bottom:108px;width:max-content;max-width:min(680px,calc(100vw - 24px));background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:18px;padding:12px 14px;box-shadow:0 18px 44px rgba(0,8,18,.4)}
.hm.edit{padding-bottom:270px}
.hm-bar-edit p{font-size:13px;color:var(--ink2);margin:0 0 8px;width:0;min-width:100%}
.hm-bar-edit div,.hm-hidden div{display:flex;flex-wrap:wrap;gap:8px}
.hm-bar-edit .btn,.hm-hidden .btn{min-height:44px}
.hm-bar-edit .btn.primary{margin-left:auto}
.hm-hidden b{display:block;margin-bottom:8px;font-size:13.5px}
.hm-hidden .btn{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hm .hm-bar-edit :focus-visible,.hm .hm-hidden :focus-visible{outline-color:var(--accent)}
.hm-empty{grid-column:1/-1;font-size:14px;padding:4px 10px}
.hm-custom{justify-self:end;display:inline-flex;align-items:center;gap:8px;min-height:44px;padding:0 14px;border-radius:12px;color:inherit;font-weight:650;font-size:13.5px;cursor:pointer}
.hm-custom svg.i{width:16px;height:16px}
.hm-folder-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(92px,1fr));gap:8px 4px;min-height:110px;align-content:start}
.hm-folder-grid .hm-app{color:var(--ink)}
.kw-dlg .hm-app.into .hm-ic{outline:0;transform:none}
.hm-colours{display:flex;flex-wrap:wrap;gap:8px;margin:4px 0}
.hm-colours label{position:relative;margin:0;width:44px;height:44px}
.hm-colours input{position:absolute;opacity:0;inset:0;margin:0;cursor:pointer}
.hm-colours span{display:block;width:44px;height:44px;border-radius:12px;pointer-events:none}
.hm-colours input:checked+span{box-shadow:inset 0 0 0 3px var(--panel),0 0 0 3px var(--ink)}
.hm-colours input:focus-visible+span{outline:2px solid var(--accent);outline-offset:4px}
.hm-colours .c0{background:var(--tile0)}.hm-colours .c1{background:var(--tile1)}.hm-colours .c2{background:var(--tile2)}
.hm-colours .c3{background:var(--tile3)}.hm-colours .c4{background:var(--tile4)}.hm-colours .c5{background:var(--tile5)}
.hm-preview{display:flex;gap:14px;align-items:center;margin:14px 0 0}
.hm-preview .hm-ic{flex:none}
.hm-switch{display:flex;align-items:center;justify-content:space-between;gap:14px;min-height:52px;border-bottom:1px solid var(--line)}
.find-list .hm-found .hm-ic{width:24px;height:24px;flex:none;transition:none}
.find-list .hm-found .hm-ic>*{width:24px;height:24px;border-radius:6px;font-size:13px;padding:0;box-shadow:none}
@media (max-width:760px){
 button.hm-app{font-size:12.5px}
 .hm-ic>img.own{width:58px;height:58px}
 .hm-fold{grid-template-columns:repeat(2,22px);grid-auto-rows:22px;border-radius:15px;width:58px;height:58px}
 .hm-ic .hm-fold>img,.hm-ic .hm-fold>.hm-letter,.hm-fold>*{width:22px;height:22px;border-radius:6px;font-size:12px}
 .hm-bar-edit{left:8px;right:8px;transform:none;width:auto;max-width:none;bottom:calc(88px + env(safe-area-inset-bottom));padding:10px}
 .hm-bar-edit p{font-size:12px}
 .hm-bar-edit .btn{flex:1 1 40%;justify-content:center;padding:0 8px}
 .hm.edit{padding-bottom:calc(330px + env(safe-area-inset-bottom))}
 .hm-custom{justify-self:center}
 .hm-bar-edit .btn.primary{margin-left:0}
}
@media (max-height:640px) and (min-width:761px){.hm-bar-edit{bottom:92px}.hm-bar-edit p{display:none}}
"""

JS = r"""
/* ---------- what the user has arranged ---------- */
var saved={layout:{order:[],hidden:[],folders:[],names:{},shortcuts:[],cards:{screen:true,reserve:true,memory:true,disk:true,servers:true,care:true}},rev:0,broken:false};
try{var first=JSON.parse($('hmLayout').value);if(first&&first.layout)saved=first}catch(e){saved.broken=true}
var L=saved.layout,edit=false,drag=null,press=null,open=null,entries={},drawn='',pics={},eatClick=false,openFolder=null;
var listEl=$('hmApps'),apps_box=listEl.parentNode,scroller=box.closest('.kw-home'),live=$('hmLive');
var pageTiles=Array.prototype.map.call(apps_box.querySelectorAll('.hm-page'),function(a){
  var e={key:a.dataset.key,type:'page',href:a.getAttribute('href'),original:a.querySelector('.hm-name').textContent,img:a.querySelector('img').getAttribute('src'),phone:a.classList.contains('hm-phone')};
  a.remove();return e;
});
function has(list_,x){return list_.indexOf(x)>=0}
function without(list_,x){return list_.filter(function(y){return y!==x})}
function nameOf(e){return Object.prototype.hasOwnProperty.call(L.names,e.key)?L.names[e.key]:e.original}
function newId(){return (Math.random().toString(36).slice(2,10)+'0000').slice(0,8)}
function folderOf(key){return L.folders.filter(function(f){return has(f.items,key)})[0]||null}
function folderByKey(key){return L.folders.filter(function(f){return 'f:'+f.id===key})[0]||null}
function shortcutByKey(key){return L.shortcuts.filter(function(s){return 's:'+s.id===key})[0]||null}

/* ---------- everything that can be an icon here and now ---------- */
function collect(sv){
  var out={},keys=[];
  function put(e){if(!out[e.key]){out[e.key]=e;keys.push(e.key)}}
  var items=withJobs(appList(sv),sv);
  items.sort(function(a,b){return a.name.localeCompare(b.name,KW.locale)});
  items.forEach(function(a){put({key:'app:'+a.id,type:'app',app:a,original:a.name})});
  pageTiles.forEach(put);
  L.shortcuts.forEach(function(s){put({key:'s:'+s.id,type:'shortcut',shortcut:s,original:s.name})});
  L.folders.forEach(function(f){put({key:'f:'+f.id,type:'folder',folder:f,original:f.name})});
  return {map:out,keys:keys};
}
/* The top row of icons in order: what the user arranged, then everything new. */
function fullOrder(){
  var inside={};L.folders.forEach(function(f){f.items.forEach(function(k){inside[k]=1})});
  var seen={},out=[];
  L.order.concat(Object.keys(entries)).forEach(function(k){
    if(seen[k]||inside[k]||(k.charAt(0)==='f'&&k.charAt(1)===':'&&!folderByKey(k))||(k.indexOf('s:')===0&&!shortcutByKey(k)))return;
    seen[k]=1;out.push(k);
  });
  return out;
}
function membersOf(f){return f.items.filter(function(k){return entries[k]&&!has(L.hidden,k)})}
function visible(){
  return fullOrder().filter(function(k){
    var e=entries[k];
    if(!e||has(L.hidden,k))return false;
    return e.type!=='folder'||membersOf(e.folder).length>0;
  });
}

/* ---------- changing the arrangement ---------- */
function takeOut(key){
  L.order=without(L.order,key);
  L.folders.forEach(function(f){f.items=without(f.items,key)});
}
function tidy(){
  L.folders=L.folders.filter(function(f){
    if(f.items.length)return true;
    L.order=without(L.order,'f:'+f.id);return false;
  });
}
function moveNextTo(key,target,after){
  if(key===target)return;
  var home=folderOf(target),list_;
  if(!home)L.order=fullOrder();
  takeOut(key);
  list_=home?home.items:L.order;
  var i=list_.indexOf(target);
  list_.splice(i<0?list_.length:i+(after?1:0),0,key);
  tidy();
}
function into(key,target){
  var f=folderByKey(target);
  if(key===target||key.indexOf('f:')===0)return false;
  if(!f){
    if(L.folders.length>=30){KW.toast(t('Der er ikke plads til flere mapper.'),'bad');return false}
    L.order=fullOrder();
    f={id:newId(),name:t('Mappe'),items:[target]};
    L.order.splice(L.order.indexOf(target),1,'f:'+f.id);
    L.folders.push(f);
    entries['f:'+f.id]={key:'f:'+f.id,type:'folder',folder:f,original:f.name};
  }
  takeOut(key);f.items.push(key);tidy();
  return true;
}
function leaveFolder(key){
  var f=folderOf(key);
  if(!f)return;
  L.order=fullOrder();
  takeOut(key);
  L.order.splice(L.order.indexOf('f:'+f.id)+1,0,key);
  tidy();
}
function say(text){live.textContent='';setTimeout(function(){live.textContent=text},30)}

/* ---------- saved on the server, so all devices look alike ---------- */
var saving=false,dirty=false;
function adopt(s){saved=s;L=s.layout;drawn='';if(openFolder&&!folderByKey(openFolder.key))openFolder.d.close();draw();cards()}
function save(){
  saved.layout=L;dirty=true;
  if(saving)return;
  saving=true;dirty=false;
  KW.post('/api/server/action',{do:'home',verb:'save',rev:saved.rev,layout:L}).then(function(r){
    saving=false;
    if(r&&r.ok){saved.rev=r.saved.rev;saved.broken=false;$('hmBroken').hidden=true;if(dirty)save();return}
    dirty=false;
    KW.toast(t((r&&r.error)||'Det lykkedes ikke.'),'bad');
    if(r&&r.saved)adopt(r.saved);else reload(true);
  }).catch(function(e){saving=false;dirty=false;KW.toast(e.message,'bad');reload(true)});
}
function reload(force){
  if(!force&&(saving||dirty||drag||document.hidden||document.querySelector('dialog[open]')))return;
  KW.get('/api/home/layout').then(function(r){
    if(r&&r.ok&&(force||r.saved.rev!==saved.rev)&&!drag)adopt(r.saved);
  },function(){});
}
document.addEventListener('visibilitychange',function(){reload(false)});
window.addEventListener('focus',function(){reload(false)});
function change(){drawn='';draw();save()}

/* ---------- pictures ---------- */
function picFor(id){
  if(!(id in pics)){
    pics[id]=null;
    KW.get('/api/home/picture?id='+encodeURIComponent(id)).then(function(r){
      pics[id]=r&&r.ok?r.picture.data:false;drawn='';draw();
    },function(){delete pics[id]});
  }
  return pics[id];
}
function shortcutPicture(s){
  var data=s.picture&&picFor(s.picture);
  if(data&&data.indexOf('data:image/')===0)return el('img',{class:'own',src:data,alt:'',width:66,height:66,draggable:'false'});
  return el('span',{class:'hm-letter c'+(s.color%6),'aria-hidden':'true'},s.letter||Array.from(s.name)[0].toUpperCase());
}
function face(e){
  if(e.type==='page')return el('img',{src:e.img,alt:'',width:66,height:66,draggable:'false'});
  if(e.type==='shortcut')return shortcutPicture(e.shortcut);
  if(e.type==='folder')return el('span',{class:'hm-fold','aria-hidden':'true'},membersOf(e.folder).slice(0,4).map(function(k){return face(entries[k])}));
  var a=e.app;
  return picture({name:nameOf(e),icon:a.icon});
}
function safeWeb(url){return typeof url==='string'&&/^https?:\/\/[^\s\\]+$/i.test(url)?url:null}
function linkOf(e){
  if(e.type==='page')return {href:e.href};
  if(e.type==='shortcut')return {href:safeWeb(e.shortcut.url)||'#',outside:true};
  var a=e.app,job=a.job;
  return {href:job||a.kind==='pending'?'/store#mine':a.web||(a.kind==='service'?'/machine':'/store#mine'),outside:!!(a.web&&!job)};
}

/* ---------- one tile ---------- */
function tile(e){
  var name=nameOf(e),a=e.type==='app'?e.app:null,job=a&&a.job,node,link;
  var note=job?(job.install?t('Installeres'):t('Arbejder')):a&&a.stopped?t('Stoppet'):a&&a.unknown?t('Ukendt tilstand'):e.type==='folder'?t('Mappe'):'';
  var update=a?a.update&&!job:e.type==='folder'&&membersOf(e.folder).some(function(k){var x=entries[k];return x.app&&x.app.update});
  var mark=update?el('span',{class:'hm-mark',role:'img','aria-label':t('Ny opdatering'),title:t('Ny opdatering')},KW.shape('act')):null;
  var ring=job?el('span',{class:'hm-ring'+(job.percent?'':' spin'),role:'progressbar','aria-label':note,'aria-valuenow':job.percent||null,style:'--p:'+(job.percent||30)},el('i')):null;
  var shown=a&&(a.stopped||a.unknown||job);
  var props={class:'hm-app'+(a&&a.stopped&&!job?' off':'')+(e.phone?' hm-phone':''),title:note?name+', '+note:name,'data-key':e.key,draggable:'false'};
  if(a)props['data-id']=a.id;
  if(edit)props['aria-describedby']='hmHint';
  /* setEdit changes this on the icons that are there: an icon under a finger must not be replaced */
  var inner=[el('span',{class:'hm-ic'},face(e),ring,mark),el('span',{class:'hm-name'},name,note?el('span',{class:'sr-only'},', '+note):null)];
  if(e.type==='folder'){props.type='button';props['aria-haspopup']='dialog';node=el('button',props,inner)}
  else{
    link=linkOf(e);props.href=link.href;
    if(link.outside){props.target='_blank';props.rel='noopener'}
    node=el('a',props,inner);
  }
  if(!shown&&a&&!a.web)node.title=name;
  wire(node,e.key);
  return node;
}
function draw(sv){
  if(drag||(press&&press.held))return;
  var got=collect(sv===undefined?KW.store.data.server:sv);
  entries=got.map;
  var keys=visible();
  var signature=JSON.stringify([keys.map(function(k){var e=entries[k];return [k,nameOf(e),e.app,e.shortcut,e.folder&&membersOf(e.folder).map(function(m){return [m,nameOf(entries[m]),entries[m].app]}),e.shortcut&&e.shortcut.picture&&pics[e.shortcut.picture]?1:0]}),L.hidden]);
  if(signature===drawn)return;
  drawn=signature;
  var at=document.activeElement,held=at&&listEl.contains(at)?at.getAttribute('data-key'):null;
  listEl.replaceChildren();
  keys.forEach(function(k){listEl.appendChild(tile(entries[k]))});
  if(held)focusKey(held);
  hiddenList();
  index();
  if(openFolder)openFolder.fill();
}
function tiles(sv){draw(sv)}
function focusKey(key){var n=document.querySelector((openFolder?'.hm-folder-grid ':'#hmApps ')+'[data-key="'+key+'"]');if(n)n.focus({preventScroll:true})}

/* ---------- opening, and the small menu: right click, long press, the menu key, or a tap while arranging ---------- */
function closeMenu(back){
  if(!open)return;
  var was=open;open=null;
  was.node.remove();
  if(back)focusKey(was.key);
}
function standby(id){
  var sv=KW.store.data.server||{};
  return list(sv.apps).some(function(a){return a.id===id&&a.mode==='standby'})||list(sv.reserve&&sv.reserve.items).some(function(i){return i.kind==='app'&&i.id===id});
}
function verb(a,what){
  var body={do:a.kind==='stack'?'stack':a.kind==='other'?'docker':'app',verb:what,name:a.id};
  var question=what==='restart'?{title:t('Genstart {0}?',a.name),text:t('Det, der bruger tjenesten, er væk et øjeblik.'),button:t('Genstart')}
    :what==='stop'?{title:t('Stop {0}?',a.name),text:t('Det, der bruger tjenesten, holder op med at virke, indtil du starter den igen.'),button:t('Stop'),danger:true}:null;
  (question?KW.confirm(question):Promise.resolve(true)).then(function(yes){
    if(!yes)return;
    KW.toast({start:t('Starter {0}…',a.name),stop:t('Stopper {0}…',a.name),restart:t('Genstarter {0}…',a.name)}[what]);
    KW.post('/api/server/action',body).then(function(r){
      if(!r||!r.ok)throw new Error(t((r&&r.error)||'Det lykkedes ikke.'));
      KW.toast({start:t('{0} er startet.',a.name),stop:t('{0} er stoppet.',a.name),restart:t('{0} er genstartet.',a.name)}[what]);
    }).catch(function(e){KW.toast(e.message,'bad')}).then(function(){KW.store.refresh();extras()});
  });
}
function showMenu(key,node,x,y){
  var e=entries[key];
  if(!e||(open&&open.key===key))return;
  closeMenu();
  var name=nameOf(e),inFolder=folderOf(key);
  var menu=el('div',{class:'hm-menu',role:'menu','aria-label':t('Handlinger for {0}',name),'data-open':true},el('b',null,name));
  function item(label,icon,fn){KW.add(menu,el('button',{type:'button',role:'menuitem',onclick:function(){closeMenu();fn()}},KW.icon(icon),label))}
  function go(label,icon,href,outside){KW.add(menu,el('a',{role:'menuitem',href:href,target:outside?'_blank':null,rel:outside?'noopener':null,onclick:function(){setTimeout(closeMenu,0)}},KW.icon(icon),label))}
  var link=e.type==='folder'?null:linkOf(e),a=e.type==='app'?e.app:null;
  if(e.type==='folder')item(t('Åbn'),'folder',function(){folderDialog(key)});
  else if(edit||e.type!=='app'||(a.web&&!a.job))go(t('Åbn'),'external-link',link.href,link.outside);
  if(a&&!edit){
    var reserve=a.kind==='app'&&standby(a.id);
    if(a.job)go(t('Se, hvor langt den er'),'clock','/store#mine');
    else if(reserve)go(t('Se reserven'),'shield-check','/reserve');
    else if(a.locked)KW.add(menu,el('p',null,t('Styres af en anden tjeneste og kan ikke styres her.')));
    else if(a.kind==='service'||a.kind==='pending'){}
    else if(a.running){
      item(t('Genstart'),'rotate-clockwise',function(){verb(a,'restart')});
      item(t('Stop'),'player-stop',function(){verb(a,'stop')});
    }else item(t('Start'),'player-play',function(){verb(a,'start')});
    if(a.kind==='app'||a.kind==='stack'||a.kind==='other'){
      item(t('Log'),'file-text',function(){KW.log(a.kind==='stack'?'stack':'docker',a.id,t('Log for {0}',a.name))});
      go(t('Indstillinger'),'settings','/store#mine='+encodeURIComponent(a.id));
    }
  }
  if(e.type==='shortcut')item(t('Ret genvej'),'pencil',function(){shortcutDialog(e.shortcut)});
  else item(t('Skift navn'),'pencil',function(){renameDialog(key)});
  if(e.type!=='folder'){
    item(t('Skjul'),'eye',function(){
      leaveFolder(key);L.hidden=without(L.hidden,key).concat([key]);change();
      KW.toast(t('{0} er skjult. Du finder den igen under Tilpas hjemmeskærmen.',name));
    });
  }
  if(edit){
    if(inFolder){
      item(t('Tag ud af mappen'),'folder-move',function(){leaveFolder(key);change();say(t('{0} er taget ud af mappen.',name))});
    }else{
      item(t('Flyt til venstre'),'chevron-left',function(){step(key,-1);focusKey(key)});
      item(t('Flyt til højre'),'chevron-right',function(){step(key,1);focusKey(key)});
    }
    if(e.type!=='folder'){
      L.folders.filter(function(f){return f!==inFolder&&entries['f:'+f.id]&&membersOf(f).length}).forEach(function(f){
        item(t('Læg i mappen {0}',nameOf(entries['f:'+f.id])),'folder',function(){into(key,'f:'+f.id);change()});
      });
      if(!inFolder)item(t('Læg i en ny mappe'),'folder-plus',function(){
        if(L.folders.length>=30){KW.toast(t('Der er ikke plads til flere mapper.'),'bad');return}
        L.order=fullOrder();var f={id:newId(),name:t('Mappe'),items:[key]};
        L.order.splice(L.order.indexOf(key),1,'f:'+f.id);L.folders.push(f);change();
      });
    }else item(t('Opløs mappen'),'x',function(){
      var f=e.folder;L.order=fullOrder();var i=L.order.indexOf(key);
      Array.prototype.splice.apply(L.order,[i,1].concat(f.items));f.items=[];tidy();change();
    });
  }
  if(e.type==='shortcut')item(t('Fjern genvej'),'trash',function(){
    KW.confirm({title:t('Fjern {0}?',name),text:t('Genvejen fjernes. Siden, den peger på, røres ikke.'),button:t('Fjern'),danger:true}).then(function(yes){
      if(!yes)return;
      takeOut(key);L.hidden=without(L.hidden,key);delete L.names[key];
      L.shortcuts=L.shortcuts.filter(function(s){return 's:'+s.id!==key});tidy();change();
    });
  });
  if(!edit)item(t('Ordn ikoner'),'layout-grid',function(){setEdit(true);focusKey(key)});
  (openFolder?openFolder.d.el:document.body).appendChild(menu);
  var at=node.getBoundingClientRect();
  if(!x&&!y){x=at.left+at.width/2;y=at.top+at.height/2}
  var w=menu.offsetWidth,h=menu.offsetHeight;
  menu.style.left=Math.max(8,Math.min(x,window.innerWidth-w-8))+'px';
  menu.style.top=Math.max(8,Math.min(y,window.innerHeight-h-8))+'px';
  open={key:key,node:menu};
  var head=menu.querySelector('a,button');if(head)head.focus({preventScroll:true});
  menu.addEventListener('keydown',function(ev){
    var all=Array.prototype.slice.call(menu.querySelectorAll('a,button')),i=all.indexOf(document.activeElement);
    if(ev.key==='Escape'){ev.preventDefault();ev.stopPropagation();closeMenu(true)}
    else if(ev.key==='ArrowDown'||ev.key==='ArrowUp'){ev.preventDefault();all[(i+(ev.key==='ArrowDown'?1:all.length-1))%all.length].focus()}
    else if(ev.key==='Tab')closeMenu();
  });
}
document.addEventListener('pointerdown',function(e){if(open&&!open.node.contains(e.target))closeMenu()},true);
window.addEventListener('resize',function(){closeMenu()});
if(scroller)scroller.addEventListener('scroll',function(){closeMenu()},{passive:true});

/* ---------- the keyboard way of moving: arrows while arranging ---------- */
function shownTiles(parent){return Array.prototype.filter.call(parent.querySelectorAll('[data-key]'),function(n){return n.offsetParent!==null})}
function step(key,by){
  var parent=openFolder?openFolder.grid:listEl,keys=shownTiles(parent).map(function(n){return n.getAttribute('data-key')});
  var i=keys.indexOf(key),j=Math.max(0,Math.min(keys.length-1,i+by));
  if(i<0||i===j)return;
  moveNextTo(key,keys[j],j>i);
  change();
  say(t('{0} er flyttet til plads {1} af {2}.',nameOf(entries[key]),j+1,keys.length));
}
function columns(parent){
  var n=shownTiles(parent);
  if(!n.length)return 1;
  var top=n[0].getBoundingClientRect().top;
  return n.filter(function(x){return Math.abs(x.getBoundingClientRect().top-top)<20}).length||1;
}

/* ---------- pressing and dragging: mouse, finger and pen ---------- */
function wire(node,key){
  node.addEventListener('contextmenu',function(e){
    e.preventDefault();
    if(drag)return;
    if(press){clearTimeout(press.timer);if(press.type!=='mouse'){press.held=true;if(edit)return}}
    showMenu(key,node,e.clientX,e.clientY);
  });
  node.addEventListener('dragstart',function(e){e.preventDefault()});
  node.addEventListener('pointerdown',function(e){
    if(e.button!==0||drag)return;
    eatClick=false;
    press={key:key,node:node,x:e.clientX,y:e.clientY,type:e.pointerType,id:e.pointerId,held:false,ready:false,timer:0};
    if(e.pointerType!=='mouse')press.timer=setTimeout(function(){
      if(!press)return;
      press.held=true;eatClick=true;
      if(edit){press.ready=true;startDrag(press.x,press.y)}
      else showMenu(press.key,press.node,press.x,press.y);
    },edit?200:550);
  });
  node.addEventListener('click',function(e){
    if(eatClick||open){eatClick=false;e.preventDefault();return}
    if(edit){e.preventDefault();var r=node.getBoundingClientRect();showMenu(key,node,r.left+r.width/2,r.top+r.height/2)}
    else if(node.tagName==='BUTTON')folderDialog(key);
  });
  node.addEventListener('keydown',function(e){
    if(!edit||e.ctrlKey||e.metaKey||e.altKey)return;
    var parent=node.parentNode,by={ArrowLeft:-1,ArrowRight:1,ArrowUp:-columns(parent),ArrowDown:columns(parent)}[e.key];
    if(by){e.preventDefault();step(key,by);focusKey(key)}
  });
}
window.addEventListener('pointermove',function(e){
  if(drag){if(e.pointerId===drag.id)moveDrag(e.clientX,e.clientY);return}
  if(!press||e.pointerId!==press.id)return;
  var far=Math.abs(e.clientX-press.x)+Math.abs(e.clientY-press.y)>9;
  if(!far)return;
  clearTimeout(press.timer);
  if(press.type==='mouse'||press.held){closeMenu();eatClick=true;startDrag(e.clientX,e.clientY)}
  else press=null; /* the finger is scrolling */
});
function release(cancelled){
  if(press){clearTimeout(press.timer);press=null}
  if(drag)endDrag(cancelled);
  if(eatClick)setTimeout(function(){eatClick=false},60);
}
window.addEventListener('pointerup',function(){release(false)});
window.addEventListener('pointercancel',function(){release(true)});
/* a finger that holds an icon moves the icon, not the page */
document.addEventListener('touchmove',function(e){if(drag||(press&&press.held))e.preventDefault()},{passive:false});

function startDrag(x,y){
  var key=press.key,node=press.node;
  if(!node.isConnected){press=null;return}
  if(!edit&&!openFolder){setEdit(true);node=listEl.querySelector('[data-key="'+key+'"]')}
  else if(!edit){setEdit(true);node=openFolder.grid.querySelector('[data-key="'+key+'"]')}
  if(!node){press=null;return}
  var parent=node.parentNode,r=node.getBoundingClientRect(),ghost=node.cloneNode(true);
  ghost.className=node.className.replace('hm-phone','')+' hm-ghost';ghost.removeAttribute('data-key');ghost.setAttribute('aria-hidden','true');
  ghost.style.width=r.width+'px';
  (openFolder?openFolder.d.el:box).appendChild(ghost);
  node.classList.add('drag-src');
  var order=shownTiles(parent).map(function(n){return n.getAttribute('data-key')});
  drag={key:key,id:press.id,node:node,parent:parent,ghost:ghost,dx:Math.min(r.width,Math.max(0,x-r.left)),dy:Math.min(r.height,Math.max(0,y-r.top)),
    order:order,start:order.join(' '),into:null,wait:0,want:'',x:x,y:y,out:false,scroll:0};
  press=null;
  moveDrag(x,y);
  autoScroll();
}
function reorder(next){
  var nodes={},before={};
  Array.prototype.forEach.call(drag.parent.querySelectorAll('[data-key]'),function(n){nodes[n.getAttribute('data-key')]=n;before[n.getAttribute('data-key')]=n.getBoundingClientRect()});
  drag.order=next;
  next.forEach(function(k,i){nodes[k].style.order=i+1});
  if(window.matchMedia('(prefers-reduced-motion: reduce)').matches)return;
  next.forEach(function(k){
    var n=nodes[k],now=n.getBoundingClientRect(),dx=before[k].left-now.left,dy=before[k].top-now.top;
    if((dx||dy)&&k!==drag.key&&n.animate)n.animate([{transform:'translate('+dx+'px,'+dy+'px)'},{transform:'none'}],{duration:180,easing:'cubic-bezier(.2,.8,.3,1)'});
  });
}
function setInto(node){
  if(drag.into===node)return;
  if(drag.into)drag.into.classList.remove('into');
  drag.into=node;
  if(node)node.classList.add('into');
}
function later(want,next){
  if(drag.want===want)return;
  clearTimeout(drag.wait);drag.want=want;
  if(next)drag.wait=setTimeout(function(){if(drag){drag.want='';reorder(next)}},150);
}
function moveDrag(x,y){
  drag.x=x;drag.y=y;
  drag.ghost.style.transform='translate('+(x-drag.dx)+'px,'+(y-drag.dy)+'px)';
  if(openFolder){var d=openFolder.d.el.getBoundingClientRect();drag.out=x<d.left||x>d.right||y<d.top||y>d.bottom}
  var hit=null,nodes=shownTiles(drag.parent);
  nodes.forEach(function(n){
    if(n===drag.node)return;
    var r=n.getBoundingClientRect();
    if(x>=r.left&&x<=r.right&&y>=r.top&&y<=r.bottom)hit=n;
  });
  var key=drag.key,rest=without(drag.order,key);
  if(!hit){
    setInto(null);
    var last=rest.length&&drag.parent.querySelector('[data-key="'+rest[rest.length-1]+'"]');
    var r=last&&last.getBoundingClientRect();
    if(r&&(y>r.bottom||(y>=r.top&&x>r.right))&&drag.order[drag.order.length-1]!==key)later('end',rest.concat([key]));
    else later('',null);
    return;
  }
  var target=hit.getAttribute('data-key'),ic=hit.querySelector('.hm-ic').getBoundingClientRect();
  if(!openFolder&&key.indexOf('f:')!==0&&Math.hypot(x-(ic.left+ic.width/2),y-(ic.top+ic.height/2))<ic.width*.4){setInto(hit);later('',null);return}
  setInto(null);
  var after=x>ic.left+ic.width/2,i=rest.indexOf(target)+(after?1:0),next=rest.slice();
  next.splice(i,0,key);
  if(next.join(' ')===drag.order.join(' '))later('',null);else later(target+after,next);
}
function autoScroll(){
  if(!drag||!scroller||openFolder)return;
  var by=drag.y<70?-9:drag.y>window.innerHeight-110?9:0;
  if(by){scroller.scrollTop+=by;moveDrag(drag.x,drag.y)}
  requestAnimationFrame(autoScroll);
}
function endDrag(cancelled){
  var d=drag,target=d.into&&d.into.getAttribute('data-key');
  clearTimeout(d.wait);
  drag=null;
  d.ghost.remove();d.node.classList.remove('drag-src');
  if(d.into)d.into.classList.remove('into');
  var changed=false,name=entries[d.key]?nameOf(entries[d.key]):'';
  if(!cancelled){
    if(openFolder&&d.out){leaveFolder(d.key);changed=true;say(t('{0} er taget ud af mappen.',name))}
    else if(target){changed=into(d.key,target);if(changed)say(t('{0} er lagt i en mappe.',name))}
    else if(d.order.join(' ')!==d.start){
      var i=d.order.indexOf(d.key);
      if(i>0)moveNextTo(d.key,d.order[i-1],true);else moveNextTo(d.key,d.order[1],false);
      changed=true;say(t('{0} er flyttet til plads {1} af {2}.',name,i+1,d.order.length));
    }
  }
  drawn='';draw();
  if(changed)save();
}
window.addEventListener('keydown',function(e){
  if(e.key!=='Escape'||e.defaultPrevented)return;
  if(drag){e.preventDefault();release(true)}
  else if(edit&&!open&&!document.querySelector('dialog[open]')){e.preventDefault();setEdit(false);$('hmCustom').focus()}
});

/* ---------- a folder ---------- */
function folderDialog(key){
  var f=folderByKey(key);
  if(!f||openFolder)return;
  var grid=el('div',{class:'hm-folder-grid'}),hint=el('p',{class:'muted small'},t('Træk et ikon ud af vinduet for at tage det ud af mappen.'));
  var rename=el('button',{type:'button',class:'btn',onclick:function(){renameDialog(key)}},KW.icon('pencil'),t('Skift navn'));
  var d=KW.dialog({title:nameOf(entries[key]),body:[grid,hint],foot:[rename],onclose:function(){
    closeMenu();if(drag)release(true);openFolder=null;drawn='';draw();focusKey(key);
  }});
  openFolder={key:key,d:d,grid:grid,hint:hint,fill:function(){
    var now=folderByKey(key);
    if(!now){d.close();return}
    var held=document.activeElement&&grid.contains(document.activeElement)?document.activeElement.getAttribute('data-key'):null;
    d.set('title',nameOf(entries[key]));
    hint.hidden=!edit;
    grid.replaceChildren();
    membersOf(now).forEach(function(k){var n=tile(entries[k]);n.classList.remove('hm-phone');grid.appendChild(n)});
    if(held)focusKey(held);
  }};
  openFolder.fill();
}

/* ---------- own names ---------- */
function renameDialog(key){
  var e=entries[key];
  if(!e)return;
  var input=el('input',{class:'field',id:'hmRename',maxlength:40,value:nameOf(e),autocomplete:'off'});
  var back=e.type!=='folder'&&L.names[key]?el('button',{type:'button',class:'btn'},t('Brug det oprindelige navn')):null;
  var ok=el('button',{type:'submit',class:'btn primary',form:'hmRenameForm'},t('Gem'));
  var form=el('form',{class:'form',id:'hmRenameForm'},el('label',{for:'hmRename'},t('Navn')),input);
  var d=KW.dialog({title:t('Skift navn'),body:[form],foot:[back,ok]});
  input.select();input.focus();
  function done(){d.close();change()}
  if(back)back.addEventListener('click',function(){delete L.names[key];done()});
  form.addEventListener('submit',function(ev){
    ev.preventDefault();
    var v=input.value.trim();
    if(!v){KW.toast(t('Navnet skal være 1 til 40 tegn.'),'bad');return}
    if(e.type==='folder')e.folder.name=v;
    else if(v===e.original)delete L.names[key];
    else L.names[key]=v;
    done();
  });
}

/* ---------- own shortcuts ---------- */
function typed(value){
  var v=value.trim();
  if(v&&!/^[a-z][a-z0-9+.-]*:(?!\d)/i.test(v))v='http://'+v;
  if(!/^https?:\/\/[^\s\\\/?#@]+([\/?#][^\s\\]*)?$/i.test(v)||v.length>500)return null;
  try{new URL(v)}catch(e){return null}
  return v;
}
function shortcutDialog(old){
  var s=old?JSON.parse(JSON.stringify(old)):{id:newId(),name:'',url:'',letter:'',color:0,picture:''};
  var field=function(id,label,value,extra){
    var props={class:'field',id:id,value:value,autocomplete:'off'};
    Object.keys(extra||{}).forEach(function(k){props[k]=extra[k]});
    return [el('label',{for:id},label),el('input',props)];
  };
  var name=field('hmScName',t('Navn'),s.name,{maxlength:40}),url=field('hmScUrl',t('Adresse'),s.url,{maxlength:500,inputmode:'url',placeholder:'192.168.1.20:8000',spellcheck:'false',autocapitalize:'off'});
  var letter_=field('hmScLetter',t('Bogstav på ikonet (valgfrit)'),s.letter,{maxlength:2});
  var from=field('hmScPic',t('Adressen på et billede (valgfrit)'),'',{maxlength:500,inputmode:'url',spellcheck:'false',autocapitalize:'off'});
  var names=[t('Blå'),t('Grøn'),t('Rød'),t('Lilla'),t('Orange'),t('Grå')];
  var colours=el('div',{class:'hm-colours',role:'radiogroup','aria-label':t('Farve')},names.map(function(n,i){
    var r=el('input',{type:'radio',name:'hmColour',value:i,'aria-label':t('Farve {0}',i+1)});
    r.checked=i===s.color;r.addEventListener('change',function(){s.color=i;s.picture='';preview()});
    return el('label',null,r,el('span',{class:'c'+i}));
  }));
  var show=el('div',{class:'hm-preview'}),error=el('p',{class:'banner bad',role:'alert',hidden:true});
  function preview(){
    var drop=s.picture?el('button',{type:'button',class:'btn quiet',onclick:function(){s.picture='';preview()}},t('Fjern billedet')):null;
    var v={picture:s.picture,color:s.color,letter:letter_[1].value.trim(),name:name[1].value.trim()||'?'};
    show.replaceChildren(el('span',{class:'hm-ic'},shortcutPicture(v)));
    if(drop)show.appendChild(drop);
    if(s.picture&&!pics[s.picture])setTimeout(preview,300);
  }
  function fail(text){error.textContent=text;error.hidden=!text}
  function fetchIcon(site,button){
    var address=typed(site?url[1].value:from[1].value);
    if(!address){fail(t(site?'Skriv genvejens adresse først.':'Skriv adressen på billedet. Den skal begynde med http:// eller https://.'));return}
    fail('');button.disabled=true;
    KW.post('/api/server/action',{do:'home',verb:'icon',url:address,site:site}).then(function(r){
      if(!r||!r.ok)throw new Error(t((r&&r.error)||'Det lykkedes ikke.'));
      pics[r.picture.id]=r.picture.data;s.picture=r.picture.id;preview();
    }).catch(function(e){fail(e.message)}).then(function(){button.disabled=false});
  }
  var get=el('button',{type:'button',class:'btn'},t('Hent billedet'));
  var own=el('button',{type:'button',class:'btn'},t('Brug sidens eget ikon'));
  get.addEventListener('click',function(){fetchIcon(false,get)});
  own.addEventListener('click',function(){fetchIcon(true,own)});
  [name[1],letter_[1]].forEach(function(n){n.addEventListener('input',preview)});
  var form=el('form',{class:'form',id:'hmScForm',novalidate:true},name,url,letter_,el('label',null,t('Farve')),colours,from,
    el('p',{style:'display:flex;flex-wrap:wrap;gap:8px;margin-top:8px'},get,own),show,error);
  var ok=el('button',{type:'submit',class:'btn primary',form:'hmScForm'},t('Gem'));
  var d=KW.dialog({title:old?t('Ret genvej'):t('Ny genvej'),sub:t('En genvej til en anden side derhjemme.'),body:[form],foot:[ok]});
  preview();name[1].focus();
  form.addEventListener('submit',function(ev){
    ev.preventDefault();
    var n=name[1].value.trim(),u=typed(url[1].value);
    if(!n)return fail(t('Navnet skal være 1 til 40 tegn.'));
    if(!u)return fail(t('Adressen skal begynde med http:// eller https:// og må ikke indeholde mellemrum, brugernavn eller kode.'));
    s.name=n;s.url=u;s.letter=letter_[1].value.trim();
    if(old){L.shortcuts=L.shortcuts.map(function(x){return x.id===s.id?s:x});delete L.names['s:'+s.id]}
    else{
      if(L.shortcuts.length>=40)return fail(t('Der er ikke plads til flere. Fjern nogle genveje eller mapper først.'));
      L.shortcuts.push(s);
      if(L.order.length)L.order.push('s:'+s.id);
    }
    d.close();change();
  });
}

/* ---------- arranging ---------- */
var bar_=$('hmEdit'),hiddenBox=$('hmHidden');
function hiddenList(){
  var keys=L.hidden.filter(function(k){return entries[k]});
  hiddenBox.hidden=!edit||!keys.length;
  hiddenBox.replaceChildren();
  if(hiddenBox.hidden)return;
  KW.add(hiddenBox,el('b',null,t('Skjulte ikoner (tryk for at vise igen)')),el('div',null,keys.map(function(k){
    return el('button',{type:'button',class:'btn','aria-label':t('Vis {0} igen',nameOf(entries[k])),onclick:function(){L.hidden=without(L.hidden,k);change();focusKey(k)}},KW.icon('plus'),nameOf(entries[k]));
  })));
}
function setEdit(on){
  if(edit===on)return;
  edit=on;closeMenu();
  box.classList.toggle('edit',on);
  bar_.hidden=!on;
  $('hmCustom').hidden=on;
  Array.prototype.forEach.call(document.querySelectorAll('.hm-app[data-key]'),function(n){
    if(on)n.setAttribute('aria-describedby','hmHint');else n.removeAttribute('aria-describedby');
  });
  if(openFolder)openFolder.hint.hidden=!on;
  hiddenList();
}
$('hmCustom').addEventListener('click',function(){setEdit(true);$('hmDone').focus({preventScroll:true});if(scroller&&window.innerWidth<=760)scroller.scrollTop=0});
$('hmDone').addEventListener('click',function(){setEdit(false);$('hmCustom').focus()});
$('hmAdd').addEventListener('click',function(){shortcutDialog(null)});
$('hmReset').addEventListener('click',function(){
  KW.confirm({title:t('Gendan standard?'),text:t('Rækkefølge, mapper, egne navne, skjulte ikoner og kort bliver som fra start. Dine genveje fjernes.'),button:t('Gendan'),danger:true}).then(function(yes){
    if(!yes)return;
    KW.post('/api/server/action',{do:'home',verb:'reset'}).then(function(r){
      if(!r||!r.ok)throw new Error(t((r&&r.error)||'Det lykkedes ikke.'));
      $('hmBroken').hidden=true;adopt(r.saved);KW.toast(t('Hjemmeskærmen er som fra start.'));
    }).catch(function(e){KW.toast(e.message,'bad')});
  });
});
var CARD_NAMES=[['screen','Skærm'],['reserve','Reserve'],['memory','Hukommelse'],['disk','Plads'],['servers','Servere','Vises, når der bliver holdt øje på siden Servere.'],['care','Automatisk pleje','Vises, når mindst én app passes automatisk.'],['load','Processor og temperatur'],['vms','Maskiner, der kører'],['events','Seneste hændelser']];
$('hmCards').addEventListener('click',function(){
  var rows=CARD_NAMES.filter(function(c){return (c[0]!=='vms'||box.dataset.vms)&&(c[0]!=='memory'||box.dataset.budget)}).map(function(c){
    var sw=el('button',{type:'button',class:'sw',role:'switch','aria-checked':String(!!L.cards[c[0]]),'aria-label':t(c[1])});
    sw.addEventListener('click',function(){
      L.cards[c[0]]=!L.cards[c[0]];sw.setAttribute('aria-checked',String(L.cards[c[0]]));
      cards();save();
    });
    return el('div',{class:'hm-switch'},el('span',null,t(c[1]),c[2]?el('small',{class:'muted',style:'display:block'},t(c[2])):null),sw);
  });
  KW.dialog({title:t('Kort på hjemmeskærmen'),sub:t('Vælg, hvad der vises ved siden af ikonerne.'),body:rows});
});

/* ---------- search: apps, folders and shortcuts join the pages and settings ---------- */
var find=$('kwFind'),findList=find&&find.querySelector('.find-list'),findInput=find&&find.querySelector('input');
function index(){
  if(!findList)return;
  Array.prototype.forEach.call(findList.querySelectorAll('.hm-found'),function(n){n.remove()});
  var head=findList.firstChild;
  Object.keys(entries).forEach(function(k){
    var e=entries[k];
    if(e.type==='page'||(e.type==='folder'&&!membersOf(e.folder).length))return;
    var name=nameOf(e),folder=folderOf(k),link=e.type==='folder'?{href:'/#mappe='+e.folder.id}:linkOf(e);
    var words=[e.original,e.app?e.app.id+' app':'',e.shortcut?e.shortcut.url+' '+t('genvej'):'',e.folder?t('mappe'):'',folder?folder.name:''].join(' ');
    findList.insertBefore(el('a',{class:'hm-found',href:link.href,target:link.outside?'_blank':null,rel:link.outside?'noopener':null,'data-keywords':words},
      el('span',{class:'hm-ic','aria-hidden':'true'},face(e)),el('span',null,name)),head);
  });
}
if(find){
  findInput.placeholder=t('Søg efter apps, genveje, sider og indstillinger…');
  find.querySelector('.find-none').textContent=t('Intet passer');
  /* just start typing, as on a phone or a computer's start screen */
  document.addEventListener('keydown',function(e){
    if(edit||e.ctrlKey||e.metaKey||e.altKey||e.repeat||!/^[a-zæøå0-9]$/i.test(e.key)||document.querySelector('dialog[open],[data-open]'))return;
    var at=document.activeElement;
    if(at&&/^(input|textarea|select)$/i.test(at.tagName))return;
    e.preventDefault();
    document.querySelector('[data-find]').click();
    findInput.value=e.key;findInput.dispatchEvent(new Event('input'));
  });
}
function hash(){
  var h=location.hash,m=/^#mappe=([a-z0-9]{4,16})$/.exec(h);
  if(h!=='#ordne'&&!m)return;
  history.replaceState(null,'',location.pathname);
  if(m)folderDialog('f:'+m[1]);else setEdit(true);
}
window.addEventListener('hashchange',hash);
"""

EN = {
    "Tilpas hjemmeskærmen": "Customise the home screen", "Ordn ikoner": "Arrange icons", "Færdig": "Done",
    "Ny genvej": "New shortcut", "Ret genvej": "Edit shortcut", "Fjern genvej": "Remove shortcut", "Kort": "Cards",
    "Gendan standard": "Restore default", "Gendan standard?": "Restore default?", "Gendan": "Restore",
    "Træk ikonerne på plads. Slip et ikon oven på et andet for at lave en mappe. Tryk på et ikon for flere valg.":
        "Drag the icons into place. Drop one icon on another to make a folder. Press an icon for more choices.",
    "Med tastaturet: flyt med piletasterne, og tryk Enter for flere valg.": "With the keyboard: move with the arrow keys and press Enter for more choices.",
    "Den gemte opsætning kunne ikke læses helt. Det, der ikke kunne læses, vises som standard.":
        "The saved setup could not be read completely. What could not be read is shown as the default.",
    "Mappe": "Folder", "mappe": "folder", "genvej": "shortcut", "Skift navn": "Rename", "Skjul": "Hide", "Gem": "Save", "Navn": "Name",
    "Adresse": "Address", "Farve": "Colour", "Farve {0}": "Colour {0}", "Fjern": "Remove", "Fjern {0}?": "Remove {0}?",
    "Blå": "Blue", "Grøn": "Green", "Rød": "Red", "Lilla": "Purple", "Orange": "Orange", "Grå": "Grey",
    "Genvejen fjernes. Siden, den peger på, røres ikke.": "The shortcut is removed. The page it points to is not touched.",
    "{0} er skjult. Du finder den igen under Tilpas hjemmeskærmen.": "{0} is hidden. You find it again under Customise the home screen.",
    "Tag ud af mappen": "Take out of the folder", "Flyt til venstre": "Move left", "Flyt til højre": "Move right",
    "Læg i mappen {0}": "Put in the folder {0}", "Læg i en ny mappe": "Put in a new folder", "Opløs mappen": "Break up the folder",
    "{0} er taget ud af mappen.": "{0} has been taken out of the folder.", "{0} er lagt i en mappe.": "{0} has been put in a folder.",
    "{0} er flyttet til plads {1} af {2}.": "{0} moved to place {1} of {2}.",
    "Der er ikke plads til flere mapper.": "There is no room for more folders.",
    "Træk et ikon ud af vinduet for at tage det ud af mappen.": "Drag an icon out of the window to take it out of the folder.",
    "Brug det oprindelige navn": "Use the original name", "Navnet skal være 1 til 40 tegn.": "The name must be 1 to 40 characters.",
    "Bogstav på ikonet (valgfrit)": "Letter on the icon (optional)", "Adressen på et billede (valgfrit)": "Address of a picture (optional)",
    "Fjern billedet": "Remove the picture", "Hent billedet": "Fetch the picture", "Brug sidens eget ikon": "Use the page's own icon",
    "Skriv genvejens adresse først.": "Type the shortcut's address first.",
    "Skriv adressen på billedet. Den skal begynde med http:// eller https://.": "Type the picture's address. It must start with http:// or https://.",
    "En genvej til en anden side derhjemme.": "A shortcut to another page at home.",
    "Skjulte ikoner (tryk for at vise igen)": "Hidden icons (press to show again)", "Vis {0} igen": "Show {0} again",
    "Rækkefølge, mapper, egne navne, skjulte ikoner og kort bliver som fra start. Dine genveje fjernes.":
        "Order, folders, own names, hidden icons and cards go back to how they were at the start. Your shortcuts are removed.",
    "Hjemmeskærmen er som fra start.": "The home screen is back to how it was at the start.",
    "Kort på hjemmeskærmen": "Cards on the home screen", "Vælg, hvad der vises ved siden af ikonerne.": "Choose what is shown next to the icons.",
    "Processor og temperatur": "Processor and temperature", "Maskiner, der kører": "Machines that are running",
    "Søg efter apps, genveje, sider og indstillinger…": "Search apps, shortcuts, pages and settings…", "Intet passer": "Nothing matches",
    "ikoner mappe genvej skjul kort rækkefølge": "icons folder shortcut hide cards order",
}
