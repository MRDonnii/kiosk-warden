#!/usr/bin/env bash
# One-time setup for the page "Maskinen" (containers and services). Run it as the kiosk user with sudo:
#   sudo ~/kiosk/setup-machine.sh            (undo: --remove)
#
# It installs machine-root.py as /usr/local/sbin/kiosk-warden-machine (owned by root, so the kiosk user cannot change it)
# with a sudoers rule for exactly that file. The helper checks every argument itself. The services the page may touch are
# listed in /etc/kiosk-warden/machine.json, which also belongs to root; an existing list is never overwritten.
set -euo pipefail

HELPER=/usr/local/sbin/kiosk-warden-machine
RULE=/etc/sudoers.d/kiosk-warden-machine
CONF=/etc/kiosk-warden/machine.json

[[ $EUID -eq 0 ]] || { echo "Kør den med sudo: sudo $0" >&2; exit 1; }
user="${SUDO_USER:-}"
[[ -n "$user" && "$user" != root ]] || { echo "Kør den med sudo fra kiosk-brugeren (ikke som root)." >&2; exit 1; }

if [[ "${1:-}" == "--remove" ]]; then
  rm -f "$RULE" "$HELPER"
  echo "Fjernet: $RULE og $HELPER ($CONF er bevaret)"
  exit 0
fi

src="$(dirname "$(readlink -f "$0")")/machine-root.py"
[[ -f "$src" ]] || { echo "Mangler $src" >&2; exit 1; }

if [[ ! -e "$CONF" ]]; then
  install -d -o root -g root -m 0755 /etc/kiosk-warden
  python3 -I - "$CONF" <<'PY'
import json, subprocess, sys

def there(unit):
    out = subprocess.run(["systemctl", "show", unit, "--property=LoadState", "--value"], capture_output=True, text=True)
    return out.stdout.strip() == "loaded"

# (unit, name, may be stopped). A service other machines depend on can only be restarted.
known = [("docker.service", "Docker", False), ("aihub-reserve.service", "Reserve til AI CLI Hub", False),
         ("AdGuardHome.service", "AdGuard Home (DNS)", False), ("unbound.service", "Unbound (DNS)", False),
         ("tailscaled.service", "Tailscale", False), ("fleetdeck-agent.service", "FleetDeck", False),
         ("rustdesk.service", "RustDesk (fjernskærm)", True), ("glances-web.service", "Glances (målinger)", True),
         ("cups.service", "Printer (CUPS)", True)]
user = [("kiosk-chrome.service", "Browseren på skærmen", False), ("kiosk-mqtt-control.service", "Styring fra Home Assistant", False),
        ("kiosk-mqtt-stats.service", "Målinger til Home Assistant", False), ("kiosk-watchdog.service", "Vagt for skærm og browser", False),
        ("kiosk-health.service", "Sundhedstjek", False), ("zigbee-failover-web.service", "Zigbee-reserven", False)]
rows = lambda found: [{"unit": u, "name": n, "stop": s} for u, n, s in found]
data = {"services": rows(k for k in known if there(k[0])), "user_services": rows(user), "locked_containers": ["AI-CLI-Hub-Reserve"]}
with open(sys.argv[1], "x", encoding="utf-8") as fh:
    json.dump(data, fh, ensure_ascii=False, indent=2)
    fh.write("\n")
PY
  chmod 0644 "$CONF"
fi

install -o root -g root -m 0755 "$src" "$HELPER"
tmp="$(mktemp)"
printf '%s ALL=(root) NOPASSWD: %s\n' "$user" "$HELPER" >"$tmp"
if ! visudo -cf "$tmp" >/dev/null; then rm -f "$tmp"; echo "sudoers-reglen blev afvist af visudo" >&2; exit 1; fi
install -o root -g root -m 0440 "$tmp" "$RULE"
rm -f "$tmp"

echo "OK: siden Maskinen kan nu styre containere og tjenester. Listen over tjenester ligger i $CONF."
