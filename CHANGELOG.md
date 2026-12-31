# Changelog

## v3.2.5 — 2026-12-31

- **Trusted devices for Home Assistant.** Manage Home Assistant `trusted_networks` (passwordless login) directly under Settings → Home Assistant, including discovering LAN devices by name/IP/MAC, choosing which Home Assistant user each device logs in as, and saving safely to `configuration.yaml` with automatic backup.

## v3.2.4 — 2026-12-30

- **Built-in icons for common homelab apps and services.** AdGuard Home, Rclone-Cockpit, Glances, AI CLI Hub, Zigbee2MQTT, Zigbee standby, Mosquitto, Home Assistant and local services now get clean built-in SVG icons on Home and under My apps, and active services with a web port appear on Home alongside Docker apps.

## v3.2.3 — 2026-12-30

- **Dark and light mode switch the full background too.** Switching to dark mode (or using the sun/moon toggle) during the day now also switches the background and frosted cards to the dark night scene, and switching to light mode at night switches them to the light day scene.

## v3.2.2 — 2026-12-30

- **Clearer memory wording.** The Home and Machines memory bars now show actual memory used right now alongside what is set aside for the standby and what is free, and explain that the standby only uses memory when it starts.

## v3.2.1 — 2026-12-30

- **Automatic server-part updates.** Updating Kiosk Warden now updates the server part automatically during the release install, and also catches up automatically on web UI startup if the server part is behind, so no second update click is needed.

## v3.2.0 — 2026-12-30

- **Network drives and folder backups.** Connect SMB or NFS shares from Drives, then browse them in Files. Drives start read-only. Keep dated copies of selected folders, and require a successful copy before retention removes any older versions.
- **Home Assistant.** Publish discovery for installed apps, virtual machines, drives and standby. Optional controls and a dashboard card are available under Settings → Home Assistant.
- **Keys for programs.** Issue and revoke scoped keys under Settings → Keys for the status API and MCP. App controls respect the standby state.
- Update the server part from Settings → Updates to enable the new server-side features.

## v3.1.0 — 2026-12-30

- **After this update, press "Update the server part" once** under Settings → Updates. Messages to your phone, automatic care of apps and most of the new events need it. Until you press, everything from 3.0.0 keeps working. Everything new that acts by itself is off until you turn it on.
- **Messages to your phone.** With Pushover or ntfy you hear when the main server or an app is down, the standby has taken over or is not ready, a disk is failing or nearly full, automatic care failed, a machine on the Servers page stopped answering, the power was cut or somebody was blocked at sign-in, and again when it is good. Quiet hours, limits on repeats, and one summary when several things go wrong at once. Your keys are kept by the server part and never shown again. Turn it on under Settings → Messages.
- **Automatic care of apps.** Choose under Store → My apps which apps get a backup every night: seven days and four weeks are kept, free space is checked first, and a second drive can hold an extra backup. It can also tell you about new versions, or update at night, always after a backup, and go back if the new version does not keep running. Nothing starts while the standby runs, and the standby's own apps are never touched.
- **A home screen you arrange yourself.** Move icons with mouse, finger or keyboard, put them in folders, hide them, give them your own names, and add shortcuts with your own picture. Choose which cards are shown. The search also finds folders and shortcuts. The arrangement is kept on the machine, so it is the same on every device.
- **Servers.** A new page with every machine at home: does it answer, since when, how fast, and how the last day went. It only looks. Find it as an icon on Home.
- **Events.** A new tab on Overview tells what happened and when: restarts and power cuts, the main server and the standby, apps, drives, updates and blocked sign-ins. "Help me find the fault" makes a text you can send to someone, with passwords, keys and outside addresses taken out.
- **One status line that covers it all.** It now also counts apps made of several containers where only some run, silent machines and automatic care that failed, and says so when something cannot be read.
- **Fixes:** the memory card on Home was never shown; long names wrap; service names are in English when the page is; pages are sent compressed; removing the server part also removes its new timers.
- Change by Claude AI.

## v3.0.0 — 2026-12-30

- **After this update, press "Update the server part" once** under Settings → Updates. The part with full rights on the machine is no longer replaced by itself. Until you press, everything from 2.1.0 keeps working, but the store, Files, Drives and Machines wait, and the pages say so. If the server part was never set up, run `sudo ~/kiosk/setup-machine.sh` as before.
- **A home screen.** Your apps are icons with a dock underneath, and every page opens as a window on top. The status line leads to the Overview, which works as before.
- **Store.** Find an app, see what it asks for, and install it with one press, also apps made of several containers and your own compose file. Update, back up, restore and remove from the same place. An update or change that does not keep running is taken back. The old Apps page is now **My apps** in the store, and apps you already have are not touched.
- **Files.** Browse, upload, download, move, copy and search in shared folders and drives, with a recycle bin.
- **Drives.** See the disks, their health and what fills them, take a USB drive into use, format an empty one, and share folders with Windows, Mac and Time Machine for the people you choose.
- **Machines.** Virtual machines with Ubuntu, Debian, Windows or your own ISO file, with the screen in the browser, snapshots and start with the machine. The host's own network settings are left alone.
- **The standby comes first.** Memory is kept free for it, and Kiosk Warden's own virtual machines are closed when it needs the room. The standby can be held running, and it says so when the main server answers but its services are dead.
- **Nothing extra is installed until you ask.** Docker Compose, Samba and the programs for virtual machines are each fetched with one press.
- **Safer updates.** The server part is written so that a power cut leaves the old or the new one, never half of it. A release is checked before it is used, and a web page that does not answer afterwards is rolled back.
- Change by Claude AI.

## v2.1.0 — 2026-12-26

- **A witness for the standby.** A second small machine, such as a Raspberry Pi, can watch the main server too. The Overview and Standby pages draw it next to the main server and this machine, and say in words whether they agree. A silent or disagreeing witness asks for your attention but never blocks anything, and Kiosk Warden still never takes over by itself. Set it up with `reserve_witness` in `/etc/kiosk-warden/machine.json`; without it nothing changes.
- The server part has a new version and updates itself.
- Change by Claude AI.

## v2.0.0 — 2026-12-26

- **A new web interface.** One menu on every screen size: Overview, Screen, Apps, Standby, Machine and Settings. Calm pages that say first how things are; what is rarely used is folded away. Anything unknown is shown as unknown, never as fine. Old addresses still work.
- **Five colour themes.** Nattevagt, Søkort, Lyng, Kridt and Glød, each light, dark or like the device. They replace the looks Command, Aurora, Glass and Ember and the choice between side and top menu. A browser that had Ember gets Glød, all others Nattevagt.
- **Run the screen from the page, without MQTT or Home Assistant.** On/off, brightness, volume, microphone, on-screen keyboard, zoom, which profile to show, window mode, light or dark and reload. A real picture of what the screen shows, fetched only while you look. Nothing but a press turns the screen on.
- **Standby that can be used.** Take over and give back with one button and step-by-step progress, see whether each copy is usable and how old it is, try the standby where a test is set up, and a history. Nothing is started while the main server answers, and a red warning shows if both run. A new Home Assistant sensor says when the standby needs attention. The optional `reserve` part of `/etc/kiosk-warden/machine.json` describes the copies and checks.
- **Settings in five parts:** appearance, this machine, connections (MQTT and Home Assistant are saved and tested in one go), updates and access. A rejected form keeps what you typed. Update progress survives the restart of the web page and then offers to restart. Login, first run and the offline page (Danish and English) follow the new look.
- **Fixes:** installing or editing an app no longer makes `/etc/kiosk-warden` unreadable for the web page; Connections shows the saved MQTT topic; containers report health and restarts.
- Updating from 1.33.0 works with the update button as usual.
- Change by Claude AI.

## v1.33.0 — 2026-12-26

- **The server part updates itself.** After an update of Kiosk Warden the root helper fetches its own new version from the same release on GitHub, so `sudo ~/kiosk/setup-machine.sh` is only needed the very first time (and once more for this version). It only takes a newer helper from the official release and never files the kiosk user can change. If it cannot, the page shows the command as before.
- Change by Claude AI.

## v1.32.0 — 2026-12-26

- **Every web page in one place.** The Docker page and the overview also show programs that run straight on the machine and have a web page, such as a DNS filter, marked "Without Docker". Give the service a `web_port` in `/etc/kiosk-warden/machine.json` to show it.
- **The button that opens a web page is now called "WebUI"** and is also on the Services page. Tapping the icon of a container that was already on the machine opens its menu, as for apps.
- Change by Claude AI.

## v1.31.0 — 2026-12-26

- **Containers that were already on the machine are full rows on the Docker page.** They have the same status, CPU and memory use, open, start, stop, restart and log as the apps installed here, and they count in the overview and the filters. New for them: choose whether they start with the machine, and see their ports and folders.
- **They are never made again.** Kiosk Warden only starts, stops and restarts them, so their own setup, folders and rights cannot be lost. Settings with passwords are not shown. Locked containers can be seen but not touched.
- The overview names the app when one of its tasks failed.
- The helper has a new version. Run `sudo ~/kiosk/setup-machine.sh` again if it was already set up; the page says so.
- Change by Claude AI.

## v1.30.0 — 2026-12-26

- **The kiosk can now be run as a small server.** New pages for Docker, apps, storage and services: install, start, stop, update, back up, restore and remove apps from a catalog or your own image. Needs `sudo ~/kiosk/setup-machine.sh` once; until then the rest of Kiosk Warden works as before.
- **Standby apps.** Apps and services that must only run when the main server is down are refused unless a fresh status file says it is down. They are stopped after a reboot.
- **New look: Ember.** An overview with the machine in the middle, warnings that need action first, and a top menu. It is the default for new browsers; a style you already chose is kept.
- **Safer by design.** A root-owned helper checks every request. Apps never get privileged mode, the Docker socket or folders outside their own.
- Fixes from a full review of the web page and scripts.

## v1.29.2 — 2026-12-04

- **Codex always runs the newest version.** New hourly timer `codex-keep-latest.timer` runs `codex-update.sh keep-latest`: it installs a newer Codex when npm `latest` is newer, restarts the managed app-server (`codex app-server daemon restart`) when it still runs an older version, and removes old releases. Only the current release is kept now (was current and previous).
- **Fix: a release that is still in use is never deleted.** Pruning used to remove a release a running app-server later started a helper (`codex-code-mode-host`) from. Releases any running process executes from (`/proc/*/exe`) are now skipped and removed on a later run.
- **Claude Code does the same.** New hourly timer `claude-code-keep-latest.timer` runs `claude-code-update.sh keep-latest`: installs a newer Claude Code when the channel has one and removes old files in `~/.local/share/claude/versions`, keeping only the current version and versions a running process executes from. `claude-rc@*` Remote Control services that still run an older version are restarted only between 03:00 and 05:00 local time (they carry running sessions); no other service is touched.
- Change by Claude AI på Kiosk.

## v1.29.1 — 2026-12-02

- **One MQTT connection per service instead of one per message.** The stats, health and control services started a new `mosquitto_pub` – and so a new broker connection – for every message, about 3,000 connections an hour that filled the broker's log and the system journal. They now each keep one connection open (`scripts/mqtt-publisher.py`, started by `mqtt_persistent_start` in `mqtt-lib.sh`) with keepalive and automatic reconnect. The same topics, values and retain flags are sent as before. If the broker cannot be reached, or a message is very large, it is sent with `mosquitto_pub` like before. One-shot scripts are unchanged.
- Change by Claude AI.

## v1.29.0 — 2026-12-01

- **New style: Glass.** A third style next to Command and Aurora, in the same look as Dantherm Control: a floating blue glass side menu with a dark grey, raised marker that flows into a grey rail and glides to the next page, translucent cards on a calm backdrop, round buttons and a glass tab bar on the phone. Light and dark, on every page including the sign-in. Choose it under **Appearance** (the sun/moon button, System → Appearance or "More" on the phone); it changes at once, is remembered in the browser, follows in other open tabs and is applied before the page is drawn.
- **Menu groups are closed until you open them** in Glass, and it remembers which are open. The menu also has search (Ctrl K), a button that loads the page again (unsaved changes are kept and a remote session is only refreshed), a status card with the CPU load and the kiosk's health, the account and the appearance menu. Collapsed, it is a slim rail with round icons, names and a little magnification under the mouse.
- Command stays the default, and Command and Aurora look exactly as before.
- Change by Claude AI.

## v1.28.0 — 2026-11-24

- **Codex CLI as a Home Assistant update.** When Codex is installed on the kiosk (`~/.local/bin/codex`), `update.<kiosk>_codex_cli` shows the installed and the latest version (npm dist-tag `latest` of `@openai/codex`) and gets an **Install** button that runs `codex update` as the kiosk user – no root needed. Checked hourly with the system updates; a failed update is shown in the summary. Without Codex the entity is removed again.
- **Old Codex versions are cleaned up.** Codex keeps every version it has ever installed (several GB after a few months). After a good update only the current and the previous one are kept.
## v1.27.3 — 2026-11-22

- **Maintenance.** Release to test updating after the repository move. No functional changes.

## v1.27.2 — 2026-11-22

- **Cleanup.** Personal examples removed from the code. No functional changes.

## v1.27.1 — 2026-11-21

- **On-screen keyboard shows over the page.** Chrome runs fullscreen, and Openbox stacks a fullscreen window above docked windows, so the "Keyboard" switch started Onboard behind the page where nobody could see it. Onboard now starts undocked and forced to the top over the bottom third of the screen (portrait and landscape).
- **Keyboard layout follows the system.** The X server could start with the "us" keymap even when the system layout (`/etc/default/keyboard`) is another one, so Onboard had no æ, ø and å. Turning the keyboard on now applies the system layout first.

## v1.27.0 — 2026-11-21

- **Collapsible side menu.** On a desktop screen the side menu can be collapsed to a slim icon rail with the button at the bottom of the menu or Ctrl/⌘+B (not while typing). Every icon has a tooltip, the active page stays marked and the update count sits on its icon. The choice is remembered in the browser and applied before the page is drawn, so nothing jumps. Phones and the top-menu layout are unchanged.

## v1.26.0 — 2026-11-20

- **New charts on Status.** One panel, "Health and load", with a shared time axis and a choice of 1 hour, 6 hours, 24 hours or 7 days. At the top are the key figures for the period: how much of the time the kiosk was OK, recoveries, Chrome restarts, how much of the time the screen was on, and the highest CPU. Under them a timeline shows the kiosk (OK/error), Chrome (running/stopped) and the screen (on/off) with a ▲ for every recovery, followed by Load (CPU/RAM/GPU), Temperature (CPU/NVMe) and Power (when Home Assistant is set up).
- Hover (or tap, or use the arrow keys) for a crosshair across all charts and a tooltip with every value at that moment. Network, CPU frequency and disk are under "More measurements", and "Show as table" lists the values as text. The charts have axes with numbers, follow the light and dark theme, and use colours that stay apart for colour-blind readers.
- **History that survives restarts.** The average, minimum and maximum of every measurement per minute are kept in `~/kiosk/telemetry/` (one file per day, 8 days, about 2 MB) and loaded again when the WebUI starts, so updates and reboots no longer wipe the charts. A pause shows as a gap instead of a straight line. Disk use is part of the history now.
- **Event log.** `~/kiosk/events.jsonl` records every change of the kiosk's health, Chrome and the screen, and every recovery (from the health check, the watchdog, the wake/recovery steps and the login-screen guard), with a time. It keeps 8 days. URL queries, credentials in URLs and token or password values are removed from the reasons. The health check no longer writes lines without a time to `recovery.log`, and the diagnostics bundle includes the last events.
- The charts are drawn on the server and cached per period, and the page fetches a fresh copy every 10 seconds to 5 minutes (depending on the period) only while it is visible, so the kiosk does no extra work for them. The old charts (always the last 60 minutes, no axes) are gone.
- Numbers on Status use the format of the chosen language (7,9% in Danish, 7.9% in English).
- Backups leave out the telemetry history.

## v1.25.0 — 2026-11-20

- **New look.** The web UI uses the same design as the other household apps: a new shell with a side menu (a fixed menu on wide screens, a menu that closes after a choice on phones) and a choice between two layouts.
- **Search at the top.** A search field in the top bar searches every page; phones get a search button.
- **Sign-in from Kontrolrum.** Kontrolrum can sign you in with a short-lived signed assertion instead of a stored password. Turn it on under Settings → Login from Kontrolrum: create a key, paste it into Kontrolrum, and choose which Kontrolrum addresses and users may sign in. Each assertion is used once, expires quickly and is bound to the address it came from; a forged or reused assertion is refused.
- Backups leave out the sign-in key files.

## v1.24.2 — 2026-11-20

- Home Assistant's **Refresh** and **Hard reload** buttons reload the page through Chrome's debug port. A key press only reaches a focused window, and in the X11 kiosk session F5 never reloaded the page, so Refresh did nothing (e.g. a periodic standby refresh). Hard reload bypasses the browser cache. The page keeps its idle state across the reload, so a refresh with the screen off stays dark and quiet.

## v1.24.1 — 2026-11-20

- Self-healing screen: the root helper now reads LightDM's configuration correctly (LightDM prints it on stderr). Before, it always answered "autologin is not set up" and never restarted LightDM. Run `sudo ~/kiosk/setup-display-recovery.sh` once more to install the fixed helper.

## v1.24.0 — 2026-11-20

- Self-healing screen on LightDM kiosks: when the kiosk session ends (X server or Openbox exits) LightDM shows its login screen and never logs in again by itself, so the screen stayed dark and Chrome crash-looped until someone restarted LightDM or rebooted. The watchdog now notices that there has been no graphical session for a minute and restarts LightDM, so the autologin starts the kiosk again within about two minutes.
- It uses a small root-owned helper (`/usr/local/sbin/kiosk-warden-display-recover`) allowed by one sudoers rule, with no arguments and no password. The helper only acts when LightDM auto-logs in the kiosk user, nobody has a graphical session and LightDM did not just start, and never more than 3 times per hour. A running kiosk is never touched.
- One-time setup: `sudo ~/kiosk/setup-display-recovery.sh` (`install.sh` runs it on new LightDM installations; it also fixes a login screen that is showing right now; `--remove` undoes it). `KIOSK_DISPLAY_RECOVERY=false` turns the guard off.
- The health detail now says "No graphical session (login screen showing)" instead of "Chrome is not running", with the next step if the setup is missing. Recoveries are written to `recovery.log` and the journal.
- A recovery no longer wakes a screen that was turned off. Before, a page that was only reloading in standby (e.g. a periodic refresh from Home Assistant) looked broken for a moment, the health check "recovered" it, and the dark kiosk ran its page at full power with the monitor on while Home Assistant still showed the screen as off. Now the recovery brings the page back in its idle state and keeps the monitor off (`chrome-lifecycle.py verify idle` checks an idle page).
- The health check only recovers a problem it sees on two checks in a row (20 seconds apart), so a page that is just reloading is left alone instead of being reloaded or restarted on top.
- Backups of `~/kiosk` no longer contain earlier backups (the exclude never matched), and `KIOSK_BACKUP_EXCLUDE` in `kiosk.conf` keeps extra files out, e.g. files that hold secrets.

## v1.23.0 — 2026-11-16

- X11-kiosksession til distroer, hvor GNOME ikke længere har X11 (fx Ubuntu 26.04 med GNOME 50): installationen ser det selv og sætter LightDM op med autologin og en lille Openbox-session, der kun kører kiosken. X startes uden markør (`-nocursor`), touch virker via libinput, og skærmstyring (xset/DPMS), xdotool, x11vnc og RustDesk virker som før. Tvinges med `KIOSK_SESSION=x11`, fravælges med `KIOSK_SESSION=desktop`.
- Tilbage til GDM/GNOME: `sudo sh ~/kiosk/rollback-to-gdm.sh`.
- I kiosksessionen slås GNOMEs velkomstguide efter opgradering , Bluetooth-mediestyringen (`mpris-proxy`) og firmware-pop-up'en fra snap fra, så de ikke melder fejl.
- Opdateringen kopierer også systemd-mål (`*.target`).
- Installationen kan køre helt uden terminal (fx fra Fleetdeck): den spørger kun, når en terminal faktisk kan åbnes, og bruger ellers standardværdierne.

## v1.22.0 — 2026-11-10

- Claude Code CLI as a Home Assistant update: when the native install (`~/.local/bin/claude`) is on the kiosk, `update.<kiosk>_claude_code` shows the installed and the latest version (the npm dist-tag of the channel set in `~/.claude/settings.json`, `latest` by default) and gets an **Install** button that runs `claude update` as the kiosk user – no root needed. Checked hourly with the system updates; a failed update is shown in the summary. Without Claude Code the entity is removed again.

## v1.21.0 — 2026-11-01

- Install the operating system updates from Home Assistant: the System Updates entity gets an **Install** button with progress once the one-time setup `sudo ~/kiosk/setup-system-updates.sh` has run. Until then it shows the updates and how to set it up.
- The setup installs a root-owned helper (`/usr/local/sbin/kiosk-warden-system-update`) and a sudoers rule that allows exactly that file, without arguments. The helper runs `apt-get upgrade --with-new-pkgs` and `snap refresh`, waits for a running unattended upgrade, repairs an interrupted dpkg run first and restarts no services.
- When the browser package was updated, the browser is restarted the next time the screen is off. A new kernel turns on `Reboot Required` and waits for the Reboot button.
- `install.sh` runs the setup on new installations; `--remove` undoes it.

## v1.20.0 — 2026-11-01

- Show the pending operating system updates in Home Assistant: a new `update.<kiosk>_system_updates` entity reports how many apt packages and snaps are waiting (for example "40 opdateringer"), with a short summary naming the packages people know (new kernel, Chrome, Xorg, GNOME Shell, …) and the full package list as attributes. A new `Reboot Required` binary sensor turns on when the system asks for a restart.
- The count comes from a simulated upgrade (`apt-get -s upgrade --with-new-pkgs`), so phased and held packages are left out exactly as a real upgrade would. It runs as the kiosk user, needs no extra rights and is refreshed once an hour and when Kiosk Warden starts.
- The entity only shows the updates; installing them is not part of this release.

## v1.19.4 — 2026-10-07

- Turn the screen on before resuming the page when waking, instead of only after the page has been verified. While the panel is in DPMS off, the GPU process gets no vsync, so a page that has to compile WebGL shaders on resume (HA Smartdash's 3D view after a reload) blocked on the GPU and stayed unresponsive for 15–25 s. Wake verification timed out repeatedly and the screen stayed dark the whole time. Measured on an Intel UHD 630 kiosk: the page and GPU process were idle (1–3 % CPU) during the stall, and the same wake takes about 2 s with the panel on.
- The screen is lit again after verification, because a Chrome restart during recovery turns the panel off while the screen state is still OFF.
- Add a regression test for the wake order.

## v1.19.3 — 2026-10-07

- Fix the Page Zoom select and Profile Zoom number in Home Assistant rejecting each other's zoom state: they share `state/page_zoom`, which carries `100` or `100%` depending on what set the zoom last. The select now adds the missing `%` and the number strips it, which stops about six "Invalid option" errors a minute in the Home Assistant log.
- Add a regression test for both zoom value templates.
- Kiosk Warden is maintained again: remove the legacy notice from the README.

## v1.19.2 — 2026-09-14

- Let administrators choose exactly which profiles participate in Cycle mode.
- Require at least two selected profiles when enabled, preserve displayed profile order, and remove deleted profiles from the cycle selection automatically.

## v1.19.1 — 2026-09-14

- Enable the new profile scheduler during the first update even when that update was started by an older updater process.
- Includes cycle mode, daily scheduled profile switching, and the manual profile-switch repair from v1.19.0.

## v1.19.0 — 2026-09-14

- Add persistent automatic profile switching on the Kiosk profile page.
- Cycle mode rotates through profiles in their displayed order at a configurable 1–1440 minute interval.
- Schedule mode selects profiles at configured local times each day and restores the correct scheduled profile after a service or machine restart.
- Manual profile selection resets the cycle timer; removing a profile also removes its schedule entries.

## v1.18.28 — 2026-09-14

- Fix System saves incorrectly requiring MQTT port and stats fields that live on the separate Connections page.
- Add a regression test proving System settings can be saved without any MQTT form fields.

## v1.18.27 — 2026-09-14

- Run the legacy screenshot cleanup from the freshly installed discovery script, so a kiosk upgrading with an older in-memory updater removes the old script and files on its first update.
- Includes the screenshot-free wake/self-test and exact wake-stage diagnostics from v1.18.26.

## v1.18.26 — 2026-09-14

- Remove screenshot capture, storage, WebUI controls and MQTT entities; remote control is the supported visual inspection path.
- Verify wake from Chrome's document, renderer and layout state while the physical panel remains off, avoiding false blank-screen failures on internal laptop displays.
- Record the exact failed wake stage in diagnostics instead of the generic `state/recovery failed` result.

## v1.18.25 — 2026-09-14

- Verify wake from Chrome's rendered surface while the physical panel remains off, avoiding false blank-screen failures on internal laptop displays.
- Record the exact failed wake stage in diagnostics instead of the generic `state/recovery failed` result.
- Keep the desktop screenshot as a compatibility fallback for older/non-CDP browser setups.

## v1.18.24 — 2026-09-14

- **Stops the Chrome restart storm found on Cinnamon kiosks.** GNOME's power
  daemon is touched only in a confirmed GNOME session, and both commands are
  bounded so they cannot hold Chrome startup indefinitely.
- **Watchdog and health recovery now allow a 45-second startup grace.** They
  no longer restart Chrome while its service has just started or Warden is in
  a legitimate transition, preventing overlapping recovery loops.
- Includes exact-tag recovery, non-destructive update acceptance, and the
  persistent signed-login fix from the preceding releases.

## v1.18.23 — 2026-09-14

- **Remote recovery can pin an exact immutable release.** A validated
  `KIOSK_WARDEN_FORCE_TAG` bypasses stale Beta API/Atom discovery, so a kiosk
  stuck on an older updater cannot accidentally reinstall the rollback-prone
  release while being repaired.
- Includes v1.18.22's non-destructive post-install acceptance and the
  persistent signed-login fix.

## v1.18.22 — 2026-09-14

- **Post-install checks can no longer downgrade a kiosk to an old snapshot.**
  Release acceptance is limited to the installed version, the WebUI service,
  and its installed server file. Hardware, MQTT, port, renderer, and display
  differences remain diagnostics instead of rollback conditions.
- **A failed post-check is explicit and non-destructive.** The update reaches
  100 percent, keeps the newly installed release, and records the exact failed
  essential check for troubleshooting. Rollback remains available manually.
- **The persistent 30-day signed login session remains included.** Installing
  this release directly also upgrades kiosks that were repeatedly returned to
  v1.18.12 before the login fix could remain installed.

## v1.18.21 — 2026-09-14

- **Updates no longer force the physical screen through OFF→ON at 95%.** The
  acceptance step verifies the installed version, six core services, Chrome,
  port ownership, and the already requested screen state without changing it.
- **An ON kiosk still gets strict dashboard verification.** An OFF kiosk is
  accepted only when Warden also reports OFF; neither path changes presence or
  power state. The disruptive full OFF→ON cycle remains available as a manual
  diagnostic test.
- **Faster and clearer completion.** Runtime acceptance retries for up to 60
  seconds and reports a runtime failure, rather than sitting at 95 percent in
  a nested physical wake test.

## v1.18.20 — 2026-09-14

- **Beta updates survive GitHub API rate limits.** When GitHub's anonymous API
  returns 403, Beta discovery now reads the newest immutable release tag from
  the public releases Atom feed instead of stopping at 5 percent.
- **Includes bounded wake verification from v1.18.19.** Slower hardware gets a
  short retry window while the same renderer, layout, screenshot, and display
  checks remain mandatory before an update is accepted.
- **Includes isolated VNC close from v1.18.18.** Viewer expiry stops only VNC
  services and preserves Warden, Chrome, renderer, and screen state.

## v1.18.19 — 2026-09-14

- **Do not reject a slow but healthy wake.** Dashboard, renderer, and screenshot
  verification now retry for a bounded period before staged recovery or
  rollback. This accommodates slower monitors and kiosk hardware without
  weakening the final acceptance criteria.
- **Includes the isolated VNC close from v1.18.18.** Closing a remote viewer
  stops only VNC/noVNC after its heartbeat lease expires and never issues a
  kiosk, Chrome, renderer, or screen-state command.

## v1.18.18 — 2026-09-14

- **Closing VNC cannot trigger kiosk lifecycle actions.** Browser unload no
  longer sends duplicate stop requests. The existing heartbeat lease expires
  after five seconds and then stops only `kiosk-novnc.service` and
  `kiosk-vnc.service`.
- **Preserve the kiosk and screen state.** Regression coverage proves the VNC
  stop path contains no Warden state, Chrome, renderer, or screen command, so
  an ON kiosk remains ON and an OFF kiosk remains OFF.
- **Remove the VNC startup race.** The heartbeat lease is established before
  systemd starts VNC, and a normal stop clears stale failure markers belonging
  only to the VNC units.

## v1.18.17 — 2026-09-14

- **VNC has no separate password workflow.** Fresh installs no longer ask for,
  generate, or describe a second VNC password, and the obsolete WebUI handler
  for changing it has been removed. VNC continues to derive its credential
  automatically from the Kiosk Warden administrator login before each start.
- **Readable touch calibration.** The normal 3×3 identity matrix is displayed
  as Standard and a transformed matrix as Custom; raw matrix data remains
  available through diagnostics instead of overflowing the status tile.
- **Explain missing input timing.** If `xprintidle` is absent, Latest input now
  says so explicitly rather than showing the ambiguous Unknown state.

## v1.18.16 — 2026-09-14

- **Test Connections without guessing.** Connections now has dedicated MQTT
  and Home Assistant test actions. MQTT performs a real authenticated publish;
  HA uses the saved URL and token and reports when it is not configured.
- **Protect every authenticated write.** Forms, background actions, VNC
  heartbeats, and close beacons carry an HMAC-bound CSRF token. Missing or
  altered tokens are rejected without running the requested action.
- **Harden the local WebUI.** HTML and JSON responses include restrictive
  browser security headers, and request bodies larger than 1 MiB are rejected
  before parsing.

## v1.18.15 — 2026-09-14

- **Complete the primary English WebUI.** Operational labels, explanations,
  profile actions, remote-control states, connection details, and System
  controls no longer fall back to Danish when English is selected.
- **Explain why touch-to-wake is unavailable.** Capability detection now
  distinguishes a disconnected touch device, a missing event device, missing
  `evtest`, insufficient permissions, and a ready input guardian instead of
  showing the same generic unavailable state for every cause.
- **Align setup guidance with the new navigation.** Installer messages now
  direct users to System and Connections rather than the retired Settings tab.

## v1.18.14 — 2026-09-14

- **Clearer WebUI navigation in Danish and English.** The six areas are now
  Status, Kiosk, Remote Control, Connections, Updates, and System, and every
  page starts with a short description plus the active kiosk name.
- **Connections are grouped together.** The optional Home Assistant setup now
  lives beside MQTT under Connections instead of being mixed into System.
- **Profile zoom selector fixed.** An existing template typo no longer inserts
  visible apostrophes between zoom choices.

## v1.18.13 — 2026-09-14

- **Remembered login now survives WebUI restarts and updates.** Session cookies
  are self-contained and HMAC-signed with the persisted administrator password
  hash instead of depending on an in-memory token table that disappeared every
  time `kiosk-webui.service` restarted.
- **The 30-day option is submitted correctly.** The **Remember me** checkbox is
  now inside the login form and enabled by default. Disabling automatic logout
  also gives the session the remembered duration. Changing the administrator
  password invalidates every previously signed cookie.

## v1.18.12 — 2026-09-14

- **Avoid the white screen on the first VNC start.** The page now waits for the
  VNC and noVNC ports to answer before it points the iframe at the viewer, so
  the first click no longer needs a manual refresh.

## v1.18.11 — 2026-09-14

- **On-demand VNC sessions.** VNC and noVNC are now disabled by default and
  only start when you press **Start VNC**. The same button becomes **Stop VNC**
  while the session is active.
- **VNC closes with the page.** The active page sends a close beacon on
  `pagehide`/`beforeunload` and a short heartbeat timeout stops the services
  if the close beacon is missed.

## v1.18.10 — 2026-09-14

- **Fix black, unresponsive VNC iframe on Remote Control.** The page's inline
  script was a plain (non-f) string, so the embedded VNC password and noVNC
  port were sent to the browser as literal, unevaluated Python placeholder
  text instead of real values. The invalid `port` placeholder was a
  JavaScript syntax error, so the whole script silently failed and the
  iframe's `src` was never set — showing a black, unresponsive box. Direct
  noVNC access (bypassing the iframe) was unaffected, which is why this was
  hard to spot. Fixed by making the block an f-string with the JS braces
  escaped.

## v1.18.9 — 2026-09-14

- **Fix 404 after Start VNC.** The Start VNC action now redirects back to
  Remote Control after restarting the VNC and browser bridge services,
  instead of rendering the page directly as the POST response. Refreshing
  the page after pressing Start VNC previously landed on a 404 because the
  browser replayed the POST-only `/vnc/start` URL.

## v1.18.8 — 2026-09-14

- **Editable MQTT identity.** Kiosk ID and Base topic can now both be changed
  later from Settings. Custom Base topics are preserved, while changing the
  Kiosk ID keeps the optional Codex remote topic aligned with the new ID.

## v1.18.7 — 2026-09-14

- **VNC works with the screen OFF.** x11vnc keeps the X11 framebuffer pollable
  while the monitor is powered down, so remote control no longer requires the
  kiosk display to wake first.
- **Start VNC no longer changes kiosk state.** The explicit Start VNC action
  only restarts the VNC and browser bridge services; it leaves the kiosk's
  current screen state untouched.

## v1.18.6 — 2026-09-14

- **Automatic VNC authentication.** noVNC now derives its access password from
  the Kiosk Warden WebUI login, so remote control no longer asks for a separate
  password. The old VNC password field has been removed.
- **Profile-owned kiosk URL.** The URL/zoom shown by the kiosk is now managed
  only by Kiosk Profiles. Settings shows the active URL read-only, ignores any
  direct URL submission, and MQTT URL changes only take effect when they match
  an existing profile.
- **MQTT profile editing.** Home Assistant can now update the active profile's
  URL and zoom with dedicated entities, and the kiosk navigates to the correct
  URL even when the browser is idle.
- **VNC start button.** Remote Control now has an explicit Start VNC action that
  restarts the VNC and noVNC services before reconnecting.
- **Login keyboard submit.** Pressing Enter on the login page submits the form
  after username and password are entered.
- **Configurable WebUI sessions.** Login can remember the user for 30 days, and
  Settings can turn automatic sign-out after 12 hours on or off.
- **Profiles are the only display source.** The remaining URL field is removed
  from Settings. Control now shows the active profile's URL, and every profile
  has an editable URL and zoom.
- **Dedicated MQTT page.** Broker address, credentials, discovery and stats
  timing now live on a separate MQTT tab instead of the general Settings page.

## v1.18.0 — 2026-09-14

- **Session-based WebUI login.** The Basic Auth prompt is replaced by a real
  first-run administrator setup and an expiring `HttpOnly` session cookie.
  Existing installations keep their password and migrate to the `admin`
  username automatically.
- **Platform capability probing.** Warden detects usable X11/Wayland, sysfs/
  DDC/CEC display control, touch-event access, ambient-light sensors, battery
  telemetry, audio input/output, and capture tools without changing hardware.
  MQTT entities are published only for proven capabilities.
- **Capability-gated hardware control.** Brightness and microphone controls
  exist only when their backend and current permissions work. Optional
  adaptive brightness is opt-in and bounded by configured minimum/maximum
  values.
- **Safe touch-to-wake.** While the screen is OFF, a supported touch input is
  briefly grabbed so the wake gesture cannot pass through to the dashboard.
  Input is released after a configured delay and only after a verified wake.
- **Named kiosk profiles.** Control pages and MQTT can switch between named
  URL/zoom profiles. If the primary dashboard is unreachable, Warden shows a
  local offline page and returns automatically when the primary URL recovers.
- **Portable display and low-resolution support.** `wlopm` and KDE Wayland
  DPMS backends are available alongside X11, and Raspberry Pi wake geometry
  thresholds are configurable.
- **Update and diagnostics integration.** New services, capabilities, and
  scripts are installed, enabled, restarted, validated, and included in
  diagnostics. The offline fallback no longer blocks recovery when Chrome is
  dead.

## v1.17.0 — 2026-09-14

- **Deterministic kiosk state machine.** Screen and renderer transitions move
  through `OFF`, `WAKING`, `ON`, `SLEEPING`, and `RECOVERING` under one lock.
- **Verified wake and staged recovery.** Warden verifies display geometry, the
  expected page, renderer/layout, and a non-blank screenshot before exposing
  the monitor. Recovery escalates from resize and renderer resume to reload,
  and only then restarts Chrome.
- **Portable display backends.** GNOME/X11, Cinnamon/X11, generic X11,
  Raspberry Pi, DDC/CI, and HDMI-CEC are isolated behind a backend interface.
- **OFF→ON acceptance and automatic rollback.** Updates must pass a timed test
  of DPMS, resolution, renderer, screenshot, ports, and wake time or the
  pre-update snapshot is restored.
- **Safe browser cleanup and diagnostics.** Only orphaned processes with the
  dedicated Warden Chrome profile are closed. The WebUI creates a sanitized
  diagnostics ZIP with services, logs, display, touch/input, Chrome, renderer,
  ports and version data, without including `kiosk.conf`.
- **All local ports conflict-checked.** WebUI, VNC, and noVNC ports are
  configurable, range-checked, unique, and tested for active listeners.

## v1.16.4 — 2026-09-14

- **Change the WebUI port later from Settings.** The port is validated against
  the allowed range and active listeners before it is saved. Warden completes
  the current response, restarts only the WebUI through a delayed independent
  systemd scope and automatically redirects the browser to the new address.
- **Safe failure handling.** If the delayed restart cannot be scheduled, the
  previous port is restored in `kiosk.conf` and the WebUI remains reachable.

## v1.16.3 — 2026-09-14

- **Conflict-safe WebUI port during installation.** Installations now validate
  the configured WebUI port, detect an existing TCP listener and ask for an
  alternative instead of silently starting a failed service on port 8080.
  Non-interactive installs can set `KIOSK_WEBUI_PORT`; occupied or invalid
  values stop with an actionable error.
- **The selected port is used everywhere.** It is persisted in `kiosk.conf`,
  loaded by the WebUI systemd service and used for the firewall rule, desktop
  shortcut and final access URLs.

## v1.16.2 — 2026-09-14

- **Stable Smartdash geometry across presence sleep.** Screen-off no longer
  disables the X11 output with `xrandr --off`, which collapsed the logical
  desktop from 1920x1080 to 320x200 and could leave responsive dashboard cards
  measured for the tiny fallback viewport after wake. DPMS still powers down
  the physical monitor while Smartdash pauses cameras and animations.
- **Safe recovery from v1.16.1 OFF state.** Screen-on restores the configured
  output mode and waits for a full kiosk-sized viewport before resuming
  Smartdash rendering and exposing the monitor.

## v1.16.1 — 2026-09-13

- **Fix: screen_off did not actually power down GNOME kiosks.** On GNOME
  desktops, gsd-power (GNOME's own power daemon) was resetting DPMS state
  back to on within about a minute of a manual force-off, so the screen
  visually looked idle (Smartdash paused/blanked its own content) but the
  physical monitor never powered down - a real burn-in risk overnight.
  start-kiosk.sh now masks and stops gsd-power on GNOME kiosks at startup
  (no-op elsewhere). screen_off()/screen_on() also now disable/restore the
  X output directly via xrandr as a second, independent layer, in case DPMS
  alone still gets overridden by some other desktop component in the future.

## v1.16.0 — 2026-09-13

- **Clear HA Smartdash-only scope.** Control now states that Warden can pause
  animations, live cameras and rendering only when the kiosk shows HA
  Smartdash. Physical DPMS screen control still works with other dashboards,
  but their internal visual work cannot be paused by this bridge.
- **Home Assistant MQTT control.** MQTT discovery adds `Smartdash Connection`
  as a diagnostic connectivity entity with retained capability/build/state
  attributes, plus an available-only `Smartdash Rendering` switch. Turning it
  on sends `active`; turning it off sends `idle` through the same local Chrome
  bridge used by automatic screen control.
- **Live retained state.** Warden republishes Smartdash support, state, build,
  release, URL and errors every 15 seconds and after automatic or HA-requested
  state changes. Unsupported dashboards make the switch unavailable.
- **Discovery after self-update.** New MQTT entities are registered during the
  update without requiring a reinstall or shell access.

## v1.15.2 — 2026-09-13

- **Update progress no longer freezes at 20%.** Submitting an update redirects
  to a fresh Updates page. That navigation discarded the polling timer from
  the submitting page, while the fresh page only read status once — commonly
  during the 20% download stage — even though the isolated updater continued
  through validation, backup, installation and restart. A page that initially
  reads a running update now resumes polling every 800 ms until it receives a
  completed or failed status.
- **No duplicate polling timer.** The submit path and redirected-page recovery
  share one guarded polling starter, so a single page cannot accidentally run
  multiple progress loops.

## v1.15.1 — 2026-09-13

- **Fix: Smartdash auto-detection silently missing python3-websocket.**
  `self-update.sh` only ever replaced script/webui files - it never re-ran
  the apt package list from `install.sh`, so kiosks provisioned before
  `python3-websocket` was added there (needed for Smartdash's local Chrome
  debug-port check) could self-update forever without ever getting it,
  always showing "Not detected" with no explanation. `self-update.sh` now
  best-effort installs it during every update if missing (never blocks the
  release install if apt/sudo isn't available non-interactively).
- **Better Smartdash error reporting.** `chrome-lifecycle.py` now writes a
  specific `error`/`error_message` to `smartdash_status.json` when it can't
  run at all - missing `python3-websocket`, Chrome's debug port (9222) not
  responding, or no visible page found - instead of leaving the status file
  untouched. Styring's Smartdash-forbindelse panel and its "Kontroller igen"
  button now show that specific reason instead of a generic "Ikke
  registreret" for all three cases.
- **Clarified: Smartdash-forbindelse is HA Smartdash-specific.** The panel
  now states plainly that this only applies to kiosks running HA Smartdash -
  other dashboards will naturally always show "Ikke registreret" here, which
  is expected, not a bug.

## v1.15.0 — 2026-09-13

- **Optional Home Assistant connection**: a new "Home Assistant" section under
  Indstillinger lets Warden read a sensor's state back from HA using a
  Long-Lived Access Token, with a guided link straight to HA's token screen
  and a live "Test forbindelse" check. The sensor to track is chosen from a
  real dropdown of HA's own power/energy entities — never a free-text
  entity_id to guess.
- **Power on the Overview page**: when a Home Assistant connection and sensor
  are configured, Oversigt gains an "Effekt" tile and a fifth telemetry chart
  alongside CPU/RAM/GPU, temperature, frequency and network — reusing the
  same 6-hour rolling telemetry buffer, no new dependency.
- **Relayed back into Home Assistant**: the same reading is also published as
  a `PC Power` sensor under this Kiosk Warden device via MQTT discovery, so
  it groups with the machine's other diagnostics in HA. Entirely inert for
  installs that never configure the connection - no extra network calls, no
  empty entity left behind.

## v1.14.0 — 2026-09-13

- **Visible automatic Smartdash link**: Control now shows whether HA Smartdash was detected, its active/idle state and build, with an on-demand refresh action.
- **Capability handshake**: Warden queries the active page and applies power state directly when Smartdash exposes its power API; no MQTT credentials, extra IP or manual pairing is required.

## v1.13.0 — 2026-09-13

- **Smartdash-aware idle mode**: screen-off sends a lightweight `idle` event to the current web page, allowing compatible dashboards to pause animations and close live camera sessions without stopping or freezing Chrome.
- **Immediate wake response**: screen-on sends `active` before waking HDMI, so Smartdash can reconnect visible cameras while the monitor warms up.
- **Safe compatibility**: ordinary web pages ignore the event, repeated screen commands preserve the Chrome process, and a kiosk restarted while OFF receives the idle state as soon as its page is ready.

## v1.12.10 — 2026-09-13

- **Mint/Cinnamon HDMI wake**: DPMS is enabled before `force on`, then automatic timeouts are set to zero without `xset -dpms`, preventing Cinnamon from leaving an external HDMI monitor physically off.
- **Invisible visual health checks**: ImageMagick `import -window root` is preferred over the flashing `gnome-screenshot` capture path.
- **Crash-free temporary cleanup**: grey-surface checks explicitly remove their temporary image and no longer retain a `RETURN` trap that can reference an out-of-scope local variable under `set -u`.

## v1.12.9 — 2026-09-13

- **Visual grey-screen watchdog**: while the display is logically ON, health checks inspect the actual X11 surface and detect a blank or solid-grey frame even when Chrome's process, title and URL look healthy.
- **Automatic visual recovery**: the existing staged recovery first reloads and then restarts Chrome if the unusable surface persists.

## v1.12.8 — 2026-09-13

- **Stable presence wake**: repeated `screen_on` commands are idempotent and preserve the Chrome PID whenever Chrome and its HTTP page are healthy.
- **No renderer freezing by default**: screen-off now uses monitor DPMS only and keeps Smartdash paintable, preventing grey screens after physical or automated wake.
- **Targeted recovery only**: `screen_on` restarts Chrome only when the process or dashboard page is genuinely missing or unhealthy.

## v1.12.7 — 2026-09-13

- **Truthful completed status**: stale success messages from an older installed version are automatically hidden instead of remaining at 100% indefinitely.
- **Clearly disabled update action**: when installed and latest versions match, the install button is both functionally disabled and visually muted.

## v1.12.6 — 2026-09-13

- **Faster timed presence wake**: Warden holds DPMS off against Chrome's own X11 window activity, then starts monitor warm-up as soon as the dashboard HTTP page exists, overlapping the final rendering phase without exposing the desktop.
- **Fresh fallback discovery**: rate-limit fallback checks bypass GitHub's short-lived latest-release redirect cache, so a newly published Stable version appears immediately.

## v1.12.5 — 2026-09-13

- **Rate-limit-safe Stable checks**: when GitHub's unauthenticated API quota is exhausted, Warden discovers the current stable tag through GitHub's public latest-release redirect instead of showing a 403 error.
- **No downgrade offers**: the Web UI and overview banner now require a semantically newer version before offering an installation, so stale cached metadata can never present an older release as an update.

## v1.12.4 — 2026-09-13

- **No desktop flash on presence wake**: the monitor now remains physically off while the fresh Chrome renderer starts and is exposed only after the dashboard page is ready.
- **Race-safe hidden startup**: a dedicated wake marker prevents startup recovery and newer screen-off commands from fighting over DPMS state.

## v1.12.3 — 2026-09-13

- **Full low-power presence sleep**: presence-off freezes Chrome rendering and media before DPMS powers down the monitor, avoiding unnecessary background dashboard work.
- **Fresh renderer before wake**: presence-on starts Chrome cleanly behind the powered-off monitor, waits for the dashboard page and only then exposes the display, preventing the former grey wake screen.
- **Bounded DPMS commands**: screen state is published before power-down and X11 power calls cannot block the MQTT control path indefinitely, keeping later presence wake commands responsive.

## v1.12.2 — 2026-09-13

- **Race-free wake during restart**: a delayed OFF-state restore now rechecks the latest requested screen state before touching DPMS, so a simultaneous `screen_on` command always wins.

## v1.12.1 — 2026-09-13

- **Reliable screen wake**: screen power saving now uses DPMS without freezing Chrome's renderer, preventing the kiosk from waking to a solid grey page.
- **Safe OFF-state restore**: restarting Chrome while the screen is off still restores the physical DPMS state without suspending dashboard painting.

## v1.12.0 — 2026-09-13

- **English by default**: every Web UI page, navigation item, control, status, validation message and countdown now uses English on fresh installations.
- **Danish language option**: Settings includes a persistent Interface language selector for switching the complete interface between English and Danish.

## v1.11.0 — 2026-09-13

- **Cross-architecture browser install**: amd64 systems use Google Chrome while ARM systems, including Raspberry Pi OS, install Chromium.
- **Portable dependency handling**: core runtime packages are mandatory while distro-specific desktop and telemetry helpers install opportunistically without breaking the whole installation.
- **Raspberry Pi OS desktop support**: Raspberry Pi installs select the X11/Openbox backend required by Warden's DPMS, xdotool and x11vnc controls; a reboot activates it.
- **Portable VNC and HA identity**: x11vnc discovers the active X authority instead of assuming GDM, and MQTT discovery reports the real hardware model and operating system.

## v1.10.0 — 2026-09-13

- **Telemetry overview**: Overview now shows live CPU, RAM, Intel GPU activity, CPU frequency, CPU/NVMe temperatures and network throughput.
- **Live history graphs**: four lightweight canvas charts retain up to six hours in memory and display the latest hour without page or DOM rebuilds.
- **Low-overhead updates**: telemetry samples every ten seconds, GPU residency every thirty seconds, and redraws existing canvases in place.

## v1.9.2 — 2026-09-13

- **Screenshot on Styring**: the latest kiosk screenshot now appears beside its capture action on the Styring page, while Overview remains a focused status dashboard.

## v1.9.1 — 2026-09-13

- **Clean service restarts**: x11vnc and noVNC now treat their normal termination exit codes as successful, so a deliberate Warden restart no longer leaves transient failed-unit records.

## v1.9.0 — 2026-09-13

- **Dedicated control page**: operational actions have moved from Overview to a new Styring tab, keeping Overview focused on status and diagnostics.
- **Power-profile control**: switch between Strømbesparelse, Balanceret and Ydelse from the web UI or the new Home Assistant MQTT select entity.
- **Warden restart everywhere it belongs**: restart Kiosk Warden from Styring or the new Home Assistant MQTT button, with a five-second web countdown and an independent systemd restart job.

## v1.8.2 — 2026-09-13

- **Visible Warden restart action**: the manual Restart Kiosk Warden button now sits directly below the update controls instead of below rollback and release content where it could be outside the viewport.
- **Accurate post-update state**: a completed update now explicitly reports that Kiosk Warden has already been restarted and no longer presents a misleading second restart requirement.

## v1.8.1 — 2026-09-13

- **Reliable web UI activation after updates**: the updater now schedules the web UI restart as an independent systemd timer unit, preventing the delayed restart from being killed with the completed update scope. New navigation and pages become active immediately after every update.
- **Restart Kiosk Warden control**: the Updates page can restart all Warden and kiosk Chrome services without rebooting the machine. Both Warden restart and full machine restart show a five-second countdown, and the post-update prompt still supports Later.

## v1.8.0 — 2026-09-13

- **Manual update check**: the Updates page now has a dedicated check button that refreshes GitHub release information without installing anything.
- **Live installation progress**: download, validation, backup, file installation and service restart stages are shown in a persistent progress bar that survives the web UI service restart.
- **Controlled reboot**: after a successful update, choose to restart the machine now or later. Restart Now displays a visible five-second countdown before reboot.
- **Web UI address in Home Assistant**: MQTT discovery now adds a Web UI sensor containing the kiosk's complete `http://IP:port` address.

## v1.7.0 — 2026-09-13

- **Dedicated Updates page**: Kiosk Warden now has a separate Updates navigation tab with installed/latest versions, Stable/Beta selection, release notes, installation controls, local snapshots, rollback and the complete changelog.
- **Cleaner Settings page**: software update controls have moved out of general kiosk and MQTT settings.
- **Compatible news link**: the former `/changelog` URL continues to work and opens the new Updates page.

## v1.6.3 — 2026-09-13

- **Reliable failed-update reporting**: if release download, validation, backup or file replacement fails after installation starts, Home Assistant now receives a final `in_progress: false` state instead of leaving the update entity spinning.

## v1.6.2 — 2026-09-13

- **Strict MQTT schema compliance**: optional update fields with no value are omitted rather than published as `null`, allowing Home Assistant to accept every periodic update-state refresh.

## v1.6.1 — 2026-09-13

- **Home Assistant update state compatibility**: internal channel and release metadata is now filtered out before MQTT publication, so Home Assistant accepts and displays the semantic versions, release notes, URL and installation progress.

## v1.6.0 — 2026-09-13

- **Automatic low-power screen state**: `screen_off` now freezes the Chrome page before DPMS powers down the monitor, while `screen_on` resumes it before the display returns. The persisted OFF state is restored after Chrome restarts.
- **Stable and Beta update channels**: choose a channel in Home Assistant or Kiosk Warden. Stable follows GitHub's latest stable release; Beta follows the newest release including prereleases.
- **Release-based updates**: update discovery now reports semantic versions, release notes and the GitHub release URL instead of raw commit hashes.
- **Safe rollback**: every install creates a local snapshot first, and the web UI can restore a previously installed version.
- **Complete update packaging**: Python helpers and the semantic `VERSION` file are now installed and updated with the shell scripts.

## v1.1.1 — 2026-09-05

- **Onboard keyboard visibility fix**: replaced version-dependent internal docking settings with direct `wmctrl`/`xdotool` positioning so the keyboard reliably opens and remains visible.

## v1.1.0 — 2026-09-05

- **Automatic touch keyboard docking**: Onboard is positioned along the bottom edge and automatically shown for text input.
- **Cross-distro support**: the installer detects GDM and LightDM and configures the appropriate automatic login method.
- **Portable touch keyboard**: Onboard works across GNOME, Cinnamon, MATE and Xfce, with GNOME's keyboard used only as a fallback.
- **VNC password management**: Settings can update the x11vnc password and restart its service.
- **Flexible installation**: configure kiosk, MQTT and VNC interactively or defer configuration to the Web UI.
- `git` became an explicit installation dependency for self-updates.

## v1.0.0 — 2026-08-30

First official release.

- **Self-update from GitHub**: fetch and install scripts, Web UI and systemd units without SSH.
- **Home Assistant updates**: an MQTT update entity reports and installs new releases.
- **Built-in changelog**: release history is available directly in the Web UI.
- **Overview notifications**: the dashboard reports newly available releases.
- Consistent page width across every section.

## Earlier development changes

- Split the Web UI into shared navigation pages for status, VNC and configuration.
- Added the custom shield/monitor logo and desktop shortcuts.
- Added colour-coded RAM, disk and CPU temperature health thresholds.
- Added live IP, uptime, resource, Chrome and hardware information.
- Added browser-based VNC remote control through x11vnc, noVNC and websockify.
- Added the dependency-free Python Web UI on port 8080.
- Established the self-healing Chrome kiosk and complete Home Assistant MQTT integration.
