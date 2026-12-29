"""Shared folders and their users: checks the shape of what the browser sends; the helper decides what is allowed.

Passwords go to the helper on standard input, never as an argument.
"""
import machine


SLOW = 180  # Samba is checked and reloaded before the answer comes
BAD = "Forespørgslen kunne ikke læses."


def _bad():
    return {"ok": False, "error": BAD}, 400


def _name(value):
    return isinstance(value, str) and 0 < len(value) <= 40 and value.isprintable()


def get_overview(_query):
    return machine.helper(["share", "status"]), 200


def get_share(query):
    name = (query.get("name") or [""])[0]
    if not _name(name):
        return _bad()
    return machine.helper(["share", "get"], {"name": name}), 200


def _with_spec(command):
    def action(req):
        name, spec = req.get("name"), req.get("spec")
        if not _name(name) or not isinstance(spec, dict):
            return _bad()
        return machine.helper(["share", command], {**spec, "name": name}, timeout=SLOW), 200

    return action


def _named(command, **fixed):
    def action(req):
        name = req.get("name")
        if not _name(name):
            return _bad()
        return machine.helper(["share", command], {"name": name, **fixed}, timeout=SLOW), 200

    return action


def _with_password(command):
    def action(req):
        name, password = req.get("name"), req.get("password")
        if not _name(name) or not isinstance(password, str) or len(password) > 127:
            return _bad()
        return machine.helper(["share", command], {"name": name, "password": password}, timeout=SLOW), 200

    return action


def setup(_req):
    return machine.helper(["share", "setup"], timeout=SLOW), 200


GET = {"/api/shares": get_overview, "/api/shares/get": get_share}
ACTIONS = {
    ("share", "add"): _with_spec("add"), ("share", "edit"): _with_spec("edit"), ("share", "remove"): _named("remove"),
    ("share", "rights"): _named("rights"), ("share", "empty"): _named("empty"), ("share", "setup"): setup,
    ("share-user", "add"): _with_password("user-add"), ("share-user", "password"): _with_password("user-password"),
    ("share-user", "enable"): _named("user-enable", enabled=True),
    ("share-user", "disable"): _named("user-enable", enabled=False), ("share-user", "remove"): _named("user-remove"),
}
EN = {
    BAD: "The request could not be read.",
    "Delte mapper er ikke installeret endnu. Tryk Installér under Funktioner.":
        "Shared folders are not installed yet. Press Install under Features.",
    "Indstillingerne for delte mapper kan ikke læses. Ret eller slet /etc/kiosk-warden/shares.json.":
        "The settings for shared folders cannot be read. Fix or delete /etc/kiosk-warden/shares.json.",
    "Delte mapper er i gang med noget andet. Vent lidt, og prøv igen.": "Shared folders are busy. Wait a moment and try again.",
    "Den delte mappe findes ikke.": "The shared folder does not exist.",
    "Brugeren findes ikke.": "The user does not exist.",
    "Samba afviste den nye opsætning, så den gamle bruges stadig.": "Samba rejected the new setup, so the old one is still in use.",
    "Sambas opsætning mangler. Installér delte mapper igen.": "Samba's configuration is missing. Install shared folders again.",
    "Ændringen er gemt, men Samba kunne ikke genindlæse den. Genstart maskinen, hvis den ikke virker.":
        "The change is saved, but Samba could not reload it. Restart the machine if it does not work.",
    "Samba kunne ikke startes. Se systemets log.": "Samba could not be started. See the system log.",
    "Disken er næsten fuld, så mappen kan kun læses lige nu. Ryd op på stedet.":
        "The disk is almost full, so the folder can only be read for now. Free up space on the place.",
    "Stedet kan ikke bruges. Er drevet sat i?": "The place cannot be used. Is the drive connected?",
    "Mappen findes ikke på disken.": "The folder does not exist on the disk.",
    "Mappen er blevet til en genvej, så den deles ikke.": "The folder has turned into a link, so it is not shared.",
    "Ingen har adgang. Vælg en bruger, ellers deles mappen ikke.": "Nobody has access. Pick a user, or the folder is not shared.",
    "Drevet lader kun delingsbrugerne læse, så ingen kan skrive i mappen endnu. Tag drevet i brug igen under Drev.":
        "The drive only lets the sharing users read, so nobody can write in the folder yet. Take the drive into use again under Drives.",
    "Gruppen til delte mapper kunne ikke oprettes.": "The group for shared folders could not be created.",
    "Delingens navn må være højst 40 bogstaver, tal, mellemrum, - og _, og skal starte med et bogstav eller tal.":
        "A share name is at most 40 letters, digits, spaces, - and _, and starts with a letter or a digit.",
    "Det navn bruger Samba selv. Vælg et andet.": "Samba uses that name itself. Pick another.",
    "Mappens navn er ikke gyldigt.": "The folder name is not valid.",
    "Brugernavnet skal være små bogstaver a-z, tal, - og _, starte med et bogstav og være højst 28 tegn.":
        "A user name is small letters a-z, digits, - and _, starts with a letter and is at most 28 characters.",
    "Det brugernavn er optaget. Vælg et andet.": "That user name is taken. Pick another.",
    "Adgangskoden skal være 8 til 127 tegn uden linjeskift.": "The password must be 8 to 127 characters without line breaks.",
    "Listen over brugere er ikke gyldig. Opret brugeren først.": "The list of users is not valid. Create the user first.",
    "Gæsteadgang skal være ingen, læse eller skrive.": "Guest access must be none, read or write.",
    "Time Machine og papirkurv skal være til eller fra.": "Time Machine and the trash must be on or off.",
    "Vælg mindst én bruger, eller tillad gæster.": "Pick at least one user, or allow guests.",
    "Med gæsteadgang kan alle på netværket åbne mappen uden adgangskode. Bekræft, at du vil det.":
        "With guest access everyone on the network can open the folder without a password. Confirm that you want that.",
    "Time Machine kræver en bruger, der må skrive, og ingen gæsteadgang.":
        "Time Machine needs a user who may write, and no guest access.",
    "Grænsen for Time Machine i GB skal være et helt tal mellem 10 og 100000":
        "The Time Machine limit in GB must be a whole number between 10 and 100000",
    "Drevets filsystem kan ikke bruges til Time Machine. Brug et drev med ext4, xfs eller btrfs.":
        "The drive's filesystem cannot be used for Time Machine. Use a drive with ext4, xfs or btrfs.",
    "Time Machine-grænsen er større, end der er plads til på stedet.":
        "The Time Machine limit is larger than the space the place has.",
    "En mappe over den delte er lukket for delingsbrugerne. Vælg en anden mappe.":
        "A folder above the shared one is closed to the sharing users. Pick another folder.",
    "Delingsbrugerne kan ikke komme forbi": "The sharing users cannot get past",
    ". Giv mappen adgang for alle (chmod o+x).": ". Give the folder access for everyone (chmod o+x).",
    "Delte mapper kan ikke ligge på systemdisken. Brug datadisken eller et drev.":
        "Shared folders cannot be on the system disk. Use the data disk or a drive.",
    "På dette sted skal mappen ligge under delt/ eller filer/.": "On this place the folder must be under delt/ or filer/.",
    "Mappen bruges af Warden til apps eller maskiner og kan ikke deles.":
        "Warden uses the folder for apps or virtual machines, so it cannot be shared.",
    "Drevet indeholder apps eller maskiner, så hele drevet kan ikke deles. Vælg en mappe.":
        "The drive holds apps or virtual machines, so the whole drive cannot be shared. Pick a folder.",
    "Mappen rummer reservens data og kan ikke deles.": "The folder holds the standby's data and cannot be shared.",
    "Mappen overlapper den delte mappe": "The folder overlaps the shared folder",
    ". Vælg en anden mappe.": ". Pick another folder.",
    "Mappen kunne ikke oprettes": "The folder could not be created",
    "Drevet styrer selv rettighederne og lukker delingsbrugerne ude. Tag drevet i brug igen under Drev.":
        "The drive decides the permissions itself and locks the sharing users out. Take the drive into use again under Drives.",
    "Der er allerede en delt mappe med det navn.": "There is already a shared folder with that name.",
    "Der kan ikke være flere delte mapper.": "There cannot be more shared folders.",
    "Stedet og mappen kan ikke ændres. Fjern delingen, og opret den igen.":
        "The place and the folder cannot be changed. Remove the share and create it again.",
    "Mappen kan ikke nås lige nu, så Time Machine kan ikke ændres.":
        "The folder cannot be reached right now, so Time Machine cannot be changed.",
    "Mappen kan ikke nås lige nu. Sæt drevet i, og prøv igen.": "The folder cannot be reached right now. Connect the drive and try again.",
    "Retter rettigheder": "Fixing permissions",
    "Drevet tillader ikke at rettighederne ændres. Tag drevet i brug igen under Drev.":
        "The drive does not allow the permissions to be changed. Take the drive into use again under Drives.",
    "Tømmer papirkurven": "Emptying the trash",
    "Papirkurven kunne ikke tømmes helt": "The trash could not be emptied completely",
    "Samba kunne ikke gemme adgangskoden.": "Samba could not save the password.",
    "Samba kunne ikke fjerne brugerens adgang. Prøv igen.": "Samba could not remove the user's access. Try again.",
    "Brugerens konto kunne ikke slettes. Prøv igen om lidt.": "The user's account could not be deleted. Try again shortly.",
    "Der er allerede en bruger med det navn.": "There is already a user with that name.",
    "Der kan ikke være flere brugere.": "There cannot be more users.",
    "Maskinen har allerede en konto med det navn, som ikke er lavet her. Vælg et andet navn.":
        "The machine already has an account with that name that was not made here. Pick another name.",
    "Brugerens konto kunne ikke oprettes.": "The user's account could not be created.",
    "Brugerens konto mangler. Slet brugeren, og opret den igen.": "The user's account is missing. Delete the user and create it again.",
    "Brugeren skal være til eller fra.": "The user must be on or off.",
    "Samba kunne ikke ændre brugeren. Sæt en ny adgangskode, og prøv igen.":
        "Samba could not change the user. Set a new password and try again.",
}
