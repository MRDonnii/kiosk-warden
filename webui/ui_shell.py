#!/usr/bin/env python3
"""The one frame around every page: the page registry, menu, header, search, account
menu, warning bar and the static files. Every theme gets exactly this HTML.

A page is a module with CSS, JS, EN, render(ctx) and optionally SEARCH
[(address, label, keywords)]. It is registered in PAGES below. See ui_base.py for
the components and KW.* functions."""

import hashlib
import json

import page_apps
import page_machine
import page_overview
import page_reserve
import page_screen
import page_settings
import ui_base
import ui_font
import ui_theme
from ui_base import esc, icon

PAGES = [
    {"key": "overview", "path": "/", "also": (), "label": "Overblik", "icon": "activity", "module": page_overview,
     "keywords": "status forside tilstand"},
    {"key": "screen", "path": "/control", "also": ("/vnc",), "label": "Skærm", "icon": "device-desktop", "module": page_screen,
     "keywords": "kiosk fjernstyr vnc profiler lysstyrke lydstyrke fejlfinding"},
    {"key": "apps", "path": "/apps", "also": (), "label": "Apps", "icon": "apps", "module": page_apps,
     "keywords": "docker programmer butik tilføj"},
    {"key": "reserve", "path": "/reserve", "also": (), "label": "Reserve", "icon": "shield-check", "module": page_reserve,
     "keywords": "reserveserver hovedserver overtag"},
    {"key": "machine", "path": "/machine", "also": (), "label": "Maskine", "icon": "cpu", "module": page_machine,
     "keywords": "tjenester disk lager usb temperatur grafer genstart sluk"},
    {"key": "settings", "path": "/settings", "also": ("/mqtt", "/updates", "/changelog"), "label": "Indstillinger", "icon": "settings",
     "module": page_settings, "keywords": "opsætning udseende tema mqtt opdatering adgangskode"},
]


def page_for(path):
    return next((page for page in PAGES if path == page["path"] or path in page["also"]), None)


class Context:
    """What a page's render(ctx) gets. ctx.sv is server.py's namespace (read_conf, esc, ...)."""

    def __init__(self, sv, conf, path="/", query=None, message=None, error=None, **extra):
        self.sv, self.conf, self.path, self.message, self.error = sv, conf, path, message, error
        self.query = query or {}
        self.extra = extra


CSS = r"""
:root{--nav:216px}
.skip{position:fixed;left:12px;top:-60px;z-index:80;background:var(--panel);border:1px solid var(--line2);border-radius:var(--r);padding:10px 14px}
.skip:focus{top:10px}
.kw-nav{position:fixed;inset:0 auto 0 0;width:var(--nav);z-index:30;display:flex;flex-direction:column;gap:2px;overflow-y:auto;padding:12px 8px;background:var(--side);color:var(--side-ink);border-right:1px solid var(--side-line)}
.kw-nav a,.kw-nav button{color:inherit;text-decoration:none;border:0;background:transparent}
.kw-nav .kw-brand{display:flex;align-items:center;gap:10px;min-height:40px;padding:0 9px;margin-bottom:12px;font-weight:700;font-size:15px;white-space:nowrap}
.kw-mark{width:28px;height:28px;border-radius:var(--r);border:1.5px solid var(--side-mark);color:var(--side-mark);display:grid;place-items:center;flex:none}
.kw-nav .kw-item{position:relative;display:flex;align-items:center;gap:11px;min-height:42px;padding:0 11px;border-radius:var(--r);color:var(--side-ink2);font-weight:600;white-space:nowrap}
.kw-nav .kw-item:hover{color:var(--side-ink)}
.kw-nav .kw-item[aria-current="page"]{background:var(--side-on);color:var(--side-on-ink);box-shadow:inset 3px 0 0 var(--side-mark)}
.kw-flag{margin-left:auto;width:8px;height:8px;border-radius:50%;background:var(--side-mark);flex:none}
.kw-flag.warn{width:10px;height:10px;border-radius:0;background:var(--side-warn);clip-path:polygon(50% 0,100% 100%,0 100%)}
.kw-flag.bad{width:10px;height:10px;border-radius:2px;background:var(--side-warn);box-shadow:0 0 0 2px var(--side),0 0 0 3px var(--side-warn)}
.kw-nav-end{margin-top:auto;display:flex;flex-direction:column;gap:4px;padding-top:12px}
.kw-nav .kw-collapse{display:flex;align-items:center;gap:11px;min-height:40px;padding:0 11px;border-radius:var(--r);color:var(--side-ink2);font-weight:500;white-space:nowrap}
.kw-ver{font-size:12px;color:var(--side-ink2);padding:0 11px;white-space:nowrap}
.kw-top{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:8px;min-height:56px;margin-left:var(--nav);padding:6px 28px;background:var(--bg);border-bottom:1px solid var(--line)}
.kw-brand-m{display:none}
.kw-where{font-weight:650;margin-right:auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kw-search{display:flex;align-items:center;gap:8px;min-height:36px;min-width:230px;padding:0 8px 0 11px;border:1px solid var(--line);border-radius:var(--r);background:var(--panel);color:var(--ink2)}
.kw-search span{margin-right:auto}
.kw-search kbd{font:600 11px var(--mono);border:1px solid var(--line2);border-radius:4px;padding:1px 5px}
.kw-health{display:flex;align-items:center;gap:8px;min-height:36px;padding:0 11px;border:1px solid var(--line);border-radius:var(--r);color:var(--ink);text-decoration:none;font-weight:600;font-size:13px;white-space:nowrap}
.kw-avatar{width:36px;height:36px;border-radius:50%;border:1px solid var(--line2);background:var(--panel);font-weight:700;font-size:12px;padding:0}
.kw-main{margin-left:var(--nav);padding:28px 32px 72px}
.kw-page{max-width:1120px}
dialog.kw-dlg .find-h{align-items:center;padding-left:14px}
.find-h .field{max-width:none;flex:1}
.find-list a{display:flex;align-items:center;gap:12px;min-height:44px;padding:0 10px;border-radius:var(--r);color:var(--ink);text-decoration:none;font-weight:500}
.find-list a:hover,.find-list a.on{background:var(--sunk)}

@media (min-width:861px){
 html.nav-collapsed{--nav:60px}
 .nav-collapsed .kw-nav{padding-inline:8px}
 .nav-collapsed .kw-nav .kw-brand>span:last-child,.nav-collapsed .kw-item>span:not(.kw-flag),.nav-collapsed .kw-collapse>span,.nav-collapsed .kw-ver{display:none}
 .nav-collapsed .kw-flag{position:absolute;top:8px;right:8px}
 .nav-collapsed .kw-collapse>svg{transform:rotate(180deg)}
}
@media (max-width:860px){
 .kw-nav{inset:auto 0 0 0;width:auto;flex-direction:row;align-items:stretch;gap:0;overflow:visible;border-right:0;border-top:1px solid var(--side-line);padding:0 max(2px,env(safe-area-inset-right)) env(safe-area-inset-bottom) max(2px,env(safe-area-inset-left))}
 .kw-nav .kw-brand,.kw-nav-end{display:none}
 .kw-nav .kw-item{flex:1 1 auto;flex-direction:column;justify-content:center;gap:3px;min-height:56px;min-width:44px;padding:0 1px;border-radius:0;font-size:10.5px}
 .kw-nav .kw-item[aria-current="page"]{box-shadow:inset 0 3px 0 var(--side-mark)}
 .kw-nav .kw-flag{position:absolute;margin:0;top:8px;left:calc(50% + 9px)}
 .kw-top{margin-left:0;gap:6px;padding:calc(6px + env(safe-area-inset-top)) max(12px,env(safe-area-inset-right)) 6px max(14px,env(safe-area-inset-left))}
 .kw-brand-m{display:grid;place-items:center;width:44px;height:44px;flex:none;border-radius:var(--r);border:1.5px solid var(--accent);color:var(--accent)}
 .kw-where{font-size:13.5px;margin-left:2px}
 .kw-search{min-width:0;width:44px;height:44px;justify-content:center;padding:0;border:0;background:transparent;color:var(--ink)}
 .kw-search span,.kw-search kbd{display:none}
 .kw-health,.kw-avatar{min-height:44px}
 .kw-avatar{width:44px;height:44px}
 .kw-health{padding:0 9px}
 .kw-main{margin-left:0;padding:18px max(16px,env(safe-area-inset-right)) calc(92px + env(safe-area-inset-bottom)) max(16px,env(safe-area-inset-left))}
}
@media (max-width:400px){
 .kw-where{display:none}
 .kw-brand-m{margin-right:auto}
}
@media print{.kw-nav,.kw-top{display:none}.kw-main,.kw-top{margin-left:0}}
"""

JS = r"""
(function(){
'use strict';
var KW=window.KW,t=KW.t,root=document.documentElement;
var nav=document.getElementById('kwNav');
if(!nav)return;
var store=KW.store;

/* Old addresses with an anchor (the former /server page). */
var moved={'#srv-reserve':'/reserve','#srv-services':'/machine#srv-services','#srv-machine':'/machine'};
if(location.pathname==='/apps'&&moved[location.hash])location.replace(moved[location.hash]);

function flag(key,kind,text){
  var f=nav.querySelector('[data-key="'+key+'"] .kw-flag');
  if(!f)return;
  f.hidden=!kind;
  f.className='kw-flag'+(kind&&kind!=='new'?' '+kind:'');
  if(text){f.setAttribute('role','img');f.setAttribute('aria-label',text)}
}
var pill=document.getElementById('kwHealth'),danger=document.getElementById('kwDanger');
function health(kind,text){
  if(pill.dataset.kind===kind+text)return;
  pill.dataset.kind=kind+text;
  pill.replaceChildren(KW.shape(kind),KW.el('span',null,text));
}
var known={}; /* what was last known of the reserve: a machine that stops answering must not make the danger disappear */
store.on(function(d){
  var sv=d.server||{},ov=d.overview||{};
  if(sv.ok||sv.setup)known=sv.reserve||{};
  var res=known,run=res.run||{},items=res.items||[],coming=KW.returning(res),bad=res.danger&&!coming;
  if(danger)danger.hidden=!bad;
  if(bad)health('bad',t('Fare'));
  else if(d.error)health('unk',t('Ingen forbindelse'));
  else if(res.configured&&res.main&&res.main.state==='down')health(items.some(function(i){return i.running})?'act':'bad',t('Hovedserver nede'));
  else if(ov.health==='OFF'||ov.chrome===false)health('bad',t('Fejl'));
  else if(ov.health==='ON')health('ok',t('Kører'));
  else health('unk',t('Ukendt'));
  flag('reserve',bad?'bad':res.configured&&(coming||res.ready===false||res.hold||(res.main&&res.main.dead_since)||(res.active&&res.active.restarted)||run.state==='failed'||run.state==='interrupted')?'warn':'',t('Reserven kræver opmærksomhed'));
  if(d.overview)flag('settings',ov.update?'new':'',t('Ny opdatering'));
});

/* Collapsible side menu (desktop): the button or Ctrl/Cmd+B. */
var fold=nav.querySelector('[data-nav-collapse]');
function folded(on){
  root.classList.toggle('nav-collapsed',on);
  fold.setAttribute('aria-expanded',String(!on));
  var label=on?t('Fold menuen ud'):t('Klap menuen sammen');
  fold.setAttribute('aria-label',label);fold.title=label;
  try{localStorage.setItem('kioskwarden.nav.collapsed',on?'1':'0')}catch(e){}
}
if(root.classList.contains('nav-collapsed'))folded(true);
fold.addEventListener('click',function(){folded(!root.classList.contains('nav-collapsed'))});

/* Search (Ctrl/Cmd+K): pages and settings, every typed word must match. */
var find=document.getElementById('kwFind'),input=find.querySelector('input'),links=Array.prototype.slice.call(find.querySelectorAll('.find-list a')),none=find.querySelector('.find-none'),at=0;
function shown(){return links.filter(function(a){return !a.hidden})}
function mark(){shown().forEach(function(a,i){a.classList.toggle('on',i===at)});var on=shown()[at];if(on)on.scrollIntoView({block:'nearest'})}
function filter(){
  var words=input.value.toLowerCase().split(/\s+/).filter(Boolean);
  links.forEach(function(a){var hay=(a.textContent+' '+a.dataset.keywords).toLowerCase();a.hidden=!words.every(function(w){return hay.indexOf(w)>=0})});
  none.hidden=shown().length>0;at=0;mark();
}
function open(){if(find.open)return;input.value='';filter();find.showModal();input.focus()}
document.querySelector('[data-find]').addEventListener('click',open);
find.querySelector('[data-close]').addEventListener('click',function(){find.close()});
find.addEventListener('click',function(e){if(e.target===find||e.target.closest('.find-list a'))find.close()});
input.addEventListener('input',filter);
input.addEventListener('keydown',function(e){
  var list=shown();
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();at=(at+(e.key==='ArrowDown'?1:list.length-1))%(list.length||1);mark()}
  else if(e.key==='Enter'&&list[at]){e.preventDefault();find.close();location.assign(list[at].getAttribute('href'))}
});
document.addEventListener('keydown',function(e){
  if(!(e.ctrlKey||e.metaKey)||e.altKey||e.shiftKey)return;
  var key=String(e.key).toLowerCase(),typing=/^(input|textarea|select)$/i.test((e.target||{}).tagName||'');
  if(key==='k'){e.preventDefault();open()}
  else if(key==='b'&&!typing){e.preventDefault();folded(!root.classList.contains('nav-collapsed'))}
});
/* Page scripts are deferred and run after this one; fetch when they have all subscribed. */
document.addEventListener('DOMContentLoaded',store.refresh);
})();
"""

EN = {
    "Overblik": "Overview", "Skærm": "Screen", "Apps": "Apps", "Reserve": "Standby", "Maskine": "Machine",
    "Indstillinger": "Settings", "Spring til indholdet": "Skip to content", "Søg": "Search", "Menu": "Menu",
    "Søg efter sider og indstillinger…": "Search pages and settings…", "Ingen sider passer": "No pages match",
    "Klap menuen sammen": "Collapse menu", "Fold menuen ud": "Expand menu", "Skift mellem lyst og mørkt": "Switch between light and dark",
    "Konto": "Account", "Administrator": "Administrator", "Udseende": "Appearance", "Skift administrator-login": "Change administrator login",
    "Log ud": "Log out", "Hovedserveren svarer, mens reserven kører.": "The main server is answering while the standby runs.",
    "Stop reserven nu.": "Stop the standby now.", "Gå til Reserve": "Go to Standby", "Fare": "Danger",
    "Ingen forbindelse": "No connection", "Hovedserver nede": "Main server down", "Fejl": "Error", "Kører": "Running", "Ukendt": "Unknown",
    "Reserven kræver opmærksomhed": "The standby needs attention", "Ny opdatering": "New update",
    "status forside tilstand": "status home condition",
    "kiosk fjernstyr vnc profiler lysstyrke lydstyrke fejlfinding": "kiosk remote control vnc profiles brightness volume troubleshooting",
    "docker programmer butik tilføj": "docker programs store add",
    "reserveserver hovedserver overtag": "standby server main server take over",
    "tjenester disk lager usb temperatur grafer genstart sluk": "services disk storage usb temperature graphs restart shut down",
    "opsætning udseende tema mqtt opdatering adgangskode": "setup appearance theme mqtt update password",
    "tema mørkt lyst farver nattevagt søkort lyng kridt glød": "theme dark light colours night watch chart heather chalk ember",
    "konto login adgangskode kodeord bruger": "account login password user",
}

SEARCH_EXTRAS = [
    ("/settings#udseende", "Udseende", "tema mørkt lyst farver nattevagt søkort lyng kridt glød"),
    ("/settings#adgang", "Skift administrator-login", "konto login adgangskode kodeord bruger"),
]

MODULES = [page["module"] for page in PAGES]


def english():
    """Every translated text: components, frame, theme names and all pages."""
    words = {}
    for module in [ui_theme, ui_base] + MODULES:
        words.update(module.EN)
    words.update(EN)
    return words


def _static_files():
    build = json.dumps({"dict": english(), "icons": ui_base.ICONS}, ensure_ascii=False).replace("</", "<\\/")
    text = {
        "/static/app.css": ui_theme.CSS + ui_base.CSS + CSS,
        "/static/app.js": f"window.KW_BUILD={build};\n{ui_base.JS}\n{JS}",
    }
    for page in PAGES:
        module, key = page["module"], page["key"]
        text[f"/static/page-{key}.css"] = module.CSS
        text[f"/static/page-{key}.js"] = f"(function(){{var KW=window.KW,t=KW.t,el=KW.el;\n{module.JS}\n}})();\n"
    version = hashlib.sha256("".join(text.values()).encode("utf-8")).hexdigest()[:12]
    files = {path: ("text/css; charset=utf-8" if path.endswith(".css") else "text/javascript; charset=utf-8", body.encode("utf-8"))
             for path, body in text.items()}
    files["/static/inter.woff2"] = ("font/woff2", ui_font.INTER_WOFF2)
    return files, version


STATIC_ASSETS, ASSET_VERSION = _static_files()

# The sidebar's folded state must be there before the first paint, like the theme.
_FOLD_BOOT = "try{if(localStorage.getItem('kioskwarden.nav.collapsed')==='1')document.documentElement.classList.add('nav-collapsed')}catch(e){}"


def _head(title, extra=""):
    v = ASSET_VERSION
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n'
        f'<script>{ui_theme.BOOT}\n{_FOLD_BOOT}</script>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
        '<meta name="theme-color" content="#10151b">\n'
        '<meta name="apple-mobile-web-app-capable" content="yes">\n'
        '<meta name="apple-mobile-web-app-title" content="Kiosk Warden">\n'
        '<link rel="manifest" href="/manifest.webmanifest">\n'
        '<link rel="icon" type="image/svg+xml" href="/icon.svg">\n'
        '<link rel="apple-touch-icon" href="/apple-touch-icon.png">\n'
        '<link rel="preload" href="/static/inter.woff2" as="font" type="font/woff2" crossorigin>\n'
        f'<link rel="stylesheet" href="/static/app.css?v={v}">\n'
        f'<script src="/static/app.js?v={v}" defer></script>\n'
        f'{extra}<title>{esc(title)} · Kiosk Warden</title>\n</head>\n'
    )


LOGO = icon("device-desktop")


def _menu(active, ctx):
    items = []
    update = ctx.extra.get("update")
    for page in PAGES:
        current = ' aria-current="page"' if page["key"] == active else ""
        hidden = "" if page["key"] == "settings" and update else " hidden"
        items.append(f'<a class="kw-item" href="{page["path"]}" data-key="{page["key"]}" title="{page["label"]}"{current}>'
                     f'{icon(page["icon"])}<span>{page["label"]}</span><i class="kw-flag"{hidden}></i></a>')
    return (f'<nav class="kw-nav" id="kwNav" aria-label="Menu"><a class="kw-brand" href="/" aria-label="Kiosk Warden">'
            f'<span class="kw-mark">{LOGO}</span><span>Kiosk Warden</span></a>{"".join(items)}'
            '<div class="kw-nav-end"><button type="button" class="kw-collapse" data-nav-collapse aria-controls="kwNav" aria-expanded="true" '
            f'aria-keyshortcuts="Control+B Meta+B" aria-label="Klap menuen sammen" title="Klap menuen sammen">{icon("chevron-left")}'
            f'<span>Klap menuen sammen</span></button><span class="kw-ver">{esc(ctx.sv.current_version())}</span></div></nav>')


def _header(ctx):
    username = ctx.conf.get("WEBUI_USERNAME", "admin") or "admin"
    health = ctx.extra.get("health", "?")
    kind, label = {"ON": ("ok", "Kører"), "OFF": ("bad", "Fejl")}.get(health, ("unk", "Ukendt"))
    return (
        f'<header class="kw-top"><a class="kw-brand-m" href="/" aria-label="Kiosk Warden">{LOGO}</a>'
        f'<span class="kw-where">{esc(ctx.conf.get("KIOSK_NAME") or "Kiosk")}</span>'
        f'<button type="button" class="kw-search" data-find aria-label="Søg" aria-keyshortcuts="Control+K Meta+K">{icon("search")}<span>Søg</span><kbd>Ctrl K</kbd></button>'
        f'<a class="kw-health" id="kwHealth" href="/">{ui_base.state_shape(kind)}<span>{label}</span></a>'
        '<button type="button" class="iconbtn" data-kw-toggle aria-label="Skift mellem lyst og mørkt" title="Skift mellem lyst og mørkt">'
        f'<span data-mode-icon="dark">{icon("moon")}</span><span data-mode-icon="light" hidden>{icon("sun")}</span></button>'
        '<span class="menu end"><button type="button" class="kw-avatar" data-menu-toggle aria-label="Konto" aria-expanded="false">'
        f'{esc(username[:2].upper())}</button><div class="drop"><div class="who"><b>{esc(username)}</b><small>Administrator</small></div><hr>'
        f'<a href="/settings#udseende">{icon("palette")}<span>Udseende</span></a>'
        f'<a href="/settings#adgang">{icon("user")}<span>Skift administrator-login</span></a>'
        f'<a href="/logout">{icon("logout")}<span>Log ud</span></a></div></span></header>'
    )


def _finder():
    entries = [(page["path"], page["label"], page["icon"], page["keywords"]) for page in PAGES]
    extras = list(SEARCH_EXTRAS)
    for module in MODULES:
        extras += getattr(module, "SEARCH", [])
    for href, label, words in extras:
        page = page_for(href.split("#")[0].split("?")[0])
        entries.append((href, label, page["icon"] if page else "search", words))
    links = "".join(f'<a href="{esc(href)}" data-keywords="{esc(words)}">{icon(ico)}<span>{esc(label)}</span></a>'
                    for href, label, ico, words in entries)
    return ('<dialog class="kw-dlg" id="kwFind" aria-label="Søg"><div class="dlg-h find-h">'
            '<input class="field" type="search" autocomplete="off" enterkeyhint="go" placeholder="Søg efter sider og indstillinger…" aria-label="Søg">'
            f'<button type="button" class="iconbtn" data-close aria-label="Luk">{icon("x")}</button></div>'
            f'<div class="dlg-b"><div class="find-list">{links}</div><p class="muted find-none" hidden>Ingen sider passer</p></div></dialog>')


_DANGER = ('<div class="banner bad" id="kwDanger" role="alert" hidden><span class="st bad" aria-hidden="true"></span>'
           '<div><b>Hovedserveren svarer, mens reserven kører.</b> Stop reserven nu.</div>'
           '<a class="btn danger" href="/reserve">Gå til Reserve</a></div>')


def document(ctx, page, body):
    """A whole page inside the frame."""
    key, v = page["key"], ASSET_VERSION
    extra = (f'<link rel="stylesheet" href="/static/page-{key}.css?v={v}">\n'
             f'<script src="/static/page-{key}.js?v={v}" defer></script>\n')
    return (_head(page["label"], extra) +
            f'<body data-page="{key}">\n<a class="skip" href="#main">Spring til indholdet</a>\n'
            f'{_menu(key, ctx)}{_header(ctx)}'
            f'<main class="kw-main" id="main" tabindex="-1"><div class="kw-page">{_DANGER}{body}</div></main>'
            f'{_finder()}</body></html>')


def bare(title, body):
    """Login, first run, offline and other pages without the menu."""
    return (_head(title) + f'<body class="kw-bare">\n<main id="main">{body}</main></body></html>')


def render(ctx):
    """The page registered for ctx.path, or None."""
    page = page_for(ctx.path)
    if page is None:
        return None
    return document(ctx, page, page["module"].render(ctx))
