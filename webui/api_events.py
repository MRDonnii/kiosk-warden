"""The page "Hændelser" (a tab on Overblik): the list, the help report and the switch for watching."""
import events
import machine

BAD = "Forespørgslen kunne ikke læses."
FAILED = "Indstillingen kunne ikke gemmes (er disken fuld?)"


def _language(value):
    return 1 if value == "en" else 0


def _translations():
    import api_areas  # here, because api_areas imports this module
    events.TRANSLATE = api_areas.EN


def get_list(_query):
    _translations()
    return events.listing(), 200


def get_latest(_query):
    _translations()
    return events.latest(), 200


def report(req):
    _translations()
    return {"ok": True, "report": {"text": events.report(_language(req.get("name")))}}, 200


def watch(req):
    if req.get("name") not in ("on", "off"):
        return {"ok": False, "error": BAD}, 400
    try:
        events.set_watch(req["name"] == "on")
    except OSError:
        return {"ok": False, "error": FAILED}, 200
    return {"ok": True, "watch": req["name"] == "on"}, 200


GET = {"/api/events/list": get_list, "/api/events/latest": get_latest}
ACTIONS = {("events", "report"): report, ("events", "watch"): watch}

EN = {
    BAD: "The request could not be read.",
    FAILED: "The setting could not be saved (is the disk full?)",
    "Systemets log kan ikke læses": "The system log cannot be read",
}
