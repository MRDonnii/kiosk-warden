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


AREAS = (
    "api_apps", "api_disks", "api_shares", "api_files", "api_vms",
    "api_notify", "api_events", "api_care", "api_servers", "api_home",
    "api_netdrives", "api_folderbackup", "api_hass",
)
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

# What the helper's own part refuses with, about single apps, containers and the standby. Pieces around names and numbers.
EN.update({
    " skal være et helt tal mellem ": " must be a whole number between ",
    "Navnet er låst, fordi en anden tjeneste bruger det": "The name is locked because another service uses it",
    "Billedet (image) er ikke gyldigt. Skriv fx navn:version": "The image is not valid. Write for example name:version",
    "Det billede er låst og kan ikke bruges af en app": "That image is locked and cannot be used by an app",
    "En app fra kataloget kan kun skifte version, ikke billede": "An app from the catalog can only change version, not image",
    "Navn og katalog kan ikke ændres. Fjern appen og installér den igen.": "Name and catalog cannot be changed. Remove the app and install it again.",
    "Ukendt netværk": "Unknown network",
    "Kun apps fra kataloget må dele netværk med maskinen": "Only apps from the catalog may share the machine's network",
    "For mange porte": "Too many ports", "For mange mapper": "Too many folders", "For mange enheder": "Too many devices",
    "For mange indstillinger (env)": "Too many settings (env)",
    "Porte bruges ikke, når appen deler netværk med maskinen": "Ports are not used when the app shares the machine's network",
    "En port er ikke gyldig": "A port is not valid", "En port skal være tcp eller udp": "A port must be tcp or udp",
    " står der to gange": " is there twice", "En mappe er ikke gyldig": "A folder is not valid",
    "Et mappenavn må kun have små bogstaver, tal, - og _ og skal være unikt":
        "A folder name may only have lower case letters, digits, - and _, and must be unique",
    "Stien inde i appen er ikke tilladt: ": "The path inside the app is not allowed: ",
    "To mapper må ikke ligge inden i hinanden": "Two folders must not be inside each other",
    "Navnet på en indstilling er ikke gyldigt: ": "The name of a setting is not valid: ",
    "Værdien af ": "The value of ", " er ikke gyldig (ingen linjeskift)": " is not valid (no line breaks)",
    " skal udfyldes": " must be filled in", "Enheden er ikke tilladt: ": "The device is not allowed: ",
    " peger ikke på en seriel USB-enhed": " does not point to a serial USB device",
    "Brugeren skal skrives som tal, fx 1000:1000": "The user must be written as numbers, for example 1000:1000",
    "Værtsmappen er ikke gyldig": "The host folder is not valid",
    "Kun selve den tilladte værtsmappe kan bruges, ikke en mappe inden i den": "Only the allowed host folder itself can be used, not a folder inside it",
    "Værtsmappen er ikke på listen over tilladte mapper": "The host folder is not on the list of allowed folders",
    "Værtsmappen overlapper en anden tilladt mappe i machine.json": "The host folder overlaps another allowed folder in machine.json",
    "Værtsmappen findes ikke eller går gennem en genvej": "The host folder does not exist or goes through a link",
    "Værtsmappen må ikke ligge i appdata": "The host folder must not be inside the app data",
    "Værtsmappen ligger i en mappe, som andre end root kan ændre": "The host folder is inside a folder that others than root can change",
    "Appen må ikke skrive i ": "The app may not write in ",
    ", fordi drevet ikke er monteret med nosuid og nodev. Ret monteringen, eller gør mappen skrivebeskyttet for appen.":
        ", because the drive is not mounted with nosuid and nodev. Correct the mount, or make the folder read-only for the app.",
    " er allerede i brug på maskinen": " is already in use on the machine",
    " er en genvej eller en fil. Det er ikke tilladt.": " is a link or a file. That is not allowed.",
    " tilhører ikke appen. Den bliver ikke rørt.": " does not belong to the app. It is left alone.",
    "Programmet kunne ikke hentes: ": "The program could not be downloaded: ",
    "Der blev for lidt plads efter hentningen. Der skal være mindst ": "There was too little room after the download. There must be at least ",
    " GB ledig.": " GB free.",
    "Appen er en reserve og er stoppet. Start den selv, hvis den skal køre.": "The app is a standby and is stopped. Start it yourself if it should run.",
    "Jobbet er allerede kørt": "The job has already run",
    "Der er allerede en container med det navn": "There is already a container with that name",
    "Appen er installeret, men den stoppede igen lige efter start. Se appens log.": "The app is installed, but it stopped again right after the start. See the app's log.",
    "Den nye version stoppede igen": "The new version stopped again",
    "Alle appens data ligger i mapper på maskinen, som ikke kommer med i en backup: ": "All of the app's data is in folders on the machine that are not part of a backup: ",
    "Der er ikke plads til en backup (": "There is no room for a backup (",
    " GB). Der skal være mindst ": " GB). There must be at least ", " GB ledig bagefter.": " GB free afterwards.",
    "Backuppen findes ikke": "The backup does not exist", "Backuppen indeholder ingen data til appen": "The backup holds no data for the app",
    "Der er ikke plads til at gendanne backuppen": "There is no room to restore the backup",
    "Appen findes ikke. Installér den først, og hent så dataene tilbage.": "The app does not exist. Install it first, then bring the data back.",
    "Containeren findes ikke": "The container does not exist", "Containeren er midt i en opdatering": "The container is in the middle of an update",
    "Appens starttype ændres under Redigér": "How the app starts is changed under Edit",
    "Docker må ikke genstartes eller stoppes nu, fordi den låste container ": "Docker must not be restarted or stopped now, because the locked container ",
    "Docker må ikke genstartes eller stoppes nu, fordi reserven ": "Docker must not be restarted or stopped now, because the standby ",
    " kører og ville stoppe": " is running and would stop",
    " er ved at blive prøvet. Vent, til prøven er færdig.": " is being tried right now. Wait until the trial is over.",
    " svarer stadig på hovedserveren. Der må aldrig køre to.": " still answers on the main server. There must never be two running.",
    " er ved at lukke ned. Vent lidt, og prøv igen.": " is shutting down. Wait a moment and try again.",
    " startede, men stoppede igen. Se loggen.": " started, but stopped again. See the log.",
    " startede, men svarer ikke efter ": " started, but does not answer after ", " sekunder.": " seconds.",
    " kunne ikke stoppes. Hovedserveren må ikke starte sin egen endnu. (": " could not be stopped. The main server must not start its own yet. (",
    " kan ikke prøves herfra.": " cannot be tried from here.",
    " kører. Den kan først prøves, når den er stoppet.": " is running. It can only be tried when it is stopped.",
    "Beskrivelsen er for stor": "The description is too large",
    "--boot kan kun bruges, når maskinen starter": "--boot can only be used while the machine starts",
    "--uanset kan kun bruges af root direkte, ikke gennem sudo": "--uanset can only be used by root directly, not through sudo",
})


# Home Assistant: what the helper's "hass" part refuses with.
EN.update({
    "Det er en reserve, og den kan ikke styres herfra.": "It is a standby and cannot be controlled from here.",
    "Den er låst og kan ikke styres herfra.": "It is locked and cannot be controlled from here.",
    "Reserven kører eller er på vej. Intet kan styres imens.": "The standby is running or on its way. Nothing can be controlled meanwhile.",
    "Ukendt app eller maskine.": "Unknown app or machine.",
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


def peer(client, key):
    """Another Kiosk Warden reading this one (api_servers)."""
    module = sys.modules.get("api_servers")
    if module is None or "api_servers" in BROKEN:
        return {"ok": False, "error": UNKNOWN}, 404
    return call(module.peer, client, key)


def attention():
    """What the page Servere and the automatic care have to say on the home screen: {"servers", "care"}, None when not known."""
    out = {}
    for name, key, ask in (("api_servers", "servers", "get_brief"), ("api_care", "care", "brief")):
        try:
            out[key] = getattr(sys.modules[name], ask)() if name not in BROKEN else None
        except Exception:  # noqa: BLE001 - the overview is shown whatever this does
            traceback.print_exc()
            out[key] = None
    return out


def start_servers(directory):
    """The watcher of the page "Servere"; it does nothing until the user has turned it on."""
    try:
        import servers
        servers.DIR = directory
        servers.store().start()
    except Exception as exc:  # noqa: BLE001 - the web UI starts whatever this does
        _broken("servers", exc)
