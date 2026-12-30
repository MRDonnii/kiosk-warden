# Phone messages ("notify ..."): Pushover or ntfy. A timer, there only while the user has turned it on, runs "notify check"
# once a minute: it only reads how things are (never locks, starts, stops or repairs anything), and sends when something
# important changes and again when it is good. Keys are root's alone (0600) and are never given back.
#
#   notify status | notify set (stdin) | notify test | notify check
#
# What is told is kept in a state file, so the same thing is never told twice in a row; what cannot be sent stays in an
# outbox until the internet is back.
NOTIFY_UNITS = "/etc/systemd/system"
NOTIFY_UNIT = "kiosk-warden-notify"
NOTIFY_MOUNTS = "/proc/self/mounts"
NOTIFY_SYS_BLOCK = "/sys/block"
NOTIFY_PUSHOVER = "api.pushover.net"
NOTIFY_NTFY = "ntfy.sh"
NOTIFY_DOH = ("1.1.1.1", "1.0.0.1")  # asked only when the house's own DNS does not answer
NOTIFY_SECONDS = 12  # for one connection
NOTIFY_SMART_SECONDS = 1800
NOTIFY_CLEAR_SECONDS = 120  # good for this long before it is told
NOTIFY_REMIND = (86400, 3 * 86400, 7 * 86400)  # still wrong: told again after a day, then 3 days later, then weekly
NOTIFY_FLAP_SECONDS = 3600
NOTIFY_OUTBOX = 40
NOTIFY_OUTBOX_SECONDS = 7 * 86400
NOTIFY_DAY_LIMIT = 40  # messages a day; after that only the important ones, so the service's quota is never used up
NOTIFY_TEST_GAP = 10
NOTIFY_FULL_PERCENT = 95
NOTIFY_LOOK_SECONDS = 90  # what has not been looked at by then waits for the next look, so the rest still gets told
NOTIFY_SERVERS_STALE = 900
NOTIFY_LOGIN_GAP = 6 * 3600  # one message about refused sign-ins, however long somebody keeps trying
NOTIFY_CARE_LATE = 2  # days
# kind -> important (sent in the quiet hours too)
NOTIFY_KINDS = {"main": True, "standby": True, "ready": False, "servers": False, "apps": False, "care": False, "disks": True,
                "full": False, "drive": True, "power": False, "screen": False, "jobs": False, "login": False}
NOTIFY_PUSHOVER_KEY = re.compile(r"[A-Za-z0-9]{30}")
NOTIFY_TOPIC = re.compile(r"[A-Za-z0-9_-]{1,64}")
NOTIFY_TOKEN = re.compile(r"[A-Za-z0-9_]{8,80}")
NOTIFY_HOST = re.compile(r"(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*")
NOTIFY_CLOCK = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")
NOTIFY_SERVER = re.compile(r"m[0-9a-f]{8}")  # a machine's id on the page Servere
NOTIFY_USER = re.compile(r"[a-z_][a-z0-9_-]{0,31}")
NOTIFY_PRIVATE_NAMES = (".local", ".home", ".lan", ".internal", ".home.arpa", ".localdomain")

# Refusals and the reasons a message did not leave. The page translates them.
NOTIFY_E_KEYS = "Indsæt først nøglerne til den tjeneste, du har valgt, og tryk Gem."
NOTIFY_E_BAD = "Indstillingerne kunne ikke læses."
NOTIFY_E_USER_KEY = "Brugernøglen skal være de 30 tegn, der står på pushover.net."
NOTIFY_E_APP_KEY = "Programnøglen (API Token) skal være 30 tegn fra pushover.net."
NOTIFY_E_ADDRESS = "Adressen til ntfy er ikke gyldig. Skriv et emnenavn eller https://server/emnenavn."
NOTIFY_E_HTTPS = "Adressen til ntfy skal begynde med https://"
NOTIFY_E_TOKEN = "Adgangsnøglen til ntfy er ikke gyldig."
NOTIFY_E_CLOCK = "Skriv klokkeslæt som 22:00."
NOTIFY_E_BUSY = "Reserven er i gang. Slå beskeder til, når den er stoppet igen."
NOTIFY_E_TIMER = "Den faste kontrol kunne ikke sættes i gang på maskinen."
NOTIFY_E_WAIT = "Vent et øjeblik, før du sender en prøve igen."
NOTIFY_SEND = {
    "dns": "Adressen kunne ikke slås op. Er internettet væk?",
    "connect": "Der er ikke forbindelse til tjenesten. Er internettet væk?",
    "cert": "Tjenestens sikkerhedsbevis kan ikke godkendes, så intet er sendt.",
    "timeout": "Tjenesten svarede ikke i tide.",
    "address": "Adressen peger på denne maskine eller et forbudt sted, så intet er sendt.",
    "pushover_user": "Pushover kender ikke brugernøglen.",
    "pushover_token": "Pushover kender ikke programnøglen (API Token).",
    "pushover_limit": "Pushovers grænse for antal beskeder er nået.",
    "pushover_refused": "Pushover afviste beskeden. Se, at telefonen er sat op i Pushover-appen.",
    "ntfy_auth": "ntfy-serveren afviste: adgangsnøglen er forkert eller mangler.",
    "ntfy_limit": "ntfy-serveren har fået for mange beskeder. Prøv senere.",
    "status": "Tjenesten svarede med fejl nummer {0}.",
}
NOTIFY_SENT = {"pushover": "Pushover har taget imod beskeden. Se efter på telefonen.",
               "ntfy": "ntfy har taget imod beskeden. Kommer den ikke, så se, at telefonen følger det samme emnenavn."}

# code -> (Danish title, Danish text, English title, English text, Danish good, English good)
NOTIFY_WORDS = {
    "main_down": ("Hovedserveren svarer ikke", "{0}", "The main server does not answer", "{0}",
                  "Hovedserveren svarer igen", "The main server answers again"),
    "main_dead": ("Hovedserverens tjenester svarer ikke", "Maskinen svarer, men ingen af dens tjenester har gjort det siden kl. {0}.",
                  "The main server's services do not answer", "The machine answers, but none of its services have since {0}.",
                  "Hovedserverens tjenester svarer igen", "The main server's services answer again"),
    "main_unknown": ("Det vides ikke, om hovedserveren kører", "Der har ikke været en klar besked i en halv time.",
                     "It is not known whether the main server runs", "There has been no clear news for half an hour.",
                     "Der er igen besked om hovedserveren", "There is news of the main server again"),
    "standby_runs": ("Reserven har overtaget", "Kører nu på Kiosk: {0}.", "The standby has taken over", "Now running on Kiosk: {0}.",
                     "Reserven er stoppet igen", "The standby is stopped again"),
    "standby_stalled": ("Reserven skulle køre, men gør det ikke", "Der er overtaget, men intet kører. Se siden Reserve.",
                        "The standby should be running but is not", "It took over, but nothing runs. See the Standby page.",
                        "Reserven er på plads igen", "The standby is in order again"),
    "standby_danger": ("Begge servere kører på én gang", "Hovedserveren svarer, mens reserven stadig kører: {0}.",
                       "Both servers run at once", "The main server answers while the standby still runs: {0}.",
                       "Nu kører kun den ene", "Only one of them runs now"),
    "takeover_failed": ("Overtagelsen lykkedes ikke", "{0}", "The takeover did not succeed", "See the Standby page.", "", ""),
    "giveback_failed": ("Tilbageleveringen lykkedes ikke", "{0}", "The handback did not succeed", "See the Standby page.", "", ""),
    "ai_runs": ("AI-reserven har overtaget", "Den kører i stedet for hovedserveren.", "The AI standby has taken over",
                "It runs instead of the main server.", "AI-reserven er givet tilbage", "The AI standby is handed back"),
    "ai_not_ready": ("AI-reserven er ikke klar", "Se siden Reserve.", "The AI standby is not ready", "See the Standby page.",
                     "AI-reserven er klar igen", "The AI standby is ready again"),
    "not_ready": ("Reserven er ikke klar: {0}", "{1}", "The standby is not ready: {0}", "{1}",
                  "Reserven er klar igen: {0}", "The standby is ready again: {0}"),
    "witness": ("Dommeren er i tvivl om hovedserveren", "{0}", "The witness is in doubt about the main server", "{0}",
                "Dommeren er enig igen", "The witness agrees again"),
    "config": ("Opsætningen kan ikke læses", "machine.json kan ikke læses, så reserven kendes ikke.",
               "The setup cannot be read", "machine.json cannot be read, so the standby is not known.",
               "Opsætningen kan læses igen", "The setup can be read again"),
    "app_down": ("{0} kører ikke", "Den skulle køre, men har været nede i over 5 minutter.", "{0} is not running",
                 "It should be running but has been down for more than 5 minutes.", "{0} kører igen", "{0} is running again"),
    "docker": ("Docker svarer ikke", "Apps kan ikke ses, og de kører måske ikke.", "Docker does not answer",
               "Apps cannot be seen and may not be running.", "Docker svarer igen", "Docker answers again"),
    "disk_fail": ("Disk på vej til at fejle: {0}", "{1}", "Disk about to fail: {0}", "{1}",
                  "Disken melder ikke længere fejl: {0}", "The disk no longer reports a fault: {0}"),
    "disk_hot": ("Disk meget varm: {0}", "Se, om der kan komme luft til.", "Disk very hot: {0}", "See whether it can get some air.",
                 "Disken er kølet af: {0}", "The disk has cooled down: {0}"),
    "full": ("Næsten fuld: {0}", "Der er {1} GB ledig ({2} % brugt).", "Nearly full: {0}", "{1} GB free ({2} % used).",
             "Der er plads igen: {0}", "There is room again: {0}"),
    "drive": ("Et drev er forsvundet: {0}", "Det er i brug, men kan ikke ses. Tjek stik og strøm.", "A drive has disappeared: {0}",
              "It is in use but cannot be seen. Check the cable and the power.", "Drevet er tilbage: {0}", "The drive is back: {0}"),
    "screen": ("Skærmens side svarer ikke", "Siden, kiosk-skærmen viser, har ikke svaret i over 5 minutter.",
               "The screen's page does not answer", "The page the kiosk screen shows has not answered for more than 5 minutes.",
               "Skærmens side svarer igen", "The screen's page answers again"),
    "server_down": ("{0} svarer ikke", "Den har ikke svaret siden kl. {1}. Se siden Servere.", "{0} does not answer",
                    "It has not answered since {1}. See the Servers page.", "{0} svarer igen", "{0} answers again"),
    "care_backup": ("Der kom ingen ny backup af {0}", "{1}", "There is no new backup of {0}", "See Automatic care under My apps.",
                    "Backuppen af {0} lykkes igen", "The backup of {0} works again"),
    "care_update": ("{0} blev ikke opdateret", "{1}", "{0} was not updated", "See Automatic care under My apps.", "", ""),
    "care_proof": ("Backuppen af {0} kan ikke læses", "{1}", "The backup of {0} cannot be read", "See Automatic care under My apps.",
                   "Backuppen af {0} kan læses igen", "The backup of {0} can be read again"),
    "care_late": ("Den automatiske pleje har ikke kørt i over to døgn", "Der er derfor ingen nye backups. Se Mine apps.",
                  "Automatic care has not run for more than two days", "So there are no new backups. See My apps.",
                  "Den automatiske pleje kører igen", "Automatic care is running again"),
    "care_updated": ("{0} er opdateret", "Der blev taget en backup først.", "{0} has been updated", "A backup was made first.", "", ""),
    "care_new": ("Ny udgave klar: {0}", "Opdatér under Mine apps, når det passer dig.", "New version ready: {0}",
                 "Update it under My apps when it suits you.", "", ""),
    "power": ("Maskinen har været uden strøm", "Den stoppede uden at lukke ned og er startet igen.",
              "The machine lost power", "It stopped without shutting down and has started again.", "", ""),
    "login": ("Mange forkerte forsøg på at logge ind", "Fra {0}. Adgangen blev spærret i 5 minutter. Var det ikke dig, så se Hændelser.",
              "Many wrong attempts to sign in", "From {0}. Sign-in was blocked for 5 minutes. If it was not you, see Events.", "", ""),
    "job": ("En opgave mislykkedes", "{0}", "A task failed", "{1}", "", ""),
    "unit": ("En fast opgave fejlede: {0}", "Se den på siden Ydelse.", "A scheduled task failed: {0}", "See it on the Performance page.",
             "Opgaven kører igen: {0}", "The task works again: {0}"),
}
NOTIFY_JOBS = {  # what a job is called: (Danish, English)
    "install": ("Installationen af {0}", "Installing {0}"), "update": ("Opdateringen af {0}", "Updating {0}"),
    "edit": ("Ændringen af {0}", "Changing {0}"), "backup": ("Backuppen af {0}", "The backup of {0}"),
    "restore": ("Gendannelsen af {0}", "Restoring {0}"), "disk-format": ("Formateringen af et drev", "Formatting a drive"),
    "feature-install": ("Installationen af en pakke", "Installing a package"), "vm": ("Opgaven med maskinen {0}", "The task for the machine {0}"),
    "care-night": ("Den automatiske pleje", "Automatic care"), "care-check": ("Eftersynet for nye udgaver", "Looking for new versions"),
    "": ("Opgaven", "The task")}
NOTIFY_PROBLEMS = {  # the reserve's problem codes: (Danish, English)
    "config": ("Opsætningen er ikke gyldig.", "The setup is not valid."),
    "missing": ("Den er ikke sat op, eller et drev mangler.", "It is not set up, or a drive is missing."),
    "unreadable": ("Dens tilstand kan ikke læses.", "Its state cannot be read."),
    "copy_unreadable": ("Kopiens tilstand kan ikke læses.", "The state of the copy cannot be read."),
    "no_copy": ("Der er ingen brugbar kopi endnu.", "There is no usable copy yet."),
    "copy_old": ("Kopien er for gammel ({0} timer).", "The copy is too old ({0} hours)."),
    "copy_failed": ("Seneste kopi fejlede.", "The latest copy failed."),
    "version": ("Hovedserveren bruger en anden udgave.", "The main server uses another version."),
    "space": ("Der er for lidt plads.", "There is too little room."),
    "test_failed": ("Seneste prøve fejlede.", "The latest trial failed."),
}
NOTIFY_HEALTH = {
    "Disken har dårlige sektorer": "The disk has bad sectors",
    "Disken har haft læsefejl": "The disk has had read errors",
    "Disken er næsten slidt op": "The disk is almost worn out",
    "Disken melder en kritisk advarsel": "The disk reports a critical warning",
    "Disken er tæt på sin fejlgrænse": "The disk is close to its failure limit",
    "Disken melder selv fejl. Tag en kopi af dine filer nu.": "The disk itself reports that it is failing. Copy your files now.",
}


class NotifyUnsent(Exception):
    def __init__(self, code, arg=""):
        super().__init__(code)
        self.code, self.arg = code, arg


# ------------------------------------------------------------ settings and state

def notify_clock():
    return time.time()


def notify_config():
    raw = trusted_json(os.path.join(state_dir("notify"), "config.json"))
    kinds = raw.get("kinds") if isinstance(raw.get("kinds"), dict) else {}
    quiet = raw.get("quiet") if isinstance(raw.get("quiet"), dict) else {}
    clock = lambda value, other: value if isinstance(value, str) and NOTIFY_CLOCK.fullmatch(value) else other
    pushover, ntfy = raw.get("pushover"), raw.get("ntfy")
    return {"enabled": raw.get("enabled") is True, "epoch": raw.get("epoch") if number(raw.get("epoch")) else 0,
            "service": raw.get("service") if raw.get("service") in ("pushover", "ntfy") else "",
            "pushover": pushover if isinstance(pushover, dict) and pushover.get("user") and pushover.get("token") else None,
            "ntfy": ntfy if isinstance(ntfy, dict) and ntfy.get("host") and ntfy.get("topic") else None,
            "kinds": {k: kinds.get(k) is not False for k in NOTIFY_KINDS},
            "quiet": {"on": quiet.get("on") is not False, "from": clock(quiet.get("from"), "22:00"), "to": clock(quiet.get("to"), "07:00")},
            "user": raw.get("user") if isinstance(raw.get("user"), str) and NOTIFY_USER.fullmatch(raw["user"]) else ""}


def notify_ready(cfg):
    return bool(cfg["service"] and cfg[cfg["service"]])


def notify_state_paths():
    return os.path.join(state_dir("notify"), "state.json"), os.path.join(RUNTIME, NOTIFY_UNIT + "-state.json")


def notify_read_state():
    """The newest of the two: the one in /run is used when the system disk is full."""
    found = [trusted_json(path) for path in notify_state_paths()]
    return max(found, key=lambda s: s.get("checked") if number(s.get("checked")) else 0)


def notify_load(cfg):
    data = notify_read_state()
    data = data if data.get("epoch") == cfg["epoch"] else {}  # turned on again: nothing old is sent
    kinds = {"problems": dict, "outbox": list, "recent": dict, "seen_jobs": list, "smart": dict, "send": dict, "kinds": dict,
             "sent": list}
    since = lambda key: data[key] if number(data.get(key)) else cfg["epoch"] / 1000  # nothing from before it was turned on
    return {**{key: data[key] if isinstance(data.get(key), kind) else kind() for key, kind in kinds.items()},
            "epoch": cfg["epoch"], "checked": data.get("checked") if number(data.get("checked")) else 0,
            "boot": str(data.get("boot") or ""), "boot_seen": str(data.get("boot_seen") or ""),
            "care_at": since("care_at"), "login_at": since("login_at"), "login_told": number(data.get("login_told")) and data["login_told"] or 0,
            "smart_at": data.get("smart_at") if number(data.get("smart_at")) else 0}


def notify_save(state):
    text = json.dumps(state, ensure_ascii=False)
    first, second = notify_state_paths()
    try:
        atomic_write(first, text)
    except OSError:
        atomic_write(second, text)


# ------------------------------------------------------------ what the kiosk screen shows

def notify_user_file(user, name, limit=65536):
    """The text of a file in the kiosk user's own ~/kiosk, or None. That user decides what is in it, so no link is followed,
    only a plain file of that user is read, and whoever uses it checks every value."""
    try:
        who = pwd.getpwnam(user) if user else None
        if not who:
            return None
        folder = open_dir(who.pw_dir, "kiosk")
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
        finally:
            os.close(folder)
        with os.fdopen(fd, "rb") as fh:
            info = os.fstat(fh.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != who.pw_uid or info.st_size > limit:
                return None
            return fh.read(limit).decode("utf-8", "replace")
    except (KeyError, OSError, Refused, ValueError):
        return None


def notify_kiosk_conf(user):
    """KIOSK_NAME, KIOSK_URL and UI_LANGUAGE from kiosk.conf, or None. Nothing else in it (it holds passwords) is looked at."""
    text = notify_user_file(user, "kiosk.conf")
    if text is None:
        return None
    found = {}
    for line in text.splitlines():
        key, _, value = line.strip().partition("=")
        if key in ("KIOSK_NAME", "KIOSK_URL", "UI_LANGUAGE"):
            value = value.strip()
            if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
                value = re.sub(r'\\([\\$`"])', r"\1", value[1:-1])
            elif len(value) >= 2 and value[0] == value[-1] == "'":
                value = value[1:-1]
            found[key] = value
    return found


def notify_page_answers(url):
    """True when the page answers at all (also with "log in first"), False when not; None for what cannot be asked.
    One GET, no redirect followed, nothing of the answer is kept."""
    if len(url) > 2000 or any(c < " " or c == "\x7f" for c in url):
        return None
    try:
        parts = urllib.parse.urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        return None
    path = urllib.parse.quote((parts.path or "/") + ("?" + parts.query if parts.query else ""), safe="/?=&%:+,;@!$'()*-._~[]")
    if parts.scheme not in ("http", "https") or not host or any(c <= " " or ord(c) > 126 for c in host):
        return None
    if parts.scheme == "https":  # only whether it answers: a home server's own certificate is fine
        connection = http.client.HTTPSConnection(host, port or 443, timeout=8, context=ssl._create_unverified_context())
    else:
        connection = http.client.HTTPConnection(host, port or 80, timeout=8)
    try:
        connection.request("GET", path, headers={"Connection": "close", "User-Agent": "kiosk-warden"})
        return connection.getresponse().status < 500
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        connection.close()


# ------------------------------------------------------------ looking at how things are

def notify_fill(text, args, english):
    for index, value in enumerate(args):
        if isinstance(value, (list, tuple)):
            value = value[1 if english else 0]
        text = text.replace("{%d}" % index, str(value))
    return text


class NotifySeen:
    """What one look found. unknown: what could not be looked at, so what was said about it before stands."""

    def __init__(self):
        self.found, self.unknown, self.drop, self.none, self.why, self.events = {}, set(), set(), {}, {}, []

    def add(self, key, kind, code, *args, grace=0, important=None):
        words = NOTIFY_WORDS[code]
        pair = lambda da, en: [notify_fill(da, args, False), notify_fill(en, args, True)]
        self.found[key] = {"kind": kind, "important": NOTIFY_KINDS[kind] if important is None else important, "grace": grace,
                           "title": pair(words[0], words[2]), "text": pair(words[1], words[3]), "good": pair(words[4], words[5])}

    def tell(self, kind, code, *args):
        """Something that happened, told once."""
        words = NOTIFY_WORDS[code]
        self.events.append({"kind": kind, "title": [notify_fill(words[0], args, False), notify_fill(words[2], args, True)],
                            "text": [notify_fill(words[1], args, False), notify_fill(words[3], args, True)]})

    def cannot(self, key):
        self.unknown.add(key)

    def known(self, key):
        return not any(key == part or key.startswith(part + ".") for part in self.unknown)


def notify_hour(value):
    return time.strftime("%H:%M", time.localtime(value))


def notify_see_standby(conf, seen):
    """The main server, the reserve and the AI standby: what Warden already knows about them."""
    if conf["broken"]:
        seen.add("ready.config", "ready", "config")
        for key in ("main", "standby", "ready.item", "ready.witness"):
            seen.cannot(key)
        return
    status = reserve_status(conf)
    main, witness = status["main"], status["witness"]
    watched = witness["text"] if witness and witness.get("state") == "ok" else ""
    if main["state"] != "up":
        seen.cannot("main.dead")  # only a server that answers can be said to have silent services, or working ones
    if main["state"] == "unset":
        seen.cannot("main.down")
        seen.none["main"] = ["Intet holder øje med hovedserveren", "Nothing watches the main server"]
    elif main["state"] == "down":
        since = [f"Intet svar siden kl. {notify_hour(main['since'])}." if main["since"] else "Der kommer intet svar fra den.",
                 f"No answer since {notify_hour(main['since'])}." if main["since"] else "It gives no answer."]
        seen.add("main.down", "main", "main_down", [since[0] + (" " + watched if watched else ""), since[1]], grace=120)
    elif main["state"] == "unknown":
        seen.cannot("main.down")
        seen.add("main.unknown", "main", "main_unknown", grace=1800, important=False)
    elif main["dead_since"]:
        seen.add("main.dead", "main", "main_dead", notify_hour(main["dead_since"]))

    items = status["items"]
    running = [i["name"] for i in items if i["running"]]
    names = ", ".join(running)[:300]
    if any(i["running"] is None for i in items):
        seen.cannot("standby.runs")
        seen.cannot("standby.stalled")
        seen.cannot("standby.danger")
    if running:
        seen.cannot("main.dead")  # the answers may be the reserve's own
        seen.add("standby.runs", "standby", "standby_runs", names, grace=60)  # a takeover takes a while
        if status["danger"]:
            seen.add("standby.danger", "standby", "standby_danger", names, grace=60)
    elif status["active"] and seen.known("standby.stalled"):
        seen.cannot("standby.runs")
        seen.add("standby.stalled", "standby", "standby_stalled", grace=300)
    row = status["run"]
    if row and row.get("state") in ("failed", "interrupted") and number(row.get("started")) and notify_clock() - row["started"] < 86400:
        what = "takeover" if row.get("what") == "takeover" else "giveback"
        seen.add(f"standby.failed.{int(row['started'])}", "standby", what + "_failed", clean(row.get("error")) or "Se siden Reserve.")

    for item in items:
        key = "ready.item." + item["id"]
        if item["running"] is not False:
            seen.cannot(key)
            continue
        wrong = [p for p in item["problems"] if p["level"] in ("block", "warn") and p["code"] in NOTIFY_PROBLEMS]
        if not wrong:
            continue
        kept = item.get("copy") or {}
        hours = int(max(0, notify_clock() - kept["ok_at"]) // 3600) if kept.get("ok_at") else 0
        text = [" ".join(notify_fill(NOTIFY_PROBLEMS[p["code"]][i], [hours], bool(i)) for p in wrong) for i in (0, 1)]
        seen.add(key, "ready", "not_ready", item["name"], text, grace=900)
    if witness and witness.get("state") not in (None, "ok"):
        if witness["state"] in ("silent", "disagree", "config") or main["state"] in ("up", "down"):
            english = {"silent": "It is not answering, so it may not be watching.",
                       "disagree": "It does not agree with this machine about the main server.",
                       "config": "Its setup is not valid."}.get(witness["state"], "It cannot tell how the main server is doing.")
            seen.add("ready.witness", "ready", "witness", [witness["text"], english], grace=1800)


def notify_see_ai(seen):
    found = standby()
    if found is None:
        return False
    if not found.get("ok"):
        seen.cannot("standby.ai")
        seen.cannot("ready.ai")
    elif re.fullmatch(r"(?i)active|aktiv|overtaget|takeover|primary", str(found.get("mode") or "")):
        seen.add("standby.ai", "standby", "ai_runs")
        seen.cannot("ready.ai")
    elif found.get("ready") is False:
        seen.add("ready.ai", "ready", "ai_not_ready", grace=900)
    return True


def notify_busy_apps():
    if not os.path.isdir(os.path.join(STATE, "jobs")):
        return set()
    return {j.get("app") for j in all_jobs() if j.get("state") in ("queued", "running")}


def notify_see_apps(conf, seen):
    """What should be running: apps set to start by themselves, apps of several parts that nobody stopped, the services
    Warden shows, and machines that crashed. Stopped by hand is not "down"."""
    singles = [s for s in all_specs() if s.get("mode", "always") == "always" and isinstance(s.get("id"), str)]
    stacks = [r for r in stack_all() if not os.path.lexists(stack_file(r["id"], ".off"))]
    busy = notify_busy_apps()
    try:
        items = containers() if singles else []
        parts = stack_containers() if stacks else []
        if items is None:
            raise Refused("Docker er ikke installeret")
    except Refused:
        items = None
        if singles or stacks:
            seen.cannot("apps.app")
            seen.add("apps.docker", "apps", "docker", grace=600)
    if items is not None:
        for spec in singles:
            key = "apps.app." + spec["id"]
            if spec["id"] in busy:
                seen.cannot(key)
                continue
            c = next((c for c in items if c["name"] == spec["id"] and c["app"] == spec["id"]), None)
            # "docker stop" ends a program with 0, 137 or 143; anything else ended by itself
            if not c or c["state"] in ("restarting", "dead") or c["health"] == "unhealthy" or \
                    not c["running"] and c["exit_code"] not in (0, 137, 143):
                seen.add(key, "apps", "app_down", clean(spec.get("name"), 60) or spec["id"], grace=300)
        for record in stacks:
            key = "apps.app." + record["id"]
            if record["id"] in busy:
                seen.cannot(key)
            elif stack_state(record, parts) != "running":
                seen.add(key, "apps", "app_down", clean(record.get("name"), 60) or record["id"], grace=300)
    for unit, name, _ in configured(conf["raw"], "services"):
        active = unit_show(unit).get("ActiveState")
        if not active:
            seen.cannot("apps.unit." + unit)
        elif active == "failed":
            seen.add("apps.unit." + unit, "apps", "app_down", name, grace=300)
    machines = [r for r in vm_records() if r["autostart"]]
    if machines:
        states = vm_states()
        if states is None:
            seen.cannot("apps.vm")
        else:
            for record in machines:
                if states.get(vm_domain(record["id"])) == "crashed":
                    seen.add("apps.vm." + record["id"], "apps", "app_down", clean(record["name"], 60), grace=300)


def notify_app_name(app):
    app = str(app or "")
    if app.startswith("vm-"):
        return next((clean(r["name"], 60) for r in vm_records() if "vm-" + r["id"] == app), app[3:])
    record = (read_spec(app) or stack_read(app) or {}) if APP_ID.fullmatch(app) else {}
    return clean(record.get("name"), 60) or clean(app, 40)


def notify_see_care(seen, state):
    """How the automatic care of apps went. The newest word about each app counts."""
    settings = care_settings()
    if not care_enabled(settings):
        seen.drop.update(k for k in state["problems"] if k.startswith("care."))
        seen.none["care"] = ["Ingen apps passes automatisk", "No apps are cared for automatically"]
        return
    now_, newest = notify_clock(), {}
    for row in care_results():
        kind, app, at = row.get("kind"), row.get("app"), row.get("at")
        if app not in settings["apps"] or not number(at):
            continue
        if kind in ("backup", "update", "proof"):
            newest[(kind, app)] = row
        if at > state["care_at"] and (kind == "new-version" or kind == "update" and row.get("ok") is True):
            seen.tell("care", "care_new" if kind == "new-version" else "care_updated", notify_app_name(app))
            state["care_at"] = at
    for (kind, app), row in newest.items():
        # an update that was not made is only news while the nights keep saying so; the user may have done it by hand
        if row.get("ok") is not True and (kind != "update" or now_ - row["at"] < 3 * 86400):
            seen.add(f"care.{kind}.{app}", "care", "care_" + kind, notify_app_name(app), clean(row.get("text"), 300))
    seen.drop.update(k for k in state["problems"] if k.startswith("care.") and k != "care.late" and k.split(".", 2)[2] not in settings["apps"])
    last = care_state().get("last_night")
    try:
        late = (datetime.date.fromisoformat(care_due(settings["hour"])[1]) - datetime.date.fromisoformat(last)).days
    except (TypeError, ValueError):
        seen.cannot("care.late")
        return
    if late > NOTIFY_CARE_LATE:
        seen.add("care.late", "care", "care_late", grace=3600)


def notify_see_servers(seen, state, user):
    """The machines on the page Servere, as the web part last saw them. The main server and the witness have their own."""
    try:
        data = json.loads(notify_user_file(user, "servers-status.json") or "{}")
        rows = data["machines"] if data["watching"] is True else None
        at = data["at"]
    except (ValueError, TypeError, KeyError, RecursionError):
        rows = at = None
    if not isinstance(rows, list) or not number(at):
        seen.drop.update(k for k in state["problems"] if k.startswith("servers."))
        seen.none["servers"] = ["Der bliver ikke holdt øje på siden Servere", "Watching is off on the Servers page"]
        return
    known = [r for r in rows[:40] if isinstance(r, dict) and isinstance(r.get("id"), str) and NOTIFY_SERVER.fullmatch(r["id"])]
    seen.drop.update(k for k in state["problems"] if k.startswith("servers.") and k[8:] not in {r["id"] for r in known})
    if not -60 <= notify_clock() - at <= NOTIFY_SERVERS_STALE:
        seen.cannot("servers")
        seen.why["servers"] = ["Siden Servere har ikke set efter for nylig", "The Servers page has not looked recently"]
        return
    for row in known:
        key = "servers." + row["id"]
        if row.get("state") == "down":
            since = row["since"] if number(row.get("since")) and 0 < row["since"] <= notify_clock() else at
            seen.add(key, "servers", "server_down", clean(row.get("name"), 40) or "?", notify_hour(since), grace=60)
        elif row.get("state") not in ("up", "trouble"):
            seen.cannot(key)


def notify_see_power(seen, state):
    """A start after a stop nobody asked for, told once per start."""
    boot = read_text(BOOT_ID).strip().replace("-", "")
    before, state["boot_seen"] = state["boot_seen"], boot
    if not before or before == boot:
        return
    boots = events_boots(2)
    if not boots or boots[-1]["boot"] != boot or boots[-1]["ending"] == "unknown":
        seen.why["power"] = ["Det kan ikke læses, hvordan maskinen sidst blev slukket", "It cannot be read how the machine was last switched off"]
        seen.cannot("power")
    elif boots[-1]["ending"] == "unplanned":
        seen.tell("power", "power")


def notify_see_logins(seen, state, user):
    """Refused sign-ins, from the web part's own list of events."""
    text = notify_user_file(user, "timeline.jsonl", 2_000_000)
    if text is None:
        return  # no list yet: nobody has been refused
    now_, found, newest = notify_clock(), [], state["login_at"]
    for line in text.splitlines():
        if '"login_blocked"' not in line:
            continue
        try:
            row = json.loads(line)
            at, who = row["t"], row["a"][0]
            who = str(ipaddress.ip_address(who)) if who != "=outside" else ""
        except (ValueError, TypeError, KeyError, IndexError, RecursionError):
            continue
        if number(at) and state["login_at"] < at <= now_ + 60:
            newest = max(newest, at)
            found.append(who)
    if found and now_ - state["login_told"] >= NOTIFY_LOGIN_GAP:
        homes = list(dict.fromkeys(w for w in found if w))[:3]
        outside = "" in found
        seen.tell("login", "login", [", ".join(homes + ["en adresse udefra"] * outside), ", ".join(homes + ["an outside address"] * outside)])
        state["login_told"] = now_
    state["login_at"] = newest


def notify_see_disks(seen, state):
    """SMART, at most every half hour, and a sleeping disk is left asleep."""
    now_ = notify_clock()
    try:
        names = sorted(n for n in os.listdir(NOTIFY_SYS_BLOCK)
                       if DISK_KNAME.fullmatch(n) and read_text(os.path.join(NOTIFY_SYS_BLOCK, n, "size")).strip() not in ("", "0"))
    except OSError:
        seen.cannot("disks")
        return
    by_id, folder = {}, disk_dev("/dev/disk/by-id")
    for link in sorted(os.listdir(folder), key=lambda n: (next((i for i, p in enumerate(DISK_BYID_ORDER) if n.startswith(p)), 99), n)) \
            if os.path.isdir(folder) else []:
        if DISK_BYID.fullmatch(link):
            by_id.setdefault(os.path.basename(os.path.realpath(os.path.join(folder, link))), link)
    ask = now_ - state["smart_at"] >= NOTIFY_SMART_SECONDS or now_ < state["smart_at"]
    kept, until = {}, time.monotonic() + NOTIFY_LOOK_SECONDS / 2
    for kname in names:
        ident = by_id.get(kname, kname)
        row = state["smart"].get(ident)
        if time.monotonic() > until:  # one that hangs must not keep the look from ever ending
            row = row if isinstance(row, dict) else {"state": "unknown", "notes": [], "name": kname}
        elif ask or not isinstance(row, dict):
            health = disk_health(kname)
            if "smartmontools er ikke installeret" in health["notes"]:
                seen.cannot("disks")
                seen.why["disks"] = ["Værktøjet til at læse diskens helbred mangler", "The tool that reads disk health is missing"]
                return
            name = clean(read_text(os.path.join(NOTIFY_SYS_BLOCK, kname, "device/model")), 60) or kname
            if health["state"] in ("ok", "warn", "fail"):
                row = {"state": health["state"], "notes": health["notes"], "name": name}
            elif not isinstance(row, dict):  # asleep or silent and never heard from
                row = {"state": "unknown", "notes": [], "name": name}
            # otherwise what it said last still stands
        if row.get("state") == "unknown":
            seen.cannot("disks." + ident)
            seen.why["disks"] = ["Mindst én disk fortæller ikke, hvordan den har det", "At least one disk does not say how it is"]
        kept[ident] = row
        bad = [n for n in row.get("notes") or [] if n in NOTIFY_HEALTH]
        if row.get("state") == "fail" or bad:
            seen.add("disks." + ident, "disks", "disk_fail", row["name"],
                     [". ".join(n.rstrip(".") for n in bad) + ".", ". ".join(NOTIFY_HEALTH[n].rstrip(".") for n in bad) + "."]
                     if bad else ["Disken melder selv fejl.", "The disk itself reports that it is failing."])
        if "Disken er meget varm" in (row.get("notes") or []):
            seen.add("disks." + ident + ".hot", "disks", "disk_hot", row["name"], grace=1800, important=False)
    # a disk that was taken out is not "fine again": what was said about it is just forgotten
    seen.drop.update(k for k in state["problems"] if k.startswith("disks.") and
                     not any(k in ("disks." + i, "disks." + i + ".hot") for i in [*kept, *(by_id.get(n, n) for n in names)]))
    state["smart"] = kept
    if ask:
        state["smart_at"] = now_


def notify_mounts():
    """[(mount point, device)] of real drives, each device once."""
    found, devices = [], set()
    for line in read_text(NOTIFY_MOUNTS).splitlines():
        cols = line.split()
        if len(cols) < 3 or not cols[0].startswith("/dev/") or cols[0].startswith("/dev/loop") or cols[2] in ("squashfs", "iso9660", "udf"):
            continue
        point = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), cols[1])
        if cols[0] in devices or point.startswith(("/boot", "/var/lib/docker", "/snap")):
            continue
        devices.add(cols[0])
        found.append((point, cols[0]))
    return found


def notify_see_full(conf, seen, state):
    mounts = notify_mounts()
    if not mounts:
        seen.cannot("full")
        return
    for point, _ in mounts:
        key = "full." + point
        try:
            use = shutil.disk_usage(point)
        except OSError:
            seen.cannot(key)
            continue
        if use.used + use.free <= 0:
            continue
        percent = 100 * use.used / (use.used + use.free)
        places = [p for p in conf["places"] if path_inside(p["path"], point) and
                  not any(o != point and path_inside(o, point) and path_inside(p["path"], o) for o, _ in mounts)]
        least = max([p["min_free_gb"] for p in places] or [conf["min_free_gb"]])
        # once told, it has to get clearly better before it counts as good again
        loose = 2 if key in state["problems"] else 0
        if percent >= NOTIFY_FULL_PERCENT - loose or use.free / 1e9 < least * (1.1 if loose else 1) and percent >= 85 - loose:
            own = next((p for p in places if p["id"] != "system"), None)
            name = ["Systemdisken", "The system disk"] if point == "/" else clean(own["name"] if own else point, 80)
            seen.add(key, "full", "full", name, int(use.free / 1e9), int(percent), grace=600)
    seen.drop.update(k for k in state["problems"] if k.startswith("full.") and k[5:] not in [p for p, _ in mounts])


def notify_see_drives(conf, seen):
    """Drives in use: taken into use on the Drives page, or listed as a place in machine.json."""
    rows = conf["raw"].get("places")
    paths = [r["path"] for r in rows if isinstance(r, dict) and isinstance(r.get("path"), str)] if isinstance(rows, list) else []
    covered = []
    for name, uuid_ in disk_units()[0].items():
        point = os.path.join(DRIVES, name)
        if not any(path_inside(p, point) for p in paths):
            continue
        covered.append(point)
        if not os.path.exists(disk_dev("/dev/disk/by-uuid/" + uuid_)) or not os.path.ismount(point) or disk_dead(point):
            seen.add("drive." + name, "drive", "drive", name, grace=120)
    for row in conf["bad_places"]:
        if row["id"] and row["error"].startswith(("Drevet er ikke sat i", "Mappen findes ikke")) and \
                not any(path_inside(row["path"], p) for p in covered):
            seen.add("drive.place." + row["id"], "drive", "drive", row["name"] or row["id"], grace=120)


def notify_see_screen(seen, kiosk):
    if kiosk is None:
        seen.cannot("screen")
        seen.none["screen"] = ["Det vides ikke, hvilken side skærmen viser", "It is not known which page the screen shows"]
        return
    answers_ = notify_page_answers(kiosk.get("KIOSK_URL") or "")
    if answers_ is None:
        seen.cannot("screen")
        seen.none["screen"] = ["Skærmens side er ikke en web-adresse", "The screen's page is not a web address"]
    elif not answers_:
        seen.add("screen.page", "screen", "screen", grace=300)


def notify_see_jobs(conf, seen, state):
    """Warden's own jobs that failed since the messages were turned on (told once), and failed systemd units."""
    done = set(state["seen_jobs"])
    rows = all_jobs() if os.path.isdir(os.path.join(STATE, "jobs")) else []
    for job in rows:
        jid = job.get("id")
        if job.get("state") != "failed" or jid in done:
            continue
        done.add(jid)
        if number(job.get("t")) and job["t"] * 1000 >= state["epoch"] and notify_clock() - job["t"] < 2 * 86400:
            what = str(job.get("what") or "").removeprefix("stack-")
            words = NOTIFY_JOBS.get("restore" if what == "care-restore" else "vm" if what.startswith("vm-") else what) or NOTIFY_JOBS[""]
            name = notify_app_name(job.get("app"))
            seen.tell("jobs", "job", notify_fill(words[0], [name], False) + ": " + (clean(job.get("error")) or "ukendt fejl"),
                      notify_fill(words[1], [name], True) + ": see Kiosk Warden.")
    state["seen_jobs"] = sorted(done & {j.get("id") for j in rows})
    code, out = run(["systemctl", "list-units", "--state=failed", "--plain", "--no-legend", "--no-pager"], merge=False)
    if code:
        seen.cannot("jobs")
        return
    elsewhere = {u["unit"] for u in standby_units(conf["raw"])} | {u for u, _, _ in configured(conf["raw"], "services")} | \
        {r.get("test_unit") for r in conf["reserve"].values()}
    for line in out.splitlines():
        unit = next((w for w in line.split()[:2] if UNIT.fullmatch(w)), "")
        if unit and unit not in elsewhere and not unit.startswith(("kiosk-warden-job-", "kiosk-warden-reserve-", NOTIFY_UNIT)):
            seen.add("jobs.unit." + unit, "jobs", "unit", unit[:-len(".service")], grace=60)


def notify_look(conf, cfg, state, kiosk):
    """Everything, one part at a time: a part that breaks makes only its own things unknown. While a takeover or handback
    is under way only the main server and the reserve are looked at."""
    seen = NotifySeen()
    kinds = cfg["kinds"]
    record = reserve_record()
    moving = run_active(record) or queued(record["run"])
    until = time.monotonic() + NOTIFY_LOOK_SECONDS

    def part(prefixes, work, *args, always=False):
        if (moving or time.monotonic() > until) and not always:
            for prefix in prefixes:
                seen.cannot(prefix)
            return None
        try:
            return work(*args)
        except Exception:  # noqa: BLE001 - see above
            print(traceback.format_exc(), file=sys.stderr)
            for prefix in prefixes:
                seen.cannot(prefix)
            return None

    part(["main", "standby", "ready"], notify_see_standby, conf, seen, always=True)
    ai = part(["standby.ai", "ready.ai"], notify_see_ai, seen)
    if not conf["broken"] and not reserve_rows(conf) and not ai:
        for kind in ("standby", "ready"):
            seen.none[kind] = ["Ingen reserve sat op", "No standby is set up"]
    for kind, work, args in (("servers", notify_see_servers, (seen, state, cfg["user"])), ("apps", notify_see_apps, (conf, seen)),
                             ("care", notify_see_care, (seen, state)), ("power", notify_see_power, (seen, state)),
                             ("login", notify_see_logins, (seen, state, cfg["user"])),
                             ("full", notify_see_full, (conf, seen, state)), ("drive", notify_see_drives, (conf, seen)),
                             ("screen", notify_see_screen, (seen, kiosk)), ("jobs", notify_see_jobs, (conf, seen, state)),
                             ("disks", notify_see_disks, (seen, state))):  # last: asking slow disks may take the longest
        if kinds[kind]:
            part([kind], work, *args)
    # what happens while a kind is off is not told when it is turned on again
    if not kinds["care"]:
        state["care_at"] = notify_clock()
    if not kinds["login"]:
        state["login_at"] = notify_clock()
    if not kinds["power"]:
        state["boot_seen"] = read_text(BOOT_ID).strip().replace("-", "")
    return seen


# ------------------------------------------------------------ what to tell

def notify_event(state, key, kind, important, type_, title, text):
    state["outbox"].append({"key": key, "kind": kind, "important": important, "type": type_, "title": title, "text": text,
                            "at": notify_clock(), "tried": False})


def notify_is_quiet(quiet, when=None):
    if not quiet["on"] or quiet["from"] == quiet["to"]:
        return False
    at = time.strftime("%H:%M", time.localtime(notify_clock() if when is None else when))
    start, end = quiet["from"], quiet["to"]
    return start <= at < end if start < end else at >= start or at < end


def notify_update(state, cfg, seen):
    now_ = notify_clock()
    problems, recent = state["problems"], state["recent"]
    boot = read_text(BOOT_ID).strip()
    if state["checked"] and (now_ - state["checked"] > 600 or now_ < state["checked"]) or boot != state["boot"]:
        for row in problems.values():  # nobody looked in between, so "wrong for so long" cannot be said
            if not row.get("told"):
                row["first"] = now_
    state["boot"] = boot
    for key in [k for k, row in problems.items() if k in seen.drop or not cfg["kinds"].get(row.get("kind"))]:
        del problems[key]
    state["outbox"] = [e for e in state["outbox"] if cfg["kinds"].get(e.get("kind"))]
    for key, found in seen.found.items():
        if not cfg["kinds"][found["kind"]]:
            continue
        row = problems.get(key)
        if not row:
            old = recent.get(key) or {}
            flaps = old.get("flaps", 0) if now_ - old.get("cleared", 0) < NOTIFY_FLAP_SECONDS else 0
            row = problems[key] = {"first": now_, "told": 0, "reminded": 0, "flaps": flaps, "gone": 0}
        row.update({k: found[k] for k in ("kind", "important", "title", "text", "good")}, gone=0)
        # something that comes and goes has to stay longer each time before it is told again
        grace = min(max(found["grace"], 300) * 2 ** row["flaps"], 6 * 3600) if row["flaps"] else found["grace"]
        if not row["told"]:
            if now_ - row["first"] >= grace:
                notify_event(state, key, row["kind"], row["important"], "bad", row["title"], row["text"])
                row["told"] = now_
        elif found["good"][0] and now_ - row["told"] >= NOTIFY_REMIND[min(row["reminded"], len(NOTIFY_REMIND) - 1)]:
            state["outbox"] = [e for e in state["outbox"] if not (e["key"] == key and e["type"] == "still")]
            notify_event(state, key, row["kind"], row["important"], "still",
                         ["Stadig: " + row["title"][0], "Still: " + row["title"][1]], row["text"])
            row.update(told=now_, reminded=row["reminded"] + 1)
    for key in [k for k in problems if k not in seen.found]:
        row = problems[key]
        if not seen.known(key):
            row["gone"] = 0
            continue
        row["gone"] = row["gone"] or now_
        if now_ - row["gone"] < NOTIFY_CLEAR_SECONDS:
            continue
        del problems[key]
        if not row["told"]:
            continue
        recent[key] = {"cleared": now_, "flaps": min(row["flaps"] + 1, 8)}
        waiting = [e for e in state["outbox"] if e["key"] == key]
        # came and went in the quiet hours without ever being tried: there is nothing left to say
        if waiting and not row["important"] and not any(e["tried"] for e in waiting) and notify_is_quiet(cfg["quiet"]):
            state["outbox"] = [e for e in state["outbox"] if e["key"] != key]
        elif row["good"][0]:
            notify_event(state, key, row["kind"], row["important"], "good", row["good"], ["", ""])
    for event in seen.events:
        if cfg["kinds"][event["kind"]]:
            notify_event(state, "", event["kind"], NOTIFY_KINDS[event["kind"]], "event", event["title"], event["text"])
    state["recent"] = {k: v for k, v in recent.items() if now_ - v.get("cleared", 0) < NOTIFY_FLAP_SECONDS}
    state["outbox"] = [e for e in state["outbox"] if now_ - e.get("at", 0) < NOTIFY_OUTBOX_SECONDS][-NOTIFY_OUTBOX:]

    view = {}
    for kind in NOTIFY_KINDS:
        wrong = [row["title"] for row in problems.values() if row.get("kind") == kind]
        word = "off" if not cfg["kinds"][kind] else "bad" if wrong else "none" if kind in seen.none else \
            "unknown" if any(u == kind or u.startswith(kind + ".") for u in seen.unknown) else "ok"
        view[kind] = {"state": word, "problems": wrong[:8], "note": seen.none.get(kind) or seen.why.get(kind)}
    state["kinds"] = view


def notify_message(events, name, lang):
    """(title, text, high) for one message about all of them."""
    i = 1 if lang == "en" else 0
    now_ = notify_clock()
    events = sorted(events, key=lambda e: (not e["important"], e["at"]))
    high = any(e["important"] and e["type"] in ("bad", "still") for e in events)
    head = lambda e: ("OK: " if e["type"] == "good" else "") + e["title"][i]
    if len(events) == 1:
        one = events[0]
        text = one["text"][i] or head(one)
        if now_ - one["at"] > 600:
            text += f" ({'at' if i else 'kl.'} {notify_hour(one['at'])})"
        return f"{name}: {head(one)}"[:250], text[:1000], high
    lines, size = [], 0
    for event in events:
        when = f"{notify_hour(event['at'])} " if now_ - event["at"] > 600 else ""
        line = f"• {when}{head(event)}" + (f" - {event['text'][i]}" if event["text"][i] else "")
        line = line[:240]
        if size + len(line) > 930:
            break
        lines.append(line)
        size += len(line) + 1
    if len(lines) < len(events):
        more = len(events) - len(lines)
        lines.append(f"... {more} more. See Kiosk Warden." if i else f"... og {more} mere. Se Kiosk Warden.")
    title = f"{name}: {len(events)} " + ("messages" if i else "beskeder")
    return title, "\n".join(lines), high


def notify_deliver(cfg, state, name, lang):
    """One message with everything that may go now. True when the state changed."""
    now_ = notify_clock()
    quiet = notify_is_quiet(cfg["quiet"])
    send_ = state["send"]
    state["sent"] = [t for t in state["sent"] if number(t) and 0 <= now_ - t < 86400]
    full = len(state["sent"]) >= NOTIFY_DAY_LIMIT
    ready = [e for e in state["outbox"] if e["important"] or not (quiet or full)]
    if not ready or number(send_.get("next")) and now_ < send_["next"] <= now_ + 3600:
        return False
    title, text, high = notify_message(ready, name, lang)
    try:
        notify_send(cfg, title, text, high)
    except NotifyUnsent as exc:
        fails = send_.get("fails", 0) + 1
        for event in ready:
            event["tried"] = True
        state["send"] = {**send_, "fails": fails, "next": now_ + min(60 * 2 ** min(fails - 1, 10), 300), "error": exc.code,
                         "arg": exc.arg}
        return True
    state["outbox"] = [e for e in state["outbox"] if e not in ready]
    state["send"] = {"fails": 0, "next": 0, "error": "", "arg": "", "ok_at": now_, "title": title}
    state["sent"].append(now_)
    return True


# ------------------------------------------------------------ sending, over https only

def notify_usable(ip, public):
    try:
        found = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    found = getattr(found, "ipv4_mapped", None) or found
    if found.is_loopback or found.is_link_local or found.is_multicast or found.is_unspecified or found.is_reserved:
        return False
    return found.is_global or not public


def notify_literal(host):
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def notify_doh(host):
    """Asks a public DNS server over https (by its number, so no DNS is needed)."""
    for server in NOTIFY_DOH:
        connection = http.client.HTTPSConnection(server, 443, timeout=NOTIFY_SECONDS, context=ssl.create_default_context())
        try:
            connection.request("GET", "/dns-query?type=A&name=" + urllib.parse.quote(host), headers={"accept": "application/dns-json"})
            reply = connection.getresponse()
            data = json.loads(reply.read(65536)) if reply.status == 200 else {}
            found = [r["data"] for r in data.get("Answer") or [] if isinstance(r, dict) and r.get("type") == 1
                     and notify_usable(str(r.get("data")), True)]
            if found:
                return found
        except (OSError, ValueError, AttributeError, http.client.HTTPException, RecursionError):
            continue
        finally:
            connection.close()
    return []


def notify_addresses(host):
    """The addresses to try, never this machine itself."""
    try:
        found = list(dict.fromkeys(row[4][0] for row in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)))
    except (OSError, UnicodeError):
        # a name of the house's own is never asked about outside the house
        private = "." not in host or host.lower().endswith(NOTIFY_PRIVATE_NAMES) or notify_literal(host)
        found = [] if private else notify_doh(host)
        if not found:
            raise NotifyUnsent("dns") from None
    usable = [ip for ip in found if notify_usable(ip, False)]
    if not usable:
        raise NotifyUnsent("address")
    return sorted(usable, key=lambda ip: ":" in ip)[:4]


class NotifyConnection(http.client.HTTPSConnection):
    """https to an address that was looked at first, with the certificate checked against the name."""

    def __init__(self, host, port, ip):
        self.notify_context = ssl.create_default_context()
        super().__init__(host, port, timeout=NOTIFY_SECONDS, context=self.notify_context)
        self.notify_ip = ip

    def connect(self):
        raw = socket.create_connection((self.notify_ip, self.port), self.timeout)
        try:
            self.sock = self.notify_context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def notify_post(host, port, path, body, headers):
    """(status, answer). No proxy and no redirect."""
    for ip in notify_addresses(host):
        connection = NotifyConnection(host, port, ip)
        try:
            try:
                connection.connect()
            except ssl.SSLCertVerificationError:
                raise NotifyUnsent("cert") from None
            except (OSError, ValueError):
                continue  # nothing was sent: try the next address
            try:
                connection.request("POST", path, body=body, headers={"User-Agent": "kiosk-warden", "Connection": "close", **headers})
                reply = connection.getresponse()
                return reply.status, reply.read(4096)
            except (OSError, ValueError, http.client.HTTPException):
                raise NotifyUnsent("timeout") from None
        finally:
            connection.close()
    raise NotifyUnsent("connect")


def notify_send(cfg, title, text, high=False):
    if cfg["service"] == "pushover":
        keys = cfg["pushover"]
        body = urllib.parse.urlencode({"token": keys["token"], "user": keys["user"], "title": title, "message": text,
                                       "priority": 1 if high else 0}).encode()
        status, answer_ = notify_post(NOTIFY_PUSHOVER, 443, "/1/messages.json", body,
                                      {"Content-Type": "application/x-www-form-urlencoded"})
        try:
            data = json.loads(answer_)
            data = data if isinstance(data, dict) else {}
        except (ValueError, RecursionError):
            data = {}
        if status == 200 and data.get("status") == 1:
            return
        errors = " ".join(str(e) for e in data.get("errors") or [] if isinstance(e, str)).lower() \
            if isinstance(data.get("errors"), list) else ""
        if status == 429:
            raise NotifyUnsent("pushover_limit")
        if "token" in errors:
            raise NotifyUnsent("pushover_token")
        if "user" in errors and "valid" in errors:
            raise NotifyUnsent("pushover_user")
        if 400 <= status < 500:
            raise NotifyUnsent("pushover_refused")
        raise NotifyUnsent("status", str(status))
    keys = cfg["ntfy"]
    body = json.dumps({"topic": keys["topic"], "title": title, "message": text, "priority": 4 if high else 3}).encode()
    headers = {"Content-Type": "application/json"}
    if keys.get("token"):
        headers["Authorization"] = "Bearer " + keys["token"]
    status, _ = notify_post(keys["host"], keys.get("port") or 443, "/", body, headers)
    if status in (401, 403):
        raise NotifyUnsent("ntfy_auth")
    if status == 429:
        raise NotifyUnsent("ntfy_limit")
    if status != 200:
        raise NotifyUnsent("status", str(status))


# ------------------------------------------------------------ the commands

def notify_check(conf):
    cfg = notify_config()
    if not cfg["enabled"] or not notify_ready(cfg):
        return {"checked": False}
    with Lock("_notify-check", 0) as lock:
        if not lock.got:
            return {"checked": False, "busy": True}
        state = notify_load(cfg)
        kiosk = notify_kiosk_conf(cfg["user"])
        seen = notify_look(conf, cfg, state, kiosk)
        notify_update(state, cfg, seen)
        state["checked"] = notify_clock()
        notify_save(state)  # first: what is waiting must survive whatever happens while it is sent
        cfg = notify_config()  # it may have been turned off while we looked
        if cfg["enabled"] and cfg["epoch"] == state["epoch"] and notify_ready(cfg):
            name = clean((kiosk or {}).get("KIOSK_NAME"), 40) or "Kiosk Warden"
            lang = "en" if (kiosk or {}).get("UI_LANGUAGE") == "en" else "da"
            if notify_deliver(cfg, state, name, lang):
                notify_save(state)
    return {"checked": True, "waiting": len(state["outbox"])}


def notify_tail(value):
    return value[-4:] if isinstance(value, str) and len(value) >= 8 else ""


def notify_unit(ext):
    return os.path.join(NOTIFY_UNITS, NOTIFY_UNIT + ext)


def notify_reason(code, arg=""):
    return {"text": NOTIFY_SEND.get(code, ""), "arg": clean(str(arg), 10)} if code else None


def notify_status(conf):
    cfg = notify_config()
    state = notify_read_state()
    if state.get("epoch") != cfg["epoch"] or not cfg["enabled"]:
        state = {}
    send_ = state.get("send") if isinstance(state.get("send"), dict) else {}
    view = state.get("kinds") if isinstance(state.get("kinds"), dict) else {}
    pushover, ntfy = cfg["pushover"] or {}, cfg["ntfy"] or {}
    server = ntfy.get("host", "") + (f":{ntfy['port']}" if ntfy.get("port") not in (None, 443) else "")
    timer = os.path.exists(notify_unit(".timer")) and unit_show(NOTIFY_UNIT + ".timer").get("ActiveState") == "active"
    checked = state.get("checked") if number(state.get("checked")) else 0
    return {"enabled": cfg["enabled"], "service": cfg["service"], "timer": timer,
            "pushover": {"set": bool(cfg["pushover"]), "tail": notify_tail(pushover.get("user"))},
            "ntfy": {"set": bool(cfg["ntfy"]), "server": server, "tail": notify_tail(ntfy.get("topic")), "token": bool(ntfy.get("token"))},
            "quiet": cfg["quiet"],
            "kinds": [{"id": kind, "on": cfg["kinds"][kind], "important": important,
                       "state": (view.get(kind) or {}).get("state") if checked and cfg["kinds"][kind] else None,
                       "problems": (view.get(kind) or {}).get("problems") or [], "note": (view.get(kind) or {}).get("note")}
                      for kind, important in NOTIFY_KINDS.items()],
            "checked": int(checked) or None, # never looked counts from when it was turned on
            "stale": bool(cfg["enabled"] and (not timer or notify_clock() - (checked or cfg["epoch"] / 1000) > 600)),
            "waiting": len(state.get("outbox") or []), "sent_at": int(send_["ok_at"]) if number(send_.get("ok_at")) else None,
            "error": notify_reason(send_.get("error"), send_.get("arg")) if state.get("outbox") else None}


def notify_address(value):
    """{"host", "port", "topic"} of a topic name, or of https://server/topic."""
    value = value.strip()
    if NOTIFY_TOPIC.fullmatch(value):
        return {"host": NOTIFY_NTFY, "port": 443, "topic": value}
    if "://" not in value:
        value = "https://" + value
    if not value.lower().startswith("https://"):
        raise Refused(NOTIFY_E_HTTPS)
    try:
        parts = urllib.parse.urlsplit(value)
        host, port = parts.hostname or "", parts.port or 443
    except ValueError:
        raise Refused(NOTIFY_E_ADDRESS) from None
    topic = parts.path.strip("/")
    literal = notify_literal(host)
    if parts.username is not None or parts.password is not None or parts.query or parts.fragment or not 0 < port < 65536 or \
            not (literal and notify_usable(host, False) or not literal and NOTIFY_HOST.fullmatch(host)) or \
            host.lower() == "localhost" or host.lower().endswith(".localhost") or not NOTIFY_TOPIC.fullmatch(topic):
        raise Refused(NOTIFY_E_ADDRESS)
    return {"host": host.lower(), "port": port, "topic": topic}


def notify_apply(cfg, raw):
    """cfg with what the user sent; every field is checked."""
    if not isinstance(raw, dict) or set(raw) - {"enabled", "service", "pushover", "ntfy", "kinds", "quiet", "forget"}:
        raise Refused(NOTIFY_E_BAD)
    cfg = copy.deepcopy(cfg)
    flag = lambda value: value if isinstance(value, bool) else None
    text = lambda value: value.strip() if isinstance(value, str) and len(value) <= 300 else ""
    if "pushover" in raw:
        row = raw["pushover"]
        if not isinstance(row, dict) or set(row) - {"user", "token"}:
            raise Refused(NOTIFY_E_BAD)
        keys = dict(cfg["pushover"] or {})
        for field, why in (("user", NOTIFY_E_USER_KEY), ("token", NOTIFY_E_APP_KEY)):
            if text(row.get(field)):
                keys[field] = text(row[field])
            if not NOTIFY_PUSHOVER_KEY.fullmatch(keys.get(field) or ""):
                raise Refused(why)
        cfg["pushover"] = keys
    if "ntfy" in raw:
        row = raw["ntfy"]
        if not isinstance(row, dict) or set(row) - {"address", "token"}:
            raise Refused(NOTIFY_E_BAD)
        old = cfg["ntfy"] or {}
        address = notify_address(text(row.get("address"))) if text(row.get("address")) else \
            {k: old[k] for k in ("host", "port", "topic") if k in old}
        if not address:
            raise Refused(NOTIFY_E_ADDRESS)
        token = text(row.get("token"))
        if token and not NOTIFY_TOKEN.fullmatch(token):
            raise Refused(NOTIFY_E_TOKEN)
        # a saved token only ever goes to the server it was saved for
        same = address.get("host") == old.get("host") and address.get("port") == old.get("port")
        cfg["ntfy"] = {**address, "token": token or (old.get("token") or "" if same else "")}
    if "service" in raw:
        if raw["service"] not in ("pushover", "ntfy"):
            raise Refused(NOTIFY_E_BAD)
        cfg["service"] = raw["service"]
    if "kinds" in raw:
        row = raw["kinds"]
        if not isinstance(row, dict) or set(row) - set(NOTIFY_KINDS) or any(flag(v) is None for v in row.values()):
            raise Refused(NOTIFY_E_BAD)
        cfg["kinds"] = {**cfg["kinds"], **row}
    if "quiet" in raw:
        row = raw["quiet"]
        if not isinstance(row, dict) or set(row) - {"on", "from", "to"} or "on" in row and flag(row["on"]) is None:
            raise Refused(NOTIFY_E_BAD)
        if any(not isinstance(row[k], str) or not NOTIFY_CLOCK.fullmatch(row[k]) for k in ("from", "to") if k in row):
            raise Refused(NOTIFY_E_CLOCK)
        cfg["quiet"] = {**cfg["quiet"], **row}
    if "forget" in raw:
        if raw["forget"] not in ("pushover", "ntfy"):
            raise Refused(NOTIFY_E_BAD)
        cfg[raw["forget"]] = None
        if cfg["service"] == raw["forget"]:
            cfg.update(service="", enabled=False)
    if "enabled" in raw:
        if flag(raw["enabled"]) is None:
            raise Refused(NOTIFY_E_BAD)
        cfg["enabled"] = raw["enabled"]
    if cfg["enabled"] and not notify_ready(cfg):
        raise Refused(NOTIFY_E_KEYS)
    return cfg


def notify_timer_on(conf):
    record = reserve_record()
    if run_active(record) or queued(record["run"]) or any(runs for _, runs in item_states(reserve_rows(conf))):
        raise Refused(NOTIFY_E_BUSY)
    units = {".service": "[Unit]\nDescription=Kiosk Warden: phone messages, one look\n\n"
                         f"[Service]\nType=oneshot\nExecStart={HELPER} notify check\n"
                         "Nice=10\nIOSchedulingClass=idle\nMemoryMax=160M\nOOMScoreAdjust=500\nTimeoutStartSec=180\n"
                         "StandardOutput=null\nLogLevelMax=notice\n",  # once a minute: only trouble goes to the journal
             ".timer": "[Unit]\nDescription=Kiosk Warden: phone messages, every minute\n\n"
                       "[Timer]\nOnBootSec=2min\nOnUnitActiveSec=60\nAccuracySec=10\n\n[Install]\nWantedBy=timers.target\n"}
    try:
        for ext, body in units.items():
            atomic_write(notify_unit(ext), body, 0o644)
            os.chmod(notify_unit(ext), 0o644)
    except OSError:
        notify_timer_off()
        raise Refused(NOTIFY_E_TIMER) from None
    run(["systemctl", "daemon-reload"], timeout=60)
    code, _ = run(["systemctl", "enable", "--now", NOTIFY_UNIT + ".timer"], timeout=60)
    if code:
        notify_timer_off()
        raise Refused(NOTIFY_E_TIMER)


def notify_timer_off():
    if not any(os.path.lexists(notify_unit(ext)) for ext in (".timer", ".service")):
        return
    run(["systemctl", "disable", "--now", NOTIFY_UNIT + ".timer"], timeout=60)
    for ext in (".timer", ".service"):
        with contextlib.suppress(FileNotFoundError):
            os.unlink(notify_unit(ext))
    run(["systemctl", "daemon-reload"], timeout=60)


def notify_set(conf, raw):
    with Lock("_notify-conf", 10) as lock:
        if not lock.got:
            raise Refused("Prøv igen om lidt.")
        old = notify_config()
        cfg = notify_apply(old, raw)
        user = os.environ.get("SUDO_USER", "")
        if NOTIFY_USER.fullmatch(user) and user != "root":
            cfg["user"] = user
        if cfg["enabled"] and not old["enabled"]:
            cfg["epoch"] = int(notify_clock() * 1000)  # a new start: nothing old is sent
        if cfg["enabled"] and not (old["enabled"] and os.path.exists(notify_unit(".timer"))):
            notify_timer_on(conf)
        atomic_write(os.path.join(state_dir("notify"), "config.json"), json.dumps(cfg) + "\n")
        if not cfg["enabled"]:
            notify_timer_off()
    return notify_status(conf)


def notify_test():
    cfg = notify_config()
    if not notify_ready(cfg):
        raise Refused(NOTIFY_E_KEYS)
    stamp_ = os.path.join(state_dir("notify"), "test.at")
    last = read_text(stamp_).strip()
    if last.isdigit() and 0 <= notify_clock() - int(last) < NOTIFY_TEST_GAP:
        raise Refused(NOTIFY_E_WAIT)
    atomic_write(stamp_, str(int(notify_clock())))
    user = os.environ.get("SUDO_USER", "")
    kiosk = notify_kiosk_conf(user if NOTIFY_USER.fullmatch(user) and user != "root" else cfg["user"]) or {}
    name = clean(kiosk.get("KIOSK_NAME"), 40) or "Kiosk Warden"
    english = kiosk.get("UI_LANGUAGE") == "en"
    try:
        notify_send(cfg, f"{name}: " + ("test" if english else "prøve"),
                    "It works. This is what a message from Kiosk Warden looks like." if english else
                    "Det virker. Sådan ser en besked fra Kiosk Warden ud.")
    except NotifyUnsent as exc:
        return {"sent": False, **notify_reason(exc.code, exc.arg)}
    return {"sent": True, "text": NOTIFY_SENT[cfg["service"]], "arg": ""}


def notify_command(conf, args):
    if args == ["notify", "status"]:
        return notify_status(conf)
    if args == ["notify", "set"]:
        return notify_set(conf, read_stdin())
    if args == ["notify", "test"]:
        return notify_test()
    if args == ["notify", "check"]:
        return notify_check(conf)
    raise Refused("Ukendt handling")


HANDLERS["notify"] = notify_command
