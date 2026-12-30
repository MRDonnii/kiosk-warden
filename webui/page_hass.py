"""Page /homeassistant: what Home Assistant gets to see of the server, and whether it may control it."""
import api_hass
import hass_model as model
from ui_base import esc, icon, subnav, verdict


CSS = r"""
.ha-form{display:grid;gap:10px;margin-bottom:26px}
.ha-form fieldset{border:0;margin:0;padding:0;display:grid;gap:10px}
.ha-yaml{margin:0;padding:14px;background:var(--sunk);border:1px solid var(--line);border-radius:var(--r);font:13px/1.5 var(--mono);max-height:340px;overflow:auto;white-space:pre}
.ha-note{margin:0 0 10px;color:var(--ink2)}
"""

SEARCH = [("/homeassistant", "Home Assistant", "server apps maskiner drev reserve styring dashboard kort")]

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
}
