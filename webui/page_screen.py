#!/usr/bin/env python3
"""Skærm (/control and /vnc): the screen now, the profiles, the screen and hardware, troubleshooting
and the remote screen.

render() gives the empty places; JS fills them from KW.store and GET /api/control (data() below).
The changes go through the routes that were there before (/profile-*, /power-profile, /action) and /api/kiosk."""

import json
import os
import re
import shutil
import subprocess

from ui_base import esc, icon, message_html, verdict

ZOOMS = (50, 75, 90, 100, 110, 125, 150, 175, 200)
TABS = (("tab-nu", "Nu"), ("tab-profiler", "Profiler"), ("tab-skaerm", "Skærm og hardware"), ("tab-drift", "Fejlfinding"))
SEARCH = [
    ("/control#tab-profiler", "Profiler", "profil side adresse zoom skift omgang tidsplan"),
    ("/control#tab-skaerm", "Skærm og hardware", "strømprofil smartdash opløsning touch mikrofon"),
    ("/control#tab-drift", "Fejlfinding", "selvtest ret fejl fejloplysninger kopi genstart styringen"),
    ("/vnc", "Fjernskærm", "vnc fjernstyr"),
]


# ---------- what the page asks for ----------
def touch_guardian_label(capabilities):
    touch = capabilities.get("touch", {})
    if touch.get("guardian"):
        return "Klar"
    return {
        "touch_not_detected": "Touch er ikke registreret",
        "event_device_missing": "Touch-enheden er frakoblet",
        "evtest_missing": "evtest mangler",
        "permission_denied": "Mangler adgang til touch-enheden",
    }.get(touch.get("guardian_reason"), "Ikke tilgængelig")


def calibration_label(raw_matrix):
    try:
        values = [float(value.strip()) for value in raw_matrix.split(",")]
    except (AttributeError, ValueError):
        return "Standard/ukendt"
    identity = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)
    if len(values) == 9 and all(abs(value - expected) < 0.000001 for value, expected in zip(values, identity)):
        return "Standard"
    return "Tilpasset"


def _json_file(sv, path):
    try:
        value = json.loads(sv.read_file(path, "{}") or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _output(command, timeout=3):
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _profiles(sv):
    """profiles.json as it is. The script is only asked when there is none yet, because it rewrites the file."""
    stored = _json_file(sv, os.path.join(sv.KIOSK_DIR, "profiles.json"))
    if not stored.get("profiles"):
        try:
            stored = json.loads(_output([os.path.join(sv.KIOSK_DIR, "profile-manager.py"), "list"]) or "{}")
        except ValueError:
            stored = {}
    items = [item for item in stored.get("profiles", []) if isinstance(item, dict) and item.get("name")]
    return items, stored.get("automation") or {}


def _newest(folder, pattern):
    """{"name", "at"} of the newest matching file, or None."""
    try:
        found = [(os.path.getmtime(os.path.join(folder, name)), name) for name in os.listdir(folder) if re.fullmatch(pattern, name)]
    except OSError:
        return None
    return {"at": int(max(found)[0]), "name": max(found)[1]} if found else None


def data(sv, part=""):
    """GET /api/control. part="hardware" runs the slower probes."""
    if part == "hardware":
        return _hardware(sv)
    profiles, automation = _profiles(sv)
    active = sv.read_file(os.path.join(sv.KIOSK_DIR, "active_profile"), "").strip()
    state = _json_file(sv, sv.WARDEN_STATE_PATH)
    return {
        "profiles": [{"name": item["name"], "url": item.get("url", ""), "zoom": item.get("zoom", 100)} for item in profiles],
        "active": active or (profiles[0]["name"] if profiles else ""),
        "automation": automation,
        "state": {"state": state.get("state"), "changed_at": state.get("changed_at")},
        "selftest": _json_file(sv, sv.SELF_TEST_PATH),
        "diagnostics": _newest(sv.DIAGNOSTICS_DIR, r"kiosk-warden-diagnostics-[0-9-]+\.zip"),
        "backup": _newest(os.path.join(sv.KIOSK_DIR, "backups"), r"kiosk-backup-[0-9-]+\.tar\.gz"),
    }


def _hardware(sv):
    _output([os.path.join(sv.KIOSK_DIR, "chrome-lifecycle.py"), "status"], timeout=4)  # refreshes smartdash_status.json
    try:
        display = json.loads(_output([os.path.join(sv.KIOSK_DIR, "warden-state.sh"), "status"], timeout=5)).get("display", {})
    except (ValueError, AttributeError):
        display = {}
    touch = next((line for line in _output(["xinput", "list"]).splitlines() if "touch" in line.lower()), "")
    touch_id = re.search(r"id=(\d+)", touch)
    matrix = re.search(r"Coordinate Transformation Matrix[^:]*:\s*(.+)",
                       _output(["xinput", "list-props", touch_id.group(1)]) if touch_id else "")
    idle = _output(["xprintidle"]) if shutil.which("xprintidle") else ""
    capabilities = _json_file(sv, sv.CAPABILITIES_PATH)
    power = sv.current_power_profile()
    return {
        "display": display,
        "touch": re.sub(r".*↳\s*|\s+id=\d+.*", "", touch).strip() or None,
        "calibration": calibration_label(matrix.group(1)) if matrix else None,
        "idle_s": int(idle) // 1000 if idle.isdigit() else None,
        "idle_tool": bool(shutil.which("xprintidle")),
        "capabilities": capabilities,
        "guardian": touch_guardian_label(capabilities) if capabilities else None,
        "power": power if power in sv.POWER_PROFILES else None,
        "powers": sv.POWER_PROFILES,
        "smartdash": _json_file(sv, sv.SMARTDASH_STATUS_PATH),
    }


# ---------- the page ----------
def _bar(current):
    """The sub-pages: tabs on /control, and the remote screen as its own address."""
    if current == "/vnc":
        items = "".join(f'<a href="/control#{tab}">{label}</a>' for tab, label in TABS)
    else:
        items = '<div class="tabs" role="tablist" data-tabs="control">' + "".join(
            f'<button type="button" role="tab" id="{tab}-btn" aria-controls="{tab}" aria-selected="false">{label}</button>'
            for tab, label in TABS) + "</div>"
    mark = ' aria-current="page"' if current == "/vnc" else ""
    return f'<nav class="subnav sk-bar" aria-label="Undersider">{items}<a href="/vnc"{mark}>Fjernskærm</a></nav>'


def _panel(tab, body):
    hidden = "" if tab == "tab-nu" else " hidden"
    return f'<div class="sk-panel" id="{tab}" role="tabpanel" aria-labelledby="{tab}-btn"{hidden}>{body}</div>'


def _section(title, body, action="", ident=""):
    attr = f' id="{ident}"' if ident else ""
    return f'<section class="sec"{attr}><div class="sec-h"><h2>{title}</h2>{action}</div>{body}</section>'


def _button(ident, label, ico="", cls=""):
    mark = icon(ico) if ico else ""
    return f'<button type="button" class="btn {cls}" id="{ident}">{mark}<span>{label}</span></button>'


def render(ctx):
    if ctx.path == "/vnc":
        return render_vnc(ctx)
    now = (
        '<div class="sk-nu"><div>'
        '<a class="sk-shot" href="/vnc" title="Fjernstyr">'
        f'<img id="skShot" alt="Det, skærmen viser lige nu" hidden><span id="skNoShot">{icon("device-desktop")}<span>Henter billede…</span></span></a>'
        '<p class="muted small sk-at" id="skShotAt"></p>'
        '<div class="actions sk-under">'
        + _button("skReload", "Genindlæs siden", "refresh") + _button("skHard", "Hård genindlæsning")
        + _button("skBrowser", "Genstart browseren", "rotate-clockwise") +
        '</div></div>'
        '<div><p class="muted" id="skNoCtl" hidden>Skærmen kan ikke styres herfra på denne maskine.</p>'
        + _section("Betjening", '<div id="skProfile"></div><div class="ctls" id="skCtl"></div>', ident="skCtlSec") +
        '</div></div>'
    )
    profiles = (
        _section("Profiler", '<div id="skProfiles"><p class="muted sk-wait">Henter…</p></div>',
                 _button("skAdd", "Ny profil", "plus", "quiet"))
        + _section("Automatisk skift", '<div id="skAuto"></div>', _button("skAutoEdit", "Ret", "pencil", "quiet"))
    )
    hardware = '<div class="two"><div id="skScreenInfo"><p class="muted sk-wait">Undersøger maskinen…</p></div><div><div id="skCan"></div><div id="skPower"></div><div id="skDash"></div></div></div>'
    trouble = (
        '<div class="two"><div>'
        + _section("Tilstand", '<div id="skState"><p class="muted sk-wait">Henter…</p></div>')
        + '</div><div>'
        + _section("Hvis noget driller", '<ul class="rows" id="skFix"></ul>')
        + '</div></div>'
    )
    return (
        f'<div id="skVerdict">{verdict("", "Henter status…")}</div>'
        f'{message_html(ctx.message, ctx.error)}{_bar("/control")}'
        + _panel("tab-nu", now) + _panel("tab-profiler", profiles) + _panel("tab-skaerm", hardware) + _panel("tab-drift", trouble)
    )


def render_vnc(ctx):
    sv, conf = ctx.sv, ctx.conf
    active = ctx.extra.get("active")
    active = sv.vnc_is_active() if active is None else active
    head = verdict("", "Fjernskærm", "Se det samme som på skærmen, og tryk på det herfra.")
    body = head + message_html(ctx.message, ctx.error) + _bar("/vnc")
    if not active:
        return body + (
            f'<div class="sk-vncoff">{icon("device-desktop")}<p>Fjernskærmen er slukket.</p>'
            '<form method="post" action="/vnc/start">'
            f'<button class="btn primary big" type="submit">{icon("player-play")}<span>Start fjernskærm</span></button></form></div>'
        )
    port = int(conf.get("KIOSK_NOVNC_PORT", "6080"))
    return body + (
        f'<div class="sk-remote" id="skRemote" data-port="{port}" data-key="{esc(sv.vnc_password_from_conf(conf))}">'
        '<div class="actions sk-vncbar">'
        + _button("skFull", "Fyld skærmen", "maximize", "primary") + _button("skAgain", "Forbind igen", "refresh")
        + f'<a class="btn" id="skTab" target="_blank" rel="noopener" hidden>{icon("external-link")}<span>Åbn i ny fane</span></a>'
        '<form method="post" action="/vnc/stop">'
        f'<button class="btn danger" type="submit">{icon("player-stop")}<span>Stop fjernskærm</span></button></form>'
        + _button("skClose", "Luk fuld skærm", "x", "sk-close") +
        '</div><p class="banner warn" id="skGone" hidden><span>Forbindelsen til fjernskærmen er lukket.</span>'
        '<a class="btn" href="/vnc">Prøv igen</a></p>'
        '<iframe id="vncframe" title="Fjernskærm" allowfullscreen></iframe>'
        '<p class="muted small">Fjernskærmen lukker selv, når du forlader siden.</p></div>'
    )


CSS = r"""
.sk-bar .tabs{display:contents}
.sk-panel{scroll-margin-top:200px}
.sk-wait{padding:14px 2px}
.sk-nu{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:0 32px;align-items:start}
.sk-nu>div{min-width:0}
.sk-shot{display:grid;place-items:center;aspect-ratio:16/9;background:#05080a;border:12px solid #05080a;box-shadow:0 18px 40px rgba(0,10,20,.25);border-radius:20px;overflow:hidden;color:#9fb0ba;text-decoration:none}
.sk-shot img{display:block;width:100%;height:100%;object-fit:contain}
.sk-shot>span{display:flex;flex-direction:column;align-items:center;gap:10px;text-align:center;padding:12px;font-size:13px}
.sk-shot>span svg.i{width:28px;height:28px}
.sk-at{min-height:20px;margin:6px 0}
.sk-under{margin-bottom:28px}
.sk-row{display:flex;align-items:center;gap:12px;min-height:52px;flex-wrap:wrap}
.sk-row,#skCtl>*{border-bottom:1px solid var(--line)}
#skCtl>.ctl+.ctl{border-top:0}
#skCtl>*:last-child{border-bottom:0}
#skProfile .sk-row{background:var(--panel);border:0;border-radius:var(--r-card);padding:5px 16px;margin-bottom:10px}
.sk-row>label,.sk-row>.sk-l{flex:0 0 122px;font-weight:600;font-size:13.5px}
.sk-row>svg.i{color:var(--ink2)}
.sk-row .field{flex:1 1 0;width:0;min-width:0;max-width:calc(100% - 134px)}
.sk-row>small{flex:1 0 100%;color:var(--ink2);font-size:12.5px;margin:-4px 0 6px}
.sk-row .tabs{margin:0;flex:1 1 auto;flex-wrap:nowrap}
.sk-row .tabs button{flex:1 1 0;justify-content:center;padding:0 6px;border:1px solid var(--line2)}
.sk-prof .r{grid-template-columns:minmax(0,1fr) auto}
.sk-prof .who small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sk-act{display:flex;align-items:center;gap:6px}
.sk-val{text-align:right;overflow-wrap:anywhere;min-width:0}
.sk-kv .r{grid-template-columns:minmax(0,1fr) minmax(0,1.2fr)}
.sk-kv .sk-val .state{justify-content:flex-end}
.sk-sum{padding:12px 2px;border-bottom:1px solid var(--line)}
.sk-sum b{display:block}
.sk-times{display:grid;grid-template-columns:minmax(0,120px) minmax(0,1fr) auto;gap:8px;margin-bottom:8px;align-items:center}
.sk-times .field{max-width:none;width:100%}
.sk-bar24{display:flex;height:30px;border-radius:var(--r);overflow:hidden;background:var(--sunk);margin-top:12px}
.sk-bar24 span{min-width:0;overflow:hidden;white-space:nowrap;font-size:12px;padding:6px 0 0 6px;border-left:2px solid var(--bg);background:var(--sunk)}
.sk-bar24 span.odd{background:var(--line)}
.sk-axis{display:flex;justify-content:space-between;font-size:11.5px;color:var(--ink2);margin-bottom:8px}
.sk-checks{margin-top:10px}
.sk-checks summary{cursor:pointer;min-height:44px;display:flex;align-items:center;font-weight:600;font-size:13.5px}
.sk-fix .r{grid-template-columns:minmax(0,1fr) auto}
.sk-fix .actions{justify-content:flex-end}

.sk-vncoff{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;min-height:300px;border:1px dashed var(--line2);border-radius:12px;text-align:center;padding:24px}
.sk-vncoff>svg.i{width:40px;height:40px;color:var(--ink2)}
.sk-vncbar{margin-bottom:12px}
.sk-close{display:none}
#vncframe{display:block;width:100%;height:max(320px,calc(100dvh - 310px));border:0;border-radius:10px;background:#05080a}
.sk-remote>p.muted{margin-top:8px}
.sk-full{position:fixed;inset:0;z-index:70;display:flex;flex-direction:column;background:var(--bg);padding:env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)}
.sk-full .sk-vncbar{margin:6px;justify-content:flex-end}
.sk-full .sk-vncbar>*{display:none}
.sk-full .sk-vncbar>.sk-close{display:inline-flex}
.sk-full #vncframe{flex:1;height:auto;min-height:0;border-radius:0}
.sk-full>p{display:none}

@media (max-width:860px){
 .sk-bar a,.sk-bar button{flex:1 0 auto;justify-content:center;padding:0 10px}
 .sk-nu{grid-template-columns:minmax(0,1fr)}
 .sk-under>*{flex:1 1 140px}
 .sk-vncbar>*,.sk-vncbar form .btn{flex:1 1 140px}
 .sk-vncbar form{display:flex}
 .sk-vncbar>.sk-close{display:none}
 .sk-full .sk-vncbar>.sk-close{display:inline-flex;flex:0 0 auto}
 #vncframe{height:max(320px,calc(100dvh - 470px))}
 .sk-fix .r{grid-template-columns:minmax(0,1fr)}
 .sk-fix .r>.actions{justify-content:flex-start}
}
"""

JS = r"""
var $=function(id){return document.getElementById(id)};

/* ---------- the remote screen ---------- */
var remote=$('skRemote');
if(remote){
  var frame=$('vncframe');
  var address=function(){
    var host=encodeURIComponent(location.hostname),port=remote.getAttribute('data-port');
    return 'http://'+location.hostname+':'+port+'/vnc.html?autoconnect=true&resize=scale&reconnect=true&host='+host+'&port='+port+'&_='+Date.now()+'#password='+encodeURIComponent(remote.getAttribute('data-key'));
  };
  var connect=function(){var url=address();frame.src=url;$('skTab').href=url;$('skTab').hidden=false};
  var full=function(on){
    remote.classList.toggle('sk-full',on);
    if(on&&remote.requestFullscreen)remote.requestFullscreen().catch(function(){});
    else if(!on&&document.fullscreenElement)document.exitFullscreen();
  };
  $('skFull').addEventListener('click',function(){full(true)});
  $('skClose').addEventListener('click',function(){full(false)});
  document.addEventListener('fullscreenchange',function(){if(!document.fullscreenElement)remote.classList.remove('sk-full')});
  document.addEventListener('keydown',function(e){if(e.key==='Escape')full(false)});
  $('skAgain').addEventListener('click',connect);
  var beat=function(){
    KW.post('/vnc/heartbeat').then(function(r){$('skGone').hidden=r.active!==false},function(){$('skGone').hidden=false});
  };
  beat();setInterval(beat,1000);
  var wait=function(left){
    KW.post('/vnc/status').then(function(r){if(r.ready||!left)connect();else setTimeout(wait,250,left-1)},
      function(){if(left)setTimeout(wait,250,left-1);else connect()});
  };
  wait(23);
}
if(!$('skVerdict'))return;

/* ---------- old addresses ---------- */
function alias(){
  var h=location.hash.slice(1);
  if(h==='tab-maskine'){location.replace('/machine');return}
  if(h==='tab-strom'){history.replaceState(null,'','#tab-skaerm');$('tab-skaerm-btn').click()}
}
window.addEventListener('hashchange',alias);
alias();
function open(tab){$(tab+'-btn').click();document.getElementById('main').scrollTop=0}

var info=null,hw=null,hwBusy=false,loading=false,testing=false,last=null;
var list=function(v){return Array.isArray(v)?v:[]};
var btn=function(label,cls,fn,ico){return el('button',{type:'button',class:'btn '+(cls||''),onclick:fn},ico?KW.icon(ico):null,el('span',null,label))};
var shown=function(v){return v==null||v===''?t('Ukendt'):v};

function load(){
  if(loading)return;loading=true;
  KW.get('/api/control').then(function(d){info=d;loading=false;paint()},function(){loading=false;
    if(!info){$('skProfiles').replaceChildren(el('p',{class:'muted sk-wait'},t('Kunne ikke hentes. Prøver igen om lidt.')))}});
}
function hardware(){
  if(hwBusy)return;hwBusy=true;
  KW.get('/api/control?part=hardware').then(function(d){hw=d;hwBusy=false;paintHardware()},function(){hwBusy=false;
    if(!hw)$('skScreenInfo').replaceChildren(el('p',{class:'muted sk-wait'},t('Kunne ikke hentes. Prøver igen om lidt.')))});
}

/* ---------- the sentence on top ---------- */
function facts(d){
  var ov=d.overview||{},k=d.kiosk;
  var screen=(k&&k.screen)||ov.screen||'unknown';
  return {ov:ov,k:k,screen:screen,profile:(ov.profile&&ov.profile.name)||(k&&k.profile)||'',
    fault:screen!=='off'&&(ov.health==='OFF'||ov.chrome===false)};
}
function sentence(d,f){
  if(!d.overview)return ['unk',t('Vi ved ikke, hvordan skærmen har det'),d.error||t('Kiosk Warden svarer ikke lige nu.')];
  if(f.fault)return ['bad',t('Skærmen har en fejl'),f.ov.chrome===false?t('Browseren kører ikke.'):t('Siden på skærmen svarer ikke, som den skal.')];
  if(f.screen==='off')return ['off',t('Skærmen er slukket'),t('Tryk på Tænd skærmen, når den skal vise noget igen.')];
  if(f.screen!=='on')return ['unk',t('Vi ved ikke, om skærmen er tændt'),f.profile?t('Den valgte profil er {0}.',f.profile):''];
  if(f.ov.health!=='ON')return ['unk',t('Skærmen er tændt'),t('Vi har ikke fået en frisk melding om, at siden virker.')];
  return ['ok',f.profile?t('Skærmen viser {0}',f.profile):t('Skærmen er tændt'),t('Den er tændt, og siden svarer, som den skal.')];
}
function paintVerdict(d){
  var f=facts(d),s=sentence(d,f),actions=[];
  if(f.fault)actions.push(btn(t('Find fejlen'),'big primary',function(){open('tab-drift')}));
  if(f.k){
    var on=f.k.screen==='on';
    actions.push(btn(on?t('Sluk skærmen'):t('Tænd skærmen'),'big'+(f.k.screen==='off'?' primary':''),function(){
      var b=this;b.disabled=true;
      KW.kiosk(on?'screen_off':'screen_on').then(function(ok){b.disabled=false;if(ok)setTimeout(shot,1500)});
    },'power'));
  }
  KW.verdict($('skVerdict'),{kind:s[0],title:s[1],text:s[2],actions:actions,key:[s,f.k&&f.k.screen,f.fault]});
}

/* ---------- the picture ---------- */
var shotBusy=false,shotTimer=0,screenState=null;
function noShot(text){$('skShot').hidden=true;$('skNoShot').hidden=false;$('skNoShot').lastElementChild.textContent=text;$('skShotAt').textContent=''}
function shot(){
  clearTimeout(shotTimer);
  if(document.hidden||shotBusy||$('tab-nu').hidden)return;
  if(screenState==='off'){noShot(t('Skærmen er slukket'));return}
  shotBusy=true;
  fetch('/api/screen.jpg',{cache:'no-store',credentials:'same-origin'}).then(function(r){
    if(!r.ok||r.redirected)throw new Error();
    if((r.headers.get('Content-Type')||'').indexOf('image/')!==0)return r.json().then(function(j){noShot(t(j.reason||'Skærmbilledet kan ikke hentes lige nu.'))});
    return r.blob().then(function(blob){
      return new Promise(function(done){
        var reader=new FileReader();
        reader.onload=function(){$('skShot').src=reader.result;$('skShot').hidden=false;$('skNoShot').hidden=true;
          $('skShotAt').textContent=t('billede fra {0}',new Date().toLocaleTimeString(KW.locale,{hour:'2-digit',minute:'2-digit'}));done()};
        reader.readAsDataURL(blob);
      });
    });
  }).catch(function(){noShot(t('Skærmbilledet kan ikke hentes lige nu.'))}).then(function(){shotBusy=false;shotTimer=setTimeout(shot,10000)});
}
document.addEventListener('visibilitychange',function(){if(!document.hidden)shot();else clearTimeout(shotTimer)});
$('tab-nu-btn').addEventListener('click',function(){setTimeout(shot,0)});

/* ---------- the controls ---------- */
var keyboard=KW['switch']({label:t('Skærmtastatur'),change:function(on){return KW.kiosk(on?'keyboard_on':'keyboard_off')}});
var slide=function(label,ico,verb){return KW.slider({label:t(label),icon:ico,step:5,change:function(v){return KW.kiosk(verb,v).then(function(ok){if(ok&&verb==='brightness')setTimeout(shot,1500);return ok})}})};
var light=slide('Lysstyrke','sun','brightness'),sound=slide('Lydstyrke','volume','volume'),mic=slide('Mikrofon','activity','microphone');
var picker=function(id,label,options,change){
  var select=el('select',{class:'field',id:id},options.map(function(o){return el('option',{value:o[0]},o[1])}));
  select.addEventListener('change',function(){change(select)});
  return {el:el('div',{class:'sk-row'},el('label',{'for':id},label),select),select:select};
};
var zoom=picker('skZoom',t('Zoom'),[50,75,90,100,110,125,150,175,200].map(function(z){return [z,z+' %']}),function(s){
  s.disabled=true;
  KW.kiosk('zoom',Number(s.value)).then(function(){s.disabled=false;s.blur();setTimeout(shot,1500);load();paintControls(KW.store.data)});
});
var zoomNote=el('small',null,t('Tænd skærmen for at ændre zoom.'));
zoom.el.appendChild(zoomNote);
var mode=picker('skMode',t('Vindue'),[['Kiosk',t('Kiosk (låst)')],['Fullscreen',t('Fuld skærm')],['Windowed',t('Almindeligt vindue')]],function(s){
  var value=s.value;
  KW.confirm({title:t('Skift visningen?'),text:t('Browseren på skærmen genstarter. Det tager et øjeblik.'),button:t('Skift visning')}).then(function(yes){
    s.blur();
    if(!yes){paintControls(KW.store.data);return}
    s.disabled=true;
    KW.kiosk('window_mode',value).then(function(){s.disabled=false;paintControls(KW.store.data)});
  });
});
var looks=[['Light',t('Lyst')],['Dark',t('Mørkt')],['Auto',t('Auto')]].map(function(o){
  return el('button',{type:'button','data-value':o[0],'aria-pressed':'false',onclick:function(){KW.kiosk('theme',o[0])}},o[1]);
});
var theme=el('div',{class:'sk-row'},el('span',{class:'sk-l'},t('Skærmens farver')),el('div',{class:'tabs',role:'group','aria-label':t('Skærmens farver')},looks));
KW.add($('skCtl'),light.el,sound.el,mic.el,keyboard.el,zoom.el,mode.el,theme);

function paintControls(d){
  var k=d.kiosk;
  $('skNoCtl').hidden=!!k||!d.at;
  $('skCtl').hidden=!k;
  $('skHard').hidden=!k;
  if(k){
    keyboard.set(k.keyboard,k.keyboard?t('Vises'):t('Skjult'));
    light.set(k.brightness);sound.set(k.volume);mic.set(k.microphone);
    if(document.activeElement!==zoom.select)zoom.select.value=String(k.zoom);
    zoom.select.disabled=k.screen==='off';
    zoomNote.hidden=k.screen!=='off';
    if(document.activeElement!==mode.select)mode.select.value=k.window_mode==='Maximized'?'Kiosk':k.window_mode;
    looks.forEach(function(b){b.setAttribute('aria-pressed',String(b.getAttribute('data-value')===k.theme))});
  }
  var profiles=info?info.profiles:[],box=$('skProfile');
  $('skCtlSec').hidden=!k&&profiles.length<2;
  if(box.contains(document.activeElement))return;
  KW.region(box,[profiles.map(function(p){return p.name}),info&&info.active],function(){
    if(profiles.length<2)return null;
    var p=picker('skPick',t('Viser'),profiles.map(function(x){return [x.name,x.name]}),function(s){
      s.disabled=true;var name=s.value;
      show(name).then(function(){s.disabled=false;s.blur();load()});
    });
    p.select.value=info.active;
    return p.el;
  });
}

function reload(verb,button){
  button.disabled=true;
  var done=function(ok){button.disabled=false;if(ok){KW.toast(t('Siden genindlæses'));setTimeout(shot,1500)}};
  if(KW.store.data.kiosk)KW.kiosk(verb).then(done);
  else KW.action('/action',{do:'reload'},t('Siden genindlæses')).then(function(){button.disabled=false});
}
$('skReload').addEventListener('click',function(){reload('reload',this)});
$('skHard').addEventListener('click',function(){reload('hard_reload',this)});
$('skBrowser').addEventListener('click',function(){
  KW.confirm({title:t('Genstart browseren?'),text:t('Skærmen er tom et øjeblik, mens browseren starter igen.'),button:t('Genstart browseren')}).then(function(yes){
    if(yes)KW.action('/action',{do:'restart_chrome'}).then(function(){setTimeout(shot,5000)});
  });
});

/* ---------- profiles ---------- */
function show(name){
  return KW.action('/profile-switch',{name:name},t('Skærmen skifter til {0}',name)).then(function(r){if(r)setTimeout(shot,1500);return r});
}
var bySchedule=function(){var a=(info&&info.automation)||{};return a.enabled&&a.mode==='schedule'&&list(a.schedule).length>0};

function editProfile(item){
  var isNew=!item,active=item&&item.name===info.active;
  var name=el('input',{class:'field',id:'skName',maxlength:'40',autocomplete:'off',value:item?item.name:'',readonly:!isNew});
  var url=el('input',{class:'field',id:'skUrl',type:'url',inputmode:'url',autocomplete:'off',autocapitalize:'none',spellcheck:'false',placeholder:'https://…',value:item?item.url:''});
  var z=el('select',{class:'field',id:'skPZoom'},[50,75,90,100,110,125,150,175,200].map(function(v){return el('option',{value:v,selected:v===Number(item?item.zoom:100)},v+' %')}));
  var error=el('p',{class:'msg error',role:'alert',hidden:true});
  var fail=function(text,field){error.textContent=text;error.hidden=false;if(field)field.focus()};
  var save=el('button',{type:'submit',class:'btn primary',form:'skForm'},isNew?t('Tilføj profil'):t('Gem'));
  var form=el('form',{class:'form',id:'skForm',novalidate:true},error,
    el('label',{'for':'skName'},t('Navn')),name,
    el('label',{'for':'skUrl'},t('Adresse')),url,
    el('label',{'for':'skPZoom'},t('Zoom')),z,
    active?el('p',{class:'muted small',style:'margin-top:10px'},t('Profilen vises nu. Skærmen opdateres, når du gemmer.')):null);
  var foot=[];
  if(!isNew){
    var why=info.profiles.length<2?t('Den sidste profil kan ikke fjernes.'):active?t('Skift til en anden profil, før du fjerner denne.'):'';
    foot.push(why?el('span',{class:'left muted small'},why):el('button',{type:'button',class:'btn danger left',onclick:function(){
      KW.confirm({title:t('Fjern {0}?',item.name),text:t('Profilen fjernes også fra det automatiske skift.'),button:t('Fjern profil'),danger:true}).then(function(yes){
        if(yes)KW.action('/profile-remove',{name:item.name}).then(function(r){if(r){d.close();load()}});
      });
    }},KW.icon('trash'),t('Fjern')));
  }
  foot.push(btn(t('Annullér'),'',function(){d.close()}),save);
  var d=KW.dialog({title:isNew?t('Ny profil'):t('Ret {0}',item.name),body:[form],foot:foot});
  form.addEventListener('submit',function(e){
    e.preventDefault();
    var n=name.value.trim(),u=url.value.trim();
    error.hidden=true;
    if(!/^[A-Za-z0-9 ÆØÅæøå._-]{1,40}$/.test(n))return fail(t('Navnet må kun indeholde bogstaver, tal, mellemrum, punktum og bindestreg.'),name);
    if(isNew&&info.profiles.some(function(p){return p.name===n}))return fail(t('Der findes allerede en profil med det navn.'),name);
    if(!/^https?:\/\/[^\s"\x27\\$`]+$/.test(u))return fail(t('Adressen skal starte med http:// eller https:// og må ikke indeholde mellemrum, anførselstegn eller dollartegn.'),url);
    save.disabled=true;
    KW.action('/profile-add',{name:n,url:u,zoom:z.value}).then(function(r){
      if(!r){save.disabled=false;return}
      d.close();
      (active?show(n):Promise.resolve()).then(load);
    });
  });
}
$('skAdd').addEventListener('click',function(){if(info)editProfile(null)});

function paintProfiles(){
  KW.region($('skProfiles'),[info.profiles,info.active],function(){
    if(!info.profiles.length)return el('p',{class:'muted sk-wait'},t('Ingen profiler endnu.'));
    return el('ul',{class:'rows sk-prof'},info.profiles.map(function(p){
      var active=p.name===info.active;
      return el('li',{class:'r'},
        el('div',{class:'who'},el('span',{class:'mg','aria-hidden':'true'},p.name.charAt(0).toUpperCase()),
          el('div',null,el('b',null,p.name),el('small',null,p.url+(Number(p.zoom)===100?'':' · '+t('zoom {0} %',p.zoom))))),
        el('div',{class:'sk-act'},
          active?KW.state('ok',t('Vises nu')):btn(t('Vis nu'),'',function(){var b=this;b.disabled=true;show(p.name).then(function(){b.disabled=false;load()})}),
          el('button',{type:'button',class:'iconbtn','aria-label':t('Ret {0}',p.name),onclick:function(){editProfile(p)}},KW.icon('pencil'))));
    }));
  });
}

/* ---------- automatic switching ---------- */
function summary(a){
  if(!a.enabled)return [t('Slået fra'),t('Skærmen bliver på den profil, du vælger.')];
  if(a.mode==='schedule'){
    var rows=list(a.schedule);
    if(!rows.length)return [t('Efter tidsplan, men uden tidspunkter'),t('Der sker ingen skift, før der er et tidspunkt.')];
    return [t('Efter tidsplan, hver dag'),rows.map(function(r){return r.time+' '+r.profile}).join(' · ')];
  }
  return [t('På omgang, hvert {0}. minut',a.cycle_minutes),list(a.cycle_profiles).join(' → ')];
}
function paintAuto(){
  var a=info.automation||{};
  KW.region($('skAuto'),a,function(){
    var s=summary(a);
    return el('div',{class:'sk-sum'},el('b',null,s[0]),el('span',{class:'muted small'},s[1]),
      bySchedule()?el('p',{class:'muted small'},t('Vælger du en anden profil, skifter tidsplanen tilbage efter få sekunder.')):null);
  });
}
function minutes(v){var p=String(v).split(':');return Number(p[0])*60+Number(p[1])}
function dayBar(rows){
  var sorted=rows.filter(function(r){return r.time}).sort(function(a,b){return minutes(a.time)-minutes(b.time)});
  if(!sorted.length)return null;
  var spans=[],final=sorted[sorted.length-1];
  if(minutes(sorted[0].time)>0)spans.push([0,minutes(sorted[0].time),final.profile]);
  sorted.forEach(function(r,i){spans.push([minutes(r.time),i+1<sorted.length?minutes(sorted[i+1].time):1440,r.profile])});
  return el('div',null,el('div',{class:'sk-bar24',role:'img','aria-label':t('Døgnet fordelt på profiler')},spans.filter(function(s){return s[1]>s[0]}).map(function(s,i){
    return el('span',{class:i%2?'odd':null,style:'width:'+((s[1]-s[0])/14.4).toFixed(2)+'%',title:s[2]},s[1]-s[0]>=180?s[2]:'');
  })),el('div',{class:'sk-axis','aria-hidden':'true'},['00','06','12','18','24'].map(function(h){return el('span',null,h)})));
}
function editAuto(){
  var a=info.automation||{},names=info.profiles.map(function(p){return p.name});
  var rows=list(a.schedule).map(function(r){return {time:r.time,profile:r.profile}});
  var error=el('p',{class:'msg error',role:'alert',hidden:true});
  var choice=function(value,title,text,checked){
    var input=el('input',{type:'radio',name:'skAutoMode',value:value,checked:checked,onchange:pick});
    return el('label',{class:'choice'},input,el('span',null,title,el('small',null,text)));
  };
  var current=!a.enabled?'off':a.mode==='schedule'?'schedule':'cycle';
  var choices=[choice('off',t('Fra'),t('Du vælger selv, hvad skærmen viser.'),current==='off'),
    choice('cycle',t('Skift på omgang'),t('Profilerne vises efter tur.'),current==='cycle'),
    choice('schedule',t('Efter tidsplan'),t('Bestemte profiler på bestemte tidspunkter, hver dag.'),current==='schedule')];
  var every=el('input',{class:'field',id:'skEvery',type:'number',min:'1',max:'1440',inputmode:'numeric',value:a.cycle_minutes||15});
  var checks=names.map(function(n){return el('input',{type:'checkbox',value:n,checked:list(a.cycle_profiles).indexOf(n)>=0||(!list(a.cycle_profiles).length)})});
  var cycle=el('div',null,el('label',{'for':'skEvery'},t('Skift hvert (minutter)')),every,
    el('label',null,t('Profiler, der er med')),names.map(function(n,i){return el('label',{class:'choice'},checks[i],el('span',null,n))}));
  var times=el('div'),bar=el('div'),sched=el('div',null,bar,times,btn(t('Tilføj tidspunkt'),'',function(){
    rows.push({time:rows.length?'':'07:00',profile:names[0]});paintRows();
    var inputs=times.querySelectorAll('input');inputs[inputs.length-1].focus();
  },'plus'));
  function paintBar(){bar.replaceChildren();KW.add(bar,dayBar(rows))}
  function paintRows(){
    times.replaceChildren();
    rows.forEach(function(r,i){
      var time=el('input',{class:'field',type:'time',value:r.time,'aria-label':t('Tidspunkt')});
      time.addEventListener('input',function(){r.time=time.value;paintBar()});
      var who=el('select',{class:'field','aria-label':t('Profil')},names.map(function(n){return el('option',{value:n,selected:n===r.profile},n)}));
      who.addEventListener('change',function(){r.profile=who.value;paintBar()});
      times.appendChild(el('div',{class:'sk-times'},time,who,el('button',{type:'button',class:'iconbtn','aria-label':t('Fjern tidspunktet'),onclick:function(){rows.splice(i,1);paintRows()}},KW.icon('trash'))));
    });
    paintBar();
  }
  function chosen(){return choices.map(function(c){return c.querySelector('input')}).filter(function(i){return i.checked})[0].value}
  function pick(){var m=chosen();cycle.hidden=m!=='cycle';sched.hidden=m!=='schedule';error.hidden=true}
  var save=el('button',{type:'submit',class:'btn primary',form:'skAutoForm'},t('Gem'));
  var form=el('form',{class:'form',id:'skAutoForm',novalidate:true},error,choices,cycle,sched);
  var d=KW.dialog({title:t('Automatisk skift'),body:[form],foot:[btn(t('Annullér'),'',function(){d.close()}),save]});
  paintRows();pick();
  var fail=function(text){error.textContent=text;error.hidden=false;error.scrollIntoView({block:'nearest'})};
  form.addEventListener('submit',function(e){
    e.preventDefault();
    var m=chosen(),picked=checks.filter(function(c){return c.checked}).map(function(c){return c.value}),mins=Number(every.value);
    var valid=mins>=1&&mins<=1440&&Math.floor(mins)===mins;
    if(m==='cycle'&&!valid)return fail(t('Skriv et helt antal minutter fra 1 til 1440.'));
    if(m==='cycle'&&picked.length<2)return fail(t('Vælg mindst to profiler.'));
    if(m==='schedule'){
      if(!rows.length)return fail(t('Tilføj mindst ét tidspunkt.'));
      if(rows.some(function(r){return !r.time}))return fail(t('Alle linjer skal have et klokkeslæt.'));
      if(rows.some(function(r,i){return rows.some(function(o,j){return j<i&&o.time===r.time})}))return fail(t('To linjer har samme klokkeslæt.'));
    }
    var body=new URLSearchParams();
    body.set('enabled',String(m!=='off'));
    body.set('mode',m==='off'?(a.mode||'cycle'):m);
    body.set('cycle_minutes',String(valid?mins:a.cycle_minutes||15));
    picked.forEach(function(n){body.append('cycle_profile',n)});
    body.set('schedule',rows.filter(function(r){return r.time}).map(function(r){return r.time+'='+r.profile}).join('\n'));
    save.disabled=true;
    KW.post('/profile-automation',body).then(function(r){
      if(!r.ok)throw new Error(t(r.error||'Det lykkedes ikke.'));
      d.close();KW.toast(t('Automatisk skift er gemt.'));load();
    }).catch(function(err){save.disabled=false;fail(err.message)});
  });
}
$('skAutoEdit').addEventListener('click',function(){if(info)editAuto()});

/* ---------- screen and hardware ---------- */
function rows(items){
  return el('ul',{class:'rows sk-kv'},items.map(function(i){return el('li',{class:'r'},el('span',null,i[0]),el('span',{class:'sk-val'},i[1]))}));
}
function can(value){return value===true?KW.state('ok',t('Ja')):value===false?KW.state('off',t('Nej')):KW.state('unk',t('Ikke undersøgt'))}
function paintHardware(){
  var h=hw,s=h.display||{},c=h.capabilities||{},dis=c.display||{},audio=c.audio||{},sensors=c.sensors||{};
  KW.region($('skScreenInfo'),[s,h.touch,h.calibration,h.idle_s],function(){
    var res=s.width&&s.height?s.width+' × '+s.height:null;
    return KW.section(t('Skærmen'),null,rows([
      [t('Tilslutning'),shown(s.output)],[t('Opløsning'),shown(res)],[t('Billedfrekvens'),s.refresh_hz?s.refresh_hz+' Hz':t('Ukendt')],
      [t('Styres med'),shown(s.backend)],[t('Touchskærm'),h.touch||t('Ikke registreret')],[t('Kalibrering'),h.calibration?t(h.calibration):t('Ukendt')],
      [t('Seneste tryk'),!h.idle_tool?t('Kan ikke måles (xprintidle mangler)'):h.idle_s==null?t('Ukendt'):t('for {0} sek. siden',h.idle_s)]]));
  });
  KW.region($('skCan'),[c,h.guardian],function(){
    var probe=btn(t('Undersøg igen'),'quiet',function(){
      var b=this;b.disabled=true;
      KW.action('/action',{do:'probe_capabilities'}).then(function(){b.disabled=false;hardware()});
    },'zoom-scan');
    return KW.section(t('Det kan maskinen'),{action:probe},rows([
      [t('Vække skærmen ved tryk'),h.guardian?KW.state(h.guardian==='Klar'?'ok':'warn',t(h.guardian)):KW.state('unk',t('Ikke undersøgt'))],
      [t('Justere lysstyrken'),dis.brightness_backend?KW.state('ok',t('Ja, via {0}',dis.brightness_backend)):can(c.display?false:null)],
      [t('Afspille lyd'),can(audio.output)],[t('Mikrofon'),can(c.audio?!!audio.microphone:null)],
      [t('Måle lyset i rummet'),can(c.sensors?!!sensors.illuminance:null)],[t('Batteri'),can(c.sensors?!!sensors.battery:null)]]));
  });
  var box=$('skPower');
  if(!box.contains(document.activeElement))KW.region(box,[h.power,h.powers],function(){
    var body;
    if(!h.power)body=el('p',{class:'muted sk-wait'},t('Strømprofilen kan ikke vælges på denne maskine.'));
    else{
      var p=picker('skPowerPick',t('Aktiv profil'),Object.keys(h.powers).map(function(key){return [key,t(h.powers[key])]}),function(sel){
        sel.disabled=true;
        KW.action('/power-profile',{profile:sel.value}).then(function(){sel.disabled=false;sel.blur();hardware()});
      });
      p.select.value=h.power;
      body=el('div',null,p.el,el('p',{class:'muted small'},t('Strømbesparelse bruger mindst strøm. Ydelse giver mest kraft.')));
    }
    return KW.section(t('Strømprofil'),null,body);
  });
  paintDash(h.smartdash||{});
}
function paintDash(s){
  KW.region($('skDash'),s,function(){
    var found=s.supported?KW.state('ok',t('Forbundet')):s.error==='missing_dependency'?KW.state('bad',t('Noget mangler at blive installeret')):
      s.error?KW.state('warn',t('Ingen kontakt')):KW.state('off',t('Ikke fundet'));
    var items=[[t('HA Smartdash'),found]];
    if(s.supported)items.push([t('Lige nu'),s.state==='active'?t('Kører'):s.state==='idle'?t('På pause'):shown(s.state)],[t('Version'),shown(s.release||s.build)]);
    var again=btn(t('Tjek igen'),'quiet',function(){
      var b=this;b.disabled=true;
      KW.get('/api/smartdash-status').then(function(d){hw.smartdash=d;b.disabled=false;delete $('skDash').dataset.sig;paintDash(d)},function(e){b.disabled=false;KW.toast(e.message,'bad')});
    },'refresh');
    return KW.section(t('Pause af dashboard'),{action:again},rows(items),
      s.error_message?el('p',{class:'muted small'},t(s.error_message)):null,
      el('p',{class:'muted small',style:'margin-top:8px'},t('Når skærmen slukkes, kan animationer og kameraer kun sættes på pause, hvis skærmen viser HA Smartdash. Skærmen slukker under alle omstændigheder.')));
  });
}
$('tab-skaerm-btn').addEventListener('click',hardware);

/* ---------- troubleshooting ---------- */
var STATES={ON:['ok','Tændt'],OFF:['off','Slukket'],SLEEPING:['act','Slukker'],WAKING:['act','Vågner'],RECOVERING:['warn','Retter en fejl']};
var CHECKS={dpms_off:'Skærmen kunne slukkes',wake:'Skærmen vågnede igen',resolution:'Opløsningen er rigtig',renderer_layout:'Siden fylder skærmen',ports:'Ingen porte er optaget af andre'};
function paintState(d){
  if(!info)return;
  var f=facts(d),st=info.state||{},test=info.selftest||{};
  KW.region($('skState'),[st,test,f.ov.health,f.ov.chrome],function(){
    var s=STATES[st.state]||['unk','Ukendt'];
    var result=test.result==='passed'?KW.state('ok',t('Bestået')):test.result==='failed'?KW.state('bad',t('Fejlede')):KW.state('unk',t('Ikke kørt endnu'));
    var items=[[t('Skærmens tilstand'),KW.state(s[0],t(s[1]))],
      [t('Siden på skærmen'),f.ov.health==='ON'?KW.state('ok',t('Svarer')):f.ov.health==='OFF'?KW.state('bad',t('Svarer ikke')):KW.state('unk',t('Ukendt'))],
      [t('Browseren'),f.ov.chrome===true?KW.state('ok',t('Kører')):f.ov.chrome===false?KW.state('bad',t('Kører ikke')):KW.state('unk',t('Ukendt'))],
      [t('Seneste selvtest'),result]];
    if(test.checked_at)items.push([t('Testet'),KW.clock(test.checked_at)]);
    if(test.wake_time_ms!=null)items.push([t('Testen tog'),t('{0} sek.',KW.num(test.wake_time_ms/1000,1))]);
    var checks=list(test.checks);
    return el('div',null,rows(items),checks.length?el('details',{class:'sk-checks',open:test.result==='failed'},el('summary',null,t('Hvad testen tjekkede')),
      el('ul',{class:'rows'},checks.map(function(c){return el('li',{class:'r'},el('span',null,t(CHECKS[c.name]||c.name)),KW.state(c.ok?'ok':'bad',c.ok?t('I orden'):t('Fejl')))}))):null);
  });
}
function fixRow(title,text,buttons){return el('li',{class:'r'},el('div',{class:'who'},el('div',null,el('b',null,title),el('small',null,text))),el('div',{class:'actions'},buttons))}
function busyAction(button,label,busy,what){
  var span=button.querySelector('span');button.disabled=true;span.textContent=busy;
  return KW.action('/action',{do:what}).then(function(r){button.disabled=false;span.textContent=label;load();return r});
}
function paintFix(){
  var diag=info&&info.diagnostics,copy=info&&info.backup;
  if(testing)return;
  KW.region($('skFix'),[diag,copy],function(){
    var test=el('button',{type:'button',class:'btn',id:'skTest'},KW.icon('player-play'),el('span',null,t('Kør testen')));
    test.addEventListener('click',function(){
      KW.confirm({title:t('Test at skærmen kan vågne?'),text:t('Testen slukker skærmen og tænder den igen. Det kan tage op til et minut. Var den slukket før, bliver den slukket igen bagefter.'),button:t('Sluk og tænd nu')}).then(function(yes){
        if(!yes)return;
        testing=true;
        busyAction(test,t('Kør testen'),t('Tester…'),'self_test').then(function(){testing=false;delete $('skFix').dataset.sig;paintFix()});
      });
    });
    var recover=btn(t('Prøv at rette'),'',function(){busyAction(this,t('Prøv at rette'),t('Retter…'),'recover')},'first-aid-kit');
    recover.id='skRecover';
    var make=btn(t('Saml nu'),'',function(){busyAction(this,t('Saml nu'),t('Samler…'),'diagnostics')},'package');
    make.id='skDiag';
    var save=btn(t('Gem kopi'),'',function(){busyAction(this,t('Gem kopi'),t('Gemmer…'),'backup')},'archive');
    save.id='skBackup';
    var restart=btn(t('Genstart'),'',function(){
      KW.confirm({title:t('Genstart styringen?'),text:t('Skærmens browser og denne side genstarter. Der går omkring et halvt minut.'),button:t('Genstart styringen')}).then(function(yes){
        if(yes)KW.action('/action',{do:'restart_warden'});
      });
    },'shield-check');
    restart.id='restartWardenManual';
    var download=diag?el('a',{class:'btn',href:'/diagnostics/latest.zip',download:true},KW.icon('download'),el('span',null,t('Hent ZIP'))):null;
    return [
      fixRow(t('Test at skærmen kan vågne'),t('Slukker og tænder skærmen og tjekker, at siden kommer tilbage.'),test),
      fixRow(t('Prøv at rette fejlen'),t('Retter skridt for skridt: skærm, side og til sidst browser.'),recover),
      fixRow(t('Saml fejloplysninger (uden kodeord)'),diag?t('Seneste samling er fra {0}.',KW.clock(diag.at)):t('Laver en ZIP-fil, du kan sende videre.'),[download,make]),
      fixRow(t('Gem kopi af indstillingerne'),copy?t('Seneste kopi: {0}. Den ligger på maskinen i kiosk/backups.',KW.clock(copy.at)):t('Kopien gemmes på maskinen i kiosk/backups.'),save),
      fixRow(t('Genstart styringen'),t('Genstarter Kiosk Warden, ikke selve maskinen.'),restart)];
  });
}
$('skFix').classList.add('sk-fix');

function paint(){
  var d=KW.store.data;
  paintProfiles();paintAuto();paintState(d);paintFix();
  if(d.at)paintControls(d);
}
KW.store.on(function(d){
  if(!d.at)return;
  var f=facts(d);
  paintVerdict(d);
  paintControls(d);
  if(info)paintState(d);
  if(screenState!==f.screen){screenState=f.screen;shot()}
  load();
});
load();
if(!$('tab-skaerm').hidden)hardware();
"""

EN = {
    "Nu": "Now", "Profiler": "Profiles", "Skærm og hardware": "Screen and hardware", "Fejlfinding": "Troubleshooting",
    "Fjernskærm": "Remote screen", "profil side adresse zoom skift omgang tidsplan": "profile page address zoom switch rotate schedule",
    "strømprofil smartdash opløsning touch mikrofon": "power profile smartdash resolution touch microphone",
    "selvtest ret fejl fejloplysninger kopi genstart styringen": "self test fix error information copy restart control",
    "vnc fjernstyr": "vnc remote control",
    "Klar": "Ready", "Touch er ikke registreret": "Touch is not detected", "Touch-enheden er frakoblet": "The touch device is disconnected",
    "evtest mangler": "evtest is missing", "Mangler adgang til touch-enheden": "No access to the touch device",
    "Ikke tilgængelig": "Not available", "Standard": "Default", "Tilpasset": "Adjusted", "Standard/ukendt": "Default/unknown",
    "Strømbesparelse": "Power Saver", "Balanceret": "Balanced", "Ydelse": "Performance",
    "Henter status…": "Fetching status…", "Fjernstyr": "Remote control", "Det, skærmen viser lige nu": "What the screen shows right now",
    "Henter billede…": "Fetching picture…", "Genindlæs siden": "Reload page", "Hård genindlæsning": "Hard reload",
    "Genstart browseren": "Restart browser", "Skærmen kan ikke styres herfra på denne maskine.": "The screen cannot be controlled from here on this machine.",
    "Betjening": "Controls", "Henter…": "Loading…", "Ny profil": "New profile", "Automatisk skift": "Automatic switching", "Ret": "Edit",
    "Undersøger maskinen…": "Checking the machine…", "Tilstand": "State", "Hvis noget driller": "If something is wrong",
    "Se det samme som på skærmen, og tryk på det herfra.": "See what the screen shows and touch it from here.",
    "Fjernskærmen er slukket.": "The remote screen is off.", "Start fjernskærm": "Start remote screen", "Fyld skærmen": "Fill the screen",
    "Forbind igen": "Reconnect", "Åbn i ny fane": "Open in new tab", "Stop fjernskærm": "Stop remote screen",
    "Luk fuld skærm": "Leave full screen", "Forbindelsen til fjernskærmen er lukket.": "The remote screen connection has closed.",
    "Prøv igen": "Try again", "Fjernskærmen lukker selv, når du forlader siden.": "The remote screen closes by itself when you leave the page.",
    "Kunne ikke hentes. Prøver igen om lidt.": "Could not be fetched. Trying again shortly.",
    "Vi ved ikke, hvordan skærmen har det": "We do not know how the screen is doing",
    "Kiosk Warden svarer ikke lige nu.": "Kiosk Warden is not answering right now.", "Skærmen har en fejl": "The screen has a fault",
    "Browseren kører ikke.": "The browser is not running.", "Siden på skærmen svarer ikke, som den skal.": "The page on the screen is not responding properly.",
    "Skærmen er slukket": "The screen is off", "Tryk på Tænd skærmen, når den skal vise noget igen.": "Press Turn screen on when it should show something again.",
    "Vi ved ikke, om skærmen er tændt": "We do not know whether the screen is on", "Den valgte profil er {0}.": "The selected profile is {0}.",
    "Skærmen er tændt": "The screen is on", "Vi har ikke fået en frisk melding om, at siden virker.": "There is no fresh report that the page works.",
    "Skærmen viser {0}": "The screen shows {0}", "Den er tændt, og siden svarer, som den skal.": "It is on and the page responds properly.",
    "Find fejlen": "Find the fault", "Sluk skærmen": "Turn screen off", "Tænd skærmen": "Turn screen on",
    "billede fra {0}": "picture from {0}", "Skærmbilledet kan ikke hentes lige nu.": "The screen picture cannot be fetched right now.",
    "Skærmtastatur": "On-screen keyboard", "Lysstyrke": "Brightness", "Lydstyrke": "Volume", "Mikrofon": "Microphone", "Zoom": "Zoom",
    "Tænd skærmen for at ændre zoom.": "Turn the screen on to change the zoom.", "Vindue": "Window",
    "Kiosk (låst)": "Kiosk (locked)", "Fuld skærm": "Full screen", "Almindeligt vindue": "Ordinary window",
    "Skift visningen?": "Change the view?", "Browseren på skærmen genstarter. Det tager et øjeblik.": "The browser on the screen restarts. It takes a moment.",
    "Skift visning": "Change view", "Lyst": "Light", "Mørkt": "Dark", "Auto": "Auto", "Skærmens farver": "Screen colours",
    "Vises": "Shown", "Skjult": "Hidden", "Viser": "Showing", "Siden genindlæses": "The page is reloading",
    "Genstart browseren?": "Restart the browser?", "Skærmen er tom et øjeblik, mens browseren starter igen.": "The screen is blank for a moment while the browser starts again.",
    "Skærmen skifter til {0}": "The screen switches to {0}", "Tilføj profil": "Add profile", "Gem": "Save", "Navn": "Name", "Adresse": "Address",
    "Profilen vises nu. Skærmen opdateres, når du gemmer.": "This profile is showing now. The screen updates when you save.",
    "Den sidste profil kan ikke fjernes.": "The last profile cannot be removed.",
    "Skift til en anden profil, før du fjerner denne.": "Switch to another profile before removing this one.",
    "Fjern {0}?": "Remove {0}?", "Profilen fjernes også fra det automatiske skift.": "The profile is also removed from automatic switching.",
    "Fjern profil": "Remove profile", "Fjern": "Remove", "Ret {0}": "Edit {0}",
    "Navnet må kun indeholde bogstaver, tal, mellemrum, punktum og bindestreg.": "The name may only hold letters, digits, spaces, dots and hyphens.",
    "Der findes allerede en profil med det navn.": "There is already a profile with that name.",
    "Adressen skal starte med http:// eller https:// og må ikke indeholde mellemrum, anførselstegn eller dollartegn.": "The address must start with http:// or https:// and must not contain spaces, quotes or dollar signs.",
    "Ingen profiler endnu.": "No profiles yet.", "zoom {0} %": "zoom {0} %", "Vises nu": "Showing now", "Vis nu": "Show now",
    "Slået fra": "Off", "Skærmen bliver på den profil, du vælger.": "The screen stays on the profile you choose.",
    "Efter tidsplan, men uden tidspunkter": "By schedule, but without any times",
    "Der sker ingen skift, før der er et tidspunkt.": "Nothing switches until there is a time.",
    "Efter tidsplan, hver dag": "By schedule, every day", "På omgang, hvert {0}. minut": "Rotating, every {0} minutes",
    "Vælger du en anden profil, skifter tidsplanen tilbage efter få sekunder.": "If you pick another profile, the schedule switches back within seconds.",
    "Døgnet fordelt på profiler": "The day divided between profiles", "Fra": "Off", "Du vælger selv, hvad skærmen viser.": "You choose what the screen shows.",
    "Skift på omgang": "Rotate", "Profilerne vises efter tur.": "The profiles take turns.", "Efter tidsplan": "By schedule",
    "Bestemte profiler på bestemte tidspunkter, hver dag.": "Chosen profiles at chosen times, every day.",
    "Skift hvert (minutter)": "Switch every (minutes)", "Profiler, der er med": "Profiles included", "Tilføj tidspunkt": "Add time",
    "Tidspunkt": "Time", "Profil": "Profile", "Fjern tidspunktet": "Remove the time",
    "Skriv et helt antal minutter fra 1 til 1440.": "Enter a whole number of minutes from 1 to 1440.", "Vælg mindst to profiler.": "Select at least two profiles.",
    "Tilføj mindst ét tidspunkt.": "Add at least one time.", "Alle linjer skal have et klokkeslæt.": "Every line needs a time of day.",
    "To linjer har samme klokkeslæt.": "Two lines have the same time.", "Automatisk skift er gemt.": "Automatic switching has been saved.",
    "Ja": "Yes", "Nej": "No", "Ikke undersøgt": "Not checked", "Skærmen": "The screen", "Tilslutning": "Connection", "Opløsning": "Resolution",
    "Billedfrekvens": "Refresh rate", "Styres med": "Controlled with", "Touchskærm": "Touchscreen", "Ikke registreret": "Not detected",
    "Kalibrering": "Calibration", "Seneste tryk": "Last touch", "Kan ikke måles (xprintidle mangler)": "Cannot be measured (xprintidle is missing)",
    "Undersøg igen": "Check again", "Det kan maskinen": "What this machine can do", "Vække skærmen ved tryk": "Wake the screen on touch",
    "Justere lysstyrken": "Adjust the brightness", "Ja, via {0}": "Yes, through {0}", "Afspille lyd": "Play sound",
    "Måle lyset i rummet": "Measure the room light", "Batteri": "Battery",
    "Strømprofilen kan ikke vælges på denne maskine.": "The power profile cannot be chosen on this machine.", "Aktiv profil": "Active profile",
    "Strømbesparelse bruger mindst strøm. Ydelse giver mest kraft.": "Power Saver uses the least power. Performance gives the most.",
    "Strømprofil": "Power profile", "Forbundet": "Connected", "Noget mangler at blive installeret": "Something still needs installing",
    "Ingen kontakt": "No contact", "Ikke fundet": "Not found", "HA Smartdash": "HA Smartdash", "Lige nu": "Right now", "Kører": "Running",
    "På pause": "Paused", "Version": "Version", "Tjek igen": "Check again", "Pause af dashboard": "Dashboard pause",
    "Når skærmen slukkes, kan animationer og kameraer kun sættes på pause, hvis skærmen viser HA Smartdash. Skærmen slukker under alle omstændigheder.":
        "When the screen is turned off, animations and cameras can only be paused if it shows HA Smartdash. The screen turns off either way.",
    "Python-modulet 'websocket' (python3-websocket) mangler. Kør installations- eller opdateringsscriptet igen.":
        "The Python module websocket (python3-websocket) is missing. Run the install or update script again.",
    "Chromes debug-port (127.0.0.1:9222) svarer ikke. Chrome kører muligvis ikke, eller blev startet uden --remote-debugging-port.":
        "Chrome's debug port (127.0.0.1:9222) is not answering. Chrome may not be running, or was started without --remote-debugging-port.",
    "Chrome kører, men ingen synlig side blev fundet (flere faner/vinduer, eller siden er ikke indlæst endnu).":
        "Chrome is running, but no visible page was found (several tabs or windows, or the page has not loaded yet).",
    "Tændt": "On", "Slukket": "Off", "Slukker": "Turning off", "Vågner": "Waking", "Retter en fejl": "Fixing a fault", "Ukendt": "Unknown",
    "Skærmen kunne slukkes": "The screen could be turned off", "Skærmen vågnede igen": "The screen woke again",
    "Opløsningen er rigtig": "The resolution is right", "Siden fylder skærmen": "The page fills the screen",
    "Ingen porte er optaget af andre": "No ports are taken by others", "Bestået": "Passed", "Fejlede": "Failed", "Ikke kørt endnu": "Not run yet",
    "Skærmens tilstand": "Screen state", "Siden på skærmen": "Page on the screen", "Svarer": "Answering", "Svarer ikke": "Not answering",
    "Browseren": "The browser", "Kører ikke": "Not running", "Seneste selvtest": "Latest self test", "Testet": "Tested",
    "Testen tog": "The test took", "{0} sek.": "{0} s", "Hvad testen tjekkede": "What the test checked", "I orden": "OK", "Fejl": "Error",
    "Kør testen": "Run the test", "Test at skærmen kan vågne?": "Test that the screen can wake?",
    "Testen slukker skærmen og tænder den igen. Det kan tage op til et minut. Var den slukket før, bliver den slukket igen bagefter.":
        "The test turns the screen off and on again. It can take up to a minute. If it was off before, it is turned off again afterwards.",
    "Sluk og tænd nu": "Turn off and on now", "Tester…": "Testing…", "Prøv at rette": "Try to fix", "Retter…": "Fixing…",
    "Saml nu": "Collect now", "Samler…": "Collecting…", "Gem kopi": "Save copy", "Gemmer…": "Saving…", "Genstart": "Restart",
    "Genstart styringen?": "Restart the control?",
    "Skærmens browser og denne side genstarter. Der går omkring et halvt minut.": "The screen's browser and this page restart. It takes about half a minute.",
    "Genstart styringen": "Restart the control", "Hent ZIP": "Download ZIP", "Test at skærmen kan vågne": "Test that the screen can wake",
    "Slukker og tænder skærmen og tjekker, at siden kommer tilbage.": "Turns the screen off and on and checks that the page comes back.",
    "Prøv at rette fejlen": "Try to fix the fault", "Retter skridt for skridt: skærm, side og til sidst browser.": "Fixes step by step: screen, page and finally the browser.",
    "Saml fejloplysninger (uden kodeord)": "Collect error information (without passwords)", "Seneste samling er fra {0}.": "The latest collection is from {0}.",
    "Laver en ZIP-fil, du kan sende videre.": "Makes a ZIP file you can pass on.", "Gem kopi af indstillingerne": "Save a copy of the settings",
    "Seneste kopi: {0}. Den ligger på maskinen i kiosk/backups.": "Latest copy: {0}. It is on the machine in kiosk/backups.",
    "Kopien gemmes på maskinen i kiosk/backups.": "The copy is saved on the machine in kiosk/backups.",
    "Genstarter Kiosk Warden, ikke selve maskinen.": "Restarts Kiosk Warden, not the machine itself.",
    # answers from server.py
    "Testen gik godt: skærmen kunne vågne.": "The test went well: the screen could wake.",
    "Testen fejlede. Se hvad der ikke virkede herunder.": "The test failed. See below what did not work.",
    "Skærmen blev rettet og svarer igen.": "The screen was fixed and answers again.",
    "Fejlen kunne ikke rettes.": "The fault could not be fixed.", "Fejloplysningerne er samlet.": "The error information has been collected.",
    "Fejloplysningerne kunne ikke samles.": "The error information could not be collected.",
    "Maskinen er undersøgt igen.": "The machine has been checked again.", "Maskinen kunne ikke undersøges.": "The machine could not be checked.",
    "Kopien af indstillingerne er gemt.": "The copy of the settings has been saved.", "Kopien kunne ikke gemmes.": "The copy could not be saved.",
    "Browseren genstartes.": "The browser is restarting.", "Browseren kunne ikke genstartes.": "The browser could not be restarted.",
    "Styringen genstarter om et øjeblik.": "The control restarts in a moment.",
}
