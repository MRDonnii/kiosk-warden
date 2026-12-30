#!/usr/bin/env bash
# One-time setup for the page "Server" (apps in Docker, containers and services). Run it as the kiosk user with sudo:
#   sudo ~/kiosk/setup-machine.sh            (undo: --remove; apps, their data and the settings are kept)
# Needed only once: a later version of the helper is fetched from the same release by a click on the page Updates ("update").
#
# It installs machine-root.py as /usr/local/sbin/kiosk-warden-machine (owned by root, so the kiosk user cannot change it)
# with a sudoers rule for exactly that file, copies the app catalog to /usr/local/share/kiosk-warden/apps.json, creates the
# root-only folders for apps, jobs and data, and a boot unit that rolls back an update a power cut interrupted.
# /etc/kiosk-warden/machine.json (services, locked containers, images to keep, free space) belongs to root and is never
# overwritten. Folders in "host_paths" there can be used by apps (exactly those folders, not folders inside them, and no
# two listed folders inside each other). Only root may be able to change the folders on the way to them, and an app may only
# write in one on a filesystem mounted nosuid,nodev, so it cannot leave a setuid file or a device file for the kiosk user.
# A service with a web page can have "web_port" (a number) there; the Docker page then shows it with a button that opens it.
# "standby_services" ([{unit, name, order}]) start and stop with the standby apps; the boot unit disables and stops them, so
# they never start by themselves. With "main_down_file" set, standby only starts when that file is fresh and says "down": true.
# "reserve" ({app id or standby unit: {...}}, all optional) tells when each of them is ready and works:
#   copy_file, copy_max_hours   the status file a copy script writes {"v":1,"state":"ok|skipped|failed","at":N,"ok_at":N,"text":""}
#                               (seconds; ok_at is the age of the data, 0 = no usable copy) and when a copy is too old (26)
#   main_address                "host:port" of the same thing on the main server; the standby never starts while it answers
#   ready_address, ready_seconds  a service must answer there within that time (300); without an address: must stay up that long (15)
#   test_unit                   a oneshot unit made by root that tests the copy without touching the network
#   path                        a folder whose disk needs min_free_gb free
set -euo pipefail

HELPER=/usr/local/sbin/kiosk-warden-machine
RULE=/etc/sudoers.d/kiosk-warden-machine
CONF=/etc/kiosk-warden/machine.json
SHARE=/usr/local/share/kiosk-warden
UNIT=/etc/systemd/system/kiosk-warden-machine-recover.service

[[ $EUID -eq 0 ]] || { echo "Kør den med sudo: sudo $0" >&2; exit 1; }
user="${SUDO_USER:-}"
[[ -n "$user" && "$user" != root ]] || { echo "Kør den med sudo fra kiosk-brugeren (ikke som root)." >&2; exit 1; }

if [[ "${1:-}" == "--remove" ]]; then
  if [[ -f "$UNIT" ]]; then systemctl disable kiosk-warden-machine-recover.service >/dev/null 2>&1 || true; rm -f "$UNIT"; systemctl daemon-reload || true; fi
  # The timer for phone messages, if it was turned on, calls the helper that goes away.
  systemctl disable --now kiosk-warden-notify.timer >/dev/null 2>&1 || true
  rm -f /etc/systemd/system/kiosk-warden-notify.{timer,service}
  rm -f "$RULE" "$HELPER"
  echo "Fjernet: $RULE og $HELPER. Apps, data (/srv/kiosk-apps) og $CONF er bevaret."
  exit 0
fi

here="$(dirname "$(readlink -f "$0")")"
src="$here/machine-root.py"
[[ -f "$src" ]] || { echo "Mangler $src" >&2; exit 1; }
[[ -x /usr/bin/python3 ]] || { echo "Mangler /usr/bin/python3" >&2; exit 1; }
catalog=""
for candidate in "$here/catalog/apps.json" "$here/../catalog/apps.json"; do
  [[ -f "$candidate" ]] && { catalog="$candidate"; break; }
done

install -d -o root -g root -m 0755 /etc/kiosk-warden "$SHARE"
install -d -o root -g root -m 0700 /etc/kiosk-warden/apps /var/lib/kiosk-warden /var/lib/kiosk-warden/jobs \
  /var/lib/kiosk-warden/locks /var/lib/kiosk-warden/tmp /srv/kiosk-apps /srv/kiosk-apps/.backup /srv/kiosk-apps/.removed

if [[ ! -e "$CONF" ]]; then
  user_units="$(getent passwd "$user" | cut -d: -f6)/.config/systemd/user"
  python3 -I - "$CONF" "$user_units" <<'PY'
import json, os, subprocess, sys

def there(unit):
    out = subprocess.run(["systemctl", "show", unit, "--property=LoadState", "--value"], capture_output=True, text=True)
    return out.stdout.strip() == "loaded"

# (unit, name, may be stopped). A service other machines depend on can only be restarted.
# The reserve's own unit is not here: the reserve is never started or stopped from this page.
known = [("docker.service", "Docker", False),
         ("AdGuardHome.service", "AdGuard Home (DNS)", False), ("unbound.service", "Unbound (DNS)", False),
         ("tailscaled.service", "Tailscale", False), ("fleetdeck-agent.service", "FleetDeck", False),
         ("rustdesk.service", "RustDesk (fjernskærm)", True), ("glances-web.service", "Glances (målinger)", True),
         ("cups.service", "Printer (CUPS)", True)]
user = [("kiosk-chrome.service", "Browseren på skærmen", False), ("kiosk-mqtt-control.service", "Styring fra Home Assistant", False),
        ("kiosk-mqtt-stats.service", "Målinger til Home Assistant", False), ("kiosk-watchdog.service", "Vagt for skærm og browser", False),
        ("kiosk-health.service", "Sundhedstjek", False), ("zigbee-failover-web.service", "Zigbee-reserven", False)]
rows = lambda found: [{"unit": u, "name": n, "stop": s} for u, n, s in found]
data = {"services": rows(k for k in known if there(k[0])),
        "user_services": rows(u for u in user if os.path.isfile(os.path.join(sys.argv[2], u[0]))),
        "locked_containers": ["aihub-reserve"], "keep_images": ["aihub-reserve:*"], "min_free_gb": 5,
        "allow_custom": True, "host_paths": [], "main_down_file": "", "standby_services": []}
with open(sys.argv[1], "x", encoding="utf-8") as fh:
    json.dump(data, fh, ensure_ascii=False, indent=2)
    fh.write("\n")
PY
fi
chown root:root "$CONF"
chmod 0644 "$CONF"

if [[ -n "$catalog" ]] && python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); assert isinstance(d.get("apps"), list)' "$catalog"; then
  install -o root -g root -m 0644 "$catalog" "$SHARE/apps.json"
else
  echo "Advarsel: kataloget over apps mangler; egne apps kan stadig installeres." >&2
fi

install -o root -g root -m 0755 "$src" "$HELPER.new"  # then swapped in one step, also while the old one runs
mv -f "$HELPER.new" "$HELPER"
tmp="$(mktemp)"
printf '%s ALL=(root) NOPASSWD: %s\n' "$user" "$HELPER" >"$tmp"
if ! visudo -cf "$tmp" >/dev/null; then rm -f "$tmp"; echo "sudoers-reglen blev afvist af visudo" >&2; exit 1; fi
install -o root -g root -m 0440 "$tmp" "$RULE"
rm -f "$tmp"

if command -v systemctl >/dev/null 2>&1 && [[ -d /run/systemd/system ]]; then
  cat >"$UNIT" <<EOF
[Unit]
Description=Kiosk Warden: roll back app jobs a power cut interrupted
# After only: virtual machines and shared folders are optional, and the unit must run without them.
After=docker.service libvirtd.service smbd.service
Wants=docker.service

[Service]
Type=oneshot
# Stays active, so it runs once per boot and never again in the middle of a takeover.
RemainAfterExit=yes
ExecStart=$HELPER recover --boot

[Install]
WantedBy=multi-user.target
EOF
  chmod 0644 "$UNIT"
  systemctl daemon-reload
  systemctl enable kiosk-warden-machine-recover.service >/dev/null 2>&1 || true
fi

echo "OK: siden Server kan nu styre apps, containere og tjenester. Indstillingerne ligger i $CONF."
