"""The Glass style ("Glas"): the same blue glass look as Dantherm Control, next to Command and Aurora.

Every CSS rule is bound to html[data-skin="glass"], so the other styles are never touched.
"""

GLASS_CSS = r"""/* ---------- Udseendet Glas: samme blå glas og mørkegrå form som Dantherm Control ----------
   Alt er bundet til html[data-skin="glass"], så Command og Aurora aldrig rammes. */
:root[data-skin="glass"] {
  --r-xs: 8px; --r-sm: 12px; --r-md: 16px; --r-lg: 22px; --r-xl: 28px; --r-default: var(--r-lg); --r-btn: 14px; --r-badge: 999px;
  --gl-ease-out: cubic-bezier(.22,.8,.24,1); --gl-spring: cubic-bezier(.32,1.28,.42,1);
  --gl-white: #434b5c; --gl-ink: #fff; --gl-ink-soft: #e3e9f4; --gl-active-ico: #a9c8ff;
  --gl-gloss3d: linear-gradient(180deg, rgb(255 255 255 / 25%), rgb(255 255 255 / 7%) 42%, rgb(0 0 0 / 4%) 58%, rgb(0 0 0 / 26%)); --gl-bevel: inset 0 1px 0 rgb(255 255 255 / 38%), inset 0 -1px 1px rgb(0 0 0 / 42%); --gl-soft: rgb(255 255 255 / 88%); --gl-amber: #ffc24b;
  --gl-pill: rgb(255 255 255 / 11%); --gl-pill-hover: rgb(255 255 255 / 20%); --gl-pill-edge: rgb(255 255 255 / 17%);
  --gl-accent-a: #4a86ff; --gl-accent-b: #1d55cf; --gl-accent-glow: rgb(29 85 207 / 60%);
  --fd-logo-a: #4a86ff; --fd-logo-b: #1d55cf;
}
/* Mørkt */
:root[data-skin="glass"][data-theme="dark"] {
  --body: #070b18;
  --gl-backdrop: radial-gradient(min(1100px, 150vw) 760px at 4% -12%, rgb(47 106 214 / 42%), transparent 68%), radial-gradient(min(900px, 90vw) 700px at 104% 4%, rgb(62 70 190 / 24%), transparent 66%), radial-gradient(900px 620px at 60% 112%, rgb(14 80 120 / 20%), transparent 70%), linear-gradient(#0a1330, #070b18 70%);
  --fd-card: rgb(146 178 255 / 8%); --fd-side: #0d1530; --fd-border: rgb(168 194 255 / 15%); --fd-chip: rgb(168 194 255 / 11%); --fd-tile: rgb(168 194 255 / 7%);
  --fd-shadow: 0 18px 40px -24px rgb(0 0 0 / 70%), inset 0 1px 0 rgb(214 228 255 / 9%);
  --text: #d6deef; --bright: #fff; --dimmed: #a3b1d0; --placeholder: #8796b8;
  --default: #16213f; --default-hover: #1f2d54; --default-color: #f1f5ff; --default-border: rgb(168 194 255 / 22%); --input: rgb(4 9 24 / 45%); --input-bd: rgb(168 194 255 / 24%);
  --tab-border: rgb(168 194 255 / 18%); --tab-hover: rgb(168 194 255 / 10%); --table-hover: rgb(168 194 255 / 8%); --switch-off: rgb(168 194 255 / 24%); --switch-off-bd: rgb(168 194 255 / 24%); --menu-bd: rgb(168 194 255 / 20%); --menu-hover: rgb(168 194 255 / 14%);
  --kbd-bg: rgb(168 194 255 / 12%); --kbd-bd: rgb(168 194 255 / 22%); --kbd-c: #d6deef;
  --sc-root: rgb(168 194 255 / 11%); --sc-ind: linear-gradient(180deg, #636e85, #4b5467 48%, #3b4354); --sc-ind-shadow: 0 5px 12px -3px rgb(0 0 0 / 60%), inset 0 1px 0 rgb(255 255 255 / 32%), inset 0 -1px 1px rgb(0 0 0 / 35%); --sc-label: #c3cee6; --sc-active: #fff;
  --primary: #6f9dff; --primary-hover: #8ab0ff; --primary-light: rgb(88 140 255 / 24%); --primary-light-hover: rgb(88 140 255 / 34%); --primary-lc: #dbe7ff;
  --fd-ok: #3ddc84; --fd-warn: #fbb03b; --fd-bad: #ff6b6b; --fd-off: #7f8db0;
  --gray-l: rgb(168 194 255 / 13%); --gray-lc: #e6ecfa; --red-l: rgb(255 92 92 / 22%); --red-lc: #ffd9d9; --orange-l: rgb(255 150 60 / 22%); --orange-lc: #ffe3c7; --yellow-l: rgb(255 200 60 / 20%); --yellow-lc: #fff0c2;
  --green-l: rgb(61 220 132 / 18%); --green-lc: #c9f7dc; --teal-l: rgb(45 212 191 / 18%); --teal-lc: #c4f5ec; --blue-l: rgb(88 140 255 / 24%); --blue-lc: #dbe7ff; --grape-l: rgb(217 119 255 / 18%); --grape-lc: #f1d9ff;
  --gl-panel: linear-gradient(176deg, rgb(37 88 182 / 94%), rgb(24 54 120 / 92%) 40%, rgb(11 18 42 / 94%) 78%); --gl-panel-edge: rgb(150 186 255 / 34%); --gl-panel-shadow: 0 26px 60px -22px rgb(0 0 0 / 80%); --gl-badge-ring: #14244c;
  --gl-bar: linear-gradient(100deg, rgb(37 84 170 / 94%), rgb(17 33 74 / 95%)); --gl-sheet: linear-gradient(rgb(30 72 150 / 97%), rgb(11 18 42 / 98%) 62%);
  --gl-line-strong: rgb(168 194 255 / 42%);
}
/* Lyst */
:root[data-skin="glass"][data-theme="light"] {
  --body: #e6edf9;
  --gl-backdrop: radial-gradient(min(1100px, 150vw) 760px at 4% -12%, rgb(74 134 255 / 30%), transparent 68%), radial-gradient(min(900px, 90vw) 700px at 104% 4%, rgb(150 140 255 / 22%), transparent 66%), radial-gradient(900px 620px at 60% 112%, rgb(80 190 230 / 18%), transparent 70%), linear-gradient(#dde8fb, #eef3fb 70%);
  --fd-card: rgb(255 255 255 / 74%); --fd-side: #f5f8fe; --fd-border: rgb(30 64 140 / 14%); --fd-chip: rgb(30 64 140 / 8%); --fd-tile: rgb(255 255 255 / 62%);
  --fd-shadow: 0 18px 40px -26px rgb(22 48 110 / 45%), inset 0 1px 0 rgb(255 255 255 / 85%);
  --text: #1b2742; --bright: #0c1730; --dimmed: #46536f; --placeholder: #67748f;
  --default: #fff; --default-hover: #f0f5ff; --default-color: #14213d; --default-border: rgb(30 64 140 / 22%); --input: rgb(255 255 255 / 90%); --input-bd: rgb(30 64 140 / 26%);
  --tab-border: rgb(30 64 140 / 16%); --tab-hover: rgb(30 64 140 / 7%); --table-hover: rgb(30 64 140 / 6%); --switch-off: #b4c1d9; --switch-off-bd: #b4c1d9; --menu-bd: rgb(30 64 140 / 16%); --menu-hover: rgb(30 64 140 / 9%);
  --kbd-bg: rgb(30 64 140 / 8%); --kbd-bd: rgb(30 64 140 / 18%); --kbd-c: #33415f;
  --sc-root: rgb(30 64 140 / 11%); --sc-ind: #fff; --sc-ind-shadow: 0 4px 12px -4px rgb(22 48 110 / 45%); --sc-label: #43516e; --sc-active: #10203f;
  --primary: #1f57cf; --primary-hover: #1846ad; --primary-light: rgb(45 108 240 / 15%); --primary-light-hover: rgb(45 108 240 / 24%); --primary-lc: #143f9b;
  --fd-ok: #12733a; --fd-warn: #b45309; --fd-bad: #c81e1e; --fd-off: #7d8aa5;
  --gray-l: rgb(30 64 140 / 9%); --gray-lc: #26334f; --red-l: #ffe0e0; --red-lc: #a81616; --orange-l: #ffe6cb; --orange-lc: #9a3f06; --yellow-l: #fff0bd; --yellow-lc: #7d4c00; --green-l: #d2f5dd; --green-lc: #146c34; --teal-l: #c9f5ea; --teal-lc: #0a6455; --blue-l: #d8e6ff; --blue-lc: #143f9b;
  --red-t: #c81e1e; --orange-t: #b04a08; --yellow-t: #8a5a00; --green-t: #12733a; --teal-t: #0c7a66; --blue-t: #1f57cf; --grape-t: #8b2fa3;
  --gl-panel: linear-gradient(176deg, rgb(33 84 190 / 96%), rgb(29 74 170 / 95%) 45%, rgb(20 47 112 / 96%)); --gl-panel-edge: rgb(255 255 255 / 60%); --gl-panel-shadow: 0 26px 50px -24px rgb(16 44 120 / 75%); --gl-badge-ring: #2350ab;
  --gl-bar: linear-gradient(100deg, rgb(37 90 196 / 95%), rgb(22 55 130 / 96%)); --gl-sheet: linear-gradient(rgb(36 90 196 / 98%), rgb(19 46 110 / 99%) 70%);
  --gl-line-strong: rgb(30 64 140 / 42%);
}

/* ---------- Rolig baggrund: én fast, stillestående flade bag alt ---------- */
:root[data-skin="glass"] { background: var(--body); }
:root[data-skin="glass"] body { background: transparent; }
:root[data-skin="glass"] body::before { content: ""; position: fixed; inset: 0; z-index: -1; background: var(--gl-backdrop); pointer-events: none; }

@media (prefers-reduced-transparency: reduce) {
  :root[data-skin="glass"][data-theme="dark"] { --fd-card: #131d3a; --fd-chip: #202c4e; --fd-tile: #19244a; --input: #0c142c; --gl-panel: linear-gradient(176deg, #2558b6, #183678 40%, #0b122a 78%); --gl-bar: #1c3f86; --gl-sheet: linear-gradient(#1e4896, #0b122a 62%); }
  :root[data-skin="glass"][data-theme="light"] { --fd-card: #fff; --fd-chip: #e2e9f5; --fd-tile: #f7f9fd; --input: #fff; --gl-panel: linear-gradient(176deg, #2154be, #1d4aaa 45%, #142f70); --gl-bar: #2353b3; --gl-sheet: linear-gradient(#245ac4, #132e6e 70%); }
}

/* ---------- Plads til menuen ---------- */
:root[data-skin="glass"] { --gl-gap: 12px; --gl-w: 316px; --gl-rail-w: 72px; --gl-strip: 54px; --gl-pad: 14px;
  --gl-left: calc(var(--gl-gap) + env(safe-area-inset-left)); --gl-now: var(--gl-w); }
:root[data-skin="glass"].nav-collapsed { --gl-now: var(--gl-rail-w); }
@media (max-width: 1180px) { :root[data-skin="glass"] { --gl-w: 292px; --gl-strip: 46px; } :root[data-skin="glass"] .gl-go { display: none; } :root[data-skin="glass"] .gl .gl-brand strong { font-size: 13px; } }
@media (max-width: 900px) { :root[data-skin="glass"] { --gl-now: var(--gl-rail-w); } }
:root[data-skin="glass"] .fd-navbar { display: none; }
.gl { display: none; }
/* Menuens placering og topmenuen hører til de klassiske stile. */
:root[data-skin="glass"] .look-nav { display: none; }

@media (min-width: 48.0625em) {
  :root[data-skin="glass"] .gl { display: block; }
  :root[data-skin="glass"][data-nav] .fd-main:not(.x) { padding: calc(88px + env(safe-area-inset-top)) 20px 32px calc(var(--gl-left) + var(--gl-now) + 20px); transition: padding-left .36s var(--gl-ease-out); }
  :root[data-skin="glass"] .fd-header { left: calc(var(--gl-left) + var(--gl-now) + 8px); height: calc(76px + env(safe-area-inset-top)); padding: env(safe-area-inset-top) 20px 0 12px; border-bottom: 0;
    background: none; -webkit-backdrop-filter: none; backdrop-filter: none; transition: left .36s var(--gl-ease-out); --gl-head-x: calc(var(--gl-left) + var(--gl-now) + 8px); }
  /* Sidens titel ligger i topbjælken. Pladsen til højre er til kioskens navn og tilstand. */
  :root[data-skin="glass"] .fd-head { position: fixed; z-index: 101; top: env(safe-area-inset-top); left: calc(var(--gl-left) + var(--gl-now) + 20px); right: 322px; height: 76px; margin: 0; flex-wrap: nowrap; align-items: center; gap: 16px;
    pointer-events: none; transition: left .36s var(--gl-ease-out); }
  :root[data-skin="glass"] .fd-head > div:first-child { min-width: 0; }
  :root[data-skin="glass"] .fd-head .aside { flex: none; flex-wrap: nowrap; margin-left: 4px; pointer-events: auto; }
  :root[data-skin="glass"] :is(.fd-title, .fd-sub) { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; pointer-events: auto; }
  :root[data-skin="glass"] .fd-title { font-size: 22px; line-height: 1.2; }
  :root[data-skin="glass"] .fd-sub { margin-top: 1px; font-size: 13px; line-height: 1.35; }
  /* Konto og udseende står i menuen, så de ikke skal stå to gange. */
  :root[data-skin="glass"] .fd-header > .fd-menu { display: none; }
  :root[data-skin="glass"] .fd-header .ctx { max-width: 190px; }
  :root[data-skin="glass"] .fd-header .ctx .dim { display: none; }
  :root[data-skin="glass"] .search-open .fd-head, :root[data-skin="glass"].search-open .fd-head { opacity: .35; pointer-events: none; }
  :root[data-skin="glass"] html { scroll-padding-top: 92px; }
}
@media (min-width: 48.0625em) and (max-width: 1140px) {
  :root[data-skin="glass"] .fd-sub { display: none; }
  :root[data-skin="glass"] .fd-header .ctx { display: none !important; }
  :root[data-skin="glass"] .fd-head { right: 160px; }
}
:root[data-skin="glass"] { scroll-padding-top: 92px; }
:root[data-skin="glass"] body:not(:has(.fd-header)) .fd-main.fd-main.fd-main { padding: 32px 16px; }

/* Topbjælken maler det samme stykke baggrund, som ligger bag den, og indholdet toner ud under den. */
:root[data-skin="glass"] .fd-header::before { content: ""; position: absolute; inset: 0; z-index: -1; background: var(--gl-backdrop), var(--body); background-size: 100vw 100vh; background-position: calc(-1 * var(--gl-head-x, 0px)) 0; pointer-events: none;
  -webkit-mask: linear-gradient(#000 72%, transparent); mask: linear-gradient(#000 72%, transparent); }

/* ---------- Panelet ---------- */
:root[data-skin="glass"] .gl { position: fixed; z-index: 110; left: var(--gl-left); top: calc(var(--gl-gap) + env(safe-area-inset-top)); bottom: calc(var(--gl-gap) + env(safe-area-inset-bottom));
  width: var(--gl-w); color: #fff; font-family: var(--font); transition: width .36s var(--gl-ease-out); }
:root[data-skin="glass"] .gl[data-rail] { width: var(--gl-rail-w); }
:root[data-skin="glass"] .gl-glass { position: absolute; inset: 0; border-radius: 36px; background: var(--gl-panel); border: 1px solid var(--gl-panel-edge); box-shadow: var(--gl-panel-shadow), inset 0 1px 0 rgb(255 255 255 / 28%), inset 0 0 0 1px rgb(255 255 255 / 5%); pointer-events: none; }
/* Kun når menuen ligger oven på siden, er der noget bag den at sløre. Ellers spares sløringen (vægskærmen ruller roligere). */
:root[data-skin="glass"] .gl[data-peek] .gl-glass { -webkit-backdrop-filter: blur(22px) saturate(1.3); backdrop-filter: blur(22px) saturate(1.3); }
:root[data-skin="glass"] .gl-col { position: absolute; inset: 0 calc(var(--gl-strip) + 5px) 0 0; display: flex; flex-direction: column; min-width: 0; transition: right .36s var(--gl-ease-out); }
:root[data-skin="glass"] .gl[data-rail] .gl-col { right: 0; }
:root[data-skin="glass"] .gl-label { min-width: 0; flex: 1 1 auto; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; opacity: 1; transition: opacity .22s ease .1s; }
:root[data-skin="glass"] .gl[data-rail] .gl-label { opacity: 0; transition-delay: 0s; transition-duration: .12s; }
:root[data-skin="glass"] .gl-ico { flex: 0 0 44px; height: 44px; display: grid; place-items: center; }
:root[data-skin="glass"] .gl :is(a, button) { -webkit-tap-highlight-color: transparent; }
:root[data-skin="glass"] .gl :is(a, button):focus-visible { outline: 2px solid #fff; outline-offset: 2px; }
:root[data-skin="glass"] .gl button { font-family: inherit; cursor: pointer; }
:root[data-skin="glass"] .gl-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
:root[data-skin="glass"] .gl-round { width: 44px; height: 44px; flex: 0 0 44px; display: grid; place-items: center; padding: 0; border: 1px solid var(--gl-pill-edge); border-radius: 50%; background: var(--gl-pill); color: #fff; box-shadow: inset 0 1px 0 rgb(255 255 255 / 16%);
  transition: background .16s ease; }
:root[data-skin="glass"] .gl-round:hover { background: var(--gl-pill-hover); }

/* ---------- Den hvide skinne ---------- */
:root[data-skin="glass"] .gl-strip { position: absolute; z-index: 1; top: 6px; right: 6px; bottom: 6px; width: var(--gl-strip); border-radius: 30px; background: linear-gradient(90deg, var(--gl-white) 18%, #566074 62%, #4a5365 84%, #343b4a); box-shadow: inset -1px 0 0 rgb(0 0 0 / 28%), inset 0 1px 0 rgb(255 255 255 / 22%), inset 0 -1px 0 rgb(0 0 0 / 30%); color: var(--gl-ink); overflow: hidden;
  display: flex; flex-direction: column; align-items: center; justify-content: space-between; padding: 8px 0 20px; transition: opacity .2s ease .1s, transform .36s var(--gl-ease-out); }
:root[data-skin="glass"] .gl[data-rail] .gl-strip { opacity: 0; visibility: hidden; transform: scaleX(.2); transform-origin: right; transition: opacity .1s ease, transform .36s var(--gl-ease-out), visibility 0s .2s; }
:root[data-skin="glass"] .gl-quick { width: min(44px, 100% - 4px); height: auto; aspect-ratio: 1; flex: none; display: grid; place-items: center; padding: 0; border: 0; border-radius: 50%; background: radial-gradient(circle at 34% 24%, #86b1ff, var(--gl-accent-a) 34%, var(--gl-accent-b) 82%); color: #fff; box-shadow: 0 8px 16px -6px var(--gl-accent-glow), inset 0 1px 0 rgb(255 255 255 / 30%); transition: filter .16s ease; }
:root[data-skin="glass"] .gl-quick:hover { filter: brightness(1.1); }
:root[data-skin="glass"] .gl .gl-quick:focus-visible { outline-color: var(--gl-ink); }
:root[data-skin="glass"] .gl-quick[data-busy] svg { animation: gl-turn .6s var(--gl-ease-out) 1; }
@keyframes gl-turn { to { transform: rotate(360deg); } }
:root[data-skin="glass"] .gl-section { writing-mode: vertical-rl; transform: rotate(180deg); max-height: 46%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--gl-ink-soft); font-size: 11px; font-weight: 700; letter-spacing: .2em; text-transform: uppercase; animation: gl-in .4s var(--gl-ease-out); }
@keyframes gl-in { from { opacity: 0; translate: 0 8px; } }

/* ---------- Top: mærke og søg ---------- */
:root[data-skin="glass"] .gl-brand { display: flex; align-items: center; gap: 4px; padding: 14px 8px 10px var(--gl-pad); }
:root[data-skin="glass"] .gl-brand-link { flex: 1 1 auto; min-width: 0; min-height: 44px; display: flex; align-items: center; gap: 10px; color: #fff; text-decoration: none; border-radius: 22px; }
:root[data-skin="glass"] .gl .fd-logo { width: 44px !important; height: 44px !important; flex: 0 0 44px; border-radius: 50%; border: 1px solid rgb(255 255 255 / 34%); background: radial-gradient(circle at 32% 24%, rgb(255 255 255 / 55%), rgb(255 255 255 / 10%) 62%); color: #fff; box-shadow: inset 0 1px 0 rgb(255 255 255 / 40%), 0 6px 14px -6px rgb(0 0 0 / 45%); display: grid; place-items: center; }
:root[data-skin="glass"] .gl-brand strong, :root[data-skin="glass"] .gl-brand small { display: block; overflow: hidden; text-overflow: ellipsis; }
:root[data-skin="glass"] .gl-brand strong { font-size: 14px; font-weight: 700; line-height: 1.25; letter-spacing: -.01em; }
:root[data-skin="glass"] .gl-brand small { color: var(--gl-soft); font-size: 11.5px; line-height: 1.35; }
:root[data-skin="glass"] .gl[data-rail] .gl-brand { flex-direction: column; align-items: flex-start; padding-right: 0; padding-bottom: 8px; gap: 8px; }
:root[data-skin="glass"] .gl[data-rail] .gl-brand-link { flex: none; width: 44px; overflow: hidden; }
:root[data-skin="glass"] .gl-toggle { animation: gl-fade .3s ease; }
@keyframes gl-fade { from { opacity: 0; } }
:root[data-skin="glass"] .gl-search { padding: 0 12px 0 var(--gl-pad); }
:root[data-skin="glass"] .gl-search button { width: 100%; height: 44px; display: flex; align-items: center; gap: 2px; padding: 0 10px 0 0; border: 1px solid var(--gl-pill-edge); border-radius: 22px; background: rgb(255 255 255 / 9%); color: var(--gl-soft); font-size: 13.5px; text-align: left; overflow: hidden; box-shadow: inset 0 1px 3px rgb(0 0 0 / 18%); transition: background .16s ease; }
:root[data-skin="glass"] .gl-search button:hover { background: var(--gl-pill-hover); color: #fff; }
:root[data-skin="glass"] .gl-search .gl-ico { flex-basis: 42px; }
:root[data-skin="glass"] .gl-search kbd { flex: none; margin: 0; padding: 2px 7px; border: 0; border-radius: 8px; background: rgb(255 255 255 / 15%); color: #fff; font: 600 10.5px/1.5 var(--font); }
:root[data-skin="glass"] .gl[data-rail] .gl-search { padding-right: var(--gl-pad); }
:root[data-skin="glass"] .gl[data-rail] .gl-search button { padding: 0; }
:root[data-skin="glass"] .gl[data-rail] .gl-search kbd { display: none; }

/* ---------- Punkterne ---------- */
:root[data-skin="glass"] .gl-scroll { position: relative; flex: 1 1 auto; min-height: 0; margin-right: -1px; overflow: hidden auto; overscroll-behavior: contain; scrollbar-width: none;
  -webkit-mask: linear-gradient(transparent, #000 12px, #000 calc(100% - 12px), transparent); mask: linear-gradient(transparent, #000 12px, #000 calc(100% - 12px), transparent); }
:root[data-skin="glass"] .gl-scroll::-webkit-scrollbar { display: none; }
:root[data-skin="glass"] .gl-item, :root[data-skin="glass"] .gl-head { scroll-margin: 34px; }
:root[data-skin="glass"] .gl-list { position: relative; display: flex; flex-direction: column; gap: 5px; padding: 26px 0 26px var(--gl-pad); }
:root[data-skin="glass"] .gl-item { position: relative; z-index: 1; flex: none; width: calc(100% - 12px); height: 44px; display: flex; align-items: center; padding-right: 10px; border: 1px solid transparent; border-radius: 22px; color: rgb(255 255 255 / 94%); font-size: 14px; font-weight: 500; text-decoration: none; overflow: hidden;
  scale: var(--gl-m, 1); transition: color .16s ease .04s, background .16s ease, border-color .16s ease, scale .14s ease-out, width .36s var(--gl-ease-out); }
:root[data-skin="glass"] .gl-item .gl-ico { margin-left: -1px; flex-basis: 43px; }
:root[data-skin="glass"] .gl-item:not([data-plain]), :root[data-skin="glass"] .gl[data-rail] .gl-item { background: var(--gl-pill); border-color: var(--gl-pill-edge); box-shadow: inset 0 1px 0 rgb(255 255 255 / 13%); }
:root[data-skin="glass"] .gl-item:hover { background: var(--gl-pill-hover); color: #fff; }
:root[data-skin="glass"] .gl .gl-item[data-active] { background: transparent; border-color: transparent; box-shadow: none; color: var(--gl-ink); font-weight: 650; transition: color .18s ease .14s, scale .14s ease-out, width .36s var(--gl-ease-out); }
:root[data-skin="glass"] .gl .gl-item[data-active] .gl-ico { color: var(--gl-active-ico); }
:root[data-skin="glass"] .gl[data-rail] .gl-item { width: 44px; padding: 0; overflow: visible; }
:root[data-skin="glass"] .gl .gl-item:focus-visible { outline-offset: -3px; }
:root[data-skin="glass"] .gl .gl-item[data-active]:focus-visible { outline-color: var(--gl-active-ico); }
:root[data-skin="glass"] .gl[data-rail] .gl-item .gl-label { position: absolute; width: 1px; height: 1px; clip-path: inset(50%); }
:root[data-skin="glass"] .gl-badge { flex: none; min-width: 20px; height: 20px; padding: 0 6px; display: grid; place-items: center; border-radius: 10px; background: var(--gl-amber); color: #2b1600; font-size: 11.5px; font-weight: 700; font-variant-numeric: tabular-nums; }
:root[data-skin="glass"] .gl[data-rail] .gl-item .gl-badge { position: absolute; top: -2px; right: -3px; min-width: 14px; width: 14px; height: 14px; padding: 0; border: 2px solid var(--gl-badge-ring); font-size: 0; }

:root[data-skin="glass"] .gl-group { display: flex; flex-direction: column; }
:root[data-skin="glass"] .gl-head { position: relative; z-index: 1; width: calc(100% - 12px); height: 44px; display: flex; align-items: center; padding: 0 12px 0 0; border: 1px solid var(--gl-pill-edge); border-radius: 22px; background: var(--gl-pill); box-shadow: inset 0 1px 0 rgb(255 255 255 / 13%); color: rgb(255 255 255 / 94%); font: 500 14px/1.2 var(--font); text-align: left; transition: height .3s var(--gl-ease-out), color .16s, background .16s; }
:root[data-skin="glass"] .gl-head .gl-ico { margin-left: -1px; flex: 0 0 43px; }
:root[data-skin="glass"] .gl-group:not([data-closed]) .gl-head { margin-bottom: 4px; }
:root[data-skin="glass"] .gl:not([data-rail]) .gl-fold .gl-label { padding-left: 2px; }
:root[data-skin="glass"] .gl-head > span:first-of-type { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
:root[data-skin="glass"] .gl-head svg { flex: none; transition: rotate .3s var(--gl-ease-out); }
:root[data-skin="glass"] .gl-group[data-closed] .gl-head svg { rotate: -90deg; }
:root[data-skin="glass"] .gl-head:hover { color: #fff; background: var(--gl-pill-hover); }
:root[data-skin="glass"] .gl .gl-head[data-active] { background: transparent; border-color: transparent; box-shadow: none; color: var(--gl-ink); font-weight: 650; }
:root[data-skin="glass"] .gl .gl-head[data-active] .gl-ico { color: var(--gl-active-ico); }
:root[data-skin="glass"] .gl .gl-head[data-active]:focus-visible { outline-color: var(--gl-active-ico); outline-offset: -3px; }
:root[data-skin="glass"] .gl[data-rail] .gl-head { height: 17px; margin: 0; padding: 0; border-color: transparent; background: none; box-shadow: none; cursor: default; }
:root[data-skin="glass"] .gl[data-rail] .gl-head > * { opacity: 0; }
:root[data-skin="glass"] .gl-head::after { content: ""; position: absolute; left: 10px; top: 50%; width: 24px; height: 2px; border-radius: 1px; background: rgb(255 255 255 / 26%); opacity: 0; transition: opacity .2s; }
:root[data-skin="glass"] .gl[data-rail] .gl-head::after { opacity: 1; }
:root[data-skin="glass"] .gl-fold { display: grid; grid-template-rows: 1fr; transition: grid-template-rows .3s var(--gl-ease-out); }
:root[data-skin="glass"] .gl-fold > div { min-height: 0; display: flex; flex-direction: column; gap: 3px; overflow: hidden; }
:root[data-skin="glass"] .gl[data-rail] .gl-fold > div { gap: 5px; overflow: visible; }
:root[data-skin="glass"] .gl-group[data-closed] .gl-fold { grid-template-rows: 0fr; }
:root[data-skin="glass"] .gl-group[data-closed] .gl-fold > div { visibility: hidden; transition: visibility 0s .3s; }

/* ---------- Den grå form: pille til venstre, hule hjørner ind i skinnen ---------- */
:root[data-skin="glass"] .gl-anchor { position: absolute; top: 0; left: var(--gl-pad); right: 0; height: 0; }
:root[data-skin="glass"] .gl-shape { position: absolute; left: 0; right: 0; border-radius: 22px 0 0 22px; background: var(--gl-white); scale: var(--gl-m, 1); filter: drop-shadow(0 5px 6px rgb(0 0 0 / 38%)); transition: scale .14s ease-out, right .36s var(--gl-ease-out), border-radius .3s ease; }
/* Lys foroven og skygge forneden, så formen ser hvælvet ud. Toner ud mod skinnen, så overgangen er glat. */
:root[data-skin="glass"] .gl-shape > b { position: absolute; inset: 0; border-radius: inherit; background: var(--gl-gloss3d); box-shadow: var(--gl-bevel); -webkit-mask-image: linear-gradient(90deg, #000 34%, rgb(0 0 0 / 55%) 62%, transparent 88%); mask-image: linear-gradient(90deg, #000 34%, rgb(0 0 0 / 55%) 62%, transparent 88%); }
:root[data-skin="glass"] .gl[data-rail] .gl-shape > b { -webkit-mask-image: none; mask-image: none; }
:root[data-skin="glass"] .gl-shape[hidden] { display: none; }
/* Kanten i bevægelsens retning løber lidt forrest, den anden kommer fjedrende efter. */
:root[data-skin="glass"] .gl-shape[data-move="down"] { transition: bottom .36s var(--gl-spring), top .44s var(--gl-spring), scale .14s ease-out, right .36s var(--gl-ease-out), border-radius .3s ease; }
:root[data-skin="glass"] .gl-shape[data-move="up"] { transition: top .36s var(--gl-spring), bottom .44s var(--gl-spring), scale .14s ease-out, right .36s var(--gl-ease-out), border-radius .3s ease; }
:root[data-skin="glass"] .gl-shape::before, :root[data-skin="glass"] .gl-shape::after { content: ""; position: absolute; right: 0; width: 44px; height: 44px; background: var(--gl-white); pointer-events: none; transition: opacity .12s ease .2s; }
:root[data-skin="glass"] .gl-shape::before { bottom: calc(100% - .5px); -webkit-mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 44 44' preserveAspectRatio='none'%3E%3Cpath d='M44 0C43 25 30 43 0 44H44Z'/%3E%3C/svg%3E") 0 0 / 100% 100% no-repeat; mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 44 44' preserveAspectRatio='none'%3E%3Cpath d='M44 0C43 25 30 43 0 44H44Z'/%3E%3C/svg%3E") 0 0 / 100% 100% no-repeat; }
:root[data-skin="glass"] .gl-shape::after { top: calc(100% - .5px); -webkit-mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 44 44' preserveAspectRatio='none'%3E%3Cpath d='M44 44C43 19 30 1 0 0H44Z'/%3E%3C/svg%3E") 0 0 / 100% 100% no-repeat; mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 44 44' preserveAspectRatio='none'%3E%3Cpath d='M44 44C43 19 30 1 0 0H44Z'/%3E%3C/svg%3E") 0 0 / 100% 100% no-repeat; }
:root[data-skin="glass"] .gl-shape > i { position: absolute; left: -10px; top: 50%; width: 5px; height: 5px; margin-top: -2.5px; border-radius: 50%; background: #fff; opacity: 0; transition: opacity .2s; }
:root[data-skin="glass"] .gl[data-rail] .gl-shape { right: calc(100% - 44px); border-radius: 22px; }
:root[data-skin="glass"] .gl[data-rail] .gl-shape::before, :root[data-skin="glass"] .gl[data-rail] .gl-shape::after { opacity: 0; transition-delay: 0s; transition-duration: .05s; }
:root[data-skin="glass"] .gl[data-rail] .gl-shape > i { opacity: 1; }

/* ---------- Bund: anlægget og brugeren ---------- */
:root[data-skin="glass"] .gl-bottom { flex: none; padding: 6px 10px 12px 10px; }
:root[data-skin="glass"] .gl-status { display: flex; align-items: center; gap: 10px; min-height: 60px; padding: 7px 8px 7px 7px; border: 1px solid var(--gl-pill-edge); border-radius: 24px; background: rgb(255 255 255 / 9%); color: #fff; text-decoration: none; box-shadow: inset 0 1px 0 rgb(255 255 255 / 12%); overflow: hidden; transition: background .16s; }
:root[data-skin="glass"] .gl-status:hover { background: var(--gl-pill-hover); }
:root[data-skin="glass"] .gl-status strong, :root[data-skin="glass"] .gl-status small, :root[data-skin="glass"] .gl-account strong, :root[data-skin="glass"] .gl-account small { display: block; overflow: hidden; text-overflow: ellipsis; line-height: 1.35; }
:root[data-skin="glass"] .gl-status strong, :root[data-skin="glass"] .gl-account strong { font-size: 13.5px; font-weight: 650; }
:root[data-skin="glass"] .gl-status small, :root[data-skin="glass"] .gl-account small { color: var(--gl-soft); font-size: 12px; }
:root[data-skin="glass"] .gl-status small i { display: inline-block; width: 7px; height: 7px; margin-right: 6px; border-radius: 50%; background: var(--gl-tone); }
:root[data-skin="glass"] .gl-status { --gl-tone: #4ade80; }
:root[data-skin="glass"] .gl-status[data-tone="warn"] { --gl-tone: #fbbf24; }
:root[data-skin="glass"] .gl-status[data-tone="bad"] { --gl-tone: #ff7d7d; border-color: rgb(255 125 125 / 60%); background: rgb(220 38 38 / 26%); }
:root[data-skin="glass"] .gl-status[data-tone="info"] { --gl-tone: var(--gl-amber); }
:root[data-skin="glass"] .gl-status[data-tone="bad"] small { color: #fff; }
:root[data-skin="glass"] .gl-go { flex: 0 0 30px; height: 30px; display: grid; place-items: center; border-radius: 50%; background: rgb(255 255 255 / 12%); color: #fff; }
:root[data-skin="glass"] .gl-status[data-tone="info"] .gl-go { background: var(--gl-amber); color: #2b1600; }
:root[data-skin="glass"] .gl-status[data-tone="bad"] .gl-go { background: #fff; color: #a11212; }
:root[data-skin="glass"] .gl-ring { position: relative; flex: 0 0 44px; width: 44px; height: 44px; display: grid; place-items: center; }
:root[data-skin="glass"] .gl-ring svg { position: absolute; inset: 0; }
:root[data-skin="glass"] .gl-ring circle { fill: none; stroke-width: 4; }
:root[data-skin="glass"] .gl-ring .track { stroke: rgb(255 255 255 / 20%); }
:root[data-skin="glass"] .gl-ring .value { stroke: var(--gl-tone); stroke-linecap: round; transition: stroke-dasharray .4s var(--gl-ease-out); }
:root[data-skin="glass"] .gl-ring b { position: relative; font-size: 15px; font-weight: 700; font-variant-numeric: tabular-nums; }
:root[data-skin="glass"] .gl[data-rail] .gl-status { padding: 3px; min-height: 52px; border-radius: 26px; gap: 0; }
:root[data-skin="glass"] .gl[data-rail] .gl-status .gl-go, :root[data-skin="glass"] .gl[data-rail] .gl-status .gl-label { display: none; }
:root[data-skin="glass"] .gl[data-rail] .gl-status[data-tone="info"]::after, :root[data-skin="glass"] .gl[data-rail] .gl-status[data-tone="warn"]::after { content: ""; position: absolute; width: 12px; height: 12px; margin: -36px 0 0 36px; border: 2px solid var(--gl-badge-ring); border-radius: 50%; background: var(--gl-tone); }
:root[data-skin="glass"] .gl-user { display: flex; align-items: center; gap: 4px; margin-top: 8px; padding: 8px 0 0 4px; border-top: 1px solid rgb(255 255 255 / 14%); }
:root[data-skin="glass"] .gl-menu { position: relative; display: flex; min-width: 0; }
:root[data-skin="glass"] .gl-menu:first-child { flex: 1 1 auto; }
:root[data-skin="glass"] .gl-account { width: 100%; min-width: 0; min-height: 48px; display: flex; align-items: center; gap: 10px; padding: 2px 6px 2px 2px; border: 0; border-radius: 24px; background: transparent; color: #fff; text-align: left; transition: background .16s; }
:root[data-skin="glass"] .gl-account:hover { background: var(--gl-pill); }
:root[data-skin="glass"] .gl-avatar { position: relative; flex: 0 0 44px; height: 44px; display: grid; place-items: center; border-radius: 50%; background: linear-gradient(150deg, #ffd9b8, #f59e62); color: #3a1a05; font-size: 14px; font-weight: 700; box-shadow: inset 0 1px 0 rgb(255 255 255 / 55%); }
:root[data-skin="glass"] .gl-avatar i { position: absolute; right: 0; bottom: 0; width: 13px; height: 13px; border: 2px solid var(--gl-badge-ring); border-radius: 50%; background: #fbbf24; }
:root[data-skin="glass"] .gl-avatar i[data-online] { background: #34d399; }
:root[data-skin="glass"] .gl[data-rail] .gl-user { flex-direction: column-reverse; padding-left: 0; }
:root[data-skin="glass"] .gl[data-rail] .gl-account { width: 48px; padding: 2px; }
:root[data-skin="glass"] .gl[data-rail] .gl-account .gl-label { display: none; }
:root[data-skin="glass"] .gl-drop { top: auto; left: 0; right: auto; bottom: calc(100% + 10px); min-width: 250px; z-index: 5; }
:root[data-skin="glass"] .gl-menu-look .gl-drop { left: auto; right: -54px; min-width: 286px; }
:root[data-skin="glass"] .gl[data-rail] .gl-drop { left: calc(100% + 18px); right: auto; bottom: 0; }

/* ---------- Navn ved siden af den smalle bjælke ---------- */
:root[data-skin="glass"] .gl-tip { position: absolute; left: calc(100% + 12px); translate: 0 -50%; padding: 7px 13px; border-radius: 14px; background: var(--gl-white); color: var(--gl-ink); font-size: 13px; font-weight: 600; white-space: nowrap; box-shadow: 0 10px 26px -8px rgb(0 0 0 / 45%); pointer-events: none; animation: gl-tip .16s ease-out; }
@keyframes gl-tip { from { opacity: 0; transform: translateX(-6px); } }

/* Lave skærme: lidt mindre luft, så listen får pladsen. */
@media (max-height: 760px) { :root[data-skin="glass"] .gl-brand { padding-top: 10px; padding-bottom: 6px; } :root[data-skin="glass"] .gl-list { padding-block: 24px 14px; } :root[data-skin="glass"] .gl-user { margin-top: 5px; padding-top: 5px; } :root[data-skin="glass"] .gl-bottom { padding-bottom: 8px; } :root[data-skin="glass"] .gl-status { min-height: 54px; padding-block: 4px; } }
@media (max-height: 480px) { :root[data-skin="glass"] .gl-search, :root[data-skin="glass"] .gl-status { display: none; } }

/* Appens egne knapregler (button { … }) skal ikke slå igennem i menuen. */
:root[data-skin="glass"] :where(.gl) button:where(:not([data-look])) { height: auto; min-height: 0; gap: 0; justify-content: flex-start; font-weight: 500; white-space: normal; }
:root[data-skin="glass"] :where(.gl) button:active { transform: none; }
:root[data-skin="glass"] .gl :is(.gl-round, .gl-quick) { justify-content: center; }
:root[data-skin="glass"] .gl svg.i { width: 19px; height: 19px; }
:root[data-skin="glass"] .gl .gl-go svg.i, :root[data-skin="glass"] .gl .gl-head > svg.i { width: 16px; height: 16px; }
:root[data-skin="glass"] .gl .fd-drop svg.i { width: 16px; height: 16px; }
:root[data-skin="glass"] .gl .fd-drop svg.chk.off { visibility: hidden; }
:root[data-skin="glass"] .gl .fd-drop { color: var(--text); }
:root[data-skin="glass"] .gl .fd-drop :is(a, button):focus-visible { outline-color: var(--primary); outline-offset: -2px; }
:root[data-skin="glass"] .gl-go svg { rotate: -90deg; }
:root[data-skin="glass"] .gl-toggle svg { transition: rotate .3s var(--gl-ease-out); }
:root[data-skin="glass"] .gl[data-rail] .gl-toggle svg { rotate: 180deg; }
:root[data-skin="glass"] .gl-tip[hidden] { display: none; }

/* ---------- Søgningen (åbnes fra menuen eller med Ctrl K) ---------- */
@media (min-width: 48.0625em) {
  :root[data-skin="glass"] .fd-search { display: none; position: absolute; left: 50%; top: 84px; width: min(560px, calc(100% - 32px)); height: 56px; padding: 0 20px; border-radius: 28px; translate: -50% 0; flex: none; background: var(--default); border-color: var(--gl-line-strong); box-shadow: 0 30px 80px -20px rgb(0 0 0 / 60%), 0 0 0 200vmax rgb(6 11 28 / 45%); }
  :root[data-skin="glass"].search-open .fd-search { display: flex; }
  :root[data-skin="glass"] .fd-search input { font-size: 16px; min-height: 0; }
  :root[data-skin="glass"] .fd-search .fd-drop { top: 64px; width: 100%; }
}
:root[data-skin="glass"] .fd-search svg.i { color: var(--dimmed); }
:root[data-skin="glass"] .fd-search .fd-drop a[data-hit] { background: var(--primary-light); color: var(--primary-lc); }
:root[data-skin="glass"] .fd-search .fd-drop a[data-hit] :is(small, svg.i) { color: inherit; }
@media (max-width: 48em) { :root[data-skin="glass"].search-open .fd-search { height: 48px; border-radius: 24px; border-color: var(--gl-line-strong); } }

/* ---------- Fælles byggeklodser ---------- */
:root[data-skin="glass"] { --gl-on: linear-gradient(180deg, #636e85, #4b5467 48%, #3b4354); --gl-fill: linear-gradient(170deg, #3069e6, #1c4fc4); --gl-fill-hover: linear-gradient(170deg, #3b74f0, #2358d2); --gl-danger: #c92f2f; --gl-tabs: inset 0 1px 2px rgb(0 0 0 / 22%);
  --shadow-md: 0 30px 70px -20px rgb(0 0 0 / 55%), 0 8px 20px -10px rgb(0 0 0 / 35%);
  scrollbar-width: thin; scrollbar-color: color-mix(in srgb, var(--primary) 45%, transparent) transparent; }
:root[data-skin="glass"][data-theme="light"] { --gl-tabs: inset 0 1px 2px rgb(22 48 110 / 12%); --shadow-md: 0 30px 60px -24px rgb(22 48 110 / 45%), 0 8px 20px -12px rgb(22 48 110 / 30%); }
:root[data-skin="glass"] :is(.fd-main, .fd-header, .fd-drop, .fd-sheet) :is(a, button, input, select, textarea, summary, [tabindex]):focus-visible { outline: 2px solid var(--primary); outline-offset: 2px; }
:root[data-skin="glass"] .fd-header .fd-search input:focus-visible { outline: 0; }
:root[data-skin="glass"] .fd-search:focus-within { border-color: var(--primary); }

/* Kort: halvgennemsigtig flade med lys overkant, uden sløring */
:root[data-skin="glass"] :is(.paper, fieldset, .version-card, .kg-panel, .vnc-empty) { border-radius: var(--r-lg); border-color: var(--fd-border); background: var(--fd-card); box-shadow: var(--fd-shadow); }
:root[data-skin="glass"] fieldset { padding: 20px; }
:root[data-skin="glass"] legend { color: var(--bright); }
:root[data-skin="glass"] .fd-main fieldset fieldset { margin-top: 14px; padding: 16px; border-radius: var(--r-md); background: var(--fd-tile); box-shadow: none; }
:root[data-skin="glass"] :is(.tile, .release-notes) { border-radius: var(--r-md); background: var(--fd-tile); border-color: var(--fd-border); }
:root[data-skin="glass"] .tile { padding: 12px 14px; }
:root[data-skin="glass"] .tile > span { hyphens: auto; -webkit-hyphens: auto; overflow-wrap: anywhere; }
:root[data-skin="glass"] .fd-main .btn.sm { padding-inline: 16px; }
:root[data-skin="glass"] .fd-search kbd { padding: 3px 8px; border-bottom-width: 1px; border-radius: 8px; font: 600 11px/1.5 var(--font); }
@media (max-width: 1180px) { :root[data-skin="glass"] .tab-cols { grid-template-columns: minmax(0, 1fr); } }
@media (min-width: 48.0625em) and (max-width: 1180px) { :root[data-skin="glass"] .kpis { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (pointer: coarse) { :root[data-skin="glass"] .seg button, :root[data-skin="glass"] .kg-more summary { min-height: 44px; line-height: 1.55; } :root[data-skin="glass"] .kg-more summary { line-height: 44px; } }
:root[data-skin="glass"] .kpi { padding: 16px 18px; }
:root[data-skin="glass"] :is(.kpi .val, .version-card strong, .tile > strong, .kv-grid .v) { color: var(--bright); }
:root[data-skin="glass"] .kpi .val.err { color: var(--red-t); }
:root[data-skin="glass"] .kpi .val.warn { color: var(--orange-t); }
:root[data-skin="glass"] .version-card { padding: 16px 18px; }
:root[data-skin="glass"] .fd-kpi-hero { background: radial-gradient(130% 160% at 0 0, rgb(255 255 255 / 8%), transparent 55%), linear-gradient(150deg, #255cd6, #16409f) !important; border: 1px solid rgb(255 255 255 / 22%) !important; box-shadow: 0 18px 36px -20px rgb(29 85 207 / 85%), inset 0 1px 0 rgb(255 255 255 / 34%); }
:root[data-skin="glass"] .fd-kpi-hero .val { color: #fff; }
:root[data-skin="glass"] .fd-kpi-hero :is(.lbl, .sub) { color: #fff; }
:root[data-skin="glass"] .fd-minibar { height: 6px; border-radius: 6px; }
:root[data-skin="glass"] .kv-grid > div { padding: 14px 18px; }

/* Topbjælken */
:root[data-skin="glass"] .fd-header .ctx { border-radius: 999px; background: var(--fd-card); border-color: var(--fd-border); box-shadow: inset 0 1px 0 rgb(255 255 255 / 10%); }
:root[data-skin="glass"] .fd-header .fd-icon-btn { border-radius: 50%; background: var(--fd-card); border-color: var(--fd-border); }
:root[data-skin="glass"] .fd-activity.ok { color: var(--green-lc); background: var(--green-l); }
:root[data-skin="glass"] .fd-activity.warn { color: var(--orange-lc); background: var(--orange-l); }
:root[data-skin="glass"] .fd-activity.bad { color: var(--red-lc); background: var(--red-l); }
:root[data-skin="glass"] .fd-avatar { background: linear-gradient(150deg, #ffd9b8, #f59e62); color: #3a1a05; box-shadow: inset 0 1px 0 rgb(255 255 255 / 55%); }

/* Rullemenuer: tæt glas */
:root[data-skin="glass"] .fd-drop { padding: 8px; border: 1px solid var(--gl-line-strong); border-radius: 22px; background: var(--default); box-shadow: var(--shadow-md), inset 0 1px 0 rgb(255 255 255 / 12%); }
:root[data-skin="glass"] .fd-drop :is(a, button) { min-height: 44px; border-radius: 14px; padding: 8px 12px; color: var(--text); }
:root[data-skin="glass"] .fd-drop :is(a, button):hover { background: var(--menu-hover); }
:root[data-skin="glass"] .fd-drop a.danger { color: var(--red-t); }
:root[data-skin="glass"] .fd-drop button[aria-pressed="true"] { background: var(--primary-light); color: var(--primary-lc); }
:root[data-skin="glass"] .fd-drop button[aria-pressed="true"] :is(.note, .chk) { color: inherit; }
:root[data-skin="glass"] .fd-drop a:is([data-active]) { background: var(--menu-hover); }

/* Knapper er piller */
:root[data-skin="glass"] .fd-main :is(.row, .aside, .list-row, .login-card, .alert) :is(button, .btn) { border-radius: 999px; }
:root[data-skin="glass"] .fd-main :is(button, .btn):where(:not(.gl *, .fd-sheet *, .fd-tabbar *, .fd-header *, .tabs *, .seg *)) { min-height: 44px; border-radius: 999px; background: var(--fd-chip); border-color: var(--fd-border); color: var(--default-color); box-shadow: inset 0 1px 0 rgb(255 255 255 / 9%); transition: background .16s ease, filter .16s ease; }
:root[data-skin="glass"] .fd-main :is(button, .btn):where(:not(.gl *, .fd-sheet *, .fd-tabbar *, .fd-header *, .tabs *, .seg *)):hover { background: var(--menu-hover); }
:root[data-skin="glass"][data-theme] .fd-main :is(button.primary, button.accent, .btn.pri):not(:disabled) { border-color: rgb(255 255 255 / 14%); background: var(--gl-fill); color: #fff; box-shadow: 0 8px 18px -10px rgb(33 88 210 / 90%), inset 0 1px 0 rgb(255 255 255 / 26%); }
:root[data-skin="glass"][data-theme] .fd-main :is(button.primary, button.accent, .btn.pri):not(:disabled):hover { background: var(--gl-fill-hover); }
:root[data-skin="glass"][data-theme] .fd-main :is(button.danger, .btn.red):not(:disabled) { border-color: rgb(255 255 255 / 14%); background: var(--gl-danger); color: #fff; }
:root[data-skin="glass"][data-theme] .fd-main :is(button.danger, .btn.red):not(:disabled):hover { background: #b52626; }
:root[data-skin="glass"][data-theme] .fd-main :is(button.light, .btn.light) { background: var(--primary-light); color: var(--primary-lc); border-color: transparent; }
:root[data-skin="glass"][data-theme] .fd-main :is(button.light, .btn.light):hover { background: var(--primary-light-hover); }
:root[data-skin="glass"][data-theme] .fd-main :is(button.subtle, .btn.subtle) { background: transparent; border-color: transparent; color: var(--primary-lc); box-shadow: none; }
:root[data-skin="glass"][data-theme] .fd-main :is(button.subtle, .btn.subtle):hover { background: var(--primary-light); }
:root[data-skin="glass"] .fd-main button.icon-only { width: 44px; padding: 0; }
:root[data-skin="glass"][data-theme] .fd-main button:disabled:where(:not(.gl *)) { background: var(--fd-chip); border-color: transparent; color: var(--placeholder); box-shadow: none; }

/* Det valgte er mørkegråt og hævet som i menuen (hvidt i lyst tema) */
:root[data-skin="glass"] :is(.seg, .tabs) { padding: 4px; border-radius: 999px; background: var(--sc-root); box-shadow: var(--gl-tabs); }
:root[data-skin="glass"] .seg { flex-wrap: wrap; max-width: 100%; border-radius: 22px; }
:root[data-skin="glass"] .seg button { min-height: 36px; padding: 4px 14px; border-radius: 999px; color: var(--sc-label); font-size: 13px; }
:root[data-skin="glass"] .seg button[aria-pressed="true"] { background: var(--sc-ind); color: var(--sc-active); box-shadow: var(--sc-ind-shadow); }
:root[data-skin="glass"] .tabs { display: flex; width: fit-content; max-width: 100%; gap: 2px; margin-bottom: 18px; }
:root[data-skin="glass"] .tabs button { min-height: 44px; padding: 8px 18px; border: 0; border-radius: 999px; color: var(--sc-label); font-weight: 600; flex: none; }
:root[data-skin="glass"] .tabs button:has(svg.i:first-child) { padding: 8px 18px; }
:root[data-skin="glass"] .tabs button:hover { color: var(--sc-active); background: var(--tab-hover); }
:root[data-skin="glass"][data-theme] .tabs button[aria-selected="true"] { background: var(--sc-ind); color: var(--sc-active); box-shadow: var(--sc-ind-shadow); }
:root[data-skin="glass"][data-theme] .fd-main .tabs button:focus-visible { outline-offset: -3px; }

/* Felter */
:root[data-skin="glass"] .fd-main :is(input:not([type="checkbox"], [type="radio"], [type="range"], [type="search"]), select, textarea) { border-radius: 16px; background-color: var(--input); border-color: var(--input-bd); min-height: 44px; padding-left: 14px; }
:root[data-skin="glass"] .fd-main select { padding-right: 38px; text-overflow: ellipsis; background-position: right 13px center; }
:root[data-skin="glass"] .fd-main :is(input, select, textarea):disabled { background-color: var(--fd-chip); }
:root[data-skin="glass"] select option { background: var(--default); color: var(--default-color); }
:root[data-skin="glass"] input[type="checkbox"] { width: 22px; height: 22px; border: 1.5px solid var(--gl-line-strong); border-radius: 8px; }
:root[data-skin="glass"] input[type="checkbox"]:checked { border-color: #2f6bea; background-color: #2f6bea; }
:root[data-skin="glass"] label:has(> input[type="checkbox"]) { min-height: 44px; margin-top: 4px; }

/* Mærker og beskeder */
:root[data-skin="glass"] :is(.msg, .alert, .restart-choice) { border-radius: var(--r-md); }
:root[data-skin="glass"] :is(.msg.ok, .msg.error, .alert) { border: 1px solid var(--fd-border); }
:root[data-skin="glass"] .alert { align-items: center; }
:root[data-skin="glass"] .alert > svg.i { margin-top: 0; }
:root[data-skin="glass"] .progress-fill { background: linear-gradient(90deg, var(--gl-accent-a), var(--gl-accent-b)); }
:root[data-skin="glass"] .list-row { padding: 12px 0; }

/* Grafer: farver og prikker, der kan læses på blå bund */
:root[data-skin="glass"][data-theme="dark"] { --kg-s1: #6ea8ff; --kg-s2: #ff8a4c; --kg-s3: #3ddc97; --kg-grid: rgb(168 194 255 / 11%); --kg-axis: rgb(168 194 255 / 26%); --kg-on: #2a5fb4; --kg-off: #2a3555; --kg-hatch: rgb(168 194 255 / 14%); --kg-tip: #16213f; --gl-card-solid: #121c3a; }
:root[data-skin="glass"][data-theme="light"] { --kg-grid: rgb(30 64 140 / 10%); --kg-axis: rgb(30 64 140 / 22%); --kg-on: #9cc0f3; --kg-off: #d3dbea; --kg-hatch: rgb(30 64 140 / 12%); --gl-card-solid: #f7f9fe; }
:root[data-skin="glass"] .kg-panel { padding: 20px 22px; }
:root[data-skin="glass"] :is(.kg-end, .kg-hdot) { box-shadow: 0 0 0 2px var(--gl-card-solid); }
:root[data-skin="glass"] .kg-tl-row { border-radius: 9px; }
:root[data-skin="glass"] .kg-tl-ev { border-radius: 0; }
:root[data-skin="glass"] .kg-tl-row i + i { box-shadow: inset 2px 0 0 var(--gl-card-solid); }
:root[data-skin="glass"] .kg-tl-row i.st-bad { box-shadow: 0 0 0 1px var(--gl-card-solid); }
:root[data-skin="glass"] .kg-panel .st-ok { background: color-mix(in srgb, var(--fd-ok) 62%, var(--gl-card-solid)); }
:root[data-skin="glass"] .kg-tl-ev .ev svg { stroke: var(--gl-card-solid); }
:root[data-skin="glass"] .kg-tip { border-radius: 16px; padding: 10px 12px; border-color: var(--gl-line-strong); }
:root[data-skin="glass"] :is(.kg-table-wrap, .kg-empty) { border-radius: var(--r-md); }
:root[data-skin="glass"] .kg-more summary { min-height: 32px; display: list-item; line-height: 32px; }

/* Fjernstyring og login */
:root[data-skin="glass"] .vnc-frame { border-radius: var(--r-lg); border-color: var(--gl-line-strong); }
:root[data-skin="glass"] .vnc-empty { border: 1px solid var(--fd-border); }
:root[data-skin="glass"] .vnc-empty svg.i { color: var(--dimmed); }
:root[data-skin="glass"] .login-card { border-radius: var(--r-xl); border: 1px solid var(--fd-border); background: var(--fd-card); box-shadow: var(--shadow-md), var(--fd-shadow); }
:root[data-skin="glass"] .login-mark { border-radius: 50%; box-shadow: 0 10px 24px -10px var(--gl-accent-glow), inset 0 1px 0 rgb(255 255 255 / 40%); }
:root[data-skin="glass"] .fd-main .login-button { min-height: 48px; }

/* ---------- Telefon: bundbjælke og "Mere" ---------- */
@media (max-width: 48em) {
  :root[data-skin="glass"] .fd-tabbar { left: max(10px, env(safe-area-inset-left)); right: max(10px, env(safe-area-inset-right)); bottom: calc(8px + env(safe-area-inset-bottom)); padding: 6px; border: 1px solid var(--gl-panel-edge); border-radius: 30px; background: var(--gl-bar);
    box-shadow: var(--gl-panel-shadow), inset 0 1px 0 rgb(255 255 255 / 26%); -webkit-backdrop-filter: blur(18px) saturate(1.3); backdrop-filter: blur(18px) saturate(1.3); }
  :root[data-skin="glass"] .fd-tabbar :is(a, button) { min-width: 0; min-height: 48px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; padding: 4px 2px; border: 0; border-radius: 24px; background: transparent; color: rgb(255 255 255 / 92%); font: 500 11px/1.25 var(--font); transition: background .2s ease; }
  :root[data-skin="glass"] .fd-tabbar [data-active] { background: var(--gl-gloss3d), var(--gl-white); box-shadow: 0 4px 10px -3px rgb(0 0 0 / 45%), var(--gl-bevel); color: var(--gl-ink); font-weight: 650; }
  :root[data-skin="glass"] .fd-tabbar svg { color: inherit; }
  :root[data-skin="glass"] .fd-tabbar [data-active] svg { color: var(--gl-active-ico); }
  :root[data-skin="glass"] .fd-tabbar b { background: var(--gl-amber); color: #2b1600; }
  :root[data-skin="glass"] .fd-tabbar :focus-visible { outline: 2px solid #fff; outline-offset: -2px; }
  :root[data-skin="glass"] .fd-tabbar [data-active]:focus-visible { outline-color: var(--gl-active-ico); }

  :root[data-skin="glass"][data-theme] .fd-sheet[data-open] { --text: #fff; --bright: #fff; --dimmed: var(--gl-soft); --menu-hover: rgb(255 255 255 / 12%); --menu-bd: rgb(255 255 255 / 18%); --primary: #fff; --red-t: #ffb3b3; color: #fff; background: var(--gl-sheet); padding-bottom: calc(104px + env(safe-area-inset-bottom)); -webkit-backdrop-filter: blur(22px); backdrop-filter: blur(22px); animation: gl-sheet .28s var(--gl-ease-out); }
  @keyframes gl-sheet { from { opacity: 0; translate: 0 18px; } }
  :root[data-skin="glass"] .fd-sheet .fd-nav { min-height: 48px; margin-bottom: 5px; padding: 0 16px; border: 1px solid var(--gl-pill-edge); border-radius: 24px; background: var(--gl-pill); color: #fff; box-shadow: inset 0 1px 0 rgb(255 255 255 / 13%); width: 100%; font-family: inherit; text-align: left; }
  :root[data-skin="glass"] .fd-sheet .fd-nav[data-active] { background: var(--gl-gloss3d), var(--gl-white); box-shadow: 0 5px 12px -4px rgb(0 0 0 / 45%), var(--gl-bevel); color: var(--gl-ink); border-color: transparent; }
  :root[data-skin="glass"] .fd-sheet .fd-nav[data-active] svg { color: var(--gl-active-ico); }
  :root[data-skin="glass"] .fd-sheet .fd-group { margin: 14px 4px 8px; color: var(--gl-soft); font-size: 12px; font-weight: 650; letter-spacing: .07em; }
  :root[data-skin="glass"] .fd-sheet .fd-foot { color: var(--gl-soft); }
}
@media (max-width: 48em) {
  :root[data-skin="glass"] .fd-main.fd-main { padding-bottom: calc(100px + env(safe-area-inset-bottom)); }
  :root[data-skin="glass"] .fd-header { border-bottom: 0; background: none; -webkit-backdrop-filter: none; backdrop-filter: none; }
  :root[data-skin="glass"] .fd-header :is(.fd-icon-btn, .fd-avatar) { width: 44px; height: 44px; padding: 0; }
  :root[data-skin="glass"] .fd-header button.topbar-search-btn:has(svg.i:first-child) { padding: 0; justify-content: center; }
  :root[data-skin="glass"] .fd-header { gap: 8px; }
  :root[data-skin="glass"] .fd-main .grid.g3 { grid-template-columns: repeat(auto-fit, minmax(116px, 1fr)); }
  :root[data-skin="glass"] .fd-header > a.only-mobile { display: grid !important; place-items: center; flex: 0 0 44px; height: 44px; margin: 0 -4px 0 -9px; }
  :root[data-skin="glass"] .fd-activity { padding: 0 9px; font-size: 12px; gap: 7px; }
  :root[data-skin="glass"] .kpis > .kpi:last-child:nth-child(even) { grid-column: 1 / -1; }
  :root[data-skin="glass"] .fd-sheet .fd-look { padding: 8px; border: 1px solid var(--gl-pill-edge); border-radius: 24px; background: rgb(255 255 255 / 7%); }
  :root[data-skin="glass"] .fd-sheet .seg { background: rgb(255 255 255 / 11%); }
  :root[data-skin="glass"] .fd-sheet .seg button { min-height: 44px; color: rgb(255 255 255 / 92%); }
  :root[data-skin="glass"] .fd-sheet .seg button[aria-pressed="true"] { background: var(--gl-gloss3d), var(--gl-white); color: #fff; box-shadow: 0 5px 12px -4px rgb(0 0 0 / 45%), var(--gl-bevel); }
  :root[data-skin="glass"] .fd-sheet .fd-nav[style] { color: #ffc4c4 !important; }
  :root[data-skin="glass"] .tabs button { font-size: 14px; }
  :root[data-skin="glass"] .fd-main :is(.row, .aside) button, :root[data-skin="glass"] .fd-main .seg button, :root[data-skin="glass"] .fd-main .alert .btn { min-height: 44px; }
  :root[data-skin="glass"] .kg-panel { padding: 16px 14px; }
  :root[data-skin="glass"] .kg-panel-head .seg { width: 100%; }
  :root[data-skin="glass"] .kg-panel-head .seg button { flex: 1 1 auto; padding-inline: 6px; }
}

/* ---------- Ro og læsbarhed ---------- */
@media (prefers-reduced-motion: reduce) { :root[data-skin="glass"] :is(.gl, .gl *, .gl *::before, .gl *::after, .fd-header, .fd-head, .fd-main, .fd-sheet, .fd-main button) { transition: none !important; animation: none !important; } }
@media (prefers-reduced-transparency: reduce) { :root[data-skin="glass"] :is(.gl-glass, .fd-tabbar, .fd-sheet, .fd-header) { -webkit-backdrop-filter: none !important; backdrop-filter: none !important; } }
@media (forced-colors: active) { :root[data-skin="glass"] :is(.gl-item, .gl-head)[data-active] { outline: 2px solid Highlight; outline-offset: -2px; } }
"""

# Runs inline right after the menu markup, before the first paint: opens the remembered groups and lays
# the active shape where it was on the previous page, so app.js can let it glide on to the new entry.
GLASS_BOOT = r"""(function () {
  var root = document.documentElement, gl = document.getElementById('glassNav');
  if (!gl) return;
  var list = gl.querySelector('.gl-list'), shape = gl.querySelector('.gl-shape'), toggle = gl.querySelector('.gl-toggle');
  var narrow = matchMedia('(max-width: 900px)'), KEY = 'kw-glass-open', POS = 'kw-glass-pos';
  var memory = null;
  function opened() {
    if (memory) return memory;
    try { var v = JSON.parse(localStorage.getItem(KEY) || '[]'); memory = Array.isArray(v) ? v : []; } catch (_) { memory = []; }
    return memory;
  }
  var api = window.kwGlass = {
    peek: false, gl: gl, list: list, shape: shape, narrow: narrow, KEY: KEY, POS: POS,
    on: function () { return root.dataset.skin === 'glass' && getComputedStyle(gl).display !== 'none'; },
    rail: function () { return narrow.matches ? !api.peek : root.classList.contains('nav-collapsed'); },
    forget: function () { memory = null; },
    toggleGroup: function (name) {
      var now = opened(), next = now.indexOf(name) >= 0 ? now.filter(function (x) { return x !== name; }) : now.concat(name);
      memory = next;
      try { localStorage.setItem(KEY, JSON.stringify(next)); } catch (_) {}
      api.sync(false);
    },
    sync: function (animate) {
      var rail = api.rail();
      gl.toggleAttribute('data-rail', rail);
      gl.toggleAttribute('data-peek', api.peek && narrow.matches);
      gl.querySelectorAll('.gl-group').forEach(function (g) {
        var head = g.querySelector('.gl-head'), closed = !rail && opened().indexOf(g.getAttribute('data-group')) < 0;
        g.toggleAttribute('data-closed', closed);
        head.setAttribute('aria-expanded', closed ? 'false' : 'true');
        head.disabled = rail;
        head.toggleAttribute('data-active', closed && !!g.querySelector('.gl-item[data-active]'));
      });
      var quick = gl.querySelector('.gl-quick');
      if (quick) quick.disabled = rail;
      if (rail) gl.querySelector('.gl-strip').setAttribute('aria-hidden', 'true'); else gl.querySelector('.gl-strip').removeAttribute('aria-hidden');
      var label = toggle.getAttribute(rail ? 'data-tip-closed' : 'data-tip-open');
      toggle.setAttribute('aria-expanded', rail ? 'false' : 'true');
      toggle.setAttribute('aria-label', label);
      toggle.setAttribute('data-tip', label);
      api.place(animate);
    },
    place: function (animate) {
      var target = null;
      list.querySelectorAll('[data-active]').forEach(function (el) { if (!target && (el.classList.contains('gl-head') || !el.closest('[data-closed]'))) target = el; });
      shape.hidden = !target;
      if (!target) return;
      var top = target.offsetTop, end = top + target.offsetHeight, before = parseFloat(shape.style.top);
      shape.dataset.move = !animate || !isFinite(before) || before === top ? 'none' : top > before ? 'down' : 'up';
      shape.style.top = top + 'px';
      shape.style.bottom = -end + 'px';
    }
  };
  if (root.dataset.skin !== 'glass') return;
  api.sync(false);
  try {
    var from = JSON.parse(sessionStorage.getItem(POS) || 'null');
    sessionStorage.removeItem(POS);
    if (from && from.rail === api.rail() && isFinite(from.top) && isFinite(from.end) && Date.now() - from.at < 10000) {
      shape.dataset.move = 'none';
      shape.style.top = from.top + 'px';
      shape.style.bottom = -from.end + 'px';
      api.pending = true;
    }
  } catch (_) {}
})();"""

# Part of app.js: the menu's behaviour. Does nothing until the Glass style is chosen.
GLASS_JS = r"""
// Glas: sidemenuen (grupper, smal bjælke, navne, forstørrelse, hurtigknap og den grå form).
(function () {
  'use strict';
  var kw = window.kwGlass;
  if (!kw) return;
  var gl = kw.gl, list = kw.list, shape = kw.shape, tip = gl.querySelector('.gl-tip'), busy = false;

  function hideTip() { tip.hidden = true; }
  function showTip(text, y) {
    tip.textContent = text;
    tip.style.top = y + 'px';
    tip.hidden = false;
  }
  function tipFor(event) {
    var el = kw.rail() ? event.target.closest('[data-tip]') : null;
    if (!el || el.closest('.fd-drop') || gl.querySelector('.fd-menu[data-open]')) { hideTip(); return; }
    var box = el.getBoundingClientRect();
    showTip(el.getAttribute('data-tip'), box.top + box.height / 2 - gl.getBoundingClientRect().top);
  }
  gl.addEventListener('mouseover', tipFor);
  gl.addEventListener('focusin', tipFor);
  ['mouseleave', 'mousedown', 'focusout'].forEach(function (name) { gl.addEventListener(name, hideTip); });
  gl.querySelector('.gl-scroll').addEventListener('scroll', hideTip);

  // Smal bjælke: samme valg som den klassiske sidemenu. På smalle skærme åbnes menuen oven på siden.
  kw.toggle = function () {
    hideTip();
    if (kw.narrow.matches) { kw.peek = !kw.peek; kw.sync(false); }
    else window.kwSetNavCollapsed(!document.documentElement.classList.contains('nav-collapsed'));
  };
  function closePeek() { if (kw.peek) { kw.peek = false; kw.sync(false); } }
  gl.querySelector('.gl-toggle').addEventListener('click', kw.toggle);
  document.addEventListener('keydown', function (event) { if (event.key === 'Escape') closePeek(); });
  document.addEventListener('mousedown', function (event) { if (!gl.contains(event.target)) closePeek(); });
  if (kw.narrow.addEventListener) kw.narrow.addEventListener('change', function () { kw.peek = false; kw.sync(false); });

  gl.querySelectorAll('.gl-head').forEach(function (head) {
    head.addEventListener('click', function () { kw.toggleGroup(head.parentNode.getAttribute('data-group')); });
  });

  // Formen følger listen, når grupper åbnes og lukkes, og glider fjedrende, når siden skifter.
  if (window.ResizeObserver) {
    var size = list.offsetHeight;
    new ResizeObserver(function () { if (list.offsetHeight !== size) { size = list.offsetHeight; kw.place(false); } }).observe(list);
  }
  list.addEventListener('click', function (event) {
    var link = event.target.closest('a.gl-item');
    if (!link || event.defaultPrevented || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    list.querySelectorAll('.gl-item[data-active]').forEach(function (el) { el.removeAttribute('data-active'); });
    link.setAttribute('data-active', '');
    kw.sync(true);
  });
  window.addEventListener('pagehide', function () {
    if (!kw.on() || shape.hidden) return;
    var style = getComputedStyle(shape), top = parseFloat(style.top), end = -parseFloat(style.bottom);
    try { sessionStorage.setItem(kw.POS, JSON.stringify({ top: top, end: end, rail: kw.rail(), at: Date.now() })); } catch (_) {}
  });
  window.addEventListener('pageshow', function (event) {
    if (!event.persisted) return;
    list.querySelectorAll('.gl-item').forEach(function (el) { el.toggleAttribute('data-active', el.hasAttribute('aria-current')); });
    kw.peek = false; kw.forget(); kw.sync(false);
  });
  if (kw.pending) requestAnimationFrame(function () { kw.place(true); });

  // Forstørrelse som i en dock: kun med mus, og kun i den smalle bjælke.
  var scroll = gl.querySelector('.gl-scroll');
  function settle() { list.querySelectorAll('.gl-item').forEach(function (el) { el.style.removeProperty('--gl-m'); }); shape.style.removeProperty('--gl-m'); }
  scroll.addEventListener('pointermove', function (event) {
    if (!kw.rail() || event.pointerType !== 'mouse') return;
    list.querySelectorAll('.gl-item').forEach(function (el) {
      var box = el.getBoundingClientRect(), d = Math.abs(event.clientY - (box.top + box.bottom) / 2) / 46;
      var m = (d > 2.4 ? 1 : 1 + .2 * Math.exp(-d * d)).toFixed(3);
      el.style.setProperty('--gl-m', m);
      if (el.hasAttribute('data-active')) shape.style.setProperty('--gl-m', m);
    });
  });
  scroll.addEventListener('pointerleave', settle);

  // Hurtigknappen henter siden igen. Er der ugemte ændringer, bliver de liggende, og fjernsessionen genopfriskes på stedet.
  var quick = gl.querySelector('.gl-quick'), status = gl.querySelector('.gl-strip .gl-sr');
  function dirty() {
    return Array.prototype.some.call(document.querySelectorAll('.fd-main form :is(input, textarea, select)'), function (el) {
      if (el.type === 'hidden') return false;
      if (el.type === 'checkbox' || el.type === 'radio') return el.checked !== el.defaultChecked;
      if (el.tagName === 'SELECT') {
        var options = Array.prototype.slice.call(el.options), chosen = options.some(function (o) { return o.defaultSelected; });
        return chosen ? options.some(function (o) { return o.selected !== o.defaultSelected; }) : el.selectedIndex > 0;
      }
      return el.value !== el.defaultValue;
    });
  }
  quick.addEventListener('click', function () {
    if (busy) return;
    if (dirty()) {
      status.textContent = quick.getAttribute('data-kept');
      showTip(status.textContent, 36);
      setTimeout(hideTip, 3000);
      return;
    }
    busy = true;
    quick.setAttribute('data-busy', '');
    var frame = document.getElementById('vncframe');
    if (frame && typeof window.reloadFrame === 'function') window.reloadFrame(); else location.reload();
    setTimeout(function () { busy = false; quick.removeAttribute('data-busy'); }, 900);
  });

  window.addEventListener('kw-look', function () { settle(); hideTip(); kw.sync(false); });
  window.addEventListener('storage', function (event) { if (event.key === kw.KEY) { kw.forget(); kw.sync(false); } });
})();
"""
