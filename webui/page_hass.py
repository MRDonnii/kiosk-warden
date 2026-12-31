"""Page /homeassistant: what Home Assistant gets to see of the server, and whether it may control it."""
import api_hass
import hass_model as model
from ui_base import esc, icon, subnav, verdict


CSS = r"""
.ha-form{display:grid;gap:10px;margin-bottom:26px}
.ha-form fieldset{border:0;margin:0;padding:0;display:grid;gap:10px}
.ha-yaml{margin:0;padding:14px;background:var(--sunk);border:1px solid var(--line);border-radius:var(--r);font:13px/1.5 var(--mono);max-height:340px;overflow:auto;white-space:pre}
.ha-note{margin:0 0 10px;color:var(--ink2)}
.ha-tr-list{display:grid;gap:8px;margin:12px 0}
.ha-tr-row{display:flex;flex-wrap:wrap;align-items:center;gap:10px;padding:10px 12px;background:var(--sunk);border:1px solid var(--line);border-radius:var(--r)}
.ha-tr-row .ip{font:600 14px/1.3 var(--mono);min-width:130px}
.ha-tr-row select{flex:1;min-width:170px}
.ha-tr-add{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
.ha-tr-add input{flex:1;min-width:170px}
.ha-tr-devs{display:grid;gap:6px;margin-top:10px;max-height:280px;overflow:auto}
.ha-tr-dev{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 12px;background:var(--panel);border:1px solid var(--line);border-radius:var(--r)}
.ha-tr-dev small{display:block;color:var(--ink2);font:12px/1.3 var(--mono)}
"""

SEARCH = [("/homeassistant", "Home Assistant", "server apps maskiner drev reserve styring dashboard kort betroede enheder trusted devices login uden kode")]

JS = r"""
;(function(){
var form=document.getElementById('haForm');
if(form){
  var was=form.elements.control.checked;
  form.addEventListener('submit',function(e){
    e.preventDefault();
    var values={};
    Array.prototype.forEach.call(form.querySelectorAll('input[type=checkbox]'),function(b){values[b.name]=b.checked});
    var button=form.querySelector('button[type=submit]');
    var send=function(){
      button.disabled=true;
      KW.post('/api/server/action',{do:'hass',verb:'save',settings:values}).then(function(r){
        if(r&&r.ok===false)throw new Error(t(r.error||'Det lykkedes ikke.'));
        was=values.control;KW.toast(t('Gemt'));setTimeout(function(){location.reload()},1500);
      }).catch(function(err){button.disabled=false;KW.toast(err.message||t('Det lykkedes ikke.'),'bad')});
    };
    if(values.control&&!was){
      KW.confirm({title:t('Lad Home Assistant styre serveren?'),button:t('Tillad styring'),danger:true,
        text:t('Alle, der kan bruge din Home Assistant eller sende til din MQTT-server, kan så starte, stoppe og genstarte apps og virtuelle maskiner.')})
        .then(function(yes){if(yes)send()});
    }else send();
  });
}
var copy=document.getElementById('haCopy');
if(copy)copy.addEventListener('click',function(){KW.copy(document.getElementById('haYaml').textContent)});

var trBox=document.getElementById('haTrusted');
if(trBox){
  var el=KW.el,state={entries:[],users:[],allow_bypass_login:true,devices:[]};
  var listEl=document.getElementById('haTrList'),bypassEl=document.getElementById('haTrBypass'),
      ipEl=document.getElementById('haTrIp'),userEl=document.getElementById('haTrUser'),
      addBtn=document.getElementById('haTrAdd'),saveBtn=document.getElementById('haTrSave'),
      scanBtn=document.getElementById('haTrScan'),filterEl=document.getElementById('haTrFilter'),
      devsEl=document.getElementById('haTrDevs'),restartEl=document.getElementById('haTrRestart');

  function fillUsers(sel,chosen){
    sel.innerHTML='';
    sel.appendChild(el('option',{value:''},t('Vælg bruger ved login')));
    state.users.forEach(function(u){
      var o=el('option',{value:u.id},u.name);
      if(u.id===chosen)o.selected=true;
      sel.appendChild(o);
    });
    if(chosen&&!state.users.some(function(u){return u.id===chosen})){
      var o=el('option',{value:chosen,selected:true},chosen);
      sel.appendChild(o);
    }
  }
  function renderEntries(){
    listEl.innerHTML='';
    if(!state.entries.length){
      listEl.appendChild(el('p',{class:'ha-note'},t('Ingen betroede enheder endnu.')));
      return;
    }
    state.entries.forEach(function(row,idx){
      var sel=el('select',{class:'field','aria-label':t('Bruger')});
      fillUsers(sel,row.user_id||'');
      sel.addEventListener('change',function(){row.user_id=sel.value});
      var rm=el('button',{type:'button',class:'btn',onclick:function(){state.entries.splice(idx,1);renderEntries();renderDevices()}},t('Fjern'));
      listEl.appendChild(el('div',{class:'ha-tr-row'},el('span',{class:'ip'},row.address),sel,rm));
    });
  }
  function hasIp(ip){return state.entries.some(function(e){return e.address===ip})}
  function addAddress(ip,uid){
    ip=String(ip||'').trim();
    if(!ip)return;
    if(hasIp(ip)){KW.toast(t('Enheden er allerede på listen'));return}
    state.entries.push({address:ip,user_id:uid||userEl.value||''});
    renderEntries();renderDevices();
  }
  function renderDevices(){
    devsEl.innerHTML='';
    if(!state.devices.length)return;
    var q=String(filterEl.value||'').trim().toLowerCase();
    var shown=state.devices.filter(function(d){
      if(!q)return true;
      return (d.name||'').toLowerCase().indexOf(q)>=0||d.ip.indexOf(q)>=0||(d.mac||'').indexOf(q)>=0;
    });
    if(!shown.length){devsEl.appendChild(el('p',{class:'ha-note'},t('Ingen enheder matcher søgningen.')));return}
    shown.forEach(function(d){
      var added=hasIp(d.ip);
      var btn=el('button',{type:'button',class:'btn'+(added?'':' primary'),disabled:added,onclick:function(){addAddress(d.ip)}},added?t('Tilføjet'):t('Tilføj'));
      devsEl.appendChild(el('div',{class:'ha-tr-dev'},
        el('div',null,el('b',null,d.name||d.ip),el('small',null,[d.ip,d.mac].filter(Boolean).join(' · '))),btn));
    });
  }
  KW.get('/api/hass/trusted').then(function(r){
    if(!r||!r.ok||!r.available){trBox.hidden=true;return}
    state.entries=Array.isArray(r.entries)?r.entries:[];
    state.users=Array.isArray(r.users)?r.users:[];
    state.allow_bypass_login=r.allow_bypass_login!==false;
    bypassEl.checked=state.allow_bypass_login;
    var kioskUser=state.users.filter(function(u){return u.name.toLowerCase()==='kiosk'})[0];
    fillUsers(userEl,kioskUser?kioskUser.id:'');
    renderEntries();
    trBox.hidden=false;
  }).catch(function(){trBox.hidden=true});

  addBtn.addEventListener('click',function(){
    addAddress(ipEl.value,userEl.value);
    ipEl.value='';
  });
  scanBtn.addEventListener('click',function(){
    scanBtn.disabled=true;
    KW.get('/api/hass/trusted/devices').then(function(r){
      state.devices=(r&&r.ok&&Array.isArray(r.devices))?r.devices:[];
      filterEl.hidden=!state.devices.length;
      renderDevices();
      if(!state.devices.length)KW.toast(t('Ingen enheder fundet på netværket'));
    }).catch(function(){KW.toast(t('Det lykkedes ikke.'),'bad')}).then(function(){scanBtn.disabled=false});
  });
  filterEl.addEventListener('input',renderDevices);
  saveBtn.addEventListener('click',function(){
    saveBtn.disabled=true;
    KW.post('/api/server/action',{do:'hass',verb:'trusted_save',entries:state.entries,allow_bypass_login:bypassEl.checked}).then(function(r){
      if(!r||r.ok===false)throw new Error(t((r&&r.error)||'Det lykkedes ikke.'));
      restartEl.hidden=false;
      KW.toast(t('Gemt i Home Assistant'));
    }).catch(function(err){KW.toast(err.message||t('Det lykkedes ikke.'),'bad')}).then(function(){saveBtn.disabled=false});
  });
}
})();
"""

ROWS = (("apps", "Apps", "Om hver app kører, og om der er en opdatering."),
        ("vms", "Virtuelle maskiner", "Om hver maskine kører."),
        ("drives", "Drev og plads", "Ledig plads, helbred og temperatur."),
        ("standby", "Reserven", "Om reserven er klar, og hvor gammel kopien er."),
        ("backup", "Seneste app-backup", "Hvornår der sidst blev lavet en sikkerhedskopi af en app."))


def _head(chosen, status, host):
    if not chosen["enabled"]:
        return verdict("off", "Serveren vises ikke i Home Assistant", "Slå det til herunder. Skærmen og de andre målere er uændrede.")
    if not host:
        return verdict("warn", "MQTT er ikke sat op", "Skriv MQTT-serverens adresse under Forbindelser først.")
    if not status["alive"]:
        return verdict("unk", "Ved ikke, om der bliver sendt noget", "Tjenesten har ikke meldt sig de seneste minutter.")
    if not status.get("connected"):
        return verdict("bad", "Ingen forbindelse til MQTT-serveren", "Tjek adressen og koden under Forbindelser.")
    if status.get("error"):
        return verdict("warn", "Maskinen kan ikke læses lige nu", status["error"])
    if not status.get("entities"):
        return verdict("act", "Forbundet. Samler oplysninger…")
    return verdict("ok", "Serveren vises i Home Assistant")


def render(ctx):
    import page_settings  # it imports this module
    _check = page_settings._check
    chosen, status = api_hass.chosen(), api_hass.status()
    body = _head(chosen, status, ctx.conf.get("MQTT_HOST"))
    body += subnav(page_settings.SECTIONS, "/homeassistant")
    show = _check("enabled", "Vis serveren i Home Assistant", "Sendes over den samme MQTT-server som resten.", chosen["enabled"])
    show += "".join(_check(key, label, note, chosen[key]) for key, label, note in ROWS)
    control = _check("control", "Lad Home Assistant starte, stoppe og genstarte",
                     "Knapper til apps og virtuelle maskiner.", chosen["control"])
    warn = ('<div class="banner warn">' + icon("alert-triangle") + '<div>Slå kun styring til, hvis du stoler på alle, der kan '
            'bruge din Home Assistant og din MQTT-server. Reserven og låste programmer kan aldrig styres, og intet kan styres, '
            'mens reserven kører.</div></div>')
    memory = ("Hukommelse, processor og temperatur sendes allerede sammen med kioskens andre målere, og opdatering af "
              "Kiosk Warden findes også i forvejen.")
    body += (f'<form class="ha-form" id="haForm"><section class="sec"><div class="sec-h"><h2>Det vises</h2></div>'
             f'<fieldset>{show}</fieldset><p class="hint">{memory}</p></section>'
             f'<section class="sec"><div class="sec-h"><h2>Styring</h2></div>{warn}<fieldset>{control}</fieldset></section>'
             f'<div class="actions"><button class="btn primary" type="submit">{icon("device-floppy")}<span>Gem</span></button></div></form>')
    body += (f'<section class="sec" id="haTrusted" hidden><div class="sec-h"><h2>Betroede enheder (login uden kode)</h2></div>'
             '<p class="ha-note">Vælg hvilke enheder på netværket der må logge direkte på Home Assistant uden adgangskode.</p>'
             '<div class="ha-tr-list" id="haTrList"></div>'
             '<div class="ha-tr-add">'
             '<input class="field" id="haTrIp" placeholder="IP-adresse (f.eks. 192.168.1.50)">'
             '<select class="field" id="haTrUser" aria-label="Bruger"></select>'
             f'<button class="btn" type="button" id="haTrAdd">{icon("plus")}<span>Tilføj</span></button>'
             f'<button class="btn" type="button" id="haTrScan">{icon("search")}<span>Find enheder på netværket</span></button>'
             '</div>'
             '<input class="field" id="haTrFilter" placeholder="Søg efter enhed, navn eller IP…" hidden>'
             '<div class="ha-tr-devs" id="haTrDevs"></div>'
             '<label class="chk" style="margin-top:12px"><input type="checkbox" id="haTrBypass" checked><span><b>Log direkte ind uden brugervalg</b>'
             '<small>Gælder enheder, der har én fast bruger valgt (allow_bypass_login).</small></span></label>'
             '<div class="banner info" id="haTrRestart" hidden style="margin-top:12px">' + icon("info-circle") +
             '<div>Gemt i configuration.yaml. Genstart Home Assistant, for at ændringerne træder i kraft.</div></div>'
             f'<div class="actions"><button class="btn primary" type="button" id="haTrSave">{icon("device-floppy")}<span>Gem betroede enheder</span></button></div>'
             '</section>')
    entities = status.get("entities") if status["alive"] and chosen["enabled"] else None
    yaml = model.card(ctx.conf, entities or [])
    lead = ("Kortet har de ting, der sendes lige nu." if entities else
            "Lige nu har kortet kun kioskens egne målere. Resten kommer med, når serveren bliver sendt.")
    body += (f'<section class="sec"><div class="sec-h"><h2>Kort til dit dashboard</h2></div><p class="ha-note">{lead} '
             'Vælg Tilføj kort og Manuelt i Home Assistant, og sæt teksten ind.</p>'
             f'<pre class="ha-yaml" id="haYaml" tabindex="0">{esc(yaml)}</pre>'
             f'<div class="actions"><button class="btn" type="button" id="haCopy">{icon("copy")}<span>Kopiér</span></button></div></section>')
    return body


EN = {
    "Home Assistant": "Home Assistant",
    "Serveren vises ikke i Home Assistant": "The server is not shown in Home Assistant",
    "Slå det til herunder. Skærmen og de andre målere er uændrede.": "Turn it on below. The screen and the other sensors are unchanged.",
    "MQTT er ikke sat op": "MQTT is not set up",
    "MQTT er ikke sat op.": "MQTT is not set up.",
    "Skriv MQTT-serverens adresse under Forbindelser først.": "Enter the MQTT server's address under Connections first.",
    "Ved ikke, om der bliver sendt noget": "Not known whether anything is being sent",
    "Tjenesten har ikke meldt sig de seneste minutter.": "The service has not reported in during the last few minutes.",
    "Ingen forbindelse til MQTT-serveren": "No connection to the MQTT server",
    "Tjek adressen og koden under Forbindelser.": "Check the address and password under Connections.",
    "Maskinen kan ikke læses lige nu": "The machine cannot be read right now",
    "Forbundet. Samler oplysninger…": "Connected. Collecting information…",
    "Serveren vises i Home Assistant": "The server is shown in Home Assistant",
    "Vis serveren i Home Assistant": "Show the server in Home Assistant",
    "Sendes over den samme MQTT-server som resten.": "Sent over the same MQTT server as the rest.",
    "Apps": "Apps", "Om hver app kører, og om der er en opdatering.": "Whether each app is running, and whether there is an update.",
    "Virtuelle maskiner": "Virtual machines", "Om hver maskine kører.": "Whether each machine is running.",
    "Drev og plads": "Drives and space", "Ledig plads, helbred og temperatur.": "Free space, health and temperature.",
    "Reserven": "Standby", "Om reserven er klar, og hvor gammel kopien er.": "Whether the standby is ready, and how old the copy is.",
    "Seneste app-backup": "Latest app backup",
    "Hvornår der sidst blev lavet en sikkerhedskopi af en app.": "When a backup of an app was last made.",
    "Lad Home Assistant starte, stoppe og genstarte": "Let Home Assistant start, stop and restart",
    "Knapper til apps og virtuelle maskiner.": "Buttons for apps and virtual machines.",
    "Slå kun styring til, hvis du stoler på alle, der kan bruge din Home Assistant og din MQTT-server. Reserven og låste programmer kan aldrig styres, og intet kan styres, mens reserven kører.":
        "Only turn control on if you trust everyone who can use your Home Assistant and your MQTT server. The standby and locked programs can never be controlled, and nothing can be controlled while the standby is running.",
    "Hukommelse, processor og temperatur sendes allerede sammen med kioskens andre målere, og opdatering af Kiosk Warden findes også i forvejen.":
        "Memory, processor and temperature are already sent with the kiosk's other sensors, and updating Kiosk Warden is there already too.",
    "Det vises": "What is shown", "Styring": "Control", "Gem": "Save",
    "Kort til dit dashboard": "Card for your dashboard",
    "Kortet har de ting, der sendes lige nu.": "The card has what is being sent right now.",
    "Lige nu har kortet kun kioskens egne målere. Resten kommer med, når serveren bliver sendt.":
        "Right now the card only has the kiosk's own sensors. The rest is added once the server is being sent.",
    "Vælg Tilføj kort og Manuelt i Home Assistant, og sæt teksten ind.": "In Home Assistant choose Add card and Manual, and paste the text.",
    "Kopiér": "Copy", "Gemt": "Saved", "Lad Home Assistant styre serveren?": "Let Home Assistant control the server?",
    "Tillad styring": "Allow control", "Det lykkedes ikke.": "That did not work.",
    "Alle, der kan bruge din Home Assistant eller sende til din MQTT-server, kan så starte, stoppe og genstarte apps og virtuelle maskiner.":
        "Everyone who can use your Home Assistant or send to your MQTT server can then start, stop and restart apps and virtual machines.",
    "Betroede enheder (login uden kode)": "Trusted devices (login without password)",
    "Vælg hvilke enheder på netværket der må logge direkte på Home Assistant uden adgangskode.":
        "Choose which devices on the network may sign in to Home Assistant without a password.",
    "IP-adresse (f.eks. 192.168.1.50)": "IP address (e.g. 192.168.1.50)",
    "Bruger": "User", "Tilføj": "Add", "Tilføjet": "Added", "Fjern": "Remove",
    "Find enheder på netværket": "Find devices on the network",
    "Søg efter enhed, navn eller IP…": "Search by device, name or IP…",
    "Log direkte ind uden brugervalg": "Sign in directly without choosing a user",
    "Gælder enheder, der har én fast bruger valgt (allow_bypass_login).":
        "Applies to devices with one user selected (allow_bypass_login).",
    "Gemt i configuration.yaml. Genstart Home Assistant, for at ændringerne træder i kraft.":
        "Saved to configuration.yaml. Restart Home Assistant for the changes to take effect.",
    "Gem betroede enheder": "Save trusted devices",
    "Vælg bruger ved login": "Choose user at login",
    "Ingen betroede enheder endnu.": "No trusted devices yet.",
    "Enheden er allerede på listen": "Device is already on the list",
    "Ingen enheder matcher søgningen.": "No devices match the search.",
    "Ingen enheder fundet på netværket": "No devices found on the network",
    "Gemt i Home Assistant": "Saved in Home Assistant",
}
