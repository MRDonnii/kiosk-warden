"""Files: the shared folders and "filer" on each place, the way a desktop shows them.

The page only draws. Everything is read from /api/files (and, for what is missing, /api/shares and /api/disks) and every
change is one POST the helper decides on. File names are only ever set as text.
"""
import api_areas
import api_files
from ui_base import ICONS, verdict

ICONS.update({
    "layout-grid": '<path d="M4 5a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v4a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1z"/><path d="M14 5a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v4a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1z"/><path d="M4 15a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v4a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1z"/><path d="M14 15a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v4a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1z"/>',
    "list": '<path d="M9 6h11"/><path d="M9 12h11"/><path d="M9 18h11"/><path d="M5 6v.01"/><path d="M5 12v.01"/><path d="M5 18v.01"/>',
    "upload": '<path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2 -2v-2"/><path d="M7 9l5 -5l5 5"/><path d="M12 4v12"/>',
    "folder-plus": '<path d="M12 19h-7a2 2 0 0 1 -2 -2v-11a2 2 0 0 1 2 -2h4l3 3h7a2 2 0 0 1 2 2v3.5"/><path d="M16 19h6"/><path d="M19 16v6"/>',
    "folder-move": '<path d="M12 19h-7a2 2 0 0 1 -2 -2v-11a2 2 0 0 1 2 -2h4l3 3h7a2 2 0 0 1 2 2v3.5"/><path d="M16 19h6"/><path d="M19 16l3 3l-3 3"/>',
    "select-all": '<path d="M8 9a1 1 0 0 1 1 -1h6a1 1 0 0 1 1 1v6a1 1 0 0 1 -1 1h-6a1 1 0 0 1 -1 -1z"/><path d="M12 20v.01"/><path d="M16 20v.01"/><path d="M8 20v.01"/><path d="M4 20v.01"/><path d="M4 16v.01"/><path d="M4 12v.01"/><path d="M4 8v.01"/><path d="M4 4v.01"/><path d="M8 4v.01"/><path d="M12 4v.01"/><path d="M16 4v.01"/><path d="M20 4v.01"/><path d="M20 8v.01"/><path d="M20 12v.01"/><path d="M20 16v.01"/><path d="M20 20v.01"/>',
})

CSS = r"""
body[data-page="files"] .kw-main{padding-left:16px}
body[data-page="files"] .kw-page{display:flex;flex-direction:column;min-height:100%}
.fi{flex:1;display:grid;grid-template-columns:184px minmax(0,1fr);gap:0 28px;align-items:stretch}
.fi.alone{display:block;padding-left:12px}

/* the places */
.fi-side{display:flex;flex-direction:column;gap:2px;align-self:start;position:sticky;top:0;min-width:0;max-height:100%}
.fi-side h2{font-size:13px;font-weight:600;color:var(--ink2);padding:12px 12px 5px;letter-spacing:0}
.fi-side h2:first-child{padding-top:4px}
.fi-side .fi-note{font-size:12.5px;color:var(--ink2);padding:0 12px 4px}
.fi-place{display:flex;align-items:center;gap:9px;width:100%;min-height:42px;padding:4px 12px;border:1px solid transparent;border-radius:10px;background:transparent;text-align:left;font-weight:600}
.fi-place>.txt{flex:1;min-width:0;overflow-wrap:anywhere;line-height:1.25}
.fi-place small{display:block;font-weight:400;font-size:12px;color:var(--ink2)}
.fi-place:hover{background:var(--sunk)}
.fi-place[aria-current]{background:var(--panel);border-color:var(--line)}
.fi-place.gone>.txt{color:var(--ink2)}
.fi-trashlink{margin-top:14px}
.fi-trashlink svg.i{color:var(--ink2);width:18px;height:18px}

/* heading and tools */
.fi-main{display:flex;flex-direction:column;min-width:0}
.fi-crumbs{display:flex;align-items:center;gap:2px;overflow-x:auto;scrollbar-width:none;margin:0 0 0 -8px;flex:none}
.fi-crumbs::-webkit-scrollbar{display:none}
.fi-crumbs button{flex:none;max-width:16em;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-height:32px;padding:0 8px;border:0;border-radius:8px;background:transparent;color:var(--ink2);font-weight:600;font-size:13.5px}
.fi-crumbs button:hover{background:var(--sunk);color:var(--ink)}
.fi-crumbs svg.i{width:14px;height:14px;color:var(--ink2)}
.fi-crumbs .drop-on,.fi-place.drop-on{background:var(--sunk);box-shadow:inset 0 0 0 2px var(--accent)}
.fi-head{display:flex;justify-content:space-between;align-items:center;gap:10px 14px;flex-wrap:wrap}
.fi-title{min-width:0;flex:1 1 180px}
.fi-title h1{font-size:26px;letter-spacing:-.025em;overflow-wrap:anywhere;line-height:1.2}
.fi-title p{font-size:13px;color:var(--ink2);min-height:19px}
.fi-tools{display:flex;gap:8px;align-items:center;flex-wrap:wrap;justify-content:flex-end}
.fi-search{display:flex;align-items:center;gap:8px;width:190px;min-height:40px;padding:0 4px 0 12px;border:1px solid var(--line);border-radius:var(--r);background:var(--panel);color:var(--ink2)}
.fi-search:focus-within{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}
.fi-search input{flex:1;min-width:0;border:0;background:transparent;outline:0;color:var(--ink);height:38px;padding:0}
.fi-search input::-webkit-search-cancel-button{display:none}
.fi-search button{border:0;background:transparent;width:32px;height:32px;display:grid;place-items:center;border-radius:8px;padding:0;color:var(--ink2)}
.fi-search button:hover{background:var(--sunk)}
.fi-views{display:flex;border:1px solid var(--line);border-radius:var(--r);background:var(--panel);padding:2px}
.fi-views button{width:36px;height:34px;display:grid;place-items:center;border:0;border-radius:9px;background:transparent;color:var(--ink2);padding:0}
.fi-views button[aria-pressed="true"]{background:var(--ink);color:var(--bg)}
.fi-banners{margin-top:12px}
.fi-banners:empty{display:none}
.fi-banners>*{margin-bottom:10px}
.fi-banners .banner{padding:11px 16px;border-radius:14px}
.fi-banners .fi-job{grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:8px 14px;padding:11px 12px 12px 16px}
.fi-job .actions{grid-column:2;grid-row:1;margin:0}
.fi-job progress{grid-column:1/-1;width:100%;height:8px;border:0;border-radius:4px;overflow:hidden;background:var(--line);appearance:none;-webkit-appearance:none;display:block}
.fi-job progress::-webkit-progress-bar{background:var(--line)}
.fi-job progress::-webkit-progress-value{background:var(--accent)}
.fi-job progress::-moz-progress-bar{background:var(--accent)}

/* the grid */
.fi-body{margin:16px 0;outline:0;flex:1 0 auto}
.fi-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(128px,1fr));gap:10px;align-content:start}
.fi-item{position:relative;border:0;border-radius:14px;cursor:default;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none;min-width:0}
.fi-item:hover{background:var(--panel)}
.fi-item[aria-selected="true"]{background:var(--panel);box-shadow:inset 0 0 0 2px var(--accent)}
.fi-item:focus-visible{outline:3px solid var(--accent);outline-offset:1px}
.fi-item.drop-on{background:var(--panel);box-shadow:inset 0 0 0 3px var(--accent)}
.fi-item.cut{opacity:.5}
.fi-grid .fi-item{display:flex;flex-direction:column;align-items:center;gap:10px;padding:16px 8px 12px;text-align:center}
.fi-pic{display:grid;place-items:center;width:84px;height:66px;flex:none;position:relative}
.fi-pic>svg{width:76px;height:64px;overflow:visible}
.fi-pic img{max-width:84px;max-height:66px;border-radius:7px;box-shadow:0 1px 4px rgba(0,10,20,.35);background:var(--sunk)}
.fi-pic img:not([data-ready]){position:absolute;width:1px;height:1px;opacity:0}
.fi-name{max-width:100%;font-weight:600;font-size:14px;line-height:1.3;overflow-wrap:anywhere;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}
.fi-sub{display:block;max-width:100%;font-size:12.5px;color:var(--ink2);font-weight:400;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-top:-6px}
.fi-check{position:absolute;top:6px;left:6px;width:26px;height:26px;border-radius:50%;border:2px solid var(--line2);background:var(--panel);display:grid;place-items:center;opacity:0;color:var(--on-accent);cursor:pointer;z-index:1}
.fi-check svg.i{width:16px;height:16px;stroke-width:3;opacity:0}
.fi-item:hover .fi-check,.fi-picking .fi-check{opacity:1}
.fi-item[aria-selected="true"] .fi-check{opacity:1;background:var(--accent);border-color:var(--accent)}
.fi-item[aria-selected="true"] .fi-check svg.i{opacity:1}

/* the list */
.fi-cols,.fi-list .fi-item{display:grid;grid-template-columns:34px 36px minmax(0,1fr) 128px 86px;align-items:center;gap:12px;padding:0 12px 0 6px}
.fi-cols{border-bottom:1px solid var(--line);margin-bottom:4px}
.fi-cols button{border:0;background:transparent;padding:0;min-height:36px;text-align:left;font-size:13px;font-weight:600;color:var(--ink2);display:flex;align-items:center;gap:4px;border-radius:6px}
.fi-cols button:hover{color:var(--ink)}
.fi-cols button.end{justify-content:flex-end}
.fi-cols button svg.i{width:14px;height:14px}
.fi-cols button.up svg.i{transform:rotate(180deg)}
.fi-cols>:first-child{grid-column:3}
.fi-list{display:flex;flex-direction:column}
.fi-list .fi-item{min-height:50px;border-radius:10px}
.fi-list .fi-check{position:static;grid-column:1;justify-self:center}
.fi-list .fi-pic{grid-column:2;width:36px;height:36px}
.fi-list .fi-pic>svg{width:32px;height:28px}
.fi-list .fi-pic img{max-width:36px;max-height:36px;border-radius:5px}
.fi-list .fi-label{grid-column:3;min-width:0}
.fi-list .fi-name{-webkit-line-clamp:1;text-align:left}
.fi-list .fi-sub{margin:0}
.fi-list .fi-when,.fi-list .fi-size{font-size:13.5px;color:var(--ink2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fi-list .fi-size{text-align:right}

/* empty, loading and what is in the way */
.fi-empty{display:flex;flex-direction:column;align-items:center;text-align:center;gap:8px;padding:44px 20px}
.fi-empty>svg{width:92px;height:78px;margin-bottom:6px;opacity:.8}
.fi-empty h2{font-size:19px}
.fi-empty p{color:var(--ink2);max-width:44ch}
.fi-empty .actions{justify-content:center;margin-top:8px}
.fi-skel{display:grid;grid-template-columns:repeat(auto-fill,minmax(128px,1fr));gap:10px}
.fi-skel i{height:128px;border-radius:14px;background:var(--sunk);animation:fi-pulse 1.2s ease-in-out infinite alternate}
@keyframes fi-pulse{to{opacity:.45}}
.fi-more{display:block;margin:14px auto 0}
.fi-foot{font-size:13px;color:var(--ink2);display:flex;gap:6px 12px;align-items:center;flex-wrap:wrap;justify-content:center;margin:0 0 12px}
.fi-foot:empty{display:none}
.fi-foot button{border:0;background:transparent;color:var(--accent);font-weight:650;min-height:32px;padding:0 6px}
.fi-slip{margin-top:auto;border:2px dashed var(--line);border-radius:16px;padding:20px;text-align:center;color:var(--ink2);flex:none}

/* what is chosen */
.fi-sel{position:sticky;bottom:0;z-index:4;display:flex;align-items:center;gap:4px;flex-wrap:wrap;margin-top:12px;padding:8px 8px 8px 16px;border-radius:16px;background:var(--ink);color:var(--bg);box-shadow:0 10px 30px rgba(0,8,18,.3)}
.fi-sel>b{display:flex;align-items:center;gap:6px;margin-right:auto;padding-right:8px;font-size:14.5px}
.fi-sel>.why{flex:1 1 100%;font-size:12.5px;order:9;opacity:.85}
.fi-sel .btn{background:transparent;border-color:transparent;color:inherit;padding:0 12px}
.fi-sel .btn:hover{background:color-mix(in srgb,var(--bg) 16%,transparent);border-color:transparent}
.fi-sel .btn:focus-visible{outline-color:var(--bg)}
.fi-sel .btn:disabled{opacity:.5;background:transparent;border-color:transparent;color:inherit}
.fi-sel:not([hidden])~.fi-slip{display:none}

/* right click */
.fi-menu{position:fixed;z-index:45;min-width:210px;max-width:calc(100vw - 16px);max-height:calc(100dvh - 16px);overflow:auto;background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:6px;box-shadow:0 18px 44px rgba(0,8,18,.34);display:flex;flex-direction:column}
.fi-menu button{display:flex;align-items:center;gap:10px;flex:none;min-height:40px;padding:0 12px;border:0;border-radius:9px;background:transparent;text-align:left;font-weight:500}
.fi-menu button:hover,.fi-menu button:focus-visible{background:var(--sunk);outline:0}
.fi-menu button.danger{color:var(--bad)}

/* dropping files on the window */
.fi-over{position:absolute;inset:8px;z-index:8;border:3px dashed var(--accent);border-radius:18px;pointer-events:none;display:flex;align-items:flex-end;justify-content:center;padding-bottom:28px}
.fi-over b{background:var(--accent);color:var(--on-accent);border-radius:14px;padding:13px 22px;max-width:calc(100% - 32px);overflow-wrap:anywhere;text-align:center;box-shadow:0 10px 30px rgba(0,8,18,.35)}
.fi-over.no{border-color:var(--bad)}
.fi-over.no b{background:var(--bad)}

/* uploads */
.fi-up{position:fixed;z-index:35;right:20px;bottom:118px;width:min(390px,calc(100vw - 40px));max-height:min(440px,calc(100dvh - 180px));display:flex;flex-direction:column;background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:18px;box-shadow:0 24px 60px rgba(0,8,18,.4);overflow:hidden}
.fi-up header{display:flex;align-items:center;gap:8px;padding:8px 8px 8px 16px;flex:none}
.fi-up header>div{flex:1;min-width:0}
.fi-up header b{display:block;line-height:1.25}
.fi-up header small{display:block;color:var(--ink2);font-size:12.5px;overflow-wrap:anywhere}
.fi-up progress{width:100%;height:6px;border:0;appearance:none;-webkit-appearance:none;background:var(--line);display:block;flex:none;border-radius:3px;overflow:hidden}
.fi-up progress::-webkit-progress-bar{background:var(--line)}
.fi-up progress::-webkit-progress-value{background:var(--accent)}
.fi-up progress::-moz-progress-bar{background:var(--accent)}
.fi-up ul{list-style:none;margin:0;padding:0 8px 8px;overflow:auto;flex:1 1 auto;min-height:0}
.fi-up li{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:2px 6px;padding:7px 0 7px 8px;border-top:1px solid var(--line)}
.fi-up li b{font-weight:600;font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.fi-up li small{grid-column:1;font-size:12.5px;color:var(--ink2)}
.fi-up li.fail small{color:var(--bad)}
.fi-up li .acts{grid-column:2;grid-row:1/span 3;display:flex}
.fi-up li progress{grid-column:1;height:4px}
.fi-up.folded ul{display:none}
.fi-up header .fi-fold svg.i{transition:transform .15s}
.fi-up.folded header .fi-fold svg.i{transform:rotate(180deg)}

/* dialogs */
.fi-dlg .field{max-width:none}
.fi-dlg label{display:block;font-weight:650;font-size:13.5px;margin-bottom:6px}
.fi-dlg .msg{margin:12px 0 0}
.fi-pick-roots{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px}
.fi-pick-roots button{min-height:38px;padding:0 13px;border:1px solid var(--line);border-radius:var(--r);background:var(--panel);font-weight:600}
.fi-pick-roots button[aria-pressed="true"]{background:var(--ink);border-color:var(--ink);color:var(--bg)}
.fi-pick{list-style:none;margin:0;padding:4px;background:var(--panel);border-radius:14px;height:min(280px,38dvh);overflow:auto}
.fi-pick button{display:flex;align-items:center;gap:12px;width:100%;min-height:44px;padding:0 10px;border:0;border-radius:10px;background:transparent;text-align:left;font-weight:600;overflow-wrap:anywhere}
.fi-pick button:hover{background:var(--sunk)}
.fi-pick button:disabled{opacity:.45;background:transparent;cursor:default}
.fi-pick svg{width:30px;height:25px;flex:none}
.fi-pick .fi-note{padding:14px;color:var(--ink2)}
.fi-pick-why{font-size:13px;color:var(--ink2);margin-top:8px;min-height:19px}
dialog.kw-dlg.fi-view{width:min(1100px,calc(100vw - 32px));height:calc(100dvh - 32px);max-height:none;margin:auto;border-width:1px;border-radius:22px}
.fi-view .dlg-b{display:flex;align-items:center;justify-content:center;padding:4px 16px 8px;overflow:hidden;position:relative}
.fi-view .dlg-b>img{max-width:100%;max-height:100%;min-height:0;border-radius:10px;object-fit:contain}
.fi-view .dlg-b>p{color:var(--ink2);text-align:center}
.fi-view .dlg-f{justify-content:center}
.fi-view .dlg-f .count{color:var(--ink2);font-size:13.5px;min-width:70px;text-align:center}
.fi-facts{display:grid;grid-template-columns:auto minmax(0,1fr);gap:6px 16px;margin:0}
.fi-facts dt{color:var(--ink2)}
.fi-facts dd{margin:0;overflow-wrap:anywhere}

@media (min-width:761px) and (max-width:900px){
 .fi-title{flex-basis:100%}
 .fi-tools{width:100%;flex-wrap:nowrap}
 .fi-search{flex:1 1 100px;width:auto;min-width:0}
 .fi-tools>.fi-new{width:52px;padding:0}
 .fi-new span{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
}
@media (max-width:760px){
 body[data-page="files"] .kw-main{padding-left:max(14px,env(safe-area-inset-left))}
 .fi{display:flex;flex-direction:column}
 .fi-side{flex-direction:row;position:static;align-self:stretch;overflow-x:auto;gap:6px;margin:0 -14px 10px;padding:2px 14px;scrollbar-width:none;flex:none}
 .fi-side::-webkit-scrollbar{display:none}
 .fi-side h2,.fi-side .fi-note{display:none}
 .fi-place{width:auto;flex:none;min-height:44px;border-color:var(--line);white-space:nowrap}
 .fi-place small{display:none}
 .fi-place[aria-current]{background:var(--ink);border-color:var(--ink);color:var(--bg)}
 .fi-place[aria-current] svg.i,.fi-place.gone[aria-current]>.txt{color:var(--bg)}
 .fi-trashlink{margin-top:0}
 .fi-main{flex:1 0 auto;min-height:0}
 .fi-crumbs button{min-height:44px}
 .fi-title{flex-basis:100%}
 .fi-title h1{font-size:23px}
 .fi-tools{width:100%;justify-content:flex-start}
 .fi-search{width:100%;min-height:44px;order:-1}
 .fi-search input{font-size:16px;height:42px}
 .fi-search button{width:40px;height:40px}
 .fi-views{padding:0 2px}
 .fi-views button{width:44px;height:44px}
 .fi-foot button{min-height:44px;min-width:44px}
 .fi-sel>b .btn{min-width:44px}
 .fi-tools>.btn{flex:1 1 auto;padding:0 12px}
 .fi-tools>.fi-new{flex:0 0 52px;padding:0}
 .fi-new span{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
 .fi-grid,.fi-skel{grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}
 .fi-grid .fi-item{padding:14px 4px 10px}
 .fi-name{font-size:13px}
 .fi-cols{display:none}
 .fi-list .fi-item{grid-template-columns:36px minmax(0,1fr);min-height:58px;padding:0 8px}
 .fi-list .fi-check{display:none}
 .fi-list .fi-pic{grid-column:1}
 .fi-list .fi-label{grid-column:2}
 .fi-list .fi-when,.fi-list .fi-size{display:none}
 .fi-picking.fi-list .fi-item{grid-template-columns:30px 36px minmax(0,1fr)}
 .fi-picking.fi-list .fi-check{display:grid}
 .fi-picking.fi-list .fi-pic{grid-column:2}
 .fi-picking.fi-list .fi-label{grid-column:3}
 .fi-sel{bottom:calc(-20px + env(safe-area-inset-bottom));margin:12px -6px 0;padding:8px 6px;justify-content:space-around;gap:0}
 .fi-sel>b{flex:1 1 100%;margin:0;padding:0 8px;display:flex;align-items:center;justify-content:space-between}
 .fi-sel .btn{flex:1 1 0;min-width:0;flex-direction:column;gap:3px;font-size:12px;min-height:54px;padding:4px 2px;white-space:normal;text-align:center;line-height:1.15}
 .fi-sel>b .btn{flex:none;flex-direction:row;min-height:44px}
 .fi-up{left:8px;right:8px;width:auto;bottom:calc(84px + env(safe-area-inset-bottom));max-height:50dvh}
 .fi-menu button{min-height:44px}
 .fi-view .dlg-f>.btn{flex:0 1 auto}
 dialog.kw-dlg.fi-view{width:100vw;height:calc(100dvh - 16px);max-height:none;margin:auto 0 0;border-width:1px 0 0;border-radius:22px 22px 0 0}
}
@media (pointer:coarse){
 .fi-slip{display:none}
 .fi-check{opacity:0;pointer-events:none}
 .fi-item:hover .fi-check{opacity:0}
 .fi-picking .fi-check,.fi-picking .fi-item:hover .fi-check,.fi-item[aria-selected="true"] .fi-check{opacity:1;pointer-events:auto}
 .fi-item:hover{background:transparent}
 .fi-item[aria-selected="true"]:hover{background:var(--panel)}
 .fi-crumbs button,.fi-pick-roots button{min-height:44px}
}
"""

JS = r"""
var box=document.getElementById('fi');
if(!box)return;

var MAX_ITEMS=500,MAX_ZIP=100,MAX_UPLOAD=50e9,THUMB_MAX=12e6,STEP=300,PARALLEL=2;
var NO_TRASH=['Det ligger på et andet drev end papirkurven. Vælg Slet permanent.','Papirkurven kan ikke bruges i denne mappe. Vælg Slet permanent.'];

/* ---------- what the page knows ---------- */
var roots=null,shares=null,gone=[],fatal=null;
var cur={root:'',path:'',trash:false};
var folder=null,loadError='',stale='',loading=false,seq=0;
var query='',found=null,searching=false,searchSeq=0,searchTimer=0,searchError='';
var view=kept('kw-files-view')==='list'?'list':'grid';
var sort={key:'name',up:true},showHidden=false,limit=STEP;
var sel=new Set(),anchor='',active='',busy='';
var job=null,jobTimer=0,jobFail=null,jobNote='';
var uploads=[],upFolded=false,upHide=0;
var pointer='mouse';

function kept(key){try{return localStorage.getItem(key)||''}catch(e){return ''}}
function keep(key,value){try{localStorage.setItem(key,value)}catch(e){}}
function q(value){return encodeURIComponent(value)}
function join(a,b){return a&&b?a+'/'+b:a||b}
function parent(path){var i=path.lastIndexOf('/');return i<0?'':path.slice(0,i)}
function base(path){return path.slice(path.lastIndexOf('/')+1)}
function inside(path,dir){return path===dir||path.indexOf(dir+'/')===0}
function count(n){return n===1?t('1 ting'):t('{0} ting',KW.num(n,0))}
function free(gb){return t('{0} ledig',KW.size(gb*1e9))}
function rootOf(id){return (roots||[]).filter(function(r){return r.id===id})[0]||null}
function goneOf(id){return gone.filter(function(r){return r.id===id})[0]||null}
function rootName(r){return r?(r.kind==='place'?t(r.name):r.name):''}
function here(){return rootOf(cur.root)}
function writable(){return !!(folder&&folder.writable&&!cur.trash&&!searching)}
function canWrite(){return !!(folder&&folder.writable)}
function timeMachine(){var r=here();return !!(r&&r.time_machine)}
function folderTitle(){
  if(cur.path)return base(cur.path);
  return cur.trash?t('Papirkurven'):rootName(here()||goneOf(cur.root));
}

/* ---------- small drawings ---------- */
var SVG='http://www.w3.org/2000/svg';
function shape(tag,attrs){
  var node=document.createElementNS(SVG,tag);
  Object.keys(attrs||{}).forEach(function(k){node.setAttribute(k,attrs[k])});
  for(var i=2;i<arguments.length;i++)if(arguments[i])node.appendChild(arguments[i]);
  return node;
}
var KINDS=[['#d94a35',['pdf']],['#138572',['xls','xlsx','ods','csv','numbers']],['#2380c2',['doc','docx','odt','txt','md','rtf','pages']],
  ['#b9600c',['ppt','pptx','odp','key']],['#8a6437',['zip','7z','rar','tar','gz','xz','bz2','tgz']],['#6a4cc0',['mp3','flac','wav','m4a','ogg','aac','opus']],
  ['#475569',['mp4','mkv','mov','avi','webm','m4v','mpg','ts']],['#1f7a8c',['jpg','jpeg','png','gif','webp','heic','tif','tiff','bmp','svg','raw','dng']],
  ['#5a6772',['iso','img','dmg','qcow2','vmdk','exe','msi','apk','deb','json','yaml','yml','xml','html','js','py','sh','log','conf','ini','srt']]];
function ext(name){var i=name.lastIndexOf('.');return i>0&&i<name.length-1?name.slice(i+1).toLowerCase():''}
function kindColour(e){for(var i=0;i<KINDS.length;i++)if(KINDS[i][1].indexOf(e)>=0)return KINDS[i][0];return ''}
function drawing(item){
  var svg=shape('svg',{viewBox:'0 0 48 40','aria-hidden':'true',focusable:'false'});
  if(item.dir){
    svg.appendChild(shape('path',{d:'M2 6a4 4 0 0 1 4-4h12l5 5h19a4 4 0 0 1 4 4v4H2z',fill:'#2380c2'}));
    svg.appendChild(shape('path',{d:'M2 12h44v22a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4z',fill:'#5bb4ea'}));
    if(item.shared){
      var g=shape('g',{fill:'#fff'});
      g.appendChild(shape('circle',{cx:'20',cy:'21',r:'3.600'}));g.appendChild(shape('path',{d:'M13 32a7 6 0 0 1 14 0z'}));
      g.appendChild(shape('circle',{cx:'30',cy:'22.500',r:'2.900'}));g.appendChild(shape('path',{d:'M28 32a6 5 0 0 1 7-4.800a5 5 0 0 1 2 4.800z'}));
      svg.appendChild(g);
    }
    return svg;
  }
  svg.appendChild(shape('path',{d:'M12 1h17l8 8v28a2 2 0 0 1-2 2H12a2 2 0 0 1-2-2V3a2 2 0 0 1 2-2z',fill:'#fff',stroke:'#98a8b3'}));
  svg.appendChild(shape('path',{d:'M29 1v8h8',fill:'#dfe6ea',stroke:'#98a8b3'}));
  var e=ext(item.name),colour=kindColour(e);
  if(item.link)svg.appendChild(shape('path',{d:'M17 30c0-8 4-11 12-11m0 0l-4-4m4 4l-4 4',fill:'none',stroke:'#475569','stroke-width':'2.500','stroke-linecap':'round','stroke-linejoin':'round'}));
  else if(colour&&e.length<=5){
    svg.appendChild(shape('rect',{x:'13',y:'20',width:'21',height:'10',rx:'2',fill:colour}));
    var text=shape('text',{x:'23.500',y:'27.400','font-size':e.length>4?'5.500':'6.800','font-weight':'700',fill:'#fff','text-anchor':'middle'});
    text.textContent=e.toUpperCase();
    svg.appendChild(text);
  }else svg.appendChild(shape('path',{d:'M16 17h15M16 22h15M16 27h10',fill:'none',stroke:'#98a8b3','stroke-width':'2','stroke-linecap':'round'}));
  return svg;
}

/* ---------- pictures, a few at a time: the server sends at most eight downloads at once ---------- */
var thumbs=new Map(),waiting=[],running=new Set(),seen=null;
if('IntersectionObserver' in window)seen=new IntersectionObserver(function(list){
  list.forEach(function(entry){
    if(!entry.isIntersecting)return;
    seen.unobserve(entry.target);
    var img=entry.target.querySelector('img');
    if(img&&!img.getAttribute('src')&&waiting.indexOf(img)<0){waiting.push(img);pump()}
  });
},{rootMargin:'300px'});
function pump(){
  while(running.size<3&&waiting.length){
    var img=waiting.shift();
    running.add(img);
    img.src=img.dataset.url+(img.dataset.tries?'&again='+img.dataset.tries:'');
  }
}
function fileUrl(path,extra){
  return '/api/files/download?root='+q(cur.root)+'&path='+q(path)+(cur.trash?'&trash=1':'')+(extra||'');
}
function thumbFor(item){
  var key=[cur.root,cur.trash,item.path,item.mtime,item.size].join('|'),img=thumbs.get(key);
  if(img)return img;
  img=el('img',{alt:'',draggable:'false','data-url':fileUrl(item.path,'&thumb=1')});
  img.addEventListener('load',function(){
    running.delete(img);img.setAttribute('data-ready','1');
    var svg=img.parentNode&&img.parentNode.querySelector('svg');
    if(svg)svg.remove();
    pump();
  });
  img.addEventListener('error',function(){
    running.delete(img);
    if(!img.getAttribute('src'))return;
    img.removeAttribute('src');
    if(!img.dataset.tries){img.dataset.tries='1';setTimeout(function(){if(img.isConnected){waiting.push(img);pump()}},2500)}
    pump();
  });
  thumbs.set(key,img);
  return img;
}
function dropPictures(){
  waiting=[];
  running.forEach(function(img){img.removeAttribute('src')});
  running.clear();
  thumbs.clear();
  if(seen)seen.disconnect();
}
function picture(item){
  var wrap=el('span',{class:'fi-pic'}),img=null;
  if(item.image&&!item.unusable&&item.size<=THUMB_MAX&&seen){img=thumbFor(item)}
  if(!img||!img.hasAttribute('data-ready'))wrap.appendChild(drawing(item));
  if(img){wrap.appendChild(img);if(!img.hasAttribute('data-ready'))seen.observe(wrap)}
  return wrap;
}

/* ---------- the frame of the page ---------- */
var side,crumbs,title,info,searchBox,searchInput,searchClear,viewGrid,viewList,newButton,upButton,emptyButton,backButton,refreshNeeded,
  banners,body,foot,selBar,slip,main,picker;
function build(){
  side=el('nav',{class:'fi-side','aria-label':t('Steder')});
  crumbs=el('nav',{class:'fi-crumbs','aria-label':t('Sti')});
  title=el('h1');info=el('p',{role:'status'});
  searchInput=el('input',{type:'search',autocomplete:'off',enterkeyhint:'search',maxlength:'100',placeholder:t('Søg i mappen'),'aria-label':t('Søg i mappen')});
  searchClear=el('button',{type:'button','aria-label':t('Ryd søgningen'),title:t('Ryd søgningen'),hidden:true,onclick:function(){endSearch();searchInput.focus()}},KW.icon('x'));
  searchBox=el('div',{class:'fi-search'},KW.icon('search'),searchInput,searchClear);
  searchInput.addEventListener('input',function(){
    clearTimeout(searchTimer);
    searchTimer=setTimeout(function(){runSearch(searchInput.value)},400);
    searchClear.hidden=!searchInput.value;
  });
  searchInput.addEventListener('keydown',function(e){
    if(e.key==='Enter'){e.preventDefault();clearTimeout(searchTimer);runSearch(searchInput.value)}
    else if(e.key==='Escape'){e.preventDefault();if(searchInput.value)endSearch();else searchInput.blur()}
    else if(e.key==='ArrowDown'){e.preventDefault();focusItem(active||(shown()[0]||{}).path)}
  });
  viewGrid=el('button',{type:'button','aria-label':t('Vis som ikoner'),title:t('Vis som ikoner'),onclick:function(){setView('grid')}},KW.icon('layout-grid'));
  viewList=el('button',{type:'button','aria-label':t('Vis som liste'),title:t('Vis som liste'),onclick:function(){setView('list')}},KW.icon('list'));
  newButton=el('button',{type:'button',class:'btn fi-new',title:t('Ny mappe'),onclick:newFolder},KW.icon('folder-plus'),el('span',null,t('Ny mappe')));
  upButton=el('button',{type:'button',class:'btn primary',onclick:function(){picker.value='';picker.click()}},KW.icon('upload'),t('Læg filer op'));
  emptyButton=el('button',{type:'button',class:'btn danger',onclick:emptyTrash},KW.icon('trash'),t('Tøm papirkurven'));
  backButton=el('button',{type:'button',class:'btn',onclick:function(){go(cur.root,'',false)}},KW.icon('arrow-back-up'),t('Tilbage til filerne'));
  picker=el('input',{type:'file',multiple:true,hidden:true,'aria-hidden':'true',tabindex:'-1'});
  picker.addEventListener('change',function(){
    var files=Array.prototype.slice.call(picker.files||[]);
    if(files.length)addUploads(files.map(function(f){return {file:f,dir:''}}),[],cur.root,cur.path);
  });
  banners=el('div',{class:'fi-banners'});
  body=el('div',{class:'fi-body'});
  foot=el('p',{class:'fi-foot'});
  selBar=el('div',{class:'fi-sel',role:'toolbar','aria-label':t('Det valgte'),hidden:true});
  slip=el('p',{class:'fi-slip',hidden:true},t('Slip filer her for at lægge dem op'));
  main=el('div',{class:'fi-main'},crumbs,
    el('div',{class:'fi-head'},el('div',{class:'fi-title'},title,info),
      el('div',{class:'fi-tools'},searchBox,el('div',{class:'fi-views',role:'group','aria-label':t('Visning')},viewGrid,viewList),newButton,upButton,backButton,emptyButton)),
    banners,body,foot,selBar,slip,picker);
  box.className='fi';
  box.replaceChildren(side,main);
  body.addEventListener('click',emptyClick);
  selBar.addEventListener('click',function(e){if(held||Date.now()<quiet){e.preventDefault();e.stopPropagation()}},true);
  main.addEventListener('contextmenu',contextMenu);
}

/* ---------- what stands in the way of the whole page ---------- */
function setupCommand(){
  var command='sudo ~/kiosk/setup-machine.sh';
  return el('div',{class:'cmd'},el('code',null,command),el('button',{type:'button',class:'btn',onclick:function(){KW.copy(command)}},KW.icon('copy'),t('Kopiér')));
}
function retryButton(primary){
  return el('button',{type:'button',class:'btn'+(primary?' primary':''),onclick:function(){start()}},KW.icon('refresh'),t('Prøv igen'));
}
function showFatal(){
  var sv=KW.store.data.server||{},error=fatal.error,old=/^(Ukendt handling|Unknown action)\.?$/.test(error||'')||sv.reason==='old';
  var head={kind:'bad',title:t('Filerne kan ikke hentes'),text:error||'',actions:[retryButton(true)]},extra=null;
  if(fatal.missing){
    head={kind:'warn',title:t('Serverdelen er ikke sat op'),text:t('Filer bruger serverdelen på maskinen. Kør kommandoen i en terminal på maskinen, og prøv igen.'),actions:[retryButton(true)]};
    extra=setupCommand();
  }else if(old){
    var update=el('button',{type:'button',class:'btn primary',onclick:function(){
      update.disabled=true;update.textContent=t('Opdaterer serverdelen…');
      KW.post('/helper-update',new URLSearchParams()).then(function(r){
        if(!r.ok)throw new Error(t(r.error||'Det lykkedes ikke.'));
        KW.toast(t('Serverdelen er opdateret.'));start();
      }).catch(function(e){KW.toast(e.message,'bad');update.disabled=false;update.textContent=t('Opdater serverdelen')});
    }},t('Opdater serverdelen'));
    head={kind:'warn',title:t('Serverdelen er for gammel til Filer'),text:t('Den skal opdateres, før filerne kan vises. Dine filer og apps røres ikke.'),actions:[update,retryButton(false)]};
  }
  box.className='fi alone';
  var verdictBox=el('div',{role:'alert'});
  box.replaceChildren(verdictBox,extra||'');
  KW.verdict(verdictBox,head);
  main=null;
}

/* ---------- the places at the side ---------- */
function placeButton(r,broken){
  var on=cur.root===r.id&&!(cur.trash);
  var sub=broken?broken.short:r.error?t('Kan ikke åbnes'):'';
  var node=el('button',{type:'button',class:'fi-place'+(broken||r.error?' gone':''),'aria-current':on?'true':null,onclick:function(){go(r.id,'',false)},'data-root':r.id},
    broken||r.error?KW.shape('warn'):null,el('span',{class:'txt'},rootName(r),sub?el('small',null,sub):null));
  if(!broken&&!r.error&&r.writable)dropTarget(node,function(){return {root:r.id,path:''}});
  return node;
}
function drawSide(){
  if(!main)return;
  var inHouse=(roots||[]).filter(function(r){return r.kind==='share'}),drives=(roots||[]).filter(function(r){return r.kind==='place'});
  var lost=gone.filter(function(r){return r.kind==='share'}),lostDrives=gone.filter(function(r){return r.kind==='place'});
  var note=inHouse.length||lost.length?'':shares&&shares.installed===false?t('Deling er ikke sat op endnu.'):shares?t('Ingen delte mapper endnu.'):'';
  KW.region(side,[cur.root,cur.trash,inHouse,drives,gone,note],function(){
    var trash=el('button',{type:'button',class:'fi-place fi-trashlink','aria-current':cur.trash?'true':null,onclick:function(){go(cur.root,'',true)}},KW.icon('trash'),el('span',{class:'txt'},t('Papirkurv')));
    var r=here();
    return [
      inHouse.length||lost.length||note?el('h2',null,t('Delt i huset')):null,
      inHouse.map(function(x){return placeButton(x)}),lost.map(function(x){return placeButton(x,x)}),
      note?el('p',{class:'fi-note'},note,' ',el('a',{href:'/disks#delt'},t('Del en mappe'))):null,
      el('h2',null,t('Drev')),drives.map(function(x){return placeButton(x)}),lostDrives.map(function(x){return placeButton(x,x)}),
      r&&!r.error?trash:null];
  });
  var now=side.querySelector('[aria-current]');
  if(now&&side.scrollWidth>side.clientWidth&&(now.offsetLeft<side.scrollLeft||now.offsetLeft+now.offsetWidth>side.scrollLeft+side.clientWidth))side.scrollLeft=now.offsetLeft-20;
}

/* ---------- heading ---------- */
function drawHead(){
  if(!main)return;
  var r=here(),ok=!!(r&&!r.error),parts=cur.path?cur.path.split('/'):[];
  var trail=[];
  if(cur.trash){
    trail.push({label:rootName(r),go:['',false]},{label:t('Papirkurven'),go:['',true]});
    parts.forEach(function(p,i){trail.push({label:p,go:[parts.slice(0,i+1).join('/'),true]})});
  }else if(parts.length){
    trail.push({label:rootName(r),go:['',false]});
    parts.forEach(function(p,i){trail.push({label:p,go:[parts.slice(0,i+1).join('/'),false]})});
  }
  trail.pop();
  if(searching)trail.push({label:folderTitle(),go:[cur.path,false]});
  KW.region(crumbs,[cur.root,trail],function(){
    var out=[];
    trail.forEach(function(c,i){
      if(i)out.push(KW.icon('chevron-right'));
      var node=el('button',{type:'button',onclick:function(){go(cur.root,c.go[0],c.go[1])}},c.label);
      if(!c.go[1]&&!cur.trash)dropTarget(node,function(){return {root:cur.root,path:c.go[0]}});
      out.push(node);
    });
    return out;
  });
  crumbs.hidden=!trail.length;
  if(!crumbs.hidden)crumbs.scrollLeft=crumbs.scrollWidth;
  title.textContent=searching?t('Søgning efter “{0}”',query):folderTitle();
  var line='';
  if(searching){
    line=found?(found.truncated?t('De første {0}. Søg mere præcist for at se resten.',KW.num(found.hits.length,0)):count(shown().length))+' · '+t('i {0} og undermapper',folderTitle()):t('Søger…');
  }else if(folder&&!loading){
    var total=shown().length;
    line=count(total)+(folder.free_gb!=null?' · '+free(folder.free_gb):'');
    if(cur.trash)line=count(total)+' · '+t('i de samme mapper, de blev slettet fra');
  }
  info.textContent=line;
  searchBox.hidden=!ok||cur.trash;
  viewGrid.parentNode.hidden=!ok||searching;
  viewGrid.setAttribute('aria-pressed',String(view==='grid'));
  viewList.setAttribute('aria-pressed',String(view==='list'));
  newButton.hidden=upButton.hidden=!ok||cur.trash||!folder||!folder.writable;
  backButton.hidden=!cur.trash;
  emptyButton.hidden=!(cur.trash&&!cur.path&&folder&&folder.entries.length&&folder.writable);
  slip.hidden=!(ok&&writable()&&folder.entries.length);
  document.title=(cur.path?base(cur.path)+' · ':'')+t('Filer')+' · Kiosk Warden';
}

/* ---------- banners: what to know before touching anything, and the job under way ---------- */
function banner(kind,text,extra){
  return el('div',{class:'banner '+kind},KW.shape(kind==='info'?'off':kind),el('div',null,text),extra||null);
}
var JOB_DOING={'file-copy':'Kopierer {0}','file-move':'Flytter {0}','file-delete':'Sletter {0}'};
var JOB_FAILED={'file-copy':'Kopieringen mislykkedes','file-move':'Flytningen mislykkedes','file-delete':'Sletningen mislykkedes'};
var JOB_DONE={'file-copy':'Kopieret','file-move':'Flyttet','file-delete':'Slettet for altid'};
function jobName(j){return j.label==='Papirkurven'?t('Papirkurven'):String(j.label||'')}
/* The one job that is about no file in particular. */
function emptying(j){return j.what==='file-delete'&&j.label==='Papirkurven'}
var jobBox=null;
function jobStrip(){
  var total=Number(job.total)||0,done=Number(job.done)||0,doing=emptying(job)?t('Tømmer papirkurven'):t(JOB_DOING[job.what]||'Arbejder på {0}',jobName(job));
  if(!jobBox||jobBox.dataset.job!==job.id){
    var stop=el('button',{type:'button',class:'btn',onclick:function(){cancelJob(stop)}},t('Stop'));
    jobBox=el('div',{class:'job fi-job',role:'status','data-job':job.id},el('div',null,el('b'),el('span')),el('progress',{max:'100'}),el('div',{class:'actions'},stop));
  }
  jobBox.querySelector('b').textContent=doing;
  var parts=[];
  if(job.lost)parts.push(t('Ingen forbindelse lige nu. Prøver igen.'));
  else{
    if(job.state==='queued')parts.push(t('Venter på tur'));
    else if(total)parts.push(Math.floor(Math.min(100,done*100/total))+' %',t('{0} af {1}',KW.size(done),KW.size(total)));
    else parts.push(job.step?KW.say(job.step):t('Går i gang…'));
  }
  jobBox.querySelector('span').textContent=parts.join(' · ');
  var bar=jobBox.querySelector('progress');
  bar.setAttribute('aria-label',doing);
  if(total)bar.value=Math.min(100,done*100/total);else bar.removeAttribute('value');
  return jobBox;
}
function drawBanners(){
  if(!main)return;
  var out=[],r=here();
  if(stale)out.push(banner('warn',t('Viser det, der sidst blev hentet. {0}',stale),el('button',{type:'button',class:'btn',onclick:function(){load(true)}},t('Prøv igen'))));
  if(r&&!r.error&&r.time_machine)out.push(banner('warn',t('Her ligger Time Machines sikkerhedskopier. Ændrer du noget, kan kopien blive ubrugelig.')));
  if(r&&!r.error&&folder&&!folder.writable&&!loading)out.push(banner('info',t('Du kan se og hente her, men ikke ændre noget. Drevet kan kun læses, eller filerne tilhører en anden bruger.')));
  if(job)out.push(jobStrip());
  if(jobFail){
    var f=jobFail;
    out.push(el('div',{class:'job fail',role:'alert'},el('div',null,el('b',null,t(JOB_FAILED[f.what]||'Opgaven mislykkedes')),jobName(f)+': '+KW.say(f.error||'Filhandlingen lykkedes ikke.')),
      el('div',{class:'actions'},el('button',{type:'button',class:'btn',onclick:function(){KW.log('job',f.id,t('Log for {0}',jobName(f)))}},KW.icon('file-text'),t('Vis log')),
        el('button',{type:'button',class:'btn quiet',onclick:function(){dismissJob(f.id);jobFail=null;drawBanners()}},t('Luk besked')))));
  }
  if(jobNote)out.push(banner('warn',KW.say(jobNote),el('button',{type:'button',class:'btn quiet',onclick:function(){jobNote='';drawBanners()}},t('Luk besked'))));
  var same=out.length===banners.childNodes.length&&out.every(function(n,i){return banners.childNodes[i]===n||(n!==jobBox&&banners.childNodes[i].textContent===n.textContent)});
  if(!same)banners.replaceChildren.apply(banners,out);
}

/* ---------- the content ---------- */
function items(){
  if(searching)return found?found.hits.map(function(h){return Object.assign({},h,{image:/\.(png|jpe?g|gif|webp)$/i.test(h.name)&&h.size!=null&&h.size<=25e6,hit:true})}):[];
  if(!folder)return [];
  return folder.entries.map(function(e){return Object.assign({},e,{path:join(folder.path,e.name)})});
}
function compare(a,b){
  if(a.dir!==b.dir)return a.dir?-1:1;
  var d=0;
  if(sort.key==='size')d=(a.size||0)-(b.size||0);
  else if(sort.key==='time')d=(when(a)||0)-(when(b)||0);
  if(!d)d=a.name.localeCompare(b.name,KW.locale,{numeric:true,sensitivity:'base'});
  return sort.up?d:-d;
}
function when(item){return cur.trash&&item.deleted?item.deleted:item.mtime}
function shown(){return items().filter(function(i){return showHidden||!(i.hit?/(^|\/)\./.test(i.path):i.hidden)}).sort(compare)}
function dated(seconds){
  if(!seconds)return '';
  var d=new Date(seconds*1000),now=new Date();
  if(d.toDateString()===now.toDateString())return t('I dag {0}',d.toLocaleTimeString(KW.locale,{hour:'2-digit',minute:'2-digit'}));
  var o={day:'numeric',month:'short'};
  if(d.getFullYear()!==now.getFullYear())o.year='numeric';
  return d.toLocaleDateString(KW.locale,o);
}
function kindText(item){
  if(item.link)return t('Genvej');
  if(item.other)return t('Særlig fil');
  if(item.dir)return item.shared?t('Delt mappe'):t('Mappe');
  return item.size==null?'':KW.size(item.size);
}
function stemOf(name){
  var e=ext(name);
  return e?name.slice(0,-(e.length+1)).replace(/\.tar$/i,''):name;
}
/* In the grid a known kind of file shows its kind on the icon, so the name stands alone, unless two would look alike. */
function shortName(item,twins){
  var e=ext(item.name);
  if(item.dir||item.link||item.image||!kindColour(e)||e.length>5)return item.name;
  var stem=stemOf(item.name);
  return twins[stem]>1?item.name:stem;
}
function tile(item,twins){
  var list=view==='list'||searching;
  var check=el('span',{class:'fi-check','aria-hidden':'true'},KW.icon('check'));
  var props={class:'fi-item',role:'option',tabindex:'-1','data-path':item.path,'aria-selected':String(sel.has(item.path)),title:item.name,
    'aria-label':item.name+', '+kindText(item)+', '+dated(when(item))};
  var node;
  if(list){
    var sub=[searching?(parent(item.path)?parent(item.path):rootName(here())):'',matchMedia('(max-width:760px)').matches?[dated(when(item)),kindText(item)].filter(Boolean).join(' · '):item.shared||item.link||item.other?kindText(item):''].filter(Boolean).join(' · ');
    node=el('div',props,check,picture(item),el('span',{class:'fi-label'},el('span',{class:'fi-name'},item.name),sub?el('span',{class:'fi-sub'},sub):null),
      el('span',{class:'fi-when'},dated(when(item))),el('span',{class:'fi-size'},item.dir?'–':item.size==null?'–':KW.size(item.size)));
  }else node=el('div',props,check,picture(item),el('span',{class:'fi-name'},shortName(item,twins)));
  node.draggable=!cur.trash&&!item.shared&&!item.unusable&&canWrite()&&pointer!=='touch';
  wire(node,item.path);
  if(item.dir&&!cur.trash&&!item.unusable&&canWrite())dropTarget(node,function(){return {root:cur.root,path:item.path}});
  return node;
}
function emptyState(head,text,actions,pictureOf){
  return el('div',{class:'fi-empty'},pictureOf?drawing(pictureOf):null,el('h2',null,head),text?el('p',null,text):null,actions&&actions.length?el('div',{class:'actions'},actions):null);
}
function columns(){
  function column(key,label,cls){
    var on=sort.key===key;
    return el('button',{type:'button',class:(cls||'')+(on&&sort.up?' up':''),'aria-pressed':String(on),onclick:function(){
      if(sort.key===key)sort.up=!sort.up;else{sort.key=key;sort.up=key==='name'}
      drawAll();
    }},label,on?KW.icon('chevron-down'):null);
  }
  return el('div',{class:'fi-cols'},column('name',t('Navn')),column('time',cur.trash?t('Slettet'):t('Ændret')),column('size',t('Størrelse'),'end'));
}
var painted=null;
function drawContent(){
  if(!main)return;
  var r=here(),lost=goneOf(cur.root),list=shown(),key,buildBody;
  if(lost){
    key=['lost',lost];
    buildBody=function(){return emptyState(lost.title,lost.text,[retryButton(false)],{dir:true,name:''})};
  }else if(r&&r.error){
    key=['rooterror',r.id,r.error];
    buildBody=function(){return emptyState(t('Mappen kan ikke åbnes'),t(r.error),[retryButton(false)],{dir:true,name:''})};
  }else if(searching&&searchError){
    key=['searcherror',searchError];
    buildBody=function(){return emptyState(t('Søgningen lykkedes ikke'),searchError,[el('button',{type:'button',class:'btn',onclick:function(){runSearch(query,true)}},t('Prøv igen'))])};
  }else if(loadError&&!searching){
    key=['error',loadError];
    buildBody=function(){
      var acts=[el('button',{type:'button',class:'btn primary',onclick:function(){load()}},KW.icon('refresh'),t('Prøv igen'))];
      if(cur.path)acts.push(el('button',{type:'button',class:'btn',onclick:function(){go(cur.root,'',cur.trash)}},t('Til toppen')));
      return emptyState(t('Mappen kan ikke vises'),loadError,acts,{dir:true,name:''});
    };
  }else if((searching&&!found)||(!searching&&loading)){
    key=['loading'];
    buildBody=function(){return el('div',{class:'fi-skel',role:'status','aria-label':t('Henter…')},[0,1,2,3,4,5,6,7].map(function(){return el('i')}))};
  }else if(!list.length){
    var hiddenOnly=!searching&&items().length>0;
    key=['empty',searching,cur.trash,cur.path,writable(),hiddenOnly,query];
    buildBody=function(){
      if(searching)return emptyState(t('Intet fundet'),t('Der er ingen filer eller mapper med “{0}” i navnet her eller i undermapperne.',query),[el('button',{type:'button',class:'btn',onclick:endSearch},t('Ryd søgningen'))]);
      if(cur.trash)return emptyState(t('Papirkurven er tom'),t('Det, du sletter, havner her og kan gendannes.'),[],{dir:false,name:''});
      var acts=writable()?[el('button',{type:'button',class:'btn primary',onclick:function(){picker.value='';picker.click()}},KW.icon('upload'),t('Læg filer op')),
        el('button',{type:'button',class:'btn',onclick:newFolder},KW.icon('folder-plus'),t('Ny mappe'))]:[];
      return emptyState(t('Mappen er tom'),!writable()?'':matchMedia('(pointer:coarse)').matches?t('Læg filer op fra telefonen, eller lav en mappe.'):t('Træk filer herind fra din computer, eller vælg dem med knappen.'),acts,{dir:true,name:''});
    };
  }else{
    var asList=view==='list'||searching,page=list.slice(0,limit);
    key=['items',cur.root,cur.trash,asList,sort,limit,list.length,canWrite(),page.map(function(i){return [i.path,i.size,when(i),i.dir,i.shared,i.link,i.image]})];
    buildBody=function(){
      var twins={};
      list.forEach(function(i){var stem=stemOf(i.name);twins[stem]=(twins[stem]||0)+1});
      var listbox=el('div',{class:asList?'fi-list':'fi-grid',role:'listbox','aria-multiselectable':'true','aria-label':searching?t('Søgeresultater'):folderTitle()},page.map(function(i){return tile(i,twins)}));
      var more=null;
      if(list.length>limit){
        more=el('button',{type:'button',class:'btn fi-more',onclick:function(){limit+=STEP;drawAll()}},t('Vis flere ({0} tilbage)',KW.num(list.length-limit,0)));
        if(seen){var watcher=new IntersectionObserver(function(hits){if(hits[0].isIntersecting){watcher.disconnect();limit+=STEP;drawAll()}},{rootMargin:'400px'});watcher.observe(more)}
      }
      return [asList?columns():null,listbox,more];
    };
  }
  var sig=JSON.stringify(key);
  if(painted!==sig){
    var had=body.contains(document.activeElement)&&document.activeElement.getAttribute('data-path');
    painted=sig;
    if(seen)seen.disconnect();
    body.replaceChildren();
    KW.add(body,buildBody());
    var first=body.querySelector('.fi-item'),node=nodeOf(active)||first;
    if(node){node.tabIndex=0;active=node.dataset.path}
    if(had&&nodeOf(had))nodeOf(had).focus({preventScroll:true});
  }
  drawFoot();
}
function drawFoot(){
  var out=[],all=items(),hidden=all.filter(function(i){return i.hidden}).length;
  if(!searching&&folder&&!loading&&!loadError){
    if(folder.truncated)out.push(el('span',null,t('Kun de første {0} af {1} vises. Søg for at finde resten.',KW.num(folder.entries.length,0),KW.num(folder.total,0))));
    if(hidden)out.push(el('span',null,hidden===1?t('1 skjult fil'):t('{0} skjulte filer',hidden)),
      el('button',{type:'button',onclick:function(){showHidden=!showHidden;pruneSelection();drawAll()}},showHidden?t('Skjul'):t('Vis')));
  }
  KW.region(foot,[hidden,showHidden,searching,loading,folder&&folder.truncated,folder&&folder.total],function(){return out});
}
function nodeOf(path){
  if(!path)return null;
  var all=body.querySelectorAll('.fi-item');
  for(var i=0;i<all.length;i++)if(all[i].dataset.path===path)return all[i];
  return null;
}
function drawAll(){if(!main)return;drawSide();drawHead();drawBanners();drawContent();drawSelection()}
function setView(name){view=name;keep('kw-files-view',name);drawAll()}

/* ---------- choosing ---------- */
function chosen(){return shown().filter(function(i){return sel.has(i.path)})}
function pruneSelection(){
  var have=new Set(shown().map(function(i){return i.path}));
  sel.forEach(function(p){if(!have.has(p))sel.delete(p)});
}
function drawSelection(){
  if(!main)return;
  var all=body.querySelectorAll('.fi-item'),list=body.querySelector('[role=listbox]');
  for(var i=0;i<all.length;i++)all[i].setAttribute('aria-selected',String(sel.has(all[i].dataset.path)));
  if(list)list.classList.toggle('fi-picking',sel.size>0);
  var what=chosen();
  selBar.hidden=!what.length&&!busy;
  if(selBar.hidden){delete selBar.dataset.sig;selBar.replaceChildren();placeUploads();return}
  var write=canWrite(),locked=what.some(function(x){return x.shared}),odd=what.some(function(x){return x.unusable});
  var plain=!what.some(function(x){return x.link||x.other}),one=what.length===1;
  var sameDir=what.every(function(x){return parent(x.path)===parent(what[0]&&what[0].path||'')});
  var downloadable=!odd&&(one?plain:sameDir&&what.length<=MAX_ZIP);
  var why=odd?t('Et navn kan ikke læses. Det kan kun håndteres sammen med sin mappe.'):locked?t('En delt mappe kan ikke flyttes, omdøbes eller slettes. Fjern delingen først.'):
    !one&&!sameDir?t('Hent én ad gangen, når filerne ligger i forskellige mapper.'):what.length>MAX_ZIP?t('Der kan hentes højst {0} ad gangen. Hent hele mappen i stedet.',MAX_ZIP):'';
  KW.region(selBar,[what.map(function(x){return x.path}),write,locked,odd,plain,sameDir,cur.trash,busy],function(){
    function button(ico,label,fn,extra){return el('button',Object.assign({type:'button',class:'btn',onclick:fn,disabled:!!busy},extra||{}),KW.icon(ico),el('span',null,label))}
    var head=el('b',null,el('span',{role:'status'},busy?busy:what.length===1?t('1 valgt'):t('{0} valgt',what.length)),
      el('button',{type:'button',class:'btn',title:t('Fravælg alle'),'aria-label':t('Fravælg alle'),onclick:clearSelection},KW.icon('x')));
    var acts=[];
    if(cur.trash){
      if(write&&!odd)acts.push(button('arrow-back-up',t('Gendan'),function(){restore(what)}),button('trash',t('Slet for altid'),function(){purge(what)}));
      if(downloadable)acts.push(button('download',t('Hent ned'),function(){download(what)}));
    }else{
      if(downloadable)acts.push(button('download',t('Hent ned'),function(){download(what)}));
      if(write&&one&&!locked&&!odd)acts.push(button('pencil',t('Omdøb'),function(){rename(what[0])}));
      if(write&&!locked&&!odd)acts.push(button('folder-move',t('Flyt'),function(){transfer('move',what)}));
      if(!odd)acts.push(button('copy',t('Kopiér'),function(){transfer('copy',what)}));
      if(write&&!locked&&!odd)acts.push(button('trash',t('Slet'),function(){remove(what)}));
    }
    return [head,acts,why?el('span',{class:'why'},why):null];
  });
  placeUploads();
}
function clearSelection(){sel.clear();anchor='';drawSelection()}
function toggle(path){if(sel.has(path))sel.delete(path);else sel.add(path);anchor=path;drawSelection()}
function only(path){sel.clear();sel.add(path);anchor=path;drawSelection()}
function range(path,add){
  var list=shown().map(function(i){return i.path}),a=list.indexOf(anchor),b=list.indexOf(path);
  if(a<0||b<0){only(path);return}
  if(!add)sel.clear();
  list.slice(Math.min(a,b),Math.max(a,b)+1).forEach(function(p){sel.add(p)});
  drawSelection();
}
function selectAll(){shown().forEach(function(i){sel.add(i.path)});drawSelection()}
function itemAt(path){return shown().filter(function(i){return i.path===path})[0]||null}

/* mouse: click chooses, double click opens. Touch: tap opens, a long press starts choosing. */
var press=0,pressAt=null,pressed=false,held=false,quiet=0;
/* The bar of actions can appear under the finger that is still down after a long press: letting go must not press it. */
document.addEventListener('pointerup',function(){if(held){held=false;quiet=Date.now()+500}},true);
document.addEventListener('pointercancel',function(){if(held){held=false;quiet=Date.now()+500}},true);
document.addEventListener('pointerdown',function(e){pointer=e.pointerType||'mouse'},true);
function endPress(){clearTimeout(press);press=0}
function wire(node,path){
  node.addEventListener('pointerdown',function(e){
    pressed=false;
    if(e.pointerType==='mouse')return;
    pressAt=[e.clientX,e.clientY];
    endPress();
    press=setTimeout(function(){pressed=true;held=true;toggle(path);if(navigator.vibrate)navigator.vibrate(15)},480);
  });
  node.addEventListener('pointermove',function(e){if(press&&pressAt&&Math.abs(e.clientX-pressAt[0])+Math.abs(e.clientY-pressAt[1])>10)endPress()});
  node.addEventListener('pointerup',endPress);
  node.addEventListener('pointercancel',endPress);
  node.addEventListener('click',function(e){
    closeMenu();
    if(pressed){pressed=false;return}
    setActive(path);
    if(e.target.closest('.fi-check')){toggle(path);return}
    if(pointer!=='mouse'){if(sel.size)toggle(path);else open(itemAt(path));return}
    if(e.shiftKey){range(path,e.ctrlKey||e.metaKey);return}
    if(e.ctrlKey||e.metaKey){toggle(path);return}
    if(e.detail<2)only(path);
  });
  node.addEventListener('dblclick',function(e){
    if(pointer!=='mouse'||e.target.closest('.fi-check')||e.ctrlKey||e.metaKey||e.shiftKey)return;
    open(itemAt(path));
  });
  node.addEventListener('focus',function(){setActive(path)});
  node.addEventListener('dragstart',function(e){
    if(!sel.has(path))only(path);
    var what=chosen().filter(function(x){return !x.shared&&!x.unusable});
    e.dataTransfer.effectAllowed='move';
    e.dataTransfer.setData('application/x-kw-files',JSON.stringify({root:cur.root,paths:what.map(function(x){return x.path})}));
    e.dataTransfer.setData('text/plain',what.map(function(x){return x.name}).join('\n'));
    var img=node.querySelector('.fi-pic');
    if(img)e.dataTransfer.setDragImage(img,30,30);
  });
}
function setActive(path){
  var old=nodeOf(active),node=nodeOf(path);
  if(old&&old!==node)old.tabIndex=-1;
  if(node)node.tabIndex=0;
  active=path;
}
function focusItem(path){var node=nodeOf(path);if(node){setActive(path);node.focus();node.scrollIntoView({block:'nearest'})}}
function emptyClick(e){
  closeMenu();
  if(!e.target.closest('.fi-item,button,a,input')&&sel.size&&pointer==='mouse')clearSelection();
}

/* ---------- opening ---------- */
function open(item){
  if(!item)return;
  if(item.unusable){KW.toast(t('Et navn kan ikke læses. Det kan kun håndteres sammen med sin mappe.'),'bad');return}
  if(item.dir){go(cur.root,item.path,cur.trash);return}
  if(item.image&&item.size<=25e6){preview(item);return}
  details(item);
}
function details(item){
  var rows=[[t('Størrelse'),item.size==null?'–':KW.size(item.size)],[t('Ændret'),dated(item.mtime)]];
  if(cur.trash&&item.deleted)rows.push([t('Slettet'),dated(item.deleted)]);
  rows.push([t('Ligger i'),[rootName(here()),parent(item.path)].filter(Boolean).join(' / ')]);
  var foot=[],d;
  if(item.hit)foot.push(el('button',{type:'button',class:'btn left',onclick:function(){d.close();reveal(item)}},t('Vis i mappen')));
  if(cur.trash&&canWrite())foot.push(el('button',{type:'button',class:'btn',onclick:function(){d.close();restore([item])}},KW.icon('arrow-back-up'),t('Gendan')));
  if(!item.link&&!item.other)foot.push(el('button',{type:'button',class:'btn primary',onclick:function(){d.close();download([item])}},KW.icon('download'),t('Hent ned')));
  var note=item.link?t('Genveje kan ikke åbnes eller følges.'):item.other?t('Det er ikke en almindelig fil, så den kan ikke hentes.'):'';
  d=KW.dialog({title:item.name,sub:note,body:el('dl',{class:'fi-facts'},rows.map(function(r){return [el('dt',null,r[0]),el('dd',null,r[1])]})),foot:foot.length?foot:null});
}
function reveal(item){
  var path=item.path;
  endSearch(true);
  go(cur.root,parent(path),false,{select:path,force:true});
}
function preview(first){
  var all=shown().filter(function(i){return i.image&&!i.unusable&&i.size<=25e6}),at=0,url=function(i){return fileUrl(i.path,'&thumb=1')};
  all.forEach(function(i,n){if(i.path===first.path)at=n});
  var count_=el('span',{class:'count'}),prev=el('button',{type:'button',class:'btn','aria-label':t('Forrige billede'),onclick:function(){step(-1)}},KW.icon('chevron-left')),
    next=el('button',{type:'button',class:'btn','aria-label':t('Næste billede'),onclick:function(){step(1)}},KW.icon('chevron-right'));
  var get=el('button',{type:'button',class:'btn',onclick:function(){download([all[at]])}},KW.icon('download'),t('Hent ned'));
  function then(fn){return function(){var item=all[at];d.close();fn([item])}}
  var back=cur.trash&&canWrite()?el('button',{type:'button',class:'btn',onclick:then(restore)},KW.icon('arrow-back-up'),t('Gendan')):null;
  var del=canWrite()?el('button',{type:'button',class:'btn danger',onclick:then(cur.trash?purge:remove)},KW.icon('trash'),cur.trash?t('Slet for altid'):t('Slet')):null;
  var d=KW.dialog({title:' ',sub:' ',body:[],foot:[prev,count_,next,get,back,del]});
  d.el.classList.add('fi-view');
  function step(by){at=(at+by+all.length)%all.length;show()}
  function show(){
    var item=all[at];
    d.set('title',item.name);
    var sub=d.el.querySelector('.dlg-h p');
    sub.textContent=[KW.size(item.size),dated(item.mtime)].join(' · ');
    d.el.setAttribute('aria-label',item.name);
    var img=el('img',{src:url(item),alt:item.name});
    img.addEventListener('error',function(){img.replaceWith(el('p',null,t('Billedet kan ikke vises. Hent det ned for at se det.')))});
    d.body.replaceChildren(img);
    count_.textContent=t('{0} af {1}',at+1,all.length);
    prev.hidden=next.hidden=count_.hidden=all.length<2;
  }
  d.el.addEventListener('keydown',function(e){
    if(all.length<2)return;
    if(e.key==='ArrowLeft'){e.preventDefault();step(-1)}else if(e.key==='ArrowRight'){e.preventDefault();step(1)}
  });
  show();
}

/* ---------- downloads ---------- */
function fetchFile(url){
  var a=el('a',{href:url,download:'',hidden:true});
  document.body.appendChild(a);a.click();a.remove();
}
function download(what){
  if(!what.length)return;
  if(what.length===1&&!what[0].dir){fetchFile(fileUrl(what[0].path));KW.toast(t('Henter {0}…',what[0].name));return}
  var dir=parent(what[0].path),url='/api/files/zip?root='+q(cur.root)+'&path='+q(dir)+(cur.trash?'&trash=1':'')+what.map(function(x){return '&name='+q(base(x.path))}).join('');
  if(what.length>MAX_ZIP||url.length>60000){KW.toast(t('Der kan hentes højst {0} ad gangen. Hent hele mappen i stedet.',MAX_ZIP),'bad');return}
  fetchFile(url);
  KW.toast(t('Pakker en zip-fil. Den kommer i dine overførsler.'));
}

/* ---------- changes ---------- */
function post(fields){
  return KW.post('/api/server/action',Object.assign({'do':'files'},fields)).then(function(r){
    if(!r||r.ok===false)throw new Error(t(r&&r.error||'Det lykkedes ikke.'));
    return r;
  });
}
/* Changing anything in Time Machine's own folder is asked about first. */
function careful(then){
  if(!timeMachine()){then();return}
  KW.confirm({title:t('Ændr i Time Machines mappe?'),text:t('Her ligger sikkerhedskopier. Ændrer du noget, kan hele kopien blive ubrugelig.'),button:t('Fortsæt alligevel'),danger:true})
    .then(function(ok){if(ok)then()});
}
function tooMany(what){
  if(what.length<=MAX_ITEMS)return false;
  KW.toast(t('Vælg højst {0} ad gangen.',MAX_ITEMS),'bad');
  return true;
}
function after(){
  sel.clear();anchor='';
  if(searching)runSearch(query,true);
  load(true);
}
function act(label,fields,done,failed){
  busy=label;drawSelection();
  return post(fields).then(function(r){busy='';done(r)},function(e){busy='';if(failed&&failed(e.message))return;KW.toast(e.message,'bad')})
    .then(function(){after();drawSelection()});
}
function nameDialog(o){
  var input=el('input',{class:'field',type:'text',id:'fiName',maxlength:'200',autocomplete:'off',spellcheck:'false',value:o.value||''});
  var error=el('div',{class:'msg error',role:'alert',hidden:true});
  var ok=el('button',{type:'submit',class:'btn primary',form:'fiNameForm'},o.button);
  var no=el('button',{type:'button',class:'btn'},t('Annullér'));
  var form=el('form',{id:'fiNameForm'},el('label',{'for':'fiName'},t('Navn')),input,error);
  var d=KW.dialog({title:o.title,sub:o.sub,body:form,foot:[no,ok]});
  d.el.classList.add('fi-dlg');
  no.addEventListener('click',d.close);
  function check(){var v=input.value;ok.disabled=!v.trim()||v.indexOf('/')>=0||v==='.'||v==='..';error.hidden=v.indexOf('/')<0;if(v.indexOf('/')>=0)error.textContent=t('Et navn må ikke indeholde /.')}
  input.addEventListener('input',check);
  form.addEventListener('submit',function(e){
    e.preventDefault();
    if(ok.disabled)return;
    ok.disabled=true;
    o.save(input.value.trim()).then(function(){d.close()},function(err){error.textContent=err.message;error.hidden=false;ok.disabled=false;input.focus()});
  });
  check();
  input.focus();
  var dot=o.value&&!o.isDir?o.value.lastIndexOf('.'):-1;
  input.setSelectionRange(0,dot>0?dot:input.value.length);
}
function newFolder(){
  if(!writable())return;
  var root=cur.root,path=cur.path;
  careful(function(){
    nameDialog({title:t('Ny mappe'),button:t('Opret'),value:t('Ny mappe'),isDir:true,save:function(name){
      return post({verb:'mkdir',root:root,path:path,name:name}).then(function(){
        sel.clear();
        load(true,{select:join(path,name)});
      });
    }});
  });
}
function rename(item){
  careful(function(){
    var root=cur.root;
    nameDialog({title:t('Omdøb'),button:t('Gem'),value:item.name,isDir:item.dir,save:function(name){
      return post({verb:'rename',root:root,path:item.path,name:name}).then(function(){
        sel.clear();
        if(searching)runSearch(query,true);
        load(true,{select:join(parent(item.path),name)});
      });
    }});
  });
}
function paths(what){return what.map(function(x){return x.path})}
function namesLine(what){return what.length===1?'“'+what[0].name+'”':count(what.length)}
function remove(what){
  if(tooMany(what))return;
  careful(function(){
    var root=cur.root;
    KW.confirm({title:t('Læg {0} i papirkurven?',namesLine(what)),text:t('Du kan gendanne det fra papirkurven.'),button:t('Læg i papirkurven'),danger:true}).then(function(ok){
      if(!ok)return;
      act(t('Sletter…'),{verb:'delete',root:root,paths:paths(what)},function(){KW.toast(t('Lagt i papirkurven'))},function(message){
        var noBin=NO_TRASH.some(function(k){return message.indexOf(t(k))===0||message.indexOf(k)===0});
        if(!noBin)return false;
        KW.confirm({title:t('Slet {0} for altid?',namesLine(what)),text:t('Papirkurven kan ikke bruges her. Det, du sletter, kan ikke gendannes.'),button:t('Slet for altid'),danger:true}).then(function(yes){
          if(yes)start_({verb:'purge',root:root,paths:paths(what),trash:false});
        });
        return true;
      });
    });
  });
}
function restore(what){
  if(tooMany(what))return;
  careful(function(){
    act(t('Gendanner…'),{verb:'restore',root:cur.root,paths:paths(what)},function(){KW.toast(what.length===1?t('{0} er gendannet',what[0].name):t('{0} ting er gendannet',what.length))});
  });
}
function purge(what){
  if(tooMany(what))return;
  var root=cur.root;
  KW.confirm({title:t('Slet {0} for altid?',namesLine(what)),text:t('Det kan ikke fortrydes.'),button:t('Slet for altid'),danger:true}).then(function(ok){
    if(ok)start_({verb:'purge',root:root,paths:paths(what),trash:true});
  });
}
function emptyTrash(){
  var root=cur.root;
  KW.confirm({title:t('Tøm papirkurven?'),text:t('Alt i papirkurven i {0} slettes for altid. Det kan ikke fortrydes.',rootName(here())),button:t('Tøm papirkurven'),danger:true}).then(function(ok){
    if(ok)start_({verb:'empty',root:root});
  });
}
/* Sends something that may become a job, and follows it. */
function start_(fields,okText){
  busy=t('Arbejder…');drawSelection();
  return post(fields).then(function(r){
    busy='';sel.clear();
    if(r.job){jobFail=null;jobNote='';follow({id:r.job,what:'file-'+(fields.verb==='purge'||fields.verb==='empty'?'delete':fields.verb),label:fields.paths?base(fields.paths[0])+(fields.paths.length>1?' (+'+(fields.paths.length-1)+')':''):'Papirkurven',state:'queued'})}
    else if(okText)KW.toast(okText);
    after();
  },function(e){busy='';KW.toast(e.message,'bad');after()});
}

/* ---------- where to move or copy to ---------- */
function transfer(verb,what){
  if(tooMany(what))return;
  var from={root:cur.root,path:searching?null:cur.path},move=verb==='move';
  var run=function(){
    var to={root:from.root,path:cur.path},data=null,problem='',n=0,making=false;
    var rootsBar=el('div',{class:'fi-pick-roots',role:'group','aria-label':t('Steder')}),trail=el('nav',{class:'fi-crumbs','aria-label':t('Sti')}),
      list=el('ul',{class:'fi-pick'}),why=el('p',{class:'fi-pick-why',role:'status'});
    var ok=el('button',{type:'button',class:'btn primary'},move?t('Flyt hertil'):t('Kopiér hertil')),no=el('button',{type:'button',class:'btn'},t('Annullér')),
      make=el('button',{type:'button',class:'btn left'},KW.icon('folder-plus'),t('Ny mappe'));
    var d=KW.dialog({title:move?t('Flyt {0}',namesLine(what)):t('Kopiér {0}',namesLine(what)),body:[rootsBar,trail,list,why],foot:[make,no,ok]});
    d.el.classList.add('fi-dlg');
    no.addEventListener('click',d.close);
    function blocked(path){return to.root===from.root&&what.some(function(x){return x.dir&&inside(path,x.path)})}
    function reason(){
      if(problem)return problem;
      if(!data)return t('Henter…');
      if(!data.writable)return t('Her kan du ikke lægge noget: ingen adgang til at skrive.');
      if(blocked(to.path))return t('En mappe kan ikke lægges ind i sig selv.');
      if(move&&to.root===from.root&&what.every(function(x){return parent(x.path)===to.path}))return t('Det ligger allerede i den mappe.');
      return '';
    }
    function draw(){
      var r=rootOf(to.root),parts=to.path?to.path.split('/'):[];
      rootsBar.replaceChildren.apply(rootsBar,roots.filter(function(x){return !x.error}).map(function(x){
        return el('button',{type:'button','aria-pressed':String(x.id===to.root),onclick:function(){visit(x.id,'')}},rootName(x));
      }));
      trail.replaceChildren();
      [rootName(r)].concat(parts).forEach(function(label,i){
        if(i)trail.appendChild(KW.icon('chevron-right'));
        trail.appendChild(el('button',{type:'button',onclick:function(){visit(to.root,parts.slice(0,i).join('/'))}},label));
      });
      trail.scrollLeft=trail.scrollWidth;
      list.replaceChildren();
      if(making){
        var input=el('input',{class:'field',type:'text',maxlength:'200',value:t('Ny mappe'),'aria-label':t('Navn på den nye mappe')});
        var form=el('form',{style:'display:flex;gap:8px;padding:6px'},input,el('button',{type:'submit',class:'btn primary'},t('Opret')));
        form.addEventListener('submit',function(e){
          e.preventDefault();
          var name=input.value.trim();
          if(!name)return;
          post({verb:'mkdir',root:to.root,path:to.path,name:name}).then(function(){making=false;visit(to.root,join(to.path,name))},function(err){why.textContent=err.message});
        });
        list.appendChild(el('li',null,form));
        setTimeout(function(){input.focus();input.select()},0);
      }
      if(data){
        var dirs=data.entries.filter(function(e){return e.dir&&!e.unusable&&!e.hidden});
        dirs.forEach(function(e){
          var path=join(to.path,e.name);
          list.appendChild(el('li',null,el('button',{type:'button',disabled:blocked(path),onclick:function(){visit(to.root,path)}},drawing(e),el('span',null,e.name))));
        });
        if(!dirs.length&&!making)list.appendChild(el('li',{class:'fi-note'},t('Ingen mapper her.')));
      }else if(!problem)list.appendChild(el('li',{class:'fi-note'},t('Henter…')));
      var text=reason();
      why.textContent=data||problem?text:'';
      ok.disabled=!!text;
      make.disabled=!data||!data.writable;
    }
    function visit(root,path){
      to={root:root,path:path};data=null;problem='';making=false;
      var mine=++n;
      draw();
      KW.get('/api/files/list?root='+q(root)+'&path='+q(path)+'&trash=0').then(function(r){
        if(mine!==n)return;
        if(r.ok)data=r.folder;else problem=t(r.error||'Det lykkedes ikke.');
        draw();
      },function(e){if(mine===n){problem=e.message;draw()}});
    }
    make.addEventListener('click',function(){making=true;draw()});
    ok.addEventListener('click',function(){
      if(reason())return;
      var fields={verb:verb,root:from.root,paths:paths(what),to_root:to.root,to:to.path};
      var target=rootOf(to.root),name=to.path?base(to.path):rootName(target);
      var send=function(){d.close();start_(fields,t('{0} er flyttet til {1}',namesLine(what),name))};
      if(target&&target.time_machine&&to.root!==from.root){
        KW.confirm({title:t('Ændr i Time Machines mappe?'),text:t('Her ligger sikkerhedskopier. Ændrer du noget, kan hele kopien blive ubrugelig.'),button:t('Fortsæt alligevel'),danger:true}).then(function(yes){if(yes)send()});
      }else send();
    });
    visit(to.root,to.path);
  };
  if(move)careful(run);else run();
}

/* ---------- jobs ---------- */
function dismissed(){try{return JSON.parse(sessionStorage.getItem('kw-files-done')||'[]')}catch(e){return []}}
function dismissJob(id){try{sessionStorage.setItem('kw-files-done',JSON.stringify(dismissed().concat(id).slice(-20)))}catch(e){}}
function follow(j){job=j;clearTimeout(jobTimer);drawBanners();jobTimer=setTimeout(pollJob,600)}
function pollJob(){
  if(!job)return;
  var id=job.id;
  KW.get('/api/files/job?id='+q(id)).then(function(r){
    if(!job||job.id!==id)return;
    if(!r.ok){
      job.lost=true;job.tries=(job.tries||0)+1;
      if(job.tries>5){jobFail=Object.assign({},job,{error:r.error});job=null}
    }else if(r.job.state==='running'||r.job.state==='queued'){job=r.job}
    else{
      job=null;
      if(r.job.state==='ok'){
        dismissJob(id);
        jobNote=r.job.note||'';
        KW.toast(emptying(r.job)?t('Papirkurven er nu tømt'):t(JOB_DONE[r.job.what]||'Færdig')+': '+jobName(r.job));
      }else jobFail=r.job;
      after();
    }
    drawBanners();
    if(job)jobTimer=setTimeout(pollJob,job.lost?3000:1000);
  },function(){
    if(!job||job.id!==id)return;
    job.lost=true;drawBanners();jobTimer=setTimeout(pollJob,3000);
  });
}
function cancelJob(button){
  if(!job)return;
  var id=job.id;
  button.disabled=true;
  post({verb:'cancel',id:id}).then(function(){
    dismissJob(id);
    job=null;clearTimeout(jobTimer);KW.toast(t('Stoppet'));after();drawBanners();
  },function(e){button.disabled=false;KW.toast(e.message,'bad')});
}
function findJobs(){
  KW.get('/api/files/jobs').then(function(r){
    if(!r.ok)return;
    var going=r.jobs.filter(function(j){return j.state==='running'||j.state==='queued'})[0];
    var hidden=dismissed(),recent=Date.now()-3600e3;
    var failed=r.jobs.filter(function(j){return j.state==='failed'&&hidden.indexOf(j.id)<0&&Date.parse(String(j.finished||j.started).replace(/([+-]\d\d)(\d\d)$/,'$1:$2'))>recent})[0];
    if(going&&!job)follow(going);
    jobFail=failed||null;
    drawBanners();
  },function(){});
}

/* ---------- uploads ---------- */
var panel=null,panelRows=new Map(),upSeq=0;
function pending(u){return u.state==='wait'||u.state==='up'||u.state==='save'}
function uploading(){return uploads.some(pending)}
window.addEventListener('beforeunload',function(e){if(uploading()){e.preventDefault();e.returnValue=''}});
function listOf(root,path){
  return KW.get('/api/files/list?root='+q(root)+'&path='+q(path)+'&trash=0').then(function(r){
    if(!r.ok)throw new Error(t(r.error||'Det lykkedes ikke.'));
    return r.folder;
  });
}
function numbered(name,taken){
  var n=2,out=name;
  while(taken[out.toLowerCase()]){out=name+' ('+n+')';n++}
  return out;
}
/* files: [{file, dir}] where dir is the folder below the target, "" for loose files; folders: the dirs to make. */
function addUploads(files,folders,root,path){
  var target=rootOf(root);
  if(!target)return;
  var go_=function(){
    listOf(root,path).then(function(list){
      if(!list.writable)throw new Error(t('Her kan du ikke lægge filer op: ingen adgang til at skrive.'));
      var taken={},byName={};
      list.entries.forEach(function(e){taken[e.name.toLowerCase()]=true;byName[e.name]=e});
      var renamed={};
      folders.forEach(function(dir){
        if(dir.indexOf('/')>=0)return;
        renamed[dir]=numbered(dir,taken);
        taken[renamed[dir].toLowerCase()]=true;
      });
      var fixed=function(dir){
        if(!dir)return '';
        var parts=dir.split('/');
        parts[0]=renamed[parts[0]]||parts[0];
        return parts.join('/');
      };
      var clash=files.filter(function(f){return !f.dir&&byName[f.file.name]});
      return ask(clash,byName,rootName(target)).then(function(choice){
        if(!choice)return;
        var queue=files.filter(function(f){return !(choice==='skip'&&!f.dir&&byName[f.file.name])});
        var made=Promise.resolve(),failed={};
        folders.map(fixed).forEach(function(dir){
          made=made.then(function(){
            return post({verb:'mkdir',root:root,path:join(path,parent(dir)),name:base(dir)}).catch(function(e){failed[dir]=e.message});
          });
        });
        return made.then(function(){
          if(folders.length&&root===cur.root&&path===cur.path)load(true);
          Object.keys(failed).forEach(function(dir){KW.toast(t('Mappen {0} kunne ikke oprettes: {1}',dir,failed[dir]),'bad')});
          var label=[rootName(target)].concat(path?path.split('/'):[]).join(' / ');
          var tooBig=t('Filen er større end 50 GB. Del den op, eller kopiér den over netværksdelingen.'),room=list.free_gb!=null?list.free_gb*1e9:Infinity;
          queue.forEach(function(f){
            var dir=fixed(f.dir);
            var u={id:++upSeq,file:f.file,name:f.file.name,root:root,path:join(path,dir),to:dir?label+' / '+dir:label,
              replace:choice==='replace'&&!f.dir&&!!byName[f.file.name]&&!byName[f.file.name].dir,loaded:0,state:'wait',error:''};
            if(failed[dir]){u.state='fail';u.error=failed[dir]}
            else if(f.file.size>MAX_UPLOAD){u.state='fail';u.error=tooBig;u.final=true}
            else if(f.file.size>room){u.state='fail';u.error=t('Der er ikke plads nok på drevet.')}
            else room-=f.file.size;
            uploads.push(u);
          });
          clearTimeout(upHide);
          upFolded=queue.length>3&&matchMedia('(max-width:760px)').matches;
          drawUploads();
          pumpUploads();
        });
      });
    }).catch(function(e){KW.toast(e.message,'bad')});
  };
  if(target.time_machine)KW.confirm({title:t('Ændr i Time Machines mappe?'),text:t('Her ligger sikkerhedskopier. Ændrer du noget, kan hele kopien blive ubrugelig.'),button:t('Fortsæt alligevel'),danger:true}).then(function(ok){if(ok)go_()});
  else go_();
}
/* Names that are there already: keep both, replace, or leave them out. Resolves "keep", "replace", "skip" or nothing. */
function ask(clash,byName,where){
  if(!clash.length)return Promise.resolve('keep');
  return new Promise(function(resolve){
    var answer='';
    var names=clash.slice(0,5).map(function(f){return el('li',null,f.file.name)});
    if(clash.length>5)names.push(el('li',null,t('og {0} mere',clash.length-5)));
    var button=function(value,label,cls){return el('button',{type:'button',class:'btn'+(cls||''),onclick:function(){answer=value;d.close()}},label)};
    var canReplace=clash.some(function(f){return !byName[f.file.name].dir});
    var d=KW.dialog({title:clash.length===1?t('Filen findes allerede'):t('{0} filer findes allerede',clash.length),
      body:[el('ul',{style:'margin:0 0 10px;padding-left:20px;overflow-wrap:anywhere'},names),el('p',{class:'muted'},canReplace?t('Erstatter du, flyttes de gamle til papirkurven.'):t('Der ligger en mappe med samme navn, så filen får et nummer.'))],
      foot:[button('skip',t('Spring over'),' left'),canReplace?button('replace',t('Erstat')):null,button('keep',t('Behold begge'),' primary')],
      onclose:function(){resolve(answer)}});
  });
}
function pumpUploads(){
  var going=uploads.filter(function(u){return u.state==='up'||u.state==='save'}).length;
  uploads.forEach(function(u){
    if(going>=PARALLEL||u.state!=='wait'||u.later)return;
    going++;send(u);
  });
}
var reloadSoon=0;
function send(u){
  var x=new XMLHttpRequest(),meta=document.querySelector('meta[name="warden-csrf"]');
  u.state='up';u.loaded=0;u.error='';u.xhr=x;
  x.open('POST','/api/files/upload?root='+q(u.root)+'&path='+q(u.path)+'&name='+q(u.name)+(u.replace?'&replace=1':''));
  x.setRequestHeader('X-Warden-CSRF',meta?meta.content:'');
  x.upload.addEventListener('progress',function(e){u.loaded=e.loaded;if(e.loaded>=u.file.size)u.state='save';drawUploads()});
  x.upload.addEventListener('load',function(){if(u.state==='up'){u.state='save';drawUploads()}});
  function end(state,error){
    u.state=state;u.error=error||'';u.xhr=null;
    drawUploads();pumpUploads();settle();
  }
  x.addEventListener('load',function(){
    var r=null;
    try{r=JSON.parse(x.responseText)}catch(e){}
    if(x.status===200&&r&&r.ok){
      u.saved=r.file&&r.file.name;
      if(u.root===cur.root&&u.path===cur.path&&!cur.trash){clearTimeout(reloadSoon);reloadSoon=setTimeout(function(){load(true)},400)}
      end('done');
    }else if(x.status===503&&r&&(u.tries=(u.tries||0)+1)<20){
      u.state='wait';u.later=true;u.xhr=null;drawUploads();
      setTimeout(function(){u.later=false;pumpUploads()},3000);
    }else if(x.status===403)end('fail',t('Siden er for gammel. Genindlæs siden og prøv igen.'));
    else if(x.status===401)end('fail',t('Log ind igen, og prøv så en gang til.'));
    else end('fail',t(r&&r.error||'Overførslen blev afbrudt, før hele filen var modtaget. Prøv igen.'));
  });
  x.addEventListener('error',function(){end('fail',t('Overførslen blev afbrudt, før hele filen var modtaget. Prøv igen.'))});
  x.addEventListener('abort',function(){
    end('cancel');
    clearTimeout(reloadSoon);reloadSoon=setTimeout(function(){load(true)},1200);
  });
  x.send(u.file);
  drawUploads();
}
function cancelUpload(u){
  if(u.xhr)u.xhr.abort();
  else{u.state='cancel';drawUploads();pumpUploads();settle()}
}
function closeUploads(){uploads=uploads.filter(pending);drawUploads()}
/* When everything went well the panel leaves by itself. */
function settle(){
  if(uploading())return;
  if(uploads.every(function(u){return u.state==='done'}))upHide=setTimeout(closeUploads,6000);
}
function statusText(u){
  if(u.state==='wait')return t('Venter på tur')+' · '+KW.size(u.file.size);
  if(u.state==='up')return t('{0} af {1}',KW.size(u.loaded),KW.size(u.file.size));
  if(u.state==='save')return t('Gemmer på drevet…');
  if(u.state==='done')return u.saved&&u.saved!==u.name?t('Gemt som {0}',u.saved):t('Lagt op')+' · '+KW.size(u.file.size);
  if(u.state==='cancel')return t('Stoppet');
  return u.error;
}
function uploadRow(u){
  var name=el('b',null,u.name),note=el('small'),bar=el('progress',{max:'1','aria-label':u.name}),acts=el('span',{class:'acts'});
  var node=el('li',{title:u.to},name,note,bar,acts);
  return {node:node,note:note,bar:bar,acts:acts,state:''};
}
/* The panel of uploads floats; it must never lie over the bar of actions for the chosen files. */
function placeUploads(){
  if(!panel)return;
  panel.style.bottom=panel.style.maxHeight='';
  if(!selBar||selBar.hidden)return;
  var bar=selBar.getBoundingClientRect(),own=panel.getBoundingClientRect();
  if(own.bottom<=bar.top-8||own.left>=bar.right||own.right<=bar.left)return;
  panel.style.bottom=Math.round(innerHeight-bar.top+8)+'px';
  panel.style.maxHeight=Math.max(120,Math.round(Math.min(own.height,bar.top-16)))+'px';
}
addEventListener('resize',placeUploads);
addEventListener('scroll',placeUploads,{capture:true,passive:true});
function drawUploads(){
  if(!uploads.length){if(panel){panel.remove();panel=null;panelRows.clear()}return}
  if(!panel){
    var head=el('b',{role:'status'}),where=el('small'),total=el('progress',{max:'1','aria-label':t('Overførsler i alt')});
    var stop=el('button',{type:'button',class:'btn quiet',onclick:function(){uploads.filter(pending).forEach(function(u){if(u.state==='wait')u.state='cancel'});uploads.filter(pending).forEach(cancelUpload);drawUploads()}},t('Stop alle'));
    var fold=el('button',{type:'button',class:'iconbtn fi-fold','aria-label':t('Skjul filerne'),onclick:function(){upFolded=!upFolded;drawUploads()}},KW.icon('chevron-down'));
    var shut=el('button',{type:'button',class:'iconbtn','aria-label':t('Luk'),onclick:closeUploads},KW.icon('x'));
    panel=el('section',{class:'fi-up','aria-label':t('Overførsler')},el('header',null,el('div',null,head,where),stop,fold,shut),total,el('ul'));
    panel.parts={head:head,where:where,total:total,stop:stop,fold:fold,shut:shut,list:panel.lastChild};
    panelRows.clear();
    document.body.appendChild(panel);
  }
  var p=panel.parts,open_=uploads.filter(pending),failed=uploads.filter(function(u){return u.state==='fail'}).length,done=uploads.filter(function(u){return u.state==='done'}).length;
  var live=uploads.filter(function(u){return u.state!=='cancel'&&u.state!=='fail'});
  var size=live.reduce(function(a,u){return a+u.file.size},0),sent=live.reduce(function(a,u){return a+(u.state==='done'||u.state==='save'?u.file.size:u.loaded)},0);
  var share=size?sent/size:1;
  var headText=open_.length?(open_.length===1?t('Lægger 1 fil op'):t('Lægger {0} filer op',open_.length))+' · '+Math.floor(share*100)+' %':
    failed?(failed===1?t('1 fil blev ikke lagt op'):t('{0} filer blev ikke lagt op',failed)):done===1?t('1 fil er lagt op'):done?t('{0} filer er lagt op',done):t('Stoppet');
  if(p.head.textContent!==headText)p.head.textContent=headText;
  p.where.textContent=t('til {0}',uploads[uploads.length-1].to)+(open_.length?' · '+t('Bliv på siden, til de er færdige.'):'');
  p.total.value=share;p.total.hidden=!open_.length;
  p.stop.hidden=!open_.length;p.shut.hidden=!!open_.length;
  p.fold.setAttribute('aria-label',upFolded?t('Vis filerne'):t('Skjul filerne'));
  p.fold.setAttribute('aria-expanded',String(!upFolded));
  panel.classList.toggle('folded',upFolded);
  panelRows.forEach(function(row,id){if(!uploads.some(function(u){return u.id===id})){row.node.remove();panelRows.delete(id)}});
  uploads.forEach(function(u){
    var row=panelRows.get(u.id);
    if(!row){row=uploadRow(u);panelRows.set(u.id,row);p.list.appendChild(row.node)}
    row.note.textContent=statusText(u);
    row.bar.hidden=u.state!=='up'&&u.state!=='save';
    if(u.state==='save'||!u.file.size)row.bar.removeAttribute('value');else row.bar.value=u.loaded/u.file.size;
    if(row.state!==u.state){
      row.state=u.state;
      row.node.className=u.state;
      row.acts.replaceChildren();
      if(u.state==='save')row.acts.appendChild(el('span',{class:'iconbtn'},KW.icon('clock')));
      else if(pending(u))row.acts.appendChild(el('button',{type:'button',class:'iconbtn','aria-label':t('Stop {0}',u.name),title:t('Stop'),onclick:function(){cancelUpload(u)}},KW.icon('x')));
      else if(u.state==='done')row.acts.appendChild(el('span',{class:'iconbtn t-ok'},KW.icon('check')));
      else if(!u.final)row.acts.appendChild(el('button',{type:'button',class:'iconbtn','aria-label':t('Prøv {0} igen',u.name),title:t('Prøv igen'),onclick:function(){u.tries=0;u.state='wait';clearTimeout(upHide);drawUploads();pumpUploads()}},KW.icon('refresh')));
    }
  });
  placeUploads();
}

/* ---------- dropping ---------- */
var overlay=null,overTimer=0;
function hasType(e,type){return Array.prototype.indexOf.call(e.dataTransfer&&e.dataTransfer.types||[],type)>=0}
function hideOverlay(){clearTimeout(overTimer);if(overlay){overlay.remove();overlay=null}}
function refusal(){
  if(!main||!here()||here().error)return t('Her kan du ikke lægge filer op.');
  if(cur.trash)return t('Du kan ikke lægge filer op i papirkurven.');
  if(loading)return t('Vent, til mappen er hentet.');
  if(!folder||!folder.writable)return t('Her kan du ikke lægge filer op: ingen adgang til at skrive.');
  return '';
}
function showOverlay(where){
  var win=document.querySelector('.kw-win');
  if(!overlay){overlay=el('div',{class:'fi-over'},el('b'));win.appendChild(overlay)}
  var no=refusal();
  overlay.classList.toggle('no',!!no);
  overlay.firstChild.textContent=no||t('Slip for at lægge op i {0}',where||folderTitle());
  clearTimeout(overTimer);
  overTimer=setTimeout(hideOverlay,160);
}
function dropTarget(node,where){
  node.addEventListener('dragover',function(e){
    var own=hasType(e,'application/x-kw-files');
    if(!own&&!hasType(e,'Files'))return;
    var to=where(),target=rootOf(to.root);
    if(!target||!target.writable)return;
    if(own&&nodeOf(to.path)&&sel.has(to.path)&&to.root===cur.root)return;
    e.preventDefault();e.stopPropagation();
    e.dataTransfer.dropEffect=own?'move':'copy';
    node.classList.add('drop-on');
    if(!own)showOverlay(to.path?base(to.path):rootName(target));
  });
  node.addEventListener('dragleave',function(e){if(!node.contains(e.relatedTarget))node.classList.remove('drop-on')});
  node.addEventListener('drop',function(e){
    node.classList.remove('drop-on');
    var to=where();
    if(hasType(e,'application/x-kw-files')){
      e.preventDefault();e.stopPropagation();
      var drag=null;
      try{drag=JSON.parse(e.dataTransfer.getData('application/x-kw-files'))}catch(err){return}
      if(!drag.paths.length||(drag.root===to.root&&drag.paths.every(function(p){return parent(p)===to.path||inside(to.path,p)})))return;
      careful(function(){
        var target=rootOf(to.root),name=to.path?base(to.path):rootName(target);
        start_({verb:'move',root:drag.root,paths:drag.paths,to_root:to.root,to:to.path},t('{0} er flyttet til {1}',drag.paths.length===1?'“'+base(drag.paths[0])+'”':count(drag.paths.length),name));
      });
    }else if(hasType(e,'Files')){
      e.preventDefault();e.stopPropagation();hideOverlay();
      receive(e.dataTransfer,to.root,to.path);
    }
  });
}
document.addEventListener('dragover',function(e){
  if(!hasType(e,'Files'))return;
  e.preventDefault();
  if(document.querySelector('dialog[open]')||!main){e.dataTransfer.dropEffect='none';return}
  e.dataTransfer.dropEffect=refusal()?'none':'copy';
  showOverlay();
});
document.addEventListener('drop',function(e){
  if(!hasType(e,'Files'))return;
  e.preventDefault();hideOverlay();
  if(document.querySelector('dialog[open]'))return;
  var no=refusal();
  if(no){KW.toast(no,'bad');return}
  receive(e.dataTransfer,cur.root,cur.path);
});
document.addEventListener('dragend',function(){var on=document.querySelectorAll('.drop-on');for(var i=0;i<on.length;i++)on[i].classList.remove('drop-on')});
/* Dropped folders are walked, so their files keep their places. */
function receive(data,root,path){
  var entries=Array.prototype.slice.call(data.items||[]).map(function(i){return i.kind==='file'&&i.webkitGetAsEntry?i.webkitGetAsEntry():null}).filter(Boolean);
  var plain=Array.prototype.slice.call(data.files||[]);
  if(!entries.some(function(e){return e.isDirectory})){
    if(plain.length)addUploads(plain.map(function(f){return {file:f,dir:''}}),[],root,path);
    return;
  }
  var files=[],folders=[];
  function walk(entry,dir){
    if(files.length+folders.length>2000)return Promise.reject(new Error(t('Der er for mange filer. Kopiér mappen over netværksdelingen i stedet.')));
    if(entry.isFile)return new Promise(function(ok,no){entry.file(function(f){files.push({file:f,dir:dir});ok()},no)});
    var below=dir?dir+'/'+entry.name:entry.name,reader=entry.createReader();
    folders.push(below);
    var next=function(){
      return new Promise(function(ok,no){reader.readEntries(ok,no)}).then(function(batch){
        if(!batch.length)return;
        return batch.reduce(function(p,child){return p.then(function(){return walk(child,below)})},Promise.resolve()).then(next);
      });
    };
    return next();
  }
  entries.reduce(function(p,e){return p.then(function(){return walk(e,'')})},Promise.resolve()).then(function(){
    addUploads(files,folders,root,path);
  }).catch(function(e){KW.toast(e&&e.message||t('Mappen kunne ikke læses.'),'bad')});
}

/* ---------- right click ---------- */
var menu=null,menuBack=null;
function closeMenu(focus){
  if(!menu)return;
  menu.remove();menu=null;
  if(focus&&menuBack&&menuBack.isConnected)menuBack.focus();
}
function contextMenu(e){
  if(e.target.closest('input,.fi-sel,.fi-side,.fi-tools'))return;
  e.preventDefault();
  if(pointer!=='mouse')return;
  closeMenu();
  var node=e.target.closest('.fi-item'),list=[],what;
  if(node){
    var path=node.dataset.path;
    if(!sel.has(path))only(path);
    what=chosen();
    var one=what.length===1,write=canWrite(),locked=what.some(function(x){return x.shared}),odd=what.some(function(x){return x.unusable});
    var plain=!what.some(function(x){return x.link||x.other}),sameDir=what.every(function(x){return parent(x.path)===parent(what[0].path)});
    if(one)list.push([what[0].dir?'folder':'eye',what[0].dir?t('Åbn'):what[0].image?t('Vis billede'):t('Oplysninger'),function(){open(what[0])}]);
    if(one&&searching)list.push(['folder',t('Vis i mappen'),function(){reveal(what[0])}]);
    if(!odd&&(one?plain:sameDir&&what.length<=MAX_ZIP))list.push(['download',t('Hent ned'),function(){download(what)}]);
    if(cur.trash){
      if(write&&!odd)list.push(['arrow-back-up',t('Gendan'),function(){restore(what)}],['trash',t('Slet for altid'),function(){purge(what)},'danger']);
    }else{
      if(write&&one&&!locked&&!odd)list.push(['pencil',t('Omdøb'),function(){rename(what[0])}]);
      if(write&&!locked&&!odd)list.push(['folder-move',t('Flyt'),function(){transfer('move',what)}]);
      if(!odd)list.push(['copy',t('Kopiér'),function(){transfer('copy',what)}]);
      if(write&&!locked&&!odd)list.push(['trash',t('Slet'),function(){remove(what)},'danger']);
    }
  }else{
    if(!here()||here().error||loading||loadError)return;
    if(writable())list.push(['folder-plus',t('Ny mappe'),newFolder],['upload',t('Læg filer op'),function(){picker.value='';picker.click()}]);
    if(shown().length)list.push(['select-all',t('Vælg alle'),selectAll]);
    list.push(['refresh',t('Hent listen igen'),function(){if(searching)runSearch(query,true);else load(true)}]);
  }
  if(!list.length)return;
  menuBack=document.activeElement;
  menu=el('div',{class:'fi-menu',role:'menu','data-open':true},list.map(function(row){
    return el('button',{type:'button',role:'menuitem',class:row[3]||null,onclick:function(){closeMenu();row[2]()}},KW.icon(row[0]),row[1]);
  }));
  document.body.appendChild(menu);
  var x=e.clientX,y=e.clientY;
  if(!x&&!y){var r=(node||body).getBoundingClientRect();x=r.left+20;y=r.top+20}
  menu.style.left=Math.max(8,Math.min(x,innerWidth-menu.offsetWidth-8))+'px';
  menu.style.top=Math.max(8,Math.min(y,innerHeight-menu.offsetHeight-8))+'px';
  menu.querySelector('button').focus();
  menu.addEventListener('keydown',function(ev){
    var all=Array.prototype.slice.call(menu.querySelectorAll('button')),at=all.indexOf(document.activeElement);
    if(ev.key==='Escape'){ev.preventDefault();ev.stopPropagation();closeMenu(true)}
    else if(ev.key==='ArrowDown'||ev.key==='ArrowUp'){ev.preventDefault();all[(at+(ev.key==='ArrowDown'?1:all.length-1))%all.length].focus()}
    else if(ev.key==='Tab')closeMenu();
  });
}
document.addEventListener('pointerdown',function(e){if(menu&&!menu.contains(e.target))closeMenu()});
window.addEventListener('resize',function(){closeMenu()});

/* ---------- keyboard ---------- */
function move(by,e){
  var all=Array.prototype.slice.call(body.querySelectorAll('.fi-item'));
  if(!all.length)return;
  var at=all.indexOf(nodeOf(active));
  if(at<0)at=0;
  var to=at;
  if(by==='home')to=0;
  else if(by==='end')to=all.length-1;
  else if(by==='left'||by==='right')to=at+(by==='left'?-1:1);
  else{
    var cols=all.filter(function(n){return n.offsetTop===all[0].offsetTop}).length;
    to=at+(by==='up'?-cols:cols);
    if(by==='down'&&to>=all.length&&Math.floor(at/cols)<Math.floor((all.length-1)/cols))to=all.length-1;
  }
  if(to<0||to>=all.length)to=at;
  var path=all[to].dataset.path;
  focusItem(path);
  if(e.shiftKey){if(!anchor)anchor=all[at].dataset.path;range(path,false)}
  else if(!e.ctrlKey&&!e.metaKey)only(path);
}
document.addEventListener('keydown',function(e){
  if(!main||e.defaultPrevented||document.querySelector('dialog[open],.fi-menu'))return;
  var at=document.activeElement,typing=at&&/^(input|textarea|select)$/i.test(at.tagName),inItem=at&&at.classList&&at.classList.contains('fi-item');
  var command=e.ctrlKey||e.metaKey,key=e.key;
  if(typing||e.altKey){return}
  if(key==='Escape'){
    if(sel.size){e.preventDefault();clearSelection()}
    else if(searching){e.preventDefault();endSearch()}
    return;
  }
  var inContent=inItem||!at||at===document.body||at.id==='main';
  if(command&&key.toLowerCase()==='a'&&inContent){e.preventDefault();selectAll();return}
  if(command&&key.toLowerCase()==='f'&&!searchBox.hidden){e.preventDefault();searchInput.focus();searchInput.select();return}
  if(!inContent)return;
  var arrows={ArrowLeft:'left',ArrowRight:'right',ArrowUp:'up',ArrowDown:'down',Home:'home',End:'end'};
  if(arrows[key]){
    if(!inItem&&body.querySelector('.fi-item')){e.preventDefault();focusItem(active);return}
    if(inItem){e.preventDefault();move(arrows[key],e)}
  }else if(key==='Enter'&&inItem){e.preventDefault();open(itemAt(active))}
  else if(key===' '&&inItem){e.preventDefault();toggle(active)}
  else if(key==='Backspace'){
    e.preventDefault();
    if(searching)endSearch();
    else if(cur.path)go(cur.root,parent(cur.path),cur.trash,{select:cur.path});
  }else if(key==='Delete'&&sel.size){
    e.preventDefault();
    var what=chosen();
    if(!canWrite()||what.some(function(x){return x.shared||x.unusable}))return;
    if(cur.trash)purge(what);else remove(what);
  }else if(key==='F2'&&sel.size===1&&canWrite()&&!cur.trash){
    var item=chosen()[0];
    if(item&&!item.shared&&!item.unusable){e.preventDefault();rename(item)}
  }
});

/* ---------- search ---------- */
function runSearch(text,again){
  text=String(text).trim();
  if(!text){if(searching)endSearch();return}
  if(!again&&searching&&text===query&&found)return;
  if(!searching||text!==query){sel.clear();limit=STEP}
  var mine=++searchSeq,root=cur.root,path=cur.path;
  query=text;searching=true;searchError='';
  if(!again)found=null;
  drawAll();
  KW.get('/api/files/search?root='+q(root)+'&path='+q(path)+'&q='+q(text)).then(function(r){
    if(mine!==searchSeq)return;
    if(r.ok){found=r.search;pruneSelection()}else{searchError=t(r.error||'Det lykkedes ikke.');found={hits:[]}}
    drawAll();
  },function(e){if(mine===searchSeq){searchError=e.message;found={hits:[]};drawAll()}});
}
function endSearch(quiet){
  clearTimeout(searchTimer);
  searchSeq++;searching=false;found=null;query='';searchError='';
  searchInput.value='';searchClear.hidden=true;
  sel.clear();
  if(quiet!==true)drawAll();
}

/* ---------- going places ---------- */
function address(){return '#r='+q(cur.root)+(cur.path?'&p='+q(cur.path):'')+(cur.trash?'&t=1':'')}
function wanted(){
  var hash=location.hash.slice(1),params=new URLSearchParams(hash.indexOf('=')>0?hash:location.search);
  var all=(roots||[]).concat(gone),id=params.get('r')||params.get('root')||'',path=params.get('p')||params.get('path')||'',trash=params.get('t')==='1';
  if(!all.some(function(r){return r.id===id})){
    var usable=(roots||[]).filter(function(r){return !r.error});
    var share=usable.filter(function(r){return r.kind==='share'})[0],last=kept('kw-files-root');
    var data=usable.filter(function(r){return r.place!=='system'})[0];
    var pick=hash==='delt'?share:usable.filter(function(r){return r.id===last})[0]||share||data||usable[0]||(roots||[])[0];
    id=pick?pick.id:'';path='';trash=hash==='papirkurv';
  }
  return {root:id,path:path,trash:trash};
}
function go(root,path,trash,options){
  options=options||{};
  var same=root===cur.root&&path===cur.path&&trash===cur.trash;
  if(searching)endSearch(true);
  if(root!==cur.root||trash!==cur.trash)dropPictures();
  closeMenu();
  cur={root:root,path:path,trash:!!trash};
  if(!trash&&!path&&rootOf(root))keep('kw-files-root',root);
  if(!same){
    sel.clear();anchor='';active='';limit=STEP;folder=null;stale='';
    if(!options.fromHistory)history[options.replace?'replaceState':'pushState'](null,'',address());
    var scroller=document.getElementById('main');
    if(scroller)scroller.scrollTop=0;
  }
  load(same&&!options.force&&!!folder,options);
}
function load(quiet,options){
  if(!main)return;
  options=options||{};
  var r=here(),mine=++seq;
  if(!r||r.error){folder=null;loading=false;loadError='';drawAll();return}
  var spinner=0;
  if(!quiet){
    loadError='';
    if(!folder){loading=true;drawSide();drawHead();drawBanners();drawSelection();spinner=setTimeout(function(){if(mine===seq&&loading)drawContent()},120);if(!painted)drawContent()}
    else drawAll();
  }
  var root=cur.root,path=cur.path,trash=cur.trash;
  KW.get('/api/files/list?root='+q(root)+'&path='+q(path)+'&trash='+(trash?1:0)).then(function(reply){
    if(mine!==seq)return;
    clearTimeout(spinner);loading=false;
    if(!reply.ok){
      var message=t(reply.error||'Det lykkedes ikke.');
      if(quiet&&folder&&reply.error&&/svarede ikke|did not answer/.test(reply.error))stale=message;
      else{folder=null;loadError=message;stale='';sel.clear()}
    }else{
      folder=reply.folder;loadError='';stale='';
      pruneSelection();
      var at=options.select;
      if(at&&itemAt(at)){
        sel.clear();sel.add(at);anchor=at;active=at;
        var where=shown().map(function(i){return i.path}).indexOf(at);
        if(where>=limit)limit=where+STEP;
      }
    }
    drawAll();
    if(options.select&&nodeOf(options.select))focusItem(options.select);
  },function(e){
    if(mine!==seq)return;
    clearTimeout(spinner);loading=false;
    if(folder)stale=e.message;else loadError=e.message;
    drawAll();
  });
}
function follow_(){
  if(!main)return;
  var w=wanted();
  if(w.root===cur.root&&w.path===cur.path&&w.trash===cur.trash)return;
  go(w.root,w.path,w.trash,{fromHistory:true});
}
window.addEventListener('popstate',follow_);
window.addEventListener('hashchange',follow_);

/* ---------- what is missing: shares and drives that are not there ---------- */
var SHORT={nodrive:'Drevet mangler',missing:'Mappen mangler',link:'Er blevet en genvej',empty:'Ingen har adgang'};
function lostShares(){
  return KW.get('/api/shares').then(function(r){
    if(!r.ok)return;
    shares=r;
    gone=gone.filter(function(g){return g.kind!=='share'});
    (r.shares||[]).forEach(function(s){
      if(s.state==='ok'||s.state==='full'||rootOf('share:'+s.name))return;
      gone.push({id:'share:'+s.name,name:s.name,kind:'share',short:t(SHORT[s.state]||'Kan ikke åbnes'),title:t('{0} kan ikke åbnes lige nu',s.name),text:t(s.why||'Mappen er ikke delt eller findes ikke længere. Genindlæs siden.')});
    });
  }).catch(function(){});
}
function lostDrives(){
  return KW.get('/api/disks/list').then(function(r){
    if(!r.ok)return;
    gone=gone.filter(function(g){return g.kind!=='place'});
    (r.bad_places||[]).forEach(function(p){
      if(!p.id||rootOf('place:'+p.id))return;
      var name=p.name||p.id;
      gone.push({id:'place:'+p.id,name:name,kind:'place',short:t('Ikke tilgængeligt'),title:t('{0} kan ikke bruges lige nu',name),text:t(p.error||'Stedet kan ikke bruges')});
    });
    drawSide();
  }).catch(function(){});
}
var drivesAsked=false;
function start(){
  fatal=null;
  KW.get('/api/files/roots').then(function(r){
    if(!r.ok){
      if(main&&roots){KW.toast(t(r.error||'Det lykkedes ikke.'),'bad');return}
      fatal=r;showFatal();return;
    }
    roots=r.roots;
    if(!main){build();painted=null}
    gone=gone.filter(function(g){return !rootOf(g.id)});
    var first=!cur.root;
    return (first?lostShares():Promise.resolve()).then(function(){
      var w=wanted();
      if(first){
        cur=w;
        history.replaceState(null,'',address());
        folder=null;load(false);findJobs();
      }else{drawAll();load(!!folder)}
      if(!first)lostShares().then(function(){drawSide();drawContent()});
      if(!drivesAsked||!first){drivesAsked=true;lostDrives().then(function(){
        var again=wanted();
        if(first&&again.root!==cur.root&&goneOf(again.root))go(again.root,'',false,{fromHistory:true});
      })}
    });
  },function(e){
    if(main&&roots){stale=e.message;drawBanners();return}
    fatal={error:e.message};showFatal();
  });
}
KW.store.on(function(){if(fatal&&!fatal.missing&&/^(Ukendt handling|Unknown action)\.?$/.test(fatal.error||''))return;if(fatal&&KW.store.data.server&&KW.store.data.server.reason==='old')showFatal()});

/* Files also change over the network: look again when the page comes back, and now and then while it is looked at. */
function freshen(){
  if(document.hidden||!main||loading||busy||searching||press||menu||document.querySelector('dialog[open]')||document.querySelector('.drop-on'))return;
  if(loadError)return;
  load(true);
}
setInterval(freshen,20000);
document.addEventListener('visibilitychange',freshen);
matchMedia('(max-width:760px)').addEventListener('change',function(){painted=null;drawAll()});
start();
"""

EN = {
    "Steder": "Places", "Sti": "Path", "Filer": "Files", "Søg i mappen": "Search this folder", "Ryd søgningen": "Clear the search",
    "Vis som ikoner": "Show as icons", "Vis som liste": "Show as a list", "Visning": "View", "Ny mappe": "New folder",
    "Læg filer op": "Upload files", "Tøm papirkurven": "Empty the trash", "Tilbage til filerne": "Back to the files",
    "Det valgte": "The selection", "Slip filer her for at lægge dem op": "Drop files here to upload them",
    "Henter filerne…": "Fetching the files…", "Kopiér": "Copy", "Prøv igen": "Try again",
    "Filerne kan ikke hentes": "The files cannot be fetched", "Serverdelen er ikke sat op": "The server part is not set up",
    "Filer bruger serverdelen på maskinen. Kør kommandoen i en terminal på maskinen, og prøv igen.": "Files uses the server part on the machine. Run the command in a terminal on the machine, then try again.",
    "Opdaterer serverdelen…": "Updating the server part…", "Opdater serverdelen": "Update the server part", "Serverdelen er for gammel til Filer": "The server part is too old for Files",
    "Den skal opdateres, før filerne kan vises. Dine filer og apps røres ikke.": "It has to be updated before the files can be shown. Your files and apps are not touched.",
    "1 ting": "1 item", "{0} ting": "{0} items", "{0} ledig": "{0} free", "Papirkurven": "The trash", "Papirkurv": "Trash",
    "Delt i huset": "Shared at home", "Drev": "Drives", "Deling er ikke sat op endnu.": "Sharing is not set up yet.",
    "Ingen delte mapper endnu.": "No shared folders yet.", "Del en mappe": "Share a folder", "Kan ikke åbnes": "Cannot be opened",
    "Søgning efter “{0}”": "Search for “{0}”", "De første {0}. Søg mere præcist for at se resten.": "The first {0}. Search more precisely to see the rest.",
    "i {0} og undermapper": "in {0} and its folders", "Søger…": "Searching…",
    "i de samme mapper, de blev slettet fra": "in the same folders they were deleted from",
    "Kopierer {0}": "Copying {0}", "Flytter {0}": "Moving {0}", "Sletter {0}": "Deleting {0}", "Arbejder på {0}": "Working on {0}",
    "Flytningen mislykkedes": "The move failed", "Sletningen mislykkedes": "The deletion failed",
    "Opgaven mislykkedes": "The task failed", "Kopieret": "Copied", "Flyttet": "Moved", "Slettet for altid": "Deleted for good", "Tømmer papirkurven": "Emptying the trash", "Papirkurven er nu tømt": "The trash has been emptied",
    "Log ind igen, og prøv så en gang til.": "Log in again, then try once more.",
    "Stop": "Stop", "Ingen forbindelse lige nu. Prøver igen.": "No connection right now. Trying again.",
    "Venter på tur": "Waiting its turn", "Går i gang…": "Starting…", "{0} af {1}": "{0} of {1}",
    "Kopierer": "Copying", "Flytter": "Moving", "Sletter": "Deleting", "Færdig": "Done", "Kopierer ({0} %)": "Copying ({0} %)",
    "Flytter ({0} %)": "Moving ({0} %)",
    "Viser det, der sidst blev hentet. {0}": "Showing what was fetched last. {0}",
    "Her ligger Time Machines sikkerhedskopier. Ændrer du noget, kan kopien blive ubrugelig.": "Time Machine keeps its backups here. If you change anything, the backup may become useless.",
    "Du kan se og hente her, men ikke ændre noget. Drevet kan kun læses, eller filerne tilhører en anden bruger.": "You can look and download here, but not change anything. The drive is read-only, or the files belong to another user.",
    "Log for {0}": "Log for {0}", "Vis log": "Show log", "Luk besked": "Dismiss",
    "I dag {0}": "Today {0}", "Genvej": "Link", "Særlig fil": "Special file", "Delt mappe": "Shared folder", "Mappe": "Folder",
    "Navn": "Name", "Slettet": "Deleted", "Ændret": "Changed", "Størrelse": "Size",
    "Mappen kan ikke åbnes": "The folder cannot be opened", "Søgningen lykkedes ikke": "The search did not succeed",
    "Til toppen": "To the top", "Mappen kan ikke vises": "The folder cannot be shown", "Intet fundet": "Nothing found",
    "Der er ingen filer eller mapper med “{0}” i navnet her eller i undermapperne.": "No files or folders here or in the folders below have “{0}” in their name.",
    "Papirkurven er tom": "The trash is empty", "Det, du sletter, havner her og kan gendannes.": "What you delete ends up here and can be restored.",
    "Mappen er tom": "The folder is empty", "Læg filer op fra telefonen, eller lav en mappe.": "Upload files from the phone, or make a folder.",
    "Træk filer herind fra din computer, eller vælg dem med knappen.": "Drag files here from your computer, or pick them with the button.",
    "Søgeresultater": "Search results", "Vis flere ({0} tilbage)": "Show more ({0} left)",
    "Kun de første {0} af {1} vises. Søg for at finde resten.": "Only the first {0} of {1} are shown. Search to find the rest.",
    "1 skjult fil": "1 hidden file", "{0} skjulte filer": "{0} hidden files", "Skjul": "Hide", "Vis": "Show",
    "Et navn kan ikke læses. Det kan kun håndteres sammen med sin mappe.": "A name cannot be read. It can only be handled together with its folder.",
    "En delt mappe kan ikke flyttes, omdøbes eller slettes. Fjern delingen først.": "A shared folder cannot be moved, renamed or deleted. Remove the share first.",
    "Hent én ad gangen, når filerne ligger i forskellige mapper.": "Download one at a time when the files are in different folders.",
    "Der kan hentes højst {0} ad gangen. Hent hele mappen i stedet.": "At most {0} can be downloaded at a time. Download the whole folder instead.",
    "1 valgt": "1 selected", "{0} valgt": "{0} selected", "Fravælg alle": "Deselect all", "Gendan": "Restore",
    "Slet for altid": "Delete for good", "Hent ned": "Download", "Omdøb": "Rename", "Flyt": "Move", "Slet": "Delete",
    "Ligger i": "Located in", "Vis i mappen": "Show in folder",
    "Genveje kan ikke åbnes eller følges.": "Links cannot be opened or followed.",
    "Det er ikke en almindelig fil, så den kan ikke hentes.": "It is not a regular file, so it cannot be downloaded.",
    "Forrige billede": "Previous picture", "Næste billede": "Next picture",
    "Billedet kan ikke vises. Hent det ned for at se det.": "The picture cannot be shown. Download it to see it.",
    "Henter {0}…": "Downloading {0}…", "Pakker en zip-fil. Den kommer i dine overførsler.": "Packing a zip file. It will appear in your downloads.",
    "Det lykkedes ikke.": "That did not work.", "Ændr i Time Machines mappe?": "Change something in Time Machine's folder?",
    "Her ligger sikkerhedskopier. Ændrer du noget, kan hele kopien blive ubrugelig.": "Backups are kept here. If you change anything, the whole backup may become useless.",
    "Fortsæt alligevel": "Continue anyway", "Vælg højst {0} ad gangen.": "Pick at most {0} at a time.",
    "Annullér": "Cancel", "Et navn må ikke indeholde /.": "A name must not contain /.", "Opret": "Create", "Gem": "Save",
    "Læg {0} i papirkurven?": "Move {0} to the trash?", "Du kan gendanne det fra papirkurven.": "You can restore it from the trash.",
    "Læg i papirkurven": "Move to trash", "Sletter…": "Deleting…", "Lagt i papirkurven": "Moved to the trash",
    "Slet {0} for altid?": "Delete {0} for good?",
    "Papirkurven kan ikke bruges her. Det, du sletter, kan ikke gendannes.": "The trash cannot be used here. What you delete cannot be restored.",
    "Gendanner…": "Restoring…", "{0} er gendannet": "{0} has been restored", "{0} ting er gendannet": "{0} items have been restored",
    "Det kan ikke fortrydes.": "This cannot be undone.", "Tøm papirkurven?": "Empty the trash?",
    "Alt i papirkurven i {0} slettes for altid. Det kan ikke fortrydes.": "Everything in the trash of {0} is deleted for good. This cannot be undone.",
    "Arbejder…": "Working…", "Flyt hertil": "Move here", "Kopiér hertil": "Copy here", "Flyt {0}": "Move {0}", "Kopiér {0}": "Copy {0}",
    "Her kan du ikke lægge noget: ingen adgang til at skrive.": "Nothing can be put here: no permission to write.",
    "En mappe kan ikke lægges ind i sig selv.": "A folder cannot be put inside itself.", "Det ligger allerede i den mappe.": "It is already in that folder.",
    "Navn på den nye mappe": "Name of the new folder", "Ingen mapper her.": "No folders here.",
    "{0} er flyttet til {1}": "{0} moved to {1}", "Stoppet": "Stopped",
    "Her kan du ikke lægge filer op: ingen adgang til at skrive.": "You cannot upload here: no permission to write.",
    "Mappen {0} kunne ikke oprettes: {1}": "The folder {0} could not be created: {1}",
    "Der er ikke plads nok på drevet.": "There is not enough space on the drive.",
    "og {0} mere": "and {0} more", "Filen findes allerede": "The file already exists", "{0} filer findes allerede": "{0} files already exist",
    "Erstatter du, flyttes de gamle til papirkurven.": "If you replace, the old ones are moved to the trash.",
    "Der ligger en mappe med samme navn, så filen får et nummer.": "A folder has the same name, so the file gets a number.",
    "Spring over": "Skip", "Erstat": "Replace", "Behold begge": "Keep both", "Gemmer på drevet…": "Saving to the drive…",
    "Gemt som {0}": "Saved as {0}", "Lagt op": "Uploaded", "Overførsler i alt": "All transfers", "Stop alle": "Stop all",
    "Overførsler": "Transfers", "Lægger 1 fil op": "Uploading 1 file", "Lægger {0} filer op": "Uploading {0} files",
    "1 fil blev ikke lagt op": "1 file was not uploaded", "{0} filer blev ikke lagt op": "{0} files were not uploaded",
    "1 fil er lagt op": "1 file uploaded", "{0} filer er lagt op": "{0} files uploaded", "til {0}": "to {0}",
    "Bliv på siden, til de er færdige.": "Stay on the page until they are done.", "Vis filerne": "Show the files",
    "Skjul filerne": "Hide the files", "Stop {0}": "Stop {0}", "Prøv {0} igen": "Try {0} again",
    "Her kan du ikke lægge filer op.": "You cannot upload here.",
    "Du kan ikke lægge filer op i papirkurven.": "You cannot upload into the trash.",
    "Vent, til mappen er hentet.": "Wait until the folder has loaded.", "Slip for at lægge op i {0}": "Drop to upload into {0}",
    "Der er for mange filer. Kopiér mappen over netværksdelingen i stedet.": "There are too many files. Copy the folder over the network share instead.",
    "Mappen kunne ikke læses.": "The folder could not be read.", "Åbn": "Open", "Vis billede": "Show picture",
    "Oplysninger": "Details", "Vælg alle": "Select all", "Hent listen igen": "Refresh",
    "Drevet mangler": "Drive missing", "Mappen mangler": "Folder missing", "Er blevet en genvej": "Has become a link",
    "Ingen har adgang": "Nobody has access", "{0} kan ikke åbnes lige nu": "{0} cannot be opened right now",
    "Ikke tilgængeligt": "Not available", "{0} kan ikke bruges lige nu": "{0} cannot be used right now",
    "Delte mapper": "Shared folders", "slettet gendan fortryd": "deleted restore undo", "deling netværk familie": "sharing network family",
}
# The machine's own sentences (refusals, job errors and notes, why a share or place is away) come from the modules that
# send them, so they cannot drift apart.
# The server has its own wording of these two.
_OWNED_ELSEWHERE = {"Sikkerhedskontrollen afviste forespørgslen. Genindlæs siden og prøv igen.", "Serverdelen er opdateret."}
for _words in (api_areas.EN, api_files.EN):
    for _danish, _english in _words.items():
        if _danish not in _OWNED_ELSEWHERE:
            EN.setdefault(_danish, _english)

SEARCH = [("/files#delt", "Delte mapper", "deling netværk familie"), ("/files#papirkurv", "Papirkurv", "slettet gendan fortryd")]


def render(ctx):
    """Only the frame: the files are fetched by the page, so a slow drive never holds the window back."""
    return f'<div class="fi alone" id="fi">{verdict("", "Henter filerne…")}</div>'
