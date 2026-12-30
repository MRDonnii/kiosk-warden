"""Apps: the combined list, apps made of containers, the store, the optional packages and the memory budget.

The web part checks the shape of what the browser sends; the root helper decides what is allowed. Store icons are read
straight from the store's folder, which root owns and everybody may read; the page shows them as <img src=data:...> only.
"""
import base64
import json
import os
import re

import machine


STORE_DIR = "/var/lib/kiosk-warden-store"
ID = re.compile(r"[a-z0-9][a-z0-9-]{1,30}")
BACKUP = re.compile(r"[0-9]{8}-[0-9]{6}\.tar\.gz")
REMOVED = re.compile(r"[a-z0-9][a-z0-9-]{1,30}-([0-9]{8}-[0-9]{6}|backup)")
SERVICE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,60}")
ICON_FILE = re.compile(r"[a-z0-9][a-z0-9-]{1,30}\.(png|svg|webp)")
ICON_TYPES = {"png": "image/png", "svg": "image/svg+xml", "webp": "image/webp"}
ICON_BYTES = 300_000
MAX_ICONS = 60
FEATURES = ("compose", "shares", "vms")
SLOW = 180  # starting or stopping an app of several containers takes a while
COMPOSE_BYTES = 400_000  # as the helper's own limit for a compose file
TOO_LARGE = "Compose-filen er for stor. Den må højst fylde 400 KB."

BAD_ID = "Ukendt app."
BAD_ACTION = "Ukendt handling."
NO_SPEC = "Appens oplysninger mangler."


def _fail(error):
    return {"ok": False, "error": error}


def _arg(query, name):
    return (query.get(name) or [""])[0]


def _helper(args, data=None, timeout=60):
    return machine.helper(args, data, timeout=timeout), 200


def _by_id(args, timeout=60):
    """A GET that takes ?id=..."""
    def get(query):
        sid = _arg(query, "id")
        if not ID.fullmatch(sid):
            return _fail(BAD_ID), 400
        return _helper([*args, sid], timeout=timeout)
    return get


def apps(_query):
    reply, code = _helper(["stack", "apps"], timeout=45)
    if isinstance(reply, dict) and isinstance(reply.get("apps"), list):
        for row in reply["apps"]:
            if not isinstance(row, dict):
                continue
            if not row.get("icon"):
                icon_uri = machine.builtin_icon(row.get("id"), row.get("name"))
                if icon_uri:
                    row["icon"] = icon_uri
            if str(row.get("id") or "").lower() == "adguardhome" and not row.get("web"):
                row["web"] = {"port": 80, "path": "/", "scheme": "http"}
    return reply, code


def app_log(query):
    sid, service = _arg(query, "id"), _arg(query, "service")
    if not ID.fullmatch(sid) or service and not SERVICE.fullmatch(service):
        return _fail("Loggen findes ikke."), 400
    return _helper(["stack", "log", sid, *([service] if service else [])], timeout=90)


def removed(_query):
    return _helper(["stack", "removed"])


def store(_query):
    return _helper(["store", "list"])


def features(_query):
    return _helper(["feature", "list"])


def budget(_query):
    return _helper(["budget"])


def _read(path, limit):
    """A regular file of at most limit bytes, or None. The last part of the path is never followed if it is a link."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as fh:
        try:
            body = fh.read(limit + 1)
        except OSError:
            return None
    return body if len(body) <= limit else None


def icons(query):
    """{id: data: URI} for the store apps asked for; an app without an icon is left out."""
    wanted = _arg(query, "ids").split(",")
    if len(wanted) > MAX_ICONS or not all(ID.fullmatch(sid) for sid in wanted):
        return _fail(BAD_ID), 400
    folder = os.path.join(STORE_DIR, "current")
    try:
        rows = json.loads(_read(os.path.join(folder, "index.json"), 2_000_000) or b"{}")["apps"]
        files = {row["id"]: row["icon"] for row in rows if isinstance(row.get("icon"), str)}
    except (ValueError, KeyError, TypeError, AttributeError):
        files = {}
    found = {}
    for sid in wanted:
        name = files.get(sid, "")
        match = ICON_FILE.fullmatch(name)
        body = _read(os.path.join(folder, "icons", name), ICON_BYTES) if match else None
        if body:
            found[sid] = f"data:{ICON_TYPES[match[1]]};base64,{base64.b64encode(body).decode()}"
    return {"ok": True, "icons": found}, 200


GET = {
    "/api/apps": apps,
    "/api/apps/stack": _by_id(["stack", "get"]),
    "/api/apps/log": app_log,
    "/api/apps/backups": _by_id(["stack", "backups"]),
    "/api/apps/removed": removed,
    "/api/apps/store": store,
    "/api/apps/store/app": _by_id(["store", "get"], timeout=150),
    "/api/apps/store/icons": icons,
    "/api/apps/features": features,
    "/api/apps/budget": budget,
}


def _named(verb, timeout=SLOW):
    """An action on one installed app: {"do": "stack", "verb": ..., "name": id}."""
    def act(req):
        sid = str(req.get("name") or "")
        if not ID.fullmatch(sid):
            return _fail(BAD_ID), 400
        return _helper(["stack", verb, sid], timeout=timeout)
    return act


def _spec(req):
    spec = req.get("spec")
    return spec if isinstance(spec, dict) else None


def _refused(spec):
    """The answer for a spec that is not sent on: missing, or with a compose file too large to be one."""
    if spec is None:
        return _fail(NO_SPEC), 400
    compose = spec.get("compose")
    if isinstance(compose, str) and len(compose.encode("utf-8", "replace")) > COMPOSE_BYTES:
        return _fail(TOO_LARGE), 413
    return None


def check(req):
    spec = _spec(req)
    return _refused(spec) or _helper(["stack", "check"], spec, timeout=150)


def install(req):
    spec = _spec(req)
    return _refused(spec) or _helper(["stack", "install"], spec, timeout=150)


def edit(req):
    sid, spec = str(req.get("name") or ""), _spec(req)
    if not ID.fullmatch(sid):
        return _fail(BAD_ID), 400
    return _refused(spec) or _helper(["stack", "edit", sid], spec, timeout=150)


def update(req):
    sid = str(req.get("name") or "")
    if not ID.fullmatch(sid):
        return _fail(BAD_ID), 400
    return _helper(["stack", "update", sid, *(["--accept"] if req.get("accept") is True else [])])


def restore(req):
    sid, file = str(req.get("name") or ""), str(req.get("file") or "")
    if not ID.fullmatch(sid):
        return _fail(BAD_ID), 400
    if not BACKUP.fullmatch(file):
        return _fail("Ukendt backup."), 400
    return _helper(["stack", "restore", sid, file])


def purge(req):
    place, name = str(req.get("place") or ""), str(req.get("name") or "")
    if not ID.fullmatch(place) or not REMOVED.fullmatch(name):
        return _fail(BAD_ACTION), 400
    return _helper(["stack", "purge", place, name], timeout=SLOW)


def recover_data(req):
    sid, file = str(req.get("name") or ""), str(req.get("file") or "")
    if not ID.fullmatch(sid) or not REMOVED.fullmatch(file) or file.endswith("-backup"):
        return _fail(BAD_ACTION), 400
    return _helper(["stack", "recover", sid, file], timeout=SLOW)


def refresh(_req):
    return _helper(["store", "refresh"])


def feature(req):
    name = str(req.get("name") or "")
    if name not in FEATURES:
        return _fail(BAD_ACTION), 400
    return _helper(["feature", "install", name])


ACTIONS = {
    ("stack", "check"): check,
    ("stack", "install"): install,
    ("stack", "edit"): edit,
    ("stack", "start"): _named("start"),
    ("stack", "stop"): _named("stop"),
    ("stack", "restart"): _named("restart"),
    ("stack", "remove"): _named("remove", timeout=900),
    ("stack", "backup"): _named("backup"),
    ("stack", "update"): update,
    ("stack", "restore"): restore,
    ("stack", "purge"): purge,
    ("stack", "recover-data"): recover_data,
    ("store", "refresh"): refresh,
    ("feature", "install"): feature,
}


# The server translates a message by replacing the Danish pieces it finds, so a message with a name or a number in it is
# listed in pieces here. The lists of "asks" carry their own English text in "en".
EN = {
    BAD_ID: "Unknown app.",
    BAD_ACTION: "Unknown action.",
    NO_SPEC: "The app's details are missing.",
    TOO_LARGE: "The compose file is too large. It may be 400 KB at most.",
    "Loggen findes ikke.": "The log does not exist.",
    "Ukendt backup.": "Unknown backup.",
    "Ukendt handling": "Unknown action",
    # optional packages
    "Der er ikke plads nok på systemdisken: ": "There is not enough room on the system disk: ",
    " GB ledig, og der skal bruges ": " GB free, and this needs ",
    "Pakkerne kan ikke installeres: ": "The packages cannot be installed: ",
    "apt-get fejlede": "apt-get failed",
    "Ukendt pakke": "Unknown package",
    "Installationen lykkedes ikke. Se jobbets log, og prøv igen.": "The installation did not succeed. See the job's log and try again.",
    " blev ikke installeret. Se jobbets log.": " was not installed. See the job's log.",
    "Installationen ville fjerne pakken ": "The installation would remove the package ",
    "Installationen ville nedgradere pakken ": "The installation would downgrade the package ",
    "Installationen ville også opdatere ": "The installation would also upgrade ",
    ", som huset bruger lige nu. Kør systemopdateringerne først, og prøv igen.": ", which the house is using right now. Run the system updates first and try again.",
    ". Intet er ændret.": ". Nothing has been changed.",
    "Tjenesterne kunne ikke holdes lukket under installationen: ": "The services could not be kept closed during the installation: ",
    "systemctl fejlede": "systemctl failed",
    "En tidligere installation er ikke færdig, og den kunne ikke færdiggøres. Se jobbets log.": "An earlier installation is not finished and could not be completed. See the job's log.",
    "Pakken er allerede installeret": "The package is already installed",
    "libvirt kunne ikke startes: ": "libvirt could not be started: ",
    # memory
    "Hukommelsen (MB)": "The memory (MB)",
    "Hukommelsen kan ikke aflæses": "The memory cannot be read",
    "Der er ikke hukommelse nok: der skal bruges ": "There is not enough memory: this needs ",
    " MB, men kun ": " MB, but only ",
    " MB er fri.": " MB is free.",
    " Reservens plads (": " The standby's share (",
    " MB) bliver ikke brugt.": " MB) is not handed out.",
    " Luk en anden maskine eller app, eller vælg mindre hukommelse.": " Close another machine or app, or choose less memory.",
    # store
    "Appen findes ikke i butikken. Hent butikken igen.": "The app is not in the store. Fetch the store again.",
    "Appen findes ikke i butikken": "The app is not in the store",
    " er ikke en mappe, der tilhører root": " is not a folder that belongs to root",
    "Der er ikke plads nok til butikken på systemdisken": "There is not enough room for the store on the system disk",
    "Butikkens fil indeholder ingen apps": "The store's file holds no apps",
    "Butikkens fil passer ikke med den forventede kontrolsum. Den bruges ikke.": "The store's file does not match the expected checksum. It is not used.",
    "Butikkens fil er beskadiget": "The store's file is damaged",
    "Butikken kunne ikke læses. Den gamle bruges stadig. Se jobbets log.": "The store could not be read. The old one is still used. See the job's log.",
    "Butikkens fil har uventet meget indhold": "The store's file holds unexpectedly much",
    "Disken er fuld. Den gamle butik bruges stadig.": "The disk is full. The old store is still used.",
    "Butikken kunne ikke hentes. Tjek internetforbindelsen, og prøv igen.": "The store could not be fetched. Check the internet connection and try again.",
    "Butikkens fil er større end ventet": "The store's file is larger than expected",
    "Docker Compose er ikke installeret. Installér pakken Apps først.": "Docker Compose is not installed. Install the Apps package first.",
    # apps
    "Appen findes ikke": "The app does not exist",
    "Compose-filen er tom": "The compose file is empty",
    "Compose-filen er for stor eller indeholder ulovlige tegn": "The compose file is too large or holds characters that are not allowed",
    "Compose-filen har ingen tjenester": "The compose file has no services",
    "Compose-filen har for mange eller ugyldige tjenester": "The compose file has too many services or invalid ones",
    "Compose-filen bruger for mange env-filer": "The compose file uses too many env files",
    "Compose-filen kunne ikke læses i tide": "The compose file could not be read in time",
    "Compose-filen kunne ikke læses": "The compose file could not be read",
    "Compose-filen kan ikke læses: ": "The compose file cannot be read: ",
    "Compose-filen skal have værdier for: ": "The compose file needs values for: ",
    ". Skriv dem under Variabler.": ". Enter them under Variables.",
    "Appen vil læse en fil på maskinen (env_file). Skriv værdierne under Indstillinger i stedet.": "The app wants to read a file on the machine (env_file). Enter the values under Settings instead.",
    "Vælg en mappe under filer": "Pick a folder under filer",
    "Mappen findes ikke. Opret den under Filer først.": "The folder does not exist. Create it under Files first.",
    "Portene er ikke gyldige": "The ports are not valid",
    "Containerens port": "The container's port",
    "Indstillingerne er ikke gyldige": "The settings are not valid",
    "Et navn på en indstilling er ikke gyldigt": "A setting's name is not valid",
    "Værdien for ": "The value of ",
    " er ikke gyldig (ingen ' eller linjeskift)": " is not valid (no ' and no line breaks)",
    " er ikke gyldig": " is not valid",
    "Navnet (id) må kun have små bogstaver, tal og bindestreg (2-31 tegn)": "The name (id) may only have small letters, digits and hyphens (2-31 characters)",
    "Navnet er reserveret. Vælg et andet.": "The name is reserved. Choose another.",
    "Der er allerede en app med det navn": "There is already an app with that name",
    " bruges allerede af en anden container": " is already used by another container",
    "Der ligger allerede data med navnet ": "There is already data with the name ",
    " på stedet ": " in the place ",
    ". Vælg et andet navn.": ". Choose another name.",
    "Der er for lidt plads på ": "There is too little room on ",
    " GB ledig. Der skal være mindst ": " GB free. There must be at least ",
    " kan ikke læses": " cannot be read",
    "Beskrivelsen skal være et JSON-objekt": "The description must be a JSON object",
    "Variablerne er ikke gyldige": "The variables are not valid",
    "Variablen ": "The variable ",
    "Mapperne er ikke gyldige": "The folders are not valid",
    "Vælg en app fra butikken, eller indsæt en compose-fil": "Pick an app from the store, or paste a compose file",
    "Egne apps er slået fra på denne maskine": "Your own apps are switched off on this machine",
    "Appen kræver, at du siger ja til: ": "The app needs your yes to: ",
    "Docker er ikke installeret": "Docker is not installed",
    "Docker svarer ikke": "Docker does not answer",
    "Jobbet passer ikke til appen": "The job does not belong to the app",
    "Sikkerhedskopien findes ikke": "The backup does not exist",
    "Sikkerhedskopien indeholder ingen data til appen": "The backup holds no data for the app",
    "Sikkerhedskopien er beskadiget": "The backup is damaged",
    "Ukendt mappe": "Unknown folder",
    " bruges allerede af ": " is already used by ",
    ". Vælg en anden port.": ". Choose another port.",
    "Porten ": "Port ",
    "et program på maskinen": "a program on the machine",
    "En af appens mapper mangler på ": "One of the app's folders is missing on ",
    ". Er drevet sat i?": ". Is the drive connected?",
    "Enheden ": "The device ",
    " findes ikke. Er den sat i?": " does not exist. Is it connected?",
    "Feltet \"": "The field \"",
    "\" er ikke tilladt": "\" is not allowed",
    "Navn, sted og kilde kan ikke ændres. Fjern appen og installér den igen.": "Name, place and source cannot be changed. Remove the app and install it again.",
    "Tjenesten ": "The service ",
    " fejlede under opstarten": " failed while starting",
    " kører ikke": " is not running",
    "Appen bliver ved med at genstarte": "The app keeps restarting",
    "Appen startede ikke": "The app did not start",
    ". Se appens log.": ". See the app's log.",
    "Appens containere kunne ikke fjernes": "The app's containers could not be removed",
    "Stop appen først": "Stop the app first",
    "Loggen findes ikke": "The log does not exist",
    "Appen kunne ikke startes": "The app could not be started",
    "Appens mapper er ikke, hvor de skal være. Appen startes ikke.": "The app's folders are not where they should be. The app is not started.",
    ", fordi stedet ikke er monteret med nosuid og nodev. Appen startes ikke. Ret monteringen, eller vælg en anden mappe.":
        ", because the place is not mounted with nosuid and nodev. The app is not started. Change the mount, or choose another folder.",
    ", fordi stedet ikke er monteret med nosuid og nodev. Vælg en mappe på et drev, der er taget i brug under Drev, eller se README om apps, der skriver i dine filer.":
        ", because the place is not mounted with nosuid and nodev. Choose a folder on a drive taken into use under Drives, or see the README about apps that write in your files.",
    ". Intet er installeret.": ". Nothing has been installed.",
    "Disken er fuld. Intet er installeret.": "The disk is full. Nothing has been installed.",
    ". Den gamle version kører videre.": ". The old version keeps running.",
    "Disken er fuld. Den gamle version kører videre.": "The disk is full. The old version keeps running.",
    ". Den gamle version kunne ikke startes igen: ": ". The old version could not be started again: ",
    "Disken blev fuld under sikkerhedskopien": "The disk filled up during the backup",
    "Disken er fuld": "The disk is full",
    " ligger inde i eller omkring en mappe, som ": " is inside or around a folder that ",
    " skriver i. Vælg en anden mappe.": " writes to. Choose another folder.",
    "Mappen ": "The folder ",
    # the same reasons as in "asks", for the message that refuses an install
    " kræver fuld adgang til maskinen (privileged).": " needs full access to the machine (privileged).",
    " skal bygges fra kildekode, hvilket ikke understøttes.": " has to be built from source, which is not supported.",
    " læser hemmeligheder fra filer på maskinen.": " reads secrets from files on the machine.",
    " låner mapper fra en anden container.": " borrows folders from another container.",
    " vil forbinde til containere udenfor appen.": " wants to link to containers outside the app.",
    " vil selv bestemme, hvilke enheder den må bruge.": " wants to choose itself which devices it may use.",
    " vil omgå maskinens begrænsninger.": " wants to get around the machine's limits.",
    " kræver et NVIDIA-grafikkort.": " needs an NVIDIA graphics card.",
    " bruger indstillingen \"": " uses the setting \"",
    "\", som ikke er tilladt.": "\", which is not allowed.",
    "Appen må ikke få enheden ": "The app may not use the device ",
    " bruges af reserven eller er ikke en seriel enhed.": " is used by the standby or is not a serial device.",
    " får direkte adgang til enheden ": " gets direct access to the device ",
    " ændrer netværksindstillinger inde i sin container.": " changes network settings inside its container.",
    " slår maskinens sikkerhed fra (security_opt).": " switches off the machine's security (security_opt).",
    " får ekstra rettigheder til netværket (": " gets extra rights over the network (",
    " kræver en for stor rettighed (": " needs too great a right (",
    " vil se maskinens egne programmer (": " wants to see the machine's own programs (",
    " bruger maskinens eget netværk og kan se og bruge alt på det.": " uses the machine's own network and can see and use everything on it.",
    " vil bruge en anden containers netværk.": " wants to use another container's network.",
    "Netværket ": "The network ",
    " rækker udenfor appen.": " reaches outside the app.",
    " mangler et gyldigt program (image).": " has no valid program (image).",
    " bruger et program, der er låst.": " uses a program that is locked.",
    " peger udenfor appen.": " points outside the app.",
    "Appen vil styre Docker eller maskinens tjenester (docker.sock). Det svarer til fuld adgang.": "The app wants to control Docker or the machine's services (docker.sock). That equals full access.",
    " ligger udenfor appen.": " is outside the app.",
    "Appen vil have mappen ": "The app wants the folder ",
    " på maskinen. Kun appens egne mapper og filer er tilladt.": " on the machine. Only its own folders and your files are allowed.",
    "Mappen rummer reservens data.": "The folder holds the standby's data.",
    "Appen får adgang til dine filer i ": "The app gets access to your files in ",
    " (kun læse).": " (read only).",
    "To valgte mapper ligger inde i hinanden. Vælg mapper hver for sig.": "Two of the chosen folders are inside each other. Choose separate folders.",
    "Appen læser en indstillingsfil fra maskinen.": "The app reads a settings file from the machine.",
    " bruges to gange i appen.": " is used twice by the app.",
    "Mappenavnet _inner er reserveret.": "The folder name _inner is reserved.",
    "Appen skal bruge porten ": "The app needs port ",
    ", som er reserveret til ": ", which is reserved for ",
    " findes ikke på maskinen og udelades.": " is not on this machine and is left out.",
    " har ingen værdi.": " has no value.",
    ", og den kan ikke vælges om for denne app.": ", and it cannot be changed for this app.",
    "Mapper, der kun findes på en Raspberry Pi, udelades.": "Folders that only exist on a Raspberry Pi are left out.",
    "fjernadgang (SSH)": "remote access (SSH)",
    "husets DNS": "the house DNS",
    "netværkets DHCP": "the network's DHCP",
    "netværksdelingen": "network sharing",
    "krypteret web på maskinen": "the machine's encrypted web",
    "reservens MQTT": "the standby's MQTT",
    "netværkets navne": "network names",
    "fjernskærmen": "the remote screen",
    "reservens Home Assistant": "the standby's Home Assistant",
    "AI CLI Hub-reserven": "the AI CLI Hub standby",
    "ukendt fejl": "unknown error",
}
