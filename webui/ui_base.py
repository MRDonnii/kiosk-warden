"""Shared building blocks: icons, component CSS and the JavaScript toolbox `KW`.

How to use them is described next to each block; every page builds on these and adds only what is its own.
"""
import html

# Tabler icons (MIT), 24x24 stroke paths.
ICONS = {
    "eye": '<path d="M10 12a2 2 0 1 0 4 0a2 2 0 0 0-4 0"/><path d="M21 12c-2.4 4-5.4 6-9 6s-6.6-2-9-6c2.4-4 5.4-6 9-6s6.6 2 9 6"/>',
    "chevron-right": '<path d="M9 6l6 6l-6 6"/>',
    "volume": '<path d="M15 8a5 5 0 0 1 0 8"/><path d="M17.7 5a9 9 0 0 1 0 14"/><path d="M6 15h-2a1 1 0 0 1 -1 -1v-4a1 1 0 0 1 1 -1h2l3.5 -4.5a.8 .8 0 0 1 1.5 .5v14a.8 .8 0 0 1 -1.5 .5l-3.5 -4.5"/>',
    'activity': '<path d="M3 12h4l3 8l4 -16l3 8h4"/>',
    'alert-triangle': '<path d="M12 9v4"/><path d="M10.363 3.591l-8.106 13.534a1.914 1.914 0 0 0 1.636 2.871h16.214a1.914 1.914 0 0 0 1.636 -2.87l-8.106 -13.536a1.914 1.914 0 0 0 -3.274 0"/><path d="M12 16h.01"/>',
    'apps': '<path d="M4 5a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v4a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1l0 -4"/><path d="M4 15a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v4a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1l0 -4"/><path d="M14 15a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v4a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1l0 -4"/><path d="M14 7l6 0"/><path d="M17 4l0 6"/>',
    'archive': '<path d="M3 6a2 2 0 0 1 2 -2h14a2 2 0 0 1 2 2a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2"/><path d="M5 8v10a2 2 0 0 0 2 2h10a2 2 0 0 0 2 -2v-10"/><path d="M10 12l4 0"/>',
    'arrow-back-up': '<path d="M9 14l-4 -4l4 -4"/><path d="M5 10h11a4 4 0 1 1 0 8h-1"/>',
    'bell': '<path d="M10 5a2 2 0 1 1 4 0a7 7 0 0 1 4 6v3a4 4 0 0 0 2 3h-16a4 4 0 0 0 2 -3v-3a7 7 0 0 1 4 -6"/><path d="M9 17v1a3 3 0 0 0 6 0v-1"/>',
    'bolt': '<path d="M13 3l0 7l6 0l-8 11l0 -7l-6 0l8 -11"/>',
    'box': '<path d="M12 3l8 4.5l0 9l-8 4.5l-8 -4.5l0 -9l8 -4.5"/><path d="M12 12l8 -4.5"/><path d="M12 12l0 9"/><path d="M12 12l-8 -4.5"/>',
    'check': '<path d="M5 12l5 5l10 -10"/>',
    'chevron-down': '<path d="M6 9l6 6l6 -6"/>',
    'chevron-left': '<path d="M15 6l-6 6l6 6"/>',
    'circle-check': '<path d="M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0"/><path d="M9 12l2 2l4 -4"/>',
    'clock': '<path d="M3 12a9 9 0 1 0 18 0a9 9 0 0 0 -18 0"/><path d="M12 7v5l3 3"/>',
    'copy': '<path d="M7 9.667a2.667 2.667 0 0 1 2.667 -2.667h8.666a2.667 2.667 0 0 1 2.667 2.667v8.666a2.667 2.667 0 0 1 -2.667 2.667h-8.666a2.667 2.667 0 0 1 -2.667 -2.667l0 -8.666"/><path d="M4.012 16.737a2.005 2.005 0 0 1 -1.012 -1.737v-10c0 -1.1 .9 -2 2 -2h10c.75 0 1.158 .385 1.5 1"/>',
    'cpu': '<path d="M5 6a1 1 0 0 1 1 -1h12a1 1 0 0 1 1 1v12a1 1 0 0 1 -1 1h-12a1 1 0 0 1 -1 -1l0 -12"/><path d="M9 9h6v6h-6l0 -6"/><path d="M3 10h2"/><path d="M3 14h2"/><path d="M10 3v2"/><path d="M14 3v2"/><path d="M21 10h-2"/><path d="M21 14h-2"/><path d="M14 21v-2"/><path d="M10 21v-2"/>',
    'database': '<path d="M4 6a8 3 0 1 0 16 0a8 3 0 1 0 -16 0"/><path d="M4 6v6a8 3 0 0 0 16 0v-6"/><path d="M4 12v6a8 3 0 0 0 16 0v-6"/>',
    'device-desktop': '<path d="M3 5a1 1 0 0 1 1 -1h16a1 1 0 0 1 1 1v10a1 1 0 0 1 -1 1h-16a1 1 0 0 1 -1 -1v-10"/><path d="M7 20h10"/><path d="M9 16v4"/><path d="M15 16v4"/>',
    'device-floppy': '<path d="M6 4h10l4 4v10a2 2 0 0 1 -2 2h-12a2 2 0 0 1 -2 -2v-12a2 2 0 0 1 2 -2"/><path d="M10 14a2 2 0 1 0 4 0a2 2 0 1 0 -4 0"/><path d="M14 4l0 4l-6 0l0 -4"/>',
    'device-tv': '<path d="M3 9a2 2 0 0 1 2 -2h14a2 2 0 0 1 2 2v9a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2l0 -9"/><path d="M16 3l-4 4l-4 -4"/>',
    'dots': '<path d="M4 12a1 1 0 1 0 2 0a1 1 0 1 0 -2 0"/><path d="M11 12a1 1 0 1 0 2 0a1 1 0 1 0 -2 0"/><path d="M18 12a1 1 0 1 0 2 0a1 1 0 1 0 -2 0"/>',
    'download': '<path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2 -2v-2"/><path d="M7 11l5 5l5 -5"/><path d="M12 4l0 12"/>',
    'external-link': '<path d="M12 6h-6a2 2 0 0 0 -2 2v10a2 2 0 0 0 2 2h10a2 2 0 0 0 2 -2v-6"/><path d="M11 13l9 -9"/><path d="M15 4h5v5"/>',
    'file-text': '<path d="M14 3v4a1 1 0 0 0 1 1h4"/><path d="M17 21h-10a2 2 0 0 1 -2 -2v-14a2 2 0 0 1 2 -2h7l5 5v11a2 2 0 0 1 -2 2"/><path d="M9 9l1 0"/><path d="M9 13l6 0"/><path d="M9 17l6 0"/>',
    'first-aid-kit': '<path d="M8 8v-2a2 2 0 0 1 2 -2h4a2 2 0 0 1 2 2v2"/><path d="M4 10a2 2 0 0 1 2 -2h12a2 2 0 0 1 2 2v8a2 2 0 0 1 -2 2h-12a2 2 0 0 1 -2 -2l0 -8"/><path d="M10 14h4"/><path d="M12 12v4"/>',
    'flask': '<path d="M9 3l6 0"/><path d="M10 9l4 0"/><path d="M10 3v6l-4 11a.7 .7 0 0 0 .5 1h11a.7 .7 0 0 0 .5 -1l-4 -11v-6"/>',
    'gauge': '<path d="M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0"/><path d="M11 12a1 1 0 1 0 2 0a1 1 0 1 0 -2 0"/><path d="M13.41 10.59l2.59 -2.59"/><path d="M7 12a5 5 0 0 1 5 -5"/>',
    'history': '<path d="M12 8l0 4l2 2"/><path d="M3.05 11a9 9 0 1 1 .5 4m-.5 5v-5h5"/>',
    'info-circle': '<path d="M3 12a9 9 0 1 0 18 0a9 9 0 0 0 -18 0"/><path d="M12 9h.01"/><path d="M11 12h1v4h1"/>',
    'key': '<path d="M16.555 3.843l3.602 3.602a2.877 2.877 0 0 1 0 4.069l-2.643 2.643a2.877 2.877 0 0 1 -4.069 0l-.301 -.301l-6.558 6.558a2 2 0 0 1 -1.239 .578l-.175 .008h-1.172a1 1 0 0 1 -.993 -.883l-.007 -.117v-1.172a2 2 0 0 1 .467 -1.284l.119 -.13l.414 -.414h2v-2h2v-2l2.144 -2.144l-.301 -.301a2.877 2.877 0 0 1 0 -4.069l2.643 -2.643a2.877 2.877 0 0 1 4.069 0"/><path d="M15 9h.01"/>',
    'layout-dashboard': '<path d="M5 4h4a1 1 0 0 1 1 1v6a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1v-6a1 1 0 0 1 1 -1"/><path d="M5 16h4a1 1 0 0 1 1 1v2a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1v-2a1 1 0 0 1 1 -1"/><path d="M15 12h4a1 1 0 0 1 1 1v6a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1v-6a1 1 0 0 1 1 -1"/><path d="M15 4h4a1 1 0 0 1 1 1v2a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1v-2a1 1 0 0 1 1 -1"/>',
    'layout-navbar': '<path d="M4 6a2 2 0 0 1 2 -2h12a2 2 0 0 1 2 2v12a2 2 0 0 1 -2 2h-12a2 2 0 0 1 -2 -2l0 -12"/><path d="M4 9l16 0"/>',
    'layout-sidebar': '<path d="M4 6a2 2 0 0 1 2 -2h12a2 2 0 0 1 2 2v12a2 2 0 0 1 -2 2h-12a2 2 0 0 1 -2 -2l0 -12"/><path d="M9 4l0 16"/>',
    'lock': '<path d="M5 13a2 2 0 0 1 2 -2h10a2 2 0 0 1 2 2v6a2 2 0 0 1 -2 2h-10a2 2 0 0 1 -2 -2v-6"/><path d="M11 16a1 1 0 1 0 2 0a1 1 0 0 0 -2 0"/><path d="M8 11v-4a4 4 0 1 1 8 0v4"/>',
    'logout': '<path d="M14 8v-2a2 2 0 0 0 -2 -2h-7a2 2 0 0 0 -2 2v12a2 2 0 0 0 2 2h7a2 2 0 0 0 2 -2v-2"/><path d="M9 12h12l-3 -3"/><path d="M18 15l3 -3"/>',
    'maximize': '<path d="M4 8v-2a2 2 0 0 1 2 -2h2"/><path d="M4 16v2a2 2 0 0 0 2 2h2"/><path d="M16 4h2a2 2 0 0 1 2 2v2"/><path d="M16 20h2a2 2 0 0 0 2 -2v-2"/>',
    'moon': '<path d="M12 3c.132 0 .263 0 .393 0a7.5 7.5 0 0 0 7.92 12.446a9 9 0 1 1 -8.313 -12.454l0 .008"/>',
    'package': '<path d="M12 3l8 4.5l0 9l-8 4.5l-8 -4.5l0 -9l8 -4.5"/><path d="M12 12l8 -4.5"/><path d="M12 12l0 9"/><path d="M12 12l-8 -4.5"/><path d="M16 5.25l-8 4.5"/>',
    'palette': '<path d="M12 21a9 9 0 0 1 0 -18c4.97 0 9 3.582 9 8c0 1.06 -.474 2.078 -1.318 2.828c-.844 .75 -1.989 1.172 -3.182 1.172h-2.5a2 2 0 0 0 -1 3.75a1.3 1.3 0 0 1 -1 2.25"/><path d="M7.5 10.5a1 1 0 1 0 2 0a1 1 0 1 0 -2 0"/><path d="M11.5 7.5a1 1 0 1 0 2 0a1 1 0 1 0 -2 0"/><path d="M15.5 10.5a1 1 0 1 0 2 0a1 1 0 1 0 -2 0"/>',
    'pencil': '<path d="M4 20h4l10.5 -10.5a2.828 2.828 0 1 0 -4 -4l-10.5 10.5v4"/><path d="M13.5 6.5l4 4"/>',
    'player-play': '<path d="M7 4v16l13 -8l-13 -8"/>',
    'player-stop': '<path d="M5 7a2 2 0 0 1 2 -2h10a2 2 0 0 1 2 2v10a2 2 0 0 1 -2 2h-10a2 2 0 0 1 -2 -2l0 -10"/>',
    'plug': '<path d="M9.785 6l8.215 8.215l-2.054 2.054a5.81 5.81 0 1 1 -8.215 -8.215l2.054 -2.054"/><path d="M4 20l3.5 -3.5"/><path d="M15 4l-3.5 3.5"/><path d="M20 9l-3.5 3.5"/>',
    'plus': '<path d="M12 5l0 14"/><path d="M5 12l14 0"/>',
    'pointer': '<path d="M7.904 17.563a1.2 1.2 0 0 0 2.228 .308l2.09 -3.093l4.907 4.907a1.067 1.067 0 0 0 1.509 0l1.047 -1.047a1.067 1.067 0 0 0 0 -1.509l-4.907 -4.907l3.113 -2.09a1.2 1.2 0 0 0 -.309 -2.228l-13.582 -3.904l3.904 13.563"/>',
    'power': '<path d="M7 6a7.75 7.75 0 1 0 10 0"/><path d="M12 4l0 8"/>',
    'refresh': '<path d="M20 11a8.1 8.1 0 0 0 -15.5 -2m-.5 -4v4h4"/><path d="M4 13a8.1 8.1 0 0 0 15.5 2m.5 4v-4h-4"/>',
    'rotate-clockwise': '<path d="M4.05 11a8 8 0 1 1 .5 4m-.5 5v-5h5"/>',
    'search': '<path d="M3 10a7 7 0 1 0 14 0a7 7 0 1 0 -14 0"/><path d="M21 21l-6 -6"/>',
    'server': '<path d="M3 7a3 3 0 0 1 3 -3h12a3 3 0 0 1 3 3v2a3 3 0 0 1 -3 3h-12a3 3 0 0 1 -3 -3l0 -2"/><path d="M3 15a3 3 0 0 1 3 -3h12a3 3 0 0 1 3 3v2a3 3 0 0 1 -3 3h-12a3 3 0 0 1 -3 -3l0 -2"/><path d="M7 8l0 .01"/><path d="M7 16l0 .01"/>',
    'settings': '<path d="M10.325 4.317c.426 -1.756 2.924 -1.756 3.35 0a1.724 1.724 0 0 0 2.573 1.066c1.543 -.94 3.31 .826 2.37 2.37a1.724 1.724 0 0 0 1.065 2.572c1.756 .426 1.756 2.924 0 3.35a1.724 1.724 0 0 0 -1.066 2.573c.94 1.543 -.826 3.31 -2.37 2.37a1.724 1.724 0 0 0 -2.572 1.065c-.426 1.756 -2.924 1.756 -3.35 0a1.724 1.724 0 0 0 -2.573 -1.066c-1.543 .94 -3.31 -.826 -2.37 -2.37a1.724 1.724 0 0 0 -1.065 -2.572c-1.756 -.426 -1.756 -2.924 0 -3.35a1.724 1.724 0 0 0 1.066 -2.573c-.94 -1.543 .826 -3.31 2.37 -2.37c1 .608 2.296 .07 2.572 -1.065"/><path d="M9 12a3 3 0 1 0 6 0a3 3 0 0 0 -6 0"/>',
    'shield-check': '<path d="M11.46 20.846a12 12 0 0 1 -7.96 -14.846a12 12 0 0 0 8.5 -3a12 12 0 0 0 8.5 3a12 12 0 0 1 -.09 7.06"/><path d="M15 19l2 2l4 -4"/>',
    'sun': '<path d="M8 12a4 4 0 1 0 8 0a4 4 0 1 0 -8 0"/><path d="M3 12h1m8 -9v1m8 8h1m-9 8v1m-6.4 -15.4l.7 .7m12.1 -.7l-.7 .7m0 11.4l.7 .7m-12.1 -.7l-.7 .7"/>',
    'sun-moon': '<path d="M9.173 14.83a4 4 0 1 1 5.657 -5.657"/><path d="M11.294 12.707l.174 .247a7.5 7.5 0 0 0 8.845 2.492a9 9 0 0 1 -14.671 2.914"/><path d="M3 12h1"/><path d="M12 3v1"/><path d="M5.6 5.6l.7 .7"/><path d="M3 21l18 -18"/>',
    'temperature': '<path d="M10 13.5a4 4 0 1 0 4 0v-8.5a2 2 0 0 0 -4 0v8.5"/><path d="M10 9l4 0"/>',
    'tool': '<path d="M7 10h3v-3l-3.5 -3.5a6 6 0 0 1 8 8l6 6a2 2 0 0 1 -3 3l-6 -6a6 6 0 0 1 -8 -8l3.5 3.5"/>',
    'trash': '<path d="M4 7l16 0"/><path d="M10 11l0 6"/><path d="M14 11l0 6"/><path d="M5 7l1 12a2 2 0 0 0 2 2h8a2 2 0 0 0 2 -2l1 -12"/><path d="M9 7v-3a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v3"/>',
    'usb': '<path d="M10 19a2 2 0 1 0 4 0a2 2 0 1 0 -4 0"/><path d="M12 17v-11.5"/><path d="M7 10v3l5 3"/><path d="M12 14.5l5 -2v-2.5"/><path d="M16 10h2v-2h-2l0 2"/><path d="M6 9a1 1 0 1 0 2 0a1 1 0 1 0 -2 0"/><path d="M10 5.5h4l-2 -2.5l-2 2.5"/>',
    'user': '<path d="M8 7a4 4 0 1 0 8 0a4 4 0 0 0 -8 0"/><path d="M6 21v-2a4 4 0 0 1 4 -4h4a4 4 0 0 1 4 4v2"/>',
    'wifi': '<path d="M12 18l.01 0"/><path d="M9.172 15.172a4 4 0 0 1 5.656 0"/><path d="M6.343 12.343a8 8 0 0 1 11.314 0"/><path d="M3.515 9.515c4.686 -4.687 12.284 -4.687 17 0"/>',
    'world': '<path d="M3 12a9 9 0 1 0 18 0a9 9 0 0 0 -18 0"/><path d="M3.6 9h16.8"/><path d="M3.6 15h16.8"/><path d="M11.5 3a17 17 0 0 0 0 18"/><path d="M12.5 3a17 17 0 0 1 0 18"/>',
    'x': '<path d="M18 6l-12 12"/><path d="M6 6l12 12"/>',
    'zoom-scan': '<path d="M8 11a3 3 0 1 0 6 0a3 3 0 0 0 -6 0"/><path d="M16 16l-2.5 -2.5"/><path d="M3 7v-2a2 2 0 0 1 2 -2h2"/><path d="M3 17v2a2 2 0 0 0 2 2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M17 21h2a2 2 0 0 0 2 -2v-2"/>',
}


def esc(value):
    return html.escape(str(value), quote=True)


def icon(name, cls=""):
    """Inline icon as SVG (styled by svg.i)."""
    extra = f" {cls}" if cls else ""
    return f'<svg class="i{extra}" viewBox="0 0 24 24" aria-hidden="true">{ICONS.get(name, "")}</svg>'


def state_shape(kind):
    """ok circle, warn triangle, bad square, unk dashed ring, off ring, act accent dot."""
    return f'<span class="st {kind}" aria-hidden="true"></span>'


def verdict(kind, title, text="", actions=""):
    """The sentence every page opens with. kind "" leaves the shape out."""
    mark = f'<span class="mark">{state_shape(kind)}</span>' if kind else ""
    body = f"<p>{esc(text)}</p>" if text else ""
    side = f'<div class="actions">{actions}</div>' if actions else ""
    return f'<header class="verdict"><div><h1>{mark}<span>{esc(title)}</span></h1>{body}</div>{side}</header>'


def message_html(message=None, error=None):
    out = ""
    if error:
        out += f'<div class="msg error" role="alert">{icon("alert-triangle")}<div>{esc(error)}</div></div>'
    if message:
        out += f'<div class="msg ok" role="status">{icon("circle-check")}<div>{esc(message)}</div></div>'
    return out


def subnav(items, current):
    """Links between the sub-pages that share one menu entry: items = [(path, label)]."""
    links = "".join(f'<a href="{path}"{" aria-current=\"page\"" if path == current else ""}>{esc(label)}</a>' for path, label in items)
    return f'<nav class="subnav" aria-label="Undersider">{links}</nav>'


CSS = r"""
@font-face{font-family:"Schibsted Grotesk";font-style:normal;font-weight:400 900;font-display:swap;src:url(/static/schibsted.woff2) format("woff2")}
:root{color-scheme:var(--scheme);--r:12px;--r-card:18px;--mono:ui-monospace,"SFMono-Regular",Menlo,Consolas,monospace}
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;font:15px/1.45 "Schibsted Grotesk",system-ui,sans-serif;background:var(--bg);color:var(--ink)}
h1,h2,h3,p,ul,ol{margin:0;padding:0}
button,input,select,textarea{font:inherit;color:inherit}
button{cursor:pointer}
a{color:var(--accent)}
[hidden]{display:none!important}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
svg.i{width:20px;height:20px;flex:none;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
h1{font-size:30px;line-height:1.12;letter-spacing:-.03em;font-weight:700;text-wrap:balance}
h2{font-size:18px;font-weight:700;letter-spacing:-.015em}
h3{font-size:15px;font-weight:700}
.muted{color:var(--ink2)}
.small{font-size:13.5px}
.mono{font-family:var(--mono)}
.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.t-ok{color:var(--ok)}.t-warn{color:var(--warn)}.t-bad{color:var(--bad)}

/* state: shape and colour, never colour alone */
.st{display:inline-block;width:11px;height:11px;flex:none}
.st.ok{background:var(--ok);border-radius:50%}
.st.warn{background:var(--warn);clip-path:polygon(50% 0,100% 100%,0 100%)}
.st.bad{background:var(--bad);border-radius:2px}
.st.off{border:2px solid var(--line2);border-radius:50%}
.st.unk{border:2px dashed var(--warn);border-radius:50%}
.st.act{background:var(--accent);border-radius:50%}
.state{display:inline-flex;align-items:center;gap:8px}

/* the verdict sentence */
.verdict{display:flex;align-items:center;justify-content:space-between;gap:16px 24px;flex-wrap:wrap;margin-bottom:22px}
.verdict>div:first-child{flex:1 1 380px;min-width:0}
.verdict h1{overflow-wrap:anywhere}
.verdict h1 .mark{display:inline-block;margin-right:12px;vertical-align:.04em}
.verdict h1 .mark .st{width:18px;height:18px}
.verdict h1 .mark .st.unk{border-width:3px}
.verdict p{margin-top:6px;font-size:15.5px;color:var(--ink2);max-width:66ch}
.actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.actions form{margin:0}
.locked{display:flex;gap:9px;align-items:center;max-width:36ch;border:1px dashed var(--line2);border-radius:var(--r);padding:8px 12px;font-size:13px;color:var(--ink2);line-height:1.35}

/* buttons */
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:40px;padding:0 16px;border:1px solid var(--line);border-radius:var(--r);background:var(--panel);color:var(--ink);font-weight:650;font-size:14.5px;text-decoration:none;white-space:nowrap;max-width:100%}
.btn:hover{border-color:var(--ink2)}
.btn.primary{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}
.btn.primary:hover{border-color:var(--ink)}
.btn.danger{color:var(--bad)}
.btn.danger.primary{background:var(--bad);border-color:var(--bad);color:var(--on-accent)}
.btn.quiet{border-color:transparent;background:transparent}
.btn.quiet:hover{background:var(--sunk);border-color:transparent}
.btn.big{min-height:52px;padding:0 26px;font-size:16.5px;border-radius:14px}
.btn:disabled,.btn[aria-disabled="true"]{cursor:not-allowed;color:var(--ink2);background:var(--sunk);border-color:var(--line)}
.iconbtn{flex:none;width:44px;height:44px;display:grid;place-items:center;border:0;border-radius:var(--r);background:transparent;color:inherit;padding:0;text-decoration:none}
.iconbtn:hover{background:var(--sunk);color:var(--ink)}

/* sections and lists: a heading, then cards */
.sec{margin-bottom:28px;min-width:0}
.sec-h{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:40px;margin-bottom:8px;flex-wrap:wrap}
.sec-h .note{font-size:13px;color:var(--ink2);margin-right:auto}
.two{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:0 24px;align-items:start}
.rows{list-style:none;margin:0;padding:2px 16px;background:var(--panel);border-radius:var(--r-card)}
.rows .rows{padding:0;background:transparent}
.rows:empty{padding:0}
.rows>li:last-child{border-bottom:0}
.r{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:14px;min-height:54px;padding:8px 0;border-top:1px solid var(--line)}
.r:first-child{border-top:0}
.r-log{grid-template-columns:auto 11px minmax(0,1fr)}
.r-log time{font-size:13.5px;color:var(--ink2);min-width:42px}
.r-kv{grid-template-columns:130px minmax(0,1fr) auto}
.r-set{grid-template-columns:200px minmax(0,1fr) auto}
.who{display:flex;align-items:center;gap:12px;min-width:0}
.who>div{min-width:0}
.who b{display:block;font-weight:650;overflow-wrap:anywhere}
.who small{display:block;color:var(--ink2);font-size:13px;overflow-wrap:anywhere}
.mg{width:40px;height:40px;border-radius:11px;border:1px solid var(--line);display:grid;place-items:center;font-weight:700;font-size:14px;flex:none;background:var(--sunk)}
.card{background:var(--panel);border-radius:var(--r-card);padding:18px 20px;min-width:0}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}
.meter{height:10px;background:var(--sunk);border-radius:5px;overflow:hidden}
.meter i{display:block;height:100%;background:var(--ink2);border-radius:5px}
.meter i.warn{background:var(--warn)}.meter i.bad{background:var(--bad)}
.spark{display:block;width:100%;height:34px;fill:none;stroke:var(--accent);stroke-width:2}
.spark polyline{vector-effect:non-scaling-stroke}
.gauges{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:28px}
.g{padding:16px 20px 14px;min-width:0;background:var(--panel);border-radius:var(--r-card)}
.g .n{font-size:27px;font-weight:700;letter-spacing:-.03em;line-height:1.2}
.g .n em{font-style:normal;font-size:15px;color:var(--ink2);font-weight:500;margin-left:3px}

/* tabs (role=tab inside [data-tabs], or filter buttons with aria-pressed) and sub-page links */
.tabs,.subnav{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:18px}
.tabs button,.subnav a{display:inline-flex;align-items:center;gap:7px;min-height:38px;padding:0 14px;border:0;border-radius:var(--r);background:transparent;font-weight:650;color:var(--ink2);text-decoration:none}
.tabs button:hover,.subnav a:hover{background:var(--sunk);color:var(--ink)}
.tabs button[aria-selected="true"],.tabs button[aria-pressed="true"],.subnav a[aria-current="page"]{background:var(--ink);color:var(--bg)}

/* banners, messages, empty states */
.banner{display:flex;gap:12px;align-items:center;border:1px solid var(--c);background:var(--s);padding:14px 18px;border-radius:16px;margin-bottom:20px;flex-wrap:wrap}
.banner>div{flex:1 1 220px;min-width:0}
.banner.warn{--c:var(--warn);--s:var(--warn-soft)}.banner.bad{--c:var(--bad);--s:var(--bad-soft)}.banner.ok{--c:var(--ok);--s:var(--ok-soft)}.banner.info{--c:var(--line2);--s:var(--panel)}
.msg{display:flex;gap:10px;align-items:flex-start;border:1px solid var(--c);background:var(--s);padding:12px 16px;border-radius:14px;margin-bottom:18px}
.msg.ok{--c:var(--ok);--s:var(--ok-soft)}.msg.error{--c:var(--bad);--s:var(--bad-soft)}
.empty{background:var(--panel);border-radius:var(--r-card);padding:24px;max-width:680px}
.empty p{color:var(--ink2);margin:6px 0 16px;max-width:60ch}
.cmd{display:flex;gap:10px;align-items:center;justify-content:space-between;background:var(--sunk);border-radius:var(--r);padding:8px 8px 8px 14px;margin-bottom:12px}
.cmd code{font:13px var(--mono);overflow-wrap:anywhere;min-width:0}

/* forms */
.field{min-height:42px;width:100%;max-width:340px;border:1px solid var(--line);border-radius:var(--r);background:var(--panel);padding:0 12px}
.field:hover{border-color:var(--line2)}
textarea.field{padding:10px 12px;min-height:88px}
select.field{appearance:none;-webkit-appearance:none;padding-right:34px;background:linear-gradient(45deg,transparent 50%,var(--ink2) 50%) right 17px center/6px 6px no-repeat,linear-gradient(-45deg,transparent 50%,var(--ink2) 50%) right 12px center/6px 6px no-repeat,var(--panel)}
select.field option{background:var(--panel);color:var(--ink)}
.form label{display:block;font-weight:650;font-size:13.5px;margin:12px 0 4px}
.form .field{max-width:none}
.choice,.form .choice{display:grid;grid-template-columns:20px minmax(0,1fr);gap:10px;border:1px solid var(--line);border-radius:14px;background:var(--panel);padding:11px 14px;margin:0 0 8px;cursor:pointer;min-height:48px;font-weight:400}
.choice:has(input:checked){border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent)}
.choice input{accent-color:var(--accent);width:17px;height:17px;margin:2px 0 0}
.choice small{display:block;color:var(--ink2)}
.sw{width:50px;height:30px;border-radius:15px;background:var(--sunk);border:1.5px solid var(--line2);position:relative;flex:none;padding:0}
.sw::after{content:"";position:absolute;width:21px;height:21px;border-radius:50%;background:var(--ink2);top:3px;left:3px;transition:left .15s}
.sw[aria-checked="true"]{background:var(--accent);border-color:var(--accent)}
.sw[aria-checked="true"]::after{left:23px;background:var(--on-accent)}

/* sliders and switches: KW.slider / KW.switch */
.ctls{background:var(--panel);border-radius:var(--r-card);padding:4px 16px}
.ctls>.ctl+.ctl{border-top:1px solid var(--line)}
.ctl{display:flex;align-items:center;gap:12px;min-height:54px;padding:2px 0}
.ctl>svg.i{color:var(--ink2)}
.ctl>label,.ctl>.ctl-l{flex:0 0 92px;min-width:0;font-weight:650;font-size:14px}
.ctl>.ctl-l{flex:1 1 auto}
.ctl>.ctl-l small{display:block;font-weight:400;font-size:13px;color:var(--ink2)}
.ctl input[type=range]{flex:1 1 90px;min-width:0;width:100%;height:44px;margin:0;background:transparent;accent-color:var(--accent);cursor:pointer}
.ctl input[type=range]{appearance:none;-webkit-appearance:none}
.ctl input[type=range]::-webkit-slider-runnable-track{height:12px;border-radius:6px;background:linear-gradient(90deg,var(--accent) var(--p,0%),var(--sunk) 0)}
.ctl input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:24px;height:24px;margin-top:-6px;border-radius:50%;background:#fff;border:0;box-shadow:0 1px 5px rgba(0,0,0,.45)}
.ctl input[type=range]::-moz-range-track{height:12px;border-radius:6px;background:var(--sunk)}
.ctl input[type=range]::-moz-range-progress{height:12px;border-radius:6px;background:var(--accent)}
.ctl input[type=range]::-moz-range-thumb{width:24px;height:24px;border:0;border-radius:50%;background:#fff;box-shadow:0 1px 5px rgba(0,0,0,.45)}
.ctl input[type=range]:disabled{cursor:not-allowed;opacity:.5}
.ctl>output{flex:0 0 46px;text-align:right;color:var(--ink2);font-size:14px}

/* the background, light/dark and colour choices (ui_theme.picker()): each preview wears its own variables */
.scenes{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;margin:10px 0 22px}
.scenes button{border:0;background:none;padding:0;font-weight:650;font-size:14px;min-width:0}
.scene-pv{display:block;height:72px;border-radius:13px;margin-bottom:7px;background:linear-gradient(197deg,transparent 54%,var(--lit) 54.5%,transparent 88%),linear-gradient(140deg,transparent 46%,var(--back) 46.5%,var(--mid) 76%,var(--deep)),linear-gradient(var(--sky1),var(--sky3))}
.scene-pv.auto{background:linear-gradient(107deg,#8dbcd8 0,#2f6db0 33%,#f4bfa0 33.5%,#5c2a50 66%,#166055 66.5%,#030e0e)}
.scenes [aria-pressed="true"] .scene-pv{outline:3px solid var(--accent);outline-offset:3px}
.scenes+h3+.tabs{margin:10px 0 22px}
.themes{display:grid;grid-template-columns:repeat(auto-fill,minmax(128px,1fr));gap:10px;padding:10px 0}
.theme-card{display:flex;flex-direction:column;gap:6px;text-align:left;padding:10px;border:1px solid var(--line);border-radius:14px;background:var(--panel);min-width:0}
.theme-card:hover{border-color:var(--line2)}
.theme-card[aria-pressed="true"]{border-color:var(--accent);box-shadow:inset 0 0 0 2px var(--accent)}
.theme-card strong{font-size:14.5px}
.theme-card small{color:var(--ink2);font-size:13px;line-height:1.35}
.theme-pv{display:block;height:64px;border-radius:9px;overflow:hidden;background:var(--bg);border:1px solid var(--line)}
.theme-pv s{display:flex;flex-direction:column;justify-content:center;gap:7px;height:100%;margin:0 0 0 10px;padding:0 10px;background:var(--panel);text-decoration:none}
.theme-pv b{height:7px;width:70%;border-radius:3px;background:var(--ink)}
.theme-pv i{height:4px;width:100%;border-radius:2px;background:var(--ok)}
.theme-pv em{height:12px;width:40%;border-radius:4px;background:var(--accent)}

/* menus: <span class="menu"><button data-menu-toggle>…</button><div class="drop">…</div></span> */
.menu,.fd-menu{position:relative;display:inline-flex}
.drop,.fd-drop{position:absolute;top:calc(100% + 6px);left:0;z-index:40;min-width:220px;max-width:calc(100vw - 32px);background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:14px;padding:6px;box-shadow:0 18px 44px rgba(0,8,18,.34);display:none;flex-direction:column}
.menu.end .drop,.fd-menu.end .fd-drop{left:auto;right:0}
.menu[data-open]>.drop,.fd-menu[data-open]>.fd-drop{display:flex}
.drop a,.drop button,.fd-drop a,.fd-drop button{display:flex;align-items:center;gap:10px;min-height:42px;padding:0 10px;border:0;border-radius:9px;background:transparent;color:var(--ink);text-decoration:none;text-align:left;font-weight:500;white-space:nowrap;justify-content:flex-start}
.drop a:hover,.drop button:hover,.fd-drop a:hover,.fd-drop button:hover{background:var(--sunk)}
.drop button:disabled,.fd-drop button:disabled{color:var(--ink2);cursor:not-allowed}
.drop .who{padding:8px 10px;flex-direction:column;align-items:flex-start;gap:0}
.drop hr,.fd-drop hr{border:0;border-top:1px solid var(--line);margin:4px 0;width:100%}

/* dialogs */
dialog.kw-dlg{margin:auto;width:min(560px,calc(100vw - 32px));max-width:none;max-height:min(760px,calc(100dvh - 32px));border:1px solid var(--line);border-radius:22px;background:var(--bg);color:var(--ink);padding:0;overflow:hidden;box-shadow:0 40px 90px rgba(0,8,18,.45)}
dialog.kw-dlg[open]{display:flex;flex-direction:column;animation:kw-rise .22s cubic-bezier(.2,.85,.25,1)}
dialog.kw-dlg::backdrop{background:rgba(4,10,18,.6)}
dialog.kw-dlg.wide{width:min(820px,calc(100vw - 32px))}
@keyframes kw-rise{from{opacity:0;transform:translateY(14px) scale(.97)}}
.dlg-h{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;padding:16px 14px 8px 24px;flex:none}
.dlg-h h2{font-size:21px;letter-spacing:-.02em;outline:none;overflow-wrap:anywhere;padding-top:8px}
.dlg-h p{font-size:13.5px;color:var(--ink2);margin-top:2px}
.dlg-b{padding:10px 24px 20px;overflow:auto;flex:1 1 auto;min-height:0;overscroll-behavior:contain}
.dlg-f{display:flex;justify-content:flex-end;align-items:center;gap:8px;padding:14px 16px;border-top:1px solid var(--line);flex:none;flex-wrap:wrap}
.dlg-f .left{margin-right:auto}

/* steps: a real sequence, done/busy/fail */
.steps{list-style:none;margin:0;padding:0}
.steps li{display:grid;grid-template-columns:30px minmax(0,1fr) auto;gap:12px;position:relative;padding:11px 0}
.steps li::before{content:"";position:absolute;left:13px;top:40px;bottom:-11px;width:4px;border-radius:2px;background:var(--line)}
.steps li:last-child::before{display:none}
.steps li.done::before{background:var(--ok)}
.steps .dot{width:30px;height:30px;border-radius:50%;border:2px solid var(--line2);display:grid;place-items:center;font-size:13px;font-weight:700;background:var(--panel)}
.steps .done .dot{background:var(--ok);border-color:var(--ok);color:var(--panel)}
.steps .busy .dot{border-color:var(--accent);border-top-color:transparent;animation:kw-spin .9s linear infinite;font-size:0}
.steps .fail .dot{background:var(--bad);border-color:var(--bad);color:var(--panel)}
.steps b{display:block;font-weight:650;line-height:30px}
.steps small{display:block;font-size:13px;color:var(--ink2)}
.steps li>span:last-child{font-size:13px;color:var(--ink2);line-height:30px}
@keyframes kw-spin{to{transform:rotate(360deg)}}

.kw-toast{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(104px + env(safe-area-inset-bottom));z-index:60;width:max-content;max-width:calc(100vw - 32px);background:var(--ink);color:var(--bg);padding:12px 18px;border-radius:12px;font-weight:650;font-size:14px;box-shadow:0 10px 30px rgba(0,8,18,.3)}
.kw-toast.bad{background:var(--bad);color:var(--on-accent)}
.logview{background:var(--sunk);border-radius:12px;padding:12px 14px;font:12.5px/1.6 var(--mono);white-space:pre-wrap;overflow-wrap:anywhere;overflow:auto;max-height:52dvh;margin:0}

/* a job under way or failed: KW.job */
.job{display:grid;gap:6px;min-width:0;border:1px solid var(--line);background:var(--sunk);border-radius:14px;padding:11px 14px;font-size:13.5px;overflow-wrap:anywhere}
.job.fail{border-color:var(--bad);background:var(--bad-soft)}
.job b{display:block;font-weight:700}
.job .bar{height:6px;border-radius:3px;background:var(--line);overflow:hidden}
.job .bar i{display:block;height:100%;width:40%;border-radius:3px;background:var(--accent);animation:kw-slide 1.3s ease-in-out infinite alternate}
.job .actions{margin-top:2px}
@keyframes kw-slide{to{transform:translateX(150%)}}

@media (max-width:860px){
 h1{font-size:25px}
 .verdict{gap:14px;margin-bottom:18px}
 .verdict>div:first-child{flex-basis:100%}
 .verdict h1 .mark{margin-right:10px}
 .verdict h1 .mark .st{width:16px;height:16px}
 .verdict p{font-size:14.5px}
 .verdict .actions{width:100%}
 .verdict .actions>*{flex:1 1 auto}
 .verdict .actions .btn{width:100%}
 .locked{max-width:none;width:100%}
 .two{grid-template-columns:minmax(0,1fr)}
 .rows{padding:2px 14px}
 .card{padding:16px}
 .r-kv{grid-template-columns:104px minmax(0,1fr) auto;gap:10px}
 .r-set{grid-template-columns:minmax(0,1fr) auto;gap:4px 12px;padding:10px 0}
 .r-set>:nth-child(2){grid-column:1;grid-row:2;min-width:0}
 .r-set>:nth-child(3){grid-column:2;grid-row:1/span 2}
 .gauges{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
 .g{padding:12px 14px}
 .scenes{grid-template-columns:repeat(3,minmax(0,1fr))}
 .field,.form .field{max-width:none;min-height:44px;font-size:16px}
 .btn,.tabs button,.subnav a{min-height:44px}
 .drop a,.drop button,.fd-drop a,.fd-drop button{min-height:44px}
 .sw{width:52px;height:44px;border:0;background:transparent}
 .sw::before{content:"";position:absolute;inset:7px 0;border-radius:15px;background:var(--sunk);border:1.5px solid var(--line2)}
 .sw[aria-checked="true"]{background:transparent}
 .sw[aria-checked="true"]::before{background:var(--accent);border-color:var(--accent)}
 .sw::after{top:11.5px;left:4px;z-index:1}
 .sw[aria-checked="true"]::after{left:27px}
 dialog.kw-dlg,dialog.kw-dlg.wide{width:100vw;margin:auto 0 0;max-height:calc(100dvh - 24px - env(safe-area-inset-top));border-radius:22px 22px 0 0;border-width:1px 0 0}
 .dlg-f{padding-bottom:calc(14px + env(safe-area-inset-bottom))}
 .dlg-f>.btn{flex:1 1 auto}
 .dlg-f .left{margin:0}
 .steps li{grid-template-columns:30px minmax(0,1fr)}
 .steps li>span:last-child{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
}
@media (pointer:coarse){.btn,.tabs button,.subnav a{min-height:44px}}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}}
"""

# The toolbox. ui_shell puts `window.KW_BUILD = {dict, icons}` in front of it when it builds app.js.
JS = r"""
(function(){
'use strict';
var BUILD=window.KW_BUILD||{dict:{},icons:{}};
var KW=window.KW={};
KW.lang=document.documentElement.lang==='en'?'en':'da';
KW.locale=KW.lang==='en'?'en-GB':'da-DK';

/* KW.t('Kopien er {0} timer gammel', 5): Danish is the key, English comes from the page's EN dict. */
var t=KW.t=function(s){
  if(s==null)return '';
  var out=(KW.lang==='en'&&Object.prototype.hasOwnProperty.call(BUILD.dict,s))?BUILD.dict[s]:String(s);
  for(var i=1;i<arguments.length;i++)out=out.split('{'+(i-1)+'}').join(String(arguments[i]));
  return out;
};

/* KW.say(text): a sentence the machine wrote, also with names and numbers in it. An EN key with {0}, {1}
   doubles as the pattern, and what it matched is translated the same way. */
var patterns=null;
KW.say=function(s){
  if(!s)return '';
  if(KW.lang!=='en'||Object.prototype.hasOwnProperty.call(BUILD.dict,s))return t(s);
  if(!patterns)patterns=Object.keys(BUILD.dict).filter(function(k){return /\{\d\}/.test(k)&&k.replace(/\{\d\}/g,'').length>=12})
    .sort(function(a,b){return b.replace(/\{\d\}/g,'').length-a.replace(/\{\d\}/g,'').length})
    .map(function(k){return [k,new RegExp('^'+k.replace(/[.*+?^$()|[\]\\]/g,'\\$&').replace(/\{\d\}/g,'([\\s\\S]*?)')+'$')]});
  for(var i=0;i<patterns.length;i++){
    var hit=patterns[i][1].exec(s);
    if(!hit)continue;
    var out=BUILD.dict[patterns[i][0]],order=patterns[i][0].match(/\{\d\}/g);
    order.forEach(function(place,n){out=out.split(place).join(KW.say(hit[n+1]))});
    return out;
  }
  return String(s);
};

function add(node,kid){
  if(kid==null||kid===false)return;
  if(Array.isArray(kid)){kid.forEach(function(k){add(node,k)});return}
  node.appendChild(typeof kid==='object'?kid:document.createTextNode(String(kid)));
}
/* KW.el('button',{class:'btn',onclick:fn},KW.icon('plus'),'Tekst'): text is always set as text, never as HTML. */
KW.el=function(tag,props){
  var node=document.createElement(tag);
  Object.keys(props||{}).forEach(function(k){
    var v=props[k];
    if(v==null||v===false)return;
    if(k==='class')node.className=v;
    else if(k.slice(0,2)==='on')node.addEventListener(k.slice(2),v);
    else node.setAttribute(k,v===true?'':v);
  });
  for(var i=2;i<arguments.length;i++)add(node,arguments[i]);
  return node;
};
var el=KW.el;
KW.add=function(node){for(var i=1;i<arguments.length;i++)add(node,arguments[i]);return node};
KW.icon=function(name){
  var s=document.createElementNS('http://www.w3.org/2000/svg','svg');
  s.setAttribute('class','i');s.setAttribute('viewBox','0 0 24 24');s.setAttribute('aria-hidden','true');
  s.innerHTML=BUILD.icons[name]||'';
  return s;
};

/* numbers and time */
KW.num=function(v,d){return Number(v).toLocaleString(KW.locale,{maximumFractionDigits:d==null?1:d})};
KW.size=function(bytes){
  var n=Number(bytes);
  if(bytes==null||!isFinite(n)||n<0)return '–';
  var units=['B','KB','MB','GB','TB'],i=0;
  while(n>=999.5&&i<units.length-1){n/=1000;i++}
  return KW.num(n,n>=100||i<2?0:1)+' '+units[i];
};
function date(v){if(v==null||v==='')return null;var n=Number(v),d=isFinite(n)?new Date(n<1e12?n*1000:n):new Date(String(v));return isNaN(d.getTime())?null:d}
KW.clock=function(v){var d=date(v);if(!d)return '–';var hm=d.toLocaleTimeString(KW.locale,{hour:'2-digit',minute:'2-digit'});
  return d.toDateString()===new Date().toDateString()?hm:d.toLocaleDateString(KW.locale,{day:'numeric',month:'short'})+' '+hm};
KW.ago=function(v){
  var d=date(v);if(!d)return t('ukendt tidspunkt');
  var s=Math.max(0,Math.round((Date.now()-d.getTime())/1000));
  if(s<5)return t('lige nu');
  if(s<90)return t('for {0} sek. siden',s);
  if(s<5400)return t('for {0} min. siden',Math.round(s/60));
  if(s<129600)return t('for {0} timer siden',Math.round(s/3600));
  return t('for {0} dage siden',Math.round(s/86400));
};

/* The main server answers again and takes over by itself when it is ready; until then the reserve is the only one that works.
   After 15 minutes, or when a handback went wrong, it is a danger after all. */
KW.returning=function(res){
  var main=res&&res.main||{},run=res&&res.run||{};
  return !!(res&&res.danger&&main.since)&&Math.max(Date.now()/1000,main.checked||0)-main.since<900
    &&!(run.what==='giveback'&&(run.state==='failed'||run.state==='interrupted'));
};

/* state shapes */
KW.shape=function(kind){return el('span',{class:'st '+kind,'aria-hidden':'true'})};
KW.state=function(kind,text){return el('span',{class:'state'},KW.shape(kind),text)};

/* KW.region(box, signature, build): rebuild only when the data changed, so focus, menus and scroll stay put. */
KW.region=function(box,key,build){
  if(!box)return;
  var sig=typeof key==='string'?key:JSON.stringify(key===undefined?null:key);
  if(box.dataset.sig===sig)return;
  box.dataset.sig=sig;
  box.replaceChildren();
  add(box,build());
};
/* KW.verdict(box,{kind,title,text,actions:[nodes],key}) */
KW.verdict=function(box,o){
  KW.region(box,o.key||[o.kind,o.title,o.text],function(){
    return el('header',{class:'verdict'},el('div',null,
      el('h1',null,o.kind?el('span',{class:'mark'},KW.shape(o.kind)):null,el('span',null,o.title)),
      o.text?el('p',null,o.text):null),o.actions&&o.actions.length?el('div',{class:'actions'},o.actions):null);
  });
};
/* KW.section(title,{note,action},body) */
KW.section=function(title,o){
  o=o||{};
  var body=Array.prototype.slice.call(arguments,2);
  return el('section',{class:'sec'},el('div',{class:'sec-h'},el('h2',null,title),o.note?el('span',{class:'note'},o.note):null,o.action),body);
};
KW.meter=function(percent,level){var v=Math.max(0,Math.min(100,Number(percent)||0));
  return el('div',{class:'meter',role:'meter','aria-valuemin':'0','aria-valuemax':'100','aria-valuenow':Math.round(v)},el('i',{class:level||null,style:'width:'+v.toFixed(1)+'%'}))};
/* KW.spark([1,5,3],{max:100,label:'CPU'}) */
KW.spark=function(values,o){
  o=o||{};
  var v=(values||[]).filter(function(x){return typeof x==='number'&&isFinite(x)});
  var s=document.createElementNS('http://www.w3.org/2000/svg','svg');
  s.setAttribute('class','spark');s.setAttribute('viewBox','0 0 240 34');s.setAttribute('preserveAspectRatio','none');s.setAttribute('role','img');s.setAttribute('aria-label',o.label||'');
  if(v.length>1){
    var max=o.max||Math.max.apply(null,v.concat([1]));
    var line=document.createElementNS('http://www.w3.org/2000/svg','polyline');
    line.setAttribute('points',v.map(function(x,i){return (i*240/(v.length-1)).toFixed(1)+','+(32-30*Math.max(0,Math.min(1,x/max))).toFixed(1)}).join(' '));
    s.appendChild(line);
  }
  return s;
};
/* KW.steps([{title,text,state:'done'|'busy'|'fail'|'',note}]) */
KW.steps=function(list){
  return el('ol',{class:'steps'},list.map(function(s,i){
    var label=s.note||(s.state==='done'?t('Færdig'):s.state==='busy'?t('I gang'):s.state==='fail'?t('Stoppet her'):'');
    return el('li',{class:s.state||null},el('span',{class:'dot','aria-hidden':'true'},s.state==='done'?'✓':s.state==='fail'?'!':String(i+1)),
      el('div',null,el('b',null,s.title),s.text?el('small',null,s.text):null),el('span',null,label));
  }));
};

/* KW.switch({label,sub,icon,value,change:function(on){return promise}}) -> {el,set(value,sub)}
   KW.slider({label,icon,value,min,max,step,unit,change:function(number){return promise}}) -> {el,set(value)}
   set(null) hides the control: it is not possible on this machine. A change that resolves to false is undone. */
var ids=0;
KW['switch']=function(o){
  var on=null,busy=false,small=el('small',null,o.sub||''),button=el('button',{type:'button',class:'sw',role:'switch','aria-label':o.label});
  small.hidden=!o.sub;
  var box=el('div',{class:'ctl'},o.icon?KW.icon(o.icon):null,el('span',{class:'ctl-l'},o.label,small),button);
  function show(v){button.setAttribute('aria-checked',String(!!v))}
  button.addEventListener('click',function(){
    if(busy)return;
    var next=!on;busy=true;show(next);button.setAttribute('aria-busy','true');
    Promise.resolve(o.change(next)).then(function(ok){busy=false;button.removeAttribute('aria-busy');if(ok===false)show(on);else{on=next}});
  });
  var api={el:box,set:function(v,text){
    if(text!==undefined){small.textContent=text;small.hidden=!text}
    box.hidden=v==null;
    if(v==null||busy)return;
    on=!!v;show(on);
  }};
  api.set(o.value===undefined?null:o.value);
  return api;
};
KW.slider=function(o){
  var id='kw-r'+(++ids),held=false,busy=false,last=null,queued=null,unit=o.unit==null?' %':o.unit;
  var input=el('input',{type:'range',id:id,min:o.min||0,max:o.max==null?100:o.max,step:o.step||1});
  var out=el('output',{'for':id});
  var box=el('div',{class:'ctl'},o.icon?KW.icon(o.icon):null,el('label',{'for':id},o.label),input,out);
  function show(v){out.textContent=v+unit;input.style.setProperty('--p',(v-input.min)/(input.max-input.min)*100+'%')}
  function send(v){
    if(busy){queued=v;return}
    busy=true;
    Promise.resolve(o.change(v)).then(function(ok){
      busy=false;
      if(ok===false){queued=null;input.value=last;show(last)}else{last=v}
      if(queued!=null&&queued!==last){var q=queued;queued=null;send(q)}
    });
  }
  input.addEventListener('input',function(){held=true;show(input.value)});
  input.addEventListener('change',function(){held=false;send(Number(input.value))});
  input.addEventListener('blur',function(){held=false});
  var api={el:box,set:function(v){
    box.hidden=v==null;
    if(v==null||held||busy)return;
    last=v;input.value=v;show(v);
  }};
  api.set(o.value===undefined?null:o.value);
  return api;
};

/* toast */
var toastEl=null,toastTimer=0;
KW.toast=function(text,kind){
  if(!toastEl)toastEl=el('div',{role:'status','aria-live':'polite'});
  toastEl.className='kw-toast'+(kind==='bad'?' bad':'');
  var open=document.querySelectorAll('dialog[open]');
  (open.length?open[open.length-1]:document.body).appendChild(toastEl);
  toastEl.textContent=text;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(function(){toastEl.remove()},kind==='bad'?9000:4000);
};
KW.copy=function(text){
  var done=function(){KW.toast(t('Kopieret'))};
  if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(text).then(done,function(){});return}
  var area=el('textarea',{readonly:true,style:'position:fixed;opacity:0'});
  area.value=text;document.body.appendChild(area);area.select();
  try{document.execCommand('copy');done()}catch(e){}
  area.remove();
};

/* KW.dialog({title,sub,body,foot,wide,onclose}) -> {el,body,foot,close,set(part,nodes)} */
KW.dialog=function(o){
  var head=el('h2',{tabindex:'-1',autofocus:true},o.title),sub=el('p',null,o.sub||'');
  sub.hidden=!o.sub;
  var body=el('div',{class:'dlg-b'},o.body),foot=el('div',{class:'dlg-f'},o.foot);
  foot.hidden=!o.foot;
  var dlg=el('dialog',{class:'kw-dlg'+(o.wide?' wide':''),'aria-label':o.title});
  var close=function(){if(dlg.open)dlg.close()};
  add(dlg,[el('div',{class:'dlg-h'},el('div',null,head,sub),el('button',{type:'button',class:'iconbtn','aria-label':t('Luk'),onclick:close},KW.icon('x'))),body,foot]);
  dlg.addEventListener('close',function(){dlg.remove();if(o.onclose)o.onclose()});
  document.body.appendChild(dlg);
  dlg.showModal();
  return {el:dlg,body:body,foot:foot,close:close,set:function(part,nodes){
    if(part==='title')head.textContent=nodes;
    else{var box=part==='foot'?foot:body;box.replaceChildren();add(box,nodes);box.hidden=false}
  }};
};
/* KW.confirm({title,text,button,check,danger}) -> Promise<boolean>. `check` is a box that must be ticked first. */
KW.confirm=function(o){
  return new Promise(function(resolve){
    var answer=false,box=null;
    var yes=el('button',{type:'button',class:'btn primary'+(o.danger?' danger':'')},o.button||t('Ja'));
    var no=el('button',{type:'button',class:'btn'},t('Annullér'));
    var body=[el('p',null,o.text||'')];
    if(o.check){
      box=el('input',{type:'checkbox'});
      yes.disabled=true;
      box.addEventListener('change',function(){yes.disabled=!box.checked});
      body.push(el('label',{class:'choice',style:'margin-top:14px'},box,el('span',null,o.check)));
    }
    var d=KW.dialog({title:o.title,body:body,foot:[no,yes],onclose:function(){resolve(answer)}});
    no.addEventListener('click',d.close);
    yes.addEventListener('click',function(){answer=true;d.close()});
  });
};

/* KW.log('docker'|'service'|'user_service'|'job'|'stack', name, title): the newest lines, with "Hent igen" and copy. */
KW.log=function(kind,name,title){
  var pre=el('pre',{class:'logview',tabindex:'0'},t('Henter…')),text='';
  var again=el('button',{type:'button',class:'btn',onclick:function(){load()}},KW.icon('refresh'),t('Hent igen'));
  var copy=el('button',{type:'button',class:'btn',disabled:true,onclick:function(){KW.copy(text)}},KW.icon('copy'),t('Kopiér'));
  function load(){
    again.disabled=true;
    /* an app of several containers has its own address */
    var url=kind==='stack'?'/api/apps/log?id='+encodeURIComponent(name):'/api/server/log?kind='+encodeURIComponent(kind)+'&name='+encodeURIComponent(name);
    KW.get(url).then(function(r){
      text=r.ok?(r.log||''):'';
      pre.textContent=r.ok?(r.log||t('Loggen er tom.')):t(r.error||'Det lykkedes ikke.');
    },function(e){text='';pre.textContent=e.message}).then(function(){again.disabled=false;copy.disabled=!text;pre.scrollTop=pre.scrollHeight});
  }
  var d=KW.dialog({title:title||name,sub:t('De seneste linjer, programmet har skrevet. Nyttigt, når noget ikke virker.'),body:[pre],foot:[copy,again],wide:true});
  load();
  return d;
};

/* KW.job(job, name, {dismiss:function(){}}) -> the box for an install/update/backup job that is queued, running or failed.
   KW.jobTitle(job, name) -> "Opdatering af X" for lists of jobs. */
var JOB_DOING={'care-night':'Passer dine apps','care-check':'Ser efter nye udgaver','care-restore':'Gendanner {0}',install:'Installerer {0}',edit:'Gemmer ændringer i {0}',update:'Opdaterer {0}',backup:'Tager backup af {0}',restore:'Gendanner {0}',
  'disk-format':'Formaterer en disk','disk-smart':'Henter helbredstjek',
  'stack-install':'Installerer {0}','stack-edit':'Gemmer ændringer i {0}','stack-update':'Opdaterer {0}','stack-backup':'Tager backup af {0}','stack-restore':'Gendanner {0}','store-refresh':'Henter appbutikken','feature-install':'Installerer pakken','file-copy':'Kopierer filer','file-move':'Flytter filer','file-delete':'Sletter filer','share-rights':'Retter rettigheder','share-empty':'Tømmer papirkurven',
  'vm-create':'Laver {0}','vm-snapshot':'Tager øjebliksbillede af {0}','vm-snapshot-delete':'Sletter et øjebliksbillede af {0}','vm-revert':'Går tilbage i {0}'};
var JOB_FAILED={'care-night':'Plejen blev ikke færdig','care-check':'Der blev ikke set efter nye udgaver','care-restore':'Gendannelsen mislykkedes',install:'Installationen mislykkedes',edit:'Ændringen mislykkedes',update:'Opdateringen mislykkedes',backup:'Backuppen mislykkedes',restore:'Gendannelsen mislykkedes',
  'disk-format':'Formateringen mislykkedes','disk-smart':'Helbredstjekket blev ikke hentet',
  'stack-install':'Installationen mislykkedes','stack-edit':'Ændringen mislykkedes','stack-update':'Opdateringen mislykkedes','stack-backup':'Backuppen mislykkedes','stack-restore':'Gendannelsen mislykkedes','store-refresh':'Appbutikken blev ikke hentet','feature-install':'Pakken blev ikke installeret','file-copy':'Kopieringen mislykkedes','file-move':'Flytningen mislykkedes','file-delete':'Sletningen mislykkedes','share-rights':'Rettighederne blev ikke rettet','share-empty':'Papirkurven blev ikke tømt',
  'vm-create':'Maskinen blev ikke lavet','vm-snapshot':'Øjebliksbilledet blev ikke taget','vm-snapshot-delete':'Øjebliksbilledet blev ikke slettet','vm-revert':'Det lykkedes ikke at gå tilbage'};
var JOB_TITLE={'care-night':'Automatisk pleje','care-check':'Søgning efter nye udgaver','care-restore':'Gendannelse af {0}',install:'Installation af {0}',edit:'Ændring af {0}',update:'Opdatering af {0}',backup:'Backup af {0}',restore:'Gendannelse af {0}',
  'disk-format':'Formatering af en disk','disk-smart':'Installation af helbredstjek',
  'stack-install':'Installation af {0}','stack-edit':'Ændring af {0}','stack-update':'Opdatering af {0}','stack-backup':'Backup af {0}','stack-restore':'Gendannelse af {0}','store-refresh':'Hentning af appbutikken','feature-install':'Installation af en pakke','file-copy':'Kopiering af filer','file-move':'Flytning af filer','file-delete':'Sletning af filer','share-rights':'Rettigheder på en delt mappe','share-empty':'Tømning af papirkurven',
  'vm-create':'Ny maskine: {0}','vm-snapshot':'Øjebliksbillede af {0}','vm-snapshot-delete':'Sletning af et øjebliksbillede af {0}','vm-revert':'{0} sættes tilbage'};
KW.jobTitle=function(job,name){return JOB_TITLE[job.what]?t(JOB_TITLE[job.what],name):name};
KW.job=function(job,name,o){
  o=o||{};
  if(job.state!=='failed'){
    var doing=t(JOB_DOING[job.what]||'Arbejder på {0}',name);
    return el('div',{class:'job',role:'status'},el('div',null,el('b',null,doing),
      job.state==='queued'?t('Venter på tur'):job.step?KW.say(job.step):t('Går i gang…')),
      job.state==='queued'?null:el('div',{class:'bar',role:'progressbar','aria-label':doing},el('i')));
  }
  return el('div',{class:'job fail',role:'alert'},el('div',null,el('b',null,t(JOB_FAILED[job.what]||'Opgaven mislykkedes')),
      job.error?KW.say(job.error):job.step?KW.say(job.step):'',
      /^(stack-)?(update|edit)$/.test(job.what)?el('div',null,t('Den gamle udgave kører videre.')):null),
    el('div',{class:'actions'},el('button',{type:'button',class:'btn',onclick:function(){KW.log('job',job.id,t('Log for {0}',name))}},KW.icon('file-text'),t('Vis log')),
      o.dismiss?el('button',{type:'button',class:'btn quiet',onclick:o.dismiss},t('Luk besked')):null));
};

/* talking to Kiosk Warden */
function csrf(){var m=document.querySelector('meta[name="warden-csrf"]');return m?m.content:''}
function request(url,opt){
  return fetch(url,opt).then(function(r){
    if(r.status===403)throw new Error(t('Siden er for gammel. Genindlæs siden og prøv igen.'));
    if(r.redirected&&/\/login(\?|$)/.test(r.url))throw new Error(t('Du er blevet logget ud. Genindlæs siden for at logge ind igen.'));
    return r.json().catch(function(){throw new Error(t('Kiosk Warden gav et svar, siden ikke forstår.'))});
  },function(){throw new Error(t('Kunne ikke få forbindelse til Kiosk Warden. Prøv igen om lidt.'))});
}
KW.get=function(url){return request(url,{cache:'no-store',credentials:'same-origin'})};
/* KW.post(url, object) sends JSON; KW.post(url, new URLSearchParams(...)) sends a form. CSRF is added. */
KW.post=function(url,data){
  var form=data instanceof URLSearchParams;
  return request(url,{method:'POST',cache:'no-store',credentials:'same-origin',
    headers:{'Content-Type':form?'application/x-www-form-urlencoded':'application/json','X-Warden-CSRF':csrf(),'X-Warden-Json':'1'},
    body:form?data.toString():JSON.stringify(data||{})});
};
/* KW.action('/action',{do:'reload'},'Siden genindlæses') -> toasts the outcome and refreshes the store. */
KW.action=function(url,fields,okText){
  return KW.post(url,new URLSearchParams(fields||{})).then(function(r){
    if(r&&r.ok===false)throw new Error(t(r.error||'Det lykkedes ikke.'));
    var msg=okText||(r&&r.message&&t(r.message));
    if(msg)KW.toast(msg);
    KW.store.refresh();
    return r;
  }).catch(function(e){KW.toast(e.message,'bad');return null});
};

/* KW.store: one shared fetch of /api/server, /api/overview and /api/kiosk (and now and then /api/apps) for everything on the page.
   KW.store.on(function(data){ data.server, data.overview, data.kiosk, data.apps, data.appsErr, data.error, data.at })
   data.kiosk is the screen's state (null when it cannot be read); change it with KW.kiosk(verb,value). */
var subs=[],timer=0,busy=false,again=false;
var store=KW.store={data:{server:null,overview:null,kiosk:null,apps:null,appsErr:false,error:'',at:0}},appsAt=0;
store.on=function(fn){subs.push(fn);if(store.data.at)fn(store.data)};
store.busy=function(){
  var s=store.data.server||{};
  return !!(s.updating||(s.jobs||[]).some(function(j){return j.state==='running'||j.state==='queued'})||(s.reserve&&s.reserve.run&&s.reserve.run.state==='running')||(s.reserve&&s.reserve.testing));
};
function emit(){subs.forEach(function(fn){try{fn(store.data)}catch(e){console.error(e)}})}
function schedule(){clearTimeout(timer);if(!document.hidden)timer=setTimeout(store.refresh,store.busy()?2000:8000)}
store.refresh=function(){
  clearTimeout(timer);
  if(busy){again=true;return}
  busy=true;
  var error='';
  var one=function(url,key){return KW.get(url).then(function(d){store.data[key]=d},function(e){error=e.message})};
  var kiosk=KW.get('/api/kiosk').then(function(d){store.data.kiosk=d&&d.ok?d.state:null},function(){store.data.kiosk=null});
  /* the one app list, for apps of several containers: seldom, but each time while something is being worked on */
  var apps=null;
  if(store.busy()||Date.now()-appsAt>=30000){
    appsAt=Date.now();
    apps=KW.get('/api/apps').then(function(d){store.data.apps=d&&d.apps||null;store.data.appsErr=!store.data.apps},function(){store.data.apps=null;store.data.appsErr=true;appsAt=0});
  }
  Promise.all([one('/api/server','server'),one('/api/overview','overview'),kiosk,apps]).then(function(){
    store.data.error=error;store.data.at=Date.now();busy=false;
    emit();
    if(again){again=false;store.refresh()}else schedule();
  });
};
document.addEventListener('visibilitychange',function(){if(document.hidden)clearTimeout(timer);else if(subs.length)store.refresh()});

/* KW.kiosk('brightness',40), KW.kiosk('screen_off'), KW.kiosk('url','http://…') -> Promise<boolean>.
   Verbs: screen_on screen_off brightness volume microphone keyboard_on keyboard_off zoom url window_mode theme
   reload hard_reload. The screen is only ever turned on by a press. */
KW.kiosk=function(verb,value){
  return KW.post('/api/kiosk',value===undefined?{do:verb}:{do:verb,value:value}).then(function(r){
    if(!r.ok)throw new Error(t(r.error||'Det lykkedes ikke.'));
    if(r.state){store.data.kiosk=r.state;emit()}
    store.refresh();
    return true;
  }).catch(function(e){KW.toast(e.message,'bad');return false});
};

/* menus */
document.addEventListener('click',function(e){
  var toggle=e.target.closest('[data-menu-toggle]'),menu=toggle&&toggle.closest('.menu,.fd-menu');
  document.querySelectorAll('.menu[data-open],.fd-menu[data-open]').forEach(function(m){
    if(m!==menu){m.removeAttribute('data-open');var b=m.querySelector('[data-menu-toggle]');if(b)b.setAttribute('aria-expanded','false')}
  });
  if(menu){var open=!menu.hasAttribute('data-open');menu.toggleAttribute('data-open',open);toggle.setAttribute('aria-expanded',String(open))}
});
document.addEventListener('keydown',function(e){
  if(e.key!=='Escape')return;
  document.querySelectorAll('.menu[data-open],.fd-menu[data-open]').forEach(function(m){
    m.removeAttribute('data-open');var b=m.querySelector('[data-menu-toggle]');if(b){b.setAttribute('aria-expanded','false');b.focus()}
  });
});

/* tabs: <div class="tabs" role="tablist" data-tabs="name"><button role="tab" aria-controls="panelId">…
   The chosen tab follows the address (#panelId) and is remembered while the browser tab is open. */
KW.tabs=function(){
  document.querySelectorAll('[data-tabs]').forEach(function(bar){
    if(bar.dataset.ready||bar.dataset.tabs==='server')return;
    bar.dataset.ready='1';
    var name='kw-tab:'+bar.dataset.tabs,buttons=Array.prototype.slice.call(bar.querySelectorAll('[role=tab]'));
    if(!buttons.length)return;
    var has=function(id){return buttons.some(function(b){return b.getAttribute('aria-controls')===id})};
    var select=function(id,remember){
      buttons.forEach(function(b){
        var on=b.getAttribute('aria-controls')===id,panel=document.getElementById(b.getAttribute('aria-controls'));
        b.setAttribute('aria-selected',String(on));b.tabIndex=on?0:-1;
        if(panel)panel.hidden=!on;
      });
      if(remember){try{sessionStorage.setItem(name,id)}catch(e){}}
    };
    buttons.forEach(function(b,i){
      b.addEventListener('click',function(){var id=b.getAttribute('aria-controls');select(id,true);history.replaceState(null,'','#'+id)});
      b.addEventListener('keydown',function(e){
        if(e.key!=='ArrowLeft'&&e.key!=='ArrowRight')return;
        var next=buttons[(i+(e.key==='ArrowRight'?1:buttons.length-1))%buttons.length];next.focus();next.click();
      });
    });
    var start=location.hash.slice(1);
    if(!has(start)){try{start=sessionStorage.getItem(name)||''}catch(e){start=''}}
    select(has(start)?start:buttons[0].getAttribute('aria-controls'),false);
    window.addEventListener('hashchange',function(){if(has(location.hash.slice(1)))select(location.hash.slice(1),true)});
  });
};

/* <form data-confirm="Question" data-confirm-button="Fjern" data-confirm-danger> */
document.addEventListener('submit',function(e){
  var form=e.target,q=form.getAttribute('data-confirm');
  if(!q||form.dataset.confirmed)return;
  e.preventDefault();
  var by=e.submitter;
  KW.confirm({title:q,text:form.getAttribute('data-confirm-text')||'',button:form.getAttribute('data-confirm-button')||(by&&by.textContent.trim()),danger:form.hasAttribute('data-confirm-danger')}).then(function(ok){
    if(!ok)return;
    form.dataset.confirmed='1';
    if(form.requestSubmit)form.requestSubmit(by);else form.submit();
  });
});
KW.tabs();
})();
"""

EN = {
    "Laver {0}": "Making {0}", "Tager øjebliksbillede af {0}": "Taking a snapshot of {0}",
    "Sletter et øjebliksbillede af {0}": "Deleting a snapshot of {0}", "Går tilbage i {0}": "Going back in {0}",
    "Maskinen blev ikke lavet": "The machine was not made", "Øjebliksbilledet blev ikke taget": "The snapshot was not taken",
    "Øjebliksbilledet blev ikke slettet": "The snapshot was not deleted", "Det lykkedes ikke at gå tilbage": "Going back did not succeed",
    "Ny maskine: {0}": "New machine: {0}", "Øjebliksbillede af {0}": "Snapshot of {0}",
    "Sletning af et øjebliksbillede af {0}": "Deleting a snapshot of {0}", "{0} sættes tilbage": "{0} is put back",
    "ukendt tidspunkt": "unknown time", "lige nu": "just now", "for {0} sek. siden": "{0} s ago",
    "for {0} min. siden": "{0} min ago", "for {0} timer siden": "{0} hours ago", "for {0} dage siden": "{0} days ago",
    "Færdig": "Done", "I gang": "Working", "Stoppet her": "Stopped here", "Kopieret": "Copied", "Luk": "Close",
    "Ja": "Yes", "Annullér": "Cancel", "Det lykkedes ikke.": "That did not work.",
    "Siden er for gammel. Genindlæs siden og prøv igen.": "This page is out of date. Reload it and try again.",
    "Du er blevet logget ud. Genindlæs siden for at logge ind igen.": "You have been signed out. Reload the page to sign in again.",
    "Kiosk Warden gav et svar, siden ikke forstår.": "Kiosk Warden gave an answer this page does not understand.",
    "Kunne ikke få forbindelse til Kiosk Warden. Prøv igen om lidt.": "Could not reach Kiosk Warden. Try again in a moment.",
    "Undersider": "Sub pages",
    "Henter…": "Fetching…", "Hent igen": "Fetch again", "Kopiér": "Copy", "Loggen er tom.": "The log is empty.",
    "De seneste linjer, programmet har skrevet. Nyttigt, når noget ikke virker.": "The newest lines the program has written. Useful when something does not work.",
    "Henter appbutikken": "Fetching the app store", "Installerer pakken": "Installing the package", "Appbutikken blev ikke hentet": "The app store was not fetched",
    "Pakken blev ikke installeret": "The package was not installed", "Hentning af appbutikken": "Fetching the app store", "Installation af en pakke": "Installing a package",
    # what a job says while it runs
    "Venter": "Waiting", "Kontrollerer": "Checking", "Henter programmet": "Fetching the program", "Gør appen klar": "Preparing the app",
    "Starter appen": "Starting the app", "Holder øje med, at appen bliver ved med at køre": "Watching that the app keeps running",
    "Rydder op efter fejlen": "Cleaning up after the error", "Stopper den gamle version": "Stopping the old version",
    "Sætter den gamle version tilbage": "Putting the old version back", "Stopper appen imens": "Stopping the app meanwhile", "Pakker data": "Packing the data",
    "Starter appen igen": "Starting the app again", "Stopper appen": "Stopping the app", "Pakker sikkerhedskopien ud": "Unpacking the backup",
    "Pakker backuppen ud": "Unpacking the backup", "Opretter appen": "Creating the app", "Starter appen og holder øje i 15 sekunder": "Starting the app and watching for 15 seconds",
    "Opretter den nye version": "Creating the new version", "Starter og holder øje i 15 sekunder": "Starting and watching for 15 seconds",
    "Den nyeste version kører allerede": "The newest version is already running", "Henter butikken": "Fetching the store",
    "Gennemgår apps ({0} af {1})": "Going through the apps ({0} of {1})", "Henter ikoner": "Fetching icons",
    "Holder de nye tjenester lukket": "Keeping the new services closed", "Færdiggør en afbrudt installation": "Finishing an interrupted installation",
    "Henter pakkelisterne": "Fetching the package lists", "Undersøger, hvad der skal installeres": "Working out what to install",
    "Installerer pakkerne": "Installing the packages", "Gør klar": "Getting ready",
    "Installerer {0}": "Installing {0}", "Gemmer ændringer i {0}": "Saving changes to {0}", "Opdaterer {0}": "Updating {0}",
    "Tager backup af {0}": "Backing up {0}", "Gendanner {0}": "Restoring {0}", "Arbejder på {0}": "Working on {0}",
    "Installationen mislykkedes": "The installation failed", "Ændringen mislykkedes": "The change failed",
    "Opdateringen mislykkedes": "The update failed", "Backuppen mislykkedes": "The backup failed",
    "Gendannelsen mislykkedes": "The restore failed", "Opgaven mislykkedes": "The task failed",
    "Installation af {0}": "Installation of {0}", "Ændring af {0}": "Change to {0}", "Opdatering af {0}": "Update of {0}",
    "Backup af {0}": "Backup of {0}", "Gendannelse af {0}": "Restore of {0}",
    "Passer dine apps": "Caring for your apps", "Ser efter nye udgaver": "Looking for new versions",
    "Plejen blev ikke færdig": "Automatic care did not finish", "Der blev ikke set efter nye udgaver": "New versions were not looked for",
    "Automatisk pleje": "Automatic care", "Søgning efter nye udgaver": "Search for new versions",
    "Formaterer en disk": "Formatting a disk",
    "Henter helbredstjek": "Fetching the health check",
    "Kopierer filer": "Copying files",
    "Flytter filer": "Moving files",
    "Sletter filer": "Deleting files",
    "Retter rettigheder": "Fixing permissions",
    "Tømmer papirkurven": "Emptying the trash",
    "Formateringen mislykkedes": "The formatting failed",
    "Helbredstjekket blev ikke hentet": "The health check was not fetched",
    "Kopieringen mislykkedes": "The copying failed",
    "Flytningen mislykkedes": "The move failed",
    "Sletningen mislykkedes": "The deletion failed",
    "Rettighederne blev ikke rettet": "The permissions were not fixed",
    "Papirkurven blev ikke tømt": "The trash was not emptied",
    "Formatering af en disk": "Formatting of a disk",
    "Installation af helbredstjek": "Installation of the health check",
    "Kopiering af filer": "Copying of files",
    "Flytning af filer": "Moving of files",
    "Sletning af filer": "Deletion of files",
    "Rettigheder på en delt mappe": "Permissions on a shared folder",
    "Tømning af papirkurven": "Emptying of the trash",
    "Henter helbredstjek til diskene": "Fetching the health check for the disks",
    "Helbredstjekket kunne ikke hentes": "The health check could not be fetched",
    "Helbredstjekket blev ikke hentet, fordi det ville fjerne andre programmer.": "The health check was not fetched, because that would remove other programs.",
    "Hentningen af helbredstjekket blev afbrudt. Det hentes igen, næste gang et drev tages i brug.": "Fetching the health check was interrupted. It is fetched again the next time a drive is taken into use.",
    "Navnet bruges af Kiosk Warden selv. Vælg et andet navn.": "Kiosk Warden uses that name itself. Choose another name.",
    "Venter på tur": "Waiting its turn", "Går i gang…": "Starting…", "Den gamle udgave kører videre.": "The old version keeps running.",
    "Log for {0}": "Log for {0}", "Vis log": "Show log", "Luk besked": "Dismiss",
    "Handlingen tager ingen værdi.": "This action takes no value.",
    "Værdien skal være et helt tal fra 0 til 100.": "The value must be a whole number from 0 to 100.",
    "Zoom skal være 50, 75, 90, 100, 110, 125, 150, 175 eller 200.": "Zoom must be 50, 75, 90, 100, 110, 125, 150, 175 or 200.",
    "Adressen skal starte med http:// eller https:// og må ikke indeholde mellemrum, ' \" $ ` eller \\.": "The address must start with http:// or https:// and must not contain spaces, ' \" $ ` or \\.",
    "Vinduestilstanden skal være Kiosk, Fullscreen eller Windowed.": "The window mode must be Kiosk, Fullscreen or Windowed.",
    "Temaet skal være Dark, Light eller Auto.": "The theme must be Dark, Light or Auto.",
    "Ukendt handling.": "Unknown action.",
    "Skærmen kunne ikke tændes.": "The screen could not be turned on.",
    "Skærmen kunne ikke slukkes.": "The screen could not be turned off.",
    "Lysstyrken kunne ikke ændres.": "The brightness could not be changed.",
    "Maskinen har ingen lydudgang.": "This machine has no audio output.",
    "Lydstyrken kunne ikke ændres.": "The volume could not be changed.",
    "Mikrofonen kunne ikke justeres.": "The microphone could not be adjusted.",
    "Maskinen har intet skærmtastatur.": "This machine has no on-screen keyboard.",
    "Tastaturet kunne ikke vises.": "The keyboard could not be shown.",
    "Tastaturet kunne ikke skjules.": "The keyboard could not be hidden.",
    "Tænd skærmen, før zoom ændres.": "Turn the screen on before changing the zoom.",
    "Zoom kunne ikke ændres.": "The zoom could not be changed.",
    "Adressen hører ikke til nogen kioskprofil.": "The address does not belong to a kiosk profile.",
    "Siden kunne ikke skiftes.": "The page could not be changed.",
    "Vinduestilstanden kunne ikke ændres.": "The window mode could not be changed.",
    "Temaet kunne ikke ændres.": "The theme could not be changed.",
    "Siden kunne ikke genindlæses.": "The page could not be reloaded.",
    "Skærmen kan ikke styres fra webfladen på denne maskine.": "The screen cannot be controlled from the web interface on this machine.",
    "Maskinen svarede ikke i tide.": "The machine did not answer in time.",
    "Skærmen er slukket.": "The screen is off.", "Skærmbilledet kan ikke hentes lige nu.": "The screen picture cannot be fetched right now.",
}
