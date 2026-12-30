# kiosk-warden

## Kiosk lifecycle and recovery

Warden uses a locked state machine (`OFF`, `WAKING`, `ON`, `SLEEPING`, and
`RECOVERING`). A wake is shown only after the minimum resolution, expected
Chrome URL, completed document, renderer state, and dashboard width have been
verified. Recovery proceeds through resize,
renderer resume, reload, and finally a Chrome restart.

The Screen page can run a real OFF→ON acceptance test and create a sanitized
diagnostics ZIP. Updates run the same test and restore their pre-update snapshot
if it does not pass before the deadline.

Choose display control with `KIOSK_SCREEN_BACKEND`: `auto` (recommended),
`gnome-x11`, `cinnamon-x11`, `x11`, `raspberry-pi`, `ddc`, or `cec`. Local
WebUI, VNC, and noVNC ports are configurable under Settings → This machine and
conflict-checked.
Browser cleanup is restricted to Wardens dedicated `~/.config/chrome-kiosk`
profile. Diagnostics never include `kiosk.conf` and redact common password,
token, and Authorization patterns.

Self-healing Ubuntu Chrome kiosk with full Home Assistant MQTT control — a
scripted, TouchKio-style parity layer built on bash + systemd instead of
Electron.

Turns a plain Ubuntu desktop machine into a kiosk that:

- Boots straight into Chrome, fullscreen, on a URL you choose.
- Publishes CPU/RAM/temperature/uptime/IP stats to MQTT every N seconds.
- Exposes Home Assistant MQTT-discovery entities: screen on/off, window mode
  (Kiosk/Fullscreen/Windowed), theme, zoom, volume, on-screen keyboard, URL
  text field, reboot/shutdown/refresh buttons, and health/diagnostic sensors.
- Turns on a touch on-screen keyboard by default on install, using
  `onboard` so it works the same on GNOME, Cinnamon (Linux Mint), MATE, or
  Xfce — toggle it off/on later from the web UI or Home Assistant.
- Watches itself: a health-check loop polls Chrome via remote debugging every
  20s, reloads on a blank/error page, and restarts Chrome after repeated
  failures. A separate watchdog restarts Chrome if the process dies outright.
- Takes config backups, triggerable from Home Assistant.
- Ships a small built-in **web UI** for setup and local control — no SSH or
  terminal needed after the first install.
- Bundles browser-based **VNC remote control** (x11vnc + noVNC): click
  directly on the kiosk's screen from the web UI, including a fullscreen
  toggle. VNC only runs after you press **Start VNC**, and it stops when the
  remote-control page is closed.
- Ships its own icon (`icon.svg`) — used as the browser favicon and as the
  icon for both desktop shortcuts.
- Uses monitor DPMS for reliable presence-driven sleep while Smartdash remains
  paintable. Repeated ON commands never restart a healthy Chrome process;
  restart recovery is reserved for a missing process or dashboard page.
- The animation, live-camera, and rendering pause bridge only works with **HA
  Smartdash**. Screen DPMS control still works for other dashboards, but
Warden cannot pause their internal visual work.
- Publishes retained `Smartdash Connection` diagnostics and an available-only
  `Smartdash Rendering` MQTT switch in Home Assistant. The switch sends
  `active`/`idle` through the same local Chrome bridge used by automatic screen
  control.
- Uses GitHub Releases with selectable Stable/Beta channels, semantic
  versions, release notes, automatic pre-update snapshots, and rollback.
- Supports automatic profile rotation by interval (Cycle mode) or a repeating
  daily timetable using the kiosk machine's local time.
- Provides a dedicated **Updates** page in the web UI with channel selection,
  release details, install controls, snapshot history, rollback, and the full
  changelog.
- Shows persistent stage-by-stage update progress, offers reboot now/later,
  and displays a five-second countdown before an update-triggered reboot.

## Install

Supported desktop platforms include Ubuntu, Linux Mint, Debian-derived desktop
systems, and Raspberry Pi OS Desktop on `amd64`, `arm64`, or `armhf`. The
installer selects Google Chrome on `amd64` and Chromium on ARM. Raspberry Pi OS
Bookworm and newer default to Wayland; Kiosk Warden switches Raspberry Pi OS to
the X11/Openbox backend during installation because its DPMS, xdotool,
and x11vnc controls currently require X11. Reboot after installation
to activate that change. Raspberry Pi OS Lite is not supported without first
installing a desktop environment.

On a fresh Ubuntu Desktop machine, logged in as the user that should run the
kiosk:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/MRDonnii/kiosk-warden/main/install.sh)
```

Early on it asks: **configure now in the terminal, or skip and finish later
in the web UI?** Answering no (or piping in `CONFIGURE_NOW=no`) installs
everything with placeholder values and skips straight to the apt/systemd
setup — you then create the administrator login and open the web UI's Settings page to set the
real kiosk name/URL/MQTT details and passwords. Answering yes asks for kiosk
name/id, the URL to display, MQTT broker host/user/password, and a VNC
password (input is read from your terminal even when piped through `curl`).

You can skip all of it non-interactively by pre-setting environment
variables before running it (this also skips the corresponding prompts even
when `CONFIGURE_NOW` isn't set):

```bash
KIOSK_NAME="Kitchen" KIOSK_ID="kiosk_kitchen" KIOSK_URL="http://homeassistant.local:8123" \
MQTT_HOST="192.168.1.10" MQTT_USER="local" MQTT_PASS="secret" \
KIOSK_WEBUI_PORT="8081" \
bash <(curl -fsSL https://raw.githubusercontent.com/MRDonnii/kiosk-warden/main/install.sh)
```

Or force the terminal question itself to a fixed answer:

```bash
CONFIGURE_NOW=no bash <(curl -fsSL https://raw.githubusercontent.com/MRDonnii/kiosk-warden/main/install.sh)
```

What it does:

- Installs required apt packages and Google Chrome (adds Google's apt repo
  if missing).
- Copies the scripts to `~/kiosk/` and unit files to
  `~/.config/systemd/user/`.
- Writes `~/kiosk/kiosk.conf` from your answers (never overwrites an
  existing one).
- Enables and starts the systemd **user** services.
- Adds a passwordless sudo rule for `reboot`/`poweroff` only.
- Masks sleep/suspend/hibernate so the screen never sleeps.
- Installs `onboard` and enables it as the on-screen keyboard by default
  (falls back to GNOME's own accessibility keyboard only when GNOME Shell
  is actually the desktop in use).
- Detects the display manager and sets up autologin for your user
  accordingly: GDM (Ubuntu/GNOME, X11 forced — touch/kiosk automation needs
  it) or LightDM (Linux Mint and others).
- Installs the web UI (`~/kiosk/webui/server.py`) as a systemd user service.
  Port 8080 is used by default; if it is occupied, the interactive installer
  asks for another port. Non-interactive installs set `KIOSK_WEBUI_PORT`.
- Adds two desktop shortcuts: **Start Kiosk** (restarts Chrome + the
  watchdog) and **Kiosk Setup** (opens the web UI in a browser).

A reboot after install is recommended so GDM autologin and the boot-time
services take effect.

## Web UI (setup + control)

The installer starts a small web server on the kiosk itself:

```
http://localhost:8080         — from the kiosk machine
http://<kiosk-ip>:8080        — from any device on the same network (phone, laptop)
```

The port can be changed later under **Settings → This machine → Advanced: ports**. Warden checks
that the new port is valid and free, restarts only the Web UI after returning
the confirmation page, and redirects the browser to the new address. If a host
firewall is enabled, the new TCP port must also be allowed there.

It binds to `0.0.0.0` by default so you can finish setup from your phone
without plugging in a keyboard. **The first thing you must do is open it and
create an administrator username and password** — until a login is created,
the page only shows that setup form (nothing else is reachable). Afterwards,
the built-in login page creates a private, signed browser session that survives
WebUI restarts and updates. **Remember me** keeps it for up to 30 days; changing
the administrator password invalidates existing sessions. Every page remains
protected. Because the port is reachable from your whole LAN,
don't leave that first-run window open longer than necessary.

The front page is a home screen: your apps as icons, a dock underneath, and
every page as a window on top. On a phone the dock holds the most used pages
and the rest are icons.

| Page | What is there |
|---|---|
| **Home** | Your apps, how things are in one line, the screen, the standby, memory and disk |
| **Overview** | How things are right now, a picture of the screen and the most used controls. The status line on Home leads here. The **Events** tab tells what happened and when |
| **Servers** | Every machine at home in one place: does it answer, since when, and how fast |
| **Store** | Apps to install, also from your own compose file, and **My apps**: everything that runs, with start, stop, settings, backup, log and automatic care |
| **Files** | Shared folders and drives: browse, upload, download, move, search and a recycle bin |
| **Drives** | Disks and their health, take a drive into use, format, shared folders and who may use them |
| **Machines** | Virtual machines: Ubuntu, Debian, Windows or an ISO file, with screen and snapshots |
| **Screen** | On/off, brightness, volume, keyboard, zoom, temporary page, profiles, remote control and troubleshooting. Works without MQTT and Home Assistant |
| **Standby** | Take over for a main server and give back, when a standby is set up |
| **Performance** | Measurements and graphs, services, USB, ports, tasks, power profile, restart and shut down |
| **Settings** | Appearance, this machine, connections, messages, updates and access |

Store, Files, Drives, Machines and Standby need the server part, which is set
up once with `sudo ~/kiosk/setup-machine.sh`. The packages behind apps, sharing
and virtual machines are only installed when you press for them.

Five colour themes (Nattevagt, Papir, Lyng, Kridt and Glød) come in light,
dark or like the device; the choice is kept in the browser. English is the
default, and **Settings → This machine → Language** switches the whole interface
to Danish. MQTT and the optional Home Assistant connection are saved and tested
in one step under **Settings → Connections**. Authenticated write actions are
protected by a session-bound CSRF token and oversized requests are rejected.

If you'd rather keep it off the network entirely, set `KIOSK_WEBUI_HOST=127.0.0.1`
as an `Environment=` line in `~/.config/systemd/user/kiosk-webui.service`
and run `systemctl --user restart kiosk-webui.service`.

### Your own home screen

Press **Customise the home screen** (or hold an icon) to move icons, make a
folder by dropping one icon on another, hide what you do not use and give things
your own names. It works with mouse, finger and keyboard. A shortcut can lead to
any `http` or `https` address and have a letter, a colour or a picture (PNG, JPG,
GIF, WebP or ICO, at most 128 KB), which is stored on the machine. The
arrangement is kept on the machine and is the same on every device; **Restore
default** brings the first one back.

### Messages to your phone

Under **Settings → Messages**, paste your Pushover keys (recommended) or an ntfy
topic, and press **Send a test**. Kiosk Warden then looks about once a minute and
writes when something is wrong and when it is good again. Repeats are limited,
several problems at once become one message, and messages wait while the internet
is down. During quiet hours only the important ones are sent. The keys are kept
by the server part, readable by root only, and are never shown again.

An ntfy topic works like a password: anyone who knows it can read the messages.
A machine that is switched off cannot send anything; if this machine must be
watched too, let another one do it.

### Automatic care of apps

Under **Store → My apps → Automatic care**, choose per app:

- **Backup every night.** The app stops briefly while the backup is made. Seven
  daily and four weekly backups are kept, and the last good one is never removed.
  Files in shared folders are not part of it. A second drive can hold an extra
  backup.
- **New versions:** do nothing, tell me, or update at night. An update always
  makes a backup first, and the old version comes back if the new one does not
  keep running. The app's data is not put back by itself; restore it from the
  backup if needed.

A missed night is caught up later, and an interrupted one is cleaned up. Once a
month a backup is read through to see that it is unchanged; that is not the same
as a trial restore. The standby's own apps and locked containers are never
touched, and nothing starts while the standby runs or is taking over.

Drives formatted as exFAT or NTFS cannot keep files private, so anyone who can
read such a drive can read the backups on it.

### Servers

This machine, the main server and the witness are there by themselves; add
others with a name and an address. **Keep watch in the background** is off until you turn it on.
Only private home addresses are contacted, and nothing is ever changed on the
other machines. Processor, memory and disk can be shown from `node_exporter` or
from another Kiosk Warden that shares its readings with a key. Sharing is off
until you turn it on, and the key travels unencrypted on the home network.

### What happened

**Overview → Events** gathers restarts and power cuts, the main server and the
standby, apps, drives, updates, screen repairs and blocked sign-ins in one list.
A source that cannot be read is said to be unknown. **Help me find the fault**
makes a text to copy to someone who helps you. Passwords, keys and outside
addresses are taken out, but read it through before you send it.

### Apps that write in your files

An app can be given a folder below `filer/` on a drive or another place. To
write there, the place must be mounted `nosuid` and `nodev`; otherwise a
program the app leaves behind could become root on the machine. Drives taken
into use on the Drives page already are, and the system disk's own `filer/` is
closed to other accounts. For any other place in
`/etc/kiosk-warden/machine.json`, mount its `filer` folder on top of itself
with one line in `/etc/fstab`, and restart the machine:

```
/srv/data/filer  /srv/data/filer  none  bind,nosuid,nodev,nofail  0  0
```

Without it an app can still be given the folder read-only.

### A witness for the standby (optional)

A second small machine in the house, such as a Raspberry Pi, can watch the main
server on its own. The Standby page then shows it as a box of its own: whether
it answers and whether it agrees with this machine. It is information only:
Kiosk Warden never takes over by itself, and a silent or disagreeing witness
never blocks taking over or handing back. It does make the standby "need
attention" until it is sorted out.

Add one key to `/etc/kiosk-warden/machine.json`:

```json
"reserve_witness": {"name": "Raspberry Pi", "address": "192.0.2.12:8790"}
```

The witness is your own program. It must answer `GET /` on that address with
JSON of at most 4 KB:

```json
{"v": 1, "main": "up", "since": 1767225000, "checked": 1767225600, "network": true, "version": "1"}
```

`main` is `up`, `down` or `unknown`, `checked` is when it last looked (older
than 60 seconds counts as doubt), `since` is when the current state began and
`network` says whether it can reach the router. Redirects and proxies are not
used, it has about two seconds to answer, and the answer is kept for a few
seconds.

## Remote control (VNC)

The installer sets up `x11vnc` (shares the live X11 session) and bridges it to
the browser with `noVNC` + `websockify`:

- Raw VNC (for a normal VNC client like TigerVNC/RealVNC): `<kiosk-ip>:5900`
- Browser-based (noVNC): `http://<kiosk-ip>:6080/vnc.html`
- Or use remote control on the **Screen** page of the web UI, which embeds
  the same viewer with a fullscreen button — you can click directly on the
  kiosk's screen from your phone or laptop.

The VNC password is managed automatically from your Kiosk Warden login. The
WebUI embeds noVNC with that password, so you do not have to enter a separate
VNC password. VNC can connect while the physical display is OFF because
`x11vnc` keeps polling the framebuffer with DPMS handling disabled.

VNC is disabled by default. Remote control on the Screen page starts both services only
when you ask for it and can be stopped again from the same place. A short heartbeat timeout stops only the two VNC services
after the viewer closes; it never changes the kiosk, Chrome, or screen state.
Services: `kiosk-vnc.service` (x11vnc) and `kiosk-novnc.service` (the web
bridge on port 6080). Changing the WebUI login password also updates the VNC
password.

## Updating

**Settings → Updates** shows the installed and the newest version, searches and
installs, with a choice between stable and test releases. The progress stays
visible while the web page restarts, and afterwards it offers to restart Kiosk
Warden or the machine. Earlier versions can be restored from the local
snapshots, and the changelog is on the same page.

The server part has full rights on the machine, so it is never replaced by
itself: when a release brings a new one, the page shows **Update the server
part**. Press it once. Until then the old one keeps running, and what needs the
new one says that it is waiting.

It also shows up in Home Assistant: a `update.kiosk_..._update` entity
reports `installed_version`/`latest_version` (checked every 30 minutes) and
its **Install** button triggers the same update over MQTT — no need to open
the web UI at all. Both paths run `scripts/self-update.sh` in its own
`systemd-run --user` scope, so it survives restarting `kiosk-webui.service`
or `kiosk-mqtt-control.service` on itself.

### Operating system updates

Kiosk Warden also reports the operating system's own updates to Home Assistant:
`update.kiosk_..._system_updates` shows how many apt packages and snaps are
waiting (for example *40 opdateringer*), a short summary of the notable ones and
the full list in its attributes, and `binary_sensor.kiosk_..._reboot_required`
turns on when the system wants a restart. The numbers come from a simulated
upgrade run as the kiosk user once an hour (`scripts/system-updates.sh check`
prints them as JSON).

Installing them from Home Assistant (the entity's **Install** button, with
progress) needs a one-time setup on the kiosk:

```bash
sudo ~/kiosk/setup-system-updates.sh
```

It installs `scripts/system-update-root.sh` as the root-owned
`/usr/local/sbin/kiosk-warden-system-update` and a sudoers rule that lets the
kiosk user run exactly that file, with no arguments, without a password. The
helper runs `apt-get upgrade --with-new-pkgs` (new kernels included) and
`snap refresh`, restarts no services and logs to
`/var/log/kiosk-warden-system-update.log`. When the browser package was updated,
Kiosk Warden restarts the browser the next time the screen is off. A new kernel
waits for a restart (`Reboot Required` turns on; the **Reboot** button does it).
`sudo ~/kiosk/setup-system-updates.sh --remove` takes the rule and the helper
away again. `install.sh` runs the setup on new installations; until it has run,
the entity shows the updates without an Install button and says how to set it up.

When Claude Code's native install (`~/.local/bin/claude`) is on the kiosk,
`update.kiosk_..._claude_code` shows its installed and latest version (the npm
dist-tag of the channel in `~/.claude/settings.json`, `latest` by default). Its
**Install** button runs `claude update` as the kiosk user; running Claude
sessions keep their version until they are started again
The hourly `claude-code-keep-latest.timer` (`keep-latest`) installs a newer version, removes old
versions (the current one and any a running process uses are kept) and restarts
`claude-rc@*` services on an older version only between 03:00 and 05:00.
(`scripts/claude-code-update.sh check` prints the versions as JSON).

Codex CLI works the same way: when `~/.local/bin/codex` is there,
`update.kiosk_..._codex_cli` shows the installed and the latest version (npm
dist-tag `latest` of `@openai/codex`) and its **Install** button runs
`codex update` as the kiosk user. After a good update only the current standalone release in
`~/.codex/packages/standalone/releases` is kept (a release a running process still
executes from is removed on a later run). The hourly `codex-keep-latest.timer`
runs `scripts/codex-update.sh keep-latest`: installs a newer Codex, restarts the
managed app-server onto it and prunes old releases
(`scripts/codex-update.sh check` prints the versions as JSON).

### Self-healing screen (LightDM kiosks)

LightDM logs the kiosk user in once per start. When the kiosk session later ends
(the X server or Openbox exits for any reason), LightDM falls back to its login
screen and does not log in again by itself: the screen shows the login screen,
Chrome crash-loops with "Missing X server", and the kiosk stays dark until
someone restarts LightDM or reboots. Kiosk Warden fixes this on its own:

- The watchdog (`scripts/display-guard.sh`, run every 15 seconds) looks for a
  graphical session on `seat0`. If there is none for 60 seconds (never in the
  first 3 minutes after boot, when the autologin is still on its way), it
  restarts LightDM through a small root helper, at most once every 5 minutes.
- `scripts/display-recover-root.sh` is installed as the root-owned
  `/usr/local/sbin/kiosk-warden-display-recover` and runs only without arguments
  and without a password through one sudoers rule. It restarts LightDM only
  when LightDM auto-logs in exactly that user, nobody has a graphical session,
  LightDM did not just start, and not more than 3 times per hour and 2 minutes
  apart. It never touches a running kiosk or someone who is logged in.
- One-time setup (`install.sh` runs it on new installations; if the login screen
  is showing right now, it is fixed immediately):

  ```bash
  sudo ~/kiosk/setup-display-recovery.sh
  ```

  `sudo ~/kiosk/setup-display-recovery.sh --remove` takes the rule and the
  helper away again; `KIOSK_DISPLAY_RECOVERY=false` in `kiosk.conf` turns the
  guard off.
- Every recovery is written to `~/kiosk/recovery.log` and
  `journalctl -t kiosk-warden-display-recover`. While the login screen shows,
  the health detail says so (instead of "Chrome is not running") and, if the
  setup is missing, how to run it. `~/kiosk/display-guard.sh` prints `ok`,
  `missing` or `not-applicable`.

## Layout

```
scripts/    the kiosk scripts, installed to ~/kiosk/ (includes self-update.sh)
rootsrc/    parts of the server part, put into scripts/machine-root.py by
            tools/build_root.py (run it after a change, --check compares)
webui/      the web UI (Python 3 stdlib, no pip installs), installed to ~/kiosk/webui/
systemd/    user service units, installed to ~/.config/systemd/user/
install.sh  the installer above
icon.svg    logo used as favicon and desktop-shortcut icon
CHANGELOG.md  shown under Settings → Updates
kiosk.conf.example  reference for the config file the installer generates
```

## Config

Everything lives in `~/kiosk/kiosk.conf` (not tracked in git — see
`kiosk.conf.example`):

```bash
KIOSK_NAME="My Kiosk"
KIOSK_ID="my_kiosk"
KIOSK_URL="http://homeassistant.local:8123"
MQTT_HOST="127.0.0.1"
MQTT_PORT=1883
MQTT_USER=""
MQTT_PASS=""
BASE_TOPIC="home/kiosk/my_kiosk"
CODEX_REMOTE_TOPIC="home/codex/my_kiosk/remote_control"
STATS_INTERVAL=10
```

After editing it by hand, restart the affected services and re-run
discovery:

```bash
systemctl --user restart kiosk-chrome.service kiosk-mqtt-stats.service kiosk-mqtt-control.service
~/kiosk/mqtt-discovery.sh
```

`CODEX_REMOTE_TOPIC` drives an optional "Genstart Codex Remote" button that
restarts a `codex-remote-control.service` unit if you happen to run one; it's
a harmless no-op otherwise.

Both `KIOSK_ID` and `BASE_TOPIC` can also be changed later from Settings.
Changing `KIOSK_ID` updates the Codex remote topic; `BASE_TOPIC` stays exactly
as entered, so custom MQTT layouts are preserved.

## MQTT topics

Base topic: `home/kiosk/<KIOSK_ID>`

```
.../online/status
.../stats/*            (cpu_load, ram_used, cpu_temperature, uptime, ip_address, ...)
.../state/*            (url, window_mode, screen, keyboard, theme, page_zoom, volume, power_profile, ...)
.../health/status       ON/OFF
.../health/detail
.../diagnostic/*        (errors, heartbeat, version, last_backup, last_recovery, ...)
.../stats/web_ui_url    (complete Web UI address, for example http://192.0.2.10:8080)
.../command             (reload, hard_reload, restart_chrome, restart_warden, screen_on, screen_off,
                          fullscreen, home, reboot, shutdown, backup,
                          Kiosk/Fullscreen/Windowed, Dark/Light/Auto, or a raw http(s) URL)
.../set_url
.../set_zoom
.../set_theme
.../set_volume
.../set_power_profile   (Strømbesparelse, Balanceret or Ydelse)
.../update/state        (JSON: installed_version/latest_version, checked every 30 min)
.../update/install      (send "install" to trigger self-update.sh, same as the HA update entity's button)
.../system_updates/state            (JSON: installed_version = the OS, latest_version = "N opdateringer", hourly)
.../system_updates/attributes       (JSON: packages, snaps, security, new_kernel, reboot_required, ...)
.../system_updates/reboot_required  (ON/OFF)
.../system_updates/install          (send "install" to install them, same as the HA entity's Install button)
```

Test manually:

```bash
mosquitto_sub -h <MQTT_HOST> -t 'home/kiosk/<KIOSK_ID>/#' -v
mosquitto_pub -h <MQTT_HOST> -t 'home/kiosk/<KIOSK_ID>/command' -m reload
```

## Services

```bash
systemctl --user status  kiosk-chrome kiosk-mqtt-stats kiosk-mqtt-control kiosk-watchdog kiosk-health kiosk-webui kiosk-vnc kiosk-novnc
systemctl --user restart kiosk-chrome kiosk-mqtt-stats kiosk-mqtt-control kiosk-watchdog kiosk-health kiosk-webui kiosk-vnc kiosk-novnc
```

## Multi-machine

`KIOSK_ID` namespaces everything (MQTT topics, HA unique_ids, sudoers file
name is shared but scoped to the local user), so you can run the installer
on as many kiosks as you like against the same broker — just give each one
a distinct `KIOSK_ID`.

## License

Starting with this change, the code is licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE) (SPDX: `PolyForm-Noncommercial-1.0.0`). It is free for non-commercial use: private, home and hobby use, teaching and non-profit associations. Commercial use requires written permission from the author, [MRDonnii](https://github.com/MRDonnii).

Bundled files from other projects keep their own licence and copyright; see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
