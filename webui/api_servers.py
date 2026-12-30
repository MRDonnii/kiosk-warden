"""The page "Servere": the shape of what the browser sends is checked in servers.py. Nothing here controls another machine."""
import servers


def _bad(error):
    return {"ok": False, "error": error}, 400


def _guarded(function):
    def call(req):
        try:
            return {"ok": True, **(function(req) or {})}, 200
        except servers.Bad as error:
            return _bad(str(error))
    return call


def get_list(_query):
    store = servers.store()
    store.start()
    view = store.view()
    local = store.own_readings()
    return {"ok": True, **view, "local": local}, 200


def get_summary(_query):
    return {"ok": True, **servers.store().summary()}, 200


def get_brief():
    store = servers.store()
    count, own = store.summary(), store.status()["machines"]
    return {"watching": count["watching"], "total": count["total"], "up": count["up"], "unknown": count["unknown"],
            "down": count["names_down"], "trouble": count["trouble"],
            # the user's own machines; the main server and the witness are told about by the standby
            "own_down": [m["name"] for m in own if m["state"] == "down"], "own_unknown": [m["name"] for m in own if m["state"] == "unknown"]}


def peer(client, key):
    """GET /api/servers/peer, asked by another Kiosk Warden without a login: (answer, status)."""
    client = str(client).split("%")[0]
    if servers.private(client) or client in ("127.0.0.1", "::1"):
        values = servers.store().peer(key)
        if values is not None:
            return {"ok": True, "v": 1, **values}, 200
    return {"ok": False, "error": "Ukendt adresse."}, 404


def add(req):
    store = servers.store()
    mid = store.add(req)
    store.check_now(wait=8)
    return {"id": mid}


def edit(req):
    store = servers.store()
    mid = store.edit(req)
    store.check_now(wait=8)
    return {"id": mid}


def remove(req):
    servers.store().remove(req.get("id"))


def watch(req):
    if not isinstance(req.get("on"), bool):
        raise servers.Bad("Forespørgslen kunne ikke læses.")
    servers.store().watch(req["on"])


def share(req):
    if not isinstance(req.get("on"), bool):
        raise servers.Bad("Forespørgslen kunne ikke læses.")
    key = servers.store().share(req["on"])
    return {"key": {"value": key}}  # nested, so it is never translated


def check(_req):
    servers.store().check_now()


GET = {"/api/servers/list": get_list, "/api/servers/summary": get_summary}
ACTIONS = {("servers", verb): _guarded(function)
           for verb, function in (("add", add), ("edit", edit), ("remove", remove), ("watch", watch), ("share", share), ("check", check))}

EN = {
    servers.BAD_NAME: "Enter a name of at most 40 characters.",
    servers.BAD_HOST: "The address is not valid. Enter for example 192.168.1.20 or nas.local.",
    servers.NOT_HOME: "Only addresses on the home network can be used, for example 192.168.x.x or 10.x.x.x.",
    servers.BAD_PORT: "The port must be a number from 1 to 65535.",
    servers.BAD_PATH: "The path must begin with / and cannot contain spaces.",
    servers.BAD_PAGE: "The link to the machine's own page must begin with http:// or https://.",
    servers.BAD_CHECKS: "Choose at least one thing to keep an eye on, and at most 8.",
    servers.BAD_KEY: "Paste the key from the other Kiosk Warden.",
    servers.TOO_MANY: "The list can hold at most 20 machines.",
    servers.UNKNOWN_MACHINE: "The machine is not on the list.",
    servers.BROKEN_FILE: "The list of machines cannot be read, so nothing is saved. Move the file servers.json away and start over.",
    servers.NO_WRITE: "The list could not be saved. Check whether the disk is full.",
    "Forespørgslen kunne ikke læses.": "The request could not be read.",
}
