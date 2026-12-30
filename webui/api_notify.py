"""Phone messages: checks the shape of what the browser sends; the helper decides. Keys go to the helper on standard input
and never come back."""
import machine

BAD = "Indstillingerne kunne ikke læses."
FIELDS = {"enabled", "service", "pushover", "ntfy", "kinds", "quiet", "forget"}


def _small(value):
    """True for what a setting can be: a switch, a short text, or one level of those."""
    fine = lambda v: isinstance(v, bool) or isinstance(v, str) and len(v) <= 300
    if isinstance(value, dict):
        return len(value) <= 20 and all(isinstance(k, str) and fine(v) for k, v in value.items())
    return fine(value)


def get_status(_query):
    return machine.helper(["notify", "status"], timeout=30), 200


def save(req):
    spec = req.get("spec")
    if not isinstance(spec, dict) or not spec or set(spec) - FIELDS or not all(_small(v) for v in spec.values()):
        return {"ok": False, "error": BAD}, 400
    return machine.helper(["notify", "set"], spec, timeout=90), 200


def test(_req):
    return machine.helper(["notify", "test"], timeout=90), 200


GET = {"/api/notify/status": get_status}
ACTIONS = {("notify", "set"): save, ("notify", "test"): test}

EN = {
    # what the helper refuses with
    BAD: "The settings could not be read.",
    "Indsæt først nøglerne til den tjeneste, du har valgt, og tryk Gem.": "First paste the keys for the service you picked, and press Save.",
    "Brugernøglen skal være de 30 tegn, der står på pushover.net.": "The user key must be the 30 characters shown on pushover.net.",
    "Programnøglen (API Token) skal være 30 tegn fra pushover.net.": "The API token must be 30 characters from pushover.net.",
    "Adressen til ntfy er ikke gyldig. Skriv et emnenavn eller https://server/emnenavn.":
        "The ntfy address is not valid. Write a topic name or https://server/topic.",
    "Adressen til ntfy skal begynde med https://": "The ntfy address must begin with https://",
    "Adgangsnøglen til ntfy er ikke gyldig.": "The ntfy access token is not valid.",
    "Skriv klokkeslæt som 22:00.": "Write times like 22:00.",
    "Reserven er i gang. Slå beskeder til, når den er stoppet igen.": "The standby is running. Turn messages on when it is stopped again.",
    "Den faste kontrol kunne ikke sættes i gang på maskinen.": "The regular check could not be started on the machine.",
    "Vent et øjeblik, før du sender en prøve igen.": "Wait a moment before sending another test.",
    "Prøv igen om lidt.": "Try again in a moment.",
    "Serverdelen er ikke sat op endnu.": "The server part is not set up yet.",
    # why a message did not leave, and what a test says
    "Adressen kunne ikke slås op. Er internettet væk?": "The address could not be looked up. Is the internet down?",
    "Der er ikke forbindelse til tjenesten. Er internettet væk?": "There is no connection to the service. Is the internet down?",
    "Tjenestens sikkerhedsbevis kan ikke godkendes, så intet er sendt.": "The service's certificate cannot be verified, so nothing was sent.",
    "Tjenesten svarede ikke i tide.": "The service did not answer in time.",
    "Adressen peger på denne maskine eller et forbudt sted, så intet er sendt.":
        "The address points to this machine or a forbidden place, so nothing was sent.",
    "Pushover kender ikke brugernøglen.": "Pushover does not know the user key.",
    "Pushover kender ikke programnøglen (API Token).": "Pushover does not know the API token.",
    "Pushovers grænse for antal beskeder er nået.": "Pushover's message limit has been reached.",
    "Pushover afviste beskeden. Se, at telefonen er sat op i Pushover-appen.":
        "Pushover refused the message. Check that the phone is set up in the Pushover app.",
    "ntfy-serveren afviste: adgangsnøglen er forkert eller mangler.": "The ntfy server refused: the access token is wrong or missing.",
    "ntfy-serveren har fået for mange beskeder. Prøv senere.": "The ntfy server has had too many messages. Try later.",
    "Tjenesten svarede med fejl nummer {0}.": "The service answered with error number {0}.",
    "Pushover har taget imod beskeden. Se efter på telefonen.": "Pushover has accepted the message. Look at your phone.",
    "ntfy har taget imod beskeden. Kommer den ikke, så se, at telefonen følger det samme emnenavn.":
        "ntfy has accepted the message. If it does not arrive, check that the phone follows the same topic name.",
}
