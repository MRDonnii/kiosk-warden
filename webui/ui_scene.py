"""The coast behind every page, and the square icons of the dock.

The scene is one fixed SVG (its colours come from ui_theme's variables, its lamp from the class on
.kw-scene) plus two plain boxes for the glow and the turning beam, so only the beam ever moves and
the browser can move it without repainting the picture."""

import random


def _draw():
    rnd = random.Random(7)
    stars = "".join(f'<circle cx="{rnd.randint(0, 1600)}" cy="{int(rnd.random() ** 1.4 * 560)}" r="{rnd.choice((1, 1, 1.5, 2))}" '
                    f'opacity="{rnd.choice((".35", ".6", ".9"))}"/>' for _ in range(90))

    def grass(x0, x1, ground, count, high, cls):
        blades = ""
        for _ in range(count):
            x, bend, tall = rnd.uniform(x0, x1), rnd.uniform(-16, 20), rnd.uniform(.5, 1) * high
            blades += f"M{x:.0f} {ground(x) + 4:.0f}q{bend * .2:.0f} -{tall * .6:.0f} {bend:.0f} -{tall:.0f}"
        return f'<path d="{blades}" class="{cls}"/>'

    glints = "".join(f'<rect x="{1130 - width / 2 + rnd.randint(-26, 26):.0f}" y="{668 + row * 13}" width="{width}" height="3" rx="1.5"/>'
                     for row, width in enumerate((150, 120, 170, 90, 140, 70, 110, 50, 80, 40)))
    return (
        '<svg class="sc" viewBox="0 0 1600 1000" preserveAspectRatio="xMidYMax slice" focusable="false">'
        '<defs><linearGradient id="kwsky" x1="0" y1="0" x2="0" y2="1"><stop class="s1"/><stop offset=".55" class="s2"/>'
        '<stop offset="1" class="s3"/></linearGradient><linearGradient id="kwsea" x1="0" y1="0" x2="0" y2="1">'
        '<stop class="v1"/><stop offset="1" class="v2"/></linearGradient></defs>'
        '<rect width="1600" height="660" fill="url(#kwsky)"/>'
        f'<g class="stars">{stars}</g><circle class="sun" cx="1130" cy="0" r="46"/>'
        f'<rect y="655" width="1600" height="345" fill="url(#kwsea)"/><g class="glints">{glints}</g>'
        '<path class="d1" d="M0 742C180 690 330 700 520 742S900 800 1130 770s330-46 470-34v264H0z"/>'
        '<path d="M236 478h52l17 262h-86z" class="tw"/>'
        '<path d="M232.6 530h58.8l3.5 54h-65.8zM225.7 638h72.6l3.5 54h-79.6z" class="rd"/>'
        '<path d="M262 478h26l17 262h-43z" class="shade"/><rect x="226" y="468" width="72" height="11" rx="2" class="ir"/>'
        '<rect x="241" y="426" width="42" height="42" class="lens"/>'
        '<path d="M241 426v42M255 426v42M269 426v42M283 426v42" class="bars"/><path d="M234 427L262 402l28 25z" class="rd"/>'
        '<rect x="260" y="390" width="4" height="13" class="ir"/><path d="M255 740v-24a7 7 0 0 1 14 0v24z" class="ir"/>'
        '<rect x="258" y="600" width="8" height="13" rx="3" class="ir"/>'
        '<path class="d2" d="M0 770c120-54 250-62 390-28s250 98 470 88 470-70 740-24v194H0z"/>'
        + grass(20, 470, lambda x: 752 + abs(x - 250) * .09, 110, 34, "g2") +
        '<path class="d3" d="M0 878c190-60 360-52 560-14s420 62 620 32 320-62 420-48v152H0z"/>'
        + grass(0, 620, lambda x: 852 + abs(x - 330) * .05, 140, 46, "g3")
        + grass(1180, 1600, lambda x: 868 - (x - 1180) * .045, 90, 42, "g3") +
        "</svg>"
    )


# The lamp starts dim: until the page knows how the house is, the lighthouse does not say "fine".
SCENE = ('<div class="kw-scene lamp-dim" id="kwScene" aria-hidden="true"><div class="kw-coast">' + _draw() +
         '<i class="beam"></i><i class="glow"></i></div></div>')

# ---------- the dock's square icons, served as /static/icon-<name>.svg ----------
_GLYPHS = {
    "butik": ("#ef6a4c", "#d94a35", '<path d="M14 19h20l2 19a3 3 0 0 1-3 3H15a3 3 0 0 1-3-3z" fill="#fff"/><path d="M18 22v-5a6 6 0 0 1 12 0v5" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round"/><path d="M18 24a6 6 0 0 0 12 0" fill="none" stroke="#d94a35" stroke-width="2.6" stroke-linecap="round"/>'),
    "filer": ("#4aa8e0", "#2380c2", '<path d="M9 15a3 3 0 0 1 3-3h8l4 4h12a3 3 0 0 1 3 3v3H9z" fill="#cfe9fa"/><path d="M9 20h30v14a3 3 0 0 1-3 3H12a3 3 0 0 1-3-3z" fill="#fff"/>'),
    "drev": ("#7d93a3", "#526878", '<rect x="10" y="10" width="28" height="28" rx="5" fill="#fff"/><circle cx="24" cy="22" r="8" fill="none" stroke="#526878" stroke-width="2.6"/><circle cx="24" cy="22" r="2.2" fill="#526878"/><circle cx="33" cy="33.5" r="1.8" fill="#38b27a"/>'),
    "maskiner": ("#8f74dd", "#6748bd", '<rect x="9" y="11" width="22" height="16" rx="3" fill="#cfc3f3"/><rect x="16" y="18" width="23" height="17" rx="3" fill="#fff"/><path d="M21 23l4 3.5-4 3.5M28 30h6" fill="none" stroke="#6748bd" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'),
    "skaerm": ("#2fb39c", "#138572", '<rect x="8" y="11" width="32" height="21" rx="3" fill="#fff"/><rect x="11" y="14" width="26" height="15" rx="1.5" fill="#138572"/><path d="M13 27l6-6 4 4 5-7 7 9z" fill="#8fe0cf"/><path d="M18 38h12M24 32v6" stroke="#fff" stroke-width="3" stroke-linecap="round"/>'),
    "reserve": ("#1c4560", "#0e2c42", '<path d="M20 18h8l2.5 21h-13z" fill="#fff"/><path d="M19.4 23h9.2l.6 5H18.8zM18.2 33h11.6l.6 5H17.6z" fill="#e0412f"/><path d="M19 12.5h10V18H19z" fill="#ffd36b"/><path d="M18 12.5L24 8l6 4.5z" fill="#e0412f"/><path d="M31 14l9-3v8zM17 14l-9-3v8z" fill="#ffd36b" opacity=".75"/>'),
    "ydelse": ("#4b5563", "#2b333e", '<path d="M10 31a14 14 0 1 1 28 0" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round"/><path d="M24 31l7-9" stroke="#ff9b54" stroke-width="3.4" stroke-linecap="round"/><circle cx="24" cy="31" r="3.4" fill="#fff"/>'),
    "indstillinger": ("#a3abb3", "#737d87", '<path d="M21.2 8.5h5.6l.9 4.3 2.6 1.1 3.7-2.4 4 4-2.4 3.7 1.1 2.6 4.3.9v5.6l-4.3.9-1.1 2.6 2.4 3.7-4 4-3.7-2.4-2.6 1.1-.9 4.3h-5.6l-.9-4.3-2.6-1.1-3.7 2.4-4-4 2.4-3.7-1.1-2.6-4.3-.9v-5.6l4.3-.9 1.1-2.6-2.4-3.7 4-4 3.7 2.4 2.6-1.1z" fill="#fff"/><circle cx="24" cy="25.5" r="6" fill="#737d87"/>'),
    "apps": ("#e9a23b", "#c97a14", '<rect x="11" y="11" width="11.5" height="11.5" rx="3" fill="#fff"/><rect x="25.5" y="11" width="11.5" height="11.5" rx="3" fill="#fff"/><rect x="11" y="25.5" width="11.5" height="11.5" rx="3" fill="#fff"/><rect x="25.5" y="25.5" width="11.5" height="11.5" rx="5.75" fill="#fff" opacity=".65"/>'),
    "overblik": ("#3f8fb0", "#1f5f7c", '<path d="M8 24c4.5-7.5 10-11 16-11s11.500 3.500 16 11c-4.500 7.500-10 11-16 11S12.500 31.500 8 24z" fill="#fff"/><circle cx="24" cy="24" r="6.500" fill="#1f5f7c"/><circle cx="26" cy="22" r="2" fill="#fff"/>'),
}


def square(name):
    """One app-like icon: a rounded field with a filled shape on it."""
    top, bottom, shape = _GLYPHS[name]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">'
            f'<stop stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/></linearGradient></defs>'
            f'<rect width="48" height="48" rx="12.5" fill="url(#g)"/>{shape}</svg>')


ICON_NAMES = tuple(_GLYPHS)

# ---------- how the scene looks: part of app.css ----------
CSS = r"""
.kw-scene{position:fixed;inset:0;z-index:0;overflow:hidden;pointer-events:none;background:var(--sky1)}
.kw-coast{position:absolute;inset:0;container-type:size}
.kw-coast .sc{position:absolute;inset:0;width:100%;height:100%}
.sc .s1{stop-color:var(--sky1)}.sc .s2{stop-color:var(--sky2)}.sc .s3{stop-color:var(--sky3)}
.sc .v1{stop-color:var(--sea1)}.sc .v2{stop-color:var(--sea2)}
.sc .stars{fill:#fff;opacity:var(--stars)}
.sc .sun{fill:var(--sun);transform:translateY(var(--sun-y))}
.sc .glints{fill:var(--sun);opacity:.35}
.sc .d1{fill:var(--land1)}.sc .d2{fill:var(--land2)}.sc .d3{fill:var(--land3)}
.sc .g2,.sc .g3{fill:none;stroke-width:2;stroke-linecap:round}.sc .g2{stroke:var(--grass2)}.sc .g3{stroke:var(--grass3);stroke-width:2.6}
.sc .tw{fill:var(--tower)}.sc .rd{fill:var(--stripe)}.sc .ir{fill:var(--iron)}.sc .shade{fill:#000;opacity:.13}
.sc .lens{fill:var(--lamp)}.sc .bars{stroke:var(--iron);stroke-width:2.5;fill:none}
.lamp-warm{--lamp:var(--lamp-warm);--beam-now:var(--beam)}
.lamp-amber{--lamp:var(--lamp-amber);--beam-now:max(var(--beam),.55)}
.lamp-red{--lamp:var(--lamp-red);--beam-now:1}
.lamp-dim{--lamp:var(--lamp-dim);--beam-now:0}
/* one unit of the drawing, so the glow and the beam sit on the lamp at any size (the picture is "slice", bottom centre) */
.kw-coast>i{display:none}
@supports (width:1cqw){
 .kw-coast>i{--u:max(.0625cqw,.1cqh);display:block;position:absolute;left:calc(50cqw - 538 * var(--u));top:calc(100cqh - 554 * var(--u));width:0;height:0}
 .kw-coast>i::before,.kw-coast>i::after{content:"";position:absolute}
 .kw-coast>.glow::before{left:calc(-150 * var(--u));top:calc(-150 * var(--u));width:calc(300 * var(--u));height:calc(300 * var(--u));border-radius:50%;
  background:radial-gradient(closest-side,var(--lamp),transparent);opacity:calc(.12 + var(--beam-now) * .5)}
 .lamp-dim .kw-coast>.glow::before{opacity:.1}
 .kw-coast>.beam{opacity:var(--beam-now);animation:kw-beam 11s cubic-bezier(.45,0,.55,1) infinite;will-change:transform}
 .kw-coast>.beam::before{left:0;top:calc(-146 * var(--u));width:calc(1238 * var(--u));height:calc(300 * var(--u));
  clip-path:polygon(0 48.7%,100% 0,100% 100%);background:linear-gradient(90deg,var(--lamp),transparent 70%);opacity:.55}
 .kw-coast>.beam::after{right:0;top:calc(-136 * var(--u));width:calc(1162 * var(--u));height:calc(280 * var(--u));
  clip-path:polygon(100% 48.6%,0 0,0 100%);background:linear-gradient(270deg,var(--lamp),transparent 70%);opacity:.42}
}
@keyframes kw-beam{0%,100%{transform:scaleX(1)}22%{transform:scaleX(.12)}50%{transform:scaleX(-1)}78%{transform:scaleX(.12)}}
/* only the home screen lets the light turn: a window covers it, and a hidden tab needs nothing */
body:not([data-page="home"]) .kw-coast>.beam,.kw-hidden .kw-coast>.beam{animation-play-state:paused}
body:not([data-page="home"]) .kw-coast>.beam{will-change:auto}
/* upright screens: the lighthouse moves to the right, under the clock and clear of it */
@media (max-aspect-ratio:1/1){
 .kw-scene{--box:58lvh;background:var(--land3)}
 .kw-coast{inset:auto;top:0;height:var(--box);width:calc(1.6 * var(--box));left:calc(76vw - 1.337 * var(--box));transform:scaleX(-1)}
}
/* a tablet on its side: the screen and standby cards stand to the right, so the lighthouse stays on the left */
@media (max-aspect-ratio:1/1) and (min-width:700px){.kw-scene{--box:74lvh}.kw-coast{left:calc(21vw - .262 * var(--box));transform:none}}
"""
