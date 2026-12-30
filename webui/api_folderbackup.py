"""Copies of folders with older versions kept. This module only checks the shape of what the browser sends; the helper decides
which folders and drives may be used, and does the copying."""
import re

import machine


NAME = re.compile(r"[a-z0-9][a-z0-9-]{1,23}")
VERSION = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{4}(-[0-9]{1,3})?")
ROOT_ID = re.compile(r"(share|place):[^\x00-\x1f\x7f/\\]{1,64}")
MAX_PATH = 2000
BAD = "Forespørgslen om kopier mangler oplysninger. Genindlæs siden og prøv igen."


def _bad():
    return {"ok": False, "error": BAD}, 400


def _path(value):
    if not isinstance(value, str) or "\0" in value:
        return False
    try:
        return len(value.encode()) <= MAX_PATH
    except UnicodeEncodeError:
        return False


def _name(req):
    name = req.get("name")
    return name if isinstance(name, str) and NAME.fullmatch(name) else None


def _number(value, high):
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= high


def _settings(req):
    """The changeable choices that were sent; None when one of them is not of the right kind."""
    out = {}
    for key, high in (("hour", 23), ("keep", 365), ("months", 120)):
        if key in req:
            if not _number(req[key], high):
                return None
            out[key] = req[key]
    for key in ("enabled", "release"):
        if key in req:
            if not isinstance(req[key], bool):
                return None
            out[key] = req[key]
    return out


def _call(verb, data, timeout=90):
    return machine.helper(["copies", verb], data, timeout=timeout), 200


def get_list(_query):
    return machine.helper(["copies", "list"], timeout=45), 200


def get_browse(query):
    one = lambda key: (query.get(key) or [""])[0]
    name, version, path = one("name"), one("version"), one("path")
    if not NAME.fullmatch(name) or not VERSION.fullmatch(version) or not _path(path):
        return _bad()
    return machine.helper(["copies", "browse"], {"name": name, "version": version, "path": path}, timeout=60), 200


def add(req):
    name, sources, dest, settings = _name(req), req.get("sources"), req.get("dest"), _settings(req)
    if name is None or settings is None or not isinstance(req.get("title"), str) or not 0 < len(req["title"].strip()) <= 40 \
            or not isinstance(dest, dict) or dest.get("type") not in ("place", "net") or not isinstance(dest.get("id"), str) \
            or not isinstance(sources, list) or not 0 < len(sources) <= 20 \
            or not all(isinstance(s, dict) and isinstance(s.get("root"), str) and ROOT_ID.fullmatch(s["root"])
                       and _path(s.get("path", "")) for s in sources):
        return _bad()
    return _call("add", {"name": name, "title": req["title"], "dest": {"type": dest["type"], "id": dest["id"]},
                         "sources": [{"root": s["root"], "path": s.get("path", "")} for s in sources], **settings}, timeout=150)


def edit(req):
    name, settings = _name(req), _settings(req)
    if name is None or not settings:
        return _bad()
    return _call("edit", {"name": name, **settings})


def remove(req):
    return _call("remove", {"name": _name(req)}) if _name(req) else _bad()


def run(req):
    return _call("run", {"name": _name(req)}) if _name(req) else _bad()


def verify(req):
    return _call("verify", {"name": _name(req)}) if _name(req) else _bad()


def restore(req):
    name, version, path = _name(req), req.get("version"), req.get("path")
    if name is None or not isinstance(version, str) or not VERSION.fullmatch(version) or not _path(path) or not path:
        return _bad()
    return _call("restore", {"name": name, "version": version, "path": path})


GET = {"/api/copies": get_list, "/api/copies/browse": get_browse}
ACTIONS = {("copies", "add"): add, ("copies", "edit"): edit, ("copies", "remove"): remove, ("copies", "run"): run,
           ("copies", "verify"): verify, ("copies", "restore"): restore}

EN = {
    BAD: "The request about copies is missing something. Reload the page and try again.",
    "Kopien findes ikke længere. Genindlæs siden.": "The copy no longer exists. Reload the page.",
    "Drevet til kopien er ikke sat i eller ikke monteret. Der er ikke skrevet noget.": "The drive for the copy is not connected or not mounted. Nothing was written.",
    "Mappen med kopierne findes ikke på drevet. Er det det rigtige drev? Der er ikke skrevet noget.": "The folder with the copies is not on the drive. Is it the right drive? Nothing was written.",
    "En af mapperne findes ikke længere, eller drevet med den er væk. Der er ikke lavet en ny udgave.": "One of the folders no longer exists, or its drive is away. No new version was made.",
    "Mapperne er tomme. Der er ikke lavet en ny udgave, og de gamle er beholdt.": "The folders are empty. No new version was made, and the old ones are kept.",
    "Kopien skal ligge på et andet drev end de mapper, der kopieres.": "The copy must be on another drive than the folders that are copied.",
    "Forbindelsen til drevet blev afbrudt. Kopien fortsætter, hvor den slap, næste gang.": "The connection to the drive was lost. The copy carries on where it stopped, next time.",
    "Reserven går forud. Kopien fortsætter, hvor den slap, når den er stoppet igen.": "The standby comes first. The copy carries on where it stopped, when the standby has stopped again.",
    "Der er ikke plads til mere på drevet. Intet gammelt er slettet for at gøre plads.": "The drive is full. Nothing old was deleted to make room.",
    "Der er ikke plads: kopien skal bruge ": "There is no room: the copy needs ",
    " GB, og der er ": " GB, and there are ", " GB ledig, hvoraf ": " GB free, of which ",
    " GB altid holdes fri. Intet gammelt er slettet. Gem færre udgaver, eller brug et større drev.":
        " GB are always kept free. Nothing old was deleted. Keep fewer versions, or use a larger drive.",
    "Drevet kunne ikke gemme det sidste. ": "The drive could not save the last part. ",
    "Kopien blev lavet, men ": "The copy was made, but ",
    " filer kunne ikke læses (se jobbets log). De gamle udgaver er beholdt.": " files could not be read (see the job's log). The old versions are kept.",
    "Der er kun ": "There is only ", " filer mod ": " files against ",
    " sidst. Intet gammelt slettes, før du har set efter og trykket på, at det er i orden.":
        " last time. Nothing old is deleted until you have looked and pressed that it is all right.",
    "Der er ingen færdig udgave at læse endnu.": "There is no finished version to read yet.",
    " filer i kopien kunne ikke læses rigtigt. Intet gammelt bliver slettet. Tjek drevet, kør en ny kopi, og læs den efter.":
        " files in the copy could not be read correctly. Nothing old is deleted. Check the drive, run a new copy, and read it back.",
    "For mange filer kunne ikke læses. Tjek drevet og forbindelsen. De gamle udgaver er beholdt.":
        "Too many files could not be read. Check the drive and the connection. The old versions are kept.",
    "Udgaven findes ikke": "There is no such version",
    "Filen eller mappen findes ikke længere. Genindlæs listen.": "The file or folder no longer exists. Reload the list.",
    "Der ligger allerede mange gendannede udgaver af den. Ryd op, og prøv igen.": "There are already many restored copies of it. Tidy up and try again.",
    "Der er allerede noget med det navn. Prøv igen.": "There is already something with that name. Try again.",
    "Gendannet som ": "Restored as ", ", men ": ", but ", " filer kunne ikke læses. Se jobbets log.": " files could not be read. See the job's log.",
    "Kopien blev afbrudt. Den fortsætter, hvor den slap, næste gang.": "The copy was interrupted. It carries on where it stopped, next time.",
    "Efterlæsningen blev afbrudt. Den prøves igen senere.": "The read-back was interrupted. It is tried again later.",
    "Gendannelsen blev afbrudt. Der er ikke skrevet noget halvt over dine filer. Start den igen.": "The restore was interrupted. Nothing half-written was put over your files. Start it again.",
    "Vælg mindst én mappe, der skal kopieres.": "Pick at least one folder to copy.",
    "To af de valgte mapper ligger inden i hinanden. Vælg kun den yderste.": "Two of the chosen folders are inside each other. Pick only the outer one.",
    "Navnet skal være 2-24 små bogstaver (a-z), tal eller bindestreg": "The name must be 2-24 small letters (a-z), digits or hyphens",
    "Vælg, hvor kopien skal ligge.": "Pick where the copy should be kept.",
    "Der er allerede en kopi med det navn": "There is already a copy with that name",
    "Der er for mange kopier": "There are too many copies",
    "Programmet sync mangler på maskinen": "The program sync is missing on this machine",
    "Kopier af mapper": "Folder copies",
}
