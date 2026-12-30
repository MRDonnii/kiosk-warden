#!/usr/bin/env python3
"""kiosk-warden web UI: setup + local control panel.

Stdlib-only on purpose (no pip installs needed on the kiosk). Binds to
0.0.0.0:8080 by default so it can be reached from other devices on the LAN
(e.g. a phone) — see README for restricting it to localhost instead.
"""
import base64
import binascii
import collections
import gzip
import http.cookies
import hashlib
import hmac
import html
import http.server
import json
import os
import re
import secrets
import shutil
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request

import api_areas
import apiweb
import charts
import events as timeline
import ha_client
import history
import machine
import page_settings
import stream
import ui_icons
import ui_shell

# Sign-in from Kontrolrum is an extra: if the module cannot be loaded, the web UI
# carries on with its normal login and the endpoint answers 404.
try:
    import kontrolrum_sso
except Exception:  # noqa: BLE001 - whatever is wrong with it must stay here
    kontrolrum_sso = None

HOME = os.path.expanduser("~")
KIOSK_DIR = os.path.join(HOME, "kiosk")
CONF_PATH = os.path.join(KIOSK_DIR, "kiosk.conf")
ICON_PATH = os.path.join(KIOSK_DIR, "icon.svg")
CHANGELOG_PATH = os.path.join(KIOSK_DIR, "CHANGELOG.md")
VERSION_PATH = os.path.join(KIOSK_DIR, "version")
UPDATE_CHANNEL_PATH = os.path.join(KIOSK_DIR, "update_channel")
UPDATE_STATUS_PATH = os.path.join(KIOSK_DIR, "update_status.json")
SMARTDASH_STATUS_PATH = os.path.join(KIOSK_DIR, "smartdash_status.json")
WARDEN_STATE_PATH = os.path.join(KIOSK_DIR, "warden_state.json")
SELF_TEST_PATH = os.path.join(KIOSK_DIR, "self_test.json")
DIAGNOSTICS_DIR = os.path.join(KIOSK_DIR, "diagnostics")
CAPABILITIES_PATH = os.path.join(KIOSK_DIR, "capabilities.json")
PROFILES_PATH = os.path.join(KIOSK_DIR, "profiles.json")
REPO_URL = os.environ.get("KIOSK_WARDEN_REPO", "https://github.com/MRDonnii/kiosk-warden.git")

FALLBACK_ICON_SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#2563eb"/>
      <stop offset="1" stop-color="#7c3aed"/>
    </linearGradient>
  </defs>
  <path d="M50 4 L90 18 V46 C90 74 72 90 50 97 C28 90 10 74 10 46 V18 Z" fill="url(#g)"/>
  <rect x="28" y="30" width="44" height="30" rx="4" fill="#0f172a"/>
  <rect x="31" y="33" width="38" height="21" rx="2" fill="#e2e8f0"/>
  <polyline points="35,46 42,46 46,38 51,52 55,42 58,46 65,46" fill="none" stroke="#22c55e" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
  <rect x="44" y="60" width="12" height="6" fill="#0f172a"/>
  <rect x="37" y="66" width="26" height="4" rx="2" fill="#0f172a"/>
</svg>
"""

BIND_HOST = os.environ.get("KIOSK_WEBUI_HOST", "0.0.0.0")
BIND_PORT = int(os.environ.get("KIOSK_WEBUI_PORT", "8080"))

os.environ.setdefault("DISPLAY", ":0")
os.environ.setdefault("XAUTHORITY", os.path.join(HOME, ".Xauthority"))

CONF_ORDER = [
    "KIOSK_NAME", "KIOSK_ID", "KIOSK_URL", "MQTT_HOST", "MQTT_PORT",
    "MQTT_USER", "MQTT_PASS", "BASE_TOPIC", "CODEX_REMOTE_TOPIC",
    "STATS_INTERVAL", "KIOSK_WEBUI_PORT", "KIOSK_VNC_PORT", "KIOSK_NOVNC_PORT",
    "KIOSK_SCREEN_BACKEND", "KIOSK_MIN_WIDTH", "KIOSK_MIN_HEIGHT", "KIOSK_TOUCH_WAKE", "KIOSK_TOUCH_RELEASE_DELAY",
    "KIOSK_AUTO_BRIGHTNESS", "KIOSK_BRIGHTNESS_MIN", "KIOSK_BRIGHTNESS_MAX", "UI_LANGUAGE", "WEBUI_AUTO_LOGOUT", "WEBUI_USERNAME", "WEBUI_PASSWORD_HASH",
    "HA_URL", "HA_TOKEN", "HA_POWER_ENTITY",
]

DEFAULTS = {
    "KIOSK_NAME": "Kiosk",
    "KIOSK_ID": "kiosk",
    "KIOSK_URL": "http://homeassistant.local:8123",
    "MQTT_HOST": "127.0.0.1",
    "MQTT_PORT": "1883",
    "MQTT_USER": "",
    "MQTT_PASS": "",
    "BASE_TOPIC": "home/kiosk/kiosk",
    "CODEX_REMOTE_TOPIC": "home/codex/kiosk/remote_control",
    "STATS_INTERVAL": "10",
    "KIOSK_WEBUI_PORT": "8080",
    "KIOSK_VNC_PORT": "5900",
    "KIOSK_NOVNC_PORT": "6080",
    "KIOSK_SCREEN_BACKEND": "auto",
    "KIOSK_MIN_WIDTH": "1024",
    "KIOSK_MIN_HEIGHT": "600",
    "KIOSK_TOUCH_WAKE": "true",
    "KIOSK_TOUCH_RELEASE_DELAY": "1.2",
    "KIOSK_AUTO_BRIGHTNESS": "false",
    "KIOSK_BRIGHTNESS_MIN": "15",
    "KIOSK_BRIGHTNESS_MAX": "100",
    "UI_LANGUAGE": "en",
    "WEBUI_AUTO_LOGOUT": "true",
    "WEBUI_USERNAME": "admin",
    "WEBUI_PASSWORD_HASH": "",
    "HA_URL": "",
    "HA_TOKEN": "",
    "HA_POWER_ENTITY": "",
}

# The templates use Danish as their canonical fallback because this project
# originated there. English is the product default; localisation happens once
# at the response boundary so dynamic messages and every page follow the same
# setting without duplicating templates or rebuilding the browser DOM.
ENGLISH_TEXT = {
    "Overblik": "Overview", "Lager": "Storage", "Glød": "Ember", "Hovedserver": "Main server",
    "– varm orange og serveroverblik": "– warm orange and server overview",
    "Opsætning": "Setup",
    "Velkommen til Kiosk Warden": "Welcome to Kiosk Warden",
    "Opret administrator-login for at beskytte Kiosk Warden, før du gør noget andet.": "Create an administrator login to protect Kiosk Warden before doing anything else.",
    "Log ind": "Sign in", "Log ud": "Sign out", "Brugernavn": "Username", "Fortsæt til Kiosk Warden": "Continue to Kiosk Warden",
    "Forkert brugernavn eller password.": "Incorrect username or password.", "For mange loginforsøg. Prøv igen om lidt.": "Too many sign-in attempts. Try again shortly.",
    "Opret administrator": "Create administrator", "Opret login": "Create login",
    "Sæt password": "Set password", "Gentag password": "Repeat password", "Gem password": "Save password",
    "🏠 Status": "🏠 Status", "🎛️ Kiosk": "🎛️ Kiosk", "🖱️ Fjernstyring": "🖱️ Remote Control",
    "📡 Forbindelser": "📡 Connections", "⬇️ Opdateringer": "⬇️ Updates", "⚙️ System": "⚙️ System",
    "Driftsstatus, ressourceforbrug og den aktive kiosks helbred.": "Operating status, resource usage, and health of the active kiosk.",
    "Styr skærm, profiler, hardware og kioskens driftsfunktioner.": "Control the display, profiles, hardware, and kiosk operations.",
    "Åbn en midlertidig fjernsession til kioskens aktuelle skærm.": "Open a temporary remote session to the kiosk's current screen.",
    "Opsæt MQTT og den valgfrie forbindelse til Home Assistant.": "Configure MQTT and the optional Home Assistant connection.",
    "Vælg releasekanal, installer opdateringer eller gendan en tidligere version.": "Choose a release channel, install updates, or restore an earlier version.",
    "Tilpas identitet, lokale porte, skærm, login og strømfunktioner.": "Configure identity, local ports, display, login, and power features.",
    "Aktiv kiosk": "Active kiosk", "Forbindelser": "Connections", "System": "System",
    "Aktiv visning": "Active view", "Ingen profil": "No profile",
    "Kiosktilstand og diagnostik": "Kiosk state and diagnostics", "Tilstandsmaskine": "State machine",
    "Seneste selvtest": "Latest self-test", "Wake-tid": "Wake time",
    "Selvtesten gennemfører en rigtig OFF→ON-cyklus og kontrollerer backend/DPMS, opløsning, Chrome-side, renderer/layout og serviceporte.": "The self-test performs a real OFF→ON cycle and checks the backend/DPMS, resolution, Chrome page, renderer/layout, and service ports.",
    "Kør OFF→ON-test": "Run OFF→ON test", "Trinvis recovery": "Step-by-step recovery", "Lav sikker diagnostik-ZIP": "Create safe diagnostics ZIP", "Download seneste ZIP": "Download latest ZIP",
    "Skærm og touch": "Display and touch", "Aktiv skærm": "Active display", "Opløsning": "Resolution", "Refresh rate": "Refresh rate",
    "Touchscreen": "Touchscreen", "Kalibrering": "Calibration", "Seneste input": "Latest input", "Ikke registreret": "Not detected",
    "Standard/ukendt": "Default/unknown", "Hardware capabilities": "Hardware capabilities", "Touch wake": "Touch wake",
    "Understøttet": "Supported", "Ikke tilgængelig": "Unavailable", "Lysstyrke": "Brightness", "Lyssensor": "Ambient light sensor",
    "Mikrofon": "Microphone", "Batteri": "Battery", "Kontroller hardware igen": "Check hardware again",
    "Touch er ikke registreret": "Touch is not detected", "Touch-enheden er frakoblet": "The touch device is disconnected",
    "evtest mangler": "evtest is missing", "Mangler adgang til touch-enheden": "No access to the touch device", "Klar": "Ready",
    "Kioskprofiler": "Kiosk profiles", "Hver profil har sin egen URL og zoom. Warden verifierer den valgte URL og bruger den lokale offline-side, hvis dashboardet ikke kan nås.": "Each profile has its own URL and zoom. Warden verifies the selected URL and uses the local offline page when the dashboard cannot be reached.",
    "Fjern profil": "Remove profile", "Opdatér profil": "Update profile", "Nyt profilnavn": "New profile name", "Tilføj profil": "Add profile",
    "VNC er slukket. Tryk på Start VNC for at forbinde.": "VNC is off. Press Start VNC to connect.",
    "VNC er aktiv og lukker automatisk, når siden lukkes.": "VNC is active and stops automatically when the page is closed.",
    "Kiosk-id bestemmer topic'et og bruges af MQTT discovery.": "The kiosk ID determines the topic and is used by MQTT discovery.",
    "Base topic (bruges af MQTT og Home Assistant)": "Base topic (used by MQTT and Home Assistant)",
    "Alle tre lokale serviceporte konfliktkontrolleres før de gemmes.": "All three local service ports are checked for conflicts before saving.",
    "Skærm-backend": "Display backend", "Sikker touch-to-wake": "Safe touch-to-wake",
    "Automatisk lysstyrke, når både skærm og lyssensor understøttes": "Automatic brightness when both display and ambient light sensor are supported",
    "Minimum lysstyrke (%)": "Minimum brightness (%)", "Maksimum lysstyrke (%)": "Maximum brightness (%)",
    "Automatisk logud efter 12 timer": "Automatic sign-out after 12 hours", "Til": "On", "Fra": "Off",
    "Skift administrator-login": "Change administrator login", "Gentag nyt password": "Repeat new password",
    "Opdateringer": "Updates", "Ny version klar": "New version available", "Opdateret": "Up to date",
    "Installeret": "Installed", "Seneste på": "Latest on", "Release-kanal og installation": "Release channel and installation",
    "Opdateringskanal": "Update channel", "Tjek for updates": "Check for updates", "Gem kanal": "Save channel",
    "Installer v": "Install v", "Forbereder…": "Preparing…", "Opdateringen er installeret.": "The update is installed.",
    "Vælg hvad der skal genstartes, eller fortsæt uden genstart.": "Choose what to restart, or continue without restarting.",
    "Genstart Kiosk Warden": "Restart Kiosk Warden", "Genstart maskinen": "Restart machine", "Senere": "Later",
    "Seneste release": "Latest release", "Se hele releasen på GitHub": "View the full release on GitHub",
    "Gendan tidligere version": "Restore previous version", "Lokal snapshot": "Local snapshot",
    "Ingen snapshots endnu": "No snapshots yet", "Gendan valgt version": "Restore selected version",
    "Komplet changelog": "Complete changelog", "Tjekker GitHub Releases…": "Checking GitHub Releases…",
    "Starter opdateringen…": "Starting update…", "Arbejder…": "Working…", "Fejl": "Error",
    "Genstarter om": "Restarting in", "sekunder…": "seconds…", "Kører fint": "Healthy", "Ukendt": "Unknown",
    "Ny version tilgængelig": "New version available", "åbn Opdateringer": "open Updates", "Kører": "Running", "Stoppet": "Stopped",
    "Temperatur": "Temperature", "CPU-frekvens": "CPU frequency", "NVMe temperatur": "NVMe temperature", "Netværk": "Network",
    "CPU, RAM og GPU": "CPU, RAM and GPU",
    "seneste 60 minutter": "last 60 minutes", "CPU- og NVMe-temperatur": "CPU and NVMe temperature", "Netværkstrafik": "Network traffic",
    "Styring": "Control", "Strømprofil": "Power profile", "Strømbesparelse": "Power Saver", "Balanceret": "Balanced", "Ydelse": "Performance",
    "Strømbesparelse bruger mindst strøm. Balanceret og Ydelse giver gradvist mere CPU-kraft.": "Power Saver uses the least energy. Balanced and Performance progressively allow more CPU performance.",
    "Aktiv profil": "Active profile", "Skift strømprofil": "Change power profile", "Kiosk og Warden": "Kiosk and Warden",
    "Genindlæs side": "Reload page", "Genstart Chrome": "Restart Chrome", "Backup config": "Back up config",
    "Maskine": "Machine", "Genstart maskine": "Restart machine", "Sluk maskine": "Shut down machine", "Kiosk Warden genstarter…": "Kiosk Warden is restarting…",
    "Indstillinger": "Settings", "Navn på kiosken": "Kiosk name", "bruges i MQTT-topics": "used in MQTT topics",
    "Web-UI port": "Web UI port", "Porten skal være mellem 1024 og 65535.": "The port must be between 1024 and 65535.",
    "Web-UI porten er allerede i brug.": "The Web UI port is already in use.",
    "Når porten ændres, genstarter kun Web-UI'en, og browseren viderestilles automatisk.": "When the port changes, only the Web UI restarts and the browser is redirected automatically.",
    "Web-UI porten er ændret": "The Web UI port has changed", "Forbinder til den nye adresse…": "Connecting to the new address…",
    "URL kiosken skal vise": "URL displayed by the kiosk", "MQTT brugernavn": "MQTT username",
    "MQTT password (tomt = behold nuværende)": "MQTT password (empty = keep current)", "Stats-interval (sekunder)": "Stats interval (seconds)",
    "Gem og genstart": "Save and restart", "Skift password": "Change password", "Nyt password": "New password",
    "Fjernstyring": "Remote Control", "Fuld skærm": "Full screen", "Genopfrisk forbindelse": "Refresh connection",
    "Automatisk profilskift": "Automatic profile switching", "Aktivér automatisk profilskift": "Enable automatic profile switching",
    "Automatiktype": "Automation mode", "Bestemte tidspunkter": "Specific times", "Skift hvert antal minutter (cycle mode)": "Switch every number of minutes (cycle mode)",
    "Tidsplan (én linje pr. skift: TT:MM=Profilnavn)": "Schedule (one switch per line: HH:MM=Profile name)",
    "Cycle følger profilernes rækkefølge. Tidsplanen gentages hver dag og bruger maskinens lokale tid.": "Cycle follows the profile order. The schedule repeats daily and uses the machine's local time.",
    "Gem automatisk profilskift": "Save automatic profile switching",
    "Profiler i cycle mode": "Profiles in cycle mode", "Vælg mindst to profiler, når cycle mode er aktiv.": "Select at least two profiles when cycle mode is enabled.",
    "Start VNC": "Start VNC", "VNC er startet. Prøv forbindelsen igen.": "VNC has started. Try the connection again.",
    "VNC bruger automatisk dit Kiosk Warden-login. Der skal ikke skrives et separat password.": "VNC uses your Kiosk Warden login automatically. No separate password is required.",
    "VNC-passworden styres automatisk af Kiosk Warden-login og skal ikke indtastes.": "The VNC password is managed automatically from your Kiosk Warden login and does not need to be entered.",
    "Brugerfladesprog": "Interface language", "Dansk": "Danish",
    "MQTT": "MQTT", "Broker": "Broker", "Broker host/IP": "Broker host/IP",
    "Broker port": "Broker port", "Brugernavn": "Username",
    "Password (tomt = behold nuværende; tømmes, hvis adressen ændres)": "Password (empty = keep current; cleared when the address changes)",
    "Gem og genstart MQTT": "Save and restart MQTT",
    "Base topic": "Base topic", "Kiosk-id": "Kiosk ID",
    "MQTT-indstillingerne er gemt og services er genstartet.": "MQTT settings saved and services restarted.",
    "MQTT host må ikke være tom.": "MQTT host cannot be empty.",
    "MQTT porten skal være mellem 1 og 65535.": "MQTT port must be between 1 and 65535.",
    "Stats-interval skal være mindst 1 sekund.": "Stats interval must be at least 1 second.",
    "Password skal være mindst 8 tegn og matche i begge felter.": "Password must be at least 8 characters and match in both fields.",
    "Password skiftet.": "Password changed.",
    "Tilpasset": "Custom", "Ikke installeret (xprintidle)": "Not installed (xprintidle)",
    "Ugyldig strømprofil.": "Invalid power profile.", "Kunne ikke skifte strømprofil": "Could not change power profile",
    "Strømprofil sat til": "Power profile changed to", "Ugyldig rollback-version.": "Invalid rollback version.",
    "Rollback fejlede.": "Rollback failed.", "Opdatering fejlede.": "Update failed.",
    "Allerede på nyeste version": "Already on the latest version", "Siden genstarter om et par sekunder…": "The page will restart in a few seconds…",
    "Smartdash-forbindelse": "Smartdash connection", "Automatisk registrering": "Automatic detection", "Forbundet": "Connected", "Ikke registreret": "Not detected",
    "Warden registrerer automatisk Smartdash på den aktive kiosk-URL. Ingen MQTT- eller IP-kobling skal opsættes.": "Warden automatically detects Smartdash at the active kiosk URL. No MQTT or IP link needs configuration.",
    'Pause og genoptagelse af <strong>animationer, livekameraer og rendering virker kun, når kiosken viser HA Smartdash</strong>. Skærmens almindelige tænd/sluk via DPMS virker fortsat med andre dashboards, men Warden kan ikke stoppe deres interne animationer eller mediearbejde. HA Smartdash registreres automatisk via Chromes lokale debug-port og kan også styres fra Home Assistant gennem MQTT-entityen Smartdash Rendering.':
        'Pausing and resuming <strong>animations, live cameras, and rendering only works when the kiosk displays HA Smartdash</strong>. Regular DPMS screen on/off still works with other dashboards, but Warden cannot stop their internal animations or media work. HA Smartdash is detected automatically through Chrome\'s local debug port and can also be controlled from Home Assistant through the Smartdash Rendering MQTT entity.',
    "Tilstand": "State", "Build": "Build", "Kontroller igen": "Check again",
    "Afhængighed mangler": "Dependency missing", "Kontakt fejlede": "Contact failed",
    "Python-modulet 'websocket' (python3-websocket) mangler. Kør installations- eller opdateringsscriptet igen.": "The 'websocket' Python module (python3-websocket) is missing. Run the install or update script again.",
    "Chromes debug-port (127.0.0.1:9222) svarer ikke. Chrome kører muligvis ikke, eller blev startet uden --remote-debugging-port.": "Chrome's debug port (127.0.0.1:9222) is not responding. Chrome may not be running, or was started without --remote-debugging-port.",
    "Chrome kører, men ingen synlig side blev fundet (flere faner/vinduer, eller siden er ikke indlæst endnu).": "Chrome is running, but no visible page was found (multiple tabs/windows, or the page hasn't loaded yet).",
    "Kiosk-id må kun indeholde a-z, 0-9 og _.": "Kiosk ID may only contain a-z, 0-9 and _.",
    "Base topic må kun indeholde a-z, 0-9, _ og - i hvert topic-led, adskilt af /": "Base topic may only use a-z, 0-9, _ and - in each topic segment, separated by /",
    "MQTT port skal være et tal.": "MQTT port must be a number.", "Stats-interval skal være et tal.": "Stats interval must be a number.",
    "Valgfrit. Lader Kiosk Warden vise et strøm/energi-tal fra Home Assistant på Oversigt-siden.": "Optional. Lets Kiosk Warden show a power/energy reading from Home Assistant on the Overview page.",
    "Home Assistant URL": "Home Assistant URL",
    "Opret et Long-Lived Access Token i Home Assistant →": "Create a Long-Lived Access Token in Home Assistant →",
    "Long-Lived Access Token (tomt ved gem = behold nuværende; tømmes, hvis adressen ændres)": "Long-Lived Access Token (empty when saving = keep current; cleared when the address changes)",
    "Strøm/energi-måler": "Power/energy sensor",
    "Ingen strøm- eller energi-målere fundet i Home Assistant.": "No power or energy sensors found in Home Assistant.",
    "Gem og test forbindelsen ovenfor for at vælge måleren.": "Save and test the connection above to choose the sensor.",
    "Gem og test forbindelse": "Save and test connection",
    "Effekt (Home Assistant)": "Power (Home Assistant)",
    # Status charts (1.26.0)
    "Helbred og belastning": "Health and load", "Fælles tidsakse · hold musen over for status og værdier": "Shared time axis · hover for status and values",
    "Genopretninger": "Recoveries", "Genopretning": "Recovery", "Genopretn.": "Recov.", "Chrome-genstarter": "Chrome restarts",
    "Skærm tændt": "Screen on", "Skærm slukket": "Screen off", "Højeste CPU": "Peak CPU", "OK / kører": "OK / running",
    "Fejl / stoppet": "Error / stopped", "Ingen data": "No data", "Tændt": "On", "Slukket": "Off",
    "Belastning: CPU, RAM og GPU i procent": "Load: CPU, RAM and GPU in percent", "Belastning": "Load",
    "Temperatur: CPU og NVMe i grader": "CPU and NVMe in degrees Celsius", "Skærm": "Screen", "Effekt i watt": "Power in watts",
    "Netværk i KiB/s": "Network in KiB/s", "KiB/s, ind og ud": "KiB/s, in and out", "CPU-frekvens i MHz": "CPU frequency in MHz",
    "Disk brugt i procent": "Disk used in percent", "% brugt": "% used", "Frekvens": "Frequency",
    "Flere målinger (netværk, CPU-frekvens, disk)": "More measurements (network, CPU frequency, disk)", "Vis som tabel": "Show as table",
    "Tidspunkt": "Time", "CPU-temp.": "CPU temp.", "NVMe-temp.": "NVMe temp.", "gennemsnit": "average", "min–maks pr.": "min–max per",
    "Ingen målinger i perioden endnu.": "No measurements in this period yet.",
    "Graferne kunne ikke vises lige nu.": "The charts could not be shown right now.",
    ". Brug piletasterne for værdier; tabelvisning under graferne.": ". Use the arrow keys for values; table view below the charts.",
    "Tidslinje for kiosk, Chrome og skærm med genopretninger. Brug piletasterne.": "Timeline of the kiosk, Chrome and the screen with recoveries. Use the arrow keys.",
    'aria-label="Periode"': 'aria-label="Period"', "skærm genopsat": "screen reset", "side genoptaget": "page resumed",
    "side genindlæst": "page reloaded", "Chrome genstartet": "Chrome restarted", "offline-side vist": "offline page shown",
    "login-skærm genstartet": "login screen restarted", "mislykkedes": "failed",
    "Effekt": "Power",
    "URL og token skal begge udfyldes.": "URL and token must both be filled in.",
    "Kunne ikke forbinde": "Could not connect",
    "Forbindelse OK.": "Connection OK.",
    "Home Assistant-forbindelse gemt.": "Home Assistant connection saved.",
    "Test MQTT-forbindelse": "Test MQTT connection", "Test Home Assistant-forbindelse": "Test Home Assistant connection",
    "MQTT-forbindelsen virker.": "The MQTT connection works.", "MQTT-forbindelsen fejlede": "The MQTT connection failed",
    "Home Assistant-forbindelsen virker.": "The Home Assistant connection works.",
    "Sikkerhedskontrollen afviste forespørgslen. Genindlæs siden og prøv igen.": "The security check rejected the request. Reload the page and try again.",
    "Forespørgslen er for stor.": "The request is too large.",
    # Fleetdeck redesign: menu, appearance and new labels. Short words carry their markup so
    # the plain substring replacement cannot hit longer Danish words.
    "Udseende": "Appearance", "</svg>Stil<": "</svg>Style<", ">Stil<": ">Style<", ">Tema<": ">Theme<",
    ">Lyst<": ">Light<", ">Mørkt<": ">Dark<", "Som systemet": "Follow system", ">I siden<": ">Side<", ">I toppen<": ">Top<",
    "– skarp og rolig": "– sharp and calm", "– farver og glas": "– colour and glass",
    "Gemmes i denne browser. Standard er forslag A.": "Saved in this browser. Proposal A is the default.",
    "A · Command, mørk, sidemenu": "A · Command, dark, side menu", "B · Aurora, lys, topmenu": "B · Aurora, light, top menu",
    ">Forslag A<": ">Proposal A<", ">Forslag B<": ">Proposal B<", ">Forslag<": ">Proposal<",
    "– blåt glas, grå skinne": "– blue glass, grey rail", "<span>Glas <span": "<span>Glass <span", ">Glas</button>": ">Glass</button>",
    ">Søg…<": ">Search…<", 'data-tip="Søg (Ctrl K)"': 'data-tip="Search (Ctrl K)"', "Hent nye data": "Fetch new data", "Opdatering klar": "Update ready",
    "Ugemte ændringer er bevaret": "Unsaved changes are kept", 'aria-label="Sider"': 'aria-label="Pages"',
    "Klap menuen sammen": "Collapse menu", "Fold menuen ud": "Expand menu", "1 ny opdatering": "1 new update",
    "Søg efter sider og indstillinger…": "Search pages and settings…", 'aria-label="Søg"': 'aria-label="Search"',
    ">Konto<": ">Account<", 'aria-label="Konto"': 'aria-label="Account"', ">Mere</button>": ">More</button>",
    'aria-label="Faner"': 'aria-label="Tabs"', "</span>Opdatér</a>": "</span>Update</a>", "</span>Fjern</a>": "</span>Remote</a>",
    "Åbn Opdateringer for at installere.": "Open Updates to install.", ">Åbn Opdateringer</a>": ">Open Updates</a>",
    "Du kører en nyere version end den seneste udgivelse på": "You are running a newer version than the latest release on",
    "Der er intet at installere.": "There is nothing to install.", "Nyere end seneste udgivelse": "Newer than latest release",
    "<b>Ny version tilgængelig (": "<b>New version available (", "<div>Du kører ": "<div>You are running ",
    ">Oppetid<": ">Uptime<", "fra Home Assistant": "from Home Assistant", "Chrome kører": "Chrome running", "Chrome stoppet": "Chrome stopped",
    "Skærm og hardware": "Display and hardware", "Strøm og Smartdash": "Power and Smartdash",
    "</svg>Drift</button>": "</svg>Operation</button>", "</svg>Profiler</button>": "</svg>Profiles</button>",
    ">Aktiv</button>": ">Active</button>", ">Skift</button>": ">Switch</button>", "Ingen profiler endnu.": "No profiles yet.",
    "Spørger om bekræftelse før genstart eller sluk.": "Asks for confirmation before restarting or shutting down.",
    "Lokal administration · login kan ændres senere": "Local administration · login can be changed later",
    "Lokal administration · sessionen udløber automatisk": "Local administration · the session expires automatically",
    "Ingen release-noter tilgængelige.": "No release notes available.",
    "Automatisk profilskift er gemt.": "Automatic profile switching has been saved.",
    "Automatisk profilskift kunne ikke gemmes. Kontroller profilnavnene.": "Automatic profile switching could not be saved. Check the profile names.",
    "Brugernavn skal være 3–40 tegn og kun bruge bogstaver, tal, punktum, bindestreg eller underscore.": "The username must be 3–40 characters and only use letters, digits, full stops, hyphens or underscores.",
    "Den sidste profil eller den valgte profil kunne ikke fjernes.": "The last profile or the active profile cannot be removed.",
    "Det nuværende password er forkert.": "The current password is incorrect.", "Nuværende password": "Current password",
    "Diagnostikpakken er klar til download.": "The diagnostics package is ready to download.",
    "Diagnostikpakken kunne ikke oprettes.": "The diagnostics package could not be created.", "Gemt.": "Saved.", ">Gem</button>": ">Save</button>",
    "Gendannet til ": "Restored to ", ". Siden genstarter…": ". The page is restarting…",
    "Hardware-capabilities er opdateret.": "Hardware capabilities have been updated.", "Hardware-proben fejlede.": "The hardware probe failed.",
    "Home Assistant URL skal starte med http:// eller https://.": "The Home Assistant URL must start with http:// or https://.",
    "Kanalen blev gemt, men update-tjek fejlede: ": "The channel was saved, but the update check failed: ",
    "Kioskprofil gemt.": "Kiosk profile saved.", "Kontrolrums adresse er gemt.": "Kontrolrum's address has been saved.",
    "Kunne ikke læse: ": "Could not read: ", "Kunne ikke starte opdatering: ": "Could not start the update: ",
    "Kunne ikke tjekke for opdateringer: ": "Could not check for updates: ", "Uventet svar fra opdatering: ": "Unexpected reply from the update: ",
    "Login fra Kontrolrum er ikke tilgængeligt.": "Sign-in from Kontrolrum is not available.", "Login fra Kontrolrum er slået fra.": "Sign-in from Kontrolrum is turned off.",
    "OFF→ON-test bestået.": "OFF→ON test passed.", "OFF→ON-test fejlede. Se testresultatet og diagnostikpakken.": "OFF→ON test failed. See the test result and the diagnostics package.",
    "Opdateringskanal sat til ": "Update channel set to ", "Profilen kunne ikke aktiveres.": "The profile could not be activated.",
    "Profilen kunne ikke gemmes.": "The profile could not be saved.", "Profilen ": "The profile ", " er fjernet.": " has been removed.",
    "Skiftet til profilen ": "Switched to the profile ", "Recovery kunne ikke godkende kiosken.": "Recovery could not approve the kiosk.",
    "Tidsplanen skal bruge formatet TT:MM=Profilnavn.": "The schedule must use the format HH:MM=Profile name.",
    "Ugyldig profil, URL eller zoom.": "Invalid profile, URL or zoom.", "Ugyldig skærm-backend.": "Invalid screen backend.",
    "Web-UI, VNC og noVNC skal bruge hver sin port.": "Web UI, VNC and noVNC must each use their own port.",
    "Lysstyrkegrænser skal være 1–100, og minimum må ikke være større end maksimum.": "Brightness limits must be 1–100, and the minimum may not be greater than the maximum.",
    "Login fra Kontrolrum": "Sign-in from Kontrolrum", "Slået til. Nøgle ": "On. Key ", "Ikke brugt endnu.": "Not used yet.",
    "Kontrolrum logger ind med en nøgle i stedet for et password. Det virker kun fra Kontrolrums egen adresse.": "Kontrolrum signs in with a key instead of a password. It only works from Kontrolrum's own address.",
    "Indstillingerne kan ikke læses. Lav en ny SSO-nøgle.": "The settings cannot be read. Create a new SSO key.",
    "Slået fra. Lav en SSO-nøgle, og sæt den ind i Kontrolrum.": "Off. Create an SSO key and paste it into Kontrolrum.",
    "Skriv Kontrolrums IP-adresse herunder. Indtil da afvises alle login fra Kontrolrum.": "Enter Kontrolrum's IP address below. Until then, all sign-ins from Kontrolrum are refused.",
    "Slå login fra Kontrolrum fra? Nøglen slettes.": "Turn off sign-in from Kontrolrum? The key will be deleted.", ">Slå fra</button>": ">Turn off</button>",
    "Ny nøgle": "New key", "Lav SSO-nøgle": "Create SSO key", "Lav en ny nøgle? Den gamle holder op med at virke med det samme.": "Create a new key? The old one stops working immediately.",
    "Kontrolrums IP-adresse": "Kontrolrum's IP address", ">Gem adresse</button>": ">Save address</button>", "fx 192.168.1.28": "e.g. 192.168.1.28",
    " må logges ind fra Kontrolrum": " may sign in from Kontrolrum", "SSO-nøgle": "SSO key", ">Færdig</a>": ">Done</a>",
    "Sæt nøglen ind under Automatisk login på Kiosk Warden-tjenesten i Kontrolrum.": "Paste the key under Automatic sign-in on the Kiosk Warden service in Kontrolrum.",
    "Kopiér nøglen nu. Den vises kun denne ene gang.": "Copy the key now. It is only shown this once.",
}
ENGLISH_TEXT.update(machine.ENGLISH_TEXT)
for _source, _english in {**stream.EN, **api_areas.EN}.items():
    ENGLISH_TEXT.setdefault(_source, _english)

KONTROLRUM_SSO_PATH = os.path.join(KIOSK_DIR, "kontrolrum-sso.json")
SESSION_COOKIE = "warden_session"
SESSION_TTL = 12 * 60 * 60
REMEMBER_TTL = 30 * 24 * 60 * 60
MAX_POST_BYTES = 1024 * 1024
_session_lock = threading.Lock()
_login_failures = {}


# Form values, links and textarea contents carry the user's own data (profile
# names, URLs, the kiosk name) and are never translated.
# Attribute values, typed text, and what a page itself marks as Danish (the offline page shows both languages).
_KEEP_UNTRANSLATED = re.compile(r'<(?!html\b)(?P<tag>\w+)\b[^>]*\blang="da"[^>]*>.*?</(?P=tag)>|'
                                r'\b(?:value|href)="[^"]*"|(?<=>)[^<]*(?=</textarea>)', re.S)
_english_rules = {"size": -1, "rules": []}


def _english_word(source, target):
    """Replace source only as a whole word, so "Til" does not turn "Tilbud" into "Onbud"."""
    head, tail = source[0].isalpha(), source[-1].isalpha()
    if not head and not tail:
        return None

    def swap(match):
        text, (start, end) = match.string, match.span()
        if (head and start and text[start - 1].isalpha()) or (tail and end < len(text) and text[end].isalpha()):
            return match.group(0)
        return target

    return re.compile(re.escape(source)), swap


def _english_patterns():
    if _english_rules["size"] != len(ENGLISH_TEXT):
        rules = [(source, ENGLISH_TEXT[source], _english_word(source, ENGLISH_TEXT[source]))
                 for source in sorted(ENGLISH_TEXT, key=len, reverse=True)]
        _english_rules.update(size=len(ENGLISH_TEXT), rules=rules)
    return _english_rules["rules"]


def localize_html(body, language):
    if language == "da":
        return body.replace('<html lang="en">', '<html lang="da">')
    kept = []

    def keep(match):
        kept.append(match.group(0))
        return f"\0{chr(0xF0000 + len(kept) - 1)}\0"

    body = _KEEP_UNTRANSLATED.sub(keep, body)
    for source, target, word in _english_patterns():
        if source in body:
            body = body.replace(source, target) if word is None else word[0].sub(word[1], body)
    return re.sub("\0([\U000F0000-\U000FFFFD])\0", lambda match: kept[ord(match.group(1)) - 0xF0000], body)


def csrf_token(session_token, conf):
    return hmac.new(_session_key(conf), ("csrf:" + session_token).encode(), hashlib.sha256).hexdigest()


def inject_csrf(body, token):
    hidden = f'<input type="hidden" name="csrf_token" value="{esc(token)}">'
    body = re.sub(r'(<form\b[^>]*\bmethod="post"[^>]*>)', lambda match: match.group(1) + hidden, body, flags=re.I)
    return body.replace("</head>", f'<meta name="warden-csrf" content="{esc(token)}">\n</head>', 1)


def read_conf():
    conf = dict(DEFAULTS)
    if os.path.exists(CONF_PATH):
        with open(CONF_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, val = line.partition("=")
                key = key.strip()
                val = val.strip()
                if len(val) >= 2 and val[0] == '"' and val[-1] == '"':
                    val = re.sub(r'\\([\\$`"])', r"\1", val[1:-1])
                elif len(val) >= 2 and val[0] == val[-1] == "'" and "'" not in val[1:-1]:
                    val = val[1:-1]
                conf[key] = val
    return conf


# Same URL rule as scripts/profile-manager.py: kiosk.conf is sourced by bash and read by sed.
PROFILE_URL_RE = r"https?://[^\s\"'\\$`]+"
# Keys that scripts/ also read with sed or plain Python, which do not undo the escaping below.
RAW_CONF_KEYS = ("KIOSK_URL", "WEBUI_USERNAME", "WEBUI_PASSWORD_HASH")


def _conf_value(value):
    # The bash scripts source this file: escape what is special inside "..." and drop line breaks.
    value = re.sub(r"[\r\n\0]", "", str(value))
    return '"' + re.sub(r'([\\$`"])', r"\\\1", value) + '"'


def write_conf(conf):
    os.makedirs(KIOSK_DIR, exist_ok=True)
    keys = CONF_ORDER + [key for key in conf if key not in CONF_ORDER and re.fullmatch(r"[A-Z_][A-Z0-9_]*", key)]
    for key in RAW_CONF_KEYS:
        if re.search(r'[\\$`"]', str(conf.get(key, ""))):
            raise ValueError(f'{key} må ikke indeholde " $ ` eller \\.')
    lines = [f"{key}={_conf_value(conf.get(key, ''))}" for key in keys]
    fd, tmp = tempfile.mkstemp(dir=KIOSK_DIR, prefix=".kiosk.conf.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, CONF_PATH)
    except BaseException:
        os.unlink(tmp)
        raise


def hash_password(password):
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000)
    return f"{salt}:{dk.hex()}"


def verify_password(password, stored):
    if not stored or ":" not in stored:
        return False
    salt, hashed = stored.split(":", 1)
    try:
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000)
    except ValueError:
        return False
    return hmac.compare_digest(dk.hex(), hashed)


def _session_key(conf):
    material = "kiosk-warden-session-v1:" + conf.get("WEBUI_PASSWORD_HASH", "")
    return hashlib.sha256(material.encode()).digest()


def create_session(conf, duration=SESSION_TTL):
    expires = int(time.time()) + max(1, int(duration))
    payload = f"{expires}:{secrets.token_urlsafe(24)}".encode()
    encoded = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    signature = hmac.new(_session_key(conf), encoded.encode(), hashlib.sha256).digest()
    signed = base64.urlsafe_b64encode(signature).decode().rstrip("=")
    return f"{encoded}.{signed}"


def _create_kontrolrum_sso():
    if kontrolrum_sso is None:
        return None
    try:
        return kontrolrum_sso.KontrolrumSso(KONTROLRUM_SSO_PATH, "kioskwarden")
    except Exception:  # noqa: BLE001 - never stop the web UI for this
        return None


SSO = _create_kontrolrum_sso()


def _kontrolrum_session_key(conf):
    # A key of its own: a version without this code cannot accept these sessions
    # as ordinary ones, which would drop the binding to Kontrolrum's address.
    material = "kiosk-warden-kontrolrum-session-v1:" + conf.get("WEBUI_PASSWORD_HASH", "")
    return hashlib.sha256(material.encode()).digest()


def _kontrolrum_signature(conf, encoded):
    digest = hmac.new(_kontrolrum_session_key(conf), encoded.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def create_kontrolrum_session(conf, binding, user, duration=SESSION_TTL):
    expires = int(time.time()) + max(1, int(duration))
    claims = json.dumps({"p": binding["p"], "k": binding["k"], "u": user}, separators=(",", ":"))
    payload = f"{expires}:{secrets.token_urlsafe(24)}:{claims}".encode()
    encoded = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    return f"{encoded}.{_kontrolrum_signature(conf, encoded)}"


def valid_kontrolrum_session(token, conf, peer):
    """A session from Kontrolrum: signed, unexpired, and used from Kontrolrum's
    own address with the current key by a user who is still ticked."""
    if SSO is None or not peer:
        return False
    try:
        encoded, supplied = token.split(".", 1)
        if not hmac.compare_digest(supplied.encode(), _kontrolrum_signature(conf, encoded).encode()):
            return False
        padded = encoded + "=" * (-len(encoded) % 4)
        expires, _, claims = base64.urlsafe_b64decode(padded).decode().split(":", 2)
        claims = json.loads(claims)
        if int(expires) <= int(time.time()) or claims.get("u") != (conf.get("WEBUI_USERNAME") or "admin"):
            return False
        return SSO.session_problem({"p": claims.get("p"), "k": claims.get("k")}, peer, claims.get("u")) == ""
    except Exception:  # noqa: BLE001 - a fault here refuses the session, nothing more
        return False


def valid_session(token, conf, peer=None):
    if not token or "." not in token or not conf.get("WEBUI_PASSWORD_HASH"):
        return False
    encoded, supplied_signature = token.split(".", 1)
    expected = base64.urlsafe_b64encode(
        hmac.new(_session_key(conf), encoded.encode(), hashlib.sha256).digest()
    ).decode().rstrip("=")
    if not hmac.compare_digest(supplied_signature.encode(), expected.encode()):
        return valid_kontrolrum_session(token, conf, peer)
    try:
        padded = encoded + "=" * (-len(encoded) % 4)
        expires = int(base64.urlsafe_b64decode(padded).decode().split(":", 1)[0])
    except (ValueError, UnicodeDecodeError, binascii.Error):
        return False
    return expires > int(time.time())


def safe_next(path):
    """A local path to go to after login; anything a browser could read as another host becomes "/"."""
    if not path.startswith("/") or path.startswith("//") or "\\" in path:
        return "/"
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in path):
        return "/"
    return path


def login_blocked(client_ip):
    # The attempt is counted here, under the lock, so parallel tries cannot all pass the check.
    now = time.time()
    with _session_lock:
        attempts = [stamp for stamp in _login_failures.get(client_ip, []) if now - stamp < 300]
        if len(attempts) >= 5:
            _login_failures[client_ip] = attempts
            blocked = True
        else:
            blocked = False
            _login_failures[client_ip] = attempts + [now]
    if blocked:  # written down for the list of events, outside the lock
        timeline.note_blocked(client_ip, KIOSK_DIR)
    return blocked


def clear_login_failures(client_ip):
    with _session_lock:
        _login_failures.pop(client_ip, None)


def vnc_password_from_conf(conf):
    stored = conf.get("WEBUI_PASSWORD_HASH", "")
    if not stored:
        return ""
    password = stored.split(":", 1)[1] if ":" in stored else stored
    return password[:8]


VNC_PAGE_IDLE_STOP = 5.0
_vnc_last_seen = 0.0
_vnc_watchdog_lock = threading.Lock()


def vnc_is_active():
    try:
        result = subprocess.run(
            ["systemctl", "--user", "is-active", "--quiet",
             "kiosk-vnc.service", "kiosk-novnc.service"],
            capture_output=True, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def vnc_is_ready():
    conf = read_conf()
    for key in ("KIOSK_VNC_PORT", "KIOSK_NOVNC_PORT"):
        try:
            with socket.create_connection(("127.0.0.1", int(conf.get(key, ""))), timeout=0.2):
                pass
        except (OSError, ValueError):
            return False
    return True


def mark_vnc_activity():
    global _vnc_last_seen
    with _vnc_watchdog_lock:
        _vnc_last_seen = time.monotonic()


def stop_vnc_services():
    global _vnc_last_seen
    run("systemctl", "--user", "stop", "kiosk-novnc.service", "kiosk-vnc.service")
    run("systemctl", "--user", "reset-failed", "kiosk-novnc.service", "kiosk-vnc.service")
    with _vnc_watchdog_lock:
        _vnc_last_seen = 0.0


def vnc_page_watchdog():
    while True:
        time.sleep(1)
        if not vnc_is_active():
            continue
        with _vnc_watchdog_lock:
            last_seen = _vnc_last_seen
        if not last_seen or time.monotonic() - last_seen > VNC_PAGE_IDLE_STOP:
            stop_vnc_services()


threading.Thread(target=vnc_page_watchdog, name="vnc-page-watchdog", daemon=True).start()


def run(*args, timeout=15):
    try:
        subprocess.run(list(args), timeout=timeout, check=False,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def run_bg(*args):
    try:
        subprocess.Popen(list(args), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def test_mqtt_connection(conf):
    command = [
        "mosquitto_pub", "-h", conf.get("MQTT_HOST", ""),
        "-p", str(conf.get("MQTT_PORT", "1883")),
        "-t", f'{conf.get("BASE_TOPIC", "home/kiosk/kiosk")}/diagnostics/connection_test',
        "-m", json.dumps({"source": "kiosk-warden", "timestamp": int(time.time())}),
    ]
    if conf.get("MQTT_USER"):
        command.extend(["-u", conf["MQTT_USER"]])
    if conf.get("MQTT_PASS"):
        command.extend(["-P", conf["MQTT_PASS"]])
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    return result.returncode == 0, (result.stderr or result.stdout).strip()


def current_version():
    return read_file(VERSION_PATH, "ukendt")


def version_newer(candidate, installed):
    pattern = r"^\d+\.\d+\.\d+$"
    if not re.match(pattern, candidate or "") or not re.match(pattern, installed or ""):
        return False
    return tuple(map(int, candidate.split("."))) > tuple(map(int, installed.split(".")))


POWER_PROFILES = {
    "power-saver": "Strømbesparelse",
    "balanced": "Balanceret",
    "performance": "Ydelse",
}


def current_power_profile():
    try:
        result = subprocess.run(["powerprofilesctl", "get"], capture_output=True, text=True, timeout=5)
        profile = result.stdout.strip()
        return profile if result.returncode == 0 and profile in POWER_PROFILES else "ukendt"
    except (OSError, subprocess.SubprocessError):
        return "ukendt"


def set_power_profile(profile):
    if profile not in POWER_PROFILES:
        return False, "Ugyldig strømprofil."
    try:
        result = subprocess.run(["powerprofilesctl", "set", profile], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"Kunne ikke skifte strømprofil: {exc}"
    if result.returncode != 0:
        return False, (result.stderr or "Kunne ikke skifte strømprofil.").strip()
    return True, f"Strømprofil sat til {POWER_PROFILES[profile]}."


UPDATE_CHECK_INTERVAL = 1800  # 30 minutter
_update_cache = {"latest": None, "checked_at": 0.0, "error": None}
_update_lock = threading.Lock()
_telemetry = collections.deque(maxlen=2160)  # six hours at ten-second intervals
_telemetry_lock = threading.Lock()
_cpu_previous = None
_net_previous = None


def _do_update_check():
    try:
        latest = check_latest_version()
        with _update_lock:
            _update_cache["latest"] = latest
            _update_cache["error"] = None
    except Exception as exc:
        with _update_lock:
            _update_cache["error"] = str(exc)
    with _update_lock:
        _update_cache["checked_at"] = time.time()


def trigger_update_check():
    threading.Thread(target=_do_update_check, daemon=True).start()


def background_update_checker():
    while True:
        _do_update_check()
        time.sleep(UPDATE_CHECK_INTERVAL)


def get_cached_latest_version():
    with _update_lock:
        return _update_cache.get("latest")


def check_latest_version():
    channel = read_file(UPDATE_CHANNEL_PATH, "stable")
    result = subprocess.run([os.path.join(KIOSK_DIR, "self-update.sh"), "check", channel],
                             capture_output=True, text=True, timeout=25)
    if result.returncode != 0 or not result.stdout.strip():
        raise RuntimeError(result.stderr.strip() or "kunne ikke kontakte GitHub")
    return json.loads(result.stdout)


def run_self_update(channel=None):
    # Runs the shared self-update.sh (also used by the MQTT "install" button)
    # in its own transient systemd scope via systemd-run, so restarting
    # kiosk-webui.service (or any other unit it restarts) at the end can't
    # kill the update process out from under itself.
    script = os.path.join(KIOSK_DIR, "self-update.sh")
    try:
        result = subprocess.run(
            ["systemd-run", "--user", "--wait", "--pipe", "--collect",
             "--unit", f"kiosk-self-update-{int(time.time())}", script, "install", channel or read_file(UPDATE_CHANNEL_PATH, "stable")],
            capture_output=True, text=True, timeout=90,
        )
    except Exception as exc:
        return False, f"Kunne ikke starte opdatering: {exc}"

    output = (result.stdout or "").strip()
    if output.startswith("UPTODATE"):
        return False, f"Allerede på nyeste version ({output.split()[1]})."
    if output.startswith("UPDATED"):
        return True, f"Opdateret til {output.split()[1]}. Siden genstarter om et par sekunder…"
    if output.startswith("ERROR"):
        return False, output[len("ERROR "):] or "Opdatering fejlede."
    return False, f"Uventet svar fra opdatering: {output or result.stderr.strip()}"


def start_self_update(channel):
    script = os.path.join(KIOSK_DIR, "self-update.sh")
    unit = f"kiosk-self-update-{int(time.time())}"
    result = subprocess.run(
        ["systemd-run", "--user", "--collect", "--unit", unit,
         script, "install", channel], capture_output=True, text=True, timeout=15
    )
    if result.returncode != 0:
        return False, result.stderr.strip() or "Kunne ikke starte opdateringen."
    return True, unit


def update_status():
    try:
        with open(UPDATE_STATUS_PATH, encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            return {}
        if data.get("result") == "complete":
            match = re.search(r"Kiosk Warden (\d+\.\d+\.\d+)", str(data.get("message", "")))
            if match and match.group(1) != current_version():
                return {"stage": "idle", "percent": 0, "message": "Klar til at tjekke efter opdateringer.", "result": "idle", "restart_required": False}
        return data
    except (OSError, ValueError):
        return {"stage": "idle", "percent": 0, "message": "Klar til at tjekke efter opdateringer.", "result": "idle", "restart_required": False}


def chrome_focus_and_key(key):
    try:
        out = subprocess.run(["wmctrl", "-lx"], capture_output=True, text=True, timeout=5).stdout
        win_id = None
        for line in out.splitlines():
            if "google-chrome" in line.lower() or "chromium" in line.lower():
                win_id = line.split()[0]
                break
        if win_id:
            subprocess.run(["wmctrl", "-ia", win_id], timeout=5)
        subprocess.run(["xdotool", "key", key], timeout=5)
    except Exception:
        pass


def read_file(path, default=""):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return default


def read_dmi(name, default="Ukendt"):
    try:
        with open(f"/sys/devices/virtual/dmi/id/{name}", encoding="utf-8") as f:
            val = f.read().strip()
            return val or default
    except OSError:
        return default


def read_uptime_human():
    try:
        with open("/proc/uptime", encoding="utf-8") as f:
            seconds = float(f.read().split()[0])
    except (OSError, ValueError, IndexError):
        return "?"
    days, rem = divmod(int(seconds), 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if days or hours:
        parts.append(f"{hours}t")
    parts.append(f"{minutes}m")
    return " ".join(parts)


def read_loadavg():
    try:
        one, five, fifteen = os.getloadavg()
        return f"{one:.2f} / {five:.2f} / {fifteen:.2f}"
    except OSError:
        return "?"


def read_ram_percent():
    try:
        info = {}
        with open("/proc/meminfo", encoding="utf-8") as f:
            for line in f:
                key, _, rest = line.partition(":")
                parts = rest.strip().split()
                if parts:
                    info[key] = int(parts[0])
        total = info.get("MemTotal", 0)
        avail = info.get("MemAvailable", total)
        if total <= 0:
            return None
        return round(100 * (total - avail) / total, 1)
    except (OSError, ValueError):
        return None


def read_disk_percent():
    try:
        usage = shutil.disk_usage("/")
        if usage.total <= 0:
            return None
        return round(100 * usage.used / usage.total, 1)
    except OSError:
        return None


def read_cpu_temp():
    try:
        out = subprocess.run(["sensors"], capture_output=True, text=True, timeout=3).stdout
    except Exception:
        return None
    for line in out.splitlines():
        if "Package id 0" in line or "Tctl" in line or re.match(r"^CPU", line):
            parts = line.split()
            if len(parts) >= 4:
                val = parts[3].lstrip("+").rstrip("°C").rstrip("C")
                try:
                    return round(float(val), 1)
                except ValueError:
                    continue
    return None


def read_nvme_temp():
    try:
        out = subprocess.run(["sensors"], capture_output=True, text=True, timeout=3).stdout
        block = out.split("nvme-pci-", 1)[1]
        match = re.search(r"Composite:\s+\+?([0-9.]+)°C", block)
        return round(float(match.group(1)), 1) if match else None
    except (Exception, IndexError):
        return None


def read_cpu_frequency():
    values = []
    for path in __import__("glob").glob("/sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq"):
        try:
            values.append(int(read_file(path)))
        except ValueError:
            pass
    return round(sum(values) / len(values) / 1000) if values else None


def read_cpu_usage():
    global _cpu_previous
    try:
        fields = read_file("/proc/stat").splitlines()[0].split()[1:]
        values = [int(value) for value in fields]
        total, idle = sum(values), values[3] + values[4]
    except (ValueError, IndexError):
        return None
    previous, _cpu_previous = _cpu_previous, (total, idle)
    if not previous or total == previous[0]:
        return 0.0
    return round(100 * (1 - (idle - previous[1]) / (total - previous[0])), 1)


def read_network_rate():
    global _net_previous
    total = 0
    try:
        for line in read_file("/proc/net/dev").splitlines()[2:]:
            name, data = line.split(":", 1)
            if name.strip() != "lo":
                fields = data.split(); total += int(fields[0]) + int(fields[8])
    except (ValueError, IndexError):
        return None
    now = time.time(); previous, _net_previous = _net_previous, (now, total)
    if not previous or now <= previous[0]:
        return 0.0
    return round((total - previous[1]) / (now - previous[0]) / 1024, 1)


def read_gpu_usage():
    try:
        result = subprocess.run(["turbostat", "--no-msr", "--no-perf", "--quiet", "--Summary",
                                 "--interval", "0.1", "--num_iterations", "1"],
                                capture_output=True, text=True, timeout=2)
        lines = [line.split() for line in result.stdout.splitlines() if line.strip()]
        if len(lines) >= 2 and "GFX%rc6" in lines[0]:
            rc6 = float(lines[1][lines[0].index("GFX%rc6")])
            return round(max(0.0, min(100.0, 100.0 - rc6)), 1)
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        pass
    return None


def read_ha_power():
    """Current reading of the configured HA power/energy entity, or None.

    None (not an error) whenever HA_TOKEN/HA_POWER_ENTITY are unset, so this
    stays a no-op network call for installs that never set up the optional
    Home Assistant connection.
    """
    conf = read_conf()
    ha_url = conf.get("HA_URL", "")
    token = conf.get("HA_TOKEN", "")
    entity_id = conf.get("HA_POWER_ENTITY", "")
    if not ha_url or not token or not entity_id:
        return None
    state = ha_client.get_state(ha_url, token, entity_id)
    if not state:
        return None
    try:
        return round(float(state.get("state")), 1)
    except (TypeError, ValueError):
        return None


_history = {"store": None, "events": None, "dir": None}
_history_lock = threading.Lock()
_last_states = {}
_chart_cache = {}
_chart_cache_lock = threading.Lock()
CHART_CACHE_SECONDS = {"1t": 8, "6t": 25, "24t": 55, "7d": 240}


def history_stores():
    """The minute history (~/kiosk/telemetry) and the event log (~/kiosk/events.jsonl), loaded on first use."""
    with _history_lock:
        if _history["dir"] != KIOSK_DIR:
            store = history.MinuteStore(os.path.join(KIOSK_DIR, "telemetry"))
            store.load()
            _history.update(store=store, events=history.EventLog(os.path.join(KIOSK_DIR, "events.jsonl")), dir=KIOSK_DIR)
        return _history["store"], _history["events"]


def observe_states(events):
    """Log a change of the kiosk's health, Chrome or the screen (checked with every sample)."""
    if not _last_states:
        _last_states.update(events.last_values())
    health = read_file(os.path.join(KIOSK_DIR, "health_state"), "").upper()
    screen = read_file(os.path.join(KIOSK_DIR, "screen_state"), "").upper()
    current = {"health": health if health in ("ON", "OFF") else None,
               "screen": screen if screen in ("ON", "OFF") else None,
               "chrome": "up" if chrome_is_running() else "down"}
    for kind, value in current.items():
        if value and _last_states.get(kind) != value:
            if events.append(kind, value=value, source="webui"):
                _last_states[kind] = value


def collect_telemetry():
    sample_count = 0
    last_gpu = None
    store, events = history_stores()
    while True:
        try:
            gpu = read_gpu_usage() if sample_count % 3 == 0 else last_gpu
            if gpu is not None:
                last_gpu = gpu
            sample = {"time": int(time.time()), "cpu": read_cpu_usage(), "ram": read_ram_percent(),
                      "gpu": last_gpu, "cpu_temp": read_cpu_temp(), "nvme_temp": read_nvme_temp(),
                      "cpu_mhz": read_cpu_frequency(), "network_kbps": read_network_rate(),
                      "ha_power": read_ha_power(), "disk": read_disk_percent()}
        except Exception as exc:  # one failing reading must never stop the telemetry
            print(f"telemetry sample: {exc}", file=sys.stderr)
            sample_count += 1
            time.sleep(10)
            continue
        with _telemetry_lock:
            _telemetry.append(sample)
        try:
            store.add_sample(sample)
            observe_states(events)
            timeline.tick(folder=KIOSK_DIR)  # does nothing unless the user turned the watch on
            if sample_count % 360 == 0:  # hourly
                events.trim()
        except Exception as exc:  # the history must never stop the live telemetry
            print(f"telemetry history: {exc}", file=sys.stderr)
        sample_count += 1
        time.sleep(10)


def telemetry_data():
    with _telemetry_lock:
        return list(_telemetry)


def chart_records(range_key, now):
    """Samples for one period: minute history (stamped mid-minute), and for 1 t the 10-second samples."""
    store, _ = history_stores()
    span = charts.RANGE[range_key][2]
    t0 = now - span
    raw = [r for r in telemetry_data() if isinstance(r.get("time"), (int, float)) and r["time"] >= t0] if range_key == "1t" else []
    first_raw = raw[0]["time"] if raw else None
    out = [(t + 30, vals) for t, vals in store.records(t0 - 60) if first_raw is None or t + 60 <= first_raw]
    for r in raw:
        out.append((r["time"], {k: (v, v, v) for k in history.KEYS
                                if isinstance(v := r.get(k), (int, float)) and not isinstance(v, bool)}))
    return out


def chart_pane(range_key, conf):
    """The chart panel's content for a period, cached briefly so page loads and refreshes cost next to nothing."""
    range_key = range_key if range_key in charts.RANGE else charts.DEFAULT_RANGE
    ha_power = bool(conf.get("HA_TOKEN") and conf.get("HA_POWER_ENTITY"))
    language = conf.get("UI_LANGUAGE", "en")
    key = (range_key, ha_power, language, KIOSK_DIR)
    now = time.time()
    with _chart_cache_lock:
        hit = _chart_cache.get(key)
        if hit and hit[0] > now:
            return hit[1]
    _, events = history_stores()
    pane = charts.render_pane(range_key, chart_records(range_key, int(now)), events.read(), ha_power, now, language)
    with _chart_cache_lock:
        _chart_cache[key] = (now + CHART_CACHE_SECONDS[range_key], pane)
    return pane


def read_ip():
    try:
        out = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=3).stdout
        parts = out.split()
        return parts[0] if parts else "?"
    except Exception:
        return "?"


def chrome_is_running():
    profile_dir = os.path.join(HOME, ".config", "chrome-kiosk")
    try:
        result = subprocess.run(["pgrep", "-f", profile_dir], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, timeout=3)
        return result.returncode == 0
    except Exception:
        return False


def get_stats():
    return {
        "hostname": os.uname().nodename,
        "ip": read_ip(),
        "uptime": read_uptime_human(),
        "loadavg": read_loadavg(),
        "ram_percent": read_ram_percent(),
        "disk_percent": read_disk_percent(),
        "cpu_temp": read_cpu_temp(),
        "chrome_running": chrome_is_running(),
        "model": read_dmi("product_name"),
    }


def webui_port_available(port):
    """Return whether a new WebUI listener can bind on all interfaces."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind((BIND_HOST, port))
        return True
    except OSError:
        return False
    finally:
        probe.close()


def validate_settings(fields):
    kiosk_id = fields.get("KIOSK_ID", [""])[0].strip()
    base_topic = fields.get("BASE_TOPIC", [""])[0].strip()
    webui_port = fields.get("KIOSK_WEBUI_PORT", [str(BIND_PORT)])[0].strip()
    vnc_port = fields.get("KIOSK_VNC_PORT", ["5900"])[0].strip()
    novnc_port = fields.get("KIOSK_NOVNC_PORT", ["6080"])[0].strip()
    backend = fields.get("KIOSK_SCREEN_BACKEND", ["auto"])[0].strip()
    brightness_min = fields.get("KIOSK_BRIGHTNESS_MIN", ["15"])[0].strip()
    brightness_max = fields.get("KIOSK_BRIGHTNESS_MAX", ["100"])[0].strip()
    if not re.fullmatch(r"[a-z0-9_]+", kiosk_id):
        return "Kort navn til MQTT må kun indeholde a-z, 0-9 og _."
    if not re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", base_topic):
        return "MQTT-stien må kun indeholde bogstaver a-z, tal, _ og - i hvert led, adskilt af /."
    if not webui_port.isdigit() or not 1024 <= int(webui_port) <= 65535:
        return "Porten skal være mellem 1024 og 65535."
    if int(webui_port) != BIND_PORT and not webui_port_available(int(webui_port)):
        return "Web-UI porten er allerede i brug."
    current = read_conf()
    ports = {"VNC": vnc_port, "noVNC": novnc_port}
    for name, port in ports.items():
        if not port.isdigit() or not 1024 <= int(port) <= 65535:
            return f"{name}-porten skal være mellem 1024 og 65535."
        current_key = "KIOSK_VNC_PORT" if name == "VNC" else "KIOSK_NOVNC_PORT"
        if port != current.get(current_key) and not webui_port_available(int(port)):
            return f"{name}-porten er allerede i brug."
    if len({webui_port, vnc_port, novnc_port}) != 3:
        return "Web-UI, VNC og noVNC skal bruge hver sin port."
    if backend not in {"auto", "gnome-x11", "cinnamon-x11", "x11", "wayland-wlopm", "wayland-kde", "raspberry-pi", "ddc", "cec"}:
        return "Ugyldig måde at styre skærmen på."
    if not brightness_min.isdigit() or not brightness_max.isdigit() or not 1 <= int(brightness_min) <= int(brightness_max) <= 100:
        return "Lysstyrkegrænser skal være 1–100, og minimum må ikke være større end maksimum."
    return None


def esc(value):
    return html.escape(str(value), quote=True)


STATIC_ASSETS = ui_shell.STATIC_ASSETS
PACKED_ASSETS = {path: gzip.compress(data, 6) for path, (kind, data) in STATIC_ASSETS.items() if path.endswith((".js", ".css"))}
ASSET_VERSION = ui_shell.ASSET_VERSION
for _source, _english in ui_shell.english().items():
    ENGLISH_TEXT.setdefault(_source, _english)


class _Namespace:
    """This module's names for the pages (ctx.sv), looked up at call time."""

    def __getattr__(self, name):
        try:
            return globals()[name]
        except KeyError:
            raise AttributeError(name) from None


SV = _Namespace()


def _update_available():
    """The newer version's number, or None. Never waits for GitHub."""
    latest = get_cached_latest_version()
    latest_version = latest.get("latest_version") if isinstance(latest, dict) else None
    return latest_version if latest_version and version_newer(latest_version, current_version()) else None


def render_page(path, conf, message=None, error=None, **extra):
    """A whole page: ui_shell finds the module for the path and puts the frame around it."""
    extra.setdefault("health", read_file(os.path.join(KIOSK_DIR, "health_state"), "?"))
    extra.setdefault("update", _update_available())
    return ui_shell.render(ui_shell.Context(SV, conf, path, message=message, error=error, **extra))


def render_dashboard(conf, message=None, error=None):
    return render_page("/", conf, message, error)


def render_overview(conf):
    return render_page("/overview", conf)


def render_control(conf, message=None, error=None):
    return render_page("/control", conf, message, error)


def render_vnc(conf, message=None, error=None, active=None):
    return render_page("/vnc", conf, message, error, active=active)


def render_reserve(conf):
    return render_page("/reserve", conf)


def render_machine(conf, chart_range=None):
    return render_page("/machine", conf, chart_range=chart_range)


def render_settings(conf, message=None, error=None):
    return render_page("/settings", conf, message, error)


def render_mqtt(conf, message=None, error=None):
    return render_page("/mqtt", conf, message, error)


def render_updates(conf, message=None, error=None):
    return render_page("/updates", conf, message, error)


def render_kontrolrum_key(conf, key):
    return render_page("/settings", conf, key=key)


def render_kontrolrum_card(conf):
    page_settings.bind(SV)
    return page_settings.render_kontrolrum_card(conf)


def render_port_change(conf, new_port):
    page_settings.bind(SV)
    return ui_shell.bare("Web-UI port", page_settings.render_port_change(conf, new_port))


def render_login(conf, next_path="/", error=None, username="", remember=True):
    page_settings.bind(SV)
    return ui_shell.bare("Log ind", page_settings.render_login(conf, next_path, error, username, remember))


def render_first_run(message=None, error=None, username="admin"):
    page_settings.bind(SV)
    return ui_shell.bare("Opsætning", page_settings.render_first_run(message, error, username))


def render_offline():
    page_settings.bind(SV)
    return ui_shell.bare("Offline", page_settings.render_offline())


# ---------- Overblik ----------
def screen_state():
    """"on", "off" or "unknown"."""
    return {"ON": "on", "OFF": "off"}.get(read_file(os.path.join(KIOSK_DIR, "screen_state"), "").upper(), "unknown")


def profile_data():
    """Profile names and the active one, read from profiles.json (no process per poll)."""
    try:
        with open(PROFILES_PATH, encoding="utf-8") as handle:
            items = [item for item in json.load(handle).get("profiles", []) if isinstance(item, dict) and item.get("name")]
    except (OSError, ValueError, AttributeError):
        return [], None
    active = read_file(os.path.join(KIOSK_DIR, "active_profile"), "")
    current = next((item for item in items if item["name"] == active), items[0] if items else None)
    return [item["name"] for item in items], current and {"name": current["name"], "url": current.get("url", "")}


def uptime_seconds():
    try:
        with open("/proc/uptime", encoding="utf-8") as handle:
            return int(float(handle.read().split()[0]))
    except (OSError, ValueError, IndexError):
        return None


def last_day(now):
    """What the kiosk did the last 24 hours, and the newest events."""
    since = now - 86400
    try:
        _, events = history_stores()
        items = events.read()
        covered = charts.coverage([t for t, _ in chart_records("24t", now)], since, now)
        day = {"from": since, "to": now,
               **{kind: charts.state_spans(items, kind, since, now, covered) for kind in ("health", "chrome", "screen")}}
        newest = [{key: item[key] for key in ("t", "kind", "value", "step") if key in item} for item in items if item["t"] >= since]
        return day, newest[-12:][::-1]
    except Exception as exc:  # a broken history file must never take the page down
        print(f"history: {exc}", file=sys.stderr)
        return None, []


def overview_data():
    samples = telemetry_data()
    live = samples[-1] if samples else {}
    try:
        usage = shutil.disk_usage(HOME)
        disk_free, disk_total = usage.free, usage.total
    except OSError:
        disk_free = disk_total = None
    profiles, profile = profile_data()
    day, events = last_day(int(time.time()))
    return {
        "samples": samples[-12:], "health": read_file(os.path.join(KIOSK_DIR, "health_state"), "?"),
        "chrome": chrome_is_running(), "screen": screen_state(), "profile": profile, "profiles": profiles,
        "cpu": [sample.get("cpu") for sample in samples[-60:]],
        "stats": {"cpu": live.get("cpu"), "ram": read_ram_percent(), "disk": read_disk_percent(), "temp": read_cpu_temp(),
                  "uptime_s": uptime_seconds(), "disk_free": disk_free, "disk_total": disk_total, "ip": read_ip()},
        "update": _update_available(), "version": current_version(), "day": day, "events": events,
        **api_areas.attention(),
    }


# ---------- the screen: picture and direct control ----------
CDP_PORT = 9222
SHOT_SECONDS = 10
_shot = {"at": 0.0, "data": None}
_shot_lock = threading.Lock()


def _shot_from_chrome():
    """A JPEG of the kiosk page through Chrome's debug port, at most 960 pixels wide."""
    try:
        import websocket  # python3-websocket, like chrome-lifecycle.py
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=2) as reply:
            pages = [item for item in json.load(reply) if item.get("type") == "page" and item.get("webSocketDebuggerUrl")]
        if not pages:
            return None
        connection = websocket.create_connection(pages[0]["webSocketDebuggerUrl"], timeout=4, suppress_origin=True)
        try:
            def call(number, method, params=None):
                connection.send(json.dumps({"id": number, "method": method, "params": params or {}}))
                while True:
                    answer = json.loads(connection.recv())
                    if answer.get("id") == number:
                        return answer["result"]

            view = call(1, "Page.getLayoutMetrics")["cssVisualViewport"]
            width, height = view["clientWidth"], view["clientHeight"]
            clip = {"x": view.get("pageX", 0), "y": view.get("pageY", 0), "width": width, "height": height,
                    "scale": min(1.0, 960 / width)}
            return base64.b64decode(call(2, "Page.captureScreenshot", {"format": "jpeg", "quality": 60, "clip": clip})["data"])
        finally:
            connection.close()
    except Exception:  # no module, no Chrome, no page: try the display instead
        return None


def _shot_from_display():
    try:
        result = subprocess.run(["import", "-window", "root", "-resize", "960x>", "-quality", "60", "jpg:-"], capture_output=True,
                                timeout=8, env={**os.environ, "DISPLAY": os.environ.get("DISPLAY") or ":0"})
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 and result.stdout else None


def grab_screen():
    """(image bytes, None) or (None, why not). Kept in memory for a few seconds, never stored.
    Looking at the screen never turns it on."""
    if screen_state() == "off":
        return None, "Skærmen er slukket."
    with _shot_lock:
        if time.monotonic() - _shot["at"] >= SHOT_SECONDS:
            _shot.update(data=_shot_from_chrome() or _shot_from_display(), at=time.monotonic())
        data = _shot["data"]
    return (data, None) if data else (None, "Skærmbilledet kan ikke hentes lige nu.")


KIOSK_PLAIN_VERBS = ("screen_on", "screen_off", "keyboard_on", "keyboard_off", "reload", "hard_reload")
KIOSK_LEVEL_VERBS = ("brightness", "volume", "microphone")
KIOSK_CHOICES = {"zoom": (50, 75, 90, 100, 110, 125, 150, 175, 200),
                 "window_mode": ("Kiosk", "Fullscreen", "Windowed", "Maximized"), "theme": ("Dark", "Light", "Auto")}
KIOSK_STATE_SECONDS = 3
_kiosk_state = {"at": 0.0, "value": None, "dir": None}
_kiosk_lock = threading.Lock()


def _kiosk_script(*args, timeout):
    """(output, None) or (None, error) from "mqtt-control.sh state|do"."""
    script = os.path.join(KIOSK_DIR, "mqtt-control.sh")
    # An older script ignores the arguments and would start a second MQTT listener.
    if "do_action" not in read_file(script, ""):
        return None, "Skærmen kan ikke styres fra webfladen på denne maskine."
    try:
        result = subprocess.run([script, *args], capture_output=True, text=True, timeout=timeout, start_new_session=True)
    except subprocess.TimeoutExpired:
        return None, "Maskinen svarede ikke i tide."
    except OSError:
        return None, "Skærmen kan ikke styres fra webfladen på denne maskine."
    if result.returncode != 0:
        lines = result.stderr.strip().splitlines()
        return None, (lines[-1][:300] if lines else "Det lykkedes ikke.")
    return result.stdout, None


def kiosk_state(fresh=False):
    """GET /api/kiosk: {"ok": true, "state": {...}} or {"ok": false, "error": ...}."""
    with _kiosk_lock:
        if fresh or _kiosk_state["dir"] != KIOSK_DIR or time.monotonic() - _kiosk_state["at"] >= KIOSK_STATE_SECONDS:
            output, error = _kiosk_script("state", timeout=8)
            value = {"ok": False, "error": error}
            if output is not None:
                try:
                    state = json.loads(output)
                    value = {"ok": True, "state": state} if isinstance(state, dict) and "screen" in state else value
                except ValueError:
                    pass
            _kiosk_state.update(value=value, at=time.monotonic(), dir=KIOSK_DIR)
        return _kiosk_state["value"]


def kiosk_arguments(request):
    """The script arguments for {"do": verb, "value": ...}, or None when it is not allowed."""
    if not isinstance(request, dict):
        return None
    verb, value = request.get("do"), request.get("value")
    if verb in KIOSK_PLAIN_VERBS:
        return (verb,) if value is None else None
    if verb in KIOSK_LEVEL_VERBS:
        return (verb, str(value)) if type(value) is int and 0 <= value <= 100 else None
    if verb in KIOSK_CHOICES:
        choices = KIOSK_CHOICES[verb]
        return (verb, str(value)) if type(value) is type(choices[0]) and value in choices else None
    if verb == "url":
        return (verb, value) if isinstance(value, str) and len(value) <= 2000 and re.fullmatch(PROFILE_URL_RE, value) else None
    return None


def kiosk_do(request):
    """POST /api/kiosk: (answer, http status)."""
    args = kiosk_arguments(request)
    if args is None:
        return {"ok": False, "error": "Ukendt handling."}, 400
    output, error = _kiosk_script("do", *args, timeout=90)
    state = kiosk_state(fresh=True)
    if output is None:
        return {"ok": False, "error": error}, 200
    return {"ok": True, "state": state.get("state")}, 200


def manifest():
    return {"name": "Kiosk Warden", "short_name": "Warden", "start_url": "/", "scope": "/", "display": "standalone",
            "background_color": "#10151b", "theme_color": "#10151b",
            "icons": [{"src": f"/icon-{size}.png", "sizes": f"{size}x{size}", "type": "image/png"} for size in (192, 512)]}


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "KioskWarden/1.0"
    timeout = 30  # a connection that stops sending must not hold a thread for ever

    def log_message(self, fmt, *args):
        pass

    def _security_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-src http: https:; connect-src 'self'")

    def _send_html(self, body, status=200):
        conf = read_conf()
        if self._authenticated(conf):
            body = inject_csrf(body, csrf_token(self._session_token(), conf))
        body = localize_html(body, conf.get("UI_LANGUAGE", "en"))
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_fragment(self, body):
        """An HTML fragment for fetch(): localized like a page, never cached."""
        data = localize_html(body, read_conf().get("UI_LANGUAGE", "en")).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _chart_range(self, parsed):
        """The chart period: ?range=…, else the kw_range cookie the period buttons set."""
        wanted = urllib.parse.parse_qs(parsed.query).get("range", [""])[0]
        if not wanted:
            try:
                morsel = http.cookies.SimpleCookie(self.headers.get("Cookie", "")).get("kw_range")
                wanted = morsel.value if morsel else ""
            except http.cookies.CookieError:
                wanted = ""
        return wanted if wanted in charts.RANGE else charts.DEFAULT_RANGE

    def _send_json(self, payload, status=200, cookie=None):
        language = read_conf().get("UI_LANGUAGE", "en")
        if language == "en" and isinstance(payload, dict):
            payload = {key: localize_html(value, "en") if isinstance(value, str) else value for key, value in payload.items()}
            if isinstance(payload.get("jobs"), list):  # what a job says went wrong is the one nested text people read
                payload["jobs"] = [{key: localize_html(value, "en") if key in ("error", "warning") and isinstance(value, str) else value
                                    for key, value in job.items()} if isinstance(job, dict) else job for job in payload["jobs"]]
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self._security_headers()
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _serve_static(self, path):
        """Design assets (CSS, script, font) are public so the login page is styled too."""
        content_type, data = STATIC_ASSETS[path]
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        # Links carry ?v=<hash of the assets>, so a new build is always fetched.
        self.send_header("Cache-Control", "public, max-age=604800")
        # Scripts and styles shrink to under a third: worth it for a phone. Only these public files are packed.
        if path in PACKED_ASSETS and "gzip" in (self.headers.get("Accept-Encoding") or ""):
            data = PACKED_ASSETS[path]
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self._security_headers()
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _wants_json(self):
        """True for KW.action(): the same POST routes answer with JSON instead of a page."""
        return self.command == "POST" and self.headers.get("X-Warden-Json") == "1"

    def _done(self, render, *args, status=200, **texts):
        if self._wants_json():
            answer = {"ok": not texts.get("error"), "message": texts.get("message"), "error": texts.get("error")}
            if texts.get("error"):
                answer["field"] = page_settings.error_field(texts["error"])
            return self._send_json(answer, status)
        return self._send_html(render(*args, **texts), status)

    def _send_bytes(self, data, content_type, cache="no-store"):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", cache)
        self._security_headers()
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _redirect(self, location, cookie=None):
        if "\r" in location or "\n" in location:
            location = "/"
        self.send_response(303)
        self.send_header("Location", location)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self._security_headers()
        self.end_headers()

    def _session_token(self):
        try:
            cookies = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
            return cookies[SESSION_COOKIE].value if SESSION_COOKIE in cookies else ""
        except (http.cookies.CookieError, KeyError):
            return ""

    def _session_cookie(self, token, max_age=SESSION_TTL):
        return f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}"

    def _authenticated(self, conf):
        return bool(conf.get("WEBUI_PASSWORD_HASH")) and valid_session(self._session_token(), conf, self.client_address[0])

    def _done_redirect(self, location, cookie=None):
        if self._wants_json():
            return self._send_json({"ok": True}, cookie=cookie)
        return self._redirect(location, cookie)

    def _login_redirect(self, requested="/"):
        return self._redirect("/login?" + urllib.parse.urlencode({"next": safe_next(requested)}))

    def do_DELETE(self):
        if apiweb.mine(urllib.parse.urlsplit(self.path).path):
            return apiweb.serve(self, SV, "DELETE")
        self.send_error(501)

    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        if apiweb.mine(parsed.path):  # keys for programs: no cookies, their own checks
            return apiweb.serve(self, SV, "GET")

        if parsed.path == "/icon.svg":
            return self._serve_icon()
        if parsed.path == "/manifest.webmanifest":
            return self._send_bytes(json.dumps(manifest()).encode(), "application/manifest+json", "public, max-age=86400")
        if parsed.path in ui_icons.PNG:
            return self._send_bytes(ui_icons.PNG[parsed.path], "image/png", "public, max-age=86400")
        if parsed.path in STATIC_ASSETS:
            return self._serve_static(parsed.path)
        if parsed.path == "/offline":
            return self._send_html(render_offline())
        if parsed.path == "/login/kontrolrum":
            self.send_response(404)
            self.end_headers()
            return

        conf = read_conf()
        password_set = bool(conf.get("WEBUI_PASSWORD_HASH"))

        if not password_set:
            if parsed.path in ("/", ""):
                return self._send_html(render_first_run())
            self.send_response(404)
            self.end_headers()
            return

        if parsed.path == "/login":
            if self._authenticated(conf):
                return self._redirect("/")
            next_path = urllib.parse.parse_qs(parsed.query).get("next", ["/"])[0]
            return self._send_html(render_login(conf, next_path))

        if parsed.path == "/logout":
            return self._redirect("/login", self._session_cookie("", 0))

        if parsed.path == "/api/servers/peer":  # another Kiosk Warden, with its own key instead of a login
            return self._send_json(*api_areas.peer(self.client_address[0], self.headers.get("X-Warden-Peer")))

        if not self._authenticated(conf):
            return self._login_redirect(self.path)

        if parsed.path == "/diagnostics/latest.zip":
            return self._serve_latest_diagnostics()
        if parsed.path == "/api/warden-status":
            try:
                result = subprocess.run([os.path.join(KIOSK_DIR, "warden-state.sh"), "status"], timeout=5, check=False, capture_output=True, text=True)
                return self._send_json(json.loads(result.stdout) if result.stdout else {"state": "UNKNOWN"})
            except (OSError, ValueError, subprocess.TimeoutExpired):
                return self._send_json({"state": "UNKNOWN"})
        if parsed.path == "/api/update-status":
            return self._send_json(update_status())
        if parsed.path == "/api/keys":
            return self._send_json(apiweb.listing(SV))
        if parsed.path == "/api/overview":
            return self._send_json(overview_data())
        if parsed.path == "/api/kiosk":
            return self._send_json(kiosk_state())
        if parsed.path == "/api/control":
            part = urllib.parse.parse_qs(parsed.query).get("part", [""])[0]
            return self._send_json(ui_shell.page_screen.data(SV, part))
        if parsed.path == "/api/screen.jpg":
            data, reason = grab_screen()
            if data is None:
                return self._send_json({"ok": False, "reason": reason})
            return self._send_bytes(data, "image/png" if data.startswith(b"\x89PNG") else "image/jpeg")
        if parsed.path == "/api/telemetry":
            return self._send_json(telemetry_data())
        if parsed.path == "/api/charts":
            return self._send_fragment(chart_pane(self._chart_range(parsed), conf))
        if parsed.path == "/api/smartdash-status":
            try:
                result = subprocess.run([os.path.join(KIOSK_DIR, "chrome-lifecycle.py"), "status"], timeout=4, check=False, capture_output=True, text=True)
                return self._send_json(json.loads(result.stdout) if result.stdout else {"supported": False})
            except (OSError, ValueError, subprocess.TimeoutExpired):
                return self._send_json({"supported": False})
        if parsed.path in ("/apps", "/server"):  # the old page: its apps are now in the store, under "Mine apps"
            return self._redirect("/store?tab=mine")
        if parsed.path == "/reserve":
            return self._send_html(render_reserve(conf))
        if parsed.path == "/overview":
            return self._send_html(render_overview(conf))
        if parsed.path in ("/store", "/files", "/disks", "/vms", "/servers", "/homeassistant") and ui_shell.page_for(parsed.path):
            return self._send_html(render_page(parsed.path, conf))
        if parsed.path == "/machine":
            return self._send_html(render_machine(conf, chart_range=self._chart_range(parsed)))
        if parsed.path.startswith("/api/server") or parsed.path in api_areas.GET:
            return self._send_json(*machine.api_get(parsed.path, urllib.parse.parse_qs(parsed.query)))
        if parsed.path in api_areas.DOWNLOADS:
            return stream.download(self, parsed.path, urllib.parse.parse_qs(parsed.query))
        if parsed.path in api_areas.SOCKETS:
            return stream.websocket(self, parsed.path, urllib.parse.parse_qs(parsed.query),
                                    lambda: self._authenticated(read_conf()))
        if parsed.path.startswith("/novnc/"):
            return stream.novnc(self, parsed.path)
        if parsed.path == "/vnc":
            return self._send_html(render_vnc(conf))
        if parsed.path == "/control":
            return self._send_html(render_control(conf))
        if parsed.path in ("/updates", "/changelog"):
            return self._send_html(render_updates(conf))
        if parsed.path == "/settings":
            return self._send_html(render_settings(conf))
        if parsed.path == "/mqtt":
            return self._send_html(render_mqtt(conf))
        if parsed.path in ("/", ""):
            return self._send_html(render_dashboard(conf))
        self.send_response(404)
        self.end_headers()

    def _kontrolrum_login(self, conf):
        """POST /login/kontrolrum: sign-in from Kontrolrum. Whatever goes wrong
        in here ends with this one request being refused."""
        if SSO is None or not conf.get("WEBUI_PASSWORD_HASH"):
            self.send_response(404)
            self.end_headers()
            return
        client_ip = self.client_address[0]
        username = conf.get("WEBUI_USERNAME") or "admin"

        def find_user(name):
            return username if hmac.compare_digest(str(name).encode(), username.encode()) else None

        try:
            refusal = SSO.gate(client_ip)
            if refusal is not None:
                return self._send_json({"error": refusal.error}, refusal.status)
            try:
                length = int(self.headers.get("Content-Length", 0) or 0)
            except ValueError:
                length = -1
            raw = self.rfile.read(length) if 0 < length <= kontrolrum_sso.MAX_BODY else b""
            outcome = SSO.login(client_ip, raw, find_user)
            if not outcome.ok:
                return self._send_json({"error": outcome.error}, outcome.status)
            token = create_kontrolrum_session(conf, outcome.binding, outcome.user)
        except Exception as error:  # noqa: BLE001 - see the docstring
            print(f"kontrolrum sign-in failed: {type(error).__name__}", file=sys.stderr, flush=True)
            return self._send_json({"error": "unavailable"}, 503)
        print(f"kontrolrum sign-in from {client_ip}", file=sys.stderr, flush=True)
        return self._send_json({"ok": True, "user": outcome.user}, cookie=self._session_cookie(token, SESSION_TTL))

    def _kontrolrum_settings(self, path, fields, conf):
        if SSO is None:
            return self._done(render_settings, conf, error="Login fra Kontrolrum er ikke tilgængeligt.", status=503)
        if path in ("/kontrolrum/key", "/kontrolrum/peers"):
            # A borrowed session must not be enough to give itself a lasting way in.
            client_ip = self.client_address[0]
            if login_blocked(client_ip):
                return self._done(render_settings, conf, error="For mange loginforsøg. Prøv igen om lidt.")
            if not verify_password(fields.get("current_password", [""])[0], conf.get("WEBUI_PASSWORD_HASH", "")):
                return self._done(render_settings, conf, error="Den nuværende adgangskode er forkert.")
            clear_login_failures(client_ip)
        try:
            if path == "/kontrolrum/key":
                return self._send_html(render_kontrolrum_key(conf, SSO.create_key(conf.get("WEBUI_USERNAME") or "admin")))
            if path == "/kontrolrum/off":
                SSO.disable()
                return self._done(render_settings, conf, message="Login fra Kontrolrum er slået fra.")
            if path == "/kontrolrum/peers":
                good, bad = kontrolrum_sso.parse_peers(fields.get("ips", [""])[0][:400])
                if bad:
                    return self._done(render_settings, conf, error="Kunne ikke læse: " + ", ".join(bad[:3]))
                SSO.set_peers(good)
                return self._done(render_settings, conf, message="Kontrolrums adresse er gemt.")
            SSO.set_user(conf.get("WEBUI_USERNAME") or "admin", fields.get("allowed", [""])[0] == "true")
            return self._done(render_settings, conf, message="Gemt.")
        except (OSError, ValueError) as error:
            detail = str(error) if isinstance(error, ValueError) else "Indstillingen kunne ikke gemmes."
            return self._done(render_settings, conf, error=detail)

    def _upload(self, conf, parsed):
        query = urllib.parse.parse_qs(parsed.query)
        supplied = self.headers.get("X-Warden-CSRF", "") or query.get("csrf", [""])[0]
        if not self._authenticated(conf):
            return stream.refuse(self, {"ok": False, "error": stream.LOG_IN}, 401)
        if not hmac.compare_digest(supplied.encode(), csrf_token(self._session_token(), conf).encode()):
            return stream.refuse(self, {"ok": False, "error": "Sikkerhedskontrollen afviste forespørgslen. Genindlæs siden og prøv igen."}, 403)
        return stream.upload(self, parsed.path, query)

    def do_POST(self):
        parsed = urllib.parse.urlsplit(self.path)
        if apiweb.mine(parsed.path):
            return apiweb.serve(self, SV, "POST")
        conf = read_conf()
        if parsed.path == "/login/kontrolrum":
            return self._kontrolrum_login(conf)
        if parsed.path in api_areas.UPLOADS:  # before the body is read: it may be many gigabytes
            return self._upload(conf, parsed)
        try:
            length = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError:
            length = MAX_POST_BYTES + 1
        if length < 0 or length > MAX_POST_BYTES:
            return self._send_html("<h1>Forespørgslen er for stor.</h1>", status=413)
        raw = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        fields = urllib.parse.parse_qs(raw)
        password_set = bool(conf.get("WEBUI_PASSWORD_HASH"))

        if parsed.path == "/set-password" and not password_set:
            username = fields.get("username", [""])[0].strip()
            pw = fields.get("password", [""])[0]
            pw2 = fields.get("password2", [""])[0]
            if not re.fullmatch(r"[A-Za-z0-9._-]{3,40}", username):
                return self._send_html(render_first_run(error="Brugernavn skal være 3–40 tegn og kun bruge bogstaver, tal, punktum, bindestreg eller underscore.", username=username))
            if len(pw) < 8 or pw != pw2:
                return self._send_html(render_first_run(error="Adgangskoden skal være mindst 8 tegn og matche i begge felter.", username=username))
            conf["WEBUI_USERNAME"] = username
            conf["WEBUI_PASSWORD_HASH"] = hash_password(pw)
            write_conf(conf)
            run("systemctl", "--user", "restart", "kiosk-vnc.service")
            token = create_session(conf)
            return self._redirect("/", self._session_cookie(token))

        if not password_set:
            self.send_response(404)
            self.end_headers()
            return

        if parsed.path == "/login":
            client_ip = self.client_address[0]
            next_path = fields.get("next", ["/"])[0]
            if login_blocked(client_ip):
                return self._send_html(render_login(conf, next_path, "For mange loginforsøg. Prøv igen om lidt."), status=429)
            username = fields.get("username", [""])[0].strip()
            password = fields.get("password", [""])[0]
            expected_username = conf.get("WEBUI_USERNAME", "admin") or "admin"
            username_ok = hmac.compare_digest(username.encode(), expected_username.encode())
            password_ok = verify_password(password, conf.get("WEBUI_PASSWORD_HASH", ""))
            if not username_ok or not password_ok:
                remember = fields.get("remember", ["false"])[0] == "true"
                return self._send_html(render_login(conf, next_path, "Forkert brugernavn eller adgangskode.", username, remember), status=401)
            clear_login_failures(client_ip)
            remember = fields.get("remember", ["false"])[0] == "true"
            duration = REMEMBER_TTL if remember or conf.get("WEBUI_AUTO_LOGOUT", "true") == "false" else SESSION_TTL
            token = create_session(conf, duration)
            return self._redirect(safe_next(next_path), self._session_cookie(token, duration))

        if not self._authenticated(conf):
            return self._login_redirect(parsed.path)

        supplied_csrf = fields.get("csrf_token", [""])[0] or self.headers.get("X-Warden-CSRF", "") or urllib.parse.parse_qs(parsed.query).get("csrf", [""])[0]
        expected_csrf = csrf_token(self._session_token(), conf)
        if not hmac.compare_digest(supplied_csrf, expected_csrf):
            return self._send_html("<h1>Sikkerhedskontrollen afviste forespørgslen. Genindlæs siden og prøv igen.</h1>", status=403)

        if parsed.path in ("/kontrolrum/key", "/kontrolrum/off", "/kontrolrum/peers", "/kontrolrum/user"):
            return self._kontrolrum_settings(parsed.path, fields, conf)

        if parsed.path.startswith("/keys/"):
            return apiweb.manage(self, SV, parsed.path, fields, conf)

        if parsed.path == "/api/kiosk":
            try:
                request = json.loads(raw or "null")
            except ValueError:
                request = None
            return self._send_json(*kiosk_do(request))

        if parsed.path == "/api/server/action":
            return self._send_json(*machine.api_action(raw))

        if parsed.path == "/api/update-check":
            try:
                latest = check_latest_version()
                with _update_lock:
                    _update_cache["latest"] = latest
                    _update_cache["checked_at"] = time.time()
                    _update_cache["error"] = None
                return self._send_json(latest)
            except Exception as exc:
                return self._send_json({"error": str(exc)}, 502)

        if parsed.path == "/save":
            err = validate_settings(fields)
            if err:
                return self._done(render_settings, conf, error=err)
            previous_conf = dict(conf)
            old_webui_port = int(conf.get("KIOSK_WEBUI_PORT", BIND_PORT))
            for key in ["KIOSK_NAME", "KIOSK_ID", "BASE_TOPIC", "MQTT_HOST", "MQTT_USER", "MQTT_PORT", "STATS_INTERVAL", "KIOSK_WEBUI_PORT", "KIOSK_VNC_PORT", "KIOSK_NOVNC_PORT", "KIOSK_SCREEN_BACKEND", "KIOSK_BRIGHTNESS_MIN", "KIOSK_BRIGHTNESS_MAX"]:
                if key in fields:
                    conf[key] = fields[key][0].strip()
            conf["KIOSK_TOUCH_WAKE"] = "true" if fields.get("KIOSK_TOUCH_WAKE", ["false"])[0] == "true" else "false"
            conf["KIOSK_AUTO_BRIGHTNESS"] = "true" if fields.get("KIOSK_AUTO_BRIGHTNESS", ["false"])[0] == "true" else "false"
            conf["WEBUI_AUTO_LOGOUT"] = "true" if fields.get("WEBUI_AUTO_LOGOUT", ["true"])[0] == "true" else "false"
            conf["UI_LANGUAGE"] = "da" if fields.get("UI_LANGUAGE", ["en"])[0] == "da" else "en"
            pw = fields.get("MQTT_PASS", [""])[0]
            if pw:
                conf["MQTT_PASS"] = pw
            elif conf.get("MQTT_HOST", "") != previous_conf.get("MQTT_HOST", ""):
                conf["MQTT_PASS"] = ""  # a saved password is never sent to a new broker
            if not conf.get("BASE_TOPIC"):
                conf["BASE_TOPIC"] = f'home/kiosk/{conf["KIOSK_ID"]}'
            conf["CODEX_REMOTE_TOPIC"] = f'home/codex/{conf["KIOSK_ID"]}/remote_control'
            write_conf(conf)
            new_webui_port = int(conf["KIOSK_WEBUI_PORT"])
            non_port_changed = any(
                conf.get(key, "") != previous_conf.get(key, "")
                for key in CONF_ORDER if key not in ("KIOSK_WEBUI_PORT", "UI_LANGUAGE", "WEBUI_AUTO_LOGOUT")
            )
            if non_port_changed:
                run("systemctl", "--user", "restart", "kiosk-mqtt-stats.service", "kiosk-mqtt-control.service")
                run("systemctl", "--user", "restart", "kiosk-chrome.service", "kiosk-watchdog.service", "kiosk-health.service")
                run(os.path.join(KIOSK_DIR, "mqtt-discovery.sh"))
            if new_webui_port != old_webui_port:
                unit = f"kiosk-webui-port-change-{int(time.time())}"
                result = subprocess.run(
                    ["systemd-run", "--user", "--collect", "--on-active=2s", "--unit", unit,
                     "/usr/bin/systemctl", "--user", "restart", "kiosk-webui.service"],
                    capture_output=True, text=True, timeout=10,
                )
                if result.returncode != 0:
                    conf["KIOSK_WEBUI_PORT"] = str(old_webui_port)
                    write_conf(conf)
                    return self._done(render_settings, conf, error=result.stderr.strip() or "Kunne ikke genstarte Web-UI.")
                if self._wants_json():
                    return self._send_json({"ok": True, "port": new_webui_port})
                return self._send_html(render_port_change(conf, new_webui_port))
            return self._done_redirect("/settings")

        if parsed.path == "/save-mqtt":
            host = fields.get("MQTT_HOST", [""])[0].strip()
            port = fields.get("MQTT_PORT", [""])[0].strip()
            interval = fields.get("STATS_INTERVAL", [""])[0].strip()
            if not host:
                return self._done(render_mqtt, conf, error="MQTT-serverens adresse må ikke være tom.")
            if not port.isdigit() or not 1 <= int(port) <= 65535:
                return self._done(render_mqtt, conf, error="MQTT-porten skal være mellem 1 og 65535.")
            if not interval.isdigit() or int(interval) < 1:
                return self._done(render_mqtt, conf, error="Målingerne skal sendes mindst hvert sekund (1 eller mere).")
            password = fields.get("MQTT_PASS", [""])[0]
            if password:
                conf["MQTT_PASS"] = password
            elif host != conf.get("MQTT_HOST", ""):
                conf["MQTT_PASS"] = ""  # a saved password is never sent to a new broker
            conf["MQTT_HOST"] = host
            conf["MQTT_PORT"] = port
            conf["MQTT_USER"] = fields.get("MQTT_USER", [""])[0].strip()
            conf["STATS_INTERVAL"] = interval
            write_conf(conf)
            run("systemctl", "--user", "restart", "kiosk-mqtt-stats.service", "kiosk-mqtt-control.service")
            run(os.path.join(KIOSK_DIR, "mqtt-discovery.sh"))
            ok, detail = test_mqtt_connection(conf)
            if ok:
                return self._done(render_mqtt, read_conf(), message="MQTT-indstillingerne er gemt, og forbindelsen virker.")
            return self._done(render_mqtt, read_conf(), error=f"Gemt, men MQTT-forbindelsen fejlede: {detail or 'ingen forbindelse'}")

        if parsed.path == "/save-ha":
            ha_url = fields.get("HA_URL", [""])[0].strip()
            if ha_url and not re.match(r"https?://", ha_url, re.I):
                return self._done(render_mqtt, conf, error="Home Assistant URL skal starte med http:// eller https://.")
            token = fields.get("HA_TOKEN", [""])[0]
            if token:
                conf["HA_TOKEN"] = token
            elif ha_url != conf.get("HA_URL", ""):
                conf["HA_TOKEN"] = ""  # a saved token is never sent to a new address
            conf["HA_URL"] = ha_url
            if "HA_POWER_ENTITY" in fields:
                conf["HA_POWER_ENTITY"] = fields["HA_POWER_ENTITY"][0].strip()
            write_conf(conf)
            if conf.get("HA_URL") and conf.get("HA_TOKEN"):
                ok, msg = ha_client.test_connection(conf["HA_URL"], conf["HA_TOKEN"])
                if ok:
                    return self._done(render_mqtt, conf, message=f"Home Assistant-forbindelse gemt. {msg}")
                return self._done(render_mqtt, conf, error=f"Gemt, men forbindelsen til Home Assistant fejlede: {msg}")
            return self._done(render_mqtt, conf, message="Home Assistant-forbindelse gemt.")

        if parsed.path == "/test-mqtt":
            ok, detail = test_mqtt_connection(conf)
            if ok:
                return self._done(render_mqtt, conf, message="MQTT-forbindelsen virker.")
            return self._done(render_mqtt, conf, error=f"MQTT-forbindelsen fejlede: {detail or 'ingen forbindelse'}")

        if parsed.path == "/test-ha":
            if not conf.get("HA_URL") or not conf.get("HA_TOKEN"):
                return self._done(render_mqtt, conf, error="URL og token skal begge udfyldes.")
            ok, detail = ha_client.test_connection(conf["HA_URL"], conf["HA_TOKEN"])
            if ok:
                return self._done(render_mqtt, conf, message=f"Home Assistant-forbindelsen virker. {detail}")
            return self._done(render_mqtt, conf, error=detail)

        if parsed.path == "/change-password":
            username = fields.get("username", [""])[0].strip()
            pw = fields.get("password", [""])[0]
            pw2 = fields.get("password2", [""])[0]
            if not verify_password(fields.get("current_password", [""])[0], conf.get("WEBUI_PASSWORD_HASH", "")):
                return self._done(render_settings, conf, error="Den nuværende adgangskode er forkert.")
            if not re.fullmatch(r"[A-Za-z0-9._-]{3,40}", username):
                return self._done(render_settings, conf, error="Brugernavn skal være 3–40 tegn og kun bruge bogstaver, tal, punktum, bindestreg eller underscore.")
            if len(pw) < 8 or pw != pw2:
                return self._done(render_settings, conf, error="Adgangskoden skal være mindst 8 tegn og matche i begge felter.")
            if SSO is not None and fields.get("sso_off", [""])[0] == "true":
                try:
                    SSO.disable()
                except (OSError, ValueError):
                    return self._done(render_settings, conf, error="Login fra Kontrolrum kunne ikke slås fra. Intet er ændret.")
            conf["WEBUI_USERNAME"] = username
            conf["WEBUI_PASSWORD_HASH"] = hash_password(pw)
            write_conf(conf)
            run("systemctl", "--user", "restart", "kiosk-vnc.service")
            token = create_session(conf)
            return self._done_redirect("/settings", self._session_cookie(token))

        if parsed.path == "/helper-update":
            reply = machine.update_helper()
            if reply.get("ok"):
                return self._done(render_updates, conf, message="Serverdelen er opdateret.")
            return self._done(render_updates, conf, error=reply.get("error") or "Serverdelen kunne ikke opdateres.")

        if parsed.path == "/update":
            channel = fields.get("channel", [read_file(UPDATE_CHANNEL_PATH, "stable")])[0]
            channel = "beta" if channel == "beta" else "stable"
            with open(UPDATE_CHANNEL_PATH, "w", encoding="utf-8") as handle:
                handle.write(channel + "\n")
            ok, msg = start_self_update(channel)
            if ok:
                return self._done_redirect("/updates?started=1")
            return self._done(render_updates, conf, error=msg)

        if parsed.path == "/update-channel":
            channel = "beta" if fields.get("channel", ["stable"])[0] == "beta" else "stable"
            with open(UPDATE_CHANNEL_PATH, "w", encoding="utf-8") as handle:
                handle.write(channel + "\n")
            try:
                latest = check_latest_version()
                with _update_lock:
                    _update_cache["latest"] = latest
                    _update_cache["checked_at"] = time.time()
                    _update_cache["error"] = None
            except Exception as exc:
                with _update_lock:
                    _update_cache["latest"] = None  # it belonged to the other channel
                return self._done(render_updates, conf, error=f"Kanalen blev gemt, men update-tjek fejlede: {exc}")
            return self._done(render_updates, conf, message=f"Opdateringskanal sat til {channel.title()}.")

        if parsed.path == "/power-profile":
            ok, msg = set_power_profile(fields.get("profile", [""])[0])
            if ok:
                run(os.path.join(KIOSK_DIR, "mqtt-discovery.sh"))
                return self._done(render_control, conf, message=msg)
            return self._done(render_control, conf, error=msg)

        if parsed.path == "/profile-add":
            name = fields.get("name", [""])[0].strip()
            url = fields.get("url", [""])[0].strip()
            zoom = fields.get("zoom", ["100"])[0].strip()
            if not re.fullmatch(r"[A-Za-z0-9 ÆØÅæøå._-]{1,40}", name) or not re.fullmatch(PROFILE_URL_RE, url) or not zoom.isdigit() or int(zoom) not in {50,75,90,100,110,125,150,175,200}:
                return self._done(render_control, conf, error="Ugyldig profil, URL eller zoom.")
            result = subprocess.run([os.path.join(KIOSK_DIR, "profile-manager.py"), "add", name, url, zoom], timeout=10)
            if result.returncode == 0:
                run(os.path.join(KIOSK_DIR, "mqtt-discovery.sh"))
            return self._done(render_control, read_conf(), message="Kioskprofil gemt." if result.returncode == 0 else None, error="Profilen kunne ikke gemmes." if result.returncode else None)

        if parsed.path == "/profile-remove":
            name = fields.get("name", [""])[0]
            result = subprocess.run([os.path.join(KIOSK_DIR, "profile-manager.py"), "remove", name], timeout=10)
            if result.returncode == 0:
                run(os.path.join(KIOSK_DIR, "mqtt-discovery.sh"))
                return self._done(render_control, read_conf(), message=f"Profilen {name} er fjernet.")
            return self._done(render_control, conf, error="Den sidste profil eller den valgte profil kunne ikke fjernes.")

        if parsed.path == "/profile-switch":
            name = fields.get("name", [""])[0]
            result = subprocess.run([os.path.join(KIOSK_DIR, "profile-manager.py"), "switch", name], timeout=15)
            if result.returncode == 0:
                run("systemctl", "--user", "restart", "kiosk-mqtt-control.service")
                run(os.path.join(KIOSK_DIR, "mqtt-discovery.sh"))
                return self._done(render_control, read_conf(), message=f"Skiftet til profilen {name}.")
            return self._done(render_control, conf, error="Profilen kunne ikke aktiveres.")

        if parsed.path == "/profile-automation":
            enabled = "true" if fields.get("enabled", ["false"])[0] == "true" else "false"
            mode = fields.get("mode", ["cycle"])[0]
            minutes = fields.get("cycle_minutes", ["15"])[0].strip()
            cycle_profiles = [name.strip() for name in fields.get("cycle_profile", []) if name.strip()]
            schedule = []
            try:
                if not minutes.isdigit() or not 1 <= int(minutes) <= 1440:
                    raise ValueError
                for raw in fields.get("schedule", [""])[0].splitlines():
                    if not raw.strip():
                        continue
                    clock, profile = (part.strip() for part in raw.split("=", 1))
                    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", clock):
                        raise ValueError
                    schedule.append({"time": clock, "profile": profile})
            except (ValueError, TypeError):
                return self._done(render_control, conf, error="Tidsplanen skal bruge formatet TT:MM=Profilnavn.")
            result = subprocess.run([os.path.join(KIOSK_DIR, "profile-manager.py"), "automation", enabled, mode, minutes, json.dumps(cycle_profiles), json.dumps(schedule)], timeout=10)
            if result.returncode != 0:
                return self._done(render_control, conf, error="Automatisk profilskift kunne ikke gemmes. Kontroller profilnavnene.")
            run("systemctl", "--user", "restart", "kiosk-profile-scheduler.service")
            return self._done(render_control, read_conf(), message="Automatisk profilskift er gemt.")

        if parsed.path == "/vnc/start":
            mark_vnc_activity()
            run("systemctl", "--user", "restart", "kiosk-vnc.service", "kiosk-novnc.service")
            return self._done_redirect("/vnc")

        if parsed.path == "/vnc/stop":
            stop_vnc_services()
            return self._done_redirect("/vnc")

        if parsed.path == "/vnc/heartbeat":
            mark_vnc_activity()
            return self._send_json({"active": vnc_is_active()})

        if parsed.path == "/vnc/status":
            return self._send_json({"active": vnc_is_active(), "ready": vnc_is_ready()})

        if parsed.path == "/rollback":
            version = fields.get("version", [""])[0]
            if not re.fullmatch(r"\d+\.\d+\.\d+", version):
                return self._done(render_updates, conf, error="Ugyldig rollback-version.")
            script = os.path.join(KIOSK_DIR, "self-update.sh")
            result = subprocess.run(["systemd-run", "--user", "--wait", "--pipe", "--collect",
                                     "--unit", f"kiosk-rollback-{int(time.time())}", script, "rollback", version],
                                    capture_output=True, text=True, timeout=90)
            output = (result.stdout or result.stderr).strip()
            if output.startswith("ROLLEDBACK"):
                return self._done(render_updates, conf, message=f"Gendannet til {version}. Siden genstarter…")
            return self._done(render_updates, conf, error=output or "Rollback fejlede.")

        if parsed.path == "/action":
            action = fields.get("do", [""])[0]
            if action == "reload":
                chrome_focus_and_key("F5")
            elif action == "restart_chrome":
                return self._outcome(["systemctl", "--user", "restart", "kiosk-chrome.service"], 60,
                                     "Browseren genstartes.", "Browseren kunne ikke genstartes.")
            elif action == "backup":
                return self._outcome([os.path.join(KIOSK_DIR, "backup-kiosk.sh")], 30,
                                     "Kopien af indstillingerne er gemt.", "Kopien kunne ikke gemmes.")
            elif action == "self_test":
                return self._outcome([os.path.join(KIOSK_DIR, "kiosk-self-test.sh")], 120,
                                     "Testen gik godt: skærmen kunne vågne.", "Testen fejlede. Se hvad der ikke virkede herunder.")
            elif action == "recover":
                return self._outcome([os.path.join(KIOSK_DIR, "warden-state.sh"), "recover", "WebUI command"], 90,
                                     "Skærmen blev rettet og svarer igen.", "Fejlen kunne ikke rettes.")
            elif action == "diagnostics":
                return self._outcome([os.path.join(KIOSK_DIR, "create-diagnostics.sh")], 45,
                                     "Fejloplysningerne er samlet.", "Fejloplysningerne kunne ikke samles.")
            elif action == "probe_capabilities":
                return self._outcome([os.path.join(KIOSK_DIR, "capability-probe.py")], 20,
                                     "Maskinen er undersøgt igen.", "Maskinen kunne ikke undersøges.",
                                     after=os.path.join(KIOSK_DIR, "mqtt-discovery.sh"))
            elif action == "restart_warden":
                unit = f"kiosk-warden-restart-{int(time.time())}"
                subprocess.run(["systemd-run", "--user", "--collect", "--on-active=1s", "--unit", unit,
                                "/usr/bin/systemctl", "--user", "restart",
                                "kiosk-mqtt-stats.service", "kiosk-mqtt-control.service",
                                "kiosk-watchdog.service", "kiosk-health.service",
                                "kiosk-vnc.service", "kiosk-novnc.service",
                                "kiosk-capabilities.service", "kiosk-input-guardian.service", "kiosk-adaptive-brightness.service",
                                "kiosk-profile-scheduler.service",
                                "kiosk-chrome.service", "kiosk-webui.service"],
                               timeout=10, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return self._done(render_control, conf, message="Styringen genstarter om et øjeblik.")
            elif action == "reboot":
                run_bg("sudo", "/sbin/reboot")
            elif action == "shutdown":
                run_bg("sudo", "/sbin/poweroff")
            return self._done_redirect("/control")

        self.send_response(404)
        self.end_headers()

    def _outcome(self, command, timeout, good, bad, after=None):
        """Run one of the screen page's actions and say how it went."""
        try:
            done = subprocess.run(command, capture_output=True, text=True, timeout=timeout).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            done = False
        if done and after:
            run(after)
        return self._done(render_control, read_conf(), **({"message": good} if done else {"error": bad}))

    def _serve_icon(self):
        if os.path.exists(ICON_PATH):
            with open(ICON_PATH, "rb") as f:
                data = f.read()
        else:
            data = FALLBACK_ICON_SVG
        self.send_response(200)
        self.send_header("Content-Type", "image/svg+xml")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        self.wfile.write(data)

    def _serve_latest_diagnostics(self):
        try:
            candidates = [os.path.join(DIAGNOSTICS_DIR, name) for name in os.listdir(DIAGNOSTICS_DIR)
                          if re.fullmatch(r"kiosk-warden-diagnostics-[0-9-]+\.zip", name)]
            path = max(candidates, key=os.path.getmtime)
            with open(path, "rb") as handle:
                data = handle.read()
        except (OSError, ValueError):
            self.send_response(404); self.end_headers(); return
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Disposition", f'attachment; filename="{os.path.basename(path)}"')
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    os.makedirs(KIOSK_DIR, exist_ok=True)
    if machine.helper_waiting():
        threading.Thread(target=machine.update_helper, daemon=True).start()
    threading.Thread(target=background_update_checker, daemon=True).start()
    threading.Thread(target=collect_telemetry, daemon=True).start()
    api_areas.start_servers(KIOSK_DIR)
    server = ThreadingHTTPServer((BIND_HOST, BIND_PORT), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
