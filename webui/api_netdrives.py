"""Network drives: a shared folder on another machine at home. This module only checks the shape of what the browser sends; the
helper decides what is allowed. A password goes to the helper on standard input and is never stored or answered here."""
import re

import machine


NAME = re.compile(r"[a-z0-9][a-z0-9-]{1,23}")
HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,251}[A-Za-z0-9])?")
KINDS = ("smb", "nfs")
BAD = "Forespørgslen om netværksdrev mangler oplysninger. Genindlæs siden og prøv igen."


def _bad():
    return {"ok": False, "error": BAD}, 400


def _text(value, limit, empty=True):
    return isinstance(value, str) and len(value) <= limit and (empty or bool(value)) and (not value or value.isprintable())


def _login(req):
    """The typed login, only the fields the helper takes; None when one of them is not text."""
    out = {key: req.get(key) or "" for key in ("user", "password", "domain")}
    return out if all(_text(v, 127) for v in out.values()) else None


def get_list(_query):
    return machine.helper(["netdrive", "list"], timeout=45), 200


def find(_req):
    return machine.helper(["netdrive", "find"], {}, timeout=60), 200


def shares(req):
    login = _login(req)
    if login is None or req.get("kind") not in KINDS or not isinstance(req.get("server"), str) or not HOST.fullmatch(req["server"]):
        return _bad()
    return machine.helper(["netdrive", "shares"], {"kind": req["kind"], "server": req["server"], **login}, timeout=60), 200


def add(req):
    login, name = _login(req), req.get("name")
    if login is None or not isinstance(name, str) or not NAME.fullmatch(name) or req.get("kind") not in KINDS \
            or not isinstance(req.get("server"), str) or not HOST.fullmatch(req["server"]) \
            or not _text(req.get("share"), 200, empty=False) or not _text(req.get("title") or "", 40) \
            or not isinstance(req.get("write", False), bool):
        return _bad()
    spec = {"name": name, "title": req.get("title") or name, "kind": req["kind"], "server": req["server"],
            "share": req["share"], "write": req.get("write", False), **login}
    return machine.helper(["netdrive", "add"], spec, timeout=150), 200


def _named(verb, req, timeout=90, **extra):
    name = req.get("name")
    if not isinstance(name, str) or not NAME.fullmatch(name):
        return _bad()
    return machine.helper(["netdrive", verb], {"name": name, **extra}, timeout=timeout), 200


def remove(req):
    return _named("remove", req)


def write(req):
    if not isinstance(req.get("write"), bool):
        return _bad()
    return _named("write", req, write=req["write"])


def test(req):
    return _named("test", req, timeout=60)


def install(_req):
    return machine.helper(["netdrive", "install"]), 200


GET = {"/api/netdrives": get_list}
ACTIONS = {("netdrive", "find"): find, ("netdrive", "shares"): shares, ("netdrive", "add"): add, ("netdrive", "remove"): remove,
           ("netdrive", "write"): write, ("netdrive", "test"): test, ("netdrive", "install"): install}

EN = {
    BAD: "The request about network drives is missing something. Reload the page and try again.",
    "Serveren svarer ikke. Tjek, at maskinen er tændt og på netværket.": "The server does not answer. Check that the machine is on and on the network.",
    "Reserven kører eller er ved at tage over (eller det kan ikke ses). Lige nu kan der kun kigges. Prøv igen bagefter.":
        "The standby is running or taking over (or that cannot be told). Right now you can only look. Try again afterwards.",
    "Netværksdrevet findes ikke længere. Genindlæs siden.": "The network drive no longer exists. Reload the page.",
    "Netværksdrevet er ikke sat til. Fjern det, og forbind det igen.": "The network drive is not set up. Remove it and connect it again.",
    "Netværksdrevet er sat til kun at læse": "The network drive is set to read only",
    "Navnet kunne ikke findes på netværket. Skriv maskinens IP-adresse i stedet.": "The name could not be found on the network. Type the machine's IP address instead.",
    "Adressen er ikke en anden maskine i huset. Kun adresser på hjemmenetværket kan bruges.": "The address is not another machine at home. Only addresses on the home network can be used.",
    "Det er denne maskines egen adresse. Vælg en anden maskine.": "That is this machine's own address. Pick another machine.",
    "Navnet skal være 2-24 små bogstaver (a-z), tal eller bindestreg": "The name must be 2-24 small letters (a-z), digits or hyphens",
    "Navnet er ikke gyldigt": "The name is not valid",
    "Vælg Windows-deling (SMB) eller NFS.": "Pick Windows sharing (SMB) or NFS.",
    "Serverens navn eller adresse er ikke gyldig.": "The server's name or address is not valid.",
    "Navnet på den delte mappe kan ikke bruges.": "The name of the shared folder cannot be used.",
    "Stien på serveren skal begynde med / og må ikke have mellemrum.": "The path on the server must begin with / and must not have spaces.",
    "Brugernavnet har tegn, der ikke kan bruges.": "The user name has characters that cannot be used.",
    "Domænet har tegn, der ikke kan bruges.": "The domain has characters that cannot be used.",
    "Adgangskoden kan ikke bruges. Den må ikke begynde eller slutte med mellemrum og højst fylde 127 tegn.":
        "The password cannot be used. It must not begin or end with a space and be at most 127 characters.",
    "Det nødvendige program mangler. Tryk Installér under Netværksdrev først.": "A program that is needed is missing. Press Install under Network drives first.",
    "Der er allerede et netværksdrev med det navn": "There is already a network drive with that name",
    "Der er for mange netværksdrev": "There are too many network drives",
    "Navnet bruges allerede af noget andet på maskinen. Vælg et andet navn.": "The name is already used by something else on the machine. Pick another name.",
    "Indstillingerne kunne ikke gemmes (er systemdisken fuld?)": "The settings could not be saved (is the system disk full?)",
    "Der arbejdes allerede med netværksdrevene. Vent et øjeblik, og prøv igen.": "The network drives are already being worked on. Wait a moment and try again.",
    "systemd kunne ikke udføre det": "systemd could not do it",
    "kunne ikke oprettes (er systemdisken fuld?)": "could not be created (is the system disk full?)",
    "er ikke en mappe": "is not a folder", "Der ligger allerede filer i": "There are already files in",
    "Flyt dem, eller vælg et andet navn.": "Move them, or pick another name.",
    "Serveren afviste adgangen. Tjek brugernavn og adgangskode (for NFS: at serveren tillader denne maskine).":
        "The server refused access. Check the user name and password (for NFS: that the server allows this machine).",
    "Den delte mappe findes ikke på serveren. Tjek navnet.": "The shared folder does not exist on the server. Check the name.",
    "Serveren taler ikke en version, der kan bruges (SMB 2 eller nyere, NFS 4).": "The server does not speak a version that can be used (SMB 2 or newer, NFS 4).",
    "Mappen kunne ikke forbindes. Se systemets log.": "The folder could not be connected. See the system log.",
    "Drevet bruges af en kopi af mapper og kan ikke fjernes. Fjern først kopien: ": "The drive is used by a folder copy and cannot be removed. Remove the copy first: ",
    "Der gemmes kopier på drevet. Fjern først kopien, før drevet sættes til kun at læse.": "Copies are kept on the drive. Remove the copy first, before setting the drive to read only.",
    "Drevet er i brug lige nu. Luk det, der bruger det, og prøv igen.": "The drive is in use right now. Close whatever is using it, and try again.",
    "Netværksdrev": "Network drives",
}
