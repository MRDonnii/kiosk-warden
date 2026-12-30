"""Virtual machines: checks the shape of what the browser sends; the helper decides what is allowed.

Top-level strings of an answer are translated in English mode, so names, paths and addresses are always nested.
"""
import re
import secrets
import threading
import time
import urllib.parse

import machine


SNAPSHOT = re.compile(r"kw-[0-9]{8}-[0-9]{6}-[0-9a-f]{4}")
REMOVED = re.compile(r"[a-z0-9][a-z0-9-]{1,30}-[0-9]{8}-[0-9]{6}")
ISO_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._()+-]{0,120}\.[iI][sS][oO]")
TICKET_SECONDS = 60
MAX_TICKETS = 50

BAD = "Forespørgslen kunne ikke læses."
BAD_VM = "Maskinen findes ikke."
BAD_ISO = "Navnet skal ende på .iso og må kun bruge bogstaver, tal, mellemrum og . _ - ( ) +"
OLD_TICKET = "Nøglen til skærmen er brugt eller for gammel. Åbn skærmen igen."

CREATE_FIELDS = ("id", "name", "os", "place", "cpus", "memory_mb", "disk_gb", "network", "autostart", "start", "user",
                 "password", "ssh_key", "keyboard", "iso", "iso_place")
EDIT_FIELDS = ("name", "cpus", "memory_mb", "disk_gb", "network", "autostart", "iso", "iso_place")

_tickets = {}  # one-time key of the screen -> (machine, expires); only in this process
_tickets_lock = threading.Lock()


def _bad(error=BAD, status=400):
    return {"ok": False, "error": error}, status


def _id(value):
    return value if isinstance(value, str) and machine.APP_ID.fullmatch(value) else None


def _arg(query, name):
    return (query.get(name) or [""])[0]


def _spec(req, fields, needed=True):
    """req["spec"] with known fields and plain values only, or None."""
    spec = req.get("spec", None if needed else {})
    if not isinstance(spec, dict) or set(spec) - set(fields):
        return None
    for value in spec.values():
        if value is not None and not isinstance(value, (str, int, bool)) or isinstance(value, str) and len(value) > 5000:
            return None
    return spec


def get_list(_query):
    return machine.helper(["vms", "list"], timeout=120), 200


def get_options(_query):
    return machine.helper(["vms", "options"], timeout=60), 200


def get_one(query):
    vid = _id(_arg(query, "id"))
    if not vid:
        return _bad(BAD_VM)
    return machine.helper(["vms", "get", vid], timeout=60), 200


def create(req):
    spec = _spec(req, CREATE_FIELDS)
    if spec is None or not _id(spec.get("id")):
        return _bad()
    return machine.helper(["vms", "create"], spec, timeout=120), 200


def _simple(verb, timeout):
    def act(req):
        vid = _id(req.get("name"))
        if not vid:
            return _bad(BAD_VM)
        return machine.helper(["vms", verb, vid], timeout=timeout), 200
    return act


def edit(req):
    vid, spec = _id(req.get("name")), _spec(req, EDIT_FIELDS)
    if not vid:
        return _bad(BAD_VM)
    if not spec:
        return _bad()
    return machine.helper(["vms", "edit", vid], spec, timeout=900), 200


def autostart(req):
    vid, on = _id(req.get("name")), req.get("on")
    if not vid:
        return _bad(BAD_VM)
    if not isinstance(on, bool):
        return _bad()
    return machine.helper(["vms", "autostart", vid, "on" if on else "off"], timeout=60), 200


def remove(req):
    vid, delete = _id(req.get("name")), req.get("delete_disk", False)
    if not vid:
        return _bad(BAD_VM)
    if not isinstance(delete, bool):
        return _bad()
    return machine.helper(["vms", "remove", vid], {"delete_disk": delete}, timeout=900), 200


def _removed(verb):
    def act(req):
        place, folder = _id(req.get("place")), req.get("folder")
        if not place or not isinstance(folder, str) or not REMOVED.fullmatch(folder):
            return _bad()
        return machine.helper(["vms", verb], {"place": place, "folder": folder}, timeout=900), 200
    return act


def snapshot(req):
    vid, label = _id(req.get("name")), req.get("label", "")
    if not vid:
        return _bad(BAD_VM)
    if not isinstance(label, str) or len(label) > 80 or (label and not label.isprintable()):
        return _bad()
    return machine.helper(["vms", "snapshot", vid], {"label": label}, timeout=60), 200


def _on_snapshot(verb):
    def act(req):
        vid, name = _id(req.get("name")), req.get("snapshot")
        if not vid:
            return _bad(BAD_VM)
        if not isinstance(name, str) or not SNAPSHOT.fullmatch(name):
            return _bad()
        return machine.helper(["vms", verb, vid, name], timeout=60), 200
    return act


def iso_delete(req):
    place, name = _id(req.get("place")), req.get("iso")
    if not place or not isinstance(name, str) or not ISO_NAME.fullmatch(name):
        return _bad()
    return machine.helper(["vms", "iso-delete"], {"place": place, "name": name}, timeout=60), 200


def console(req):
    """A key that opens the screen once, within a minute."""
    vid = _id(req.get("name"))
    if not vid:
        return _bad(BAD_VM)
    key, now = secrets.token_urlsafe(24), time.monotonic()
    with _tickets_lock:
        for old in [k for k, (_vm, expires) in _tickets.items() if expires < now]:
            del _tickets[old]
        while len(_tickets) >= MAX_TICKETS:
            del _tickets[next(iter(_tickets))]
        _tickets[key] = (vid, now + TICKET_SECONDS)
    path = f"/api/vms/console?id={vid}&key={key}"
    viewer = "/novnc/vnc.html?autoconnect=true&resize=scale&path=" + urllib.parse.quote(path, safe="")
    return {"ok": True, "console": {"key": key, "path": path, "viewer": viewer}}, 200


def socket_console(query):
    vid = _id(_arg(query, "id"))
    with _tickets_lock:
        ticket = _tickets.pop(_arg(query, "key"), None)
    if not vid or not ticket or ticket[0] != vid or ticket[1] < time.monotonic():
        return _bad(OLD_TICKET, 403)
    return {"args": ["vms", "console", vid]}, 200


def shot(query):
    vid = _id(_arg(query, "id"))
    if not vid:
        return _bad(BAD_VM)
    return {"args": ["vms", "shot", vid], "inline": True}, 200


def iso_upload(query, size):
    place, name = _id(_arg(query, "place")), _arg(query, "name")
    if not place:
        return _bad()
    if not ISO_NAME.fullmatch(name):
        return _bad(BAD_ISO)
    return {"args": ["vms", "iso-upload", place, str(size), name]}, 200


GET = {"/api/vms": get_list, "/api/vms/options": get_options, "/api/vms/get": get_one}
ACTIONS = {("vm", "create"): create, ("vm", "start"): _simple("start", 180), ("vm", "stop"): _simple("stop", 60),
           ("vm", "kill"): _simple("kill", 60), ("vm", "restart"): _simple("restart", 60), ("vm", "eject"): _simple("eject", 60),
           ("vm", "edit"): edit, ("vm", "autostart"): autostart, ("vm", "remove"): remove, ("vm", "restore"): _removed("restore"),
           ("vm", "purge"): _removed("purge"), ("vm", "snapshot"): snapshot, ("vm", "revert"): _on_snapshot("revert"),
           ("vm", "snapshot-delete"): _on_snapshot("snapshot-delete"), ("vm", "iso-delete"): iso_delete,
           ("vm", "console"): console}
DOWNLOADS = {"/api/vms/shot": shot}
UPLOADS = {"/api/vms/iso": iso_upload}
SOCKETS = {"/api/vms/console": socket_console}

EN = {
    BAD: "The request could not be read.",
    BAD_VM: "The machine does not exist.",
    BAD_ISO: "The name must end in .iso and may only use letters, digits, spaces and . _ - ( ) +",
    OLD_TICKET: "The key for the screen has been used or is too old. Open the screen again.",
    # general
    "Ukendt handling": "Unknown action",
    "Beskrivelsen er ikke gyldig JSON": "The description is not valid JSON",
    "Beskrivelsen er for stor": "The description is too large",
    "Maskinstyringen (libvirt) svarer ikke. Vent et øjeblik, eller genstart Kiosk.": "The machine manager (libvirt) does not answer. Wait a moment, or restart the Kiosk.",
    "Maskinen er i gang med noget andet. Vent til det er færdigt.": "The machine is busy with something else. Wait until it is done.",
    "Disken er ved at være fuld, så hentningen er stoppet. Frigør plads, og prøv igen.": "The disk is getting full, so the transfer was stopped. Free some space and try again.",
    "Overførslen blev afbrudt, før hele filen var modtaget. Prøv igen.": "The transfer was interrupted before the whole file had arrived. Try again.",
    "Hentningen blev sendt til en usikker adresse og er stoppet.": "The download was sent to an insecure address and was stopped.",
    "Filen på serveren er uventet stor og bliver ikke hentet.": "The file on the server is unexpectedly large and is not downloaded.",
    "Det lykkedes ikke": "It did not succeed",
    "Virtuelle maskiner er ikke slået til. Tryk først på Installér under funktioner.": "Virtual machines are not turned on. First press Install under features.",
    "Processorens virtualisering er slået fra. Slå VT-x eller AMD-V til i maskinens BIOS.": "The processor's virtualisation is off. Turn on VT-x or AMD-V in the machine's BIOS.",
    "Der findes en anden maskine med det navn, som Warden ikke har lavet. Den bliver ikke rørt.": "There is another machine with that name that Warden did not make. It is not touched.",
    "Tilstanden kan ikke læses": "The state cannot be read",
    "Mappen kan ændres af andre end root og bruges ikke:": "The folder can be changed by others than root and is not used:",
    "Maskinen kan ikke komme ind i mappen. Giv andre lov til at gå igennem den (chmod o+x):": "The machine cannot get into the folder. Let others pass through it (chmod o+x):",
    # network
    "Kiosk har ingen netforbindelse lige nu, så maskinen kan ikke kobles direkte på netværket.": "The Kiosk has no network connection right now, so the machine cannot be put directly on the network.",
    "Netkortet blev ikke fundet. Brug nettet bag Kiosk i stedet.": "The network card was not found. Use the network behind the Kiosk instead.",
    "Direkte på netværket virker ikke over wi-fi. Brug nettet bag Kiosk i stedet.": "Directly on the network does not work over wi-fi. Use the network behind the Kiosk instead.",
    "Der er ikke et ledigt netværk til maskinerne. Brug direkte på netværket i stedet.": "There is no free network for the machines. Use directly on the network instead.",
    "Netværket kan ikke læses": "The network cannot be read",
    "Netværket kunne ikke oprettes": "The network could not be made",
    "Netværket kunne ikke startes": "The network could not be started",
    "Direkte på netværket får maskinen sin egen adresse fra routeren, men Kiosk og maskinen kan ikke se hinanden. Bruger routeren Kiosk som navneserver, kan maskinen ikke slå navne op.": "Directly on the network the machine gets its own address from the router, but the Kiosk and the machine cannot see each other. If the router uses the Kiosk as name server, the machine cannot look up names.",
    "Bag Kiosk kan maskinen nå netværket og internettet, men andre enheder kan ikke nå ind til den.": "Behind the Kiosk the machine can reach the network and the internet, but other devices cannot reach it.",
    "Windows ser ikke disken med det samme. Vælg Indlæs driver, og find mappen viostor\\w11\\amd64 på det ekstra drev. Netkortets driver ligger i NetKVM\\w11\\amd64.": "Windows does not see the disk at once. Choose Load driver and find the folder viostor\\w11\\amd64 on the extra drive. The network driver is in NetKVM\\w11\\amd64.",
    # start, stop, edit
    "Maskinen kunne ikke sættes op": "The machine could not be set up",
    "Maskinens firmware (UEFI) blev ikke fundet. Installér virtuelle maskiner igen under funktioner.": "The machine's firmware (UEFI) was not found. Install virtual machines again under features.",
    "ISO-filen findes ikke længere. Skub den ud, eller læg den op igen.": "The ISO file is gone. Eject it, or upload it again.",
    "Maskinens disk findes ikke. Sæt drevet i, eller fjern maskinen.": "The machine's disk is not there. Connect the drive, or remove the machine.",
    "Maskinen er sat på pause, fordi drevet er fuldt eller ikke svarer. Frigør plads, og tryk på Fortsæt.": "The machine is paused because the drive is full or does not answer. Free some space and press Resume.",
    "Drevet blev taget ud, mens maskinen kørte, så den blev slukket.": "The drive was taken out while the machine was running, so it was turned off.",
    "Maskinen kunne ikke fortsætte": "The machine could not continue",
    "Maskinen er ved at lukke ned. Vent lidt, og prøv igen.": "The machine is shutting down. Wait a little and try again.",
    "Maskinen kunne ikke starte": "The machine could not start",
    "Maskinen starter.": "The machine is starting.",
    "Maskinen kørte allerede.": "The machine was already running.",
    "Maskinen var allerede slukket.": "The machine was already off.",
    "Maskinen kunne ikke slukkes": "The machine could not be turned off",
    "Maskinen er slukket.": "The machine is off.",
    "Maskinen står på pause. Start den igen, eller sluk den hårdt.": "The machine is paused. Start it again, or force it off.",
    "Maskinen kunne ikke bedes om at lukke": "The machine could not be asked to shut down",
    "Maskinen er bedt om at lukke ned. Svarer den ikke, så sluk den hårdt.": "The machine has been asked to shut down. If it does not answer, force it off.",
    "Maskinen kunne ikke genstartes": "The machine could not be restarted",
    "Maskinen er bedt om at genstarte.": "The machine has been asked to restart.",
    "Der sidder ingen ISO i maskinen.": "There is no ISO in the machine.",
    "ISO'en kunne ikke skubbes ud": "The ISO could not be ejected",
    "ISO'en er skubbet ud.": "The ISO has been ejected.",
    "Ændringen er ikke gyldig.": "The change is not valid.",
    "Start-valget er ikke gyldigt.": "The start choice is not valid.",
    "Vælg et netværk på listen.": "Pick a network from the list.",
    "Maskinen er lavet fra et færdigt billede og bruger ikke ISO-filer.": "The machine was made from a ready image and uses no ISO files.",
    "Gemt. Ændringen gælder, næste gang maskinen starter.": "Saved. The change applies the next time the machine starts.",
    "Gemt.": "Saved.",
    "Sluk maskinen først.": "Turn the machine off first.",
    "En disk kan ikke gøres mindre.": "A disk cannot be made smaller.",
    "Slet øjebliksbillederne, før disken gøres større.": "Delete the snapshots before making the disk bigger.",
    "Virtuelle maskiner kan ikke ligge på et drev med": "Virtual machines cannot be on a drive with",
    "Vælg et drev med ext4, xfs eller btrfs.": "Pick a drive with ext4, xfs or btrfs.",
    "Der er ikke plads nok på stedet. Ledigt til maskiner:": "There is not enough room in the place. Free for machines:",
    "Vælg en mindre disk eller et andet sted.": "Pick a smaller disk or another place.",
    "Disken kunne ikke laves": "The disk could not be made",
    # downloads
    "Den officielle kontrolsum blev ikke fundet. Prøv igen senere.": "The official checksum was not found. Try again later.",
    "Hentningen tog for lang tid. Prøv igen.": "The download took too long. Try again.",
    "Kontrolsummen passer ikke med den officielle. Filen er slettet. Prøv igen senere.": "The checksum does not match the official one. The file was deleted. Try again later.",
    "Filen kunne ikke hentes:": "The file could not be downloaded:",
    "Den officielle kontrolsum kan ikke hentes. Kontrollér netforbindelsen, og prøv igen.": "The official checksum cannot be fetched. Check the network connection and try again.",
    # create
    "Maskinens oplysninger mangler.": "The machine's details are missing.",
    "Vælg et system på listen.": "Pick a system from the list.",
    "Navnet må kun bruge små bogstaver, tal og bindestreg (2-31 tegn).": "The name may only use small letters, digits and hyphens (2-31 characters).",
    "Der er allerede en maskine med det navn. Fjern den først.": "There is already a machine with that name. Remove it first.",
    "Der er allerede en maskine med det navn.": "There is already a machine with that name.",
    "Der er ikke plads til flere maskiner. Fjern en først.": "There is no room for more machines. Remove one first.",
    "libvirt har allerede en maskine med det navn, som Warden ikke har lavet. Vælg et andet navn.": "libvirt already has a machine with that name that Warden did not make. Pick another name.",
    "Antal processorkerner til": "Number of processor cores for",
    "Hukommelse (MB) til": "Memory (MB) for",
    "Diskstørrelse (GB) til": "Disk size (GB) for",
    "skal være et helt tal mellem": "must be a whole number between",
    "Andet system fra ISO": "Another system from ISO",
    "Windows 10 eller Server": "Windows 10 or Server",
    "Kiosk har ikke hukommelse nok til det system.": "The Kiosk does not have enough memory for that system.",
    "ISO-filens navn er ikke gyldigt.": "The name of the ISO file is not valid.",
    "ISO-filen findes ikke. Læg den op først.": "The ISO file does not exist. Upload it first.",
    "Brugernavnet skal begynde med et lille bogstav og må ikke være root eller admin.": "The user name must start with a small letter and may not be root or admin.",
    "Adgangskoden er ikke gyldig": "The password is not valid",
    "Adgangskoden skal være mindst 8 tegn.": "The password must be at least 8 characters.",
    "SSH-nøglen er ikke gyldig": "The SSH key is not valid",
    "SSH-nøglen er ikke en offentlig nøgle. Indsæt hele linjen fra .pub-filen.": "The SSH key is not a public key. Paste the whole line from the .pub file.",
    "Vælg en adgangskode eller indsæt en SSH-nøgle, så du kan logge ind.": "Choose a password or paste an SSH key so you can log in.",
    "Ukendt tastaturlayout.": "Unknown keyboard layout.",
    "Vælg en ISO-fil at installere fra.": "Pick an ISO file to install from.",
    "Der ligger allerede data for en maskine med det navn.": "There is already data for a machine with that name.",
    "Maskinen er lavet, men startede ikke:": "The machine was made but did not start:",
    "Der er for mange filer til opstartsdrevet.": "There are too many files for the start-up drive.",
    # job steps
    "Laver disken": "Making the disk",
    "Skriver opstartsindstillinger": "Writing the first-boot settings",
    "Gør netværket klar": "Preparing the network",
    "Sætter maskinen op": "Setting up the machine",
    "Starter maskinen": "Starting the machine",
    "Henter drivere til Windows": "Downloading drivers for Windows",
    "Ingen forbindelse: bruger det billede, der er hentet og kontrolleret før": "No connection: using the image downloaded and checked earlier",
    # remove, restore, snapshots
    "Øjebliksbillederne kan ikke læses": "The snapshots cannot be read",
    "Maskinen kunne ikke fjernes": "The machine could not be removed",
    "Maskinen er fjernet fra listen. Dens filer ligger stadig på drevet.": "The machine is removed from the list. Its files are still on the drive.",
    "Maskinen og dens disk er slettet.": "The machine and its disk are deleted.",
    "Maskinen er fjernet. Disken er gemt og kan hentes tilbage.": "The machine is removed. The disk is kept and can be brought back.",
    "Den fjernede maskine findes ikke.": "The removed machine does not exist.",
    "Den gemte maskines oplysninger kan ikke læses.": "The details of the kept machine cannot be read.",
    "Den gemte maskines mappe rummer en genvej eller noget andet, der ikke er en fil. Den hentes ikke tilbage.":
        "The folder of the kept machine holds a link or something else that is not a file. It is not brought back.",
    "Den gemte maskines disk kan ikke læses.": "The disk of the kept machine cannot be read.",
    "Den gemte maskines disk bygger på en anden fil. Den hentes ikke tilbage.":
        "The disk of the kept machine is built on another file. It is not brought back.",
    "Maskinen er hentet tilbage.": "The machine is back.",
    "Et eller flere øjebliksbilleder kunne ikke hentes tilbage.": "One or more snapshots could not be brought back.",
    "Den fjernede maskine er slettet for altid.": "The removed machine is deleted for good.",
    "Start maskinen én gang først.": "Start the machine once first.",
    "Maskinen har for mange øjebliksbilleder. Slet et gammelt først.": "The machine has too many snapshots. Delete an old one first.",
    "Beskrivelsen er ikke gyldig": "The description is not valid",
    "Øjebliksbilledet findes ikke.": "The snapshot does not exist.",
    "Tager øjebliksbillede. Maskinen står stille imens": "Taking a snapshot. The machine stands still meanwhile",
    "Maskinen skal være slukket: denne udgave af Ubuntu kan ikke tage øjebliksbilleder, mens den kører. Luk den ned, og prøv igen.": "The machine must be off: this version of Ubuntu cannot take snapshots while it runs. Shut it down and try again.",
    "Øjebliksbilledet kunne ikke tages": "The snapshot could not be taken",
    "Sletter øjebliksbilledet": "Deleting the snapshot",
    "Øjebliksbilledet kunne ikke slettes": "The snapshot could not be deleted",
    "Går tilbage til øjebliksbilledet": "Going back to the snapshot",
    "Det lykkedes ikke at gå tilbage": "Going back did not succeed",
    "Se, om maskinen er som ventet, og prøv ellers igen.": "Check that the machine is as expected, otherwise try again.",
    # ISO files and screen
    "Filen er for lille eller for stor til en ISO-fil.": "The file is too small or too large to be an ISO file.",
    "Der ligger allerede en ISO-fil med det navn.": "There is already an ISO file with that name.",
    "Filen er ikke et ISO-drev.": "The file is not an ISO image.",
    "ISO-filen er lagt op.": "The ISO file is uploaded.",
    "ISO-filen findes ikke.": "The ISO file does not exist.",
    "ISO-filen sidder i en maskine. Skub den ud først:": "The ISO file is in a machine. Eject it first:",
    "ISO-filen er slettet.": "The ISO file is deleted.",
    "Maskinen kører ikke, så der er ingen skærm at vise.": "The machine is not running, so there is no screen to show.",
    "Skærmen kan ikke findes. Sluk maskinen, og start den igen.": "The screen cannot be found. Turn the machine off and start it again.",
    "Skærmen kan ikke findes": "The screen cannot be found",
    "Der kunne ikke forbindes til maskinens skærm.": "Could not connect to the machine's screen.",
    "Skærmbilledet kunne ikke tages": "The screen picture could not be taken",
}
