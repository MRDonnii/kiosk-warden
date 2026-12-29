"""Disks and places: checks the shape of what the browser sends; the helper decides what is allowed.

The reasons and notes inside the list are Danish; the page translates them with EN.
"""
import re

import machine


DISK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:+=@#-]{0,127}")
UUID = re.compile(r"[A-Fa-f0-9][A-Fa-f0-9-]{3,63}")
BAD = "Forespørgslen kunne ikke læses."
BAD_NAME = "Navnet skal være 2-31 små bogstaver (a-z), tal eller bindestreg"


def _bad(error=BAD):
    return {"ok": False, "error": error}, 400


def _text(value, limit):
    return isinstance(value, str) and 0 < len(value.strip()) <= limit and value.isprintable()


def _place(req):
    """{name, title, min_free_gb} of a new place, or None."""
    name, title, free = req.get("name"), req.get("title") or req.get("name"), req.get("min_free_gb", 5)
    if not isinstance(name, str) or not machine.APP_ID.fullmatch(name):
        return None
    if not _text(title, 40) or isinstance(free, bool) or not isinstance(free, (int, float)) or not 0 <= free <= 100_000:
        return None
    return {"name": name, "title": title.strip(), "min_free_gb": free}


def get_list(_query):
    return machine.helper(["disks", "list"], timeout=90), 200


def adopt(req):
    spec = _place(req)
    uuid = req.get("uuid")
    if spec is None or not isinstance(uuid, str) or not UUID.fullmatch(uuid):
        return _bad()
    return machine.helper(["disks", "adopt"], {**spec, "uuid": uuid}, timeout=300), 200


def release(req):
    name = req.get("name")
    if not isinstance(name, str) or not machine.APP_ID.fullmatch(name):
        return _bad(BAD_NAME)
    return machine.helper(["disks", "release"], {"name": name}, timeout=300), 200


def format_disk(req):
    spec = _place(req)
    disk, serial = req.get("disk"), req.get("serial")
    if spec is None or not isinstance(disk, str) or not DISK_ID.fullmatch(disk):
        return _bad()
    if not _text(serial, 128):
        return _bad("Skriv hele serienummeret, som det står på listen.")
    return machine.helper(["disks", "format"], {**spec, "disk": disk, "serial": serial.strip()}, timeout=120), 200


GET = {"/api/disks/list": get_list}
ACTIONS = {("disks", "adopt"): adopt, ("disks", "release"): release, ("disks", "format"): format_disk}

EN = {
    BAD: "The request could not be read.",
    BAD_NAME: "The name must be 2-31 small letters (a-z), digits or hyphens",
    "Skriv hele serienummeret, som det står på listen.": "Type the whole serial number as the list shows it.",
    "Ukendt handling": "Unknown action",
    "Beskrivelsen er ikke gyldig": "The description is not valid",
    "Fejl på maskinen": "Error on the machine",
    # why a disk or a part cannot be used
    "Systemdisken: maskinen kører fra den": "System disk: the machine runs from it",
    "Rummer reservens data": "Holds the standby's data",
    "Bruges til swap": "Used for swap",
    "Står i maskinens opstartsfiler (fstab eller systemd) og bruges af den": "Listed in the machine's start-up files (fstab or systemd) and used by it",
    "Er monteret. Afmontér eller frigiv den først.": "It is mounted. Unmount or release it first.",
    "Er taget i brug som drev. Frigiv det først.": "It is in use as a drive. Release it first.",
    "Er allerede taget i brug": "Already in use",
    "Bruges af LVM": "Used by LVM",
    "Er en del af et RAID": "Part of a RAID",
    "Er en del af en ZFS-pulje": "Part of a ZFS pool",
    "Er krypteret": "It is encrypted",
    "Bruges af et andet lag (LVM, RAID eller kryptering)": "Used by another layer (LVM, RAID or encryption)",
    "Er åben i et program": "A program has it open",
    "Bruges af en virtuel maskine": "Used by a virtual machine",
    "Er skrivebeskyttet": "It is write-protected",
    "Har intet entydigt serienummer, så den kan ikke formateres sikkert herfra": "It has no unique serial number, so it cannot be formatted safely from here",
    "Er for lille (under 1 GB)": "Too small (under 1 GB)",
    "Disken formateres lige nu": "The disk is being formatted right now",
    "Der er intet filsystem. Formatér disken for at bruge den.": "There is no file system. Format the disk to use it.",
    "Filsystemet kan ikke bruges her. Kopiér filerne væk, og formatér disken.": "This file system cannot be used here. Copy the files away and format the disk.",
    "Flere dele har samme UUID (klonet disk eller filsystem over flere diske)": "Several parts have the same UUID (a cloned disk or a file system across several disks)",
    "Er en opstartspartition": "It is a boot partition",
    "Systemdisken kunne ikke findes, så der røres ikke ved nogen diske": "The system disk could not be found, so no disk is touched",
    # health
    "smartmontools er ikke installeret": "smartmontools is not installed",
    "Disken svarede ikke i tide": "The disk did not answer in time",
    "Disken har dårlige sektorer": "The disk has bad sectors",
    "Disken har haft læsefejl": "The disk has had read errors",
    "Disken er næsten slidt op": "The disk is almost worn out",
    "Disken melder en kritisk advarsel": "The disk reports a critical warning",
    "Disken er tæt på sin fejlgrænse": "The disk is close to its failure limit",
    "Disken er meget varm": "The disk is very hot",
    "Disken melder selv fejl. Tag en kopi af dine filer nu.": "The disk itself reports that it is failing. Copy your files now.",
    "Disken oplyser ikke sit helbred": "The disk does not report its health",
    # refusals
    "Drevene kunne ikke læses": "The disks could not be read",
    "Monteringerne kunne ikke læses": "The mounts could not be read",
    "kunne ikke læses": "could not be read",
    "Systemd-enhederne kunne ikke læses": "The systemd units could not be read",
    "Det kan ikke ses, om disken er i brug": "It cannot be seen whether the disk is in use",
    "mangler på maskinen": "is missing on this machine",
    "machine.json kan ikke læses. Ret filen, og prøv igen.": "machine.json cannot be read. Fix the file and try again.",
    "places i machine.json skal være en liste. Ret filen, og prøv igen.": "places in machine.json must be a list. Fix the file and try again.",
    "Indstillingerne kunne ikke gemmes (er systemdisken fuld?)": "The settings could not be saved (is the system disk full?)",
    "Monteringen kunne ikke gemmes (er systemdisken fuld?)": "The mount could not be saved (is the system disk full?)",
    "Der er allerede et sted med det navn": "There is already a place with that name",
    "Navnet bruges af et andet drev": "The name is used by another drive",
    "findes allerede og er ikke en mappe": "already exists and is not a folder",
    "Der er allerede monteret noget på": "Something is already mounted on",
    "Vælg et andet navn.": "Choose another name.",
    "Der ligger allerede filer i": "There are already files in",
    "Flyt dem, eller vælg et andet navn.": "Move them or choose another name.",
    "kunne ikke oprettes (er systemdisken fuld?)": "could not be created (is the system disk full?)",
    "er ikke en mappe": "is not a folder",
    "Disken er ikke længere sat i. Sæt den i, og prøv igen.": "The disk is no longer connected. Connect it and try again.",
    "Disken er ikke længere sat i": "The disk is no longer connected",
    "Drevet er i brug på": "The drive is in use at",
    "Luk det, der bruger det, og prøv igen.": "Close whatever is using it and try again.",
    "systemctl findes ikke på maskinen": "systemctl is not available on this machine",
    "systemd kunne ikke udføre det": "systemd could not do it",
    "Drevet kunne ikke monteres": "The drive could not be mounted",
    "Blev drevet ikke lukket pænt i Windows, så skub det ud der først.": "If the drive was not closed properly in Windows, eject it there first.",
    "Drevet blev ikke monteret. Tag det ud, sæt det i igen, og prøv igen.": "The drive was not mounted. Unplug it, plug it in again and try again.",
    "Ejeren af drevets øverste mappe kunne ikke ændres": "The owner of the drive's top folder could not be changed",
    "Navnet på stedet er ikke gyldigt": "The place's name is not valid",
    "Navnet på stedet": "The place's name",
    "Den frie plads skal være et tal mellem 0 og 100000 GB": "The free space must be a number between 0 and 100000 GB",
    "Der arbejdes allerede med drevene. Vent et øjeblik, og prøv igen.": "The disks are already being worked on. Wait a moment and try again.",
    "Vælg et drev på listen": "Pick a drive from the list",
    "Navnet bruges af en formatering, der er i gang": "The name is used by a format that is running",
    "Docker svarer ikke, så det kan ikke ses, om drevet er i brug": "Docker is not answering, so it cannot be seen whether the drive is in use",
    "Drevet findes ikke": "There is no such drive",
    "Drevet er monteret i hånden og fjernes i fstab og machine.json": "The drive was mounted by hand and is removed in fstab and machine.json",
    "Drevet bruges stadig og kan ikke frigives. Fjern det først fra:": "The drive is still in use and cannot be released. First remove it from:",
    "Drevet bruges stadig og kan ikke frigives. Fjern det først fra: appen ":
        "The drive is still in use and cannot be released. First remove it from: the app ",
    ", appen ": ", the app ",
    "Drevet bruges stadig og kan ikke frigives. Fjern det først fra: den delte mappe ":
        "The drive is still in use and cannot be released. First remove it from: the shared folder ",
    ", den delte mappe ": ", the shared folder ",
    "Drevet bruges stadig og kan ikke frigives. Fjern det først fra: maskinen ":
        "The drive is still in use and cannot be released. First remove it from: the machine ",
    ", maskinen ": ", the machine ",
    "Drevet bruges stadig og kan ikke frigives. Fjern det først fra: containeren ":
        "The drive is still in use and cannot be released. First remove it from: the container ",
    ", containeren ": ", the container ",
    "Drevet er i brug og kan ikke frigives. Luk det, der bruger det, og prøv igen.": "The drive is busy and cannot be released. Close whatever is using it and try again.",
    "Vælg en disk på listen": "Pick a disk from the list",
    "Serienummeret passer ikke. Skriv hele serienummeret, som det står på listen.": "The serial number does not match. Type the whole serial number as the list shows it.",
    "Disken er i brug. Afmontér den, og prøv igen.": "The disk is in use. Unmount it and try again.",
    "Disken kunne ikke åbnes. Tag den ud, sæt den i igen, og prøv igen.": "The disk could not be opened. Unplug it, plug it in again and try again.",
    "Diskens indhold kunne ikke undersøges, så den formateres ikke": "The disk's contents could not be examined, so it is not formatted",
    "Maskinen så ikke den nye partition. Tag disken ud, sæt den i igen, og formatér på ny.": "The machine did not see the new partition. Unplug the disk, plug it in again and format it once more.",
    "Jobbets oplysninger mangler": "The job's details are missing",
    "Disken er skiftet ud, siden du bad om formateringen. Der er ikke slettet noget.": "The disk was swapped after you asked for the format. Nothing was erased.",
    "Diskens størrelse kunne ikke læses sikkert. Der er ikke slettet noget.": "The disk's size could not be read safely. Nothing was erased.",
    "Filsystemet kunne ikke laves": "The file system could not be made",
    "Der kunne ikke skrives på disken. Tjek disken og kablet.": "The disk could not be written to. Check the disk and the cable.",
    "Disken er delvist slettet: formatér den igen.": "The disk is partly erased: format it again.",
    "Disken er formateret, men kunne ikke tages i brug": "The disk is formatted but could not be taken into use",
    "Tryk Tag i brug på siden Drev.": "Press Use on the Drives page.",
    "Formateringen blev afbrudt, og disken er delvist slettet. Formatér den igen.": "The format was interrupted and the disk is partly erased. Format it again.",
    "Disken er formateret, men ikke taget i brug. Tryk Tag i brug på siden Drev.": "The disk is formatted but not in use. Press Use on the Drives page.",
    "Formateringen kom ikke i gang. Der er ikke slettet noget.": "The format never started. Nothing was erased.",
    # the job's steps
    "Tjekker disken igen": "Checking the disk again",
    "Sletter disken": "Erasing the disk",
    "Laver filsystemet (det kan tage nogle minutter)": "Making the file system (this can take a few minutes)",
    "Tager drevet i brug": "Taking the drive into use",
}
