"""The settings for "the server in Home Assistant" and what the publisher says about itself."""
import os
import subprocess
import time

import hass_model as model
import hass_trusted as trusted
import machine


BAD = "Forespørgslen kunne ikke læses."
NOT_STARTED = "Valget er gemt, men tjenesten kunne ikke startes. Kør opdateringen af Kiosk Warden igen, og prøv så en gang til."
STALE = 180


def folder():
    return os.path.expanduser("~/kiosk")


def chosen():
    return model.settings(model.read_json(os.path.join(folder(), model.SETTINGS_FILE)))


def status():
    """What the publisher last wrote; "alive" only when that was just now."""
    found = model.read_json(os.path.join(folder(), model.STATUS_FILE))
    at = found.get("at")
    found["alive"] = isinstance(at, int) and -60 <= time.time() - at <= STALE
    return found


def systemctl(*args):
    try:
        done = subprocess.run([*machine.SYSTEMCTL_USER, *args, model.UNIT], capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def apply(wanted):
    """On: start it now and after a restart. Off: it runs once more, takes its entities away and ends."""
    try:  # the unit file may be new since systemd last looked
        subprocess.run([*machine.SYSTEMCTL_USER, "daemon-reload"], capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        pass
    return all((systemctl("enable" if wanted["enabled"] else "disable"), systemctl("restart")))


def get_status(_query):
    return {"ok": True, "settings": chosen(), "status": status()}, 200


def save(req):
    given = req.get("settings")
    if not isinstance(given, dict) or set(given) - set(model.DEFAULTS) or not all(isinstance(v, bool) for v in given.values()):
        return {"ok": False, "error": BAD}, 400
    before = chosen()
    wanted = model.settings({**before, **given})
    os.makedirs(folder(), exist_ok=True)
    model.write_json(os.path.join(folder(), model.SETTINGS_FILE), wanted)
    if (wanted["enabled"] or before["enabled"]) and not apply(wanted):
        return {"ok": False, "error": NOT_STARTED}, 200
    return {"ok": True}, 200


def get_trusted(_query):
    return trusted.read_trusted(), 200


def get_trusted_devices(_query):
    return {"ok": True, "devices": trusted.discover_devices()}, 200


def save_trusted(req):
    entries = req.get("entries")
    allow_bypass = req.get("allow_bypass_login", True)
    reply = trusted.save_trusted(entries, allow_bypass)
    return reply, (200 if reply.get("ok") else 400)


GET = {
    "/api/hass/status": get_status,
    "/api/hass/trusted": get_trusted,
    "/api/hass/trusted/devices": get_trusted_devices,
}
ACTIONS = {
    ("hass", "save"): save,
    ("hass", "trusted_save"): save_trusted,
}

EN = {
    BAD: "The request could not be read.",
    NOT_STARTED: "The choice is saved, but the service could not be started. Run the Kiosk Warden update again, then try once more.",
}
