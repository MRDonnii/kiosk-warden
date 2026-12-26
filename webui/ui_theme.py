"""Themes: five colour sets in light and dark, plus the script that picks one.

This is the only file that may name the theme attributes, and every theme block holds custom properties only.
A test enforces both, so all themes share one DOM, one menu and one set of rules.
"""

THEMES = (("nattevagt", "Nattevagt", "Rolig blågrøn, som et instrument"),
          ("soekort", "Søkort", "Sandfarvet papir, havblå og magenta"),
          ("lyng", "Lyng", "Dæmpet violet og blød"),
          ("kridt", "Kridt", "Sort og hvid, størst kontrast"),
          ("gloed", "Glød", "Varm sand, brun og orange"))
MODES = (("light", "Lyst"), ("dark", "Mørkt"), ("auto", "Som enheden"))
DEFAULT_THEME, DEFAULT_MODE = "nattevagt", "dark"

VARIABLES = ("bg", "panel", "sunk", "ink", "ink2", "line", "line2", "accent", "on-accent", "alt", "ok", "warn", "bad",
             "ok-soft", "warn-soft", "bad-soft", "side", "side-ink", "side-ink2", "side-on", "side-on-ink", "side-line",
             "side-mark", "side-warn", "scheme")

# One line per palette, in the order of VARIABLES (without "scheme", which follows the mode).
_PALETTES = {
    ("nattevagt", "light"): "#f2f5f6 #ffffff #e8edf0 #0f1c27 #495a68 #d5dde2 #a9b7c0 #0a6a75 #ffffff #7a4fb0 #14704a #855400 #b3261e #e2f1ea #fbefd5 #fae5e3 #10232f #eaf3f6 #a3bac6 #21404f #ffffff #24404f #5fd0d2 #f0b54b",
    ("nattevagt", "dark"): "#0b141b #111e28 #172833 #e6eff3 #9db1be #22363f #41606e #56cccd #04191b #c3a1ee #53d191 #f0b54b #ff8175 #10302a #322812 #3a1c1d #070e13 #e6eff3 #8fa5b2 #162a36 #ffffff #1a2c37 #56cccd #f0b54b",
    ("soekort", "light"): "#f3eed9 #fbf8ea #e9e2c5 #14233c #48566d #d6cca6 #a99f7b #9c1766 #ffffff #1f5f99 #19663f #7c4b00 #a81f17 #dfebd3 #f4e3b4 #f3d9cc #bfdbe6 #0e2b45 #33536b #fbf8ea #9c1766 #93bccd #9c1766 #7c4b00",
    ("soekort", "dark"): "#0e1a33 #152444 #1c2f55 #f0edda #adb7cd #2a3e68 #50689a #ff85c8 #2d0a1e #6cc4f5 #66d49a #f2c14e #ff8a70 #143a3c #3a3122 #42242f #09122a #f0edda #9aa8c6 #1c2f55 #ff85c8 #1f3057 #ff85c8 #f2c14e",
    ("lyng", "light"): "#f4f0f7 #fefcff #eae3f0 #251a30 #5b4e68 #dcd2e5 #b0a0bf #6b3aa6 #ffffff #0b6f8c #1b6b50 #875100 #ad1f3c #e1efe9 #f8ebd6 #f8e0e6 #3c2752 #f5eefb #c3b0d6 #5a3c78 #ffffff #56396f #d9b8ff #f2c46b",
    ("lyng", "dark"): "#18111f #211829 #2b2036 #f0eaf6 #b6a8c4 #382b46 #62507a #c8a2f5 #1f0d35 #6fc4dd #68cfa6 #ecb65c #ff8298 #173129 #352717 #3d1a27 #110b17 #f0eaf6 #a593b6 #2f2040 #e2c9ff #271b33 #c8a2f5 #ecb65c",
    ("kridt", "light"): "#ffffff #ffffff #efefef #000000 #404040 #cfcfcf #6f6f6f #000000 #ffffff #1d3fd1 #006b32 #7a4a00 #c00000 #eaf5ee #fdf1d8 #fde8e8 #ffffff #000000 #404040 #000000 #ffffff #000000 #000000 #7a4a00",
    ("kridt", "dark"): "#000000 #0b0b0b #1b1b1b #ffffff #c4c4c4 #333333 #8a8a8a #ffffff #000000 #8ea2ff #4ee28a #ffc247 #ff6b6b #06240f #2a1f00 #300808 #000000 #ffffff #b5b5b5 #ffffff #000000 #4a4a4a #ffffff #ffc247",
    ("gloed", "light"): "#f4eee5 #fffbf5 #ece3d6 #2a2019 #5e4f43 #dacdbc #a8957f #9e3e18 #fff8f2 #2f6690 #2d6a3f #775000 #a6123a #e3edda #f7e6bd #f8dbe0 #ece3d6 #2a2019 #5e4f43 #fffbf5 #9e3e18 #cdbda8 #9e3e18 #775000",
    ("gloed", "dark"): "#16110e #211a16 #2c231d #f3e9de #bcab9b #3b2f27 #6b574a #f2945c #26110a #6fb6e0 #7fce8f #f0c05a #ff7f93 #1c3022 #372a10 #3e1a22 #100c0a #f3e9de #a8978a #2c231d #f8b184 #2a211b #f2945c #f0c05a",
}


def palette(theme, mode):
    values = dict(zip(VARIABLES, _PALETTES[theme, mode].split()))
    values["scheme"] = mode
    return values


def _block(theme, mode):
    body = ";".join(f"--{name}:{value}" for name, value in palette(theme, mode).items())
    return f'[data-theme="{theme}"][data-mode="{mode}"]{{{body}}}'


CSS = "\n".join(_block(theme, mode) for theme, mode in _PALETTES) + "\n"

# Runs in <head> before the first paint. window.KWTheme is the only way the rest of the page reads or sets the look.
BOOT = """(function(){
var d=document.documentElement,T=%s,M=['light','dark','auto'];
function get(k){try{return localStorage.getItem(k)||''}catch(e){return ''}}
function set(k,v){try{localStorage.setItem(k,v)}catch(e){}}
var media=window.matchMedia?matchMedia('(prefers-color-scheme: dark)'):null,now={};
function theme(){var t=get('kw-theme2');return T.indexOf(t)>=0?t:(get('kw-skin')==='ember'?'gloed':'%s')}
function mode(){var m=get('kw-mode');if(M.indexOf(m)>=0)return m;m=get('kw-theme');return M.indexOf(m)>=0?m:'%s'}
function apply(){
 now.theme=now.theme||theme();now.mode=now.mode||mode();
 var r=now.mode==='auto'?(media&&media.matches?'dark':'light'):now.mode;now.resolved=r;
 d.setAttribute('data-theme',now.theme);d.setAttribute('data-mode',r);
 document.querySelectorAll('[data-swatch]').forEach(function(e){e.setAttribute('data-mode',r)});
 document.querySelectorAll('[data-kw-theme]').forEach(function(e){e.setAttribute('aria-pressed',String(e.getAttribute('data-kw-theme')===now.theme))});
 document.querySelectorAll('[data-kw-mode]').forEach(function(e){e.setAttribute('aria-pressed',String(e.getAttribute('data-kw-mode')===now.mode))});
 document.querySelectorAll('[data-mode-icon]').forEach(function(e){e.hidden=e.getAttribute('data-mode-icon')!==r});
 var meta=document.querySelector('meta[name="theme-color"]'),bar=getComputedStyle(d).getPropertyValue('--panel').trim();
 if(meta&&bar)meta.content=bar;
}
window.KWTheme={apply:apply,current:function(){return{theme:now.theme,mode:now.mode,resolved:now.resolved}},
 set:function(t){if(T.indexOf(t)<0)return;now.theme=t;set('kw-theme2',t);apply()},
 setMode:function(m){if(M.indexOf(m)<0)return;now.mode=m;set('kw-mode',m);apply()},
 toggle:function(){this.setMode(now.resolved==='dark'?'light':'dark')}};
apply();
document.addEventListener('DOMContentLoaded',apply);
window.addEventListener('load',apply);
window.addEventListener('storage',function(e){if(/^kw-/.test(e.key||'')){now={};apply()}});
if(media&&media.addEventListener)media.addEventListener('change',apply);
document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('[data-kw-theme],[data-kw-mode],[data-kw-toggle]');if(!b)return;
 if(b.hasAttribute('data-kw-theme'))window.KWTheme.set(b.getAttribute('data-kw-theme'));
 else if(b.hasAttribute('data-kw-mode'))window.KWTheme.setMode(b.getAttribute('data-kw-mode'));
 else window.KWTheme.toggle()});
})();""" % (str([name for name, _, _ in THEMES]), DEFAULT_THEME, DEFAULT_MODE)


def picker():
    """The "Udseende" choices: a small preview per theme, then light/dark/like the device."""
    cards = "".join(
        f'<button type="button" class="theme-card" data-kw-theme="{name}" aria-pressed="false">'
        f'<span class="theme-pv" data-swatch data-theme="{name}" data-mode="dark" aria-hidden="true"><u></u><s><b></b><i></i><em></em></s></span>'
        f'<strong>{label}</strong><small>{note}</small></button>'
        for name, label, note in THEMES)
    modes = "".join(f'<button type="button" data-kw-mode="{mode}" aria-pressed="false">{label}</button>' for mode, label in MODES)
    return (f'<div class="themes" role="group" aria-label="Farvetema">{cards}</div>'
            f'<div class="tabs" role="group" aria-label="Lyst eller mørkt">{modes}</div>')


EN = {
    "Rolig blågrøn, som et instrument": "Calm blue-green, like an instrument",
    "Sandfarvet papir, havblå og magenta": "Sand paper, sea blue and magenta",
    "Dæmpet violet og blød": "Muted violet and soft",
    "Sort og hvid, størst kontrast": "Black and white, highest contrast",
    "Varm sand, brun og orange": "Warm sand, brown and orange",
    "Søkort": "Sea chart", "Lyng": "Heather", "Kridt": "Chalk",
    "Lyst eller mørkt": "Light or dark", "Farvetema": "Colour theme",
    "Lyst": "Light", "Mørkt": "Dark", "Som enheden": "Like the device",
}
