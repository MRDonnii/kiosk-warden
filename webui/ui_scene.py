"""The folded sheets of light behind every page, and the square icons of the dock.

The scene is one fixed, still SVG: a few very large sheets, each with a crisp fold on one side and a
soft falloff on the other. Its colours come from ui_theme's variables, and one sheet (the second
one, seen beside every window) takes its tint from the class on .kw-scene, which is how the house
is doing. Nothing moves, so the browser paints it once."""

# Each sheet has one fold: an almost straight line across a 1600 x 1000 field, from a start to an
# end, bowed by "sag". "rest" closes the sheet around the corners it covers; "down" says whether the
# sheet lies below the fold. The folds cross each other: parallel lines would read as hills.
_SHEETS = {
    "far": ((1340, -40), (-200, 1240), 42, "L1660 1240L1660 -40"),
    "signal": ((-40, 462), (1640, 930), 34, "L1640 1500L-40 1500"),
    "right": ((360, 1238), (1660, 344), 30, "L1660 1238"),
    "left": ((-60, 756), (1100, 1203), -34, "L-60 1203"),
}


def _fold(name):
    """The fold's start, control point and end. Folds begin and end outside the field."""
    (x0, y0), (x1, y1), sag, _rest = _SHEETS[name]
    return (x0, y0), ((x0 + x1) / 2, (y0 + y1) / 2 + sag), (x1, y1)


def _on_fold(name, part):
    start, bow, end = _fold(name)
    return tuple(round((1 - part) ** 2 * a + 2 * part * (1 - part) * b + part ** 2 * c) for a, b, c in zip(start, bow, end))


def _rest_of_fold(name, part):
    """The fold from that part of it to its end, as a path piece."""
    _start, bow, end = _fold(name)
    ctrl = [round((1 - part) * b + part * c) for b, c in zip(bow, end)]
    return f"Q{ctrl[0]} {ctrl[1]} {end[0]} {end[1]}"


def _line(name):
    (x0, y0), (bx, by), (x1, y1) = _fold(name)
    return f"M{x0} {y0}Q{bx:.0f} {by:.0f} {x1} {y1}"


def _across(name, ident, depth, stops, above=False):
    """A gradient running square away from a fold, so its bands follow the edge: into the sheet, or
    (above) out over what lies behind it."""
    (x0, y0), (bx, by), (x1, y1) = _fold(name)
    along_x, along_y = x1 - x0, y1 - y0
    length = (along_x ** 2 + along_y ** 2) ** .5
    normal = (-along_y / length, along_x / length)
    if (normal[1] < 0) != above:
        normal = (-normal[0], -normal[1])
    mid_x, mid_y = (x0 + 2 * bx + x1) / 4, (y0 + 2 * by + y1) / 4
    return _gradient(ident, (round(mid_x), round(mid_y), round(mid_x + normal[0] * depth), round(mid_y + normal[1] * depth)), stops)


def _gradient(ident, ends, stops):
    x1, y1, x2, y2 = ends
    inner = "".join(f'<stop offset="{offset}" class="{cls}" stop-opacity="{opacity}"/>' for offset, cls, opacity in stops)
    return f'<linearGradient id="{ident}" gradientUnits="userSpaceOnUse" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">{inner}</linearGradient>'


def _draw():
    def shadow(name, reach):
        return _across(name, f"kwsh-{name}", reach, ((0, "cc", .42), (.3, "cc", .16), (1, "cc", 0)), above=True)

    def sheet(name):
        # the closed shape, filled twice: once for the shadow it casts, once for itself
        rest = _SHEETS[name][3]
        outer = _line(name) + rest + "z"
        (x0, y0), _bow, (x1, y1) = _fold(name)
        shade = f'<path class="shade" d="{_line(name)}L{x1} {y1 - 260}L{x0} {y0 - 260}z" fill="url(#kwsh-{name})"/>'
        return shade, f'<path d="{outer}" fill="url(#kw-{name})"/>'

    def rim(name, cls):
        return f'<path class="{cls}" d="{_line(name)}" vector-effect="non-scaling-stroke"/>'

    crease, foot = _on_fold("signal", .42), (95, 1500)
    far_crease, far_foot = _on_fold("far", .15), (1470, 1040)
    defs = (
        _gradient("kwsky", (0, 0, 0, 1000), ((0, "s1", 1), (.5, "s2", 1), (1, "s3", 1)))
        + _across("far", "kw-far", 640, ((0, "cb", .92), (.34, "cb", .5), (1, "cb", .14)))
        + _across("signal", "kw-signal", 470, ((0, "cf", .92), (.16, "cf", .62), (.55, "cf", .26), (1, "cf", .08)))
        + _across("signal", "kw-halo", 190, ((0, "cl", .5), (.3, "cl", .18), (1, "cl", 0)), above=True)
        + _across("right", "kw-right", 420, ((0, "cn", .97), (.45, "cm", .92), (1, "cd", .96)))
        + _across("left", "kw-left", 250, ((0, "cm", .97), (1, "cd", .98)))
        + "".join(shadow(name, reach) for name, reach in (("far", 110), ("signal", 90), ("right", 120), ("left", 100)))
        # past a crease the sheet turns away from the light: sharp at the crease, fading off
        + _gradient("kwcrease", (crease[0], crease[1], crease[0] + 360, crease[1] + 108), ((0, "cc", .34), (1, "cc", 0)))
        + _gradient("kwcrease2", (far_crease[0] + 60, far_crease[1] + 200, far_crease[0] + 400, far_crease[1] + 110), ((0, "cc", .26), (1, "cc", 0)))
    )
    far_shadow, far = sheet("far")
    signal_shadow, signal = sheet("signal")
    right_shadow, right = sheet("right")
    left_shadow, left = sheet("left")
    halo_top = _line("signal") + "L1640 640L-40 170z"
    return (
        '<svg class="sc" viewBox="0 0 1600 1000" preserveAspectRatio="none" focusable="false">'
        f"<defs>{defs}</defs>"
        '<rect width="1600" height="1000" fill="url(#kwsky)"/>'
        + far_shadow + far
        + f'<path class="shade" fill="url(#kwcrease2)" d="M{far_crease[0]} {far_crease[1]}L1640 -40V1040H{far_foot[0]}z"/>'
        + f'<path class="rim thin" d="M{far_crease[0]} {far_crease[1]}L{far_foot[0]} {far_foot[1]}" vector-effect="non-scaling-stroke"/>'
        + rim("far", "rim")
        + right_shadow + right + rim("right", "rim")
        # the sheet that tells how the house is: its fold runs unbroken from side to side
        + '<g class="house">' + signal_shadow
        + f'<path class="halo" d="{halo_top}" fill="url(#kw-halo)"/>'
        + f'<g class="signal">{signal}'
        + f'<path class="shade" fill="url(#kwcrease)" d="M{crease[0]} {crease[1]}{_rest_of_fold("signal", .41)}V1500H{foot[0]}z"/></g>'
        + f'<path class="rim thin" d="M{crease[0]} {crease[1]}L{foot[0]} {foot[1]}" vector-effect="non-scaling-stroke"/>'
        + rim("signal", "lamp-line") + "</g>"
        # one sheet in front
        + left_shadow + left + rim("left", "rim")
        + "</svg>"
    )


# The signal sheet starts dim: until the page knows how the house is, the picture does not say "fine".
SCENE = '<div class="kw-scene lamp-dim" id="kwScene" aria-hidden="true">' + _draw() + "</div>"

# ---------- the dock's square icons, served as /static/icon-<name>.svg ----------
_GLYPHS = {
    "butik": ("#ef6a4c", "#d94a35", '<path d="M14 19h20l2 19a3 3 0 0 1-3 3H15a3 3 0 0 1-3-3z" fill="#fff"/><path d="M18 22v-5a6 6 0 0 1 12 0v5" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round"/><path d="M18 24a6 6 0 0 0 12 0" fill="none" stroke="#d94a35" stroke-width="2.6" stroke-linecap="round"/>'),
    "filer": ("#4aa8e0", "#2380c2", '<path d="M9 15a3 3 0 0 1 3-3h8l4 4h12a3 3 0 0 1 3 3v3H9z" fill="#cfe9fa"/><path d="M9 20h30v14a3 3 0 0 1-3 3H12a3 3 0 0 1-3-3z" fill="#fff"/>'),
    "drev": ("#7d93a3", "#526878", '<rect x="10" y="10" width="28" height="28" rx="5" fill="#fff"/><circle cx="24" cy="22" r="8" fill="none" stroke="#526878" stroke-width="2.6"/><circle cx="24" cy="22" r="2.2" fill="#526878"/><circle cx="33" cy="33.5" r="1.8" fill="#38b27a"/>'),
    "maskiner": ("#8f74dd", "#6748bd", '<rect x="9" y="11" width="22" height="16" rx="3" fill="#cfc3f3"/><rect x="16" y="18" width="23" height="17" rx="3" fill="#fff"/><path d="M21 23l4 3.5-4 3.5M28 30h6" fill="none" stroke="#6748bd" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'),
    "servere": ("#5b7fd6", "#3a58a8", '<rect x="10" y="9" width="28" height="9" rx="3" fill="#fff"/><rect x="10" y="20" width="28" height="9" rx="3" fill="#fff"/><rect x="10" y="31" width="28" height="9" rx="3" fill="#cbd8f5"/><g fill="#3a58a8"><circle cx="16" cy="13.5" r="1.9"/><circle cx="16" cy="24.5" r="1.9"/><circle cx="16" cy="35.5" r="1.9"/></g><path d="M24 13.5h9M24 24.5h9M24 35.5h9" stroke="#3a58a8" stroke-width="2.2" stroke-linecap="round"/>'),
    "skaerm": ("#2fb39c", "#138572", '<rect x="8" y="11" width="32" height="21" rx="3" fill="#fff"/><rect x="11" y="14" width="26" height="15" rx="1.5" fill="#138572"/><path d="M13 27l6-6 4 4 5-7 7 9z" fill="#8fe0cf"/><path d="M18 38h12M24 32v6" stroke="#fff" stroke-width="3" stroke-linecap="round"/>'),
    # the lit sheet in front, its identical twin waiting behind it; one fold runs through each
    "reserve": ("#1d5c58", "#0b2e30", '<path d="M21 13.5L41 7.5v20L21 33.5z" fill="#5fb5a2"/><path d="M41 7.5v20L30 30.8z" fill="#3f9484"/>'
                '<path d="M21 17.5L30 14.8v16L21 33.5z" fill="#0b2e30" opacity=".28"/>'
                '<path d="M7 21L28 14.7v21L7 42z" fill="#ffe9bd"/><path d="M28 14.7v21L16.5 39.15z" fill="#f3c777"/>'),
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
.kw-scene .sc{display:block;width:100%;height:100%;height:100lvh}
.sc .s1{stop-color:var(--sky1)}.sc .s2{stop-color:var(--sky2)}.sc .s3{stop-color:var(--sky3)}
.sc .cb{stop-color:var(--back)}.sc .cm{stop-color:var(--mid)}.sc .cn{stop-color:var(--near)}.sc .cd{stop-color:var(--deep)}
.sc .cf{stop-color:var(--face)}.sc .cl{stop-color:var(--lamp)}.sc .cc{stop-color:var(--cast)}.sc .cs{stop-color:var(--shine)}
.sc .halo{opacity:var(--halo)}
.sc .shade{opacity:var(--depth)}
.sc .signal{opacity:var(--sig)}
.sc .rim,.sc .lamp-line{fill:none;stroke:var(--shine);stroke-width:1.25;stroke-opacity:.62}
.sc .rim.thin{stroke-opacity:.26}
.sc .lamp-line{stroke:var(--lamp);stroke-width:var(--line-width);stroke-opacity:1}
/* how the house is doing: the colour of one sheet and its fold */
.lamp-warm{--lamp:var(--lamp-warm);--face:var(--lit);--sig:.8;--halo:.35;--line-width:2}
.lamp-amber{--lamp:var(--lamp-amber);--face:var(--lamp-amber);--sig:1;--halo:.85;--line-width:4}
.lamp-red{--lamp:var(--lamp-red);--face:var(--lamp-red);--sig:1;--halo:1;--line-width:5}
.lamp-dim{--lamp:var(--lamp-dim);--face:var(--lamp-dim);--sig:.4;--halo:0;--line-width:1.5}
/* on pale paper the calm fold needs a deeper honey than the small marks do */
.kw-scene.lamp-warm{--lamp:var(--calm)}
/* upright screens: the picture keeps its own proportions and shows its middle, so the folds stay calm slopes.
   The status sheet moves up into the open air between the clock and the apps. */
@media (max-aspect-ratio:1/1){
 .kw-scene .sc{width:max(112lvh,calc(100vw + 26lvh));margin-left:-26lvh}
 .sc .house{transform:translateY(-215px)}
}
"""
