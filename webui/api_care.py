"""Automatic care of apps: checks the shape of what the browser sends; the helper decides what is allowed.

The texts inside the answer (results, reasons) are Danish; the page translates them with page_care.EN.
"""
import re
import threading
import time

import machine


ID = re.compile(r"[a-z0-9][a-z0-9-]{1,30}")
BACKUP = re.compile(r"[0-9]{8}-[0-9]{6}\.tar\.gz")
MODES = ("off", "tell", "auto")
BAD = "Forespørgslen kunne ikke læses."
BAD_APP = "Ukendt app."


def _bad(error=BAD):
    return {"ok": False, "error": error}, 400


def _id(value):
    return isinstance(value, str) and bool(ID.fullmatch(value))


def status(_query):
    return machine.helper(["care", "status"], timeout=60), 200


_brief = {"at": 0.0, "data": None, "asking": False}


def _ask():
    try:
        reply = machine.helper(["care", "brief"], timeout=30)
        _brief["data"] = {k: reply.get(k) for k in ("enabled", "backups", "wrong", "none_yet", "oldest", "new", "unsure", "late")} if reply.get("ok") else None
    finally:
        _brief.update(at=time.monotonic(), asking=False)


def brief():
    """How the care goes, for the home screen and the sentence about the house; None when that is not known. Asked beside
    the page, and at most every other minute."""
    if not _brief["asking"] and (not _brief["at"] or time.monotonic() - _brief["at"] > 120):
        _brief["asking"] = True
        threading.Thread(target=_ask, daemon=True).start()
    return _brief["data"]


def _soon(answer):
    """After a change the short word is asked for again at once."""
    _brief["at"] = 0.0
    return answer


def backups(query):
    sid = (query.get("id") or [""])[0]
    if not _id(sid):
        return _bad(BAD_APP)
    return machine.helper(["care", "backups", sid], timeout=60), 200


def app(req):
    return _soon(_app(req))


def _app(req):
    sid, backup, update = req.get("name"), req.get("backup"), req.get("update")
    if not _id(sid):
        return _bad(BAD_APP)
    if not isinstance(backup, bool) or update not in MODES:
        return _bad()
    return machine.helper(["care", "app", sid], {"backup": backup, "update": update}, timeout=90), 200


def settings(req):
    sent = {}
    for key in ("place", "second"):
        if key in req:
            if req[key] != "" and not _id(req[key]):
                return _bad()
            sent[key] = req[key]
    for key in ("daily", "weekly", "hour"):
        if key in req:
            if type(req[key]) is not int or not 0 <= req[key] <= 100:
                return _bad()
            sent[key] = req[key]
    if "proof" in req:
        if not isinstance(req["proof"], bool):
            return _bad()
        sent["proof"] = req["proof"]
    return machine.helper(["care", "set"], sent, timeout=60), 200


def run(_req):
    return machine.helper(["care", "run"], timeout=60), 200


def check(_req):
    return machine.helper(["care", "check"], timeout=60), 200


def restore(req):
    sid, file, place = req.get("name"), req.get("file"), req.get("place")
    if not _id(sid):
        return _bad(BAD_APP)
    if not isinstance(file, str) or not BACKUP.fullmatch(file) or not _id(place):
        return _bad("Ukendt backup.")
    return machine.helper(["care", "restore", sid, file, place], timeout=60), 200


def forget(req):
    sid = req.get("name")
    if not _id(sid):
        return _bad(BAD_APP)
    return machine.helper(["care", "forget", sid], timeout=300), 200


GET = {"/api/care/status": status, "/api/care/backups": backups}
ACTIONS = {("care", "app"): app, ("care", "settings"): settings, ("care", "run"): run, ("care", "check"): check,
           ("care", "restore"): restore, ("care", "forget"): forget}

EN = {
    BAD: "The request could not be read.",
    BAD_APP: "Unknown app.",
    "Ukendt backup.": "Unknown backup.",
    "Slå først pleje til for mindst en app": "First turn care on for at least one app",
    "Indstillingerne er ikke gyldige": "The settings are not valid",
    "Den ekstra backup skal ligge på et andet drev end den første": "The extra backup must be on another drive than the first",
    "Appen findes stadig. Fjern den først.": "The app still exists. Remove it first.",
    " er det samme drev som ": " is the same drive as ",
    "Appen findes ikke": "The app does not exist",
    "Appen er en reserve og passes ikke automatisk": "The app is a standby and is not cared for automatically",
    "Appen er låst og passes ikke automatisk": "The app is locked and is not cared for automatically",
    "Sikkerhedskopien findes ikke": "The backup does not exist",
    "Natplanen kunne ikke slås til. Prøv igen, og se systemets log, hvis det bliver ved.":
        "The nightly schedule could not be turned on. Try again, and see the system log if it keeps happening.",
    "En overtagelse eller tilbagelevering er i gang": "A takeover or handback is under way",
    "Reserven bliver prøvet": "The standby is being tried",
    "Reserven har taget over": "The standby has taken over",
    "Reserven kører": "The standby is running",
    "Det vides ikke, om reserven kører": "It is not known whether the standby is running",
    "AI-reserven svarer ikke, så det vides ikke, om den kører": "The AI standby does not answer, so it is not known whether it is running",
    "AI-reserven har taget over": "The AI standby has taken over",
    "Hovedserveren svarer ikke, så reserven kan få brug for maskinen": "The main server does not answer, so the standby may need the machine",
}
