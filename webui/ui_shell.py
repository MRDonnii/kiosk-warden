#!/usr/bin/env python3
"""The one frame around every page: the page registry, the picture behind it, the dock, the window a
page lives in, search, account menu, warning bar and the static files. Every theme and every time of
day gets exactly this HTML.

A page is a module with CSS, JS, EN, render(ctx) and optionally SEARCH
[(address, label, keywords)]. It is registered in PAGES below. See ui_base.py for
the components and KW.* functions."""

import hashlib
import importlib
import json
import sys
import traceback

import page_home
import page_machine
import page_overview
import page_reserve
import page_screen
import page_settings
import ui_base
import ui_font
import ui_scene
import ui_status
import ui_theme
from ui_base import esc, icon

# Tabler icons (MIT) the frame needs on top of ui_base's.
ui_base.ICONS.update({
    "home": '<path d="M5 12l-2 0l9 -9l9 9l-2 0"/><path d="M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2 -2v-7"/><path d="M9 21v-6a2 2 0 0 1 2 -2h2a2 2 0 0 1 2 2v6"/>',
    "shopping-bag": '<path d="M6.331 8h11.339a2 2 0 0 1 1.977 2.304l-1.255 8.152a3 3 0 0 1 -2.966 2.544h-6.852a3 3 0 0 1 -2.965 -2.544l-1.255 -8.152a2 2 0 0 1 1.977 -2.304"/><path d="M9 11v-5a3 3 0 0 1 6 0v5"/>',
    "folder": '<path d="M5 4h4l3 3h7a2 2 0 0 1 2 2v8a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2v-11a2 2 0 0 1 2 -2"/>',
    "device-sd-card": '<path d="M7 21h10a2 2 0 0 0 2 -2v-14a2 2 0 0 0 -2 -2h-6.172a2 2 0 0 0 -1.414 .586l-3.828 3.828a2 2 0 0 0 -.586 1.414v10.172a2 2 0 0 0 2 2"/><path d="M13 6v2"/><path d="M16 6v2"/><path d="M10 7v1"/>',
})

BROKEN = {}


def _optional(name):
    """A page another part brings along. Not there yet: not in the dock. Broken: left out, the rest must keep working."""
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as error:
        if error.name != name:
            BROKEN[name] = traceback.format_exc()
    except Exception:  # noqa: BLE001 - see the docstring
        BROKEN[name] = traceback.format_exc()
    if name in BROKEN:
        print(BROKEN[name], file=sys.stderr)
    return None


def _page(key, path, label, ico, module, keywords, square=None, dock=None, size="normal", phone=True, also=()):
    return {"key": key, "path": path, "also": also, "label": label, "icon": ico, "module": module, "keywords": keywords,
            "square": square or key, "dock": dock, "size": size, "phone": phone}


# key, address, name, line icon (search and menus), module, search words; then: square icon
# (ui_scene), place in the dock, window "normal"|"smal", and whether the phone's dock has room.
_REGISTRY = [
    ("home", "/", "Hjem", "home", page_home, "forside start apps skrivebord", {}),
    ("overview", "/overview", "Overblik", "activity", page_overview, "status tilstand senest sket døgn", {"square": "overblik"}),
    ("store", "/store", "Butik", "shopping-bag", "page_store", "apps hent installér katalog", {"square": "butik", "dock": 10}),
    ("files", "/files", "Filer", "folder", "page_files", "filer mapper delte dokumenter", {"square": "filer", "dock": 20}),
    ("disks", "/disks", "Drev", "device-sd-card", "page_disks", "diske drev usb plads del", {"square": "drev", "dock": 30}),
    ("vms", "/vms", "Maskiner", "server", "page_vms", "virtuelle maskiner linux windows", {"square": "maskiner", "dock": 40, "phone": False}),
    ("servers", "/servers", "Servere", "server", "page_servers", "servere maskiner svarer ping overvågning netværk",
     {"square": "servere", "dock": 45, "phone": False}),
    ("screen", "/control", "Skærm", "device-desktop", page_screen, "kiosk fjernstyr vnc profiler lysstyrke lydstyrke fejlfinding",
     {"square": "skaerm", "dock": 50, "also": ("/vnc",)}),
    ("reserve", "/reserve", "Reserve", "shield-check", page_reserve, "reserveserver hovedserver overtag", {"dock": 60, "size": "smal"}),
    ("machine", "/machine", "Ydelse", "cpu", page_machine, "maskine tjenester disk lager usb temperatur grafer genstart sluk",
     {"square": "ydelse", "dock": 70, "phone": False}),
    ("settings", "/settings", "Indstillinger", "settings", page_settings, "opsætning udseende tema baggrund mqtt opdatering adgangskode",
     {"square": "indstillinger", "dock": 80, "phone": False, "size": "smal", "also": ("/mqtt", "/updates", "/changelog")}),
]

PAGES = []
for _key, _path, _label, _icon, _module, _words, _extra in _REGISTRY:
    if isinstance(_module, str):
        _module = _optional(_module)
    if _module is not None:
        PAGES.append(_page(_key, _path, _label, _icon, _module, _words, **_extra))

DOCK = sorted((page for page in PAGES if page["dock"] is not None), key=lambda page: page["dock"])


def page_for(path):
    return next((page for page in PAGES if path == page["path"] or path in page["also"]), None)


class Context:
    """What a page's render(ctx) gets. ctx.sv is server.py's namespace (read_conf, esc, ...)."""

    def __init__(self, sv, conf, path="/", query=None, message=None, error=None, **extra):
        self.sv, self.conf, self.path, self.message, self.error = sv, conf, path, message, error
        self.query = query or {}
        self.extra = extra


CSS = r"""
.skip{position:fixed;left:12px;top:-60px;z-index:80;background:var(--panel);border:1px solid var(--line2);border-radius:var(--r);padding:10px 14px}
.skip:focus{top:10px}
body[data-page]{overflow:hidden}

/* the window a page lives in; the picture stays behind it, the dock under it */
.kw-veil{position:fixed;inset:0;z-index:10;background:rgba(4,12,20,.3)}
.kw-win{position:fixed;z-index:20;left:0;right:0;margin:0 auto;top:28px;bottom:106px;width:min(1120px,calc(100vw - 48px));display:flex;flex-direction:column;overflow:hidden;
 background:var(--bg);color:var(--ink);border-radius:22px;box-shadow:0 40px 90px rgba(0,8,18,.45),0 0 0 1px rgba(0,8,18,.16);view-transition-name:kw-win}
.kw-win.smal{width:min(800px,calc(100vw - 48px))}
.kw-win.smal .two{grid-template-columns:minmax(0,1fr)}
.kw-winh{position:relative;z-index:5;display:flex;align-items:center;gap:12px;padding:12px 12px 6px 24px;flex:none}
.kw-winh>img{width:32px;height:32px;flex:none}
.kw-title{font-size:21px;font-weight:700;letter-spacing:-.02em;margin-right:auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kw-main{flex:1;min-height:0;overflow:auto;padding:10px 28px 32px;overscroll-behavior:contain;scroll-padding-top:12px}
.kw-main:focus,.kw-main:focus-visible{outline:0}

/* search, light/dark and the account: top right on the picture, in the title bar of a window */
.kw-tools{display:flex;align-items:center;gap:4px;flex:none}
.kw-tools .iconbtn:hover{background:var(--sunk)}
.kw-tools [data-mode-icon]{display:flex}
.kw-health{display:flex;align-items:center;gap:8px;min-height:36px;max-width:300px;margin-right:4px;padding:0 12px;border:1px solid var(--line);border-radius:var(--r);background:var(--panel);color:var(--ink);text-decoration:none;font-weight:650;font-size:13.5px;white-space:nowrap}
.kw-health>span:last-child{overflow:hidden;text-overflow:ellipsis}
body[data-page="home"] .kw-health,body[data-page="reserve"] .kw-health,body[data-page="overview"] .kw-health{display:none}
.kw-avatar{width:36px;height:36px;margin:0 4px;border-radius:50%;border:1px solid var(--line2);background:var(--panel);color:var(--ink);font-weight:700;font-size:12px;padding:0}
.kw-tools .drop{font-size:15px}
.kw-tools .who small{color:var(--ink2)}

/* the dock */
.kw-nav{position:fixed;left:50%;bottom:16px;transform:translateX(-50%);z-index:30;display:flex;gap:6px;padding:9px 11px;border-radius:24px;
 background:var(--glass);border:1px solid var(--glass-line);color:var(--scene-ink);-webkit-backdrop-filter:blur(24px) saturate(1.3);backdrop-filter:blur(24px) saturate(1.3);view-transition-name:kw-dock}
.kw-item{position:relative;display:block;padding:0 5px 7px;border-radius:14px;color:inherit;text-decoration:none}
.kw-item img{display:block;width:54px;height:54px;transition:transform .2s cubic-bezier(.2,.8,.3,1.3)}
.kw-item:hover img{transform:translateY(-7px) scale(1.07)}
.kw-item>span{position:absolute;bottom:calc(100% + 14px);left:50%;transform:translateX(-50%);background:var(--panel);color:var(--ink);padding:5px 11px;border-radius:9px;font-size:13px;font-weight:650;white-space:nowrap;box-shadow:0 6px 18px rgba(0,8,18,.25);opacity:0;pointer-events:none}
.kw-item:hover>span,.kw-item:focus-visible>span{opacity:1}
.kw-item[aria-current="page"]::after{content:"";position:absolute;left:50%;bottom:-1px;width:18px;height:4px;margin-left:-9px;border-radius:2px;background:currentColor}
.kw-flag{position:absolute;top:-3px;right:0;width:15px;height:15px;border-radius:50%;background:var(--accent);border:2px solid #fff}
.kw-flag.warn{width:18px;height:17px;border:0;border-radius:0;background:var(--lamp-amber);clip-path:polygon(50% 0,100% 100%,0 100%)}
.kw-flag.bad{border-radius:4px;background:var(--alarm)}
:root:has(.sk-full) .kw-nav{display:none}

dialog.kw-dlg .find-h{align-items:center;padding:14px 14px 6px}
.find-h .field{max-width:none;flex:1}
.find-list a{display:flex;align-items:center;gap:12px;min-height:46px;padding:0 12px;border-radius:var(--r);color:var(--ink);text-decoration:none;font-weight:600}
.find-list a:hover,.find-list a.on{background:var(--sunk)}

/* login, first setup, offline: a small window on the picture */
.kw-bare{background:var(--sky1)}
.kw-bare>main{position:relative;z-index:1}

/* windows grow out of their dock icon where the browser can carry a page change over */
@media (prefers-reduced-motion:no-preference){
 @view-transition{navigation:auto}
 ::view-transition-group(root){animation-duration:.24s}
 ::view-transition-group(kw-dock){animation-duration:0s}
 ::view-transition-new(kw-win):only-child{animation:kw-open .34s cubic-bezier(.2,.85,.25,1) both;transform-origin:var(--ox,50%) 112%}
 ::view-transition-old(kw-win):only-child{animation:kw-close .2s ease-in both;transform-origin:50% 112%}
}
@keyframes kw-open{from{opacity:0;transform:scale(.45) translateY(90px)}}
@keyframes kw-close{to{opacity:0;transform:scale(.55) translateY(90px)}}

@media (max-height:760px) and (min-width:761px){.kw-win{top:10px;bottom:94px}.kw-nav{bottom:8px}.kw-item img{width:52px;height:52px}}
@media (max-width:760px){
 .kw-win,.kw-win.smal{top:calc(8px + env(safe-area-inset-top));bottom:0;width:100%;border-radius:22px 22px 0 0}
 .kw-winh{gap:8px;padding:8px 6px 4px max(16px,env(safe-area-inset-left))}
 .kw-winh>img{width:28px;height:28px}
 .kw-title{font-size:19px}
 .kw-main{padding:6px max(14px,env(safe-area-inset-right)) calc(104px + env(safe-area-inset-bottom)) max(14px,env(safe-area-inset-left))}
 .kw-tools{gap:0}
 .kw-tools>[data-kw-toggle]{display:none}
 .kw-health{min-height:44px;margin:0;padding:0 14px}
 .kw-health>span:last-child{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
 .kw-avatar{width:44px;height:44px;margin:0}
 .kw-nav{left:8px;right:8px;transform:none;bottom:calc(8px + env(safe-area-inset-bottom));justify-content:space-around;gap:0;padding:7px 4px 3px;background:var(--panel);color:var(--ink);border-color:var(--line);-webkit-backdrop-filter:none;backdrop-filter:none;box-shadow:0 8px 26px rgba(0,8,18,.3)}
 .kw-nav.crowded .kw-item[data-phone="0"]{display:none}
 .kw-item{padding:0 2px 7px}
 .kw-item img{width:50px;height:50px}
 .kw-item>span:not(.kw-flag){position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);box-shadow:none}
 .kw-flag{right:-2px}
}
@media (max-height:500px){
 .kw-win,.kw-win.smal{top:6px;bottom:66px}
 .kw-winh{padding-top:4px;padding-bottom:0}
 .kw-nav{bottom:4px;padding:4px 8px 0}
 .kw-item img{width:44px;height:44px}
}
@media print{.kw-nav,.kw-veil,.kw-scene,.kw-tools{display:none}body[data-page]{overflow:visible}.kw-win{position:static;width:auto;box-shadow:none}}
"""

JS = r"""
(function(){
'use strict';
var KW=window.KW,t=KW.t,root=document.documentElement;
document.addEventListener('visibilitychange',function(){root.classList.toggle('kw-hidden',document.hidden)});
var nav=document.getElementById('kwNav');
if(!nav)return;
var store=KW.store,page=document.body.dataset.page,main=document.getElementById('main');

/* Old addresses with an anchor (the former /server page). */
var moved={'#srv-reserve':'/reserve','#srv-services':'/machine#srv-services','#srv-machine':'/machine'};
if(location.pathname==='/store'&&moved[location.hash])location.replace(moved[location.hash]);

function flag(key,kind,text){
  var f=nav.querySelector('[data-key="'+key+'"] .kw-flag');
  if(!f)return;
  f.hidden=!kind;
  f.className='kw-flag'+(kind&&kind!=='new'?' '+kind:'');
  if(text){f.setAttribute('role','img');f.setAttribute('aria-label',text)}
}

/* The sheet of light shows the house on every page. The last answer is remembered for a few seconds, so
   going from window to window does not make its colour blink; an old answer is never shown. */
var scene=document.getElementById('kwScene'),pill=document.getElementById('kwHealth'),danger=document.getElementById('kwDanger');
function lamp(colour){if(scene)scene.className='kw-scene lamp-'+colour}
try{var kept=JSON.parse(sessionStorage.getItem('kw-lamp')||'null');if(kept&&Date.now()-kept.at<15000&&/^(warm|amber|red|dim)$/.test(kept.lamp))lamp(kept.lamp)}catch(e){}

store.on(function(d){
  var ov=d.overview||{};
  var state=KW.status.lamp(d),s=state.sentence,res=state.reserve||{},run=res.run||{},coming=KW.returning(res),bad=state.danger;
  lamp(state.lamp);
  try{sessionStorage.setItem('kw-lamp',JSON.stringify({lamp:state.lamp,at:Date.now()}))}catch(e){}
  if(pill){
    var fine=state.lamp==='warm',kind=state.kind;
    var text=bad?t('Fare'):d.error?t('Ingen forbindelse'):s[1];
    pill.hidden=fine;
    pill.setAttribute('href',s[3].length?s[3][0].getAttribute('href'):'/overview');
    if(!fine&&pill.dataset.kind!==kind+text){
      pill.dataset.kind=kind+text;pill.title=text;
      pill.replaceChildren(KW.shape(kind),KW.el('span',null,text));
    }
  }
  if(danger)danger.hidden=!bad;
  flag('reserve',bad?'bad':res.configured&&(coming||res.ready===false||res.hold||(res.main&&res.main.dead_since)||(res.active&&res.active.restarted)||run.state==='failed'||run.state==='interrupted')?'warn':'',t('Reserven kræver opmærksomhed'));
  if(d.overview)flag('settings',ov.update?'new':'',t('Ny opdatering'));
});

/* A window closes with its cross, Escape or its own dock icon. Escape belongs to whatever is open
   on top of the page first: a dialog, a menu, a full screen picture or a field being typed in. */
nav.addEventListener('click',function(e){
  var item=e.target.closest('.kw-item[aria-current="page"]');
  if(item&&!e.ctrlKey&&!e.metaKey&&item.getAttribute('href')===location.pathname){e.preventDefault();location.assign('/')}
});
if(page!=='home')window.addEventListener('keydown',function(e){
  if(e.key!=='Escape'||e.ctrlKey||e.metaKey||e.altKey||e.shiftKey||e.repeat)return;
  var at=document.activeElement;
  if(document.querySelector('dialog[open],[data-open],.sk-full,details.menu[open]')||(at&&/^(input|textarea|select)$/i.test(at.tagName)))return;
  setTimeout(function(){if(!e.defaultPrevented)location.assign('/')},0);
},true);
/* The page scrolls inside the window, so the keyboard should start there. */
window.addEventListener('load',function(){
  if(page!=='home'&&main&&!location.hash&&(!document.activeElement||document.activeElement===document.body))main.focus({preventScroll:true});
});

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
document.querySelectorAll('[data-find]').forEach(function(b){b.addEventListener('click',open)});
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
  if(String(e.key).toLowerCase()==='k'){e.preventDefault();open()}
});
/* Page scripts are deferred and run after this one; fetch when they have all subscribed. */
document.addEventListener('DOMContentLoaded',store.refresh);
})();
"""

EN = {
    "Hjem": "Home", "Overblik": "Overview", "Butik": "Store", "Filer": "Files", "Drev": "Drives", "Maskiner": "Machines",
    "Skærm": "Screen", "Apps": "Apps", "Reserve": "Standby", "Ydelse": "Performance", "Maskine": "Machine",
    "Servere": "Servers", "servere maskiner svarer ping overvågning netværk": "servers machines answering ping monitoring network",
    "Indstillinger": "Settings", "Spring til indholdet": "Skip to content", "Søg": "Search", "Menu": "Menu",
    "Søg efter sider og indstillinger…": "Search pages and settings…", "Ingen sider passer": "No pages match",
    "Skift mellem lyst og mørkt": "Switch between light and dark",
    "Konto": "Account", "Administrator": "Administrator", "Udseende": "Appearance", "Skift administrator-login": "Change administrator login",
    "Log ud": "Log out", "Hovedserveren svarer, mens reserven kører.": "The main server is answering while the standby runs.",
    "Stop reserven nu.": "Stop the standby now.", "Gå til Reserve": "Go to Standby", "Fare": "Danger",
    "Ingen forbindelse": "No connection", "Hovedserver nede": "Main server down", "Fejl": "Error", "Kører": "Running", "Ukendt": "Unknown",
    "Reserven kræver opmærksomhed": "The standby needs attention", "Ny opdatering": "New update",
    "forside start apps skrivebord": "front page start apps desktop",
    "status tilstand senest sket døgn": "status condition latest events day",
    "apps hent installér katalog": "apps get install catalog",
    "filer mapper delte dokumenter": "files folders shared documents",
    "diske drev usb plads del": "disks drives usb space share",
    "virtuelle maskiner linux windows": "virtual machines linux windows",
    "kiosk fjernstyr vnc profiler lysstyrke lydstyrke fejlfinding": "kiosk remote control vnc profiles brightness volume troubleshooting",
    "reserveserver hovedserver overtag": "standby server main server take over",
    "maskine tjenester disk lager usb temperatur grafer genstart sluk": "machine services disk storage usb temperature graphs restart shut down",
    "opsætning udseende tema baggrund mqtt opdatering adgangskode": "setup appearance theme background mqtt update password",
    "tema mørkt lyst farver baggrund nattevagt papir lyng kridt glød": "theme dark light colours background night watch paper heather chalk ember",
    "konto login adgangskode kodeord bruger": "account login password user",
}

SEARCH_EXTRAS = [
    ("/settings#udseende", "Udseende", "tema mørkt lyst farver baggrund nattevagt papir lyng kridt glød"),
    ("/settings#adgang", "Skift administrator-login", "konto login adgangskode kodeord bruger"),
]

MODULES = [page["module"] for page in PAGES]


def english():
    """Every translated text: components, frame, theme names and all pages."""
    words = {}
    for module in [ui_theme, ui_base, ui_status] + MODULES:
        words.update(module.EN)
    words.update(EN)
    return words


def _origins():
    """Where each window grows from: its dock icon, or the middle."""
    middle = (len(DOCK) - 1) / 2
    return "".join(f':root:has(body[data-page="{page["key"]}"]){{--ox:calc(50% + {int((index - middle) * 70)}px)}}\n'
                   for index, page in enumerate(DOCK))


def _static_files():
    build = json.dumps({"dict": english(), "icons": ui_base.ICONS}, ensure_ascii=False).replace("</", "<\\/")
    text = {
        "/static/app.css": ui_theme.CSS + ui_base.CSS + ui_scene.CSS + CSS + _origins(),
        "/static/app.js": f"window.KW_BUILD={build};\n{ui_base.JS}\n{ui_status.JS}\n{JS}",
    }
    for page in PAGES:
        module, key = page["module"], page["key"]
        text[f"/static/page-{key}.css"] = module.CSS
        text[f"/static/page-{key}.js"] = f"(function(){{var KW=window.KW,t=KW.t,el=KW.el;\n{module.JS}\n}})();\n"
    icons = {f"/static/icon-{name}.svg": ui_scene.square(name).encode("utf-8") for name in ui_scene.ICON_NAMES}
    version = hashlib.sha256("".join(text.values()).encode("utf-8") + b"".join(icons.values())).hexdigest()[:12]
    files = {path: ("text/css; charset=utf-8" if path.endswith(".css") else "text/javascript; charset=utf-8", body.encode("utf-8"))
             for path, body in text.items()}
    files.update({path: ("image/svg+xml", body) for path, body in icons.items()})
    files["/static/schibsted.woff2"] = ("font/woff2", ui_font.SCHIBSTED_WOFF2)
    return files, version


STATIC_ASSETS, ASSET_VERSION = _static_files()


def square(name):
    """The address of a square icon (ui_scene.ICON_NAMES)."""
    return f"/static/icon-{name}.svg?v={ASSET_VERSION}"


def _head(title, extra=""):
    v = ASSET_VERSION
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n'
        f'<script>{ui_theme.BOOT}</script>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
        '<meta name="theme-color" content="#0c2140">\n'
        '<meta name="apple-mobile-web-app-capable" content="yes">\n'
        '<meta name="apple-mobile-web-app-title" content="Kiosk Warden">\n'
        '<link rel="manifest" href="/manifest.webmanifest">\n'
        '<link rel="icon" type="image/svg+xml" href="/icon.svg">\n'
        '<link rel="apple-touch-icon" href="/apple-touch-icon.png">\n'
        '<link rel="preload" href="/static/schibsted.woff2" as="font" type="font/woff2" crossorigin>\n'
        f'<link rel="stylesheet" href="/static/app.css?v={v}">\n'
        f'<script src="/static/app.js?v={v}" defer></script>\n'
        f'{extra}<title>{esc(title)} · Kiosk Warden</title>\n</head>\n'
    )


def _dock(active, ctx):
    items = []
    update = ctx.extra.get("update")
    for page in DOCK:
        current = ' aria-current="page"' if page["key"] == active else ""
        hidden = "" if page["key"] == "settings" and update else " hidden"
        items.append(f'<a class="kw-item" href="{page["path"]}" data-key="{page["key"]}" data-phone="{int(page["phone"])}"{current}>'
                     f'<img src="{square(page["square"])}" alt="" width="54" height="54"><span>{page["label"]}</span><i class="kw-flag"{hidden}></i></a>')
    # with five or fewer the phone has room for all of them
    crowded = " crowded" if len(DOCK) > 5 else ""
    return f'<nav class="kw-nav{crowded}" id="kwNav" aria-label="Menu">{"".join(items)}</nav>'


def _tools(ctx):
    username = ctx.conf.get("WEBUI_USERNAME", "admin") or "admin"
    kiosk = ctx.conf.get("KIOSK_NAME") or "Kiosk"
    return (
        '<div class="kw-tools"><a class="kw-health" id="kwHealth" href="/overview" hidden></a>'
        f'<button type="button" class="iconbtn" data-find aria-label="Søg" aria-keyshortcuts="Control+K Meta+K">{icon("search")}</button>'
        '<button type="button" class="iconbtn" data-kw-toggle aria-label="Skift mellem lyst og mørkt" title="Skift mellem lyst og mørkt">'
        f'<span data-mode-icon="dark">{icon("moon")}</span><span data-mode-icon="light" hidden>{icon("sun")}</span></button>'
        '<span class="menu end"><button type="button" class="kw-avatar" data-menu-toggle aria-label="Konto" aria-expanded="false">'
        f'{esc(username[:2].upper())}</button><div class="drop"><div class="who"><b>{esc(username)}</b><small>Administrator</small>'
        f'<small translate="no">{esc(kiosk)} · Kiosk Warden {esc(ctx.sv.current_version())}</small></div><hr>'
        f'<a href="/settings#udseende">{icon("palette")}<span>Udseende</span></a>'
        f'<button type="button" data-kw-toggle>{icon("moon")}<span>Skift mellem lyst og mørkt</span></button>'
        f'<a href="/settings#adgang">{icon("user")}<span>Skift administrator-login</span></a>'
        f'<a href="/logout">{icon("logout")}<span>Log ud</span></a></div></span></div>'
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
    """A whole page inside the frame: the home screen as it is, every other page as a window."""
    key, v = page["key"], ASSET_VERSION
    extra = (f'<link rel="stylesheet" href="/static/page-{key}.css?v={v}">\n'
             f'<script src="/static/page-{key}.js?v={v}" defer></script>\n')
    if key == "home":
        inner = (f'{_tools(ctx)}<main class="kw-home" id="main" tabindex="-1"><div class="kw-page">{body}</div></main>')
    else:
        size = " smal" if page["size"] == "smal" else ""
        inner = (f'<div class="kw-veil" aria-hidden="true"></div><section class="kw-win{size}" aria-labelledby="kwTitle">'
                 f'<header class="kw-winh"><img src="{square(page["square"])}" alt="" width="32" height="32">'
                 f'<span class="kw-title" id="kwTitle">{page["label"]}</span>{_tools(ctx)}'
                 f'<a class="iconbtn kw-close" href="/" aria-label="Luk" title="Luk">{icon("x")}</a></header>'
                 f'<main class="kw-main" id="main" tabindex="-1"><div class="kw-page">{_DANGER}{body}</div></main></section>')
    return (_head(page["label"], extra) +
            f'<body data-page="{key}">\n<a class="skip" href="#main">Spring til indholdet</a>\n'
            f'{ui_scene.SCENE}{inner}{_dock(key, ctx)}{_finder()}</body></html>')


def bare(title, body):
    """Login, first run, offline and other pages without the dock."""
    return _head(title) + f'<body class="kw-bare">\n{ui_scene.SCENE}<main id="main">{body}</main></body></html>'


def render(ctx):
    """The page registered for ctx.path, or None."""
    page = page_for(ctx.path)
    if page is None:
        return None
    ctx.extra.update(pages=PAGES, square=square)
    return document(ctx, page, page["module"].render(ctx))
