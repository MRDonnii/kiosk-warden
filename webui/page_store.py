#!/usr/bin/env python3
"""Butik (/store): the app store, the apps on this machine and apps of your own.

Three tabs in one window: "Butik" (the store: a recommended app, search, categories and cards), "Mine apps" (every app
and container, with everything that can be done to it, saved data and clean-up) and "Egen app" (a compose file, a single
program, and the apps Warden has set up itself). The dialogs about single-program apps, containers made elsewhere and
services come from page_apps. Store lists and apps of several containers come from /api/apps, the rest from /api/server.

Addresses: #butik, #mine, #mine=<id> (its settings), #egen, #app=<store id>. /apps leads here with ?tab=mine.
"""
import json

from ui_base import icon, verdict
import page_apps
import page_care

SEARCH = [("/store", "Hent apps", "butik installér ny app katalog"),
          ("/store#mine", "Mine apps", "start stop genstart opdatér backup gendan fjern log docker container"),
          ("/store#egen", "Egen app", "compose fil docker image program")]

# Danish for the most used apps of the store, which is in English: id -> [short line, a few sentences]. The order is
# also the order they are shown in, before all the others.
DANISH = {
    "immich": ["Dine billeder og videoer, hjemme hos dig selv",
               "Telefonen lægger selv billederne over, og Immich finder ansigter, steder og ting på dem. Intet forlader huset."],
    "jellyfin": ["Dine film og serier på alle skærme",
                 "Din egen medieserver. Læg film, serier og musik i mapperne, og se dem på tv, telefon og computer uden abonnement."],
    "nextcloud": ["Egne filer, kalender og kontakter",
                  "Din egen sky: del filer, hav kalender og kontakter ens på alle enheder, og tag kopi af telefonens billeder."],
    "vaultwarden": ["Adgangskoder til hele familien",
                    "En let server til Bitwarden-apps. Adgangskoderne ligger krypteret hos dig og følger med på telefon og computer."],
    "plex": ["Film og serier på alle skærme",
             "Medieserver med pæne apps til tv og telefon. Nogle funktioner kræver konto og abonnement hos Plex."],
    "homeassistant": ["Styring af hele huset",
                      "Samler lys, varme, følere og mange andre ting i ét system med automatik og overblik."],
    "syncthing": ["Hold mapper ens på flere maskiner",
                  "Kopierer mapper direkte mellem dine computere og telefoner, uden en sky imellem."],
    "adguardhome": ["Reklamefilter for hele netværket",
                    "Blokerer reklamer og sporing for alle enheder i huset ved at svare på deres navneopslag."],
    "pihole": ["Reklamefilter for hele netværket",
               "Blokerer reklamer og sporing for alle enheder i huset ved at svare på deres navneopslag."],
    "uptimekuma": ["Se, om dine ting svarer",
                   "Holder øje med hjemmesider og tjenester og sender besked, når noget går ned."],
    "navidrome": ["Din egen musik overalt",
                  "Lyt til din musiksamling fra browseren og fra de fleste musikapps på telefonen."],
    "audiobookshelf": ["Lydbøger og podcasts",
                       "Husker, hvor langt du er nået i hver bog, og har apps til telefonen."],
    "emby": ["Din egen medieserver",
             "Film, serier, musik og billeder til tv, telefon og computer."],
    "qbittorrent": ["Henter filer med BitTorrent",
                    "Styr dine downloads fra browseren. Hent kun det, du har lov til."],
    "transmission": ["Let program til BitTorrent",
                     "Et enkelt og let program til torrents, styret fra browseren."],
    "sonarr": ["Holder styr på serier",
               "Følger dine serier og henter nye afsnit gennem de kilder, du selv sætter op."],
    "radarr": ["Holder styr på film",
               "Samler din filmliste og henter film gennem de kilder, du selv sætter op."],
    "prowlarr": ["Kilder til Sonarr og Radarr",
                 "Sætter søgekilder op ét sted og deler dem med Sonarr, Radarr og de andre."],
    "bazarr": ["Henter undertekster",
               "Finder undertekster til de film og serier, som Sonarr og Radarr holder styr på."],
    "lidarr": ["Holder styr på musik",
               "Følger dine kunstnere og ordner din musiksamling."],
    "jellyseerr": ["Ønskeliste til film og serier",
                   "Familien kan ønske film og serier, som så sendes videre til Sonarr og Radarr."],
    "overseerr": ["Ønskeliste til film og serier",
                  "Familien kan ønske film og serier til Plex, som så sendes videre til Sonarr og Radarr."],
    "tautulli": ["Statistik over Plex",
                 "Viser, hvem der ser hvad på din Plex-server, og hvornår."],
    "kavita": ["Læs bøger og tegneserier",
               "Din egen læsestue til e-bøger, tegneserier og manga i browseren."],
    "calibre-web": ["Din e-bogsamling i browseren",
                    "Gennemse, læs og hent e-bøger fra et Calibre-bibliotek."],
    "photoprism": ["Gennemse dine billeder",
                   "Ordner og viser din billedsamling med søgning efter steder, datoer og motiver."],
    "n8n": ["Automatik mellem tjenester",
            "Byg arbejdsgange, der henter, flytter og sender data mellem programmer, uden at skrive kode."],
    "node-red": ["Automatik med byggeklodser",
                 "Forbind enheder og tjenester ved at trække streger mellem klodser. Meget brugt i smarte hjem."],
    "frigate": ["Kameraovervågning derhjemme",
                "Optager fra dine kameraer og genkender personer og biler lokalt. Virker bedst med en grafikchip."],
    "homebridge": ["Enheder ind i Apple Hjem",
                   "Får ting, der ikke selv kan, til at virke med HomeKit og Siri."],
    "esphome": ["Byg egne følere og kontakter",
                "Lav programmet til små ESP-kort, så de kan styres fra Home Assistant."],
    "nginxproxymanager": ["Pæne adresser til dine apps",
                          "Sender adresser videre til de rigtige apps og kan hente certifikater til https."],
    "wireguardeasy": ["Din egen VPN hjem",
                      "Kom sikkert ind på netværket derhjemme, når du er ude. Sættes op med en QR-kode."],
    "tailscale": ["Privat net mellem dine enheder",
                  "Forbinder telefon, computer og server sikkert, uden at åbne porte i routeren."],
    "cloudflared": ["Adgang udefra gennem Cloudflare",
                    "Gør udvalgte apps tilgængelige udefra uden at åbne porte. Kræver en konto hos Cloudflare."],
    "portainer": ["Avanceret styring af Docker",
                  "For øvede: se og styr containere i detaljer."],
    "grafana": ["Grafer over alt, der kan måles",
                "Lav oversigter og grafer ud fra databaser og følere."],
    "duplicati": ["Krypteret backup",
                  "Tager automatisk krypteret kopi af mapper til en anden disk eller en sky."],
    "freshrss": ["Nyheder samlet ét sted",
                 "Følg hjemmesider og blogs i en læser uden reklamer og algoritmer."],
    "memos": ["Hurtige noter",
              "Skriv korte noter og huskesedler og find dem igen på alle enheder."],
    "trilium": ["Din egen vidensbank",
                "Noter ordnet i et træ, med links, tabeller og søgning."],
    "linkwarden": ["Gem og ordn bogmærker",
                   "Saml links og behold en kopi af siden, hvis den forsvinder."],
    "actualbudget": ["Husholdningsbudget",
                     "Budget med kuverter, der følger med på alle enheder. Dine tal bliver hjemme."],
    "gitea": ["Din egen kodeserver",
              "Gem kode med historik, omtrent som GitHub, men hjemme."],
    "open-webui": ["Chat med sprogmodeller hjemme",
                   "En pæn chatside til Ollama og andre sprogmodeller."],
    "openwebui": ["Chat med sprogmodeller hjemme",
                  "En pæn chatside til Ollama og andre sprogmodeller."],
    "ollama": ["Kør sprogmodeller på maskinen",
               "Henter og kører sprogmodeller lokalt. Kræver meget hukommelse, gerne et grafikkort."],
    "stremio": ["Medieafspiller",
                "Saml film og serier fra dine tilføjelser ét sted."],
    "romm": ["Din spilsamling",
             "Ordn og spil gamle spil fra din egen samling."],
}

# The app the banner recommends: the first of these that the store has, can be installed and is not there yet.
HERO = {
    "immich": [["Dine billeder, hjemme hos dig selv", "Immich henter billederne fra telefonen, finder ansigter og steder, og intet forlader huset."],
               ["Your photos, at home with you", "Immich takes the pictures off your phone, finds faces and places, and nothing leaves the house."]],
    "jellyfin": [["Din egen biograf", "Jellyfin viser dine film og serier på tv, telefon og computer. Uden abonnement."],
                 ["Your own cinema", "Jellyfin shows your films and series on the TV, phone and computer. No subscription."]],
    "nextcloud": [["Din egen sky", "Nextcloud holder filer, kalender og kontakter ens på alle enheder, uden en konto hos nogen."],
                  ["Your own cloud", "Nextcloud keeps files, calendar and contacts the same on every device, with no account anywhere."]],
    "vaultwarden": [["Alle adgangskoder ét sikkert sted", "Vaultwarden gemmer familiens koder hjemme og virker med Bitwarden-apps."],
                    ["Every password in one safe place", "Vaultwarden keeps the family's passwords at home and works with the Bitwarden apps."]],
    "syncthing": [["Mapper, der altid er ens", "Syncthing kopierer direkte mellem dine maskiner, uden en sky imellem."],
                  ["Folders that stay the same", "Syncthing copies straight between your machines, with no cloud in between."]],
    "uptimekuma": [["Få besked, når noget går ned", "Uptime Kuma holder øje med dine tjenester og siger til, hvis de ikke svarer."],
                   ["Hear when something goes down", "Uptime Kuma watches your services and tells you when they stop answering."]],
    "navidrome": [["Din musik, hvor du vil", "Navidrome spiller din egen samling på telefonen og i browseren."],
                  ["Your music, wherever you like", "Navidrome plays your own collection on the phone and in the browser."]],
}

# The store's own categories -> the chips of the page. The store has no category for files, so those are named here.
CATEGORIES = [["media", "Medier"], ["files", "Filer"], ["home", "Hus"], ["net", "Netværk"], ["tools", "Værktøj"],
              ["office", "Kontor"], ["ai", "AI"]]
BY_CATEGORY = {"Media": "media", "Home": "home", "Networking": "net", "Developer": "tools", "AI": "ai",
               "Productivity": "office", "Finance": "office", "Social": "office"}
BY_APP = {**dict.fromkeys(("nextcloud", "syncthing", "resilio-sync", "alist", "alist-sync", "openlist", "hfs", "webdav",
                           "filedrop", "psitransfer", "pingvin-share", "snapdrop", "copyparty", "clumoove", "duplicati"), "files"),
          **dict.fromkeys(("netdata", "glances", "vaultwarden", "2fauth"), "tools")}


def render(ctx):
    tabs = "".join(
        f'<button type="button" role="tab" id="stTab-{key}" aria-controls="stPane-{key}" aria-selected="{"true" if key == "shop" else "false"}">'
        f'<span>{label}</span>{badge}</button>'
        for key, label, badge in (("shop", "Butik", ""), ("mine", "Mine apps", '<i class="st-count" id="stMineCount" hidden></i>'),
                                  ("own", "Egen app", "")))
    return (
        f'<div class="tabs st-tabs" role="tablist" aria-label="Butik" id="stTabs">{tabs}</div>'
        '<section id="stPane-shop" role="tabpanel" aria-labelledby="stTab-shop">'
        f'<div id="stState">{verdict("", "Henter butikken…")}</div>'
        '<div id="stFront" hidden><div id="stHero"></div>'
        f'<div class="st-bar"><label class="st-search">{icon("search")}<span class="sr-only">Søg efter en app</span>'
        '<input type="search" id="stFind" autocomplete="off"></label>'
        '<div class="tabs st-cats" id="stCats" role="group" aria-label="Kategori"></div></div>'
        '<ul class="st-grid" id="stGrid"></ul>'
        '<p class="empty" id="stNone" hidden>Ingen apps passer. Prøv et andet ord, eller vælg Alle.</p>'
        '<p class="st-foot" id="stFoot"></p></div></section>'
        '<section id="stPane-mine" role="tabpanel" aria-labelledby="stTab-mine" hidden>'
        f'<div id="apVerdict">{verdict("", "Henter apps…")}</div><div id="apNotes"></div>'
        '<div id="apBar" class="st-bar" hidden><div class="tabs" id="apFilters" role="group" aria-label="Vis"></div>'
        f'<label class="st-search" id="apSearch" hidden>{icon("search")}<span class="sr-only">Søg efter en app</span>'
        '<input type="search" id="apFind" autocomplete="off" placeholder="Søg efter en app…"></label></div>'
        '<ul class="rows" id="apRows" hidden></ul><p class="empty" id="apNone" hidden>Ingen apps passer.</p>'
        '<div id="apCare"></div><div id="apMore"></div></section>'
        '<section id="stPane-own" role="tabpanel" aria-labelledby="stTab-own" hidden>'
        '<div id="owState"></div>'
        '<div class="two st-own" id="owForms"><form class="card ap-form" id="owCompose" novalidate>'
        '<h2>Indsæt en compose-fil</h2><p class="muted small">Har appen en færdig docker-compose.yml, så indsæt den her. '
        'Den bliver tjekket, før noget installeres.</p>'
        '<div class="st-f"><label for="owName">Navn</label><input class="field" id="owName" maxlength="60" autocomplete="off" placeholder="fx Paperless"></div>'
        '<div class="st-f"><label for="owText">Compose-fil</label>'
        '<textarea class="field st-code" id="owText" rows="12" spellcheck="false" autocapitalize="off" autocomplete="off" '
        'placeholder="services:&#10;  web:&#10;    image: nginx:1.29"></textarea></div>'
        '<div class="msg error" id="owError" role="alert" hidden></div>'
        f'<div class="actions st-own-act"><label class="btn quiet" for="owFile">{icon("file-text")}<span>Vælg en fil</span></label>'
        '<input type="file" id="owFile" class="sr-only" accept=".yml,.yaml,.txt">'
        '<button type="submit" class="btn primary" id="owCheck">Tjek og fortsæt</button></div></form>'
        '<div><section class="card" id="owSingle"><h2>Et enkelt program</h2><p class="muted small">Til én container, hvor du kender navnet '
        'på programpakken (Docker-image). Du vælger selv porte, mapper og indstillinger.</p>'
        f'<div class="actions st-own-act"><button type="button" class="btn" id="owImage">{icon("plus")}<span>Tilføj et program</span></button></div></section>'
        '<div id="owCatalog"></div></div></div></section>'
        '<noscript><p>Siden kræver JavaScript.</p></noscript>'
    )


CSS = page_apps.CSS + page_care.CSS + r"""
.st-tabs{margin-bottom:16px}
.st-tabs button{white-space:nowrap}
.st-count{font-style:normal;font-size:12px;min-width:20px;padding:0 6px;border-radius:10px;background:var(--sunk);color:var(--ink)}
.st-tabs button[aria-selected="true"] .st-count{background:var(--bg)}
.st-hero{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:24px;align-items:center;border-radius:var(--r-card);padding:30px 36px;margin-bottom:20px;color:var(--tile-ink);
 background:linear-gradient(120deg,var(--screen-glass),color-mix(in srgb,var(--screen-glass) 68%,var(--tile0)))}
.st-hero h2{font-size:30px;line-height:1.12;letter-spacing:-.03em;max-width:18ch;text-wrap:balance}
.st-hero p{color:var(--screen-ink);max-width:46ch;margin:10px 0 18px}
.st-hero .btn{background:var(--lamp-warm);border-color:var(--lamp-warm);color:var(--screen-glass);min-height:44px}
.st-hero .btn:hover{border-color:var(--tile-ink)}
.st-hero :focus-visible{outline-color:var(--tile-ink)}
.st-hero .st-ic{width:148px;height:148px;border-radius:34px;border:0;margin-right:14px}
.st-hero .st-ic img{padding:20px}
.st-hero .st-ic.letter{font-size:56px}
.st-bar{display:flex;gap:10px 16px;flex-wrap:wrap;align-items:center;margin-bottom:14px}
.st-bar .tabs{margin:0;gap:4px}
.st-search{display:flex;align-items:center;gap:10px;flex:0 1 270px;min-height:44px;padding:0 14px;border:1px solid var(--line);border-radius:var(--r);background:var(--panel);color:var(--ink2)}
.st-search:focus-within{outline:3px solid var(--accent);outline-offset:2px}
.st-search input{flex:1;min-width:0;border:0;background:transparent;color:var(--ink);height:40px;padding:0;outline:0}
.st-search input:focus-visible{outline:0}
.st-grid{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(304px,1fr));gap:12px}
.st-card{display:flex;align-items:center;gap:12px;background:var(--panel);border-radius:var(--r-card);padding:14px;min-width:0;min-height:86px}
.st-open{flex:1;min-width:0;display:flex;gap:14px;align-items:center;border:0;background:none;padding:0;text-align:left;border-radius:var(--r);min-height:56px}
.st-open>span:last-child{min-width:0}
.st-open b{display:block;font-weight:700;overflow-wrap:anywhere}
.st-open small{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;color:var(--ink2);font-size:13px;line-height:1.35;overflow-wrap:anywhere}
.st-open small.st-no{color:var(--bad)}
.st-open:hover b{color:var(--accent)}
.st-card>.btn{min-width:68px;flex:none}
.st-ic{width:54px;height:54px;border-radius:13px;border:1px solid var(--line);background:var(--tile-ink);display:grid;place-items:center;flex:none;overflow:hidden;font-weight:700;font-size:16px}
.st-ic img{width:100%;height:100%;object-fit:contain;padding:7px}
.st-ic.letter{background:var(--sunk);color:var(--ink)}
.st-spin{width:14px;height:14px;border-radius:50%;border:2px solid var(--ink2);border-top-color:transparent;animation:kw-spin .9s linear infinite;flex:none}
.st-foot{display:flex;gap:8px 14px;flex-wrap:wrap;align-items:center;margin-top:18px;color:var(--ink2);font-size:13px}
.st-welcome{max-width:560px;margin:8px auto;text-align:center}
.st-welcome>.st-ic{width:76px;height:76px;border-radius:20px;margin:0 auto 16px;border:0;background:transparent}
.st-welcome>.st-ic img{padding:0}
.st-welcome p{color:var(--ink2);margin:8px auto 18px;max-width:46ch}
.st-welcome ol{text-align:left;margin:0 0 18px}
.st-welcome .msg{text-align:left}
.st-welcome .actions{justify-content:center}

/* the app dialog */
.st-head{display:flex;gap:18px;align-items:flex-start;margin-bottom:18px}
.st-head .st-ic{width:76px;height:76px;border-radius:19px}
.st-head .st-ic img{padding:9px}
.st-head>div{min-width:0}
.st-head p{overflow-wrap:anywhere}
.st-part{border-top:1px solid var(--line);padding:14px 0 4px}
.st-part h3{margin-bottom:8px}
.st-part>p.hint{font-size:13px;color:var(--ink2);margin:-4px 0 10px}
.st-asks{list-style:none;margin:0 0 8px;padding:0}
.st-asks li{display:grid;grid-template-columns:14px minmax(0,1fr);gap:10px;align-items:baseline;padding:4px 0;overflow-wrap:anywhere}
.st-paths{list-style:none;margin:0 0 8px;padding:0;font-size:13px}
.st-paths li{padding:4px 0;overflow-wrap:anywhere;color:var(--ink2)}
.st-paths code{font-family:var(--mono);color:var(--ink)}
.st-fields{display:grid;gap:12px;margin-bottom:8px}
.st-fields label{display:block;font-weight:650;font-size:13.5px;overflow-wrap:anywhere}
.st-fields label small,.st-fields p.hint{display:block;font-weight:400;font-size:12.5px;color:var(--ink2)}
.st-fields .msg{margin:6px 0 0}
.st-in{display:flex;gap:6px;align-items:center;margin-top:4px}
.st-in .field{flex:1;min-width:0;max-width:none;margin:0}
.st-in.port .field{flex:0 1 140px}
.st-in .btn{flex:none;min-height:44px;padding:0 12px}
.st-code{font-family:var(--mono);font-size:12.5px;line-height:1.5;white-space:pre;overflow-wrap:normal;max-width:none;width:100%;tab-size:2}
.st-tips{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px;color:var(--ink2);max-height:180px;overflow:auto;background:var(--sunk);border-radius:var(--r);padding:10px 12px}
.st-recipe{max-height:260px}
.st-run .steps{margin:0 0 14px}
.st-check{display:flex;gap:12px;align-items:center;color:var(--ink2);padding:14px 0}

/* Mine apps */
.ap-row{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr) 80px 340px;gap:4px 14px;align-items:center;min-height:74px;padding:10px 0;border-bottom:1px solid var(--line)}
.ap-row .st-ic{width:44px;height:44px;border-radius:11px;font-size:14px}
.ap-row .st-ic img{padding:5px}
.ap-row .state{align-items:flex-start;min-width:0}
.ap-row .state .st{margin-top:5px}
.ap-row .state small{display:block;color:var(--ink2);font-size:12.5px}
.ap-row .state small.new{color:var(--accent);font-weight:650}
.ap-use{font-size:13px;color:var(--ink2)}
.ap-use b{display:block;font-weight:400;white-space:nowrap}
.ap-acts{display:flex;gap:6px;justify-content:flex-end;align-items:center;flex-wrap:wrap}
.ap-acts .btn{min-height:44px}
.ap-acts .locked{border:0;padding:0}
.ap-row>.job{grid-column:1/-1;margin:2px 0 4px}
.drop button.ap-red{color:var(--bad)}
.ap-acts .drop button{white-space:normal}
.ap-acts .drop{width:max-content;max-width:min(300px,calc(100vw - 32px))}
.menu.up>.drop{top:auto;bottom:calc(100% + 6px)}
#apMore{margin-top:30px}
.ap-clean{display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap;padding:12px 16px;background:var(--panel);border-radius:var(--r-card)}
.ap-clean p{flex:1 1 260px;color:var(--ink2);font-size:13px}

/* Egen app */
.st-own{grid-template-columns:minmax(0,1.4fr) minmax(0,1fr)}
.st-own>div{display:grid;gap:12px;align-content:start;min-width:0}
.st-own h2{margin-bottom:4px}
.st-f{margin-top:12px}
.st-f label{display:block;font-weight:650;font-size:13.5px;margin-bottom:4px}
.st-own .field{max-width:none;width:100%}
.st-own-act{margin-top:12px;justify-content:space-between}
#owSingle .st-own-act{justify-content:flex-start}
label.btn:focus-within,#owFile:focus-visible+button{outline:3px solid var(--accent);outline-offset:2px}
.ap-cat{display:grid;gap:8px}
.ap-cat button{display:flex;gap:12px;align-items:flex-start;text-align:left;border:1px solid var(--line);border-radius:var(--r);background:var(--panel);padding:12px;min-height:64px}
.ap-cat button:hover{border-color:var(--accent)}
.ap-cat b,.ap-cat small{display:block}
.ap-cat small{color:var(--ink2);font-size:12.5px}

@media (max-width:1100px){
 .ap-row{grid-template-columns:minmax(0,1fr) auto;gap:6px 10px}
 .ap-row>.who{grid-column:1}
 .ap-row>.state{grid-column:2;grid-row:1;justify-self:end;max-width:42vw;font-size:13px}
 .ap-row>.ap-use{grid-column:1;padding-left:56px}
 .ap-row>.ap-use:empty{display:none}
 .ap-use b{display:inline}
 .ap-use b+b::before{content:" · "}
 .ap-row>.ap-acts{grid-column:1/-1;justify-content:flex-start;padding-left:56px}
 .ap-acts .menu{margin-left:auto}
}
@media (max-width:860px){.st-own{grid-template-columns:minmax(0,1fr)}}
@media (max-width:760px){
 .st-tabs{gap:4px}
 .st-tabs button,.st-cats button,#apFilters button{min-height:44px}
 .st-tabs button{flex:1;justify-content:center;padding:0 8px}
 .st-hero{grid-template-columns:minmax(0,1fr) auto;padding:22px 20px;gap:14px}
 .st-hero h2{font-size:23px}
 .st-hero p{font-size:14px;margin:8px 0 14px}
 .st-hero .st-ic{width:84px;height:84px;border-radius:22px;margin:0}
 .st-hero .st-ic img{padding:12px}
 .st-search{flex:1 1 100%}
 .st-grid{grid-template-columns:minmax(0,1fr)}
 .st-head{gap:12px}
 .st-head .st-ic{width:56px;height:56px;border-radius:14px}
 .ap-row>.ap-acts{padding-left:0}
 .ap-row>.ap-use{padding-left:56px}
}
@media (max-width:420px){
 .st-hero{padding:20px 16px;gap:10px}
 .st-hero .st-ic{width:64px;height:64px;border-radius:17px}
 .st-hero .st-ic img{padding:9px}
 .st-hero .st-ic.letter{font-size:26px}
 .st-in.secret{flex-wrap:wrap}
 .st-in.secret .field{flex:1 1 100%}
}
"""

_CORE = r"""
var $=function(id){return document.getElementById(id)};
var S={tab:'shop',d:null,err:'',apps:null,appsErr:'',appsOld:false,store:null,storeErr:'',features:null,removed:[],stats:{},pending:{},
  filter:'all',find:'',cat:'all',q:'',icons:{},was:null,wantOpen:null,wantEdit:null,watch:null,asking:false,setupErr:'',catalog:null,care:null,careErr:''};
var seen={};try{seen=JSON.parse(localStorage.getItem('kw-srv-seen')||'{}')||{}}catch(e){}
var en=KW.lang==='en';

function list(v){return Array.isArray(v)?v:[]}
function ok(){return !!(S.d&&S.d.ok)}
function apps(){return ok()?list(S.d.apps):[]}
function jobs(){return ok()?list(S.d.jobs):[]}
function dock(){return (ok()&&S.d.docker)||{}}
function every(){return list(S.apps)}
function byId(id){return apps().filter(function(a){return a.id===id})[0]}
function stackById(id){return every().filter(function(a){return a.kind==='stack'&&a.id===id})[0]}
function storeRow(id){return list(S.store&&S.store.apps).filter(function(a){return a.id===id})[0]}
function taken(id){return !!byId(id)||every().some(function(a){return a.id===id})}
/* what is on this machine under a store app's id */
function installedAs(sid){return every().filter(function(a){return a.kind==='stack'&&a.store_id===sid})[0]||every().filter(function(a){return a.kind!=='other'&&a.id===sid})[0]}
function pretty(id){return String(id||'').replace(/-/g,' ').replace(/^./,function(c){return c.toUpperCase()})}
function appName(id){var a=stackById(id)||byId(id),r=a?null:storeRow(id);return a?(a.name||a.id):r?r.name:pretty(id)}
function busyState(j){return !!j&&(j.state==='running'||j.state==='queued')}
function newest(id){
  var mine=jobs().filter(function(j){return j.app===id});
  return mine.filter(busyState)[0]||mine[0]||null;
}
/* The newest job of an app, when it is still under way or failed and not dismissed. */
function jobFor(id){var j=newest(id);return j&&(busyState(j)||(j.state==='failed'&&!seen[j.id]))?j:null}
function dismiss(j){seen[j.id]=1;try{localStorage.setItem('kw-srv-seen',JSON.stringify(seen))}catch(e){}render()}

/* ---------- talking to the machine ---------- */
function get(url){return KW.get(url).then(function(r){
  if(!r||r.ok===false){var e=new Error(t((r&&r.error)||'Det lykkedes ikke.'));e.raw=(r&&r.error)||'';throw e}
  return r;
})}
function act(body){
  return KW.post('/api/server/action',body).then(function(r){
    if(!r||!r.ok){var e=new Error(t((r&&r.error)||'Det lykkedes ikke.'));e.raw=(r&&r.error)||'';throw e}
    return r;
  });
}
function run(key,body,done){
  S.pending[key]=1;render();
  function end(){delete S.pending[key];render();KW.store.refresh();loadApps();loadRemoved()}
  return act(body).then(function(r){
    var failed=list(r.failed);
    if(failed.length)KW.toast(failed.map(function(x){return (x.image||x.id||'')+': '+t(x.error||'Det lykkedes ikke.')}).join(' · '),'bad');
    else KW.toast(r.job?t('Startet. Du kan følge med her på siden.'):(typeof done==='function'?done(r):done)||t('Færdig.'));
    end();return r;
  },function(e){KW.toast(e.message,'bad');end();return null});
}
function ask(q){return q?KW.confirm(q):Promise.resolve(true)}

/* ---------- loading ---------- */
var loading={};
function load(key,url,done){
  if(loading[key]){loading[key]=2;return}
  loading[key]=1;
  get(url).then(function(r){done(r,null)},function(e){done(null,e)}).then(function(){
    var again=loading[key]===2;loading[key]=0;render();next();
    if(again)load(key,url,done);
  });
}
function loadApps(){load('apps','/api/apps',function(r,e){
  if(r){
    S.apps=list(r.apps);S.appsErr='';
    if(S.appsOld){S.appsOld=false;loadStore();loadFeatures()} /* the button was pressed meanwhile */
  }
  else{S.appsErr=e.message;S.appsOld=isOld(e)}
})}
/* right after an update of Kiosk Warden the machine still has the server part from before: it lists the apps it knows, but
   not the store and what came with it, until somebody presses the button under Updates */
function isOld(e){return /^(Ukendt handling|Unknown action)/.test(e.raw||'')}
function loadStore(){load('store','/api/apps/store',function(r,e){if(r){S.store=r;S.storeErr=''}else{S.storeErr=e.message;if(isOld(e))S.appsOld=true}})}
function loadFeatures(){load('features','/api/apps/features',function(r){S.features=r?list(r.features):[]})}
function loadRemoved(){load('removed','/api/apps/removed',function(r){if(r)S.removed=list(r.removed)})}

/* ---------- first visit: the package for apps, then the store's list ---------- */
function composeRow(){return list(S.features).filter(function(f){return f.id==='compose'})[0]}
function composeMissing(){var f=composeRow();return !!f&&!f.installed}
var wantMemory=0;
function wanted(){var at=wantMemory;try{at=Number(localStorage.getItem('kw-store-setup'))||at}catch(e){}return Date.now()-at<3600000}
function want(on){wantMemory=on?Date.now():0;try{if(on)localStorage.setItem('kw-store-setup',String(wantMemory));else localStorage.removeItem('kw-store-setup')}catch(e){}}
function fetchStore(){
  want(true);S.setupErr='';
  ['feature','store'].forEach(function(id){var j=newest(id);if(j&&j.state==='failed'){seen[j.id]=1}});
  next();render();
}
/* one step at a time, and only what the button asked for */
function next(){
  if(!wanted()||S.asking||!ok()||S.features===null||S.store===null)return;
  if(S.store.fetched&&!composeMissing()&&!S.refreshAsked){want(false);return}
  if(busyState(newest('feature'))||busyState(newest('store'))||S.store.job)return;
  var body=composeMissing()?{do:'feature',verb:'install',name:'compose'}:{do:'store',verb:'refresh'};
  S.asking=true;S.refreshAsked=false;render();
  act(body).catch(function(e){want(false);S.setupErr=e.message}).then(function(){S.asking=false;KW.store.refresh();render()});
}
function refreshStore(){S.refreshAsked=true;fetchStore()}

/* ---------- small building blocks ---------- */
function button(label,icon,fn,cls,off){return el('button',{type:'button',class:'btn'+(cls?' '+cls:''),disabled:!!off,onclick:fn},icon?KW.icon(icon):null,label)}
function link(label,icon,href,cls){return el('a',{class:'btn'+(cls?' '+cls:''),href:href,target:'_blank',rel:'noopener'},icon?KW.icon(icon):null,label)}
function mark(name){return String(name).replace(/[^A-Za-z0-9ÆØÅæøå ]+/g,' ').trim().split(/\s+/).slice(0,2).map(function(w){return w.charAt(0)}).join('').toUpperCase()||'?'}
/* An app's picture: its own, else the store's (fetched when it comes into view), else its letters. */
function pic(sid,name,own){
  var box=el('span',{class:'st-ic letter','aria-hidden':'true','data-pic':sid||null},mark(name));
  var src=own&&/^data:image\/(png|webp|svg\+xml);base64,/.test(own)?own:S.icons[sid];
  if(src)fill(box,src);
  else if(sid&&storeRow(sid)&&storeRow(sid).icon){if(watcher){box.dataset.name=name;watcher.observe(box)}else needIcon(sid)}
  return box;
}
function fill(box,src){box.classList.remove('letter');box.replaceChildren(el('img',{src:src,alt:''}))}
var asked={},queue=[],queueTimer=0,fetching=false;
function needIcon(sid){
  if(!sid||asked[sid])return;
  asked[sid]=1;queue.push(sid);
  clearTimeout(queueTimer);queueTimer=setTimeout(flush,40);
}
function flush(){
  if(fetching||!queue.length)return;
  var ids=queue.splice(0,24);fetching=true;
  get('/api/apps/store/icons?ids='+encodeURIComponent(ids.join(','))).then(function(r){
    ids.forEach(function(sid){
      var src=r.icons&&r.icons[sid];if(!src)return;
      S.icons[sid]=src;
      document.querySelectorAll('[data-pic="'+sid+'"]').forEach(function(box){if(!box.querySelector('img'))fill(box,src)});
    });
  },function(){ids.forEach(function(sid){delete asked[sid]})}).then(function(){fetching=false;flush()});
}
var watcher=window.IntersectionObserver?new IntersectionObserver(function(entries){
  entries.forEach(function(e){if(e.isIntersecting){watcher.unobserve(e.target);var sid=e.target.dataset.pic;if(S.icons[sid])fill(e.target,S.icons[sid]);else needIcon(sid)}});
},{rootMargin:'300px'}):null;

/* Only a changed row is rebuilt, so an open menu and the focus stay put. */
function keyed(box,items,sigOf,build){
  var old={};
  Array.prototype.forEach.call(box.children,function(c){old[c.dataset.key]=c});
  var prev=null;
  items.forEach(function(r){
    var sig=sigOf(r),node=old[r.key];
    delete old[r.key];
    if(!node||node.dataset.sig!==sig){
      var fresh=build(r);fresh.dataset.key=r.key;fresh.dataset.sig=sig;
      if(node)node.replaceWith(fresh);
      node=fresh;
    }
    var want=prev?prev.nextSibling:box.firstChild;
    if(want!==node)box.insertBefore(node,want);
    prev=node;
  });
  Object.keys(old).forEach(function(k){old[k].remove()});
}
function webUrlOf(a){
  var w=a&&a.web;if(!w)return null;
  return webUrl({web_port:w.port,web_path:w.path,web_https:w.scheme==='https'});
}
"""

_SHOP = r"""
/* ---------- the store ---------- */
function line(r){return !en&&DA[r.id]?DA[r.id][0]:r.tagline||''}
function about(r){return !en&&DA[r.id]?DA[r.id][1]:r.tagline||''}
function catOf(r){return BY_APP[r.id]||BY_CATEGORY[r.category]||'tools'}
function catName(key){var c=CATEGORIES.filter(function(x){return x[0]===key})[0];return c?t(c[1]):''}
var RANK={};Object.keys(DA).forEach(function(id,i){RANK[id]=i});
function shelf(){
  return list(S.store&&S.store.apps).slice().sort(function(a,b){
    var x=(a.level==='block'?1e5:0)+(a.id in RANK?RANK[a.id]:1e4),y=(b.level==='block'?1e5:0)+(b.id in RANK?RANK[b.id]:1e4);
    return x-y||a.name.localeCompare(b.name,KW.locale);
  });
}

function retry(){return button(t('Prøv igen'),'refresh',function(){KW.store.refresh();loadFeatures();loadStore();loadApps()},'big')}
function setupBox(d){
  if(!d||d.ok||!d.setup)return null;
  return el('div',{class:'empty'},el('h2',null,d.reason==='old'?t('Sådan opdaterer du serverdelen'):t('Sådan slår du apps til')),
    el('p',null,t('Kør denne kommando én gang i en terminal på maskinen. Den spørger om maskinens adgangskode. Resten af Kiosk Warden virker som før.')),
    el('div',{class:'cmd'},el('code',null,d.setup),button(t('Kopiér'),'copy',function(){KW.copy(d.setup)})),
    button(t('Tjek igen'),'refresh',function(){KW.store.refresh()}));
}
/* why nothing can be installed right now, as the sentence for the top: null when apps work */
function trouble(){
  var d=S.d;
  if(!d)return S.err?{kind:'unk',title:t('Vi ved ikke, hvad der kører'),text:S.err,actions:[retry()]}:{kind:'',title:t('Henter apps…')};
  if(!d.ok&&d.setup)return {kind:'off',title:d.reason==='old'?t('Serverdelen skal opdateres'):t('Apps er ikke sat op'),
    text:d.reason==='old'?t('Den del af Kiosk Warden, der styrer apps, er for gammel. Skærmen kører videre som før.'):t('Maskinen styrer kun skærmen. Den kan også køre små programmer, fx til dit smarte hjem.')};
  if(d.updating)return {kind:'act',title:t('Serverdelen opdaterer sig selv'),text:t('Det tager under et minut. Siden kommer frem af sig selv.')};
  if(!d.ok)return {kind:'unk',title:t('Maskinen svarer ikke lige nu'),text:t(d.error||''),actions:[retry()]};
  var docker=d.docker||{};
  if(docker.installed===false&&!composeMissing())return {kind:'off',title:t('Docker er ikke installeret'),text:t('Apps kan først bruges, når Docker er installeret på maskinen.'),actions:[retry()]};
  if(!docker.ok&&docker.installed!==false)return {kind:'bad',title:t('Docker kører ikke'),text:t('Ingen apps kan startes eller stoppes. Prøv at genstarte Docker under Ydelse.'),
    actions:[el('a',{class:'btn big',href:'/machine'},t('Gå til Ydelse'))]};
  return null;
}
function updateLink(){return el('a',{class:'btn big primary',href:'/updates'},t('Gå til Opdateringer'))}
/* the same for what only the new server part can do */
function waitsForUpdate(){
  return S.appsOld?{kind:'warn',title:t('Serverdelen venter på en opdatering'),text:t('Butikken og nye apps virker først, når serverdelen er opdateret. De apps, du har, kører videre imens.'),actions:[updateLink()]}:null;
}
function needsStore(){return composeMissing()||(!!S.store&&!S.store.fetched)}

/* the first visit: one button, then the steps */
function welcome(){
  var fj=newest('feature'),sj=newest('store'),missing=composeMissing(),working=S.asking||busyState(fj)||busyState(sj)||!!(S.store&&S.store.job);
  var failed=[fj,sj].filter(function(j){return j&&j.state==='failed'&&!seen[j.id]})[0];
  var steps=[];
  if(missing||busyState(fj)||(failed&&failed===fj))steps.push({title:t('Installér pakken til apps'),
    text:busyState(fj)?KW.say(fj.step):t('Docker Compose fra Ubuntu. Skærmen og reserven kører videre imens.'),state:failed&&failed===fj?'fail':busyState(fj)?'busy':''});
  steps.push({title:t('Hent listen over apps'),text:busyState(sj)?KW.say(sj.step):t('Cirka 180 apps med billeder. Det tager et par minutter.'),
    state:failed&&failed===sj?'fail':busyState(sj)?'busy':''});
  var box=el('div',{class:'card st-welcome'},
    el('span',{class:'st-ic','aria-hidden':'true'},el('img',{src:STORE_ICON,alt:''})),
    el('h2',null,working?t('Henter appbutikken'):t('Hent appbutikken')),
    el('p',null,working?t('Du kan lukke siden. Det fortsætter på maskinen.'):t('Butikken er ikke hentet endnu. Tryk én gang, så bliver alt sat klar.')),
    KW.steps(steps),
    S.setupErr||failed?el('div',{class:'msg error',role:'alert'},el('div',null,S.setupErr||KW.say(failed.error||'Det lykkedes ikke.'))):null,
    el('div',{class:'actions'},
      working?null:button(failed||S.setupErr?t('Prøv igen'):t('Hent appbutikken'),'download',fetchStore,'primary big'),
      failed?button(t('Vis log'),'file-text',function(){KW.log('job',failed.id,t('Log'))},'quiet'):null));
  return box;
}

function recommended(){
  var found=Object.keys(HERO).map(storeRow).filter(function(r){return r&&r.level!=='block'&&!installedAs(r.id)&&!jobFor(r.id)});
  return found[0]||null;
}
function hero(){
  var r=S.apps?recommended():null;
  KW.region($('stHero'),r?[r.id,!!r.icon]:'none',function(){
    if(!r)return null;
    var words=HERO[r.id][en?1:0];
    return el('div',{class:'st-hero'},el('div',null,el('h2',null,words[0]),el('p',null,words[1]),
      button(t('Installér {0}',r.name),null,function(){openApp(r.id)})),pic(r.id,r.name));
  });
}
function cardState(r){
  var have=installedAs(r.id),job=jobFor(have?have.id:r.id);
  return {have:have,job:busyState(job)?job:null,url:have?webUrlOf(have):null};
}
function card(r){
  var s=cardState(r),go=function(){openApp(r.id)},side;
  if(s.job)side=el('button',{type:'button',class:'btn',onclick:go,'aria-label':t('Se, hvor langt {0} er',r.name)},el('span',{class:'st-spin','aria-hidden':'true'}),t('Installerer…'));
  else if(s.have&&s.url&&s.have.running)side=el('a',{class:'btn',href:s.url,target:'_blank',rel:'noopener','aria-label':t('Åbn {0}',r.name)},t('Åbn'));
  else if(s.have)side=el('button',{type:'button',class:'btn quiet',onclick:go},t('Installeret'));
  else if(r.level==='block')side=el('button',{type:'button',class:'btn quiet',onclick:go,'aria-label':t('Hvorfor kan {0} ikke installeres?',r.name)},t('Hvorfor ikke?'));
  else side=el('button',{type:'button',class:'btn',onclick:go,'aria-label':t('Hent {0}',r.name)},t('Hent'));
  return el('li',{class:'st-card'},el('button',{type:'button',class:'st-open',onclick:go},pic(r.id,r.name),
    el('span',null,el('b',null,r.name),el('small',null,line(r)),r.level==='block'&&!s.have?el('small',{class:'st-no'},t('Kan ikke installeres her')):null)),side);
}
function chips(all){
  var box=$('stCats'),have={};
  all.forEach(function(r){have[catOf(r)]=1});
  var rows=[['all','Alle']].concat(CATEGORIES.filter(function(c){return have[c[0]]}));
  KW.region(box,rows.map(function(c){return c[0]}),function(){
    return rows.map(function(c){return el('button',{type:'button','data-cat':c[0],onclick:function(){S.cat=c[0];render()}},t(c[1]))});
  });
  Array.prototype.forEach.call(box.children,function(b){b.setAttribute('aria-pressed',String(b.dataset.cat===S.cat))});
}
function shop(){
  var why=trouble()||waitsForUpdate(),front=$('stFront'),state=$('stState');
  var first=!why&&needsStore(),waiting=!why&&!first&&(S.features===null||!S.store);
  front.hidden=!!why||first||waiting;
  state.hidden=!front.hidden;
  if(why){KW.region(state,['why',why.kind,why.title,why.text],function(){
    return [el('header',{class:'verdict'},el('div',null,el('h1',null,why.kind?el('span',{class:'mark'},KW.shape(why.kind)):null,el('span',null,why.title)),why.text?el('p',null,why.text):null),
      why.actions?el('div',{class:'actions'},why.actions):null),setupBox(S.d)];
  });return}
  if(first){
    var fj=newest('feature'),sj=newest('store');
    KW.region(state,['first',composeMissing(),S.asking,S.setupErr,fj&&[fj.id,fj.state,fj.step,!!seen[fj.id]],sj&&[sj.id,sj.state,sj.step,!!seen[sj.id]],S.store&&S.store.job],welcome);
    return;
  }
  if(waiting){KW.region(state,['wait',S.storeErr],function(){
    return el('header',{class:'verdict'},el('div',null,el('h1',null,el('span',null,S.storeErr?t('Butikken kunne ikke læses'):t('Henter butikken…'))),S.storeErr?el('p',null,S.storeErr):null),
      S.storeErr?el('div',{class:'actions'},retry()):null);
  });return}
  state.dataset.sig='';
  var all=shelf();
  hero();chips(all);
  var find=$('stFind'),hint=t('Søg blandt {0} apps',all.length);
  if(find.placeholder!==hint)find.placeholder=hint;
  var q=S.q,shown=all.filter(function(r){
    return (S.cat==='all'||catOf(r)===S.cat)&&(!q||(r.name+' '+r.id+' '+r.tagline+' '+line(r)).toLowerCase().indexOf(q)>=0);
  });
  keyed($('stGrid'),shown.map(function(r){var s=cardState(r);return {key:r.id,r:r,sig:[r.name,r.level,r.icon,!!s.have,s.have&&s.have.running,s.url,!!s.job]}}),
    function(x){return JSON.stringify(x.sig)},function(x){return card(x.r)});
  $('stNone').hidden=!!shown.length;
  var sj=jobFor('store'),newer=S.store.release&&S.store.wanted&&S.store.release!==S.store.wanted;
  KW.region($('stFoot'),[S.store.refreshed,newer,sj&&[sj.id,sj.state,sj.step]],function(){
    if(busyState(sj))return [el('span',{class:'st-spin','aria-hidden':'true'}),el('span',null,t('Henter butikken igen: {0}',KW.say(sj.step)))];
    return [el('span',null,sj?t('Butikken kunne ikke hentes igen. {0}',KW.say(sj.error)):newer?t('Der er en nyere udgave af butikken.'):t('Listen er hentet {0}.',KW.clock(S.store.refreshed))),
      button(newer?t('Opdatér butikken'):t('Hent butikken igen'),'refresh',refreshStore,'quiet')];
  });
}
$('stFind').addEventListener('input',function(){S.q=this.value.trim().toLowerCase();render()});
"""

_SETUP = r"""
/* ---------- one app: what it gets, what to fill in, install and follow ---------- */
function say(a){return en?(a.en||a.text):a.text}
function setHash(h){history.replaceState(null,'',location.pathname+h)}
function openDialog(o){
  if(S.dialog)S.dialog.close();
  var d=KW.dialog({title:o.title,sub:o.sub,body:o.body,foot:o.foot,wide:true,onclose:function(){
    if(S.dialog===d){S.dialog=null;S.watch=null}
    if(o.hash&&location.hash===o.hash)setHash(S.tab==='mine'?'#mine':S.tab==='own'?'#egen':'');
  }});
  S.dialog=d;
  if(o.hash)setHash(o.hash);
  return d;
}
function closeButton(d,label){return el('button',{type:'button',class:'btn',onclick:function(){d.close()}},label||t('Luk'))}
function checking(text){return el('p',{class:'st-check',role:'status'},el('span',{class:'st-spin','aria-hidden':'true'}),text)}

function openApp(sid){
  var r=storeRow(sid);if(!r)return;
  var have=installedAs(sid),id=have?have.id:sid,job=jobFor(id);
  var head=el('div',{class:'st-head'},pic(sid,r.name),el('div',null,el('p',null,about(r)),
    el('p',{class:'muted small'},[catName(catOf(r)),r.version?t('udgave {0}',r.version):''].filter(Boolean).join(' · '))));
  var box=el('div'),d=openDialog({title:r.name,body:[head,box],foot:[],hash:'#app='+sid});
  d.foot.hidden=true;
  var again=function(){openApp(sid)};
  if(job&&(busyState(job)||job.what==='stack-install'))follow(d,box,id,r.name,job.id,again);
  else if(have)installed(d,box,have);
  else check(d,box,sid,r);
}
function installed(d,box,have){
  var url=webUrlOf(have);
  box.replaceChildren(el('div',{class:'banner ok'},KW.shape(have.running?'ok':'off'),el('div',null,have.running?t('Installeret og kører.'):t('Installeret, men stoppet.'))));
  d.set('foot',[closeButton(d),button(t('Se under Mine apps'),null,function(){d.close();goMine()}),
    have.kind==='stack'?button(t('Indstillinger'),'settings',function(){openSettings(have.id)}):null,
    url&&have.running?link(t('Åbn'),'external-link',url,'primary'):null]);
}
function check(d,box,sid,r){
  box.replaceChildren(checking(t('Undersøger, hvad appen skal bruge…')));
  get('/api/apps/store/app?id='+encodeURIComponent(sid)).then(function(desc){
    if(S.dialog!==d)return;
    setup(d,box,desc,{mode:'install',base:{store_id:sid},name:r.name,again:function(){openApp(sid)}});
  },function(e){
    if(S.dialog!==d)return;
    box.replaceChildren(el('div',{class:'msg error',role:'alert'},el('div',null,e.message)));
    d.set('foot',[closeButton(d),button(t('Prøv igen'),'refresh',function(){check(d,box,sid,r)},'primary')]);
  });
}

/* ---------- secrets ---------- */
function random(n,abc){
  var a=new Uint32Array(n);crypto.getRandomValues(a);
  return Array.prototype.map.call(a,function(x){return abc.charAt(x%abc.length)}).join('');
}
function newSecret(like){
  like=String(like||'');
  if(/^base64:/.test(like))return 'base64:'+btoa(String.fromCharCode.apply(null,crypto.getRandomValues(new Uint8Array(32))));
  if(/^[0-9a-f]{32,}$/i.test(like))return random(like.length,'0123456789abcdef');
  return random(32,'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789');
}
function looksSecret(row){return row.secret&&!/^(true|false|yes|no|on|off|\d{1,6}|\/.*|https?:\/\/[^@]*)$/i.test(row.value||'')}
/* a key the user gets from somebody else: an invented one would only be wrong */
function fromOthers(key){return /api_?key|apikey|token|claim|license|licence|client_?secret|auth_?key|access_?key/i.test(key)}
function escapeRe(s){return String(s).replace(/[.*+?^${}()|[\]\\]/g,'\\$&')}
/* the password written into the recipe itself (a health check, a command): then a new one would not fit */
function fixedInRecipe(compose,value){return !!value&&new RegExp('(requirepass[ =]+|password=|\\s-p)'+escapeRe(value)+'(?![A-Za-z0-9])','i').test(compose||'')}
function secretInput(label,value,opts){
  var input=el('input',{type:'password',class:'field',autocomplete:'new-password',autocapitalize:'off',spellcheck:'false',placeholder:opts.placeholder||null,'aria-label':label});
  input.value=value||'';
  var show=el('button',{type:'button',class:'btn',onclick:function(){var hide=input.type!=='password';input.type=hide?'password':'text';show.lastChild.textContent=hide?t('Vis'):t('Skjul')}},el('span',null,t('Vis')));
  return {input:input,node:el('div',{class:'st-in secret'},input,show,
    button(t('Kopiér'),null,function(){if(input.value)KW.copy(input.value)}),
    opts.fresh?button(t('Ny'),null,function(){input.value=newSecret(opts.like);input.type='text';show.lastChild.textContent=t('Skjul')}):null)};
}

/* ---------- the form: used for a new app from the store, from a compose file, and for an installed one ---------- */
function setup(d,box,desc,o){
  var edit=o.mode==='edit',asks=list(desc.asks);
  var blocked=asks.filter(function(a){return a.level==='block'}),warns=asks.filter(function(a){return a.level==='warn'});
  var recipe=el('pre',{class:'logview st-recipe',tabindex:'0'},desc.compose||'');
  var recipeBox=desc.compose?el('details',null,el('summary',null,KW.icon('file-text'),t('Opskriften (compose)')),recipe,button(t('Kopiér opskriften'),'copy',function(){KW.copy(desc.compose)},'quiet')):null;
  if(blocked.length){
    box.replaceChildren(el('div',{class:'banner bad'},KW.shape('bad'),el('div',null,el('b',null,edit?t('Ændringen kan ikke gemmes'):t('Kan ikke installeres på Kiosk')))),
      el('p',null,t('Appen beder om adgang, der kunne skade huset, netværket eller reserven. Derfor siger Kiosk Warden nej:')),
      el('ul',{class:'st-asks'},blocked.map(function(a){return el('li',null,KW.shape('bad'),el('span',null,say(a)))})),
      el('div',{class:'ap-form'},recipeBox));
    d.set('foot',[closeButton(d)]);
    return;
  }
  var err=el('div',{class:'msg error',role:'alert',hidden:true});
  var parts=[];
  function part(title,hint){var kids=Array.prototype.slice.call(arguments,2).filter(Boolean);
    if(kids.length)parts.push(el('div',{class:'st-part'},el('h3',null,title),hint?el('p',{class:'hint'},hint):null,kids))}
  var ports=list(desc.ports),folders=list(desc.folders),env=list(desc.env),services=list(desc.services);

  /* access, in plain words */
  var access=warns.map(function(a){return ['warn',say(a)]}).concat(asks.filter(function(a){return a.level==='ok'&&!/^var:/.test(a.key)}).map(function(a){return ['ok',say(a)]}));
  if(folders.some(function(f){return !f.shared}))access.push(['ok',t('Sine egne mapper til data.')]);
  var open=ports.filter(function(p){return p.host!=null}).length;
  if(open)access.push(['ok',t('Kan nås fra hjemmenetværket på sine porte.')]);
  if(!warns.length)access.push(['ok',t('Ingen adgang til resten af maskinen.')]);
  var accept=el('input',{type:'checkbox'});
  var acceptRow=el('label',{class:'choice'},accept,el('span',null,el('b',null,t('Ja, giv appen den adgang'))));
  acceptRow.hidden=edit||!warns.length;
  part(t('Det får appen adgang til'),warns.length?t('Læs de gule punkter. Sig kun ja, hvis du stoler på appen.'):null,
    el('ul',{class:'st-asks'},access.map(function(a){return el('li',null,KW.shape(a[0]),el('span',null,a[1]))})),acceptRow);

  /* where the data goes */
  var places=list(desc.places),placeBox=el('select',{class:'field',id:'stPlace','aria-label':t('Gem data på')},places.map(function(p){return el('option',{value:p.id},t(p.name))}));
  placeBox.value=desc.place;
  placeBox.addEventListener('change',function(){
    /* the folders move with the place: ask the machine again */
    var spec=Object.assign({},o.base,{place:placeBox.value,id:fId.value.trim()||desc.id});
    box.replaceChildren(checking(t('Undersøger, hvad appen skal bruge…')));
    d.set('foot',[closeButton(d)]);
    act({do:'stack',verb:'check',spec:spec}).then(function(r){if(S.dialog===d)setup(d,box,r,o)},
      function(e){if(S.dialog===d){setup(d,box,desc,o);KW.toast(e.message,'bad')}});
  });
  var paths=el('ul',{class:'st-paths'},folders.map(function(f){
    return el('li',null,el('code',null,f.path),el('div',null,[f.shared?t('Dine filer'):t('Appens egne data'),f.read_only?t('Kun læse'):'',f.help].filter(Boolean).join(' · ')));
  }));
  part(t('Her gemmes data'),null,places.length>1&&!edit?placeBox:null,
    folders.length>4?el('div',{class:'ap-form'},el('details',null,el('summary',null,t('{0} mapper',folders.length)),paths)):folders.length?paths:el('p',{class:'muted'},t('Appen gemmer ingen data.')));

  /* ports */
  var portRows=ports.filter(function(p){return p.host!=null}).map(function(p){
    var main=desc.web&&p.default===desc.web.port;
    var input=el('input',{type:'number',class:'field',min:'1',max:'65535',inputmode:'numeric','aria-label':t('Port {0} i appen',p.container)});
    input.value=!p.free&&p.suggested?p.suggested:p.host;
    var note=null;
    if(!p.free)note=el('div',{class:'msg warn'},KW.shape('warn'),el('div',null,p.suggested?t('Porten {0} bruges allerede af {1}. Vi har valgt {2} i stedet.',p.host,KW.say(p.used_by),p.suggested):t('Porten {0} bruges allerede af {1}. Vælg en anden.',p.host,KW.say(p.used_by))));
    var label=(main?t('Appens side'):p.help||t('Port {0} i appen',p.container));
    return {p:p,input:input,node:el('div',null,el('label',null,label,el('small',null,[main&&p.help?p.help:'',t('{0} i appen, {1}',p.container,p.proto.toUpperCase())].filter(Boolean).join(' · ')),
      el('span',{class:'st-in port'},input)),note)};
  });
  part(t('Port på Kiosk'),portRows.length?t('Appen åbnes på http://{0} med porten herunder.',location.hostname):null,
    portRows.length?el('div',{class:'st-fields'},portRows.map(function(r){return r.node})):null);

  /* what must be filled in: variables without a value, and passwords */
  var varRows=list(desc.missing_vars).map(function(name){
    if(/pass|secret|key|token/i.test(name)){
      var others=fromOthers(name),s=secretInput(name,others||edit?'':newSecret(),{fresh:!others,placeholder:edit?t('Gemt. Lad stå tomt for at beholde'):null});
      return {name:name,input:s.input,node:el('div',null,el('label',null,name),s.node)};
    }
    var input=el('input',{type:'text',class:'field',autocapitalize:'off',spellcheck:'false','aria-label':name,placeholder:edit?t('Gemt. Lad stå tomt for at beholde'):null});
    return {name:name,input:input,node:el('div',null,el('label',null,name,el('span',{class:'st-in'},input)))};
  });
  var groups=[],byKey={};
  env.forEach(function(row){
    if(!looksSecret(row)&&!(edit&&row.secret&&row.value===null))return;
    var key=row.same_as||row.service+'.'+row.key;
    if(byKey[key])byKey[key].rows.push(row);else groups.push(byKey[key]={rows:[row]});
  });
  var secretRows=groups.map(function(g){
    var first=g.rows[0],def=first.value||'',others=fromOthers(first.key),fixed=!edit&&fixedInRecipe(desc.compose,def);
    var start=edit?'':fixed||others&&!def?def:newSecret(def);
    var s=secretInput(first.key,start,{fresh:!fixed&&!(others&&!def),like:def,placeholder:edit?t('Gemt. Lad stå tomt for at beholde'):others?t('Fås hos udbyderen. Må være tom.'):null});
    var names=g.rows.map(function(x){return x.service}).filter(function(v,i,a){return a.indexOf(v)===i}).join(', ');
    var hint=el('p',{class:'hint'});
    if(!edit&&def&&start!==def){
      hint.textContent=t('Opskriftens standardkode er skiftet ud med en ny, tilfældig kode.')+' ';
      hint.appendChild(button(t('Brug standarden'),null,function(){s.input.value=def;s.input.type='text'},'quiet'));
    }else if(fixed)hint.textContent=t('Koden står også fast i opskriften, så den er ikke skiftet.');
    return {g:g,def:def,input:s.input,node:el('div',null,el('label',null,first.key,el('small',null,[first.help,services.length>1?names:''].filter(Boolean).join(' · '))),s.node,hint)};
  });
  part(t('Det skal du udfylde'),secretRows.length?(edit?t('Har appen en database, skifter en ny kode her ikke koden inde i den.'):t('Gem koderne et sted, før du installerer. Du kan også se dem under appens indstillinger.')):null,
    varRows.length+secretRows.length?el('div',{class:'st-fields'},varRows.map(function(r){return r.node}),secretRows.map(function(r){return r.node})):null);
  if(desc.tips)part(t('Vigtigt fra appen'),!edit&&secretRows.length?t('Står der en kode i teksten, så gælder den nye kode ovenfor i stedet.'):null,el('div',{class:'st-tips',lang:'en'},desc.tips));

  /* everything else */
  function text(value,props){var n=el('input',Object.assign({type:'text',class:'field',autocomplete:'off',autocapitalize:'off',spellcheck:'false'},props||{}));n.value=value==null?'':value;return n}
  var fName=text(desc.name,{maxlength:'60',autocapitalize:'words'});
  var freshId=desc.id;if(!edit&&(desc.id_error||taken(desc.id)))freshId=freeId(desc.id);
  var fId=text(freshId,{maxlength:'31',readonly:edit});
  var fMem=text(desc.memory_mb,{type:'number',min:'16',inputmode:'numeric'});
  var other=env.filter(function(row){return !groups.some(function(g){return g.rows.indexOf(row)>=0})});
  var envRows=other.map(function(row){
    var input=text(row.value,{'aria-label':row.key+' ('+row.service+')'});
    return {row:row,input:input,node:el('div',null,el('label',null,row.key,el('small',null,[row.help,services.length>1?row.service:''].filter(Boolean).join(' · ')),el('span',{class:'st-in'},input)))};
  });
  var seenTarget={};
  var sharedRows=folders.filter(function(f){return f.shared&&!seenTarget[f.target]&&(seenTarget[f.target]=1)}).map(function(f){
    var input=text('',{placeholder:'filer/…','aria-label':t('Mappe under filer til {0}',f.target)});
    return {f:f,input:input,node:el('div',null,el('label',null,t('Mappe under filer til {0}',f.target),el('small',null,t('Tomt: {0}',f.path)),el('span',{class:'st-in'},input)))};
  });
  var composeText=null;
  if(edit&&!desc.store_id&&o.compose!=null){composeText=el('textarea',{class:'field st-code',rows:'12',spellcheck:'false','aria-label':t('Compose-fil')});composeText.value=o.compose}
  function field(label,node,hint){return el('div',null,el('label',null,label,el('span',{class:'st-in'},node),hint?el('small',null,hint):null))}
  var advanced=el('details',null,el('summary',null,KW.icon('settings'),t('Avanceret: alle indstillinger og opskriften')),
    el('div',{class:'st-fields'},field(t('Navn'),fName),field(t('Kort navn'),fId,edit?t('Kan ikke ændres.'):t('Bruges i mapper. Små bogstaver, tal og bindestreg.')),
      field(t('Største hukommelse (MB)'),fMem),sharedRows.map(function(r){return r.node}),envRows.map(function(r){return r.node}),
      el('div',null,el('label',null,t('Programpakker')),el('ul',{class:'st-paths'},services.map(function(s){return el('li',null,el('code',null,s.image),el('div',null,s.name))}))),
      composeText?el('div',null,el('label',null,t('Compose-fil'),composeText)):null),
    composeText?null:el('div',null,el('h3',null,t('Opskriften (compose)')),recipe,button(t('Kopiér opskriften'),'copy',function(){KW.copy(desc.compose)},'quiet')));
  parts.push(el('div',{class:'ap-form'},advanced));
  if(desc.id_error&&!edit){fId.value=freshId}
  box.replaceChildren();KW.add(box,[parts,err]);

  function problem(message,node){
    err.textContent=message;err.hidden=false;
    if(node){var det=node.closest('details');if(det)det.open=true;node.focus()}
    err.scrollIntoView({block:'nearest'});
  }
  function collect(){
    var used={},sent=[],vars={},folderSpec={},id=fId.value.trim(),out={};
    if(!fName.value.trim())return problem(t('Skriv et navn.'),fName);
    if(!edit&&!/^[a-z0-9][a-z0-9-]{1,30}$/.test(id))return problem(t('Det korte navn må kun have små bogstaver, tal og bindestreg (2–31 tegn).'),fId);
    if(!edit&&taken(id))return problem(t('Der findes allerede en app med det korte navn.'),fId);
    var portSpec=[];
    for(var i=0;i<portRows.length;i++){
      var r=portRows[i],v=r.input.value.trim(),n=Number(v);
      if(v===''||!(n>0&&n<65536&&Math.floor(n)===n))return problem(t('Porte skal være tal fra 1 til 65535.'),r.input);
      if(used[n+r.p.proto])return problem(t('Port {0} er valgt to gange.',n),r.input);
      used[n+r.p.proto]=1;
      if(!edit||n!==r.p.host)portSpec.push({service:r.p.service,container:r.p.container,proto:r.p.proto,host:n});
    }
    for(var j=0;j<varRows.length;j++){
      var vr=varRows[j];
      if(vr.input.value)vars[vr.name]=vr.input.value;
      else if(!edit)return problem(t('Udfyld {0}.',vr.name),vr.input);
    }
    var badValue=secretRows.concat(envRows).concat(varRows).filter(function(r){return /[\x27\r\n]/.test(r.input.value)})[0];
    if(badValue)return problem(t('En værdi må ikke indeholde apostroffer eller linjeskift.'),badValue.input);
    var changed={};
    secretRows.forEach(function(r){
      var v=r.input.value;
      if(edit?v==='':v===r.def)return;
      r.g.rows.forEach(function(row){changed[row.service+'.'+row.key]=1;sent.push({service:row.service,key:row.key,value:v})});
    });
    envRows.forEach(function(r){
      var v=r.input.value,row=r.row;
      /* a password inside an address (postgres://user:code@db) follows the new code */
      secretRows.forEach(function(s){
        if(!edit&&s.def&&s.input.value!==s.def&&v.indexOf(':'+s.def+'@')>=0)v=v.split(':'+s.def+'@').join(':'+encodeURIComponent(s.input.value)+'@');
      });
      if(row.value===null&&v==='')return;
      if(v!==(row.value==null?'':String(row.value)))sent.push({service:row.service,key:row.key,value:v});
    });
    if(!acceptRow.hidden&&!accept.checked)return problem(t('Sæt flueben ved Ja, før appen kan få den adgang.'),accept);
    sharedRows.forEach(function(r){var v=r.input.value.trim().replace(/^\/+|\/+$/g,'');if(v)folderSpec[r.f.target]={place:placeBox.value||desc.place,folder:v}});
    out.name=fName.value.trim();
    if(portSpec.length)out.ports=portSpec;
    if(sent.length)out.env=sent;
    if(Object.keys(vars).length)out.vars=vars;
    if(Object.keys(folderSpec).length)out.folders=folderSpec;
    var mem=parseInt(fMem.value,10);
    if(mem&&mem!==desc.memory_mb)out.memory_mb=mem;
    if(!acceptRow.hidden&&accept.checked)out.accept=true;
    if(edit){if(composeText&&composeText.value!==o.compose)out.compose=composeText.value}
    else Object.assign(out,o.base,{id:id,place:placeBox.value||desc.place});
    return out;
  }
  var go=button(edit?t('Gem ændringer'):t('Installér'),edit?'check':'download',function(){
    err.hidden=true;
    var spec=collect();if(!spec)return;
    go.disabled=true;go.lastChild.textContent=edit?t('Gemmer…'):t('Starter…');
    var body={do:'stack',verb:edit?'edit':'install',spec:spec};
    if(edit)body.name=desc.id;
    act(body).then(function(r){
      KW.store.refresh();
      var id=edit?desc.id:spec.id;
      if(S.dialog===d){
        d.set('foot',[closeButton(d)]);
        follow(d,box,id,spec.name,r.job,o.again);
      }
    },function(e){
      go.disabled=false;go.lastChild.textContent=edit?t('Gem ændringer'):t('Installér');
      if(/kræver, at du siger ja|needs your yes/.test(e.message)){acceptRow.hidden=false;problem(e.message,accept)}
      else problem(e.message);
    });
  },'primary');
  d.set('foot',[closeButton(d,t('Annullér')),go]);
}

/* ---------- following a job in the dialog ---------- */
var STEPS={'Venter':0,'Kontrollerer':0,'Henter programmet':1,'Gør appen klar':2,'Starter appen':2,'Holder øje med, at appen bliver ved med at køre':3};
function follow(d,box,id,name,jobId,again){
  S.watch={d:d,box:box,id:id,name:name,job:jobId,again:again,last:null};
  box.className='st-run';
  box.dataset.sig='';
  watch();
}
function watch(){
  var w=S.watch;if(!w||S.dialog!==w.d)return;
  var job=jobs().filter(function(j){return j.id===w.job})[0]||{id:w.job,state:'queued',step:'Venter',what:''};
  if(job.what)w.last=job;else if(w.last)job=w.last;
  var what=job.what||'';
  KW.region(w.box,[job.state,job.step,job.error,job.warning],function(){
    var install=!what||what==='stack-install',failed=job.state==='failed',done=job.state==='ok';
    var names=install?[t('Undersøger appen'),t('Henter programmet'),t('Opretter og starter'),t('Tjekker, at den bliver ved med at køre')]:null;
    var at=STEPS[job.step]!=null?STEPS[job.step]:failed?0:1;
    var head=failed?el('div',{class:'banner bad',role:'alert'},KW.shape('bad'),el('div',null,el('b',null,install?t('{0} blev ikke installeret',w.name):t('Det lykkedes ikke')),el('div',null,KW.say(job.error||job.step))))
      :done?el('div',{class:'banner ok',role:'status'},KW.shape('ok'),el('div',null,el('b',null,install?t('{0} er installeret og kører',w.name):t('{0} er gemt og kører',w.name)),job.warning?el('div',null,KW.say(job.warning)):null))
      :el('p',{class:'muted'},t('Du kan lukke vinduet. Det fortsætter på maskinen, og du kan følge med her og på forsiden.'));
    var steps=done?null:names?KW.steps(names.map(function(n,i){return {title:n,text:i===at&&!failed&&KW.say(job.step)!==n?KW.say(job.step):'',state:i<at?'done':i===at?failed?'fail':'busy':''}}))
      :KW.steps([{title:KW.say(job.step)||t('Går i gang…'),state:failed?'fail':'busy'}]);
    return [head,steps];
  });
  var key=job.state==='failed'?'failed':job.state==='ok'?'ok':'busy';
  if(w.foot===key)return;
  w.foot=key;
  var log=button(t('Vis log'),'file-text',function(){KW.log('job',w.job,t('Log for {0}',w.name))});
  if(key==='ok'){
    var app=stackById(w.id),url=app&&webUrlOf(app);
    w.d.set('foot',[closeButton(w.d),button(t('Se under Mine apps'),null,function(){w.d.close();goMine()}),url?link(t('Åbn'),'external-link',url,'primary'):null]);
    if(!url)w.foot='';  /* the list may not know it yet */
  }else if(key==='failed'){
    w.d.set('foot',[closeButton(w.d),log,
      w.again?button(t('Prøv igen'),'refresh',function(){seen[w.job]=1;w.again()},'primary'):null]);
  }else w.d.set('foot',[closeButton(w.d,t('Luk (det fortsætter)')),log]);
}

/* ---------- the settings of an app made of containers ---------- */
function openSettings(id){
  var app=stackById(id);
  var name=app?app.name:pretty(id),box=el('div');
  var d=openDialog({title:t('Indstillinger for {0}',name),body:[box],foot:[],hash:'#mine='+id});
  d.set('foot',[closeButton(d)]);
  var job=jobFor(id);
  if(job&&busyState(job)){follow(d,box,id,name,job.id,null);return}
  box.replaceChildren(checking(t('Henter indstillingerne…')));
  Promise.all([get('/api/apps/stack?id='+encodeURIComponent(id)),act({do:'stack',verb:'check',spec:{id:id}})]).then(function(r){
    if(S.dialog!==d)return;
    var record=r[0],desc=r[1];
    desc.store_id=record.store_id;desc.id_error='';
    /* what the app has now counts, not what a new install would get */
    setup(d,box,desc,{mode:'edit',base:{id:id},name:name,compose:record.store_id?null:record.compose,again:function(){openSettings(id)}});
  }).catch(function(e){
    if(S.dialog!==d)return;
    box.replaceChildren(el('div',{class:'msg error',role:'alert'},el('div',null,e.message)));
    d.set('foot',[closeButton(d),button(t('Prøv igen'),'refresh',function(){openSettings(id)},'primary')]);
  });
}
"""

_MINE = r"""
/* ---------- Mine apps ---------- */
function stackVerb(a,verb){
  var q=verb==='restart'?restartQuestion(a.name):verb==='stop'?stopQuestion(a.name):null;
  var words={start:'{0} er startet.',stop:'{0} er stoppet.',restart:'{0} er genstartet.'};
  ask(q).then(function(yes){if(yes)run('t:'+a.id,{do:'stack',verb:verb,name:a.id},t(words[verb],a.name))});
}
function stackUpdate(a){
  ask({title:t('Opdatér {0}?',a.name),text:t('Den nyeste udgave hentes og startes. Appen er væk et øjeblik. Virker den nye udgave ikke, kommer den gamle tilbage af sig selv.'),button:t('Opdatér')}).then(function(yes){
    if(!yes)return;
    function go(accept){
      var body={do:'stack',verb:'update',name:a.id};if(accept)body.accept=true;
      S.pending['t:'+a.id]=1;render();
      act(body).then(function(){KW.toast(t('Startet. Du kan følge med her på siden.'))},function(e){
        if(!accept&&/kræver, at du siger ja|needs your yes/.test(e.message))
          return ask({title:t('Den nye udgave vil have mere adgang'),text:e.message,check:t('Ja, giv appen den adgang'),button:t('Opdatér')}).then(function(y){if(y)go(true)});
        KW.toast(e.message,'bad');
      }).then(function(){delete S.pending['t:'+a.id];KW.store.refresh();render()});
    }
    go(false);
  });
}
/* Removing keeps the data. Deleting it is a choice of its own, never the default. */
function removeDialog(a){
  var stack=a.kind==='stack',box=el('input',{type:'checkbox'});
  var yes=el('button',{type:'button',class:'btn primary danger'},t('Fjern appen'));
  var no=el('button',{type:'button',class:'btn'},t('Annullér'));
  var d=KW.dialog({title:t('Fjern {0}?',a.name),body:[el('p',null,t('Appen stoppes og fjernes. Dens data gemmes, så du kan hente dem igen under Gemte data.')),
    el('label',{class:'choice',style:'margin-top:14px'},box,el('span',null,el('b',null,t('Slet også data og backups for altid')),el('small',null,t('Kan ikke fortrydes.'))))],foot:[no,yes]});
  no.addEventListener('click',d.close);
  box.addEventListener('change',function(){yes.textContent=box.checked?t('Fjern og slet alt'):t('Fjern appen')});
  yes.addEventListener('click',function(){
    var wipe=box.checked,key=(stack?'t:':'a:')+a.id;
    d.close();S.pending[key]=1;render();
    act({do:stack?'stack':'app',verb:'remove',name:a.id}).then(function(r){
      var moved=stack?r.moved:r.removed;
      if(!wipe)return KW.toast(t('{0} er fjernet. Dens data er gemt.',a.name));
      if(stack&&r.data_left)return KW.toast(t('{0} er fjernet. Drevet er ikke sat i, så data ligger stadig på det.',a.name),'bad');
      var drop=function(name){return act(stack?{do:'stack',verb:'purge',name:name,place:a.place||'system'}:{do:'data',verb:'delete',name:name})};
      return (moved?drop(moved):Promise.resolve()).then(function(){
        /* there may be no backups; that answer is not an error here */
        return drop(a.id+'-backup').catch(function(e){if(!/Ukendt mappe|Unknown folder/.test(e.raw||e.message))throw e});
      }).then(function(){return act({do:'care',verb:'forget',name:a.id}).catch(function(){})})
        .then(function(){KW.toast(t('{0} er fjernet, og data er slettet.',a.name))});
    }).catch(function(e){KW.toast(e.message,'bad')}).then(function(){delete S.pending[key];KW.store.refresh();loadApps();loadRemoved();render()});
  });
}
function stackBackups(a){
  var box=el('div',null,checking(t('Henter…')));
  var d=KW.dialog({title:t('Backup af {0}',a.name),sub:t('En backup er en kopi af appens data. De 3 nyeste gemmes på maskinen. Appen stopper kort, mens kopien tages.'),body:[box],
    foot:[button(t('Tag backup nu'),'archive',function(){d.close();run('t:'+a.id,{do:'stack',verb:'backup',name:a.id})},'primary')]});
  Promise.all([get('/api/apps/backups?id='+encodeURIComponent(a.id)),get('/api/apps/stack?id='+encodeURIComponent(a.id)).catch(function(){return {}})]).then(function(r){
    var found=list(r[0].backups),shared=list(r[1].shared).map(function(s){return typeof s==='string'?s:s.path});
    box.replaceChildren();
    if(shared.length)box.appendChild(el('div',{class:'banner warn'},KW.shape('warn'),el('div',null,t('Disse mapper på maskinen kommer ikke med i backuppen: {0}',shared.join(', ')))));
    if(!found.length){box.appendChild(el('p',{class:'muted'},t('Der er ingen backup endnu.')));return}
    found.forEach(function(b){
      var file=String(b.file||''),when=b.time?KW.clock(b.time):file;
      box.appendChild(el('div',{class:'ap-item'},el('div',null,el('b',null,when),el('small',null,b.size!=null?KW.size(b.size):file)),
        button(t('Gendan'),'arrow-back-up',function(){
          ask({title:t('Gendan {0}?',a.name),text:t('Appen stoppes et øjeblik, og dens data skiftes ud med backuppen fra {0}. Det, der er sket siden, går tabt.',when),button:t('Gendan'),check:t('Ja, gendan backuppen'),danger:true})
            .then(function(yes){if(yes){d.close();run('t:'+a.id,{do:'stack',verb:'restore',name:a.id,file:file})}});
        })));
    });
  }).catch(function(e){box.replaceChildren(el('div',{class:'msg error'},el('div',null,e.message)))});
}

/* ---------- what each row is ---------- */
function stackRow(a){
  var job=jobFor(a.id),on=a.state==='running'||a.state==='partial'||a.state==='restarting';
  var state=!dock().ok?['unk','Ukendt']:a.state==='running'?['ok','Kører']:a.state==='partial'?['warn','Kører kun delvist']:a.state==='restarting'?['warn','Genstarter']
    :a.state==='stopped'?['off','Stoppet']:a.state==='missing'?['warn','Ikke oprettet']:['unk','Ukendt'];
  if(busyState(job)&&job.what==='stack-install')state=['act','Installeres'];
  var url=webUrlOf(a),store=a.store_id&&storeRow(a.store_id);
  return {key:'t:'+a.id,kind:'stack',order:0,id:a.id,name:a.name||a.id,icon:a.icon,sid:a.store_id,state:state,on:on,job:job,a:a,
    sub:[a.web&&a.web.port?t('port {0}',a.web.port):'',store&&!en&&DA[a.store_id]?DA[a.store_id][0]:a.version?t('udgave {0}',a.version):t('Fra din egen compose-fil')].filter(Boolean).join(' · '),
    note:'',fresh:a.update?'Ny udgave klar':'',url:url};
}
function appRow(a){
  var c=containerOf(a.id),reserve=reserveApp(a),job=jobFor(a.id),name=a.name||a.id;
  var code=c&&c.exit_code!=null?c.exit_code:(/\((\d+)\)/.exec(a.status||'')||[])[1];
  var state=containerState(a.state,{health:c&&c.health,exit_code:code},a.mode==='always'&&!reserve);
  if(reserve&&state[0]==='off')state=['off','Venter som reserve'];
  if(a.conflict)state=['bad','Navnet er optaget'];
  if(busyState(job)&&job.what==='install')state=['act','Installeres'];
  var on=a.state==='running'||a.state==='restarting'||a.state==='paused';
  var port=a.web_port?t('port {0}',a.web_port):portText(a.ports)?t('port {0}',portText(a.ports)):'';
  return {key:'a:'+a.id,kind:'app',order:1,id:a.id,name:name,icon:a.icon,sid:a.catalog||a.id,state:state,on:on,reserve:reserve,stat:a.id,job:job,a:a,
    sub:[port,reserve?t('Reserve'):a.mode==='always'?t('Starter selv'):t('Startes af dig'),a.image].filter(Boolean).join(' · '),
    note:[a.conflict?t('En anden container har samme navn'):'',restartsText(c)].filter(Boolean).join(' · '),url:webUrl(a)};
}
function containerRow(c){
  var on=c.state==='running'||c.state==='restarting'||c.state==='paused';
  var url=webUrl(c)||(String(c.name).toLowerCase()==='adguardhome'?webUrl({web_port:80}):null);
  return {key:'c:'+c.name,kind:'container',order:2,name:c.name,icon:c.icon,sid:String(c.name).toLowerCase(),state:containerState(c.state,c,c.autostart),on:on,stat:c.name,c:c,
    sub:[portText(c.ports)?t('port {0}',portText(c.ports)):'',c.locked?t('Styres af en anden tjeneste'):t('Oprettet et andet sted'),c.image].filter(Boolean).join(' · '),
    note:restartsText(c),url:url};
}
function serviceRow(s,kind){
  var on=s.active==='active';
  var state=on?['ok','Kører']:s.active==='failed'?['bad','Fejlet']:/activating|reloading|deactivating/.test(s.active||'')?['act','Skifter']:s.active==='inactive'?['off','Stoppet']:['unk','Ukendt'];
  return {key:'s:'+s.unit,kind:'service',order:3,name:KW.say(s.name||s.unit),icon:s.icon,state:state,on:on,s:s,sk:kind,note:'',url:webUrl(s),
    sub:[t('port {0}',s.web_port),t('Uden Docker'),s.unit].join(' · ')};
}
function rows(){
  var out=every().filter(function(a){return a.kind==='stack'}).map(stackRow);
  if(ok()){
    out=out.concat(apps().map(appRow));
    /* being installed and not in a list yet */
    jobs().forEach(function(j){
      if(j.what!=='install'&&j.what!=='stack-install')return;
      if(!jobFor(j.app)||jobFor(j.app).id!==j.id||out.some(function(r){return r.id===j.app}))return;
      out.push({key:'j:'+j.app,kind:'pending',order:-1,id:j.app,name:appName(j.app),sid:j.app,sub:'',note:'',job:j,
        state:j.state==='failed'?['bad','Ikke installeret']:['act','Installeres']});
    });
    /* containers made elsewhere: only the ones the machine calls "other", so no app of several containers shows twice */
    var others={};every().forEach(function(a){if(a.kind==='other')others[a.id]=1});
    list(dock().items).forEach(function(c){if(!c.app&&(S.appsOld||others[c.name]))out.push(containerRow(c))});
    list(S.d.services).forEach(function(s){if(s.web_port)out.push(serviceRow(s,'service'))});
    list(S.d.user_services).forEach(function(s){if(s.web_port)out.push(serviceRow(s,'user_service'))});
  }
  return out.sort(function(a,b){return (a.order===-1?0:1)-(b.order===-1?0:1)||a.name.localeCompare(b.name,KW.locale)});
}

/* ---------- one row ---------- */
function menu(name,items){
  items=items.filter(Boolean);
  var drop=el('div',{class:'drop'},items.map(function(i){
    return el('button',{type:'button',class:i.red?'ap-red':null,disabled:!!i.off,onclick:i.run},KW.icon(i.icon),i.label);
  }));
  var toggle=el('button',{type:'button',class:'iconbtn','data-menu-toggle':true,'aria-expanded':'false','aria-label':t('Flere handlinger for {0}',name)},KW.icon('dots'));
  var box=el('span',{class:'menu end'},toggle,drop);
  /* open upwards when there is no room below; runs before the frame's click handler shows it */
  toggle.addEventListener('click',function(){box.classList.toggle('up',toggle.getBoundingClientRect().bottom+items.length*46+90>window.innerHeight&&toggle.getBoundingClientRect().top>items.length*46+20)});
  return box;
}
function web(url,on){return on&&url?link(t('Åbn'),'external-link',url):null}
function logItem(kind,name,label){return {label:t('Log'),icon:'file-text',run:function(){KW.log(kind,name,t('Log for {0}',label))}}}
function actions(r,off){
  if(r.kind==='pending')return [];
  if(r.kind==='stack'){
    var st=r.a,busy=off||busyState(r.job)||!dock().ok;
    return [web(r.url,r.on),r.on?button(t('Stop'),'player-stop',function(){stackVerb(st,'stop')},'',busy):button(t('Start'),'player-play',function(){stackVerb(st,'start')},'primary',busy),
      menu(r.name,[r.on?{label:t('Genstart'),icon:'rotate-clockwise',off:busy,run:function(){stackVerb(st,'restart')}}:null,
        {label:t('Opdatér'),icon:'download',off:busy,run:function(){stackUpdate(st)}},
        {label:t('Indstillinger'),icon:'settings',run:function(){openSettings(st.id)}},
        {label:t('Backup og gendan'),icon:'archive',off:busy,run:function(){stackBackups(st)}},
        careItem(r),logItem('stack',st.id,r.name),
        {label:t('Fjern'),icon:'trash',red:true,off:busy,run:function(){removeDialog({kind:'stack',id:st.id,name:r.name,place:st.place})}}])];
  }
  if(r.kind==='service'){
    var s=r.s,name=r.name;
    return [web(r.url,r.on),r.on?(s.stop?button(t('Stop'),'player-stop',function(){serviceVerb(s,r.sk,'stop')},'',off):null):button(t('Start'),'player-play',function(){serviceVerb(s,r.sk,'start')},'primary',off),
      menu(name,[r.on?{label:t('Genstart'),icon:'rotate-clockwise',off:off,run:function(){serviceVerb(s,r.sk,'restart')}}:null,logItem(r.sk,s.unit,name)])];
  }
  if(r.kind==='container'){
    var c=r.c;
    if(c.locked)return [el('span',{class:'locked'},KW.icon('lock'),t('Kan ikke styres her')),el('a',{class:'btn',href:'/reserve'},t('Se reserven'))];
    var no=off||!dock().ok;
    return [web(r.url,r.on),r.on?button(t('Stop'),'player-stop',function(){containerVerb(c,'stop')},'',no):button(t('Start'),'player-play',function(){containerVerb(c,'start')},'primary',no),
      menu(c.name,[r.on?{label:t('Genstart'),icon:'rotate-clockwise',off:no,run:function(){containerVerb(c,'restart')}}:null,
        c.autostart?{label:t('Start ikke selv'),icon:'player-stop',off:no,run:function(){containerVerb(c,'manual')}}
          :{label:t('Start selv med maskinen'),icon:'player-play',off:no,run:function(){containerVerb(c,'autostart')}},
        {label:t('Opsætning'),icon:'info-circle',run:function(){openContainer(c)}},logItem('docker',c.name,c.name)])];
  }
  var a=r.a,label=r.name,busy2=off||busyState(r.job)||!dock().ok,down=S.d.main_down===true;
  var main=r.reserve?el('a',{class:'btn',href:'/reserve'},t('Se reserven'))
    :r.on?button(t('Stop'),'player-stop',function(){appVerb(a,'stop')},'',busy2)
    :button(t('Start'),'player-play',function(){appVerb(a,'start')},'primary',busy2||!!a.conflict);
  var items=[];
  if(r.reserve&&r.on){
    items.push({label:t('Stop'),icon:'player-stop',off:busy2,run:function(){appVerb(a,'stop')}});
    items.push({label:t('Genstart'),icon:'rotate-clockwise',off:busy2||!down,run:function(){appVerb(a,'restart')}});
  }else if(r.reserve){
    items.push({label:down?t('Start alene'):t('Start alene (kun når hovedserveren er nede)'),icon:'player-play',off:busy2||!down||!!a.conflict,run:function(){appVerb(a,'start')}});
  }else if(r.on)items.push({label:t('Genstart'),icon:'rotate-clockwise',off:busy2,run:function(){appVerb(a,'restart')}});
  items.push({label:t('Opdatér'),icon:'download',off:busy2,run:function(){appVerb(a,'update')}},
    {label:t('Redigér'),icon:'pencil',off:busy2,run:function(){openEdit(a)}},
    {label:t('Backup og gendan'),icon:'archive',off:busy2,run:function(){openBackups(a)}},
    careItem(r),logItem('docker',(containerOf(a.id)||{}).name||a.id,label),
    {label:t('Fjern'),icon:'trash',red:true,off:busy2,run:function(){removeDialog({kind:'app',id:a.id,name:label})}});
  return [web(r.url,r.on),main,menu(label,items)];
}
function usage(r){
  var found=[];
  if(r.on&&r.stat&&S.stats[r.stat])found=[S.stats[r.stat]];
  else if(r.on&&r.kind==='stack'){
    var others=every().map(function(a){return a.id}).filter(function(x){return x.length>r.id.length&&x.indexOf(r.id+'-')===0});
    Object.keys(S.stats).forEach(function(k){
      if(k.indexOf('kw-'+r.id+'-')===0&&!others.some(function(o){return k.indexOf('kw-'+o+'-')===0}))found.push(S.stats[k]);
    });
  }
  if(!found.length)return [];
  var cpu=0,mb=0,hasCpu=false,hasMem=false;
  found.forEach(function(s){
    var c=parseFloat(String(s.cpu||'').replace(',','.')),m=/^\s*([0-9.]+)\s*([KMGT]?)i?B/i.exec(String(s.memory||''));
    if(isFinite(c)){cpu+=c;hasCpu=true}
    if(m){mb+=parseFloat(m[1])*({'':1/1048576,K:1/1024,M:1,G:1024,T:1048576}[m[2].toUpperCase()]);hasMem=true}
  });
  var out=[];
  if(hasMem)out.push(mb>=1024?KW.num(mb/1024,1)+' GB':KW.num(mb,mb<10?1:0)+' MB');
  if(hasCpu)out.push(KW.num(cpu,1)+' % CPU');
  return out;
}
function useNodes(r){return usage(r).map(function(x){return el('b',null,x)})}
function build(r){
  var off=!!S.pending[r.key];
  return el('li',{class:'ap-row ca-row'},
    el('div',{class:'who'},pic(r.sid,r.name,r.icon),el('div',null,el('b',null,r.name),el('small',null,r.sub))),
    el('span',{class:'state'},KW.shape(r.state[0]),el('span',null,t(r.state[1]),off?el('small',null,t('Arbejder…')):r.note?el('small',null,r.note):r.fresh?el('small',{class:'new'},t(r.fresh)):null,careNote(r))),
    el('span',{class:'ap-use','data-use':r.key,title:t('Hukommelse og processor')},useNodes(r)),
    el('div',{class:'ap-acts'},actions(r,off)),
    r.job?KW.job(r.job,r.name,{dismiss:function(){dismiss(r.job)}}):null);
}
function rowSig(r){return JSON.stringify([r,careOf(r.id),!!S.pending[r.key],ok()&&S.d.main_down,!!dock().ok,!!(r.sid&&storeRow(r.sid))])}

/* ---------- filters ---------- */
var FILTERS=[['all','Alle',function(){return true}],['run','Kører',function(r){return !!r.on}],
  ['stop','Stoppet',function(r){return !r.on&&!r.reserve&&r.kind!=='pending'}],['reserve','Reserve',function(r){return !!r.reserve}]];
function filters(all){
  var bar=$('apFilters');
  if(!bar.firstChild)FILTERS.forEach(function(f){
    bar.appendChild(el('button',{type:'button','data-f':f[0],onclick:function(){S.filter=f[0];render()}}));
  });
  FILTERS.forEach(function(f,i){
    var b=bar.children[i],n=all.filter(f[2]).length;
    b.textContent=t(f[1])+' '+n;
    b.setAttribute('aria-pressed',String(S.filter===f[0]));
    b.hidden=f[0]==='reserve'&&!n;
    if(b.hidden&&S.filter===f[0])S.filter='all';
  });
}
$('apFind').addEventListener('input',function(){S.find=this.value.trim().toLowerCase();render()});

/* ---------- the sentence at the top ---------- */
function moreButton(){return button(t('Hent flere apps'),'plus',function(){go('shop')},'primary')}
function sentence(all){
  var s=summary(all);
  if(!S.appsOld||S.err||trouble())return s;
  s.text=[s.text,t('Serverdelen venter på en opdatering. Butikken og nye apps virker først bagefter.')].filter(Boolean).join(' ');
  s.actions=[updateLink()];
  return s;
}
function summary(all){
  var why=trouble();
  if(why)return why;
  if(S.err)return {kind:'unk',title:t('Vi ved ikke, hvad der kører lige nu'),text:t('Det viste er det sidst kendte. {0}',S.err),actions:[retry()]};
  if(S.apps===null&&!S.appsOld)return S.appsErr?{kind:'unk',title:t('Vi ved ikke, hvad der kører'),text:S.appsErr,actions:[retry()]}:{kind:'',title:t('Henter apps…')};
  if((S.d.docker||{}).installed===false&&!all.length)return {kind:'off',title:t('Ingen apps endnu'),text:t('Hent appbutikken først, så bliver Docker installeret.'),actions:[moreButton()]};
  var add=[moreButton()];
  var bad=all.filter(function(r){return r.state[0]==='bad'||r.state[0]==='warn'||(r.job&&r.job.state==='failed')});
  var unknown=all.filter(function(r){return r.state[0]==='unk'});
  var running=all.filter(function(r){return r.on}).length,waiting=all.filter(function(r){return r.reserve&&!r.on}).length;
  if(bad.length)return {kind:bad.some(function(r){return r.state[0]==='bad'})?'bad':'warn',title:bad.length===1?t('{0} kræver opmærksomhed',bad[0].name):t('{0} apps kræver opmærksomhed',bad.length),
    text:(bad.length>1?bad.map(function(r){return r.name}).join(', ')+'. ':'')+(running===1?t('1 app kører.'):t('{0} apps kører.',running)),actions:add};
  if(unknown.length)return {kind:'unk',title:unknown.length===1?t('Tilstanden af {0} er ukendt',unknown[0].name):t('{0} apps har ukendt tilstand',unknown.length),actions:add};
  if(!all.length)return {kind:'off',title:t('Ingen apps endnu'),text:t('Vælg en app i butikken, eller indsæt din egen under Egen app.'),actions:add};
  var text=waiting?(waiting===1?t('1 venter som reserve og startes fra siden Reserve. Ingen har fejl.'):t('{0} venter som reserve og startes fra siden Reserve. Ingen har fejl.',waiting)):t('Ingen har fejl.');
  return {kind:running?'ok':'off',title:running?(running===1?t('1 app kører'):t('{0} apps kører',running)):t('Ingen apps kører'),text:text,actions:add};
}
function diskNote(){
  if(!ok())return null;
  var disk=S.d.disk||{},free=disk.free,min=disk.min_free||5e9;
  if(free==null)return el('div',{class:'banner warn'},KW.shape('unk'),el('div',null,t('Ledig plads på disken er ukendt.')));
  if(free>=min*2)return null;
  return el('div',{class:'banner '+(free<min?'bad':'warn')},KW.shape(free<min?'bad':'warn'),el('div',null,
    free<min?t('Kun {0} ledig. Nye apps og opdateringer venter, til der er over {1} ledig.',KW.size(free),KW.size(min)):t('Pladsen er ved at slippe op: {0} ledig.',KW.size(free))));
}

/* ---------- saved data and clean-up ---------- */
function savedRow(r){
  var name=String(r.name||''),app=String(r.app||name),stack=r.stack,a=stack?stackById(r.app):byId(r.app);
  var ready=!!a&&!a.running&&a.state!=='running',key='d:'+(stack?'t:':'')+name;
  var info=[r.kind==='backup'?(r.backups===1?t('1 backup'):t('{0} backups',r.backups||0)):t('Appens data'),r.time?KW.clock(r.time):'',typeof r.size==='number'?KW.size(r.size):''].filter(Boolean).join(' · ');
  return el('li',{class:'r'},
    el('div',{class:'who'},el('div',null,el('b',null,a?a.name||app:app),el('small',null,info),
      r.kind==='data'&&!ready?el('small',null,t('Kan hentes tilbage, når appen er installeret og stoppet.')):null)),
    el('div',{class:'ap-acts'},
      r.kind==='data'?button(t('Hent tilbage'),'arrow-back-up',function(){
        ask({title:t('Hent data tilbage til {0}?',app),text:t('De nuværende data gemmes separat. Appen skal være installeret og stoppet.'),button:t('Hent tilbage'),check:t('Jeg vil skifte data')})
          .then(function(yes){if(yes)run(key,stack?{do:'stack',verb:'recover-data',name:r.app,file:name}:{do:'data',verb:'restore',name:name,app:r.app},t('Dataene er hentet tilbage.'))});
      },'',!ready||!!S.pending[key]):null,
      button(t('Slet for altid'),'trash',function(){
        ask({title:t('Slet data fra {0} for altid?',app),text:r.kind==='backup'?t('Alle backups af appen slettes. De kan ikke hentes tilbage bagefter.'):t('Dataene kan ikke hentes tilbage bagefter.'),
          button:t('Slet for altid'),check:t('Ja, slet dataene'),danger:true}).then(function(yes){
            if(yes)run(key,stack?{do:'stack',verb:'purge',name:name,place:r.place}:{do:'data',verb:'delete',name:name},t('Dataene er slettet.'))});
      },'danger quiet',!!S.pending[key])));
}
function savedRows(){
  return list(ok()&&S.d.removed).concat(list(S.removed).map(function(r){return Object.assign({stack:true},r)}));
}
function more(){
  if(!ok())return null;
  var removed=savedRows(),docker=dock();
  if(!docker.ok&&!removed.length)return null;
  return [removed.length?KW.section(t('Gemte data'),{note:t('Fra apps, der er fjernet. Gemmes, til du sletter dem.')},el('ul',{class:'rows'},removed.map(savedRow))):null,
    docker.ok?KW.section(t('Oprydning'),null,el('div',{class:'ap-clean'},
      el('p',null,t('Fjerner gamle appfiler, som ingen app bruger mere. Det giver plads. Data og indstillinger røres ikke.')),
      button(t('Ryd op'),'trash',function(){
        ask({title:t('Ryd op nu?'),text:t('Gamle appfiler, som ingen app bruger, slettes. De hentes igen, hvis de skal bruges.'),button:t('Ryd op')}).then(function(yes){
          if(yes)run('clean',{do:'images',verb:'clean'},function(r){var n=list(r.removed).length;return n===0?t('Der var intet at rydde op.'):n===1?t('1 gammel appfil er fjernet.'):t('{0} gamle appfiler er fjernet.',n)});
        });
      },'',!!S.pending.clean))):null];
}
function mine(){
  var all=rows(),v=sentence(all);
  KW.verdict($('apVerdict'),{kind:v.kind,title:v.title,text:v.text,actions:v.actions,key:[v.kind,v.title,v.text,(v.actions||[]).length]});
  KW.region($('apNotes'),[S.d&&S.d.ok,S.d&&S.d.reason,S.d&&S.d.setup,ok()&&S.d.disk],function(){return [setupBox(S.d),diskNote()]});
  filters(all);
  $('apBar').hidden=!all.length;
  $('apSearch').hidden=all.length<=8&&!S.find;
  $('apRows').hidden=!all.length;
  keyed($('apRows'),all,rowSig,build);
  var test=FILTERS.filter(function(f){return f[0]===S.filter})[0][2],visible=0;
  Array.prototype.forEach.call($('apRows').children,function(li,i){
    var r=all[i],show=test(r)&&(!S.find||(r.name+' '+r.sub).toLowerCase().indexOf(S.find)>=0);
    li.hidden=!show;if(show)visible++;
  });
  $('apRows').hidden=!visible;
  $('apNone').hidden=!all.length||!!visible;
  care();
  KW.region($('apMore'),[savedRows(),!!dock().ok,apps().map(function(a){return [a.id,a.state,a.name]}),every().map(function(a){return [a.id,a.state,a.running]}),Object.keys(S.pending)],more);
  var count=$('stMineCount'),n=all.length;
  count.hidden=!n;count.textContent=n;
}
"""

_OWN = r"""
/* ---------- Egen app ---------- */
function own(){
  var why=trouble()||waitsForUpdate(),missing=!why&&composeMissing(),off=ok()&&S.d.allow_custom===false;
  var fj=newest('feature');
  KW.region($('owState'),[why&&[why.title,why.text],missing,off,S.asking,S.setupErr,fj&&[fj.state,fj.step]],function(){
    if(why)return el('div',{class:'banner info'},KW.shape(why.kind||'unk'),el('div',null,el('b',null,why.title),why.text?el('div',null,why.text):null),
      S.appsOld?updateLink():el('a',{class:'btn',href:'#mine',onclick:function(e){e.preventDefault();go('mine')}},t('Se under Mine apps')));
    if(off)return el('div',{class:'banner info'},KW.shape('off'),el('div',null,t('Egne apps er slået fra på denne maskine.')));
    if(missing)return el('div',{class:'banner warn'},KW.shape('warn'),el('div',null,el('b',null,t('Pakken til apps mangler')),
      el('div',null,busyState(fj)?KW.say(fj.step):S.setupErr||t('Den skal installeres, før en compose-fil kan bruges.'))),
      button(t('Installér pakken'),'download',fetchStore,'primary',S.asking||busyState(fj)));
    return null;
  });
  $('owForms').hidden=!!why||off;
  $('owCheck').disabled=missing||S.checking;
  catalog();
}
/* the apps Warden has set up itself, ready for this house (and for the reserve) */
function catalog(){
  if(S.tab!=='own'||!ok())return;
  if(S.catalog===null){
    S.catalog=false;
    get('/api/server/catalog').then(function(r){S.catalog=list(r.apps)},function(){S.catalog=null;setTimeout(catalog,8000)}).then(render);
    return;
  }
  var have={};apps().forEach(function(a){if(a.catalog)have[a.catalog]=1});
  KW.region($('owCatalog'),[S.catalog&&S.catalog.length,Object.keys(have),!!dock().ok],function(){
    if(!S.catalog||!S.catalog.length)return null;
    return KW.section(t('Sat op af Kiosk Warden'),{note:t('Klar til huset, også som reserve.')},el('div',{class:'ap-cat'},S.catalog.map(function(c){
      return el('button',{type:'button',disabled:!dock().ok,onclick:function(){openForm(fromCatalog(c),false)}},pic(null,String(c.name||c.id)),
        el('span',null,el('b',null,String(c.name||c.id)),el('small',null,t(String(c.description||''))),have[c.id]?el('small',{class:'t-ok'},t('Installeret')):null));
    })));
  });
}
$('owImage').addEventListener('click',function(){
  if(!ok()||!dock().ok){KW.toast(t('Apps kan ikke tilføjes, før serverdelen og Docker virker.'),'bad');return}
  openForm({mode:'manual',network:'bridge',ports:[],folders:[],env:{},devices:[]},false);
});
$('owFile').addEventListener('change',function(){
  var file=this.files&&this.files[0];this.value='';
  if(!file)return;
  if(file.size>COMPOSE_BYTES){ownError(t('Filen er for stor. En compose-fil må højst fylde 400 KB.'));return}
  var reader=new FileReader();
  reader.onload=function(){
    $('owText').value=String(reader.result);ownError('');
    if(!$('owName').value.trim()){var n=file.name.replace(/\.(ya?ml|txt)$/i,'');if(!/^(docker-)?compose$/i.test(n))$('owName').value=n}
  };
  reader.readAsText(file);
});
function ownError(text){var box=$('owError');box.textContent=text;box.hidden=!text}
$('owCompose').addEventListener('submit',function(e){
  e.preventDefault();
  if(S.checking)return;
  var name=$('owName').value.trim(),text=$('owText').value;
  ownError('');
  if(!name){ownError(t('Skriv et navn.'));$('owName').focus();return}
  if(!text.trim()){ownError(t('Indsæt compose-filen.'));$('owText').focus();return}
  if(new Blob([text]).size>COMPOSE_BYTES){ownError(t('Filen er for stor. En compose-fil må højst fylde 400 KB.'));return}
  var id=freeId(slug(name)),check=$('owCheck');
  S.checking=true;check.disabled=true;check.textContent=t('Tjekker filen…');
  act({do:'stack',verb:'check',spec:{id:id,name:name,compose:text}}).then(function(desc){
    desc.name=name;
    var box=el('div'),d=openDialog({title:t('Installér {0}',name),body:[box],foot:[]});
    var again=function(){d.close();$('owCompose').requestSubmit()};
    setup(d,box,desc,{mode:'install',base:{compose:text},name:name,again:again});
  },function(e){ownError(e.message)}).then(function(){S.checking=false;check.disabled=false;check.textContent=t('Tjek og fortsæt');render()});
});
"""

_BOOT = r"""
/* ---------- tabs and addresses ---------- */
function go(tab){
  S.tab=tab;
  setHash(tab==='mine'?'#mine':tab==='own'?'#egen':'');
  render();
  var main=$('main');if(main)main.scrollTop=0;
  if(tab==='mine'){loadApps();careLoad();loadRemoved();loadStats()}
}
function goMine(){S.filter='all';go('mine')}
var tabs=Array.prototype.slice.call($('stTabs').children),NAMES=['shop','mine','own'];
tabs.forEach(function(b,i){
  b.addEventListener('click',function(){go(NAMES[i])});
  b.addEventListener('keydown',function(e){
    if(e.key!=='ArrowRight'&&e.key!=='ArrowLeft')return;
    var n=(i+(e.key==='ArrowRight'?1:tabs.length-1))%tabs.length;
    e.preventDefault();go(NAMES[n]);tabs[n].focus();
  });
});
function route(){
  var h=location.hash.slice(1),at=h.indexOf('='),key=at<0?h:h.slice(0,at),id=at<0?'':decodeURIComponent(h.slice(at+1));
  if(!h&&/[?&]tab=mine\b/.test(location.search))key='mine';
  S.tab=key==='mine'||/^srv-/.test(key)?'mine':key==='egen'?'own':'shop';
  if(!/^[a-z0-9][a-z0-9-]{1,40}$/.test(id))id='';
  S.wantEdit=key==='mine'&&id?id:null;
  S.wantOpen=key==='app'&&id?id:null;
  if(location.search)history.replaceState(null,'',location.pathname+(S.tab==='mine'&&!h?'#mine':location.hash));
}
window.addEventListener('hashchange',function(){route();render()});
/* what an address asked for, once the lists are there */
function wants(){
  if(S.wantOpen&&S.store&&S.apps&&ok()){var sid=S.wantOpen;S.wantOpen=null;openApp(sid)}
  if(S.wantEdit&&S.apps&&ok()){
    var id=S.wantEdit;S.wantEdit=null;
    if(stackById(id))openSettings(id);
    else if(byId(id))openEdit(byId(id));
    else{var c=list(dock().items).filter(function(x){return x.name===id})[0];if(c)openContainer(c)}
  }
}

/* ---------- drawing ---------- */
function render(){
  NAMES.forEach(function(name,i){
    tabs[i].setAttribute('aria-selected',String(S.tab===name));
    tabs[i].tabIndex=S.tab===name?0:-1;
    $('stPane-'+name).hidden=S.tab!==name;
  });
  if(S.tab==='shop')shop();
  mine();
  if(S.tab==='own')own();
  wants();
}
function notifyJobs(){
  var now={},started=false,ended={};
  jobs().forEach(function(j){
    if(busyState(j)){now[j.id]=1;if(S.was&&!S.was[j.id])started=true}
    else if(S.was&&S.was[j.id]){
      ended[j.app==='store'?'store':j.app==='feature'?'feature':'app']=1;
      var name=j.app==='store'?t('Butikken'):j.app==='feature'?t('Apps'):appName(j.app),title=KW.jobTitle(j,name);
      if(j.state==='ok'&&j.warning)KW.toast(title+': '+KW.say(j.warning),'bad');
      else if(j.state==='ok')KW.toast(t('{0}: færdig.',title));
      else if(j.state==='failed'){KW.toast(t('{0}: mislykkedes.',title),'bad');if(j.app==='store'||j.app==='feature')want(false)}
    }
  });
  var first=S.was===null;
  S.was=now;
  if(first)return;
  if(ended.feature){S.features=null;loadFeatures()}
  if(ended.store){loadStore();icons()}
  if(ended.app){loadApps();careLoad();loadStore();loadRemoved()}
  else if(started)loadApps();
}
/* a new store has new pictures */
function icons(){S.icons={};asked={}}

var statTimer=0,statBusy=false;
function loadStats(){
  clearTimeout(statTimer);
  if(document.hidden||statBusy||S.tab!=='mine')return;
  var next=function(){statBusy=false;statTimer=setTimeout(loadStats,10000)};
  statBusy=true;
  KW.get('/api/server/stats').then(function(r){
    if(!r||r.ok===false)return;
    S.stats=r.stats&&typeof r.stats==='object'?r.stats:r;
    var all=rows();
    document.querySelectorAll('[data-use]').forEach(function(node){
      var row=all.filter(function(x){return x.key===node.getAttribute('data-use')})[0];
      if(row){node.replaceChildren();KW.add(node,useNodes(row))}
    });
  },function(){S.stats={}}).then(next);
}
var listTimer=0;
function tick(){
  clearTimeout(listTimer);
  if(document.hidden)return;
  loadApps();
  if(S.tab==='mine')careLoad();
  listTimer=setTimeout(tick,12000);
}
document.addEventListener('visibilitychange',function(){if(document.hidden){clearTimeout(statTimer);clearTimeout(listTimer)}else{tick();loadStats()}});

route();
KW.store.on(function(data){
  var first=!S.d;
  S.d=data.server;S.err=data.error||'';
  notifyJobs();render();watch();next();
  if(first&&S.d){loadStats();if(!S.removedAsked){S.removedAsked=1;loadRemoved()}}
});
loadFeatures();loadStore();tick();
render();
"""


def _data():
    """The dictionaries of the page as JavaScript; as JSON they need no entry in EN."""
    values = {"DA": DANISH, "HERO": HERO, "CATEGORIES": CATEGORIES, "BY_CATEGORY": BY_CATEGORY, "BY_APP": BY_APP}
    out = "".join(f"var {name}={json.dumps(value, ensure_ascii=False)};\n" for name, value in values.items())
    return out + "var COMPOSE_BYTES=400000,STORE_ICON='/static/icon-butik.svg';\n"


JS = _data() + _CORE + page_apps.JS + _SHOP + _SETUP + _MINE + page_care.JS + _OWN + _BOOT

EN = {
    **page_apps.EN,
    **page_care.EN,
    "Butik": "Store", "Mine apps": "My apps", "Egen app": "Your own app", "Hent apps": "Get apps",
    "butik installér ny app katalog": "store install new app catalog",
    "start stop genstart opdatér backup gendan fjern log docker container": "start stop restart update backup restore remove log docker container",
    "compose fil docker image program": "compose file docker image program",
    "Henter butikken…": "Fetching the store…", "Søg efter en app": "Search for an app", "Søg efter en app…": "Search for an app…",
    "Kategori": "Category", "Vis": "Show", "Ingen apps passer. Prøv et andet ord, eller vælg Alle.": "No apps match. Try another word, or choose All.",
    "Ingen apps passer.": "No apps match.", "Indsæt en compose-fil": "Paste a compose file",
    "Har appen en færdig docker-compose.yml, så indsæt den her. ": "If the app comes with a docker-compose.yml, paste it here. ",
    "Den bliver tjekket, før noget installeres.": "It is checked before anything is installed.",
    "Compose-fil": "Compose file", "Vælg en fil": "Choose a file", "Tjek og fortsæt": "Check and continue", "Et enkelt program": "A single program",
    "Til én container, hvor du kender navnet ": "For one container, when you know the name of ",
    "på programpakken (Docker-image). Du vælger selv porte, mapper og indstillinger.": "its program package (Docker image). You choose ports, folders and settings yourself.",
    "Tilføj et program": "Add a program", "fx Paperless": "e.g. Paperless",
    "Medier": "Media", "Filer": "Files", "Hus": "Home", "Netværk": "Network", "Værktøj": "Tools", "Kontor": "Office",
    "Alle": "All", "Kører": "Running", "Stoppet": "Stopped", "Reserve": "Standby", "Ukendt": "Unknown",
    "Sådan opdaterer du serverdelen": "How to update the server part", "Sådan slår du apps til": "How to turn apps on",
    "Vi ved ikke, hvad der kører": "We do not know what is running",
    "Ingen apps kan startes eller stoppes. Prøv at genstarte Docker under Ydelse.": "No apps can be started or stopped. Try restarting Docker under Performance.",
    "Gå til Ydelse": "Go to Performance",
    "Installér pakken til apps": "Install the package for apps",
    "Docker Compose fra Ubuntu. Skærmen og reserven kører videre imens.": "Docker Compose from Ubuntu. The screen and the standby keep running meanwhile.",
    "Hent listen over apps": "Fetch the list of apps", "Cirka 180 apps med billeder. Det tager et par minutter.": "About 180 apps with pictures. It takes a few minutes.",
    "Henter appbutikken": "Fetching the app store", "Hent appbutikken": "Get the app store",
    "Du kan lukke siden. Det fortsætter på maskinen.": "You can close the page. It carries on on the machine.",
    "Butikken er ikke hentet endnu. Tryk én gang, så bliver alt sat klar.": "The store has not been fetched yet. Press once and everything is made ready.",
    "Installér {0}": "Install {0}", "Se, hvor langt {0} er": "See how far {0} is", "Åbn {0}": "Open {0}", "Åbn": "Open", "Installeret": "Installed",
    "Hvorfor kan {0} ikke installeres?": "Why can {0} not be installed?", "Hvorfor ikke?": "Why not?", "Hent {0}": "Get {0}", "Hent": "Get", "Installerer…": "Installing…",
    "Serverdelen venter på en opdatering": "The server part is waiting for an update", "Gå til Opdateringer": "Go to Updates",
    "Butikken og nye apps virker først, når serverdelen er opdateret. De apps, du har, kører videre imens.":
        "The store and new apps only work once the server part is updated. The apps you have keep running meanwhile.",
    "Serverdelen venter på en opdatering. Butikken og nye apps virker først bagefter.":
        "The server part is waiting for an update. The store and new apps only work after that.",
    "Kan ikke installeres her": "Cannot be installed here", "Butikken kunne ikke læses": "The store could not be read",
    "Søg blandt {0} apps": "Search {0} apps", "Henter butikken igen: {0}": "Fetching the store again: {0}",
    "Butikken kunne ikke hentes igen. {0}": "The store could not be fetched again. {0}", "Der er en nyere udgave af butikken.": "There is a newer version of the store.",
    "Listen er hentet {0}.": "The list was fetched {0}.", "Opdatér butikken": "Update the store", "Hent butikken igen": "Fetch the store again",
    "Undersøger, hvad appen skal bruge…": "Checking what the app needs…", "udgave {0}": "version {0}",
    "Installeret og kører.": "Installed and running.", "Installeret, men stoppet.": "Installed, but stopped.",
    "Se under Mine apps": "See under My apps", "Indstillinger": "Settings", "Skjul": "Hide", "Vis": "Show", "Ny": "New",
    "Opskriften (compose)": "The recipe (compose)", "Kopiér opskriften": "Copy the recipe",
    "Ændringen kan ikke gemmes": "The change cannot be saved", "Kan ikke installeres på Kiosk": "Cannot be installed on Kiosk",
    "Appen beder om adgang, der kunne skade huset, netværket eller reserven. Derfor siger Kiosk Warden nej:":
        "The app asks for access that could harm the house, the network or the standby. So Kiosk Warden says no:",
    "Sine egne mapper til data.": "Its own folders for data.", "Kan nås fra hjemmenetværket på sine porte.": "Can be reached from the home network on its ports.",
    "Ingen adgang til resten af maskinen.": "No access to the rest of the machine.", "Ja, giv appen den adgang": "Yes, give the app that access",
    "Det får appen adgang til": "What the app gets access to", "Læs de gule punkter. Sig kun ja, hvis du stoler på appen.": "Read the yellow points. Only say yes if you trust the app.",
    "Gem data på": "Keep data on", "Dine filer": "Your files", "Appens egne data": "The app's own data", "Kun læse": "Read only",
    "Her gemmes data": "Where data is kept", "{0} mapper": "{0} folders", "Appen gemmer ingen data.": "The app keeps no data.",
    "Port {0} i appen": "Port {0} in the app",
    "Porten {0} bruges allerede af {1}. Vi har valgt {2} i stedet.": "Port {0} is already used by {1}. We picked {2} instead.",
    "Porten {0} bruges allerede af {1}. Vælg en anden.": "Port {0} is already used by {1}. Choose another.",
    "Appens side": "The app's page", "{0} i appen, {1}": "{0} in the app, {1}", "Port på Kiosk": "Port on Kiosk",
    "Appen åbnes på http://{0} med porten herunder.": "The app opens on http://{0} with the port below.",
    "Gemt. Lad stå tomt for at beholde": "Saved. Leave empty to keep", "Fås hos udbyderen. Må være tom.": "Comes from the provider. May be empty.",
    "Opskriftens standardkode er skiftet ud med en ny, tilfældig kode.": "The recipe's default password has been replaced with a new, random one.",
    # the descriptions of the apps Kiosk Warden sets up itself (catalog/apps.json)
    "Postkassen, som Home Assistant og Zigbee2MQTT bruger til at sende beskeder til hinanden.": "The mailbox that Home Assistant and Zigbee2MQTT use to send messages to each other.",
    "Styrer Zigbee-lamper og -følere gennem et USB-stik og sender dem videre til Home Assistant.": "Runs Zigbee lamps and sensors through a USB stick and passes them on to Home Assistant.",
    "Styrer hjemmet. Kører på maskinens eget netværk, så den kan finde enheder i huset.": "Runs the home. Uses the machine's own network, so it can find devices in the house.",
    "Brug standarden": "Use the default", "Koden står også fast i opskriften, så den er ikke skiftet.": "The password is also written into the recipe, so it has not been changed.",
    "Det skal du udfylde": "What you fill in",
    "Har appen en database, skifter en ny kode her ikke koden inde i den.": "If the app has a database, a new password here does not change the one inside it.",
    "Gem koderne et sted, før du installerer. Du kan også se dem under appens indstillinger.": "Save the passwords somewhere before you install.",
    "Vigtigt fra appen": "Important from the app",
    "Står der en kode i teksten, så gælder den nye kode ovenfor i stedet.": "If the text names a password, the new one above applies instead.",
    "Mappe under filer til {0}": "Folder under filer for {0}", "Tomt: {0}": "Empty: {0}",
    "Avanceret: alle indstillinger og opskriften": "Advanced: all settings and the recipe", "Navn": "Name", "Kort navn": "Short name",
    "Kan ikke ændres.": "Cannot be changed.", "Bruges i mapper. Små bogstaver, tal og bindestreg.": "Used in folders. Lowercase letters, digits and hyphens.",
    "Største hukommelse (MB)": "Maximum memory (MB)", "Programpakker": "Program packages",
    "Udfyld {0}.": "Fill in {0}.",
    "En værdi må ikke indeholde apostroffer eller linjeskift.": "A value may not contain apostrophes or line breaks.",
    "Sæt flueben ved Ja, før appen kan få den adgang.": "Tick Yes before the app can have that access.",
    "Starter…": "Starting…", "Går i gang…": "Starting…",
    "Undersøger appen": "Checking the app", "Henter programmet": "Fetching the program", "Opretter og starter": "Creating and starting",
    "Tjekker, at den bliver ved med at køre": "Checking that it keeps running",
    "{0} blev ikke installeret": "{0} was not installed", "Det lykkedes ikke": "It did not work",
    "{0} er installeret og kører": "{0} is installed and running", "{0} er gemt og kører": "{0} is saved and running",
    "Du kan lukke vinduet. Det fortsætter på maskinen, og du kan følge med her og på forsiden.":
        "You can close this window. It carries on on the machine, and you can follow it here and on the home screen.",
    "Vis log": "Show log", "Luk (det fortsætter)": "Close (it carries on)",
    "Indstillinger for {0}": "Settings for {0}", "Henter indstillingerne…": "Fetching the settings…",
    "Den nye udgave vil have mere adgang": "The new version wants more access",
    "Fjern appen": "Remove the app", "Appen stoppes og fjernes. Dens data gemmes, så du kan hente dem igen under Gemte data.":
        "The app is stopped and removed. Its data is kept, so you can get it back under Saved data.",
    "Slet også data og backups for altid": "Also delete data and backups for good", "Kan ikke fortrydes.": "This cannot be undone.",
    "Fjern og slet alt": "Remove and delete all", "{0} er fjernet. Drevet er ikke sat i, så data ligger stadig på det.":
        "{0} has been removed. The drive is not connected, so the data is still on it.",
    "{0} er fjernet, og data er slettet.": "{0} has been removed and its data deleted.",
    "Kører kun delvist": "Running only in part", "Fra din egen compose-fil": "From your own compose file", "Ny udgave klar": "New version ready",
    "Hent flere apps": "Get more apps", "Hent appbutikken først, så bliver Docker installeret.": "Get the app store first, then Docker is installed.",
    "Vælg en app i butikken, eller indsæt din egen under Egen app.": "Pick an app in the store, or add your own under Your own app.",
    "Egne apps er slået fra på denne maskine.": "Your own apps are switched off on this machine.",
    "Pakken til apps mangler": "The package for apps is missing", "Den skal installeres, før en compose-fil kan bruges.": "It has to be installed before a compose file can be used.",
    "Installér pakken": "Install the package", "Sat op af Kiosk Warden": "Set up by Kiosk Warden", "Klar til huset, også som reserve.": "Ready for the house, also as standby.",
    "Filen er for stor. En compose-fil må højst fylde 400 KB.": "The file is too large. A compose file may be 400 KB at most.",
    "Indsæt compose-filen.": "Paste the compose file.", "Tjekker filen…": "Checking the file…",
    "Butikken": "The store", "Apps": "Apps", "{0}: mislykkedes.": "{0}: failed.",
    # words the machine writes inside its answers
    "Systemdisken": "System disk", "husets DNS": "the house DNS", "netværkets DHCP": "the network's DHCP", "fjernadgang (SSH)": "remote access (SSH)",
    "netværksdelingen": "network sharing", "krypteret web på maskinen": "the machine's encrypted web", "reservens MQTT": "the standby's MQTT",
    "netværkets navne": "network names", "fjernskærmen": "the remote screen", "reservens Home Assistant": "the standby's Home Assistant",
    "AI CLI Hub-reserven": "the AI CLI Hub standby", "et program på maskinen": "a program on the machine",
}
