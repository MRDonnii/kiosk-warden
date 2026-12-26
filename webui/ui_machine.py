"""Kiosk Warden page "Server": its CSS and script. Appended to the shared assets by server.py.

All text that comes from the machine is put on the page with textContent, never as HTML.
"""
import json

import ui_assets

# Extra Tabler icons for this page; added to the shared set so the menu can use "server" too.
ui_assets.ICONS.update({
    "server": '<path d="M3 7a3 3 0 0 1 3 -3h12a3 3 0 0 1 3 3v2a3 3 0 0 1 -3 3h-12a3 3 0 0 1 -3 -3l0 -2"/><path d="M3 15a3 3 0 0 1 3 -3h12a3 3 0 0 1 3 3v2a3 3 0 0 1 -3 3h-12a3 3 0 0 1 -3 -3l0 -2"/><path d="M7 8l0 .01"/><path d="M7 16l0 .01"/>',
    "apps": '<path d="M4 5a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v4a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1l0 -4"/><path d="M4 15a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v4a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1l0 -4"/><path d="M14 15a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v4a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1l0 -4"/><path d="M14 7l6 0"/><path d="M17 4l0 6"/>',
    "file-text": '<path d="M14 3v4a1 1 0 0 0 1 1h4"/><path d="M17 21h-10a2 2 0 0 1 -2 -2v-14a2 2 0 0 1 2 -2h7l5 5v11a2 2 0 0 1 -2 2"/><path d="M9 9l1 0"/><path d="M9 13l6 0"/><path d="M9 17l6 0"/>',
    "pencil": '<path d="M4 20h4l10.5 -10.5a2.828 2.828 0 1 0 -4 -4l-10.5 10.5v4"/><path d="M13.5 6.5l4 4"/>',
    "usb": '<path d="M10 19a2 2 0 1 0 4 0a2 2 0 1 0 -4 0"/><path d="M12 17v-11.5"/><path d="M7 10v3l5 3"/><path d="M12 14.5l5 -2v-2.5"/><path d="M16 10h2v-2h-2l0 2"/><path d="M6 9a1 1 0 1 0 2 0a1 1 0 1 0 -2 0"/><path d="M10 5.5h4l-2 -2.5l-2 2.5"/>',
    "copy": '<path d="M7 9.667a2.667 2.667 0 0 1 2.667 -2.667h8.666a2.667 2.667 0 0 1 2.667 2.667v8.666a2.667 2.667 0 0 1 -2.667 2.667h-8.666a2.667 2.667 0 0 1 -2.667 -2.667l0 -8.666"/><path d="M4.012 16.737a2.005 2.005 0 0 1 -1.012 -1.737v-10c0 -1.1 .9 -2 2 -2h10c.75 0 1.158 .385 1.5 1"/>',
    "database": '<path d="M4 6a8 3 0 1 0 16 0a8 3 0 1 0 -16 0"/><path d="M4 6v6a8 3 0 0 0 16 0v-6"/><path d="M4 12v6a8 3 0 0 0 16 0v-6"/>',
})
JS_ICONS = ("server", "apps", "file-text", "pencil", "usb", "copy", "database", "plus", "trash", "player-play", "player-stop",
            "rotate-clockwise", "refresh", "external-link", "archive", "arrow-back-up", "download", "dots", "x", "alert-triangle",
            "shield-check", "activity", "lock", "device-desktop", "settings", "check", "plug", "cpu", "info-circle", "package")

CSS = r"""
/* ---------- Server page ---------- */
.srv [hidden] { display: none !important; }
.srv-top { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; margin-bottom: 20px; }
.srv-top > .srv-full { grid-column: 1 / -1; }
.srv-wait { color: var(--dimmed); }
.srv-kpi .val { display: flex; align-items: center; gap: 10px; font-size: 20px; line-height: 1.3; color: var(--bright); white-space: normal; overflow-wrap: anywhere; }
.srv-kpi .val .fd-dot { margin-top: 1px; }
.srv-kpi .val .fd-dot { width: 10px; height: 10px; }
.srv-kpi .sub { white-space: normal; margin-top: 4px; }
.srv-meter { margin-top: 10px; }
.srv .progress-fill.warn { background: var(--fd-warn); } .srv .progress-fill.bad { background: var(--fd-bad); }
.srv-busy .progress-fill { width: 35%; animation: srv-slide 1.4s ease-in-out infinite; }
@keyframes srv-slide { from { transform: translateX(-110%); } to { transform: translateX(300%); } }
@media (prefers-reduced-motion: reduce) { .srv-busy .progress-fill { animation: none; width: 100%; opacity: .5; } }
.srv-jobs { display: flex; flex-direction: column; gap: 10px; }
.srv-bar { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 16px; flex-wrap: wrap; }
.srv-bar .status { margin: 0; flex: 1 1 260px; }
.srv-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 300px), 1fr)); gap: 16px; margin-bottom: 16px; }
.srv-app { display: flex; flex-direction: column; gap: 12px; position: relative; }
.srv-app:has(.fd-menu[data-open]) { z-index: 30; }
.srv-app-head { display: flex; align-items: center; gap: 12px; min-width: 0; }
.srv-app-name { display: flex; flex-direction: column; gap: 1px; min-width: 0; flex: 1; }
.srv-app-name b { color: var(--bright); font-size: 15px; font-weight: 650; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.srv-app-name .xs { font-size: 12px; overflow: hidden; text-overflow: ellipsis; }
.srv-ico { flex: none; width: 40px; height: 40px; border-radius: var(--r-md); display: grid; place-items: center; font-weight: 700; font-size: 18px; color: #fff;
  background: linear-gradient(135deg, hsl(var(--hue, 220) 68% 56%), hsl(calc(var(--hue, 220) + 40) 66% 42%)); box-shadow: inset 0 1px 0 rgba(255,255,255,.25); }
.srv-ico svg.i { width: 20px; height: 20px; }
.srv-ico.plain { color: var(--primary-lc); background: var(--primary-light); box-shadow: none; }
.srv-use { min-height: 18px; font-size: 13px; }
.srv-acts { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; margin-top: auto; }
.srv-app .srv-acts > button, .srv-app .srv-acts > a.btn { padding: 0 12px; gap: 6px; }
.srv-app .srv-acts .srv-more > button { width: 36px; padding: 0; }
.srv-acts .srv-more { margin-left: auto; }
.srv-acts a.btn { height: 36px; font-size: 14px; }
.srv .fd-drop .srv-red { color: var(--red-t); }
.srv .fd-drop button { justify-content: flex-start; }
.srv .fd-drop button:disabled { opacity: .45; cursor: not-allowed; background: transparent; }
.srv-job { display: flex; flex-direction: column; gap: 8px; padding: 10px 12px; border-radius: var(--r-md); background: var(--primary-light); color: var(--primary-lc); }
.srv-job-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; font-size: 13px; }
.srv-job-text span { color: var(--text); overflow-wrap: anywhere; }
.srv .alert { padding: 12px 14px; gap: 12px; }
.srv .alert .row { margin-top: 10px; gap: 8px; }
.srv .alert p { margin: 4px 0 0; color: var(--bright); overflow-wrap: anywhere; }
.srv-empty { grid-column: 1 / -1; display: flex; flex-direction: column; align-items: center; gap: 10px; text-align: center; padding: 36px 16px; }
.srv-empty p { margin: 0; color: var(--dimmed); max-width: 420px; }
.srv-empty .srv-ico { width: 48px; height: 48px; }
.srv fieldset .list-row { flex-wrap: wrap; }
.srv .list-row .grow { flex: 1 1 160px; min-width: 0; }
.srv .list-row .grow b { color: var(--bright); font-weight: 600; overflow-wrap: anywhere; }
.srv .list-row .grow .xs { overflow-wrap: anywhere; }
.srv .list-row .srv-acts { margin-top: 0; }
.srv fieldset .list-row.srv-nowrap { flex-wrap: nowrap; }
.srv-nowrap .grow { flex-basis: 0; }
.srv-app-head + .srv-note { margin-top: 12px; }
.srv input[readonly] { opacity: .7; }
.srv .list-row > svg.i { width: 18px; height: 18px; color: var(--dimmed); flex: none; }
.srv-mono { font-family: var(--mono); font-size: 12px; }
.srv-setup-head { display: flex; gap: 14px; align-items: flex-start; }
.srv-setup-head h2 { margin: 0; font-size: 18px; color: var(--bright); }
.srv-setup-head .status { margin-top: 4px; max-width: 640px; }
.srv-cmd { display: flex; align-items: center; gap: 10px; margin: 16px 0; padding: 8px 8px 8px 14px; border-radius: var(--r-md); background: var(--fd-chip); border: 1px solid var(--fd-border); }
.srv-cmd code { flex: 1; min-width: 0; overflow-wrap: anywhere; color: var(--bright); font: 600 14px/1.5 var(--mono); }
.srv-note { margin: 0 0 16px; }
.srv .kv-grid { margin-bottom: 4px; }
.srv .kv-grid .v { white-space: normal; overflow-wrap: anywhere; }
.srv-disk { padding: 10px 0; border-top: 1px solid var(--fd-border); }
.srv-disk:first-of-type { border-top: 0; }
.srv-disk .row { justify-content: space-between; margin-bottom: 6px; font-size: 14px; }
.srv-disk .row b { color: var(--bright); font-weight: 600; }
.srv-ports { width: 100%; border-collapse: collapse; font-size: 13px; }
.srv-ports td { padding: 7px 4px; border-top: 1px solid var(--fd-border); vertical-align: top; overflow-wrap: anywhere; }
.srv-ports tr:first-child td { border-top: 0; }
.srv-ports td:first-child { width: 90px; font-family: var(--mono); color: var(--bright); white-space: nowrap; }

/* dialogs */
.srv-dlg { width: min(560px, calc(100vw - 24px)); max-width: none; max-height: calc(100dvh - 48px); padding: 0; border: 1px solid var(--fd-border); border-radius: var(--r-lg);
  color: var(--text); background: var(--body); background-image: linear-gradient(var(--fd-card), var(--fd-card)); box-shadow: 0 24px 60px rgba(0,0,0,.35); overflow: hidden; }
.srv-dlg[open] { display: flex; flex-direction: column; }
.srv-dlg.wide { width: min(820px, calc(100vw - 24px)); }
.srv-dlg::backdrop { background: rgba(5, 8, 15, .5); -webkit-backdrop-filter: blur(3px); backdrop-filter: blur(3px); }
.srv-dlg-head { display: flex; align-items: center; gap: 12px; padding: 14px 14px 0 20px; }
.srv-dlg-head h2 { margin: 0; flex: 1; min-width: 0; font-size: 18px; font-weight: 650; color: var(--bright); overflow-wrap: anywhere; }
.srv-dlg-body { padding: 10px 20px 20px; overflow: auto; flex: 1 1 auto; min-height: 0; overscroll-behavior: contain; }
.srv-dlg-body > .status:first-child { margin: 0 0 14px; }
.srv-dlg-foot { display: flex; justify-content: flex-end; gap: 10px; flex-wrap: wrap; padding: 12px 20px calc(12px + env(safe-area-inset-bottom)); border-top: 1px solid var(--fd-border); }
.srv-ask { margin: 4px 0 0; font-size: 15px; line-height: 1.5; color: var(--text); }
.srv .srv-check { margin-top: 16px; font-weight: 600; }
.srv-log { max-height: 56dvh; min-height: 160px; overflow: auto; margin: 0; padding: 12px 14px; border-radius: var(--r-md); background: #0b0d12; color: #d7dde8;
  font: 12px/1.55 var(--mono); white-space: pre-wrap; overflow-wrap: anywhere; }
.srv-cat { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 240px), 1fr)); gap: 10px; }
.srv .srv-cat-item { display: flex; align-items: flex-start; justify-content: flex-start; gap: 12px; height: auto; min-height: 72px; padding: 12px; text-align: start; white-space: normal; line-height: 1.4; font-weight: 400; }
.srv .srv-cat-item > span:last-child { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.srv .srv-cat-item b { color: var(--bright); font-weight: 650; }
.srv .srv-cat-item .badge { align-self: flex-start; }
.srv-form { display: flex; flex-direction: column; gap: 22px; }
.srv-sec h3 { display: flex; align-items: center; gap: 8px; margin: 0 0 2px; font-size: 15px; font-weight: 650; color: var(--bright); }
.srv-sec h3 svg.i { width: 16px; height: 16px; color: var(--dimmed); }
.srv-sec > .status { margin: 0 0 10px; }
.srv label.srv-field { display: flex; flex-direction: column; gap: 4px; margin: 0 0 12px; font-weight: 400; }
.srv-lab { font-size: 13px; font-weight: 600; color: var(--text); }
.srv-field .xs { font-size: 12px; }
.srv-two { display: grid; grid-template-columns: 1fr 1fr; gap: 0 12px; }
.srv-rows { display: flex; flex-direction: column; gap: 8px; margin-bottom: 8px; }
.srv-row { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr) 84px 36px; gap: 8px; align-items: center; }
.srv-row.f { grid-template-columns: minmax(0, 1fr) minmax(0, 1.3fr) auto 36px; }
.srv-row.e { grid-template-columns: minmax(0, 1fr) minmax(0, 1.3fr) 36px; }
.srv .srv-row label { margin: 0; white-space: nowrap; font-size: 13px; }
.srv .srv-row > button.icon-only { width: 36px; padding: 0; }
.srv-arrow { color: var(--dimmed); }
.srv-choices { display: grid; gap: 8px; }
.srv label.srv-choice { display: flex; gap: 12px; align-items: flex-start; margin: 0; padding: 10px 12px; border: 1px solid var(--fd-border); border-radius: var(--r-md); cursor: pointer; font-weight: 400; }
.srv label.srv-choice:has(input:checked) { border-color: var(--primary); background: var(--primary-light); }
.srv-choice input { accent-color: var(--primary); width: 18px; height: 18px; margin: 2px 0 0; flex: none; }
.srv-choice b { display: block; color: var(--bright); font-weight: 600; font-size: 14px; }
.srv-choice span { font-size: 13px; color: var(--dimmed); }
.srv-usb { display: flex; flex-direction: column; gap: 2px; }
.srv .srv-usb label { margin: 6px 0 0; }
.srv-usb small { display: block; color: var(--dimmed); font-family: var(--mono); font-size: 11px; overflow-wrap: anywhere; }
.srv details.srv-adv summary { cursor: pointer; font-weight: 600; color: var(--primary-lc); padding: 4px 0; }
.srv details.srv-adv[open] summary { margin-bottom: 12px; }
.srv-err { margin: 0 0 14px; }
.srv-toast { position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%); z-index: 400; width: max-content; max-width: min(520px, calc(100vw - 32px));
  padding: 11px 16px; border-radius: var(--r-md); background: var(--bright); color: var(--body); font-size: 14px; font-weight: 600; line-height: 1.4; box-shadow: 0 12px 32px rgba(0,0,0,.3); }
.srv-toast.ok { background: var(--fd-ok); color: #fff; } .srv-toast.bad { background: var(--fd-bad); color: #fff; }
.srv-toast[hidden] { display: none; }
@media (max-width: 48em) {
  .srv-top { grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 14px; }
  .srv-top > :first-child { grid-column: 1 / -1; }
  .srv-top .srv-kpi { padding: 12px; }
  .srv-kpi .val { font-size: 17px; }
  .srv .tabs button { padding-inline: 10px; }
  .srv .tabs button svg.i { display: none; }
  .srv-bar > button { width: 100%; }
  .srv-grid { gap: 12px; }
  .srv-dlg, .srv-dlg.wide { width: 100vw; max-height: 94dvh; margin: auto 0 0; border-radius: var(--r-lg) var(--r-lg) 0 0; border-bottom: 0; }
  .srv-two { grid-template-columns: 1fr; }
  .srv-row { grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr) 36px; }
  .srv-row select { grid-column: 1 / 4; }
  .srv-row.f { grid-template-columns: minmax(0, 1fr) 36px; }
  .srv-row.f > input, .srv-row.e > input { grid-column: 1; }
  .srv-row.f > label { grid-column: 1; }
  .srv-row.f > button, .srv-row.e > button { grid-column: 2; grid-row: 1; }
  .srv-row.e { grid-template-columns: minmax(0, 1fr) 36px; }
  .srv-row { padding-bottom: 8px; border-bottom: 1px dashed var(--fd-border); }
  .srv-toast { bottom: calc(84px + env(safe-area-inset-bottom)); }
  .srv-cmd { flex-wrap: wrap; }
}
"""

EN = {
    "De nuværende data gemmes separat. Appen skal være installeret og stoppet.": "Current data will be saved separately. Install and stop the app first.",
    "Hent tilbage": "Recover data", "Jeg vil skifte data": "Replace the current data",
    "Overtagelse kræver et aktuelt signal om, at hovedserveren er nede.": "A recent signal confirming the main server is down is required.",
    "Kopiér": "Copy", "Kopieret": "Copied", "Tjek igen": "Check again",
    "Serverdelen er ikke sat op endnu": "The server part is not set up yet",
    "Serverdelen skal opdateres": "The server part needs an update",
    "Kør denne kommando én gang i en terminal på maskinen. Den spørger om maskinens adgangskode. Resten af Kiosk Warden virker som før.":
        "Run this command once in a terminal on the machine. It asks for the machine's password. The rest of Kiosk Warden works as before.",
    "Maskinen svarer ikke lige nu": "The machine is not answering right now", "Prøv igen": "Try again",
    "Kunne ikke hente nye oplysninger: {0}": "Could not fetch new information: {0}",
    "Tilstand": "Status", "Plads": "Storage", "Reserve": "Standby", "Opgaver": "Tasks",
    "Docker er ikke installeret": "Docker is not installed", "Apps kan først bruges, når Docker er installeret.": "Apps can be used once Docker is installed.",
    "Docker kører ikke": "Docker is not running", "Prøv at genstarte Docker under Tjenester.": "Try restarting Docker under Services.",
    "1 ting kræver opmærksomhed": "1 thing needs attention", "{0} ting kræver opmærksomhed": "{0} things need attention",
    "Alt kører": "Everything is running", "{0} apps · {1} tjenester": "{0} apps · {1} services",
    "{0} ledig": "{0} free", "{0} brugt af {1}": "{0} used of {1}",
    "Næsten fuld. Nye apps og opdateringer venter, til der er over {0} ledig.": "Almost full. New apps and updates wait until more than {0} is free.",
    "Pladsen er ved at slippe op.": "Storage is running low.", "Ukendt": "Unknown",
    "{0} i gang": "{0} running", "Ingen i gang": "None running", "Installation, opdatering og backup vises her.": "Installs, updates and backups show up here.",
    "Reserven svarer ikke": "The standby is not answering", "Reservens tjeneste kører måske ikke. Se under Tjenester.": "The standby service may not be running. See Services.",
    "Reserven har overtaget": "The standby has taken over", "Denne maskine kører i stedet for hovedserveren.": "This machine is running instead of the main server.",
    "Hovedserveren svarer ikke": "The main server is not answering", "Reserven overtager selv, hvis det varer ved.": "The standby takes over by itself if it continues.",
    "Reserven er ikke klar": "The standby is not ready", "Den kan ikke overtage lige nu.": "It cannot take over right now.",
    "Reserven er klar": "The standby is ready", "Seneste kontakt med hovedserveren: {0}": "Last contact with the main server: {0}",
    "Den overtager selv, hvis hovedserveren går ned.": "It takes over by itself if the main server goes down.",
    "Kører": "Running", "Genstarter": "Restarting", "På pause": "Paused", "Stoppet": "Stopped", "Fejlet": "Failed", "Fjernes": "Being removed",
    "Ikke oprettet": "Not created", "Venter som reserve": "Waiting as standby", "Stoppet med fejl": "Stopped with an error", "Starter": "Starting",
    "Starter selv": "Starts by itself", "Startes af dig": "Started by you", "Reserve-app": "Standby app",
    "Installerer": "Installing", "Gemmer ændringer i": "Saving changes to", "Opdaterer": "Updating", "Tager backup af": "Backing up", "Gendanner": "Restoring",
    "Arbejder på": "Working on", "Går i gang…": "Starting…",
    "Installationen": "The install", "Ændringen": "The change", "Opdateringen": "The update", "Backuppen": "The backup", "Gendannelsen": "The restore", "Opgaven": "The task",
    "{0} mislykkedes": "{0} failed", "Den gamle udgave kører videre.": "The old version keeps running.",
    "Vis log": "Show log", "Luk": "Close",
    "Programmer, der kører hver for sig i en lukket boks på maskinen (Docker).": "Programs that each run in their own closed box on the machine (Docker).",
    "Tilføj app": "Add app", "Ingen apps endnu": "No apps yet",
    "Tryk på Tilføj app for at vælge en fra listen.": "Tap Add app to pick one from the list.",
    "Start": "Start", "Stop": "Stop", "Genstart": "Restart", "Mere": "More", "Flere handlinger": "More actions",
    "Opdatér": "Update", "Backup og gendan": "Backup and restore", "Redigér": "Edit", "Fjern": "Remove", "Log for {0}": "Log for {0}",
    "Bruger {0} af processoren og {1} hukommelse": "Uses {0} of the processor and {1} memory",
    "Kører ikke": "Not running", "Starter selv, hvis hovedserveren går ned": "Starts by itself if the main server goes down",
    "Fylder {0}": "Takes up {0}",
    "Stop {0}?": "Stop {0}?", "Appen stopper og starter ikke selv igen, før du trykker Start.": "The app stops and will not start again until you tap Start.",
    "Opdatér {0}?": "Update {0}?",
    "Den nyeste udgave hentes og startes. Appen er væk et øjeblik. Virker den nye udgave ikke, kommer den gamle tilbage af sig selv.":
        "The newest version is fetched and started. The app is gone for a moment. If the new version does not work, the old one comes back by itself.",
    "Fjern {0}?": "Remove {0}?",
    "Appen stoppes og fjernes. Dens data gemmes, så du kan hente dem eller slette dem senere under Gemte data.":
        "The app is stopped and removed. Its data is kept, so you can get it back or delete it later under Saved data.",
    "Ja, fjern appen": "Yes, remove the app",
    "Start reserve-appen {0}?": "Start the standby app {0}?",
    "Den skal normalt kun køre, når hovedserveren er nede. Kører den to steder samtidig, kan de forstyrre hinanden.":
        "It should normally only run when the main server is down. If it runs in two places at once, they can disturb each other.",
    "Start alligevel": "Start anyway", "Jeg ved, at hovedserveren er nede, eller at det er i orden": "I know the main server is down, or that it is fine",
    "{0} er startet.": "{0} has started.", "{0} er stoppet.": "{0} has stopped.", "{0} er genstartet.": "{0} has restarted.",
    "{0} er fjernet. Dens data er gemt.": "{0} has been removed. Its data is kept.",
    "Arbejder…": "Working…", "Startet. Du kan følge med her på siden.": "Started. You can follow along on this page.", "Færdig.": "Done.",
    "Det lykkedes ikke.": "That did not work.",
    "{0} er installeret.": "{0} is installed.", "Ændringerne i {0} er gemt.": "The changes to {0} are saved.", "{0} er opdateret.": "{0} is updated.",
    "Backup af {0} er taget.": "{0} is backed up.", "{0} er gendannet.": "{0} is restored.",
    "{0} mislykkedes. Læs hvorfor på kortet.": "{0} failed. Read why on the card.",
    "Annullér": "Cancel", "Henter…": "Loading…", "Loggen er tom.": "The log is empty.", "Hent igen": "Reload",
    "De seneste linjer, programmet har skrevet. Nyttigt, når noget ikke virker.": "The latest lines the program has written. Useful when something does not work.",
    "Der er ingen backup endnu.": "There is no backup yet.", "Gendan": "Restore", "Gendan {0}?": "Restore {0}?",
    "Appen stoppes et øjeblik, og dens data skiftes ud med backuppen fra {0}. Det, der er sket siden, går tabt.":
        "The app is stopped for a moment and its data is replaced with the backup from {0}. Anything since then is lost.",
    "Ja, gendan backuppen": "Yes, restore the backup", "Backup af {0}": "Backup of {0}", "Installation af {0}": "Install of {0}", "Ændring af {0}": "Change to {0}", "Opdatering af {0}": "Update of {0}", "Gendannelse af {0}": "Restore of {0}",
    "En backup er en kopi af appens data. De 3 nyeste gemmes på maskinen. Appen stopper kort, mens kopien tages.":
        "A backup is a copy of the app's data. The 3 newest are kept on the machine. The app stops briefly while the copy is made.",
    "Tag backup nu": "Back up now",
    "Vælg en færdig app. Den er sat op på forhånd, så du kun skal tage stilling til få ting.": "Pick a ready-made app. It is set up in advance, so you only decide a few things.",
    "Listen er tom.": "The list is empty.", "Installeret": "Installed", "Egen app": "Custom app",
    "Til en app, der ikke står på listen. Du skal kende navnet på dens programpakke.": "For an app that is not on the list. You need to know the name of its program package.",
    "Om appen": "About the app", "Navn": "Name", "Kort navn": "Short name",
    "Bruges i mapper og adresser. Små bogstaver, tal og bindestreg.": "Used in folders and addresses. Lowercase letters, digits and hyphens.",
    "Programpakke (Docker-image)": "Program package (Docker image)", "Fx ghcr.io/navn/app:1.2. Spørg den, der laver appen, hvis du er i tvivl.": "E.g. ghcr.io/name/app:1.2. Ask whoever makes the app if in doubt.",
    "Programpakke: {0}": "Program package: {0}",
    "Hvornår skal den køre?": "When should it run?", "Altid": "Always", "Starter selv, også efter maskinen har været slukket.": "Starts by itself, also after the machine was switched off.",
    "Kun når jeg starter den": "Only when I start it", "Kører kun, når du trykker Start.": "Only runs when you tap Start.",
    "Som reserve": "As standby", "Står klar og startes kun, når hovedserveren er nede.": "Stands ready and is only started when the main server is down.",
    "Adgang udefra (porte)": "Access from outside (ports)",
    "En port er det nummer, appen kan nås på, fx 8123. To apps kan ikke bruge samme nummer.": "A port is the number the app can be reached on, e.g. 8123. Two apps cannot use the same number.",
    "Appen bruger maskinens netværk direkte, så der skal ikke vælges porte.": "The app uses the machine's network directly, so no ports need to be chosen.",
    "På maskinen": "On the machine", "I appen": "In the app", "Port på maskinen": "Port on the machine", "Port i appen": "Port in the app",
    "Tilføj port": "Add port", "Fjern linjen": "Remove line",
    "Mapper til data": "Data folders", "Gemmes på maskinen under /srv/kiosk-apps/{0}/ og kommer med i backup.": "Kept on the machine under /srv/kiosk-apps/{0}/ and included in backups.",
    "Navn, fx data": "Name, e.g. data", "Sti i appen, fx /data": "Path in the app, e.g. /data", "Kun læse": "Read only", "Tilføj mappe": "Add folder",
    "Indstillinger": "Settings", "Værdier appen skal have, fx en tidszone eller en adgangskode.": "Values the app needs, e.g. a time zone or a password.",
    "Gemt – lad stå tomt for at beholde": "Saved – leave empty to keep", "Værdi": "Value", "Tilføj indstilling": "Add setting",
    "USB-enheder": "USB devices", "Vælg de enheder, appen må bruge, fx en Zigbee-stick.": "Pick the devices the app may use, e.g. a Zigbee stick.",
    "Ingen USB-enheder fundet.": "No USB devices found.", "Grafikkort (hurtigere video)": "Graphics (faster video)", "ikke tilsluttet nu": "not connected now",
    "Kunne ikke hente listen over enheder.": "Could not fetch the list of devices.",
    "Avanceret": "Advanced", "Netværk": "Network", "Eget netværk (anbefalet)": "Own network (recommended)", "Samme netværk som maskinen": "Same network as the machine",
    "Største hukommelse (MB)": "Maximum memory (MB)", "Tomt = ingen grænse.": "Empty = no limit.",
    "Port til appens webside": "Port of the app's web page", "Bruges af knappen WebUI.": "Used by the WebUI button.",
    "Sti på websiden": "Path on the web page", "Kør som bruger": "Run as user", "Fx 1000:1000. Tomt = appens eget valg.": "E.g. 1000:1000. Empty = the app's own choice.",
    "Rækkefølge": "Order", "Lavest starter først.": "Lowest starts first.",
    "Installér": "Install", "Gem ændringer": "Save changes", "Gemmer…": "Saving…", "Redigér {0}": "Edit {0}",
    "Skriv et navn.": "Enter a name.", "Det korte navn må kun have små bogstaver, tal og bindestreg (2–31 tegn).": "The short name may only contain lowercase letters, digits and hyphens (2–31 characters).",
    "Der findes allerede en app med det korte navn.": "An app with that short name already exists.",
    "Skriv navnet på programpakken.": "Enter the name of the program package.", "Navnet på programpakken ser forkert ud.": "The program package name looks wrong.",
    "Porte skal være tal fra 1 til 65535.": "Ports must be numbers from 1 to 65535.", "Port {0} er valgt to gange.": "Port {0} is chosen twice.",
    "Mappenavne må kun have bogstaver, tal, punktum og bindestreg.": "Folder names may only contain letters, digits, dots and hyphens.",
    "Stien i appen skal starte med /.": "The path in the app must start with /.",
    "Navne på indstillinger må kun have bogstaver, tal og _.": "Setting names may only contain letters, digits and _.",
    "{0} bliver installeret. Du kan følge med på kortet.": "{0} is being installed. You can follow along on the card.",
    "Ændringerne gemmes. Du kan følge med på kortet.": "The changes are being saved. You can follow along on the card.",
    "Serverdelen opdaterer sig selv": "The server part is updating itself", "Det tager under et minut. Siden kommer frem af sig selv.": "It takes less than a minute. The page appears by itself.",
    "Serverdelen opdaterer sig selv.": "The server part is updating itself.",
    "Start ikke selv": "Do not start by itself", "Start selv med maskinen": "Start with the machine", "Opsætning": "Setup",
    "{0} starter nu selv med maskinen.": "{0} now starts with the machine.", "{0} starter ikke længere selv.": "{0} no longer starts by itself.",
    "Den var på maskinen i forvejen. Du kan styre den her, men dens opsætning ændres og opdateres dér, hvor den blev lavet.":
        "It was already on the machine. You can manage it here, but its setup is changed and updated where it was made.",
    "Uden Docker": "Without Docker", "Kører direkte på maskinen": "Runs straight on the machine",
    "Programpakke": "Program package", "Siden": "Since", "Porte": "Ports", "Mapper": "Folders", "Ingen mapper.": "No folders.",
    "Låst": "Locked", "Styres af en anden tjeneste": "Managed by another service",
    "Gemte data": "Saved data", "Når en app fjernes, gemmes dens data her, indtil du sletter dem.": "When an app is removed, its data is kept here until you delete it.",
    "Slet for altid": "Delete for good", "Slet {0} for altid?": "Delete {0} for good?", "Dataene kan ikke hentes tilbage bagefter.": "The data cannot be recovered afterwards.",
    "Ja, slet dataene": "Yes, delete the data", "Dataene er slettet.": "The data is deleted.",
    "Maskinens tjenester": "Machine services", "Programmer, der kører i baggrunden på selve maskinen.": "Programs that run in the background on the machine itself.",
    "Skærmens tjenester": "Screen services", "Programmer, der styrer skærmen, browseren og Kiosk Warden.": "Programs that run the screen, the browser and Kiosk Warden.",
    "Ingen tjenester at vise.": "No services to show.",
    "Genstart {0}?": "Restart {0}?", "Det, der bruger tjenesten, er væk et øjeblik.": "Anything that uses the service is gone for a moment.",
    "Det, der bruger tjenesten, holder op med at virke, indtil du starter den igen.": "Anything that uses the service stops working until you start it again.",
    "{0} er færdig.": "{0} is done.",
    "Reserven står klar på denne maskine og overtager selv, hvis hovedserveren går ned.": "The standby is ready on this machine and takes over by itself if the main server goes down.",
    "Hovedserveren": "Main server", "Svarer": "Answering", "Svarer ikke": "Not answering", "Seneste kontakt": "Last contact",
    "Klar til at overtage": "Ready to take over", "Ja": "Yes", "Nej": "No", "Lige nu": "Right now", "Venter på": "Waiting for",
    "Overtag nu": "Take over now", "Overtag fra hovedserveren?": "Take over from the main server?",
    "Denne maskine begynder at køre i stedet for hovedserveren. Gør det kun, hvis hovedserveren er nede.":
        "This machine starts running instead of the main server. Only do this if the main server is down.",
    "Ja, hovedserveren er nede": "Yes, the main server is down",
    "Giv tilbage til hovedserveren": "Hand back to the main server", "Giv tilbage til hovedserveren?": "Hand back to the main server?",
    "Reserven stopper, og hovedserveren kører videre. Gør det, når hovedserveren kører igen.": "The standby stops and the main server carries on. Do this when the main server is running again.",
    "Giv tilbage": "Hand back", "Reserven har fået besked.": "The standby has been told.",
    "Apps, der starter ved overtagelse": "Apps that start on takeover",
    "Maskinen": "The machine", "System": "System", "Kerne": "Kernel", "Serverdelen": "Server part", "Version {0}": "Version {0}",
    "Diske": "Disks", "{0} ledig af {1}": "{0} free of {1}",
    "Porte i brug": "Ports in use", "Numrene, som programmer på maskinen bruges på lige nu.": "The numbers that programs on the machine use right now.",
    "Ingen porte i brug.": "No ports in use.",
    "Oprydning": "Clean-up", "Fjerner gamle programpakker, som ingen app bruger mere. Det giver plads.": "Removes old program packages that no app uses any more. That frees up space.",
    "Ryd op i gamle programpakker": "Clean up old program packages", "Ryd op nu?": "Clean up now?",
    "Programpakker, som ingen app bruger, slettes. De hentes igen, hvis de skal bruges.": "Program packages no app uses are deleted. They are fetched again if needed.",
    "Ryd op": "Clean up", "Der er ryddet op.": "Clean-up done.",
    "Seneste opgaver": "Recent tasks", "Ingen opgaver endnu.": "No tasks yet.", "Færdig": "Done", "I gang": "Running",
    "Hent oplysninger igen": "Fetch again", "Henter oplysninger om maskinen…": "Fetching machine information…",
    "Siden er for gammel. Genindlæs siden og prøv igen.": "The page is out of date. Reload the page and try again.",
    "Du er blevet logget ud. Genindlæs siden for at logge ind igen.": "You have been signed out. Reload the page to sign in again.",
    "Kiosk Warden gav et svar, siden ikke forstår.": "Kiosk Warden gave an answer the page does not understand.",
    "Kunne ikke få forbindelse til Kiosk Warden. Prøv igen om lidt.": "Could not connect to Kiosk Warden. Try again shortly.",
    "Apps": "Apps",
    # Answers from the root helper and machine.py
    "Serverdelen er ikke sat op endnu.": "The server part is not set up yet.", "Maskinen svarede ikke i tide. Prøv igen om lidt.": "The machine did not answer in time. Try again shortly.",
    "Maskinen gav et svar, siden ikke forstår.": "The machine gave an answer the page does not understand.", "Ukendt handling.": "Unknown action.", "Ukendt app.": "Unknown app.",
    "Loggen findes ikke.": "The log does not exist.", "Tjenesten må ikke stoppes herfra.": "The service may not be stopped from here.",
    "Containeren er låst, fordi en anden tjeneste styrer den": "The container is locked because another service manages it",
    "Reserven svarer ikke": "The standby is not answering",
}

JS = r"""
// Kiosk Warden page "Server". Builds everything with DOM calls; text from the machine only ever goes in as textContent.
(function () {
  'use strict';
  var root = document.getElementById('srv');
  if (!root) return;
  var EN = document.documentElement.lang === 'en';
  var DICT = @@DICT@@;
  var ICONS = @@ICONS@@;
  var LOCALE = EN ? 'en-GB' : 'da-DK';
  var S = {d: null, err: '', stats: {}, hw: null, hwAt: 0, cat: null, timer: 0, statTimer: 0, busy: false, again: false, was: {}};
  var seen = {};
  try { seen = JSON.parse(localStorage.getItem('kw-srv-seen') || '{}') || {}; } catch (_) { seen = {}; }

  function t(s) {
    var out = (EN && DICT[s]) || s;
    for (var i = 1; i < arguments.length; i++) out = out.split('{' + (i - 1) + '}').join(String(arguments[i]));
    return out;
  }
  function tm(s) { return s == null ? '' : ((EN && DICT[String(s)]) || String(s)); }
  function add(el, kid) {
    if (kid == null || kid === false) return;
    if (Array.isArray(kid)) { kid.forEach(function (k) { add(el, k); }); return; }
    el.appendChild(typeof kid === 'object' ? kid : document.createTextNode(String(kid)));
  }
  function h(tag, props) {
    var el = document.createElement(tag);
    Object.keys(props || {}).forEach(function (k) {
      var v = props[k];
      if (v == null || v === false) return;
      if (k === 'class') el.className = v;
      else if (k.slice(0, 2) === 'on') el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? '' : v);
    });
    for (var i = 2; i < arguments.length; i++) add(el, arguments[i]);
    return el;
  }
  function ico(name) {
    var s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    s.setAttribute('class', 'i'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true');
    s.innerHTML = ICONS[name] || '';  // fixed icon shapes from this file, never machine text
    return s;
  }
  function btn(label, icon, onclick, cls, extra) {
    return h('button', Object.assign({type: 'button', class: cls || null, onclick: onclick || null}, extra || {}), icon ? ico(icon) : null, label);
  }
  function iconBtn(label, icon, onclick) { return btn('', icon, onclick, 'subtle icon-only', {'aria-label': label, title: label}); }
  function list(v) { return Array.isArray(v) ? v : []; }
  function enc(v) { return encodeURIComponent(String(v)); }
  function num(v, digits) { return Number(v).toLocaleString(LOCALE, {maximumFractionDigits: digits == null ? 1 : digits}); }
  function gb(v) {
    v = Number(v);
    if (v == null || !isFinite(v) || v < 0) return '—';
    if (v > 1e5) v /= 1e9;
    return v >= 1000 ? num(v / 1000, 1) + ' TB' : num(v, v >= 100 ? 0 : 1) + ' GB';
  }
  function bytes(v) {
    var n = Number(v);
    if (!isFinite(n)) return String(v || '');
    return n >= 1e9 ? num(n / 1e9, 1) + ' GB' : n >= 1e6 ? num(n / 1e6, 0) + ' MB' : num(n / 1e3, 0) + ' KB';
  }
  function stamp(v) {
    if (v == null || v === '') return null;
    var n = Number(v), d = isFinite(n) ? new Date(n < 1e12 ? n * 1000 : n) : new Date(String(v));
    return isNaN(d.getTime()) ? null : d;
  }
  function when(v) { var d = stamp(v); return d ? d.toLocaleString(LOCALE, {dateStyle: 'short', timeStyle: 'short'}) : String(v || ''); }
  function sig(v) { return JSON.stringify(v === undefined ? null : v); }
  function panel(id) { return document.getElementById(id); }
  function shown(id) { var p = panel(id); return p && !p.hidden; }

  // Replace a region only when its data changed, so open menus, focus and scroll stay put.
  function region(el, key, build) {
    if (el.dataset.sig === key) return;
    el.dataset.sig = key;
    el.replaceChildren();
    add(el, build());
  }
  // Keyed children: only changed items are rebuilt, the rest keep their DOM.
  function keyed(box, items) {
    var old = {};
    Array.prototype.forEach.call(box.children, function (c) { old[c.dataset.key] = c; });
    var prev = null;
    items.forEach(function (it) {
      var el = old[it.key];
      delete old[it.key];
      if (!el || el.dataset.sig !== it.sig) {
        var fresh = it.build();
        fresh.dataset.key = it.key; fresh.dataset.sig = it.sig;
        if (el) el.replaceWith(fresh);
        el = fresh;
      }
      var want = prev ? prev.nextSibling : box.firstChild;
      if (want !== el) box.insertBefore(el, want);
      prev = el;
    });
    Object.keys(old).forEach(function (k) { old[k].remove(); });
  }

  // ---------- talking to Kiosk Warden ----------
  function api(path, body) {
    var opt = {cache: 'no-store', credentials: 'same-origin', headers: {}};
    if (body) {
      var meta = document.querySelector('meta[name="warden-csrf"]');
      opt.method = 'POST';
      opt.headers['Content-Type'] = 'application/json';
      opt.headers['X-Warden-CSRF'] = meta ? meta.content : '';
      opt.body = JSON.stringify(body);
    }
    return fetch(path, opt).then(function (r) {
      if (r.status === 403) throw new Error(t('Siden er for gammel. Genindlæs siden og prøv igen.'));
      return r.json().catch(function () {
        throw new Error(r.redirected ? t('Du er blevet logget ud. Genindlæs siden for at logge ind igen.') : t('Kiosk Warden gav et svar, siden ikke forstår.'));
      });
    }, function () { throw new Error(t('Kunne ikke få forbindelse til Kiosk Warden. Prøv igen om lidt.')); });
  }
  function act(body) {
    return api('/api/server/action', body).then(function (r) {
      if (!r || !r.ok) throw new Error(tm(r && r.error) || t('Det lykkedes ikke.'));
      return r;
    });
  }
  function run(body, okText) {
    toast(t('Arbejder…'));
    return act(body).then(function (r) {
      if (Array.isArray(r.failed) && r.failed.length) {
        toast(r.failed.map(function(x){return (x.id || x.image || '') + ' · ' + (x.error || t('Fejlet'));}).join(', '),'bad');
        refresh(); return r;
      }
      toast(r.job ? t('Startet. Du kan følge med her på siden.') : (okText || t('Færdig.')), 'ok');
      refresh();
      return r;
    }, function (e) { toast(e.message, 'bad'); refresh(); return null; });
  }

  var toastEl = null, toastTimer = 0;
  function toast(text, kind) {
    if (!toastEl) { toastEl = h('div', {class: 'srv-toast', role: 'status', 'aria-live': 'polite'}); root.appendChild(toastEl); }
    toastEl.className = 'srv-toast' + (kind ? ' ' + kind : '');
    toastEl.textContent = text;
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toastEl.hidden = true; }, kind === 'bad' ? 9000 : 4000);
  }
  function copy(text, button) {
    var done = function () { var old = button.lastChild.textContent; button.lastChild.textContent = t('Kopieret'); setTimeout(function () { button.lastChild.textContent = old; }, 1800); };
    if (navigator.clipboard && window.isSecureContext) { navigator.clipboard.writeText(text).then(done, function () {}); return; }
    var area = h('textarea', {readonly: true, style: 'position:fixed;opacity:0'});
    area.value = text; document.body.appendChild(area); area.select();
    try { document.execCommand('copy'); done(); } catch (_) {}
    area.remove();
  }

  // ---------- dialogs ----------
  function dialog(title, body, foot, opts) {
    opts = opts || {};
    var dlg = h('dialog', {class: 'srv-dlg' + (opts.wide ? ' wide' : ''), 'aria-label': title});
    var close = function () { if (dlg.open) dlg.close(); };
    add(dlg, [
      h('div', {class: 'srv-dlg-head'}, h('h2', null, title), iconBtn(t('Luk'), 'x', close)),
      h('div', {class: 'srv-dlg-body'}, body),
      foot ? h('div', {class: 'srv-dlg-foot'}, foot) : null
    ]);
    dlg.addEventListener('close', function () { dlg.remove(); });
    if (opts.light) dlg.addEventListener('click', function (e) { if (e.target === dlg) close(); });
    root.appendChild(dlg);
    dlg.showModal();
    return {el: dlg, close: close, body: dlg.querySelector('.srv-dlg-body')};
  }
  function ask(o) {
    return new Promise(function (resolve) {
      var answered = false, d;
      var check = o.check ? h('input', {type: 'checkbox'}) : null;
      var ok = btn(o.ok, null, function () { answered = true; d.close(); resolve(true); }, o.plain ? 'primary' : 'danger', {disabled: !!check});
      if (check) check.addEventListener('change', function () { ok.disabled = !check.checked; });
      d = dialog(o.title, [h('p', {class: 'srv-ask'}, o.text), check ? h('label', {class: 'srv-check'}, check, o.check) : null],
        [btn(t('Annullér'), null, function () { d.close(); }), ok], {light: true});
      d.el.addEventListener('close', function () { if (!answered) resolve(false); });
    });
  }
  function openLog(title, kind, name) {
    var pre = h('pre', {class: 'srv-log', tabindex: '0'}, t('Henter…'));
    var load = function () {
      api('/api/server/log?kind=' + enc(kind) + '&name=' + enc(name)).then(function (r) {
        pre.textContent = r.ok ? (r.log || t('Loggen er tom.')) : tm(r.error);
        pre.scrollTop = pre.scrollHeight;
      }, function (e) { pre.textContent = e.message; });
    };
    dialog(title, [h('p', {class: 'status'}, t('De seneste linjer, programmet har skrevet. Nyttigt, når noget ikke virker.')), pre],
      [btn(t('Hent igen'), 'refresh', load)], {wide: true, light: true});
    load();
  }

  // ---------- words for states ----------
  var STATE = {running: ['Kører', 'ok'], restarting: ['Genstarter', 'warn'], paused: ['På pause', 'warn'], exited: ['Stoppet', 'off'],
               created: ['Stoppet', 'off'], dead: ['Fejlet', 'bad'], removing: ['Fjernes', 'warn']};
  var BADGE = {ok: 'b-ok', warn: 'b-warn', bad: 'b-bad', off: 'b-gray'};
  var MODE = {always: 'Starter selv', manual: 'Startes af dig', standby: 'Reserve-app'};
  var DOING = {install: 'Installerer', edit: 'Gemmer ændringer i', update: 'Opdaterer', backup: 'Tager backup af', restore: 'Gendanner'};
  var NOUN = {install: 'Installationen', edit: 'Ændringen', update: 'Opdateringen', backup: 'Backuppen', restore: 'Gendannelsen'};
  var TASK = {install: 'Installation af {0}', edit: 'Ændring af {0}', update: 'Opdatering af {0}', backup: 'Backup af {0}', restore: 'Gendannelse af {0}'};
  var DONE_JOB = {install: '{0} er installeret.', edit: 'Ændringerne i {0} er gemt.', update: '{0} er opdateret.', backup: 'Backup af {0} er taget.', restore: '{0} er gendannet.'};

  function appState(a) {
    var s = STATE[a.state] || [a.state ? 'Ukendt' : 'Ikke oprettet', 'off'];
    var code = /\((\d+)\)/.exec(String(a.status || ''));
    if (a.state === 'exited' && code && ['0', '137', '143'].indexOf(code[1]) < 0) return ['Stoppet med fejl', 'bad'];
    if (a.mode === 'standby' && s[1] === 'off') return ['Venter som reserve', 'off'];
    if (a.mode === 'always' && s[1] === 'off' && a.state) return ['Stoppet', 'warn'];
    return s;
  }
  function svcState(s) {
    if (s.active === 'active') return ['Kører', 'ok'];
    if (s.active === 'failed') return ['Fejlet', 'bad'];
    if (/activating|reloading|deactivating/.test(s.active || '')) return ['Starter', 'warn'];
    return ['Stoppet', 'off'];
  }
  function badge(st) { return h('span', {class: 'badge ' + BADGE[st[1]]}, t(st[0])); }
  function apps() { return S.d && S.d.ok ? list(S.d.apps) : []; }
  function appName(id) { var a = apps().filter(function (x) { return x.id === id; })[0]; return a ? (a.name || a.id) : String(id || ''); }
  function jobs() { return S.d && S.d.ok ? list(S.d.jobs) : []; }
  function newest(js) { return js.slice().sort(function (a, b) { return ((stamp(b.started) || 0) - (stamp(a.started) || 0)); })[0] || null; }
  function jobFor(id) { return newest(jobs().filter(function (j) { return j.app === id && (j.state === 'running' || (j.state === 'failed' && !seen[j.id])); })); }
  function busyJobs() { return jobs().filter(function (j) { return j.state === 'running'; }); }
  function containerOf(a) {
    if (a.app === null) return a.name;
    var c = list(S.d && S.d.docker && S.d.docker.items).filter(function (i) { return i.app === a.id; })[0];
    return c ? c.name : a.id;
  }
  function webUrl(a) {
    var port = parseInt(a.web_port, 10), path = String(a.web_path || '/');
    if (!(port > 0 && port < 65536)) return null;
    if (!/^\/[^\s]*$/.test(path)) path = '/';
    return (a.web_https ? 'https:' : location.protocol) + '//' + location.hostname + ':' + port + path;
  }
  function webBtn(url) {
    return url ? h('a', {class: 'btn light', href: url, target: '_blank', rel: 'noopener'}, ico('external-link'), 'WebUI') : null;
  }
  // The icon opens the row's menu.
  function iconMenu(a, acts, name) {
    return h('button', {type: 'button', class: 'srv-ico-btn', 'aria-label': t('Flere handlinger') + ' · ' + name,
      onclick: function (e) { e.stopPropagation(); acts.querySelector('[data-menu-toggle]').click(); }}, appIcon(a));
  }
  function appIcon(a) {
    var s = String(a.name || a.id || '?'), hue = 0;
    for (var i = 0; i < s.length; i++) hue = (hue * 31 + s.charCodeAt(i)) % 360;
    return h('span', {class: 'srv-ico', style: '--hue:' + hue, 'aria-hidden': 'true'}, s.trim().charAt(0).toUpperCase());
  }
  function seeJob(j) { seen[j.id] = 1; try { localStorage.setItem('kw-srv-seen', JSON.stringify(seen)); } catch (_) {} renderAll(); }

  function jobBox(j, name) {
    if (j.state === 'running') {
      return h('div', {class: 'srv-job'},
        h('div', {class: 'srv-job-text'}, h('b', null, t(DOING[j.what] || 'Arbejder på') + ' ' + name), h('span', null, tm(j.step) || t('Går i gang…'))),
        h('div', {class: 'progress-track srv-busy', role: 'progressbar', 'aria-label': t(DOING[j.what] || 'Arbejder på') + ' ' + name}, h('div', {class: 'progress-fill'})));
    }
    return h('div', {class: 'alert bad', role: 'alert'}, ico('alert-triangle'),
      h('div', null, h('b', null, t('{0} mislykkedes', t(NOUN[j.what] || 'Opgaven'))),
        h('p', null, tm(j.error) || tm(j.step)),
        (j.what === 'update' || j.what === 'edit') ? h('p', null, t('Den gamle udgave kører videre.')) : null,
        h('div', {class: 'row'}, btn(t('Vis log'), 'file-text', function () { openLog(t('Log for {0}', name), 'job', j.id); }, 'light'),
          btn(t('Luk'), null, function () { seeJob(j); }, 'subtle'))));
  }

  // ---------- top: status and storage ----------
  function setTabs(on) {
    var bar = root.querySelector('[data-tabs="server"]');
    bar.hidden = !on;
    bar.querySelectorAll('[role=tab]').forEach(function (b) {
      var p = panel(b.getAttribute('aria-controls'));
      if (p) p.hidden = !on || b.getAttribute('aria-selected') !== 'true';
    });
  }
  function kpi(label, icon, dot, value, sub, extra) {
    return h('div', {class: 'paper kpi srv-kpi'}, h('div', {class: 'lbl'}, ico(icon), label),
      h('div', {class: 'val'}, dot ? h('span', {class: 'fd-dot c-' + dot}) : null, value), extra || null, sub ? h('div', {class: 'sub'}, sub) : null);
  }
  function standbyInfo(sb) {
    if (!sb.ok) return {title: t('Reserven svarer ikke'), cls: 'bad', sub: t('Reservens tjeneste kører måske ikke. Se under Tjenester.')};
    if (/^(active|aktiv|overtaget|takeover|primary)$/i.test(String(sb.mode || ''))) return {title: t('Reserven har overtaget'), cls: 'warn', sub: t('Denne maskine kører i stedet for hovedserveren.'), active: true};
    if (sb.online === false || sb.main === false) return {title: t('Hovedserveren svarer ikke'), cls: 'warn', sub: t('Reserven overtager selv, hvis det varer ved.')};
    if (sb.ready === false) return {title: t('Reserven er ikke klar'), cls: 'warn', sub: tm(sb.error) || t('Den kan ikke overtage lige nu.')};
    return {title: t('Reserven er klar'), cls: 'ok', sub: sb.last_ok ? t('Seneste kontakt med hovedserveren: {0}', when(sb.last_ok)) : t('Den overtager selv, hvis hovedserveren går ned.')};
  }
  function health(d) {
    var dock = d.docker || {};
    if (dock.installed === false) return ['bad', t('Docker er ikke installeret'), t('Apps kan først bruges, når Docker er installeret.')];
    if (!dock.ok) return ['bad', t('Docker kører ikke'), t('Prøv at genstarte Docker under Tjenester.')];
    var bad = apps().filter(function (a) { var s = appState(a); return s[1] === 'bad' || (s[1] === 'warn' && a.mode === 'always'); }).map(function (a) { return a.name || a.id; });
    others().forEach(function (c) { if (!c.locked && containerState(c)[1] !== 'ok' && containerState(c)[1] !== 'off') bad.push(c.name); });
    list(d.services).concat(list(d.user_services)).forEach(function (s) { if (s.active === 'failed') bad.push(s.name || s.unit); });
    if (bad.length) return ['warn', bad.length === 1 ? t('1 ting kræver opmærksomhed') : t('{0} ting kræver opmærksomhed', bad.length), bad.join(', ')];
    return ['ok', t('Alt kører'), t('{0} apps · {1} tjenester', apps().length + others().length, list(d.services).length + list(d.user_services).length)];
  }
  function renderTop() {
    var top = panel('srv-top'), d = S.d;
    if (!d) {
      if (S.err) region(top, 'err:' + S.err, function () { return errorCard(S.err); });
      return;
    }
    if (!d.ok && d.setup) {
      setTabs(false);
      var cmd = d.setup;
      region(top, 'setup:' + d.reason + cmd, function () {
        return h('div', {class: 'paper srv-full'},
          h('div', {class: 'srv-setup-head'}, h('span', {class: 'ticon t-blue'}, ico('server')),
            h('div', null, h('h2', null, d.reason === 'old' ? t('Serverdelen skal opdateres') : t('Serverdelen er ikke sat op endnu')),
              h('p', {class: 'status'}, t('Kør denne kommando én gang i en terminal på maskinen. Den spørger om maskinens adgangskode. Resten af Kiosk Warden virker som før.')))),
          h('div', {class: 'srv-cmd'}, h('code', null, cmd), btn(t('Kopiér'), 'copy', function (e) { copy(cmd, e.currentTarget); }, 'light')),
          h('div', {class: 'row'}, btn(t('Tjek igen'), 'refresh', refresh)));
      });
      return;
    }
    if (d.updating) {
      setTabs(false);
      region(top, 'updating', function () {
        return h('div', {class: 'paper srv-full'}, h('div', {class: 'srv-setup-head'}, h('span', {class: 'ticon t-blue'}, ico('refresh')),
          h('div', null, h('h2', null, t('Serverdelen opdaterer sig selv')), h('p', {class: 'status'}, t('Det tager under et minut. Siden kommer frem af sig selv.')))));
      });
      return;
    }
    if (!d.ok) { setTabs(false); region(top, 'err:' + d.error, function () { return errorCard(tm(d.error)); }); return; }
    setTabs(true);
    var hl = health(d), disk = d.disk || {}, run = busyJobs();
    var free = disk.free, total = disk.total, min = disk.min_free || 5e9;
    var used = total ? Math.max(0, Math.min(100, 100 - free / total * 100)) : 0;
    var level = free == null ? 'off' : free < min ? 'bad' : free < min * 2 ? 'warn' : 'ok';
    var strip = shown('srv-apps') ? [] : run;
    var key = sig([hl, disk, d.standby, run.map(function (j) { return [j.id, j.step]; }), strip.length, S.err]);
    region(top, key, function () {
      var third;
      if (d.standby) {
        var sb = standbyInfo(d.standby);
        third = kpi(t('Reserve'), 'shield-check', sb.cls, sb.title, sb.sub);
      } else {
        third = kpi(t('Opgaver'), 'activity', run.length ? 'pri' : 'off', run.length ? t('{0} i gang', run.length) : t('Ingen i gang'), t('Installation, opdatering og backup vises her.'));
      }
      return [
        kpi(t('Tilstand'), 'activity', hl[0], hl[1], hl[2]),
        kpi(t('Plads'), 'database', level, free == null ? t('Ukendt') : t('{0} ledig', gb(free)),
          level === 'bad' ? t('Næsten fuld. Nye apps og opdateringer venter, til der er over {0} ledig.', gb(min)) : total ? t('{0} brugt af {1}', gb(total - free), gb(total)) : '',
          total ? h('div', {class: 'progress-track srv-meter', role: 'meter', 'aria-valuenow': Math.round(used), 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-label': t('Plads')},
            h('div', {class: 'progress-fill' + (level === 'ok' ? '' : ' ' + level), style: 'width:' + used.toFixed(1) + '%'})) : null),
        third,
        strip.length ? h('div', {class: 'srv-full srv-jobs'}, strip.map(function (j) { return jobBox(j, appName(j.app)); })) : null,
        S.err ? h('div', {class: 'srv-full alert warn'}, ico('alert-triangle'), h('div', null, t('Kunne ikke hente nye oplysninger: {0}', S.err))) : null
      ];
    });
  }
  function errorCard(text) {
    return h('div', {class: 'alert bad srv-full', role: 'alert'}, ico('alert-triangle'),
      h('div', null, h('b', null, t('Maskinen svarer ikke lige nu')), h('p', null, text), h('div', {class: 'row'}, btn(t('Prøv igen'), 'refresh', refresh, 'light'))));
  }

  // ---------- apps ----------
  function useText(a) {
    if (a.state !== 'running') return a.mode === 'standby' ? t('Starter selv, hvis hovedserveren går ned') : t('Kører ikke');
    var s = S.stats[containerOf(a)], parts = [];
    if (s && typeof s === 'object') {
      var cpu = parseFloat(String(s.cpu || '').replace(',', '.'));
      var mem = String(s.memory || '').replace(/([0-9.]+)\s*([KMGT])iB/i, function (_, n, u) { return num(parseFloat(n), u.toUpperCase() === 'K' ? 0 : 1) + ' ' + u.toUpperCase() + 'B'; });
      if (isFinite(cpu)) parts.push(t('Bruger {0} af processoren og {1} hukommelse', num(cpu, 1) + ' %', mem || '—'));
    }
    if (a.size != null && a.size !== '') parts.push(t('Fylder {0}', typeof a.size === 'number' ? bytes(a.size) : String(a.size)));
    return parts.join(' · ') || t('Kører');
  }
  function moreMenu(items, busy) {
    var drop = h('div', {class: 'fd-drop', role: 'menu'});
    items.forEach(function (it) {
      if (!it) { drop.appendChild(h('hr')); return; }
      drop.appendChild(btn(t(it[0]), it[1], it[2], it[3] || null, {role: 'menuitem', disabled: busy && !it[4]}));
    });
    return h('div', {class: 'fd-menu end srv-more'},
      btn('', 'dots', null, 'subtle', {'data-menu-toggle': true, 'aria-haspopup': 'menu', 'aria-expanded': 'false', 'aria-label': t('Flere handlinger'), title: t('Flere handlinger')}), drop);
  }
  function appCard(a, dockOk) {
    var st = appState(a), job = jobFor(a.id), busy = !!(job && job.state === 'running') || !dockOk;
    var on = a.state === 'running' || a.state === 'restarting', name = a.name || a.id, url = webUrl(a);
    var blocked = a.mode === 'standby' && S.d.main_down !== true;
    var acts = h('div', {class: 'srv-acts'},
      on ? webBtn(url) : null,
      on ? btn(t('Stop'), 'player-stop', function () { appVerb(a, 'stop'); }, null, {disabled: busy})
         : btn(t('Start'), 'player-play', function () { appVerb(a, 'start'); }, 'primary', {disabled: busy || blocked}),
      on ? btn(t('Genstart'), 'rotate-clockwise', function () { appVerb(a, 'restart'); }, null, {disabled: busy || blocked}) : null,
      moreMenu([
        ['Opdatér', 'download', function () { appVerb(a, 'update'); }],
        ['Backup og gendan', 'archive', function () { openBackups(a); }],
        ['Vis log', 'file-text', function () { openLog(t('Log for {0}', name), 'docker', containerOf(a)); }, null, true],
        ['Redigér', 'pencil', function () { openEdit(a); }],
        null,
        ['Fjern', 'trash', function () { appVerb(a, 'remove'); }, 'srv-red']
      ], busy));
    return h('article', {class: 'paper srv-app', 'aria-label': name, 'data-app-filter':(on?'running':'off')+(a.mode==='standby'?' standby':'')},
      h('div', {class: 'srv-app-head'}, iconMenu(a, acts, name), h('div', {class: 'srv-app-name'}, h('b', null, name), h('span', {class: 'xs dim'}, t(MODE[a.mode] || 'Startes af dig'))), badge(st)),
      h('div',{class:'srv-details'},h('div', {class: 'srv-use dim', 'data-stat': a.id}, useText(a)),
        h('small',{class:'dim'},[a.image,list(a.ports).map(function(port){return port.host;}).filter(Boolean).join(', ')].filter(Boolean).join(' · '))),
      job ? jobBox(job, name) : null,
      acts);
  }
  function pendingCard(j) {
    var name = appName(j.app);
    return h('article', {class: 'paper srv-app'},
      h('div', {class: 'srv-app-head'}, appIcon({name: name}), h('div', {class: 'srv-app-name'}, h('b', null, name), h('span', {class: 'xs dim'}, t('Installerer'))),
        badge(j.state === 'running' ? ['Starter', 'warn'] : ['Fejlet', 'bad'])),
      jobBox(j, name));
  }
  var DONE = {start: '{0} er startet.', stop: '{0} er stoppet.', restart: '{0} er genstartet.', remove: '{0} er fjernet. Dens data er gemt.'};
  function appVerb(a, verb) {
    var name = a.name || a.id, q = null;
    if (verb === 'stop') q = {title: t('Stop {0}?', name), text: t('Appen stopper og starter ikke selv igen, før du trykker Start.'), ok: t('Stop')};
    if (verb === 'update') q = {title: t('Opdatér {0}?', name), text: t('Den nyeste udgave hentes og startes. Appen er væk et øjeblik. Virker den nye udgave ikke, kommer den gamle tilbage af sig selv.'), ok: t('Opdatér'), plain: true};
    if (verb === 'remove') q = {title: t('Fjern {0}?', name), text: t('Appen stoppes og fjernes. Dens data gemmes, så du kan hente dem eller slette dem senere under Gemte data.'), ok: t('Fjern'), check: t('Ja, fjern appen')};
    if (verb === 'start' && a.mode === 'standby') q = {title: t('Start reserve-appen {0}?', name), text: t('Den skal normalt kun køre, når hovedserveren er nede. Kører den to steder samtidig, kan de forstyrre hinanden.'), ok: t('Start alligevel'), check: t('Jeg ved, at hovedserveren er nede, eller at det er i orden')};
    (q ? ask(q) : Promise.resolve(true)).then(function (ok) { if (ok) run({do: 'app', verb: verb, name: a.id}, DONE[verb] ? t(DONE[verb], name) : null); });
  }
  var dockerFilter = 'all';
  function filterApps() {
    var cards = panel('srv-app-grid').querySelectorAll('[data-app-filter]');
    panel('srv-filters').querySelectorAll('button').forEach(function(b){
      var count = 0, key = b.dataset.filter;
      cards.forEach(function(card){
        var match = key === 'all' || card.dataset.appFilter.split(' ').includes(key);
        if (match) count++;
        if (key === dockerFilter) card.hidden = !match;
      });
      b.textContent = b.dataset.label + ' · ' + count;
      b.setAttribute('aria-pressed',String(key === dockerFilter));
    });
  }
  function renderApps() {
    var p = panel('srv-apps'), d = S.d;
    if (!d || !d.ok) return;
    if (!p.firstChild) {
      add(p, [h('div', {class: 'srv-bar'}, h('p', {class: 'status'}, t('Programmer, der kører hver for sig i en lukket boks på maskinen (Docker).')),
          btn(t('Tilføj app'), 'plus', openAdd, 'primary', {id: 'srv-add'})),
        h('div', {id:'srv-filters'}, [['all',EN?'All':'Alle'],['running',EN?'Running':'Kører'],['off',EN?'Stopped':'Stoppet'],['standby',EN?'Standby':'Reserve']].map(function(pair){
          return h('button',{type:'button',class:'btn sm','data-filter':pair[0],'data-label':pair[1],onclick:function(){dockerFilter=pair[0];filterApps();}},pair[1]);
        })),
        h('div', {class: 'srv-grid', id: 'srv-app-grid'}), h('div', {id: 'srv-app-more'})]);
    }
    var dockOk = !!(d.docker && d.docker.ok), ids = {};
    panel('srv-add').disabled = !dockOk;
    var items = apps().slice().sort(function (a, b) { return (a.order || 0) - (b.order || 0) || String(a.name || a.id).localeCompare(String(b.name || b.id)); })
      .map(function (a) { ids[a.id] = 1; return {key: 'a:' + a.id, sig: sig([a, jobFor(a.id), dockOk, d.main_down, EN]), build: function () { return appCard(a, dockOk); }}; });
    jobs().filter(function (j) { return j.what === 'install' && !ids[j.app] && (j.state === 'running' || (j.state === 'failed' && !seen[j.id])); })
      .forEach(function (j) { items.push({key: 'j:' + j.id, sig: sig(j), build: function () { return pendingCard(j); }}); });
    others().forEach(function (c) { items.push({key: 'c:' + c.name, sig: sig([c, dockOk, EN]), build: function () { return containerCard(c, dockOk); }}); });
    webServices().forEach(function (x) { items.push({key: 's:' + x.s.unit, sig: sig([x, EN]), build: function () { return serviceCard(x.s, x.kind); }}); });
    if (!items.length) items.push({key: 'empty', sig: '1', build: function () {
      return h('div', {class: 'paper srv-empty'}, h('span', {class: 'srv-ico plain'}, ico('apps')), h('b', null, t('Ingen apps endnu')), h('p', null, t('Tryk på Tilføj app for at vælge en fra listen.')));
    }});
    keyed(panel('srv-app-grid'), items);
    filterApps();
    if (dockOk && location.hash === '#butik' && !root.dataset.shop) { root.dataset.shop='1'; panel('srv-apps-btn').click(); openAdd(); }
    updateStats();
    var removed = list(d.removed);
    region(panel('srv-app-more'), sig([removed, dockOk, apps().map(function(a){return [a.id,a.state];})]), function () {
      return [
        removed.length ? h('fieldset', null, h('legend', null, t('Gemte data')),
          h('p', {class: 'status srv-note'}, t('Når en app fjernes, gemmes dens data her, indtil du sletter dem.')),
          removed.map(removedRow)) : null
      ];
    });
  }
  // A container that was already on the machine: shown and run like an app, but never made again, so its setup cannot be lost.
  function others() { return list(S.d && S.d.docker && S.d.docker.items).filter(function (c) { return !c.app; }); }
  function containerState(c) {
    if (c.state === 'exited' && c.exit_code && [137, 143].indexOf(c.exit_code) < 0) return ['Stoppet med fejl', 'bad'];
    if (c.autostart && (STATE[c.state] || [])[1] === 'off') return ['Stoppet', 'warn'];
    return STATE[c.state] || ['Ukendt', 'off'];
  }
  function containerCard(c, dockOk) {
    var on = c.state === 'running' || c.state === 'restarting', name = c.name, url = webUrl(c);
    var acts = h('div', {class: 'srv-acts'},
      on ? webBtn(url) : null,
      c.locked ? h('span', {class: 'badge b-gray', title: t('Styres af en anden tjeneste')}, ico('lock'), t('Låst')) : [
        on ? btn(t('Stop'), 'player-stop', function () { containerVerb(c, 'stop'); }, null, {disabled: !dockOk})
           : btn(t('Start'), 'player-play', function () { containerVerb(c, 'start'); }, 'primary', {disabled: !dockOk}),
        on ? btn(t('Genstart'), 'rotate-clockwise', function () { containerVerb(c, 'restart'); }, null, {disabled: !dockOk}) : null,
        moreMenu([
          c.autostart ? ['Start ikke selv', 'player-stop', function () { containerVerb(c, 'manual'); }] : ['Start selv med maskinen', 'player-play', function () { containerVerb(c, 'autostart'); }],
          ['Vis log', 'file-text', function () { openLog(t('Log for {0}', name), 'docker', name); }, null, true],
          ['Opsætning', 'info-circle', function () { openContainer(c); }, null, true]
        ], !dockOk)]);
    return h('article', {class: 'paper srv-app', 'aria-label': name, 'data-app-filter': on ? 'running' : 'off'},
      h('div', {class: 'srv-app-head'}, c.locked ? appIcon(c) : iconMenu(c, acts, name), h('div', {class: 'srv-app-name'}, h('b', null, name),
        h('span', {class: 'xs dim'}, t(c.locked ? 'Styres af en anden tjeneste' : c.autostart ? 'Starter selv' : 'Startes af dig'))), badge(containerState(c))),
      h('div', {class: 'srv-details'}, h('div', {class: 'srv-use dim', 'data-stat-box': name}, useText(c)),
        h('small', {class: 'dim'}, [c.image, list(c.ports).join(', ')].filter(Boolean).join(' · '))),
      acts);
  }
  // Programs with a web page that run straight on the machine stand beside the containers, so every web page is in one place.
  function webServices() {
    var d = S.d || {}, pick = function (kind) { return function (s) { return {s: s, kind: kind}; }; };
    return list(d.services).map(pick('service')).concat(list(d.user_services).map(pick('user_service'))).filter(function (x) { return x.s.web_port; });
  }
  function serviceCard(s, kind) {
    var on = s.active === 'active', name = s.name || s.unit;
    return h('article', {class: 'paper srv-app', 'aria-label': name, 'data-app-filter': on ? 'running' : 'off'},
      h('div', {class: 'srv-app-head'}, appIcon(s), h('div', {class: 'srv-app-name'}, h('b', null, name),
        h('span', {class: 'xs dim'}, t('Uden Docker'))), badge(svcState(s))),
      h('div', {class: 'srv-details'}, h('div', {class: 'dim'}, t('Kører direkte på maskinen')), h('small', {class: 'dim'}, s.unit + ' · ' + s.web_port)),
      h('div', {class: 'srv-acts'}, on ? webBtn(webUrl(s)) : null, svcButtons(s, kind)));
  }
  function containerVerb(c, verb) {
    var name = c.name, q = null;
    if (verb === 'restart') q = {title: t('Genstart {0}?', name), text: t('Det, der bruger tjenesten, er væk et øjeblik.'), ok: t('Genstart'), plain: true};
    if (verb === 'stop') q = {title: t('Stop {0}?', name), text: t('Det, der bruger tjenesten, holder op med at virke, indtil du starter den igen.'), ok: t('Stop')};
    var done = {start: '{0} er startet.', stop: '{0} er stoppet.', restart: '{0} er genstartet.', autostart: '{0} starter nu selv med maskinen.', manual: '{0} starter ikke længere selv.'};
    (q ? ask(q) : Promise.resolve(true)).then(function (ok) { if (ok) run({do: 'docker', verb: verb, name: name}, t(done[verb], name)); });
  }
  function openContainer(c) {
    var kv = function (label, icon, value) { return h('div', null, h('div', {class: 'k'}, ico(icon), label), h('div', {class: 'v'}, value || '—')); };
    dialog(c.name, [
      h('p', {class: 'status'}, t('Den var på maskinen i forvejen. Du kan styre den her, men dens opsætning ændres og opdateres dér, hvor den blev lavet.')),
      h('div', {class: 'kv-grid'}, kv(t('Programpakke'), 'package', c.image), kv(t('Tilstand'), 'activity', t(containerState(c)[0])),
        kv(t('Siden'), 'refresh', c.running && stamp(c.started) ? when(c.started) : ''), kv(t('Porte'), 'plug', list(c.ports).join(', '))),
      h('div', {class: 'srv-sec'}, h('h3', null, ico('database'), t('Mapper')),
        list(c.folders).length ? list(c.folders).map(function (f) {
          return h('div', {class: 'list-row'}, h('div', {class: 'grow'}, h('div', {class: 'srv-mono'}, String(f.host || '')),
            h('div', {class: 'xs dim'}, t('I appen') + ': ' + f.path + (f.ro ? ' · ' + t('Kun læse') : ''))));
        }) : h('p', {class: 'status'}, t('Ingen mapper.')))
    ], null, {light: true});
  }
  function removedRow(r) {
    var name = typeof r === 'string' ? r : String(r.name || r.id || '');
    var info = typeof r === 'string' ? '' : [r.kind === 'backup' ? r.backups + ' × backup' : '', r.time ? when(r.time) : '', r.size != null ? (typeof r.size === 'number' ? bytes(r.size) : String(r.size)) : ''].filter(Boolean).join(' · ');
    return h('div', {class: 'list-row'}, ico('archive'), h('div', {class: 'grow'}, h('b', null, typeof r === 'string' ? name : String(r.app || name)), info ? h('div', {class: 'xs dim'}, info) : h('div', {class: 'xs dim srv-mono'}, name)),
      r.kind === 'data' ? btn(t('Hent tilbage'), 'archive', function () {
        ask({title:t('Hent tilbage'),text:t('De nuværende data gemmes separat. Appen skal være installeret og stoppet.'),ok:t('Hent tilbage'),check:t('Jeg vil skifte data')}).then(function(ok){
          if(ok) run({do:'data',verb:'restore',name:name,app:r.app});
        });
      }, 'light', {disabled: !apps().some(function(a){return a.id===r.app && !a.running && a.state!=='running';})}) : null,
      btn(t('Slet for altid'), 'trash', function () {
        ask({title: t('Slet {0} for altid?', name), text: t('Dataene kan ikke hentes tilbage bagefter.'), ok: t('Slet for altid'), check: t('Ja, slet dataene')})
          .then(function (ok) { if (ok) run({do: 'data', verb: 'delete', name: name}, t('Dataene er slettet.')); });
      }, 'subtle'));
  }
  function updateStats() {
    root.querySelectorAll('[data-stat]').forEach(function (el) {
      var a = apps().filter(function (x) { return x.id === el.getAttribute('data-stat'); })[0];
      if (a) { var txt = useText(a); if (el.textContent !== txt) el.textContent = txt; }
    });
    others().forEach(function (c) {
      var el = root.querySelector('[data-stat-box="' + c.name + '"]'), txt = useText(c);
      if (el && el.textContent !== txt) el.textContent = txt;
    });
  }
  function loadStats() {
    clearTimeout(S.statTimer);
    if (document.hidden) return;
    var next = function () { S.statTimer = setTimeout(loadStats, 10000); };
    if (!S.d || !S.d.ok || !shown('srv-apps') || !apps().concat(others()).some(function (a) { return a.state === 'running'; })) { next(); return; }
    api('/api/server/stats').then(function (r) {
      if (r && r.ok !== false) { S.stats = (r.stats && typeof r.stats === 'object') ? r.stats : r; updateStats(); }
    }, function () {}).then(next);
  }

  // ---------- backups ----------
  function fileWhen(file) {
    var m = /(\d{4})-?(\d{2})-?(\d{2})[T_-]?(\d{2})?[:.-]?(\d{2})?/.exec(file);
    if (m) return when(new Date(+m[1], +m[2] - 1, +m[3], +(m[4] || 0), +(m[5] || 0)).getTime());
    m = /^(\d{9,13})/.exec(file);
    return m ? when(+m[1]) : file;
  }
  function openBackups(a) {
    var name = a.name || a.id, box = h('div', null, h('p', {class: 'status'}, t('Henter…'))), d;
    d = dialog(t('Backup af {0}', name), [h('p', {class: 'status'}, t('En backup er en kopi af appens data. De 3 nyeste gemmes på maskinen. Appen stopper kort, mens kopien tages.')), box],
      [btn(t('Tag backup nu'), 'archive', function () { d.close(); run({do: 'app', verb: 'backup', name: a.id}); }, 'primary')], {light: true});
    api('/api/server/backups?id=' + enc(a.id)).then(function (r) {
      box.replaceChildren();
      if (!r.ok) { box.appendChild(h('p', {class: 'msg error'}, tm(r.error))); return; }
      var rows = list(r.backups || r.items);
      if (!rows.length) box.appendChild(h('p', {class: 'status'}, t('Der er ingen backup endnu.')));
      rows.forEach(function (b) {
        var file = typeof b === 'string' ? b : String(b.file || b.name || ''), label = b.time ? when(b.time) : fileWhen(file);
        box.appendChild(h('div', {class: 'list-row'}, ico('archive'),
          h('div', {class: 'grow'}, h('b', null, label), h('div', {class: 'xs dim'}, b.size != null ? bytes(b.size) : file)),
          btn(t('Gendan'), 'arrow-back-up', function () {
            ask({title: t('Gendan {0}?', name), text: t('Appen stoppes et øjeblik, og dens data skiftes ud med backuppen fra {0}. Det, der er sket siden, går tabt.', label), ok: t('Gendan'), check: t('Ja, gendan backuppen')})
              .then(function (ok) { if (ok) { d.close(); run({do: 'app', verb: 'restore', name: a.id, file: file}); } });
          }, 'light')));
      });
    }, function (e) { box.replaceChildren(h('p', {class: 'msg error'}, e.message)); });
  }

  // ---------- add and edit ----------
  function loadCatalog() {
    if (S.cat) return Promise.resolve(S.cat);
    return api('/api/server/catalog').then(function (r) {
      if (!r.ok) throw new Error(tm(r.error) || t('Det lykkedes ikke.'));
      var c = r.apps || (r.catalog && (r.catalog.apps || r.catalog)) || r.items || [];
      if (!Array.isArray(c)) c = Object.keys(c).map(function (k) { return Object.assign({id: k}, c[k]); });
      S.cat = c.filter(function (x) { return x && typeof x === 'object' && x.id; });
      return S.cat;
    });
  }
  function loadHw(force) {
    if (S.hw && !force && Date.now() - S.hwAt < 30000) return Promise.resolve(S.hw);
    return api('/api/server/hardware').then(function (r) {
      if (!r.ok) throw new Error(tm(r.error) || t('Det lykkedes ikke.'));
      S.hw = r; S.hwAt = Date.now(); return r;
    });
  }
  function envObject(env) {
    if (Array.isArray(env)) {
      var out = {};
      env.forEach(function (e) { if (e && (e.key || e.name)) out[e.key || e.name] = e.value != null ? e.value : (e.default != null ? e.default : ''); });
      return out;
    }
    return env && typeof env === 'object' ? Object.assign({}, env) : {};
  }
  function copyList(v) { return list(v).map(function (x) { return Object.assign({}, x); }); }
  function freeId(base) {
    var used = {}, id = base, n = 2;
    apps().forEach(function (a) { used[a.id] = 1; });
    while (used[id]) id = base.slice(0, 28) + '-' + n++;
    return id;
  }
  function fromCatalog(c) {
    return {catalog: c.id, id: freeId(String(c.id)), name: c.name || c.id, image: c.image || '', mode: c.mode || 'always', network: c.network || 'bridge',
            ports: copyList(c.ports), folders: copyList(c.folders), env: envObject(c.env), devices: [], memory_mb: c.memory_mb, web_port: c.web_port,
            web_path: c.web_path, user: c.user, order: c.order};
  }
  function slug(s) {
    s = String(s || '').toLowerCase().replace(/æ/g, 'ae').replace(/ø/g, 'oe').replace(/å/g, 'aa').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 31).replace(/-+$/, '');
    return s.length >= 2 ? s : (s + '-app').replace(/^-/, '');
  }
  function openAdd() {
    if (document.querySelector('dialog.srv-dlg[open]')) return;
    root.dataset.shop='1';
    var grid = h('div', {class: 'srv-cat'}, h('p', {class: 'status'}, t('Henter…'))), d;
    d = dialog(t('Tilføj app'), [h('p', {class: 'status'}, t('Vælg en færdig app. Den er sat op på forhånd, så du kun skal tage stilling til få ting.')), grid], null, {wide: true, light: true});
    var installed = {};
    apps().forEach(function (a) { if (a.catalog) installed[a.catalog] = 1; });
    var custom = function () {
      return S.d.allow_custom === false ? null : h('button', {type: 'button', class: 'srv-cat-item', onclick: function () { d.close(); openForm({mode: 'manual', network: 'bridge', ports: [], folders: [], env: {}, devices: []}, false); }},
        h('span', {class: 'srv-ico plain'}, ico('plus')), h('span', null, h('b', null, t('Egen app')), h('span', {class: 'xs dim'}, t('Til en app, der ikke står på listen. Du skal kende navnet på dens programpakke.'))));
    };
    loadCatalog().then(function (cat) {
      grid.replaceChildren();
      cat.forEach(function (c) {
        grid.appendChild(h('button', {type: 'button', class: 'srv-cat-item', onclick: function () { d.close(); openForm(fromCatalog(c), false); }},
          appIcon(c), h('span', null, h('b', null, String(c.name || c.id)), h('span', {class: 'xs dim'}, String(c.description || '')),
            installed[c.id] ? h('span', {class: 'badge b-ok'}, t('Installeret')) : null)));
      });
      add(grid, custom());
      if (!grid.children.length) grid.appendChild(h('p', {class: 'status'}, t('Listen er tom.')));
    }, function (e) { grid.replaceChildren(h('p', {class: 'msg error'}, e.message)); add(grid, custom()); });
  }
  function openEdit(a) {
    api('/api/server/app?id=' + enc(a.id)).then(function (r) {
      if (!r.ok) throw new Error(tm(r.error) || t('Det lykkedes ikke.'));
      var spec = r.app || r.spec || r;
      openForm(Object.assign({}, spec, {id: a.id, env: envObject(spec.env)}), true);
    }).catch(function (e) { toast(e.message, 'bad'); });
  }

  function field(label, input, hint) {
    return h('label', {class: 'srv-field'}, h('span', {class: 'srv-lab'}, label), input, hint ? h('span', {class: 'xs dim'}, hint) : null);
  }
  function inp(type, value, props) {
    var el = h('input', Object.assign({type: type}, props || {}));
    if (value != null) el.value = String(value);
    return el;
  }
  function section(title, icon, note, kids) {
    return h('section', {class: 'srv-sec'}, h('h3', null, ico(icon), title), note ? h('p', {class: 'status'}, note) : null, kids);
  }
  function rowList(items, cls, make, addText) {
    var box = h('div', {class: 'srv-rows'});
    var addRow = function (v) {
      var r = h('div', {class: 'srv-row ' + cls});
      make(r, v || {});
      r.appendChild(iconBtn(t('Fjern linjen'), 'trash', function () { r.remove(); }));
      box.appendChild(r);
      return r;
    };
    items.forEach(addRow);
    return {el: h('div', null, box, btn(addText, 'plus', function () { var r = addRow(); var f = r.querySelector('input'); if (f) f.focus(); }, 'subtle')),
            rows: function () { return Array.prototype.slice.call(box.children); }};
  }
  function val(r, k) { var el = r.querySelector('[data-k="' + k + '"]'); return el ? (el.type === 'checkbox' ? el.checked : el.value.trim()) : ''; }

  function openForm(spec, editing) {
    var catalog = !!spec.catalog, name = spec.name || '', d, idTouched = editing;
    var err = h('div', {class: 'msg error srv-err', role: 'alert', hidden: true});
    var fName = inp('text', name, {required: true, maxlength: '60', autocomplete: 'off'});
    var fId = inp('text', spec.id || '', {required: true, maxlength: '31', pattern: '[a-z0-9][a-z0-9-]{1,30}', autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', readonly: editing});
    var fImage = inp('text', spec.image || '', {autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', placeholder: 'ghcr.io/…/app:1.0'});
    fName.addEventListener('input', function () { if (!idTouched) { fId.value = slug(fName.value); folderNote.textContent = t('Gemmes på maskinen under /srv/kiosk-apps/{0}/ og kommer med i backup.', fId.value || '…'); } });
    fId.addEventListener('input', function () { idTouched = true; folderNote.textContent = t('Gemmes på maskinen under /srv/kiosk-apps/{0}/ og kommer med i backup.', fId.value || '…'); });

    var modes = [['always', 'Altid', 'Starter selv, også efter maskinen har været slukket.'], ['manual', 'Kun når jeg starter den', 'Kører kun, når du trykker Start.'],
                 ['standby', 'Som reserve', 'Står klar og startes kun, når hovedserveren er nede.']];
    var group = 'srv-mode-' + Date.now();
    var modeBox = h('div', {class: 'srv-choices', role: 'radiogroup'}, modes.map(function (m) {
      return h('label', {class: 'srv-choice'}, h('input', {type: 'radio', name: group, value: m[0], checked: (spec.mode || 'always') === m[0]}),
        h('span', null, h('b', null, t(m[1])), t(m[2])));
    }));

    var fNet = h('select', null, h('option', {value: 'bridge'}, t('Eget netværk (anbefalet)')), h('option', {value: 'host'}, t('Samme netværk som maskinen')));
    fNet.value = spec.network === 'host' ? 'host' : 'bridge';
    var ports = rowList(copyList(spec.ports), 'p', function (r, p) {
      var proto = h('select', {'data-k': 'proto', 'aria-label': 'TCP/UDP'}, h('option', {value: 'tcp'}, 'TCP'), h('option', {value: 'udp'}, 'UDP'));
      proto.value = p.proto === 'udp' ? 'udp' : 'tcp';
      add(r, [inp('number', p.host, {'data-k': 'host', min: '1', max: '65535', inputmode: 'numeric', placeholder: t('På maskinen'), 'aria-label': t('Port på maskinen')}),
        h('span', {class: 'srv-arrow', 'aria-hidden': 'true'}, '→'),
        inp('number', p.container, {'data-k': 'container', min: '1', max: '65535', inputmode: 'numeric', placeholder: t('I appen'), 'aria-label': t('Port i appen'), readonly: catalog && p.container ? true : null}),
        proto]);
    }, t('Tilføj port'));
    var portNote = h('p', {class: 'status'}, '');
    var syncNet = function () {
      var host = fNet.value === 'host';
      ports.el.hidden = host;
      portNote.textContent = host ? t('Appen bruger maskinens netværk direkte, så der skal ikke vælges porte.') : t('En port er det nummer, appen kan nås på, fx 8123. To apps kan ikke bruge samme nummer.');
    };
    fNet.addEventListener('change', syncNet);

    var folderNote = h('p', {class: 'status'}, t('Gemmes på maskinen under /srv/kiosk-apps/{0}/ og kommer med i backup.', spec.id || '…'));
    var folders = rowList(copyList(spec.folders), 'f', function (r, f) {
      add(r, [inp('text', f.name, {'data-k': 'name', placeholder: t('Navn, fx data'), 'aria-label': t('Navn'), autocapitalize: 'off'}),
        inp('text', f.path, {'data-k': 'path', placeholder: t('Sti i appen, fx /data'), 'aria-label': t('Sti i appen, fx /data'), autocapitalize: 'off'}),
        h('label', null, h('input', {type: 'checkbox', 'data-k': 'ro', checked: !!f.ro}), t('Kun læse'))]);
    }, t('Tilføj mappe'));

    var envRows = Object.keys(spec.env || {}).map(function (k) { return {key: k, value: spec.env[k]}; });
    var env = rowList(envRows, 'e', function (r, e) {
      var keep = editing && e.key && e.value === null;
      var secret = keep || /pass|secret|token|key/i.test(e.key || '');
      add(r, [inp('text', e.key, {'data-k': 'key', placeholder: t('Navn'), 'aria-label': t('Navn'), autocapitalize: 'off', spellcheck: 'false'}),
        inp(secret ? 'password' : 'text', keep ? '' : e.value, {'data-k': 'value', 'data-keep': keep ? '1' : null, placeholder: keep ? t('Gemt – lad stå tomt for at beholde') : t('Værdi'), 'aria-label': t('Værdi'), autocomplete: 'new-password'})]);
    }, t('Tilføj indstilling'));

    var usbBox = h('div', {class: 'srv-usb'}, h('p', {class: 'status'}, t('Henter…')));
    var chosen = list(spec.devices).slice();
    var usbItem = function (path, label, missing) {
      return h('label', null, h('input', {type: 'checkbox', value: path, checked: chosen.indexOf(path) >= 0}),
        h('span', null, label, missing ? ' (' + t('ikke tilsluttet nu') + ')' : '', h('small', null, path)));
    };
    loadHw(false).then(function (hw) {
      usbBox.replaceChildren();
      var seenPath = {};
      list(hw.usb).forEach(function (u) {
        var path = typeof u === 'string' ? u : String(u.path || u.id || u.device || '');
        if (!path || seenPath[path]) return;
        seenPath[path] = 1;
        usbBox.appendChild(usbItem(path, typeof u === 'string' ? path : String(u.name || u.model || path)));
      });
      if (!usbBox.children.length) usbBox.appendChild(h('p', {class: 'status'}, t('Ingen USB-enheder fundet.')));
      chosen.forEach(function (p) { if (!seenPath[p] && p !== '/dev/dri') usbBox.appendChild(usbItem(p, p, true)); });
      usbBox.appendChild(usbItem('/dev/dri', t('Grafikkort (hurtigere video)')));
    }, function () {
      usbBox.replaceChildren(h('p', {class: 'status'}, t('Kunne ikke hente listen over enheder.')));
      chosen.forEach(function (p) { usbBox.appendChild(usbItem(p, p)); });
    });

    var fMem = inp('number', spec.memory_mb, {min: '16', inputmode: 'numeric'});
    var fWebPort = inp('number', spec.web_port, {min: '1', max: '65535', inputmode: 'numeric'});
    var fWebPath = inp('text', spec.web_path, {placeholder: '/', autocapitalize: 'off'});
    var fUser = inp('text', spec.user, {placeholder: '1000:1000', autocapitalize: 'off'});
    var fOrder = inp('number', spec.order, {inputmode: 'numeric'});

    var form = h('div', {class: 'srv-form'}, err,
      section(t('Om appen'), 'info-circle', null, [
        h('div', {class: 'srv-two'}, field(t('Navn'), fName), field(t('Kort navn'), fId, t('Bruges i mapper og adresser. Små bogstaver, tal og bindestreg.'))),
        catalog ? (spec.image ? h('p', {class: 'status srv-mono'}, t('Programpakke: {0}', spec.image)) : null)
          : field(t('Programpakke (Docker-image)'), fImage, t('Fx ghcr.io/navn/app:1.2. Spørg den, der laver appen, hvis du er i tvivl.'))]),
      section(t('Hvornår skal den køre?'), 'player-play', null, modeBox),
      section(t('Adgang udefra (porte)'), 'plug', null, [portNote, ports.el]),
      section(t('USB-enheder'), 'usb', t('Vælg de enheder, appen må bruge, fx en Zigbee-stick.'), usbBox),
      section(t('Mapper til data'), 'database', null, [folderNote, folders.el]),
      section(t('Indstillinger'), 'settings', t('Værdier appen skal have, fx en tidszone eller en adgangskode.'), env.el),
      h('details', {class: 'srv-adv'}, h('summary', null, t('Avanceret')),
        h('div', {class: 'srv-two'},
          field(t('Netværk'), fNet), field(t('Største hukommelse (MB)'), fMem, t('Tomt = ingen grænse.')),
          field(t('Port til appens webside'), fWebPort, t('Bruges af knappen WebUI.')), field(t('Sti på websiden'), fWebPath),
          field(t('Kør som bruger'), fUser, t('Fx 1000:1000. Tomt = appens eget valg.')), field(t('Rækkefølge'), fOrder, t('Lavest starter først.')))));
    syncNet();

    var fail = function (text) { err.textContent = text; err.hidden = false; err.scrollIntoView({block: 'nearest'}); return null; };
    var int = function (v) { var n = parseInt(v, 10); return isFinite(n) ? n : null; };
    var collect = function () {
      err.hidden = true;
      var out = {id: fId.value.trim(), name: fName.value.trim(), mode: (form.querySelector('input[name="' + group + '"]:checked') || {}).value || 'always',
                 network: fNet.value, ports: [], folders: [], env: {}, devices: [], memory_mb: int(fMem.value), web_port: int(fWebPort.value),
                 web_path: fWebPath.value.trim() || null, user: fUser.value.trim() || null, order: int(fOrder.value) || 0,
                 catalog: spec.catalog || null, image: catalog ? spec.image : fImage.value.trim()};
      if (!out.name) return fail(t('Skriv et navn.'));
      if (!/^[a-z0-9][a-z0-9-]{1,30}$/.test(out.id)) return fail(t('Det korte navn må kun have små bogstaver, tal og bindestreg (2–31 tegn).'));
      if (!editing && apps().some(function (a) { return a.id === out.id; })) return fail(t('Der findes allerede en app med det korte navn.'));
      if (!catalog && !out.image) return fail(t('Skriv navnet på programpakken.'));
      if (!catalog && !/^[a-z0-9][a-z0-9._\/:@-]{0,250}$/i.test(out.image)) return fail(t('Navnet på programpakken ser forkert ud.'));
      var usedPorts = {}, bad = null;
      if (out.network !== 'host') ports.rows().forEach(function (r) {
        var p = {host: int(val(r, 'host')), container: int(val(r, 'container')), proto: val(r, 'proto') || 'tcp'};
        if (p.host == null && p.container == null) return;
        if (!(p.host > 0 && p.host < 65536 && p.container > 0 && p.container < 65536)) { bad = bad || t('Porte skal være tal fra 1 til 65535.'); return; }
        if (usedPorts[p.host + p.proto]) bad = bad || t('Port {0} er valgt to gange.', p.host);
        usedPorts[p.host + p.proto] = 1;
        out.ports.push(p);
      });
      folders.rows().forEach(function (r) {
        var f = {name: val(r, 'name'), path: val(r, 'path'), ro: !!val(r, 'ro')};
        if (!f.name && !f.path) return;
        if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,60}$/.test(f.name)) bad = bad || t('Mappenavne må kun have bogstaver, tal, punktum og bindestreg.');
        else if (f.path.charAt(0) !== '/') bad = bad || t('Stien i appen skal starte med /.');
        out.folders.push(f);
      });
      env.rows().forEach(function (r) {
        var k = val(r, 'key'), box = r.querySelector('[data-k="value"]'), v = box.value;
        if (!k) return;
        if (!/^[A-Za-z_][A-Za-z0-9_]{0,100}$/.test(k)) { bad = bad || t('Navne på indstillinger må kun have bogstaver, tal og _.'); return; }
        out.env[k] = (v === '' && box.getAttribute('data-keep')) ? null : v;
      });
      if (bad) return fail(bad);
      usbBox.querySelectorAll('input:checked').forEach(function (c) { out.devices.push(c.value); });
      Object.keys(out).forEach(function (k) { if (out[k] === null && k !== 'catalog') delete out[k]; });
      return out;
    };
    var save = btn(editing ? t('Gem ændringer') : t('Installér'), editing ? 'check' : 'download', function () {
      var out = collect();
      if (!out) return;
      save.disabled = true; save.lastChild.textContent = t('Gemmer…');
      act({do: 'app', verb: editing ? 'edit' : 'install', name: editing ? out.id : '', spec: out}).then(function () {
        d.close();
        toast(editing ? t('Ændringerne gemmes. Du kan følge med på kortet.') : t('{0} bliver installeret. Du kan følge med på kortet.', out.name), 'ok');
        panel('srv-apps-btn').click();
        refresh();
      }, function (e) {
        fail(e.message);
        save.disabled = false; save.lastChild.textContent = editing ? t('Gem ændringer') : t('Installér');
      });
    }, 'primary');
    d = dialog(editing ? t('Redigér {0}', name || spec.id) : (name || t('Egen app')), form, [btn(t('Annullér'), null, function () { d.close(); }), save], {wide: true});
    if (!editing) setTimeout(function () { fName.focus(); fName.select(); }, 30);
  }

  // ---------- services ----------
  function svcVerb(s, kind, verb) {
    var name = s.name || s.unit;
    var q = verb === 'restart' ? {title: t('Genstart {0}?', name), text: t('Det, der bruger tjenesten, er væk et øjeblik.'), ok: t('Genstart'), plain: true}
      : verb === 'stop' ? {title: t('Stop {0}?', name), text: t('Det, der bruger tjenesten, holder op med at virke, indtil du starter den igen.'), ok: t('Stop')} : null;
    (q ? ask(q) : Promise.resolve(true)).then(function (ok) {
      if (ok) run({do: kind, verb: verb, name: s.unit}, t({start: '{0} er startet.', stop: '{0} er stoppet.', restart: '{0} er genstartet.'}[verb], name));
    });
  }
  function svcButtons(s, kind) {
    var on = s.active === 'active', name = s.name || s.unit;
    return [
      on ? btn(t('Genstart'), 'rotate-clockwise', function () { svcVerb(s, kind, 'restart'); })
         : btn(t('Start'), 'player-play', function () { svcVerb(s, kind, 'start'); }, 'primary'),
      on && s.stop ? btn(t('Stop'), 'player-stop', function () { svcVerb(s, kind, 'stop'); }) : null,
      iconBtn(t('Vis log'), 'file-text', function () { openLog(t('Log for {0}', name), kind, s.unit); })];
  }
  function svcRow(s, kind) {
    var st = svcState(s), on = s.active === 'active', name = s.name || s.unit;
    return h('div', {class: 'list-row'}, h('span', {class: 'fd-dot c-' + st[1]}),
      h('div', {class: 'grow'}, h('b', null, name), h('div', {class: 'xs dim'}, t(st[0]) + ' · ' + s.unit)),
      h('div', {class: 'srv-acts'},
        on ? webBtn(webUrl(s)) : null, svcButtons(s, kind)));
  }
  function renderServices() {
    var d = S.d;
    if (!d || !d.ok) return;
    region(panel('srv-services'), sig([d.services, d.user_services, EN]), function () {
      var block = function (title, note, rows, kind) {
        return h('fieldset', null, h('legend', null, title), h('p', {class: 'status srv-note'}, note),
          rows.length ? rows.map(function (s) { return svcRow(s, kind); }) : h('p', {class: 'status'}, t('Ingen tjenester at vise.')));
      };
      return h('div', {class: 'tab-cols'},
        h('div', null, block(t('Maskinens tjenester'), t('Programmer, der kører i baggrunden på selve maskinen.'), list(d.services), 'service')),
        h('div', null, block(t('Skærmens tjenester'), t('Programmer, der styrer skærmen, browseren og Kiosk Warden.'), list(d.user_services), 'user_service')));
    });
  }

  // ---------- standby ----------
  function renderReserve() {
    var d = S.d, tab = panel('srv-reserve-btn');
    if (!d || !d.ok) return;
    var sb = d.standby;
    tab.hidden = !sb;
    if (!sb) { if (tab.getAttribute('aria-selected') === 'true') panel('srv-apps-btn').click(); return; }
    var standbyApps = apps().filter(function (a) { return a.mode === 'standby'; });
    region(panel('srv-reserve'), sig([sb, d.standby_services, d.main_down, standbyApps.map(function (a) { return [a.id, a.name, a.state]; }), EN]), function () {
      var info = standbyInfo(sb);
      var kv = function (label, icon, value) { return h('div', null, h('div', {class: 'k'}, ico(icon), label), h('div', {class: 'v'}, value)); };
      var mainUp = sb.online === false || sb.main === false || d.main_down === true ? t('Svarer ikke') : (sb.online === true || sb.main === true || d.main_down === false ? t('Svarer') : t('Ukendt'));
      var action = info.active
        ? btn(t('Giv tilbage til hovedserveren'), 'arrow-back-up', function () {
            ask({title: t('Giv tilbage til hovedserveren?'), text: t('Reserven stopper, og hovedserveren kører videre. Gør det, når hovedserveren kører igen.'), ok: t('Giv tilbage'), plain: true})
              .then(function (ok) { if (ok) run({do: 'standby', verb: 'tilbage'}, t('Reserven har fået besked.')); });
          }, 'primary')
        : btn(t('Overtag nu'), 'shield-check', function () {
            ask({title: t('Overtag fra hovedserveren?'), text: t('Denne maskine begynder at køre i stedet for hovedserveren. Gør det kun, hvis hovedserveren er nede.'), ok: t('Overtag nu'), check: t('Ja, hovedserveren er nede')})
              .then(function (ok) { if (ok) run({do: 'standby', verb: 'overtag'}, t('Reserven har fået besked.')); });
          }, 'danger', {disabled: !sb.ok || d.main_down !== true});
      return [
        h('fieldset', null, h('legend', null, t('Reserve')),
          !info.active && d.main_down !== true ? h('p',null,t('Overtagelse kræver et aktuelt signal om, at hovedserveren er nede.')) : null,
          list(d.standby_services).map(function(x){return h('div',null,x.name || x.unit || String(x), ' · ', x.state || '');}),
          h('div', {class: 'srv-app-head'}, h('span', {class: 'fd-dot c-' + info.cls}), h('div', {class: 'srv-app-name'}, h('b', null, info.title), h('span', {class: 'xs dim'}, info.sub))),
          h('p', {class: 'status srv-note'}, t('Reserven står klar på denne maskine og overtager selv, hvis hovedserveren går ned.')),
          h('div', {class: 'kv-grid'},
            kv(t('Hovedserveren'), 'server', mainUp),
            kv(t('Seneste kontakt'), 'refresh', sb.last_ok ? when(sb.last_ok) : '—'),
            kv(t('Klar til at overtage'), 'check', sb.ready === false ? t('Nej') : sb.ready === true ? t('Ja') : t('Ukendt')),
            sb.step ? kv(t('Lige nu'), 'activity', tm(sb.step)) : null,
            sb.pending ? kv(t('Venter på'), 'refresh', tm(sb.pending)) : null),
          sb.error ? h('div', {class: 'alert warn', style: 'margin-top:12px'}, ico('alert-triangle'), h('div', null, tm(sb.error))) : null,
          h('div', {class: 'row', style: 'margin-top:16px'}, action)),
        standbyApps.length ? h('fieldset', null, h('legend', null, t('Apps, der starter ved overtagelse')),
          standbyApps.map(function (a) { return h('div', {class: 'list-row srv-nowrap'}, appIcon(a), h('div', {class: 'grow'}, h('b', null, a.name || a.id)), badge(appState(a))); })) : null
      ];
    });
  }

  // ---------- the machine ----------
  function renderMachine(force) {
    var p = panel('srv-machine'), d = S.d;
    if (!d || !d.ok || p.hidden) return;
    if (!p.firstChild) p.appendChild(h('p', {class: 'status'}, t('Henter oplysninger om maskinen…')));
    loadHw(force).then(function (hw) { draw(hw, null); }, function (e) { draw(S.hw || {}, e.message); });
    function draw(hw, error) {
      region(p, sig([hw, error, d.docker && [d.docker.installed, d.docker.ok], d.version, jobs(), EN]), function () {
        var dock = d.docker || {};
        var kv = function (label, icon, value) { return h('div', null, h('div', {class: 'k'}, ico(icon), label), h('div', {class: 'v'}, value || '—')); };
        var disks = list(hw.disks), usb = list(hw.usb), ports = list(hw.ports), js = jobs().slice().sort(function (a, b) { return (stamp(b.started) || 0) - (stamp(a.started) || 0); }).slice(0, 8);
        return [
          error ? h('div', {class: 'alert warn', style: 'margin-bottom:16px'}, ico('alert-triangle'), h('div', null, error)) : null,
          h('div', {class: 'tab-cols'}, h('div', null,
            h('fieldset', null, h('legend', null, t('Maskinen')),
              h('div', {class: 'kv-grid'}, kv(t('System'), 'device-desktop', String(hw.os || '')), kv(t('Kerne'), 'cpu', String(hw.kernel || '')),
                kv('Docker', 'package', dock.installed === false ? t('Docker er ikke installeret') : dock.ok ? t('Kører') : t('Docker kører ikke')),
                kv(t('Serverdelen'), 'server', t('Version {0}', d.version)))),
            h('fieldset', null, h('legend', null, t('Diske')), disks.length ? disks.map(function (k) {
              var total = Number(k.total || k.size), free = Number(k.free != null ? k.free : (k.avail != null ? k.avail : NaN));
              var used = total && isFinite(free) ? Math.max(0, Math.min(100, 100 - free / total * 100)) : null;
              return h('div', {class: 'srv-disk'}, h('div', {class: 'row'}, h('b', null, String(k.name || k.model || k.mount || '')), h('span', {class: 'dim'}, String(k.mount || ''))),
                used == null ? h('div', {class: 'xs dim'}, gb(total)) : [
                  h('div', {class: 'progress-track'}, h('div', {class: 'progress-fill' + (used > 90 ? ' bad' : used > 80 ? ' warn' : ''), style: 'width:' + used.toFixed(1) + '%'})),
                  h('div', {class: 'xs dim', style: 'margin-top:4px'}, t('{0} ledig af {1}', gb(free), gb(total)))]);
            }) : h('p', {class: 'status'}, '—')),
            h('fieldset', null, h('legend', null, t('USB-enheder')), usb.length ? usb.map(function (u) {
              var path = typeof u === 'string' ? u : String(u.path || u.id || u.device || '');
              return h('div', {class: 'list-row'}, ico('usb'), h('div', {class: 'grow'}, h('b', null, typeof u === 'string' ? u : String(u.name || u.model || path)), h('div', {class: 'xs dim srv-mono'}, path)));
            }) : h('p', {class: 'status'}, t('Ingen USB-enheder fundet.')))
          ), h('div', null,
            h('fieldset', null, h('legend', null, t('Porte i brug')), h('p', {class: 'status srv-note'}, t('Numrene, som programmer på maskinen bruges på lige nu.')),
              ports.length ? h('table', {class: 'srv-ports'}, h('tbody', null, ports.map(function (q) {
                return h('tr', null, h('td', null, String(q.port != null ? q.port : '') + (q.proto ? '/' + q.proto : '')), h('td', null, String(q.process || q.name || q.program || '')));
              }))) : h('p', {class: 'status'}, t('Ingen porte i brug.'))),
            h('fieldset', null, h('legend', null, t('Seneste opgaver')), js.length ? js.map(function (j) {
              var st = j.state === 'running' ? ['I gang', 'warn'] : j.state === 'ok' ? ['Færdig', 'ok'] : ['Fejlet', 'bad'];
              return h('div', {class: 'list-row'}, h('span', {class: 'fd-dot c-' + st[1]}),
                h('div', {class: 'grow'}, h('b', null, TASK[j.what] ? t(TASK[j.what], appName(j.app)) : appName(j.app)),
                  h('div', {class: 'xs dim'}, [when(j.started), t(st[0]), j.state === 'failed' ? tm(j.error) : j.state === 'running' ? tm(j.step) : ''].filter(Boolean).join(' · '))),
                iconBtn(t('Vis log'), 'file-text', function () { openLog(t('Log for {0}', appName(j.app)), 'job', j.id); }));
            }) : h('p', {class: 'status'}, t('Ingen opgaver endnu.'))),
            h('fieldset', null, h('legend', null, t('Oprydning')), h('p', {class: 'status srv-note'}, t('Fjerner gamle programpakker, som ingen app bruger mere. Det giver plads.')),
              h('div', {class: 'row'}, btn(t('Ryd op i gamle programpakker'), 'trash', function () {
                ask({title: t('Ryd op nu?'), text: t('Programpakker, som ingen app bruger, slettes. De hentes igen, hvis de skal bruges.'), ok: t('Ryd op'), plain: true})
                  .then(function (ok) { if (ok) run({do: 'images', verb: 'clean'}, t('Der er ryddet op.')); });
              }, null, {disabled: !dock.ok}), btn(t('Hent oplysninger igen'), 'refresh', function () { renderMachine(true); }, 'subtle')))
          ))
        ];
      });
    }
  }

  // ---------- loop ----------
  function renderAll() { renderTop(); renderApps(); renderServices(); renderReserve(); renderMachine(false); }
  function notifyJobs() {
    var now = {};
    jobs().forEach(function (j) {
      if (S.was[j.id] && j.state === 'ok') toast(t(DONE_JOB[j.what] || '{0} er færdig.', appName(j.app)), 'ok');
      if (S.was[j.id] && j.state === 'failed') toast(t('{0} mislykkedes. Læs hvorfor på kortet.', t(NOUN[j.what] || 'Opgaven')), 'bad');
      if (j.state === 'running') now[j.id] = 1;
    });
    S.was = now;
  }
  function schedule() {
    clearTimeout(S.timer);
    if (!document.hidden) S.timer = setTimeout(refresh, busyJobs().length || (S.d && S.d.updating) ? 2000 : 8000);
  }
  function refresh() {
    clearTimeout(S.timer);
    if (S.busy) { S.again = true; return; }
    S.busy = true;
    api('/api/server').then(function (d) { S.d = d; S.err = ''; notifyJobs(); }, function (e) { S.err = e.message; }).then(function () {
      S.busy = false;
      try { renderAll(); } finally {
        if (S.again) { S.again = false; refresh(); } else schedule();
      }
    });
  }
  root.querySelector('[data-tabs="server"]').addEventListener('click', function () {
    setTimeout(function () { renderTop(); renderMachine(false); loadStats(); }, 0);
  });
  document.addEventListener('visibilitychange', function () {
    if (document.hidden) { clearTimeout(S.timer); clearTimeout(S.statTimer); } else { refresh(); loadStats(); }
  });
  refresh();
  setTimeout(loadStats, 1500);
})();
"""

JS = JS.replace("@@DICT@@", json.dumps(EN, ensure_ascii=False)).replace(
    "@@ICONS@@", json.dumps({name: ui_assets.ICONS[name] for name in JS_ICONS}))

CSS += """
[data-skin] .srv-ico-btn{border:none;padding:0;background:none;cursor:pointer;height:auto}
#srv-filters{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
#srv-filters button[aria-pressed=true]{color:var(--primary-lc);background:var(--primary-light)}
#srv-app-grid article[hidden]{display:none!important}
.srv-details{min-width:0;overflow-wrap:anywhere}
[data-skin=ember] .srv-app .srv-acts{align-self:center}
@media(min-width:1000px){
[data-skin=ember] .srv-app{grid-template-columns:minmax(290px,1fr) minmax(165px,1fr) minmax(350px,1fr)}
[data-skin=ember] .srv-app .srv-acts{width:100%}
[data-skin=ember] .srv-app .srv-acts>.icon-only{margin-left:auto}
}
"""
