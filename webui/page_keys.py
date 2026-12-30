"""The settings page's section "Nøgler til programmer": make, see and revoke keys, and how to connect Claude.

The list, the log and a new key are built by the script from JSON, so a key's name is never translated or read as HTML.
"""
from ui_base import icon

SEARCH = [("/settings#noegler", "Nøgler til programmer", "api nøgle claude mcp ai program adgang token")]

_LEVELS = (
    ("read", "Kun læse", "Se status, apps, maskiner, drev, reserven og apps' logbøger. Kan ikke ændre noget."),
    ("run", "Køre apps og maskiner", "Det samme, og starte, stoppe og genstarte apps og virtuelle maskiner."),
    ("manage", "Alt undtagen at slette og styre brugere", "Det samme, og opdatere og tage sikkerhedskopi af apps."),
)
_EXPIRY = (("0", "Aldrig"), ("1", "Om 1 dag"), ("7", "Om 7 dage"), ("30", "Om 30 dage"), ("90", "Om 90 dage"), ("365", "Om 1 år"))


def _code(ident, label):
    return (f'<div class="ky-code"><pre id="{ident}" tabindex="0" aria-label="{label}" translate="no"></pre>'
            f'<button type="button" class="btn" data-ky-copy="{ident}">{icon("copy")}<span>Kopiér</span></button></div>')


def section():
    levels = "".join(f'<label class="choice"><input type="radio" name="level" value="{value}"{" checked" if value == "read" else ""}>'
                     f'<span><b>{title}</b><small>{note}</small></span></label>' for value, title, note in _LEVELS)
    expiry = "".join(f'<option value="{value}">{text}</option>' for value, text in _EXPIRY)
    return (
        '<section class="sec"><div class="sec-h"><h2>Nøgler til programmer</h2></div>'
        '<p class="hint">Med en nøgle kan et program eller en AI, fx Claude, se til serveren. En nøgle kan aldrig slette noget, '
        'styre brugere, få reserven til at overtage eller give tilbage eller slukke skærmen. Mens reserven kører, kan den kun læse.</p>'
        '<div id="kyList" class="ky-gap" aria-live="polite"><p class="muted">Henter nøglerne…</p></div></section>'
        '<section class="sec"><div class="sec-h"><h2>Lav en ny nøgle</h2></div>'
        '<form class="form" id="kyForm" autocomplete="off"><div class="form-msg" role="alert"></div>'
        '<label for="kyName">Navn på nøglen</label><input class="field" id="kyName" name="name" required maxlength="40" placeholder="fx Claude på min computer">'
        f'<fieldset class="ky-levels"><legend>Hvad må den?</legend>{levels}</fieldset>'
        f'<label for="kyDays">Hvornår skal den udløbe?</label><select class="field" id="kyDays" name="days">{expiry}</select>'
        '<label for="kyPassword">Nuværende adgangskode</label><input class="field" id="kyPassword" type="password" name="current_password" '
        'required autocomplete="current-password">'
        '<p class="hint">Nøglerne virker videre, selvom du skifter adgangskode. Vil du lukke for dem, så træk dem tilbage her.</p>'
        f'<div class="actions form-go"><button class="btn primary" type="submit">{icon("key")}<span>Lav nøgle</span></button></div></form></section>'
        '<section class="sec"><div class="sec-h"><h2>Tilslut Claude</h2></div>'
        '<p class="hint">I Claude Code på en computer på dit eget netværk: lav en nøgle, kør kommandoen herunder i en terminal '
        'med nøglen sat ind, og spørg derefter fx <q>Hvordan har min server det?</q></p>'
        + _code("kyClaude", "Kommando til Claude Code") +
        '<p class="hint">Andre AI-programmer, der kan bruge MCP over HTTP, skal have adressen og nøglen i deres opsætning:</p>'
        + _code("kyJson", "Opsætning til MCP") +
        '<p class="hint">Claude i browseren og på telefonen kan ikke nå serveren, for den er ikke på internettet. '
        'Nøglen sendes ukrypteret gennem dit netværk: brug den kun derhjemme, og åbn aldrig porten ud til internettet.</p>'
        '<details class="fold"><summary>Til dine egne programmer</summary><div class="fold-b">'
        '<p class="hint">Et lille, fast API under <code>/api/v1</code>. Send nøglen i hovedet <code>Authorization: Bearer</code>, '
        'aldrig i adressen. <code>GET /api/v1</code> viser alle adresser.</p>'
        + _code("kyCurl", "Eksempel med curl") +
        '</div></details></section>'
        '<section class="sec"><div class="sec-h"><h2>Hvad nøglerne har gjort</h2><span class="note">Nyeste først</span></div>'
        '<div id="kyLog"><p class="muted">Henter listen…</p></div></section>'
    )


CSS = r"""
.ky-gap{margin-top:12px}
.ky-levels{border:0;margin:12px 0 0;padding:0;min-width:0}
.ky-levels legend{padding:0;margin-bottom:6px;font-weight:650;font-size:13.5px}
.ky-levels .choice b{font-weight:600}
.kw-dlg .ky-next{margin-top:18px}
.ky-code{display:flex;flex-direction:column;align-items:flex-start;gap:8px;margin:8px 0 14px;min-width:0}
.ky-code pre{margin:0;align-self:stretch;font:12.5px/1.55 var(--mono);background:var(--sunk);border:1px solid var(--line);border-radius:var(--r);padding:10px 12px;white-space:pre-wrap;overflow-wrap:anywhere;user-select:all}
.ky-row b{display:block;overflow-wrap:anywhere}
.ky-row small{display:block;color:var(--ink2);overflow-wrap:anywhere}
.ky-row .ky-gone{color:var(--bad);font-weight:650}
.ky-all{margin-top:10px}
.ky-key{font:13px/1.5 var(--mono);background:var(--sunk);border:1px solid var(--line);border-radius:var(--r);padding:10px 12px;overflow-wrap:anywhere;user-select:all;margin:0 0 8px}
"""

JS = r"""
(function(){
var list=document.getElementById('kyList');
if(!list)return;
var log=document.getElementById('kyLog'),form=document.getElementById('kyForm');
var base=location.origin,address=base+'/mcp';
function command(key){return 'claude mcp add --transport http --scope user kiosk-warden '+address+' --header "Authorization: Bearer '+key+'"'}
function fill(id,text){var n=document.getElementById(id);if(n)n.textContent=text}
var holder=t('NØGLEN');
function examples(){
  fill('kyClaude',command(holder));
  fill('kyJson',JSON.stringify({mcpServers:{'kiosk-warden':{type:'http',url:address,headers:{Authorization:'Bearer '+holder}}}},null,2));
  fill('kyCurl','curl -H "Authorization: Bearer '+holder+'" '+base+'/api/v1/status');
}
examples();
/* On the machine's own screen the page is opened as localhost, which another computer cannot use. */
var own=/^(localhost|127\.[0-9.]+|\[::1\])$/.test(location.hostname);
function reach(ip){
  if(!own||!/^[0-9.]+$/.test(ip||''))return;
  base=location.protocol+'//'+ip+(location.port?':'+location.port:'');
  address=base+'/mcp';own=false;examples();
}
document.querySelectorAll('[data-ky-copy]').forEach(function(b){
  b.addEventListener('click',function(){KW.copy(document.getElementById(b.getAttribute('data-ky-copy')).textContent)});
});

var LEVELS={read:'Kun læse',run:'Køre apps og maskiner',manage:'Alt undtagen at slette og styre brugere'};
var WHAT={made:'Lavede en nøgle',revoked:'Trak en nøgle tilbage',denied:'Blev afvist',read:'Læste','app.start':'Startede en app',
  'app.stop':'Stoppede en app','app.restart':'Genstartede en app','app.update':'Opdaterede en app','app.backup':'Tog sikkerhedskopi af en app',
  'machine.start':'Startede en maskine','machine.stop':'Bad en maskine lukke ned','machine.restart':'Genstartede en maskine',
  overview:'Læste overblikket',find_problems:'Ledte efter problemer',list_apps:'Læste listen over apps',list_machines:'Læste listen over maskiner',
  list_jobs:'Læste jobbene',read_app_log:'Læste en apps logbog',restart_app:'Genstartede en app',backup_app:'Tog sikkerhedskopi af en app'};
var RESULT={ok:'',bad_key:'forkert nøgle',rate_limited:'for mange på kort tid',not_allowed:'måtte ikke',standby:'reserven gik forud',
  refused:'maskinen sagde nej',busy:'optaget',not_found:'findes ikke',unavailable:'maskinen svarede ikke',bad_request:'forkert forespørgsel'};

function revoke(row){
  KW.confirm({title:t('Træk nøglen tilbage?'),text:t('Programmer, der bruger "{0}", kommer ikke ind mere. Det sker med det samme.',row.name),
    button:t('Træk tilbage'),danger:true}).then(function(yes){
    if(!yes)return;
    KW.post('/keys/revoke',new URLSearchParams({id:row.id})).then(function(r){
      KW.toast(t(r.ok?r.message:r.error),r.ok?'ok':'bad');load();
    }).catch(function(e){KW.toast(e.message,'bad')});
  });
}
function revokeAll(){
  KW.confirm({title:t('Trække alle nøgler tilbage?'),text:t('Ingen programmer kommer ind, før du laver en ny nøgle.'),
    button:t('Træk alle tilbage'),danger:true}).then(function(yes){
    if(!yes)return;
    KW.post('/keys/revoke-all',new URLSearchParams()).then(function(r){
      KW.toast(t(r.ok?r.message:r.error),r.ok?'ok':'bad');load();
    }).catch(function(e){KW.toast(e.message,'bad')});
  });
}
function keyRow(k){
  var until=k.expired?el('small',{class:'ky-gone'},t('Udløbet og virker ikke mere')):
    el('small',null,k.expires?t('Udløber {0}',new Date(k.expires*1000).toLocaleDateString(KW.locale,{day:'numeric',month:'short',year:'numeric'})):t('Udløber ikke'));
  return el('li',{class:'r ky-row'},el('div',null,
      el('b',{translate:'no'},k.name),
      el('small',null,t(LEVELS[k.level]||k.level)+' · kw_…'+(k.tail||'')),
      el('small',null,k.used_at?t('Sidst brugt {0} fra {1}',KW.ago(k.used_at),k.used_from||t('ukendt adresse')):t('Ikke brugt endnu')),
      until),
    el('button',{type:'button',class:'btn danger',onclick:function(){revoke(k)},'aria-label':t('Træk "{0}" tilbage',k.name)},t('Træk tilbage')));
}
function logRow(a){
  var who=a.what==='denied'&&!a.who?t('Ukendt'):a.who;
  var text=t(WHAT[a.what]||a.what);
  if(a.target)text+=': '+(a.what==='revoked'&&a.target.charAt(0)==='*'?t('alle'):a.target);
  if(a.result!=='ok')text+=' ('+t(RESULT[a.result]||a.result)+')';
  return el('li',{class:'r ky-row'},el('div',null,el('b',{translate:'no'},who),el('small',null,text+(a.count>1?' × '+a.count:''))),
    el('small',null,KW.clock(a.at)+' · '+a.from));
}
function show(r){
  reach(r.ip);
  KW.region(list,[r.keys,r.broken,Math.floor(Date.now()/60000)],function(){
    if(r.broken)return [el('div',{class:'banner bad'},el('div',null,t('Nøglefilen kan ikke læses, så ingen nøgler virker.'))),
      el('button',{type:'button',class:'btn danger ky-all',onclick:revokeAll},t('Træk alle tilbage'))];
    if(!r.keys.length)return el('p',{class:'muted'},t('Der er ingen nøgler. Ingen programmer har adgang.'));
    var parts=[el('ul',{class:'rows'},r.keys.map(keyRow))];
    if(r.keys.length>1)parts.push(el('button',{type:'button',class:'btn quiet danger ky-all',onclick:revokeAll},t('Træk alle tilbage')));
    return parts;
  });
  KW.region(log,r.audit,function(){
    if(!r.audit.length)return el('p',{class:'muted'},t('Ingen nøgler har været brugt endnu.'));
    return el('ul',{class:'rows'},r.audit.map(logRow));
  });
}
function load(){
  return KW.get('/api/keys').then(show).catch(function(e){
    delete list.dataset.sig;delete log.dataset.sig;
    list.replaceChildren(el('div',{class:'msg error'},t('Det kan ikke ses, hvilke nøgler der er. {0}',e.message)));
    log.replaceChildren();
  });
}
function made(m){
  var full=command(m.key);
  var copy=function(text,label,primary){return el('button',{type:'button',class:'btn'+(primary?' primary':''),onclick:function(){KW.copy(text)}},KW.icon('copy'),label)};
  KW.dialog({title:t('Kopiér nøglen nu'),sub:t('Den vises kun denne ene gang og kan ikke hentes frem igen.'),wide:true,
    body:[el('p',{class:'ky-key',translate:'no'},m.key),copy(m.key,t('Kopiér nøglen'),true),
      el('p',{class:'hint ky-next'},t('Kommandoen til Claude Code, med nøglen sat ind:')),
      el('p',{class:'ky-key',translate:'no'},full),copy(full,t('Kopiér kommandoen'))]});
}
form.addEventListener('submit',function(e){
  e.preventDefault();
  var box=form.querySelector('.form-msg'),button=form.querySelector('button[type=submit]');
  var say=function(text){box.replaceChildren(el('div',{class:'msg error'},text));box.scrollIntoView({block:'nearest'})};
  box.replaceChildren();button.disabled=true;
  KW.post('/keys/create',new URLSearchParams(new FormData(form))).then(function(r){
    button.disabled=false;
    if(!r.ok){say(t(r.error||'Det lykkedes ikke.'));var f=r.field&&form.querySelector('[name="'+r.field+'"]');if(f)f.focus();return}
    form.reset();made(r.made);load();
  }).catch(function(err){button.disabled=false;say(err.message)});
});
load();
setInterval(function(){if(!document.hidden&&list.offsetParent)load()},15000);
window.addEventListener('hashchange',function(){if(location.hash==='#noegler')load()});
})();
"""

EN = {
    "Nøgler til programmer": "Keys for programs",
    "api nøgle claude mcp ai program adgang token": "api key claude mcp ai program access token",
    "Nøgler": "Keys",
    "Med en nøgle kan et program eller en AI, fx Claude, se til serveren. En nøgle kan aldrig slette noget, styre brugere, få reserven til at overtage eller give tilbage eller slukke skærmen. Mens reserven kører, kan den kun læse.":
        "With a key, a program or an AI, such as Claude, can look after the server. A key can never delete anything, manage users, make the standby take over or hand back, or turn off the screen. While the standby is running, it can only read.",
    "Henter nøglerne…": "Fetching the keys…", "Lav en ny nøgle": "Create a new key", "Navn på nøglen": "Name of the key",
    "fx Claude på min computer": "e.g. Claude on my computer", "Hvad må den?": "What may it do?",
    "Kun læse": "Read only", "Se status, apps, maskiner, drev, reserven og apps' logbøger. Kan ikke ændre noget.":
        "See status, apps, machines, drives, the standby and the apps' logs. Cannot change anything.",
    "Køre apps og maskiner": "Run apps and machines", "Det samme, og starte, stoppe og genstarte apps og virtuelle maskiner.":
        "The same, and start, stop and restart apps and virtual machines.",
    "Alt undtagen at slette og styre brugere": "Everything except deleting and managing users",
    "Det samme, og opdatere og tage sikkerhedskopi af apps.": "The same, and update and back up apps.",
    "Hvornår skal den udløbe?": "When should it expire?", "Aldrig": "Never", "Om 1 dag": "In 1 day", "Om 7 dage": "In 7 days",
    "Om 30 dage": "In 30 days", "Om 90 dage": "In 90 days", "Om 1 år": "In 1 year", "Lav nøgle": "Create key",
    "Tilslut Claude": "Connect Claude",
    "Nøglerne virker videre, selvom du skifter adgangskode. Vil du lukke for dem, så træk dem tilbage her.":
        "The keys keep working even if you change the password. To shut them out, revoke them here.",
    "I Claude Code på en computer på dit eget netværk: lav en nøgle, kør kommandoen herunder i en terminal med nøglen sat ind, og spørg derefter fx <q>Hvordan har min server det?</q>":
        "In Claude Code on a computer on your own network: create a key, run the command below in a terminal with the key filled in, and then ask for example <q>How is my server doing?</q>",
    "Kommando til Claude Code": "Command for Claude Code",
    "Andre AI-programmer, der kan bruge MCP over HTTP, skal have adressen og nøglen i deres opsætning:":
        "Other AI programs that can use MCP over HTTP need the address and the key in their settings:",
    "Opsætning til MCP": "MCP settings",
    "Claude i browseren og på telefonen kan ikke nå serveren, for den er ikke på internettet. Nøglen sendes ukrypteret gennem dit netværk: brug den kun derhjemme, og åbn aldrig porten ud til internettet.":
        "Claude in the browser and on the phone cannot reach the server, because it is not on the internet. The key travels unencrypted over your network: use it only at home, and never open the port to the internet.",
    "Til dine egne programmer": "For your own programs",
    "Et lille, fast API under <code>/api/v1</code>. Send nøglen i hovedet <code>Authorization: Bearer</code>, aldrig i adressen. <code>GET /api/v1</code> viser alle adresser.":
        "A small, stable API under <code>/api/v1</code>. Send the key in the <code>Authorization: Bearer</code> header, never in the address. <code>GET /api/v1</code> lists every address.",
    "Eksempel med curl": "Example with curl", "Hvad nøglerne har gjort": "What the keys have done", "Nyeste først": "Newest first",
    "Henter listen…": "Fetching the list…", "NØGLEN": "THE_KEY",
    "Lavede en nøgle": "Created a key", "Trak en nøgle tilbage": "Revoked a key", "Blev afvist": "Was turned away", "Læste": "Read",
    "Startede en app": "Started an app", "Stoppede en app": "Stopped an app", "Genstartede en app": "Restarted an app",
    "Opdaterede en app": "Updated an app", "Tog sikkerhedskopi af en app": "Backed up an app", "Startede en maskine": "Started a machine",
    "Bad en maskine lukke ned": "Asked a machine to shut down", "Genstartede en maskine": "Restarted a machine",
    "Læste overblikket": "Read the overview", "Ledte efter problemer": "Looked for problems", "Læste listen over apps": "Read the list of apps",
    "Læste listen over maskiner": "Read the list of machines", "Læste jobbene": "Read the jobs", "Læste en apps logbog": "Read an app's log",
    "forkert nøgle": "wrong key", "for mange på kort tid": "too many in a short time", "måtte ikke": "not allowed",
    "reserven gik forud": "the standby came first", "maskinen sagde nej": "the machine said no", "optaget": "busy",
    "findes ikke": "does not exist", "maskinen svarede ikke": "the machine did not answer", "forkert forespørgsel": "bad request",
    "Træk nøglen tilbage?": "Revoke the key?",
    "Programmer, der bruger \"{0}\", kommer ikke ind mere. Det sker med det samme.":
        "Programs using \"{0}\" can no longer get in. It happens at once.",
    "Træk tilbage": "Revoke", "Trække alle nøgler tilbage?": "Revoke all keys?",
    "Ingen programmer kommer ind, før du laver en ny nøgle.": "No program gets in until you create a new key.",
    "Træk alle tilbage": "Revoke all", "Udløbet og virker ikke mere": "Expired and no longer works", "Udløber {0}": "Expires {0}",
    "Udløber ikke": "Does not expire", "Sidst brugt {0} fra {1}": "Last used {0} from {1}", "ukendt adresse": "unknown address",
    "Ikke brugt endnu": "Not used yet", "Træk \"{0}\" tilbage": "Revoke \"{0}\"", "alle": "all",
    "Nøglefilen kan ikke læses, så ingen nøgler virker.": "The key file cannot be read, so no key works.",
    "Der er ingen nøgler. Ingen programmer har adgang.": "There are no keys. No program has access.",
    "Ingen nøgler har været brugt endnu.": "No key has been used yet.",
    "Det kan ikke ses, hvilke nøgler der er. {0}": "The keys cannot be listed. {0}",
    "Kopiér nøglen nu": "Copy the key now", "Den vises kun denne ene gang og kan ikke hentes frem igen.":
        "It is shown only this once and cannot be brought back.",
    "Kopiér nøglen": "Copy the key", "Kommandoen til Claude Code, med nøglen sat ind:": "The command for Claude Code, with the key filled in:",
    "Kopiér kommandoen": "Copy the command",
    # answers from /keys/*
    "Giv nøglen et navn på højst 40 tegn.": "Give the key a name of at most 40 characters.",
    "Vælg, hvad nøglen må.": "Choose what the key may do.", "Vælg, hvornår nøglen udløber.": "Choose when the key expires.",
    "Der er allerede 20 nøgler. Træk en tilbage først.": "There are already 20 keys. Revoke one first.",
    "Der er allerede en nøgle med det navn.": "There is already a key with that name.",
    "Nøglefilen kan ikke læses. Tryk på Træk alle tilbage for at starte forfra.":
        "The key file cannot be read. Press Revoke all to start over.",
    "Nøglen kunne ikke gemmes. Er disken fuld?": "The key could not be saved. Is the disk full?",
    "Nøglen er spærret nu, men det kunne ikke gemmes, så den kan virke igen efter en genstart. Er disken fuld?":
        "The key is blocked now, but that could not be saved, so it may work again after a restart. Is the disk full?",
    "Nøglen findes ikke længere.": "The key no longer exists.", "Nøglen er trukket tilbage.": "The key has been revoked.",
    "Alle nøgler er trukket tilbage.": "All keys have been revoked.",
}
