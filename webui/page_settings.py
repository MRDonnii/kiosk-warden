#!/usr/bin/env python3
"""Indstillinger (/settings, /mqtt, /updates, /changelog) and the pages without the menu
(login, first run, offline, new port).

The render_* functions return the inside of the page; server.py adds the frame. The forms
are ordinary POST forms; the page script sends them in the background, so what was typed
stays put when the server says no."""

import os
import re
import subprocess
import time

import settings_notify
import page_hass
import page_keys
import ui_theme
from ui_base import esc, icon, message_html, state_shape, subnav, verdict

sv = None  # server.py's namespace, set by render() and bind()

BACKENDS = (("auto", "Automatisk (anbefalet)"), ("gnome-x11", "GNOME (X11)"), ("cinnamon-x11", "Cinnamon (X11)"),
            ("x11", "X11"), ("wayland-wlopm", "Wayland (wlopm)"), ("wayland-kde", "Wayland (KDE)"),
            ("raspberry-pi", "Raspberry Pi"), ("ddc", "DDC (gennem skærmkablet)"), ("cec", "CEC (tv over HDMI)"))

SECTIONS = [("/settings#udseende", "Udseende"), ("/settings#maskine", "Denne maskine"), ("/mqtt", "Forbindelser"),
            ("/homeassistant", "Home Assistant"),
            ("/updates", "Opdateringer"), ("/settings#adgang", "Adgang"),
            ("/settings#besked", "Beskeder"), ("/settings#noegler", "Nøgler")]

SEARCH = [("/settings#maskine", "Denne maskine", "navn sprog porte skærm lysstyrke log ud"),
          ("/mqtt", "Forbindelser", "mqtt home assistant adgangsnøgle måler"),
          ("/updates", "Opdateringer", "version udgave opdatering gendan changelog"),
          ("/settings#kontrolrum", "Login fra Kontrolrum", "sso nøgle kontrolrum")]

# Which form field an error message belongs to (matched on the Danish original).
_ERROR_FIELDS = (("Kort navn til MQTT", "KIOSK_ID"), ("MQTT-stien", "BASE_TOPIC"), ("noVNC-porten", "KIOSK_NOVNC_PORT"),
                 ("VNC-porten", "KIOSK_VNC_PORT"), ("Web-UI porten", "KIOSK_WEBUI_PORT"), ("Porten skal", "KIOSK_WEBUI_PORT"),
                 ("sin port", "KIOSK_WEBUI_PORT"), ("styre skærmen", "KIOSK_SCREEN_BACKEND"),
                 ("Lysstyrkegrænser", "KIOSK_BRIGHTNESS_MIN"), ("MQTT-serverens adresse", "MQTT_HOST"),
                 ("MQTT-porten", "MQTT_PORT"), ("Målingerne", "STATS_INTERVAL"), ("Home Assistant URL", "HA_URL"),
                 ("nuværende adgangskode", "current_password"), ("Brugernavn skal", "username"),
                 ("Adgangskoden skal", "password"), ("Kunne ikke læse", "ips"))


def error_field(error):
    return next((field for text, field in _ERROR_FIELDS if error and text in error), None)


def bind(namespace):
    global sv
    sv = namespace


def render(ctx):
    bind(ctx.sv)
    if ctx.path == "/homeassistant":
        return page_hass.render(ctx)
    if ctx.path == "/mqtt":
        return render_mqtt(ctx.conf, ctx.message, ctx.error)
    if ctx.path in ("/updates", "/changelog"):
        return render_updates(ctx.conf, ctx.message, ctx.error)
    if ctx.extra.get("key"):
        return render_kontrolrum_key(ctx.conf, ctx.extra["key"])
    return render_settings(ctx.conf, ctx.message, ctx.error)


# ---------- small builders ----------
def _nav(current):
    return subnav(SECTIONS, current)


def _msg(message, error):
    return f'<div id="setMsg" aria-live="polite">{message_html(message, error)}</div>'


def _section(title, body, note="", ident=""):
    note = f'<span class="note">{note}</span>' if note else ""
    ident = f' id="{ident}"' if ident else ""
    return f'<section class="sec"{ident}><div class="sec-h"><h2>{title}</h2>{note}</div>{body}</section>'


def _field(label, name, value="", kind="text", attrs="", help_text="", ident=""):
    value = "" if kind == "password" else f' value="{esc(value)}"'
    help_html = f'<p class="hint">{help_text}</p>' if help_text else ""
    ident = ident or f"f-{name}"
    return (f'<label for="{ident}">{label}</label><input class="field" id="{ident}" type="{kind}" name="{name}"{value} {attrs}>'
            f'{help_html}')


def _select(label, name, options, current, help_text=""):
    items = "".join(f'<option value="{esc(value)}"{" selected" if value == current else ""}>{esc(text)}</option>'
                    for value, text in options)
    help_html = f'<p class="hint">{help_text}</p>' if help_text else ""
    return f'<label for="f-{name}">{label}</label><select class="field" id="f-{name}" name="{name}">{items}</select>{help_html}'


def _check(name, label, note, checked):
    return (f'<label class="choice"><input type="checkbox" name="{name}" value="true"{" checked" if checked else ""}>'
            f'<span><b>{label}</b><small>{note}</small></span></label>')


def _fold(title, body, ident=""):
    ident = f' id="{ident}"' if ident else ""
    return f'<details class="fold"{ident}><summary>{title}</summary><div class="fold-b">{body}</div></details>'


def _form(action, body, button, button_icon="device-floppy", primary=True, attrs='data-async="save"', ident=""):
    kind = " primary" if primary else ""
    ident = f' id="{ident}"' if ident else ""
    return (f'<form class="form" method="post" action="{action}" {attrs}{ident}><div class="form-msg" role="alert"></div>{body}'
            f'<div class="actions form-go"><button class="btn{kind}" type="submit">{icon(button_icon)}<span>{button}</span></button>'
            '</div></form>')


# ---------- /settings ----------
def render_settings(conf, message=None, error=None):
    body = '<h1 class="sr-only">Indstillinger</h1><p class="muted set-lead">Udseendet gemmes i denne browser. Alt andet gælder for hele maskinen.</p>'
    body += _nav("/settings#udseende") + _msg(message, error) + '<div data-panels>'
    body += ('<div class="set-panel" data-panel="udseende">'
             + _section("Udseende", ui_theme.picker(), "Temaet ændrer kun farver", "udseende") + '</div>')
    body += f'<div class="set-panel narrow" data-panel="maskine" id="maskine">{_machine_form(conf)}</div>'
    body += f'<div class="set-panel narrow" data-panel="adgang" id="adgang">{_access(conf)}</div>'
    body += f'<div class="set-panel" data-panel="besked" id="besked">{settings_notify.render()}</div>'
    body += f'<div class="set-panel narrow" data-panel="noegler" id="noegler">{page_keys.section()}</div>'
    return body + "</div>"


def _machine_form(conf):
    number = 'min="1024" max="65535" required inputmode="numeric"'
    percent = 'min="1" max="100" inputmode="numeric"'
    names = _field("Navn på kiosken", "KIOSK_NAME", conf.get("KIOSK_NAME", ""), attrs="required")
    names += _select("Sprog", "UI_LANGUAGE", (("en", "English"), ("da", "Dansk")), conf.get("UI_LANGUAGE", "en"))
    screen = _check("KIOSK_TOUCH_WAKE", "Tryk på skærmen vækker den", "Det første tryk tænder kun skærmen.",
                    conf.get("KIOSK_TOUCH_WAKE", "true") == "true")
    screen += _check("KIOSK_AUTO_BRIGHTNESS", "Automatisk lysstyrke", "Virker kun, når maskinen har en lyssensor.",
                     conf.get("KIOSK_AUTO_BRIGHTNESS") == "true")
    screen += _fold("Avanceret: skærmen", _select("Måde skærmen styres på", "KIOSK_SCREEN_BACKEND", BACKENDS,
                                                  conf.get("KIOSK_SCREEN_BACKEND", "auto"))
                    + '<div class="pair"><div>' + _field("Laveste lysstyrke (%)", "KIOSK_BRIGHTNESS_MIN",
                                                         conf.get("KIOSK_BRIGHTNESS_MIN", "15"), "number", percent)
                    + '</div><div>' + _field("Højeste lysstyrke (%)", "KIOSK_BRIGHTNESS_MAX",
                                             conf.get("KIOSK_BRIGHTNESS_MAX", "100"), "number", percent) + '</div></div>')
    login = _select("Automatisk logud efter 12 timer", "WEBUI_AUTO_LOGOUT", (("true", "Til"), ("false", "Fra")),
                    conf.get("WEBUI_AUTO_LOGOUT", "true"))
    ports = _fold("Avanceret: porte",
                  _field("Port til webfladen", "KIOSK_WEBUI_PORT", conf.get("KIOSK_WEBUI_PORT", sv.BIND_PORT), "number", number,
                         "Ved ny port genstarter kun webfladen, og browseren sendes videre.")
                  + _field("Port til fjernskærm (VNC)", "KIOSK_VNC_PORT", conf.get("KIOSK_VNC_PORT", "5900"), "number", number)
                  + _field("Port til fjernskærm i browser (noVNC)", "KIOSK_NOVNC_PORT", conf.get("KIOSK_NOVNC_PORT", "6080"),
                           "number", number, "De tre porte skal være forskellige og ledige."), "porte")
    topics = _fold("Avanceret: MQTT-navne",
                   _field("Kort navn til MQTT", "KIOSK_ID", conf.get("KIOSK_ID", ""), attrs="required",
                          help_text="Kun a-z, 0-9 og _.")
                   + _field("MQTT-sti", "BASE_TOPIC", conf.get("BASE_TOPIC", ""), attrs="required",
                            help_text="Stien, som MQTT og Home Assistant bruger."), "mqttnavne")
    body = (_section("Maskinen", names) + _section("Skærmen", screen) + _section("Login og avanceret", login + ports + topics)
            + '<p class="hint">Gem genstarter de berørte tjenester, så skærmen kan blinke et øjeblik.</p>')
    return _form("/save", body, "Gem og genstart")


def _access(conf):
    body = _field("Brugernavn", "username", conf.get("WEBUI_USERNAME", "admin"),
                  attrs='required minlength="3" maxlength="40" autocomplete="username"')
    body += _field("Nuværende adgangskode", "current_password", kind="password", attrs='required autocomplete="current-password"')
    body += _field("Ny adgangskode (mindst 8 tegn)", "password", kind="password",
                   attrs='required minlength="8" autocomplete="new-password"')
    body += _field("Gentag ny adgangskode", "password2", kind="password",
                   attrs='required minlength="8" autocomplete="new-password"')
    if sv.SSO is not None and sv.SSO.status()["enabled"]:
        body += _check("sso_off", "Slå også login fra Kontrolrum fra",
                       "Ellers virker Kontrolrums nøgle stadig efter skiftet.", False)
    body += '<p class="hint">Fjernskærmen får automatisk adgangskode fra dette login.</p>'
    return (_section("Skift administrator-login", _form("/change-password", body, "Skift adgangskode", "key"))
            + render_kontrolrum_card(conf))


def render_kontrolrum_card(conf):
    if sv.SSO is None:
        return ""
    info = sv.SSO.status()
    username = conf.get("WEBUI_USERNAME") or "admin"
    ticked = sv.SSO.user_allowed(username)
    if info["enabled"]:
        kind, state = "ok", f"Slået til. Nøgle {esc(info['fingerprint'])}…"
    elif not info["readable"]:
        kind, state = "warn", "Indstillingerne kan ikke læses. Lav en ny SSO-nøgle."
    else:
        kind, state = "off", "Slået fra. Lav en SSO-nøgle, og sæt den ind i Kontrolrum."
    used = info["last_used"]
    used_text = "Ikke brugt endnu."
    if used:
        stamp = time.strftime("%d-%m-%Y %H:%M", time.localtime(used.get("at", 0)))
        used_text = f"Senest brugt {esc(stamp)} fra {esc(used.get('ip', ''))} som {esc(used.get('user', ''))}."
    body = ('<p class="hint">Kontrolrum logger ind med en nøgle i stedet for en adgangskode. '
            'Det virker kun fra Kontrolrums egen adresse.</p>'
            f'<p class="state">{state_shape(kind)}<span>{state}</span></p><p class="hint">{used_text}</p>')
    if info["rejected_ip"]:
        stamp = time.strftime("%d-%m-%Y %H:%M", time.localtime(info["rejected_at"] or 0))
        body += (f'<div class="msg error">Seneste afviste forsøg {esc(stamp)} fra {esc(info["rejected_ip"])} '
                 f'({esc(info["rejected_text"])}).</div>')
    if info["enabled"] and not info["peers"]:
        body += '<div class="msg error">Skriv Kontrolrums IP-adresse herunder. Indtil da afvises alle login fra Kontrolrum.</div>'
    key_confirm = ('data-confirm="Lav en ny nøgle?" data-confirm-text="Den gamle holder op med at virke med det samme." '
                   'data-confirm-button="Ny nøgle"') if info["enabled"] else ""
    def password(ident):
        return _field("Nuværende adgangskode", "current_password", kind="password",
                      attrs='required autocomplete="current-password"', ident=ident)

    body += (f'<form class="form" method="post" action="/kontrolrum/key#kontrolrum" {key_confirm}>{password("f-key-password")}'
             f'<div class="actions form-go"><button class="btn" type="submit">{icon("key")}'
             f'<span>{"Ny nøgle" if info["enabled"] else "Lav SSO-nøgle"}</span></button></div></form>')
    if info["enabled"]:
        body += ('<div class="actions"><form method="post" action="/kontrolrum/off" data-async="save" data-confirm="Slå login fra Kontrolrum fra?" '
                    'data-confirm-text="Nøglen slettes." data-confirm-button="Slå fra" data-confirm-danger>'
                    '<div class="form-msg" role="alert"></div><button class="btn danger" type="submit">Slå fra</button></form></div>')
    body += _form("/kontrolrum/peers",
                  _field("Kontrolrums IP-adresse", "ips", ", ".join(info["peers"]),
                         attrs='maxlength="400" autocomplete="off" spellcheck="false" placeholder="fx 192.168.1.28"')
                  + password("f-peers-password"),
                  "Gem adresse", primary=False)
    body += _form("/kontrolrum/user",
                  f'<label class="choice"><input type="checkbox" name="allowed" value="true"{" checked" if ticked else ""}>'
                  f'<span>{esc(username)} må logges ind fra Kontrolrum</span></label>', "Gem valget", primary=False)
    return _section("Login fra Kontrolrum", body, ident="kontrolrum")


def render_kontrolrum_key(conf, key):
    body = verdict("", "Login fra Kontrolrum", "Sæt nøglen ind under Automatisk login på Kiosk Warden-tjenesten i Kontrolrum.")
    body += ('<div class="narrow"><div class="msg error">Kopiér nøglen nu. Den vises kun denne ene gang.</div>'
             f'<div class="cmd"><code id="ssoKey">{esc(key)}</code><button type="button" class="btn" data-copy="ssoKey">'
             f'{icon("copy")}<span>Kopiér</span></button></div>'
             '<div class="actions"><a class="btn primary" href="/settings#kontrolrum">Færdig</a></div></div>')
    return body


# ---------- /mqtt ----------
def render_mqtt(conf, message=None, error=None):
    body = verdict("", "Forbindelser", "Opsæt MQTT og den valgfrie forbindelse til Home Assistant.")
    body += _nav("/mqtt") + _msg(message, error) + '<div class="two even">'
    topic = conf.get("BASE_TOPIC") or f'home/kiosk/{conf.get("KIOSK_ID", "kiosk")}'
    fields = _field("MQTT-serverens adresse", "MQTT_HOST", conf.get("MQTT_HOST", ""), attrs='required spellcheck="false"')
    fields += _field("Brugernavn", "MQTT_USER", conf.get("MQTT_USER", ""), attrs='autocomplete="off"')
    fields += _field("Adgangskode", "MQTT_PASS", kind="password", attrs='autocomplete="new-password"',
                     help_text="Tomt felt beholder den gemte. Den tømmes, hvis adressen ændres.")
    fields += _fold("Avanceret",
                    _field("Port", "MQTT_PORT", conf.get("MQTT_PORT", ""), "number", 'required min="1" max="65535"')
                    + _field("Send målinger hvert (sek.)", "STATS_INTERVAL", conf.get("STATS_INTERVAL", ""), "number",
                             'required min="1"'))
    topics = ('<ul class="rows"><li class="r r-set"><span>MQTT-sti</span>'
              f'<code class="mono wrap">{esc(topic)}</code><a class="btn quiet" href="/settings#mqttnavne">Ret</a></li>'
              '<li class="r r-set"><span>Kort navn til MQTT</span>'
              f'<code class="mono wrap">{esc(conf.get("KIOSK_ID", "kiosk"))}</code><span></span></li></ul>')
    body += '<div>' + _section("MQTT", _form("/save-mqtt", fields, "Gem og test", "plug"),
                               "Forbinder Kiosk Warden til Home Assistant") + _section("Navne i MQTT", topics) + '</div>'
    body += '<div>' + _section("Home Assistant", _ha_form(conf), "Valgfrit: viser strømforbrug på Overblik") + '</div>'
    return body + "</div>"


def _ha_form(conf):
    """HA_POWER_ENTITY is always a choice from Home Assistant's own list, never a name to guess."""
    ha_url = conf.get("HA_URL", "")
    current = conf.get("HA_POWER_ENTITY", "")
    fields = _field("Home Assistant-adresse", "HA_URL", ha_url, attrs='placeholder="http://homeassistant.local:8123" spellcheck="false"')
    if ha_url:
        fields += (f'<p class="hint"><a href="{esc(ha_url.rstrip("/"))}/profile/security" target="_blank" rel="noopener">'
                   'Opret en adgangsnøgle i Home Assistant</a></p>')
    fields += _field("Adgangsnøgle fra Home Assistant", "HA_TOKEN", kind="password", attrs='autocomplete="new-password"',
                     help_text="Tomt felt beholder den gemte. Den tømmes, hvis adressen ændres.")
    if not conf.get("HA_TOKEN"):
        fields += '<p class="hint">Gem og test først. Så kan du vælge en måler.</p>'
    else:
        found = sv.ha_client.list_entities(ha_url, conf.get("HA_TOKEN", ""), domain="sensor", device_classes=("power", "energy"))
        if current and current not in {item["entity_id"] for item in found}:
            found.append({"entity_id": current, "name": current})
        if found:
            options = [("", "Ingen måler")] + [(item["entity_id"], f'{item["name"]} ({item["entity_id"]})') for item in found]
            fields += _select("Måler for strøm eller energi", "HA_POWER_ENTITY", options, current)
        else:
            fields += '<p class="hint">Der blev ikke fundet nogen måler for strøm eller energi i Home Assistant.</p>'
    return _form("/save-ha", fields, "Gem og test", "plug")


# ---------- /updates ----------
def render_markdown_lite(text):
    out, in_list = [], False

    def bold(value):
        return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", re.sub(r"`([^`]+)`", r"<code>\1</code>", esc(value)))

    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        item = line.startswith("- ")
        if in_list and not item:
            out.append("</ul>")
            in_list = False
        if line.startswith("## ") or line.startswith("# "):
            out.append(f"<h3>{esc(line.lstrip('# '))}</h3>")
        elif item:
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{bold(line[2:])}</li>")
        elif line:
            out.append(f"<p>{bold(line)}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def _snapshots():
    try:
        names = subprocess.run([os.path.join(sv.KIOSK_DIR, "self-update.sh"), "list"],
                               capture_output=True, text=True, timeout=10).stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        return []
    versions = []
    for name in names:
        match = re.match(r"^(\d+\.\d+\.\d+)-", name)
        if match and match.group(1) not in versions:
            versions.append(match.group(1))
    return versions


def render_updates(conf, message=None, error=None):
    channel = sv.read_file(sv.UPDATE_CHANNEL_PATH, "stable")
    channel = "beta" if channel == "beta" else "stable"
    latest = sv.get_cached_latest_version()
    if not isinstance(latest, dict):
        latest = {}  # never wait for GitHub here; the background check and the search button fill the cache
        with sv._update_lock:
            check_error = sv._update_cache.get("error")
        if check_error and not error:
            error = f"Kunne ikke tjekke for opdateringer: {check_error}"
    installed = sv.current_version()
    newest = latest.get("latest_version")
    waiting = sv.machine.helper_waiting()
    ready = bool(newest) and sv.version_newer(newest, installed)
    ahead = bool(newest) and sv.version_newer(installed, newest)
    if ready:
        head = ("act", "Ny version klar", "Installationen tager normalt et par minutter.")
    elif waiting:
        head = ("act", "Serverdelen venter på en opdatering", "Opdater den herunder. Alt andet virker imens.")
    elif ahead:
        head = ("ok", "Nyere end seneste udgivelse", "Der er intet at installere.")
    elif newest == installed:
        head = ("ok", "Opdateret", "Du kører den nyeste udgave.")
    else:
        head = ("unk", "Det vides ikke, om der er nyt", "Søg efter opdatering for at se den nyeste udgave.")
    search = f'<button type="button" class="btn" id="checkUpdates">{icon("refresh")}<span>Søg efter opdatering</span></button>'
    body = verdict(*head, search) + _nav("/updates") + _msg(message, error)

    body += ('<div id="updateProgress" class="progress" hidden role="status"><div class="progress-meta"><b id="updateProgressText">'
             'Forbereder…</b><span id="updateProgressPercent"></span></div><div class="meter"><i id="updateProgressFill"></i></div></div>'
             '<div id="restartChoice" class="banner info" hidden><div><b>Opdateringen er installeret.</b> '
             'Vælg hvad der skal genstartes, eller fortsæt uden genstart.</div><div class="actions">'
             '<button type="button" class="btn primary" data-restart="restart_warden">Genstart Kiosk Warden</button>'
             '<button type="button" class="btn" data-restart="reboot">Genstart maskinen</button>'
             '<button type="button" class="btn quiet" id="restartLater">Senere</button></div></div>')

    if waiting:
        body += _section("Serverdelen venter på en opdatering",
                         '<p class="hint">Serverdelen har fulde rettigheder på maskinen, så den opdateres kun, når du trykker her. '
                         'Indtil da kører den gamle videre, og nye funktioner kan mangle.</p>'
                         + _form("/helper-update", "", "Opdater serverdelen", "download",
                                 attrs='data-async="save" data-confirm="Opdatere serverdelen?" data-confirm-button="Opdater serverdelen" '
                                       'data-confirm-text="Den nye serverdel hentes fra GitHub og får fulde rettigheder på maskinen."'))

    newest_text = f"v{esc(newest)}" if newest else "Ukendt"
    rows = (f'<ul class="rows"><li class="r"><span>Installeret</span><b class="mono">v{esc(installed)}</b></li>'
            f'<li class="r"><span>Nyeste udgave</span><b class="mono">{newest_text}</b></li></ul>')
    channel_field = _select("Hvilke udgaver", "channel", (("stable", "Stabile udgaver"), ("beta", "Prøveudgaver")), channel)
    install = (f'<form class="form" method="post" action="/update" data-async="update" id="installForm" '
               'data-confirm="Installere den nye version?" data-confirm-text="Kiosk Warden genstarter undervejs." '
               f'data-confirm-button="Installér"><div class="form-msg" role="alert"></div>{channel_field}'
               f'<noscript><button class="btn" type="submit" formaction="/update-channel">Gem valget</button></noscript>'
               '<div class="actions form-go">'
               f'<button class="btn{" primary" if ready else ""}" type="submit" id="installUpdate"{"" if ready else " disabled"}>'
               + (f'{icon("download")}<span>Installer v{esc(newest)}</span>' if ready else
                  f'{icon("download")}<span>Intet at installere</span>')
               + '</button></div></form>')

    url = latest.get("release_url", "")
    notes = latest.get("release_summary") or ""
    news = (f'<div class="notes">{render_markdown_lite(notes)}</div>' if notes else
            '<p class="hint">Ingen release-noter tilgængelige.</p>')
    if url:
        news += (f'<p><a class="btn quiet" href="{esc(url)}" target="_blank" rel="noreferrer">{icon("external-link")}'
                 '<span>Se udgaven på GitHub</span></a></p>')

    versions = _snapshots()
    if versions:
        older = _form("/rollback", _select("Gemt udgave", "version", [(v, v) for v in versions], versions[0]),
                      "Gendan valgt udgave", "arrow-back-up", False,
                      'data-async="rollback" data-confirm="Gendan den valgte udgave?" '
                      'data-confirm-text="Kiosk Warden genstarter." data-confirm-button="Gendan"')
    else:
        older = '<p class="hint">Der er ingen gemte udgaver endnu. Der gemmes en kopi, før hver opdatering.</p>'

    log = sv.read_file(sv.CHANGELOG_PATH, "Ingen changelog fundet endnu.")
    body += '<div class="two even"><div>'
    body += _section("Version", rows + install)
    body += _section("Tidligere udgave", older)
    news_title = "Hvad er nyt (prøveudgave)" if latest.get("prerelease") else "Hvad er nyt"
    body += '</div><div>' + _section(news_title, news)
    body += _fold("Alle ændringer", f'<div class="notes scroll" tabindex="0">{render_markdown_lite(log)}</div>')
    return body + "</div></div>"


# ---------- pages without the menu ----------
def _bare(content):
    return (f'<link rel="stylesheet" href="/static/page-settings.css?v={sv.ASSET_VERSION}">'
            f'<div class="bare"><div class="bare-card"><p class="bare-brand"><img src="/static/icon-reserve.svg" alt="" width="40" height="40">Kiosk Warden</p>'
            f'{content}</div></div>')


def render_port_change(conf, new_port):
    return _bare(
        '<h1>Web-UI porten er ændret</h1><p class="muted" role="status">Forbinder til den nye adresse…</p>'
        '<p class="actions form-go"><a class="btn" id="newWebuiUrl" href="/settings">Fortsæt manuelt</a></p>'
        f"""<script>
  const target = `${{location.protocol}}//${{location.hostname}}:{int(new_port)}/settings`;
  document.getElementById('newWebuiUrl').href = target;
  setTimeout(() => location.replace(target), 3500);
</script>""")


def render_login(conf, next_path="/", error=None, username="", remember=True):
    focus_user = "" if username else " autofocus"
    focus_password = " autofocus" if username else ""
    return _bare(
        f'<h1>Log ind</h1><p class="muted">{esc(conf.get("KIOSK_NAME", "Kiosk"))}</p>{message_html(None, error)}'
        f'<form class="form" method="post" action="/login"><input type="hidden" name="next" value="{esc(sv.safe_next(next_path))}">'
        + _field("Brugernavn", "username", username, attrs=f'required autocomplete="username" autocapitalize="none"{focus_user}')
        + _field("Adgangskode", "password", kind="password", attrs=f'required autocomplete="current-password"{focus_password}')
        + f'<label class="choice"><input type="checkbox" name="remember" value="true"{" checked" if remember else ""}>'
          '<span>Husk mig i 30 dage</span></label>'
          '<button class="btn primary big wide" type="submit">Log ind</button></form>')


def render_first_run(message=None, error=None, username="admin"):
    new = 'required minlength="8" autocomplete="new-password"'
    return _bare(
        '<h1>Velkommen</h1><p class="muted">Opret administrator-login for at beskytte Kiosk Warden, før du gør noget andet.</p>'
        f'{message_html(message, error)}<form class="form" method="post" action="/set-password">'
        + _field("Brugernavn", "username", username,
                 attrs='required minlength="3" maxlength="40" autocomplete="username" autocapitalize="none"')
        + _field("Adgangskode (mindst 8 tegn)", "password", kind="password", attrs=new)
        + _field("Gentag adgangskode", "password2", kind="password", attrs=new)
        + '<button class="btn primary big wide" type="submit">Opret login</button></form>')


def render_offline():
    # Shown on the kiosk's own screen, so both languages are on it whatever the setting is.
    return _bare(
        '<h1 lang="da">Dashboardet svarer ikke</h1>'
        '<p lang="da">Kiosk Warden kører stadig. Dashboardet vises igen af sig selv, når det svarer. '
        'Se efter netværket. Se efter serveren bag dashboardet.</p>'
        '<hr><h2 lang="en">The dashboard is not answering</h2>'
        '<p lang="en">Kiosk Warden is still running and brings it back by itself once it answers. '
        'Check the network and the server behind the dashboard.</p>'
        '<script>setTimeout(()=>location.reload(),30000)</script>')


EN = {'Indstillinger': 'Settings',
 'Slå også login fra Kontrolrum fra': 'Also turn off sign-in from Kontrolrum',
 'Ellers virker Kontrolrums nøgle stadig efter skiftet.': "Otherwise Kontrolrum's key still works after the change.",
 'Login fra Kontrolrum kunne ikke slås fra. Intet er ændret.': 'Sign-in from Kontrolrum could not be turned off. Nothing is changed.',
 'Serverdelen venter på en opdatering': 'The server part is waiting for an update',
 'Opdater den herunder. Alt andet virker imens.': 'Update it below. Everything else works meanwhile.',
 'Serverdelen har fulde rettigheder på maskinen, så den opdateres kun, når du trykker her. Indtil da kører den gamle videre, og nye funktioner kan mangle.': 'The server part has full rights on the machine, so it is only updated when you press here. Until then the old one keeps running, and new features may be missing.',
 'Opdater serverdelen': 'Update the server part',
 'Opdatere serverdelen?': 'Update the server part?',
 'Den nye serverdel hentes fra GitHub og får fulde rettigheder på maskinen.': 'The new server part is fetched from GitHub and gets full rights on the machine.',
 'Serverdelen er opdateret.': 'The server part is updated.',
 'Serverdelen kunne ikke opdateres.': 'The server part could not be updated.',
 'Serverdelen kan ikke opdatere sig selv. Kør sudo ~/kiosk/setup-machine.sh i en terminal på maskinen.': 'The server part cannot update itself. Run sudo ~/kiosk/setup-machine.sh in a terminal on the machine.',
 'Versionsnummeret kan ikke læses.': 'The version number cannot be read.',
 'Ukendt version': 'Unknown version',
 'Serverdelen kan kun opdateres gennem kiosk-brugeren': 'The server part can only be updated through the kiosk user',
 'Serverdelen er ved at blive opdateret': 'The server part is being updated',
 'Den nye serverdel kunne ikke hentes': 'The new server part could not be fetched',
 'Den nye serverdel er for stor': 'The new server part is too large',
 'Serverdelen er allerede så ny som den udgave': 'The server part is already as new as that version',
 'Den nye serverdel er ikke hel': 'The new server part is incomplete',
 'Opsætningen af den nye serverdel blev ikke færdig': 'Setting up the new server part did not finish',
 'Opsætningen af den nye serverdel fejlede': 'Setting up the new server part failed',
 'Den nye udgave svarede ikke. Den tidligere version er sat tilbage.': 'The new version did not answer. The previous version has been restored.',
 'Den nye udgave svarede ikke, og den tidligere version kunne ikke sættes tilbage.': 'The new version did not answer, and the previous version could not be restored.',
 'Ikke opdateret: reserven kører, eller hovedserveren er nede. Prøv igen, når alt er normalt.': 'Not updated: the standby is running, or the main server is down. Try again when everything is normal.',
 'Udseende': 'Appearance',
 'Denne maskine': 'This machine',
 'Forbindelser': 'Connections',
 'Opdateringer': 'Updates',
 'Adgang': 'Access',
 'Udseendet gemmes i denne browser. Alt andet gælder for hele maskinen.': 'The appearance is saved in this browser. Everything else applies to the whole machine.',
 'Temaet ændrer kun farver': 'The theme only changes colours',
 'navn sprog porte skærm lysstyrke log ud': 'name language ports screen brightness sign out',
 'mqtt home assistant adgangsnøgle måler': 'mqtt home assistant access token meter',
 'version udgave opdatering gendan changelog': 'version release update restore changelog',
 'sso nøgle kontrolrum': 'sso key kontrolrum',
 'Automatisk (anbefalet)': 'Automatic (recommended)',
 'DDC (gennem skærmkablet)': 'DDC (through the display cable)',
 'CEC (tv over HDMI)': 'CEC (TV over HDMI)',
 'Maskinen': 'The machine',
 'Navn på kiosken': 'Kiosk name',
 'Sprog': 'Language',
 'Skærmen': 'The screen',
 'Tryk på skærmen vækker den': 'Touching the screen wakes it',
 'Det første tryk tænder kun skærmen.': 'The first touch only turns the screen on.',
 'Automatisk lysstyrke': 'Automatic brightness',
 'Virker kun, når maskinen har en lyssensor.': 'Only works when the machine has a light sensor.',
 'Avanceret: skærmen': 'Advanced: the screen',
 'Måde skærmen styres på': 'How the screen is controlled',
 'Laveste lysstyrke (%)': 'Lowest brightness (%)',
 'Højeste lysstyrke (%)': 'Highest brightness (%)',
 'Automatisk logud efter 12 timer': 'Automatic sign-out after 12 hours',
 'Login og avanceret': 'Sign-in and advanced',
 'Avanceret: porte': 'Advanced: ports',
 'Port til webfladen': 'Web interface port',
 'Ved ny port genstarter kun webfladen, og browseren sendes videre.': 'With a new port only the web interface restarts, and the browser is sent on.',
 'Port til fjernskærm (VNC)': 'Remote screen port (VNC)',
 'Port til fjernskærm i browser (noVNC)': 'Remote screen port in the browser (noVNC)',
 'De tre porte skal være forskellige og ledige.': 'The three ports must be different and free.',
 'Avanceret: MQTT-navne': 'Advanced: MQTT names',
 'Kort navn til MQTT': 'Short name for MQTT',
 'Kun a-z, 0-9 og _.': 'Only a-z, 0-9 and _.',
 'MQTT-sti': 'MQTT path',
 'Stien, som MQTT og Home Assistant bruger.': 'The path MQTT and Home Assistant use.',
 'Gem genstarter de berørte tjenester, så skærmen kan blinke et øjeblik.': 'Saving restarts the affected services, so the screen may flash for a moment.',
 'Gem og genstart': 'Save and restart',
 'Nuværende adgangskode': 'Current password',
 'Ny adgangskode (mindst 8 tegn)': 'New password (at least 8 characters)',
 'Gentag ny adgangskode': 'Repeat new password',
 'Fjernskærmen får automatisk adgangskode fra dette login.': 'The remote screen takes its password from this login automatically.',
 'Skift administrator-login': 'Change administrator login',
 'Skift adgangskode': 'Change password',
 'Kontrolrum logger ind med en nøgle i stedet for en adgangskode. Det virker kun fra Kontrolrums egen adresse.': 'Kontrolrum signs in with a key instead of a password. It only works from '
                                                                                                                 "Kontrolrum's own address.",
 'Lav en ny nøgle?': 'Create a new key?',
 'Den gamle holder op med at virke med det samme.': 'The old one stops working immediately.',
 'Slå login fra Kontrolrum fra?': 'Turn off sign-in from Kontrolrum?',
 'Nøglen slettes.': 'The key will be deleted.',
 'Slå fra': 'Turn off',
 'Gem adresse': 'Save address',
 'Gem valget': 'Save the choice',
 'Kopiér': 'Copy',
 'MQTT-serverens adresse': 'MQTT server address',
 'Adgangskode': 'Password',
 'Tomt felt beholder den gemte. Den tømmes, hvis adressen ændres.': 'Leave empty to keep the saved one. It is cleared when the address changes.',
 'Avanceret': 'Advanced',
 'Send målinger hvert (sek.)': 'Send readings every (sec.)',
 'Ret': 'Edit',
 'Navne i MQTT': 'Names in MQTT',
 'Forbinder Kiosk Warden til Home Assistant': 'Connects Kiosk Warden to Home Assistant',
 'Valgfrit: viser strømforbrug på Overblik': 'Optional: shows power use on Overview',
 'Home Assistant-adresse': 'Home Assistant address',
 'Opret en adgangsnøgle i Home Assistant': 'Create an access token in Home Assistant',
 'Adgangsnøgle fra Home Assistant': 'Access token from Home Assistant',
 'Gem og test først. Så kan du vælge en måler.': 'Save and test first. Then you can choose a meter.',
 'Ingen måler': 'No meter',
 'Måler for strøm eller energi': 'Power or energy meter',
 'Der blev ikke fundet nogen måler for strøm eller energi i Home Assistant.': 'No power or energy meter was found in Home Assistant.',
 'Gem og test': 'Save and test',
 'Installationen tager normalt et par minutter.': 'Installing normally takes a few minutes.',
 'Nyere end seneste udgivelse': 'Newer than the latest release',
 'Der er intet at installere.': 'There is nothing to install.',
 'Du kører den nyeste udgave.': 'You are running the newest release.',
 'Det vides ikke, om der er nyt': 'Not known whether there is an update',
 'Søg efter opdatering for at se den nyeste udgave.': 'Search for updates to see the newest release.',
 'Søg efter opdatering': 'Search for updates',
 'Nyeste udgave': 'Newest release',
 'Hvilke udgaver': 'Which releases',
 'Stabile udgaver': 'Stable releases',
 'Prøveudgaver': 'Test releases',
 'Installere den nye version?': 'Install the new version?',
 'Kiosk Warden genstarter undervejs.': 'Kiosk Warden restarts on the way.',
 'Installér': 'Install',
 'Intet at installere': 'Nothing to install',
 'Se udgaven på GitHub': 'View the release on GitHub',
 'Gemt udgave': 'Saved release',
 'Gendan valgt udgave': 'Restore selected release',
 'Gendan den valgte udgave?': 'Restore the selected release?',
 'Kiosk Warden genstarter.': 'Kiosk Warden restarts.',
 'Gendan': 'Restore',
 'Der er ingen gemte udgaver endnu. Der gemmes en kopi, før hver opdatering.': 'There are no saved releases yet. A copy is saved before every update.',
 'Tidligere udgave': 'Earlier release',
 'Hvad er nyt': "What's new",
 'Hvad er nyt (prøveudgave)': "What's new (test release)",
 'Alle ændringer': 'All changes',
 'Version': 'Version',
 'Velkommen': 'Welcome',
 'Husk mig i 30 dage': 'Remember me for 30 days',
 'Adgangskode (mindst 8 tegn)': 'Password (at least 8 characters)',
 'Gentag adgangskode': 'Repeat password',
 'Fortsæt manuelt': 'Continue manually',
 'Web-UI porten er ændret': 'The Web UI port has changed',
 'Forbinder til den nye adresse…': 'Connecting to the new address…',
 'Venter på, at Kiosk Warden svarer igen…': 'Waiting for Kiosk Warden to answer again…',
 'Kiosk Warden svarer ikke. Genindlæs siden om lidt.': 'Kiosk Warden is not answering. Reload the page in a moment.',
 'Det lykkedes ikke.': 'That did not work.',
 'Den tidligere udgave hentes frem': 'Restoring the earlier release',
 'Indstillingerne er gemt.': 'The settings are saved.',
 'Der kom ingen fremdrift. Opdateringen er måske ikke startet.': 'No progress arrived. The update may not have started.',
 'Opdateringen har ikke givet lyd fra sig længe. Det vides ikke, hvordan den gik.': 'The update has been silent for a long time. It is not known how it went.',
 'Arbejder…': 'Working…',
 'Opdateringen fejlede.': 'The update failed.',
 'Kiosk Warden genstarter. Siden venter…': 'Kiosk Warden is restarting. The page is waiting…',
 'Starter opdateringen…': 'Starting update…',
 'Henter fremdriften…': 'Fetching progress…',
 'Søger på GitHub…': 'Searching GitHub…',
 'Kunne ikke søge efter opdatering: {0}': 'Could not search for updates: {0}',
 'Der er søgt efter opdatering.': 'Searched for updates.',
 'Genstarte maskinen nu?': 'Restart the machine now?',
 'Genstarte Kiosk Warden nu?': 'Restart Kiosk Warden now?',
 'Skærmen er væk, til maskinen er startet igen.': 'The screen is gone until the machine has started again.',
 'Skærmen genindlæses, og siden er væk et øjeblik.': 'The screen reloads, and this page is gone for a moment.',
 'Genstart': 'Restart',
 'Maskinen genstarter': 'The machine is restarting',
 'Kiosk Warden genstarter': 'Kiosk Warden is restarting',
 'Kort navn til MQTT må kun indeholde a-z, 0-9 og _.': 'The short name for MQTT may only contain a-z, 0-9 and _.',
 'MQTT-stien må kun indeholde bogstaver a-z, tal, _ og - i hvert led, adskilt af /.': 'The MQTT path may only contain letters a-z, digits, _ and - in each part, separated by /.',
 'Ugyldig måde at styre skærmen på.': 'Invalid way of controlling the screen.',
 'MQTT-serverens adresse må ikke være tom.': 'The MQTT server address must not be empty.',
 'MQTT-porten skal være mellem 1 og 65535.': 'The MQTT port must be between 1 and 65535.',
 'Målingerne skal sendes mindst hvert sekund (1 eller mere).': 'Readings must be sent every second or less often (1 or more).',
 'MQTT-indstillingerne er gemt, og forbindelsen virker.': 'The MQTT settings are saved, and the connection works.',
 'Gemt, men MQTT-forbindelsen fejlede: ': 'Saved, but the MQTT connection failed: ',
 'Gemt, men forbindelsen til Home Assistant fejlede: ': 'Saved, but the connection to Home Assistant failed: ',
 'Forkert brugernavn eller adgangskode.': 'Incorrect username or password.',
 'Den nuværende adgangskode er forkert.': 'The current password is incorrect.',
 'Adgangskoden skal være mindst 8 tegn og matche i begge felter.': 'The password must be at least 8 characters and match in both fields.',
 'Adgangskoden er skiftet.': 'The password is changed.',
 'Log ind': 'Sign in',
 'Opret login': 'Create login',
 'Dansk': 'Dansk'}

CSS = r"""
.narrow{max-width:620px}
.set-lead{margin-bottom:14px}
.two.even{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
.set-panel .field,.form .field{min-height:40px}
.form .choice{margin-top:10px}
.form .choice b{display:block;font-weight:600}
.hint{font-size:12.5px;color:var(--ink2);margin:6px 0 0;max-width:60ch}
.form-go{margin-top:16px}
.form+.form,.actions+.form{margin-top:14px}
.sec>.state{margin:12px 0 0}
.sec>.actions{margin-top:12px}
.form-msg:not(:empty){margin-top:12px}
.form-msg .msg{margin:0}
.field[aria-invalid="true"]{border-color:var(--bad);box-shadow:0 0 0 1px var(--bad)}
.field-err{color:var(--bad);font-weight:600;font-size:12.5px;margin:4px 0 0}
.fold{margin-top:14px;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.fold+.fold{margin-top:0;border-top:0}
.fold summary{min-height:44px;display:flex;align-items:center;gap:8px;cursor:pointer;font-weight:600}
.fold summary::before{content:"";width:7px;height:7px;border:solid var(--ink2);border-width:2px 2px 0 0;transform:rotate(45deg);flex:none}
.fold[open] summary::before{transform:rotate(135deg)}
.fold-b{padding-bottom:14px}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.wrap{overflow-wrap:anywhere;min-width:0}
.progress{margin-bottom:22px}
.progress-meta{display:flex;justify-content:space-between;gap:12px;margin-bottom:8px}
.progress .meter{height:8px}
.progress .meter i{background:var(--accent);width:0;transition:width .3s}
.progress.bad .meter i{background:var(--bad)}
.notes{padding-top:10px;overflow-wrap:anywhere}
.notes h3{margin:12px 0 6px}
.notes h3:first-child{margin-top:0}
.notes ul{padding-left:18px}
.notes li,.notes p{margin-bottom:6px;max-width:70ch}
.notes code{font:12.5px var(--mono)}
.notes.scroll{max-height:420px;overflow:auto;padding-right:6px}
.bare{min-height:100vh;min-height:100dvh;display:grid;place-items:center;padding:max(24px,env(safe-area-inset-top)) 20px max(24px,env(safe-area-inset-bottom))}
.bare-card{width:100%;max-width:420px;padding:30px 28px;background:var(--bg);color:var(--ink);border-radius:22px;box-shadow:0 40px 90px rgba(0,8,18,.45),0 0 0 1px rgba(0,8,18,.16)}
.bare-card h1{font-size:30px;margin-bottom:6px}
.bare-card h2{margin-bottom:6px}
.bare-card p{margin-bottom:8px}
.bare-card .msg{margin:14px 0 0}
.bare-card hr{border:0;border-top:1px solid var(--line);margin:22px 0}
.bare-card .field{max-width:none;min-height:46px;font-size:16px}
.bare-brand{display:flex;align-items:center;gap:12px;font-weight:700;font-size:17px;margin-bottom:22px!important}
.btn.wide{width:100%;margin-top:16px}
@media (max-width:860px){
 .two.even{grid-template-columns:minmax(0,1fr)}
 .subnav a,.fold summary{min-height:44px}
 .set-panel .field,.form .field{min-height:44px;font-size:16px;max-width:none}
}
@media (max-width:420px){.pair{grid-template-columns:minmax(0,1fr)}}
"""

JS = r"""
var store=window.sessionStorage;
function keep(key,value){try{if(value===null)store.removeItem(key);else store.setItem(key,JSON.stringify(value))}catch(e){}}
function kept(key){try{return JSON.parse(store.getItem(key))}catch(e){return null}}
var msgBox=document.getElementById('setMsg');
function note(box,kind,text){
  if(!box)return;
  box.replaceChildren(el('div',{class:'msg '+(kind==='bad'?'error':'ok')},text));
}
function reloadWith(text,kind){if(text)keep('kw-flash',{text:text,kind:kind||'ok',path:location.pathname});location.reload()}
var flash=kept('kw-flash');
if(flash){keep('kw-flash',null);if(flash.path===location.pathname)note(msgBox,flash.kind,flash.text)}

/* Sub pages on /settings: the address decides which one shows. */
var panels=Array.prototype.slice.call(document.querySelectorAll('[data-panel]'));
if(panels.length){
  var homes={udseende:'udseende',maskine:'maskine',porte:'maskine',mqttnavne:'maskine',adgang:'adgang',kontrolrum:'adgang',besked:'besked',noegler:'noegler'};
  var show=function(first){
    var id=location.hash.slice(1),name=homes[id]||'udseende';
    panels.forEach(function(p){p.hidden=p.getAttribute('data-panel')!==name});
    document.querySelectorAll('.subnav a').forEach(function(a){
      if(a.getAttribute('href')==='/settings#'+name)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
    });
    var target=id&&document.getElementById(id);
    if(target&&target.tagName==='DETAILS')target.open=true;
    var scroll=function(){if(target&&id!==name)target.scrollIntoView();else if(!first||id)document.getElementById('main').scrollTop=0};
    scroll();if(first)window.addEventListener('load',scroll);
  };
  window.addEventListener('hashchange',function(){show(false)});
  show(true);
}
/* A required field inside a closed fold must be shown before the browser can point at it. */
document.addEventListener('invalid',function(e){
  for(var d=e.target.closest('details');d;d=d.parentElement.closest('details'))d.open=true;
},true);

document.querySelectorAll('[data-copy]').forEach(function(b){
  b.addEventListener('click',function(){KW.copy(document.getElementById(b.getAttribute('data-copy')).textContent)});
});

function clearErrors(form){
  form.querySelectorAll('.field-err').forEach(function(n){n.remove()});
  form.querySelectorAll('[aria-invalid]').forEach(function(n){n.removeAttribute('aria-invalid');n.removeAttribute('aria-describedby')});
  var box=form.querySelector('.form-msg');if(box)box.replaceChildren();
}
function showError(form,text,field){
  var input=field&&form.querySelector('[name="'+field+'"]');
  if(!input){var box=form.querySelector('.form-msg');note(box,'bad',text);if(box)box.scrollIntoView({block:'nearest'});return}
  for(var d=input.closest('details');d;d=d.parentElement.closest('details'))d.open=true;
  var line=el('p',{class:'field-err',id:'err-'+field,role:'alert'},text);
  input.setAttribute('aria-invalid','true');input.setAttribute('aria-describedby','err-'+field);
  input.insertAdjacentElement('afterend',line);
  input.focus({preventScroll:true});input.scrollIntoView({block:'center'});
}
function send(form){
  return KW.post(form.getAttribute('action'),new URLSearchParams(new FormData(form)));
}
function busy(form,on){
  form.querySelectorAll('button[type=submit]').forEach(function(b){b.disabled=on});
  if(on)form.setAttribute('aria-busy','true');else form.removeAttribute('aria-busy');
}
function newPort(port){
  var url=location.protocol+'//'+location.hostname+':'+port+'/settings';
  KW.dialog({title:t('Web-UI porten er ændret'),body:[el('p',null,t('Forbinder til den nye adresse…'))],
    foot:[el('a',{class:'btn primary',href:url},t('Fortsæt manuelt'))]});
  setTimeout(function(){location.replace(url)},3500);
}
/* Waits while Kiosk Warden (or the whole machine) restarts, then loads the page again. */
function waitBack(title,needDown){
  var text=el('p',{role:'status'},t('Venter på, at Kiosk Warden svarer igen…'));
  KW.dialog({title:title,body:[text]});
  var started=Date.now(),down=false;
  (function again(){
    setTimeout(function(){
      KW.get('/api/update-status').then(function(){
        var age=Date.now()-started;
        if((down&&age>3000)||(!needDown&&age>15000)||age>180000)location.reload();else again();
      },function(){
        down=true;
        if(Date.now()-started>300000)text.textContent=t('Kiosk Warden svarer ikke. Genindlæs siden om lidt.');
        again();
      });
    },1500);
  })();
}

document.addEventListener('submit',function(e){
  var form=e.target,kind=form.getAttribute('data-async');
  if(!kind||e.defaultPrevented)return;
  e.preventDefault();
  if(form.getAttribute('aria-busy'))return;
  clearErrors(form);busy(form,true);
  if(kind==='update'){startUpdate(form);return}
  send(form).then(function(r){
    busy(form,false);
    if(r.port){newPort(r.port);return}
    if(!r.ok){showError(form,t(r.error||'Det lykkedes ikke.'),r.field);return}
    if(kind==='rollback'){waitBack(t('Den tidligere udgave hentes frem'),false);return}
    reloadWith(r.message||t('Indstillingerne er gemt.'));
  }).catch(function(err){busy(form,false);showError(form,err.message)});
});

/* ---------- updates ---------- */
var bar=document.getElementById('updateProgress'),pollTimer=0,lost=0,track=null;
var installButton=document.getElementById('installUpdate'),restart=document.getElementById('restartChoice');
function progress(percent,text,bad){
  bar.hidden=false;bar.classList.toggle('bad',!!bad);
  document.getElementById('updateProgressText').textContent=text;
  document.getElementById('updateProgressPercent').textContent=percent==null?'':percent+' %';
  if(percent!=null)document.getElementById('updateProgressFill').style.width=percent+'%';
}
function stopTracking(){track=null;keep('kw-upd',null);clearTimeout(pollTimer);pollTimer=0}
function next(ms){clearTimeout(pollTimer);pollTimer=setTimeout(poll,ms||1000)}
var blocked=false;
function lock(on){
  if(!installButton)return;
  if(on&&!installButton.disabled){installButton.disabled=true;blocked=true}
  else if(!on&&blocked){installButton.disabled=false;blocked=false}
}
function poll(){
  KW.get('/api/update-status').then(function(s){
    lost=0;
    var age=Date.now()-Date.parse(s.updated_at||'');
    if(track&&track.before!==null&&(s.updated_at||'')===track.before&&s.result!=='running'){
      if(Date.now()-track.started>60000){stopTracking();lock(false);progress(null,t('Der kom ingen fremdrift. Opdateringen er måske ikke startet.'),true)}
      else next();
      return;
    }
    if(s.result==='running'){
      if(age>600000){stopTracking();lock(false);progress(null,t('Opdateringen har ikke givet lyd fra sig længe. Det vides ikke, hvordan den gik.'),true);return}
      if(!track){track={before:null,started:Date.now()};keep('kw-upd',track)}
      lock(true);
      progress(Math.max(0,Math.min(100,Number(s.percent)||0)),t(s.message||'Arbejder…'));
      next();return;
    }
    if(s.result==='failed'){
      if(track||age<3600000)progress(100,t(s.message||'Opdateringen fejlede.'),true);
      stopTracking();lock(false);return;
    }
    if(s.result==='complete'){
      /* The new version's own page and files are needed, so load again once. */
      if(track){stopTracking();keep('kw-upd-done',s.updated_at);location.reload();return}
      var later='';try{later=localStorage.getItem('kiosk-restart-later')}catch(e){}
      var fresh=kept('kw-upd-done')===s.updated_at||s.restart_required||(age<1800000&&/install/i.test(s.message||''));
      if(fresh&&later!==s.updated_at){restart.hidden=false;restart.dataset.at=s.updated_at||'1'}
      return;
    }
    if(track){stopTracking();lock(false)}
  }).catch(function(){
    if(!track)return;
    lost=lost||Date.now();
    if(Date.now()-lost>300000){progress(null,t('Kiosk Warden svarer ikke. Genindlæs siden om lidt.'),true);next(10000);return}
    progress(null,t('Kiosk Warden genstarter. Siden venter…'));
    next(2000);
  });
}
function startUpdate(form){
  var data=new URLSearchParams(new FormData(form));
  KW.get('/api/update-status').then(function(s){
    var before=s.updated_at||'';
    return KW.post('/update',data).then(function(r){
      if(r.ok===false)throw new Error(t(r.error||'Det lykkedes ikke.'));
      track={before:before,started:Date.now()};keep('kw-upd',track);
      restart.hidden=true;progress(2,t('Starter opdateringen…'));next(300);
    });
  }).catch(function(err){busy(form,false);showError(form,err.message)});
}
if(bar){
  track=kept('kw-upd');
  if(track){lock(true);progress(null,t('Henter fremdriften…'))}
  poll();
  var check=document.getElementById('checkUpdates');
  check.addEventListener('click',function(){
    check.disabled=true;note(msgBox,'ok',t('Søger på GitHub…'));
    KW.post('/api/update-check',new URLSearchParams()).then(function(r){
      if(r.error)throw new Error(t('Kunne ikke søge efter opdatering: {0}',r.error));
      reloadWith(t('Der er søgt efter opdatering.'));
    }).catch(function(err){check.disabled=false;note(msgBox,'bad',err.message)});
  });
  document.getElementById('f-channel').addEventListener('change',function(e){
    var select=e.target;select.disabled=true;
    KW.post('/update-channel',new URLSearchParams({channel:select.value})).then(function(r){
      reloadWith(r.ok?r.message:r.error,r.ok?'ok':'bad');
    }).catch(function(err){select.disabled=false;note(msgBox,'bad',err.message)});
  });
  document.getElementById('restartLater').addEventListener('click',function(){
    try{localStorage.setItem('kiosk-restart-later',restart.dataset.at)}catch(e){}
    restart.hidden=true;
  });
  restart.querySelectorAll('[data-restart]').forEach(function(b){
    b.addEventListener('click',function(){
      var machine=b.getAttribute('data-restart')==='reboot';
      KW.confirm({title:machine?t('Genstarte maskinen nu?'):t('Genstarte Kiosk Warden nu?'),
        text:machine?t('Skærmen er væk, til maskinen er startet igen.'):t('Skærmen genindlæses, og siden er væk et øjeblik.'),
        button:t('Genstart'),danger:machine}).then(function(yes){
        if(!yes)return;
        KW.post('/action',new URLSearchParams({do:b.getAttribute('data-restart')})).then(function(){
          try{localStorage.setItem('kiosk-restart-later',restart.dataset.at)}catch(e){}
          waitBack(machine?t('Maskinen genstarter'):t('Kiosk Warden genstarter'),machine);
        }).catch(function(err){KW.toast(err.message,'bad')});
      });
    });
  });
}
"""

# Phone messages bring their own texts, rules and script.
SEARCH += settings_notify.SEARCH
EN.update({k: v for k, v in settings_notify.EN.items() if k not in EN})
CSS += settings_notify.CSS
JS += settings_notify.JS
# "The server in Home Assistant" is its own module and part of this window.
CSS += page_hass.CSS
JS += page_hass.JS
EN.update(page_hass.EN)
SEARCH += page_hass.SEARCH
# Keys for programs: a section of its own, in page_keys.py
CSS += page_keys.CSS
JS += page_keys.JS
EN.update(page_keys.EN)
SEARCH += page_keys.SEARCH
