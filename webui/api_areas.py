"""Collects the area modules (webui/api_<area>.py) for machine.api_get/api_action and server.py.

A module may have, all optional:
  GET       {"/api/<area>/...": func(query) -> (payload, status)}      query is parse_qs: {"id": ["x"]}
  ACTIONS   {(do, verb): func(req) -> (payload, status)}               req is the JSON of POST /api/server/action
  DOWNLOADS {"/api/<area>/...": func(query) -> (plan, status)}         see stream.py
  UPLOADS   {"/api/<area>/...": func(query, size) -> (plan, status)}
  SOCKETS   {"/api/<area>/...": func(query) -> (plan, status)}
  EN        {Danish text: English text}
A module that is not there yet is left out. A broken one is left out too (and listed in BROKEN): the screen and the
standby pages must keep working.
"""
import importlib
import sys
import traceback


AREAS = ("api_apps", "api_disks", "api_shares", "api_files", "api_vms")
TABLES = ("GET", "DOWNLOADS", "UPLOADS", "SOCKETS", "ACTIONS", "EN")
GET, ACTIONS, DOWNLOADS, UPLOADS, SOCKETS, EN, BROKEN = {}, {}, {}, {}, {}, {}, {}
FAILED = "Der skete en uventet fejl. Prøv igen, og se systemets log, hvis det bliver ved."
UNKNOWN = "Ukendt adresse."
# The collector's own texts and the helper's about places; the modules' texts are added to these.
EN.update({
    FAILED: "Something unexpected went wrong. Try again, and see the system log if it keeps happening.",
    UNKNOWN: "Unknown address.",
    "Stedet kan ikke bruges": "The place cannot be used",
    "Vælg et sted på listen.": "Pick a place from the list.",
    "Stien er ikke gyldig": "The path is not valid",
    "Stien rummer reservens data og kan ikke bruges": "The path holds the standby's data and cannot be used",
    "Stien ligger i systemets egne mapper": "The path is inside the system's own folders",
    "Stien overlapper et andet sted": "The path overlaps another place",
    "Drevet er ikke sat i eller ikke monteret. Sæt det i, og prøv igen.": "The drive is not connected or not mounted. Connect it and try again.",
    "Mappen findes ikke eller går gennem en genvej": "The folder does not exist or goes through a link",
    "Mappen eller en mappe over den kan ændres af andre end root": "The folder or one above it can be changed by others than root",
    "Mappen kan ikke læses": "The folder cannot be read",
    "Stedets id er ikke gyldigt eller bruges allerede": "The place's id is not valid or already used",
    "Stedets navn mangler eller er for langt": "The place's name is missing or too long",
    "Der er for mange steder i machine.json": "There are too many places in machine.json",
    "min_free_gb skal være et tal": "min_free_gb must be a number",
    "places i machine.json skal være en liste": "places in machine.json must be a list",
    "Navnet er ikke gyldigt": "The name is not valid",
    "Den lykkedes ikke": "It did not succeed",
    "Prøv handlingen igen.": "Try the action again.",
    "Systemdisken": "System disk",
    "Jobbet blev afbrudt (fx af en genstart).": "The job was interrupted (for example by a restart).",
    "Det, der var gjort, er rullet tilbage.": "What it had done has been undone.",
    "Start det igen.": "Start it again.",
    "Jobbet blev afbrudt til sidst, men ændringen er gennemført. Se, om appen kører.":
        "The job was interrupted at the very end, but the change was made. Check that the app is running.",
    "Navnet ": "The name ",
    " bruges lige nu af et andet program på maskinen. Stop det, eller giv appen en anden port.":
        " is in use by another program on the machine right now. Stop it, or give the app another port.",
    "En ny version kunne ikke hentes, så den, der allerede var her, bruges stadig.":
        "A newer version could not be fetched, so the one already here is still used.",
    "Der er kun ": "There is only ",
    " GB ledig plads. Der skal være mindst ": " GB of free space. There must be at least ",
    "Ikke alt blev gendannet. Det mangler: ": "Not everything was restored. Missing: ",
    " filer eller genveje. Se jobbets log.": " files or links. See the job's log.",
})


def _good_path(path):
    return isinstance(path, str) and path.startswith("/api/") and not (path + "/").startswith("/api/server/")


def _merge(name, module):
    """All of a module's tables or none of them. A path or action two modules want stays with the first."""
    tables = {}
    for table in TABLES:
        rows = dict(getattr(module, table, {}))
        for key, value in rows.items():
            if table == "EN":
                fine = isinstance(key, str) and isinstance(value, str)
            elif table == "ACTIONS":
                fine = isinstance(key, tuple) and len(key) == 2 and callable(value) and ACTIONS.get(key, value) is value
            else:  # loading the same module again is fine; two different things on one address are not
                taken = [other[key] is not value or other is not globals()[table]
                         for other in (GET, DOWNLOADS, UPLOADS, SOCKETS) if key in other]
                fine = _good_path(key) and callable(value) and not any(taken)
            if not fine:
                raise ValueError(f"{name}.{table}: {key!r} cannot be used")
        tables[table] = rows
    for table, rows in tables.items():
        globals()[table].update(rows)


def load(names=AREAS):
    for name in names:
        try:
            _merge(name, importlib.import_module(name))
            BROKEN.pop(name, None)
        except ModuleNotFoundError as exc:
            if exc.name != name:  # the module is there, but something it needs is not
                _broken(name, exc)
        except Exception as exc:  # noqa: BLE001 - whatever is wrong with it must stay there
            _broken(name, exc)


def _broken(name, exc):
    BROKEN[name] = f"{type(exc).__name__}: {exc}"
    print(f"kiosk-warden: {name} is left out: {BROKEN[name]}", file=sys.stderr)


def call(func, *args):
    """(payload, status) from an area function; a mistake in it ends this one request only."""
    try:
        payload, status = func(*args)
        if not isinstance(payload, dict) or not isinstance(status, int):
            raise TypeError("an area function must return (dict, status)")
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        return {"ok": False, "error": FAILED}, 500
    return payload, status


def get(path, query):
    func = GET.get(path)
    return call(func, query) if func else ({"ok": False, "error": UNKNOWN}, 404)


def action(do, verb, req):
    """None when no area has this action."""
    func = ACTIONS.get((do, verb))
    return call(func, req) if func else None


load()
