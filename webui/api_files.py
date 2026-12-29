"""Files in the shared folders and in "filer" on each place. This module only checks the shape of what the browser sends; the
helper decides what may be reached, and touches the files as an unprivileged user.

Downloads, zips and uploads are streamed (stream.py): nothing is held in memory here.
"""
import re

import machine


ROOT_ID = re.compile(r"(share|place):[^\x00-\x1f\x7f/\\]{1,64}")
JOB = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{6}")
MAX_PATH = 2000
MAX_NAME = 255
MAX_ITEMS = 500
MAX_ZIP = 100
SLOW = 180  # a long list of renames, or a big folder moved to the trash

BAD = "Forespørgslen om filer mangler oplysninger. Genindlæs siden og prøv igen."


def _bad():
    return {"ok": False, "error": BAD}, 400


def _text(value, limit, empty=False):
    """A string the helper can take as it is: no NUL, no half characters, not too long."""
    if not isinstance(value, str) or (not value and not empty) or "\0" in value:
        return False
    try:
        return len(value.encode()) <= limit
    except UnicodeEncodeError:
        return False


def _root(value):
    return isinstance(value, str) and bool(ROOT_ID.fullmatch(value))


def _one(query, key):
    return (query.get(key) or [""])[0]


def _where(query):
    """(root, path) of a query, or None."""
    root, path = _one(query, "root"), _one(query, "path")
    return (root, path) if _root(root) and _text(path, MAX_PATH, empty=True) else None


# ---------------------------------------------------------------- reading

def get_roots(_query):
    return machine.helper(["files", "roots"]), 200


def get_list(query):
    where = _where(query)
    if not where:
        return _bad()
    return machine.helper(["files", "list"], {"root": where[0], "path": where[1], "trash": _one(query, "trash") == "1"}), 200


def get_search(query):
    where, text = _where(query), _one(query, "q")
    if not where or not _text(text, 400):
        return _bad()
    return machine.helper(["files", "search"], {"root": where[0], "path": where[1], "q": text}), 200


def get_jobs(_query):
    return machine.helper(["files", "jobs"]), 200


def get_job(query):
    jid = _one(query, "id")
    if not JOB.fullmatch(jid):
        return _bad()
    return machine.helper(["files", "job", jid]), 200


# ---------------------------------------------------------------- changes

def _paths(value):
    return isinstance(value, list) and 0 < len(value) <= MAX_ITEMS and all(_text(p, MAX_PATH) for p in value)


def _named(verb):
    """mkdir: path is the folder it is made in. rename: path is the thing that gets the new name."""
    def action(req):
        root, path, name = req.get("root"), req.get("path", ""), req.get("name")
        if not _root(root) or not _text(path, MAX_PATH, empty=verb == "mkdir") or not _text(name, MAX_NAME):
            return _bad()
        return machine.helper(["files", verb], {"root": root, "path": path, "name": name}), 200

    return action


def _transfer(verb):
    def action(req):
        root, paths = req.get("root"), req.get("paths")
        to_root, to = req.get("to_root") or root, req.get("to", "")
        if not _root(root) or not _root(to_root) or not _paths(paths) or not _text(to, MAX_PATH, empty=True):
            return _bad()
        spec = {"root": root, "paths": paths, "to_root": to_root, "to": to}
        return machine.helper(["files", verb], spec, timeout=SLOW), 200

    return action


def _on_items(verb):
    def action(req):
        root, paths = req.get("root"), req.get("paths")
        if not _root(root) or not _paths(paths):
            return _bad()
        spec = {"root": root, "paths": paths, "trash": req.get("trash") is True}
        return machine.helper(["files", verb], spec, timeout=SLOW), 200

    return action


def empty(req):
    if not _root(req.get("root")):
        return _bad()
    return machine.helper(["files", "empty"], {"root": req["root"]}), 200


def cancel(req):
    jid = req.get("id")
    if not isinstance(jid, str) or not JOB.fullmatch(jid):
        return _bad()
    return machine.helper(["files", "cancel", jid], timeout=90), 200


# ---------------------------------------------------------------- streams

def download(query):
    where = _where(query)
    if not where or not where[1]:
        return _bad()
    thumb = _one(query, "thumb") == "1"
    args = ["files", "download", *where, "trash" if _one(query, "trash") == "1" else "", "thumb" if thumb else ""]
    return ({"args": args, "inline": True} if thumb else {"args": args}), 200


def download_zip(query):
    where, names = _where(query), query.get("name") or []
    if not where or not 0 < len(names) <= MAX_ZIP or not all(_text(n, MAX_NAME) for n in names):
        return _bad()
    return {"args": ["files", "zip", *where, "trash" if _one(query, "trash") == "1" else "", *names]}, 200


def upload(query, size):
    where, name = _where(query), _one(query, "name")
    if not where or not _text(name, MAX_NAME):
        return _bad()
    mode = "replace" if _one(query, "replace") == "1" else "keep"
    return {"args": ["files", "upload", *where, name, str(int(size)), mode]}, 200


GET = {"/api/files/roots": get_roots, "/api/files/list": get_list, "/api/files/search": get_search,
       "/api/files/jobs": get_jobs, "/api/files/job": get_job}
ACTIONS = {
    ("files", "mkdir"): _named("mkdir"), ("files", "rename"): _named("rename"),
    ("files", "move"): _transfer("move"), ("files", "copy"): _transfer("copy"),
    ("files", "delete"): _on_items("delete"), ("files", "restore"): _on_items("restore"),
    ("files", "purge"): _on_items("purge"), ("files", "empty"): empty, ("files", "cancel"): cancel,
}
DOWNLOADS = {"/api/files/download": download, "/api/files/zip": download_zip}
UPLOADS = {"/api/files/upload": upload}

EN = {
    BAD: "The file request is missing information. Reload the page and try again.",
    "Mappen er ikke delt eller findes ikke længere. Genindlæs siden.": "The folder is not shared or no longer exists. Reload the page.",
    "Stien til filen er ikke gyldig.": "The path of the file is not valid.",
    "Navnet kan ikke bruges. Undgå skråstreg og meget lange navne.": "The name cannot be used. Avoid slashes and very long names.",
    "Filen eller mappen findes ikke længere. Genindlæs listen.": "The file or folder no longer exists. Reload the list.",
    "Der findes allerede noget med det navn. Vælg et andet navn, eller flyt det gamle først.": "Something with that name already exists. Pick another name, or move the old one first.",
    "Genveje kan ikke åbnes eller følges.": "Links cannot be opened or followed.",
    "Mappen er delt eller indeholder en delt mappe. Fjern delingen først.": "The folder is shared or holds a shared folder. Remove the share first.",
    "En mappe kan ikke lægges ind i sig selv.": "A folder cannot be put inside itself.",
    "Filen ligger allerede i den mappe.": "The file is already in that folder.",
    "Ingen adgang til at skrive her. Filerne tilhører en anden bruger, eller drevet kan kun læses.": "No permission to write here. The files belong to another user, or the drive is read-only.",
    "Der er ikke plads nok på drevet. Der skal blive ved med at være ledig plads til reserven og systemet.": "There is not enough space on the drive. Room must stay free for the standby and the system.",
    "Overførslen blev afbrudt, før hele filen var modtaget. Prøv igen.": "The transfer was interrupted before the whole file had arrived. Try again.",
    "Filen er større end 50 GB. Del den op, eller kopiér den over netværksdelingen.": "The file is larger than 50 GB. Split it, or copy it over the network share.",
    "Mapperne ligger for dybt inde i hinanden.": "The folders are nested too deeply.",
    "Mappen er et andet drev, der er monteret her. Den kan ikke slettes.": "The folder is another drive mounted here. It cannot be deleted.",
    "Det ligger på et andet drev end papirkurven. Vælg Slet permanent.": "It is on another drive than the trash. Choose Delete permanently.",
    "Papirkurven kan ikke bruges i denne mappe. Vælg Slet permanent.": "The trash cannot be used in this folder. Choose Delete permanently.",
    "Det er ikke en almindelig fil.": "That is not a regular file.",
    "Der kan ikke vises et lille billede af den fil.": "No thumbnail can be shown for that file.",
    "Brugeren til filer kunne ikke oprettes. Se systemets log.": "The user for files could not be created. See the system log.",
    "Filhandlingen blev afbrudt. Se systemets log, og prøv igen.": "The file operation was interrupted. See the system log and try again.",
    "Mappen filer på stedet tilhører noget andet (fx en app med navnet filer). Flyt eller omdøb den først.": "The folder filer on the place belongs to something else (such as an app called filer). Move or rename it first.",
    "Ukendt job.": "Unknown job.",
    "Alt er kopieret, men noget blev også liggende, hvor det var: det blev ændret imens, eller må ikke slettes.": "Everything was copied, but something also stayed where it was: it changed meanwhile, or may not be deleted.",
    "Særlige filer (fx forbindelser til programmer) blev sprunget over.": "Special files (such as program sockets) were skipped.",
    "Disken er fuld. Slet noget, eller vælg et andet sted.": "The disk is full. Delete something, or pick another place.",
    "Navnet kan ikke bruges på det drev.": "The name cannot be used on that drive.",
    "Filen er for stor til drevets filsystem.": "The file is too large for the drive's filesystem.",
    "Drevet gav en læse- eller skrivefejl. Tjek drevet under Diske.": "The drive gave a read or write error. Check the drive under Disks.",
    "Mappen er i brug. Prøv igen om lidt.": "The folder is in use. Try again shortly.",
    "Filhandlingen lykkedes ikke.": "The file operation did not succeed.",
    "Det ligger på to forskellige drev. Kopiér det i stedet, og slet originalen bagefter.": "It is on two different drives. Copy it instead, and delete the original afterwards.",
    "Sikkerhedskontrollen afviste forespørgslen. Genindlæs siden og prøv igen.": "The security check refused the request. Reload the page and try again.",
    "Antal, der nåede igennem før fejlen": "Items done before the error",
    "Skriv 1 til 100 tegn at søge efter.": "Type 1 to 100 characters to search for.",
    "Jobbet er allerede færdigt.": "The job has already finished.",
    "Jobbet kunne ikke stoppes. Prøv igen om lidt.": "The job could not be stopped. Try again shortly.",
    "Flytningen blev afbrudt. Intet er tabt: det, der ikke nåede over, ligger, hvor det var.": "The move was interrupted. Nothing is lost: what did not get across is where it was.",
    "Kopieringen blev afbrudt. De halve filer er ryddet væk; start den igen.": "The copy was interrupted. The half files have been cleared away; start it again.",
    "Sletningen blev afbrudt. Noget kan ligge der endnu; slet det igen.": "The deletion was interrupted. Something may still be there; delete it again.",
}
