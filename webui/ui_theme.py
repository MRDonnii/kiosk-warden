"""Themes and the scene: five colour sets for the windows (light and dark), the four times
of day of the coast behind them, and the script that picks them.

This is the only file that may name the theme attributes, and every block here holds custom
properties only. A test enforces both, so all looks share one DOM, one menu and one set of rules.
"""

THEMES = (("nattevagt", "Nattevagt", "Fyrets egne farver"),
          ("soekort", "Søkort", "Sandfarvet papir, havblå og magenta"),
          ("lyng", "Lyng", "Dæmpet violet og blød"),
          ("kridt", "Kridt", "Sort og hvid, størst kontrast"),
          ("gloed", "Glød", "Varm sand, brun og orange"))
# Light or dark windows. "day" follows the scene: light by day, dark in the evening and at night.
MODES = (("day", "Følger dagen"), ("light", "Lyst"), ("dark", "Mørkt"), ("device", "Som enheden"))
# The coast behind the windows. "auto" follows the clock.
SCENES = (("auto", "Følger dagen"), ("morgen", "Morgen"), ("dag", "Dag"), ("aften", "Aften"), ("nat", "Nat"))
DEFAULT_THEME, DEFAULT_MODE, DEFAULT_SCENE = "nattevagt", "day", "auto"

VARIABLES = ("bg", "panel", "sunk", "ink", "ink2", "line", "line2", "accent", "on-accent", "alt", "ok", "warn", "bad",
             "ok-soft", "warn-soft", "bad-soft", "scheme")

# One line per palette, in the order of VARIABLES (without "scheme", which follows the mode).
_PALETTES = {
    ("nattevagt", "light"): "#f4f7f8 #ffffff #e6ecef #10222e #4a5b67 #d7dfe3 #9fb0ba #0f5c7e #ffffff #6a4cc0 #136e47 #805000 #b02818 #e0f2ea #fbefd5 #fae5e2",
    ("nattevagt", "dark"): "#111d27 #1a2934 #243440 #eaf1f4 #a6b8c3 #2a3c49 #4a6172 #ffd27a #2b1e02 #a88df0 #63d39b #ffc261 #ff8a78 #17332a #352a14 #3c201d",
    ("soekort", "light"): "#f3eed9 #fbf8ea #e9e2c5 #14233c #48566d #d6cca6 #a99f7b #9c1766 #ffffff #1f5f99 #19663f #7c4b00 #a81f17 #dfebd3 #f4e3b4 #f3d9cc",
    ("soekort", "dark"): "#0e1a33 #152444 #1c2f55 #f0edda #adb7cd #2a3e68 #50689a #ff85c8 #2d0a1e #6cc4f5 #66d49a #f2c14e #ff8a70 #143a3c #3a3122 #42242f",
    ("lyng", "light"): "#f4f0f7 #fefcff #eae3f0 #251a30 #5b4e68 #dcd2e5 #b0a0bf #6b3aa6 #ffffff #0b6f8c #1b6b50 #875100 #ad1f3c #e1efe9 #f8ebd6 #f8e0e6",
    ("lyng", "dark"): "#18111f #211829 #2b2036 #f0eaf6 #b6a8c4 #382b46 #62507a #c8a2f5 #1f0d35 #6fc4dd #68cfa6 #ecb65c #ff8298 #173129 #352717 #3d1a27",
    ("kridt", "light"): "#ffffff #ffffff #efefef #000000 #404040 #cfcfcf #6f6f6f #000000 #ffffff #1d3fd1 #006b32 #7a4a00 #c00000 #eaf5ee #fdf1d8 #fde8e8",
    ("kridt", "dark"): "#000000 #0b0b0b #1b1b1b #ffffff #c4c4c4 #333333 #8a8a8a #ffffff #000000 #8ea2ff #4ee28a #ffc247 #ff6b6b #06240f #2a1f00 #300808",
    ("gloed", "light"): "#f4eee5 #fffbf5 #ece3d6 #2a2019 #5e4f43 #dacdbc #a8957f #9e3e18 #fff8f2 #2f6690 #2d6a3f #775000 #a6123a #e3edda #f7e6bd #f8dbe0",
    ("gloed", "dark"): "#16110e #211a16 #2c231d #f3e9de #bcab9b #3b2f27 #6b574a #f2945c #26110a #6fb6e0 #7fce8f #f0c05a #ff7f93 #1c3022 #372a10 #3e1a22",
}


# The coast, one line per time of day, in the order of SCENE_VARIABLES. "scene-ink" is text that
# stands on the picture or on the frosted "glass" cards over it.
SCENE_VARIABLES = ("sky1", "sky2", "sky3", "sea1", "sea2", "land1", "land2", "land3", "grass2", "grass3", "sun", "sun-y",
                   "stars", "beam", "scene-ink", "tower", "stripe", "iron", "glass", "glass-line", "glass-ok", "glass-warn",
                   "glass-bad")
_SCENES = {
    "morgen": "#8fb4cf #efcdb9 #ffe9c9 #c9b9b4 #5f8299 #cdb893 #a99a6c #6d7650 #7d7b4a #4c5838 #fff3d6 596px 0 0.25 #0f2536 "
              "#f6f3ec #d8412e #26323b rgba(255,255,255,.66) rgba(255,255,255,.72) #0f6b43 #7a4b00 #a92516",
    "dag": "#7dbfe0 #bfe1ec #eef4ea #4f9dbd #22637f #e3d2a4 #c4b179 #7f8b52 #8b9054 #566636 #fffbe8 560px 0 0 #0d2738 "
           "#f6f3ec #d8412e #26323b rgba(255,255,255,.64) rgba(255,255,255,.72) #0f6b43 #7a4b00 #a92516",
    "aften": "#1b2c55 #84456b #f58f5e #a85a63 #232c50 #5a4356 #3b2f42 #201d2e #2c2435 #141320 #ffd08a 632px 0.35 0.6 #ffffff "
             "#e6d3cb #b0392f #26323b rgba(12,24,36,.6) rgba(255,255,255,.14) #7ee2ad #ffcd75 #ffab9c",
    "nat": "#050c1d #0c2140 #234a66 #16374f #071422 #182a35 #101e28 #08121a #1c313c #12222c #e9eef2 566px 1 1 #ffffff "
           "#a9b4bb #8e2f28 #111b22 rgba(12,24,36,.6) rgba(255,255,255,.14) #63d39b #ffc261 #ff8a78",
}
# The same in every look: the lamp's four states, the alarm, and the letter tiles of apps without a picture.
CONSTANTS = {
    "lamp-warm": "#ffe2a0", "lamp-amber": "#ff9d1f", "lamp-red": "#ff4a34", "lamp-dim": "#6c7882",
    "alarm": "#a92516", "on-alarm": "#ffffff", "tile-ink": "#ffffff", "tile0": "#1f6f8f", "tile1": "#6748bd",
    "tile2": "#9c3d2b", "tile3": "#2f6b45", "tile4": "#7a5410", "tile5": "#475569", "screen-glass": "#0b151d",
    "screen-ink": "#b4c6d1",
}


def scene(name):
    return dict(zip(SCENE_VARIABLES, _SCENES[name].split()))


def palette(theme, mode):
    values = dict(zip(VARIABLES, _PALETTES[theme, mode].split()))
    values["scheme"] = mode
    return values


def _declare(values):
    return ";".join(f"--{name}:{value}" for name, value in values.items())


CSS = "\n".join([f":root{{{_declare(CONSTANTS)}}}"]
                + [f'[data-tid="{name}"]{{{_declare(scene(name))}}}' for name in _SCENES]
                + [f'[data-theme="{theme}"][data-mode="{mode}"]{{{_declare(palette(theme, mode))}}}' for theme, mode in _PALETTES]) + "\n"

# Runs in <head> before the first paint. window.KWTheme is the only way the rest of the page reads or sets the look.
BOOT = """(function(){
var d=document.documentElement,T=%s,M=['day','light','dark','device'],S=['auto','morgen','dag','aften','nat'];
function get(k){try{return localStorage.getItem(k)||''}catch(e){return ''}}
function set(k,v){try{localStorage.setItem(k,v)}catch(e){}}
var media=window.matchMedia?matchMedia('(prefers-color-scheme: dark)'):null,now={};
function theme(){var t=get('kw-theme2');return T.indexOf(t)>=0?t:(get('kw-skin')==='ember'?'gloed':'%s')}
function mode(){var m=get('kw-look');if(M.indexOf(m)>=0)return m;m=get('kw-mode')||get('kw-theme');return m==='light'||m==='dark'?m:m==='auto'?'device':'%s'}
function scene(){var s=get('kw-scene');return S.indexOf(s)>=0?s:'%s'}
function clock(){var h=new Date().getHours();return h<5||h>=21?'nat':h<9?'morgen':h<17?'dag':'aften'}
function apply(){
 now.theme=now.theme||theme();now.mode=now.mode||mode();now.scene=now.scene||scene();
 var tid=now.scene==='auto'?clock():now.scene;
 var r=now.mode==='day'?(tid==='morgen'||tid==='dag'?'light':'dark'):now.mode==='device'?(media&&media.matches?'dark':'light'):now.mode;
 now.resolved=r;
 d.setAttribute('data-theme',now.theme);d.setAttribute('data-mode',r);d.setAttribute('data-tid',tid);
 document.querySelectorAll('[data-swatch]').forEach(function(e){e.setAttribute('data-mode',r)});
 ['theme','mode','scene'].forEach(function(k){document.querySelectorAll('[data-kw-'+k+']').forEach(function(e){e.setAttribute('aria-pressed',String(e.getAttribute('data-kw-'+k)===now[k]))})});
 document.querySelectorAll('[data-mode-icon]').forEach(function(e){e.hidden=e.getAttribute('data-mode-icon')!==r});
 var meta=document.querySelector('meta[name="theme-color"]'),bar=getComputedStyle(d).getPropertyValue('--sky1').trim();
 if(meta&&bar)meta.content=bar;
}
window.KWTheme={apply:apply,current:function(){return{theme:now.theme,mode:now.mode,scene:now.scene,resolved:now.resolved}},
 set:function(t){if(T.indexOf(t)<0)return;now.theme=t;set('kw-theme2',t);apply()},
 setMode:function(m){if(M.indexOf(m)<0)return;now.mode=m;set('kw-look',m);apply()},
 setScene:function(s){if(S.indexOf(s)<0)return;now.scene=s;set('kw-scene',s);apply()},
 toggle:function(){this.setMode(now.resolved==='dark'?'light':'dark')}};
apply();
setInterval(apply,60000);
document.addEventListener('DOMContentLoaded',apply);
window.addEventListener('load',apply);
window.addEventListener('pageshow',apply);
window.addEventListener('storage',function(e){if(/^kw-/.test(e.key||'')){now={};apply()}});
if(media&&media.addEventListener)media.addEventListener('change',apply);
document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('[data-kw-theme],[data-kw-mode],[data-kw-scene],[data-kw-toggle]');if(!b)return;
 if(b.hasAttribute('data-kw-theme'))window.KWTheme.set(b.getAttribute('data-kw-theme'));
 else if(b.hasAttribute('data-kw-mode'))window.KWTheme.setMode(b.getAttribute('data-kw-mode'));
 else if(b.hasAttribute('data-kw-scene'))window.KWTheme.setScene(b.getAttribute('data-kw-scene'));
 else window.KWTheme.toggle()});
})();""" % (str([name for name, _, _ in THEMES]), DEFAULT_THEME, DEFAULT_MODE, DEFAULT_SCENE)


def picker():
    """The "Udseende" choices: the coast, light or dark windows, and the windows' colours."""
    scenes = "".join(
        f'<button type="button" data-kw-scene="{name}" aria-pressed="false"><span class="scene-pv {name}"'
        f'{"" if name == "auto" else f" data-tid={chr(34)}{name}{chr(34)}"} aria-hidden="true"></span>{label}</button>'
        for name, label in SCENES)
    modes = "".join(f'<button type="button" data-kw-mode="{mode}" aria-pressed="false">{label}</button>' for mode, label in MODES)
    cards = "".join(
        f'<button type="button" class="theme-card" data-kw-theme="{name}" aria-pressed="false">'
        f'<span class="theme-pv" data-swatch data-theme="{name}" data-mode="dark" aria-hidden="true"><s><b></b><i></i><em></em></s></span>'
        f'<strong>{label}</strong><small>{note}</small></button>'
        for name, label, note in THEMES)
    return (f'<h3>Baggrund</h3><div class="scenes" role="group" aria-label="Baggrund">{scenes}</div>'
            f'<h3>Vinduer</h3><div class="tabs" role="group" aria-label="Lyst eller mørkt">{modes}</div>'
            f'<h3>Vinduernes farver</h3><div class="themes" role="group" aria-label="Farvetema">{cards}</div>')


EN = {
    "Fyrets egne farver": "The lighthouse's own colours",
    "Sandfarvet papir, havblå og magenta": "Sand paper, sea blue and magenta",
    "Dæmpet violet og blød": "Muted violet and soft",
    "Sort og hvid, størst kontrast": "Black and white, highest contrast",
    "Varm sand, brun og orange": "Warm sand, brown and orange",
    "Søkort": "Sea chart", "Lyng": "Heather", "Kridt": "Chalk",
    "Lyst eller mørkt": "Light or dark", "Farvetema": "Colour theme",
    "Lyst": "Light", "Mørkt": "Dark", "Som enheden": "Like the device", "Følger dagen": "Follows the day",
    "Baggrund": "Background", "Vinduer": "Windows", "Vinduernes farver": "Window colours",
    "Morgen": "Morning", "Dag": "Day", "Aften": "Evening", "Nat": "Night",
}
