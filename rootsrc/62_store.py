# The app store: one fixed release of CasaOS-AppStore (Apache-2.0), checked against its SHA-256 before anything in it is
# read. "store refresh" (a job) turns it into an index, one recipe per app and small icons under /var/lib/kiosk-warden-store:
# root's folder, readable by all. Every recipe goes through the same check as a pasted compose file when it is installed.
STORE = "/var/lib/kiosk-warden-store"
STORE_TAG = "v2.0.29"
STORE_SHA256 = "ad0f45a97474ce2237fdf357db4a10bbe2872f1e8b77f6729e230bfe2dae6592"
STORE_URL = f"https://github.com/IceWhaleTech/CasaOS-AppStore/releases/download/{STORE_TAG}/main.zip"
STORE_ZIP_BYTES = 20_000_000
STORE_UNPACKED_BYTES = 150_000_000
STORE_ICON_BYTES = 300_000
STORE_ICON_HOSTS = ("cdn.jsdelivr.net", "raw.githubusercontent.com", "icon.casaos.io")
STORE_MEMBER = re.compile(r"(?:[^/]{1,100}/){0,12}Apps/([A-Za-z0-9][A-Za-z0-9_.-]{0,60})/docker-compose\.yml")
STORE_ICON_TYPES = {"png": "image/png", "svg": "image/svg+xml", "webp": "image/webp"}


def store_current():
    return os.path.join(STORE, "current")


def store_index():
    data = trusted_json(os.path.join(store_current(), "index.json"))
    return data if isinstance(data.get("apps"), list) else {}


def store_versions():
    return {a["id"]: a["sha"] for a in store_index().get("apps", [])}


def store_recipe(sid):
    if not isinstance(sid, str) or not APP_ID.fullmatch(sid):
        raise Refused("Appen findes ikke i butikken")
    data = trusted_json(os.path.join(store_current(), "recipes", f"{sid}.json"))
    if data.get("id") != sid or not isinstance(data.get("source"), str):
        raise Refused("Appen findes ikke i butikken. Hent butikken igen.")
    return data


def store_hoist(text):
    """Compose keeps only top level x- keys in its JSON. The store's descriptions of ports, folders and settings sit under
    each service, so they are copied to "x-kw-svc-<name>". Where the layout is not the expected one, nothing is added."""
    lines, extra = text.split("\n"), []
    section, service_indent, key_indent, service = "", None, None, ""
    for number_, line in enumerate(lines):
        bare = line.strip()
        if not bare or bare.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent == 0:
            section, service_indent = bare.split(":")[0], None
            continue
        if section != "services":
            continue
        if service_indent is None:
            service_indent = indent
        if indent == service_indent:
            service, key_indent = bare.rstrip(":"), None
            continue
        if key_indent is None:
            key_indent = indent
        if indent == key_indent and bare == "x-casaos:" and STACK_SERVICE_NAME.fullmatch(service):
            block = []
            for following in lines[number_ + 1:]:
                if following.strip() and len(following) - len(following.lstrip(" ")) <= key_indent:
                    break
                block.append(following[key_indent:])
            if any(b.strip() for b in block):
                extra += [f"x-kw-svc-{service}:", *block]
    return text if not extra else text.rstrip("\n") + "\n" + "\n".join(extra).rstrip("\n") + "\n"


def store_download(job):
    """The release's zip in a file of our own; refused unless it is exactly the one this version of the helper expects."""
    path = os.path.join(state_dir("tmp"), f"store-{secrets.token_hex(6)}.zip")
    digest, size = hashlib.sha256(), 0
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as out:
            try:
                with urllib.request.urlopen(STORE_URL, timeout=60) as reply:
                    while True:
                        part = reply.read(65536)
                        if not part:
                            break
                        size += len(part)
                        if size > STORE_ZIP_BYTES:
                            raise Refused("Butikkens fil er større end ventet")
                        digest.update(part)
                        out.write(part)
            except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError) as exc:
                job.say(f"Hentningen fejlede: {clean(exc)}")
                raise Refused("Butikken kunne ikke hentes. Tjek internetforbindelsen, og prøv igen.") from None
        if digest.hexdigest() != STORE_SHA256:
            raise Refused("Butikkens fil passer ikke med den forventede kontrolsum. Den bruges ikke.")
    except BaseException:
        if os.path.lexists(path):
            os.unlink(path)
        raise
    return path


def store_sources(path):
    """{folder name: compose text} read straight from the zip; nothing is unpacked to disk."""
    out = {}
    try:
        with zipfile.ZipFile(path) as archive:
            rows = archive.infolist()
            if len(rows) > 5000 or sum(r.file_size for r in rows) > STORE_UNPACKED_BYTES:
                raise Refused("Butikkens fil har uventet meget indhold")
            for row in rows:
                found = STORE_MEMBER.fullmatch(row.filename)
                if not found or row.file_size > 250_000:
                    continue
                with archive.open(row) as fh:
                    body = fh.read(250_001)
                if len(body) <= 250_000:
                    out[found[1]] = body.decode("utf-8", "replace")
    except (zipfile.BadZipFile, zlib.error, EOFError):
        raise Refused("Butikkens fil er beskadiget") from None
    return out


def store_id(folder, taken):
    base = re.sub(r"[^a-z0-9]+", "-", folder.lower()).strip("-")[:28] or "app"
    base = base if APP_ID.fullmatch(base) else f"app-{base}"[:28]
    sid, number_ = base, 2
    while sid in taken or sid in STACK_TAKEN_IDS:
        sid, number_ = f"{base}-{number_}", number_ + 1
    return sid


def store_entry(conf, sid, folder, text, total_mb):
    """(index row, recipe) of one app, or None when it is not for this kind of machine."""
    source = store_hoist(text)
    try:
        project, _ = stack_config(source, stack_values(sid, {}, False), {})
    except Refused:
        if source == text:
            raise
        source = text
        project, _ = stack_config(source, stack_values(sid, {}, False), {})
    meta = project.get("x-casaos") if isinstance(project.get("x-casaos"), dict) else {}
    arches = meta.get("architectures")
    if isinstance(arches, list) and arches and "amd64" not in arches:
        return None
    name_line = re.search(r"^name:[ \t]*['\"]?([A-Za-z0-9_.-]{1,60})", text, re.M)
    compose_name = name_line[1] if name_line else ""
    main = stack_main(project, {})
    plan = stack_analyse(conf, project, {
        "id": sid, "place": conf["places"][0], "aliases": {sid, "kwcheck", compose_name.lower(), folder.lower(), main.lower()},
        "env": None, "ports": {}, "folders": {}, "memory_mb": None, "total_mb": total_mb, "meta": None})
    asks = plan["asks"]
    web = plan["web"]
    if web and plan["services"][plan["main"]].get("network_mode") == "host" and web["port"] in STACK_RESERVED_PORTS:
        who = STACK_RESERVED_PORTS[web["port"]]
        stack_ask(asks, "block", "hostport", f"Appen skal bruge porten {web['port']}, som er reserveret til {who}.",
                  f"The app needs port {web['port']}, which is reserved.")
    name = stack_local(meta.get("title"))[:60] or folder
    name = "".join(c for c in name if c.isprintable()).strip() or folder
    category = meta.get("category") if isinstance(meta.get("category"), str) else ""
    row = {"id": sid, "name": name, "tagline": stack_local(meta.get("tagline"))[:200], "category": clean(category, 40),
           "version": clean(str(meta.get("version") or ""), 40), "level": stack_level(asks),
           "reasons": [{"text": a["text"], "en": a["en"]} for a in asks if a["level"] == stack_level(asks) != "ok"][:4],
           "wants_mb": store_wants(project), "web_port": web["port"] if web else None,
           "sha": hashlib.sha256(text.encode()).hexdigest()[:16], "icon": ""}
    recipe = {"id": sid, "dir": folder, "compose_name": compose_name, "name": name, "version": row["version"], "sha": row["sha"],
              "source": source, "icon_url": meta.get("icon") if isinstance(meta.get("icon"), str) else "", "icon_data": ""}
    return row, recipe


def store_wants(project):
    """MB the recipe says it needs (its reservations); 0 when it does not say. The limits are far more generous."""
    total = 0
    for service in project["services"].values():
        deploy = service.get("deploy") if isinstance(service.get("deploy"), dict) else {}
        reserved = ((deploy.get("resources") or {}).get("reservations") or {}).get("memory")
        total += (stack_bytes(reserved) or 0) // 1024 ** 2
    return total


def store_icon_kind(body):
    """png, webp or svg by what the file holds; the name it came under says nothing."""
    if body.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if body[:4] == b"RIFF" and body[8:12] == b"WEBP":
        return "webp"
    head = body[:2000].lstrip(b"\xef\xbb\xbf \t\r\n")
    if head.startswith((b"<svg", b"<?xml", b"<!--", b"<!DOCTYPE svg")) and b"<svg" in body[:4000]:
        return "svg"
    return None


def store_icon_url(url):
    """The address to fetch, pinned to the release where it points at the store itself; None for any other host."""
    if not isinstance(url, str) or len(url) > 300 or not re.fullmatch(r"https://[A-Za-z0-9.-]+/[A-Za-z0-9._~@/%+-]*", url):
        return None
    if url.split("/")[2] not in STORE_ICON_HOSTS:
        return None
    # The store's own icons come from GitHub at the pinned release (the CDN refuses a repository this big).
    for own in ("https://cdn.jsdelivr.net/gh/IceWhaleTech/CasaOS-AppStore@main/",
                "https://raw.githubusercontent.com/IceWhaleTech/CasaOS-AppStore/main/"):
        if url.startswith(own):
            return f"https://raw.githubusercontent.com/IceWhaleTech/CasaOS-AppStore/{STORE_TAG}/{url[len(own):]}"
    return url


def store_fetch_icon(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as reply:
            body = reply.read(STORE_ICON_BYTES + 1)
    except (OSError, ValueError, http.client.HTTPException):
        return None
    return body if len(body) <= STORE_ICON_BYTES else None


def store_icons(rows, recipes, folder, job):
    """Fetches the icons, a few at a time; an app without one is simply shown without."""
    todo = [(sid, url) for sid in recipes for url in [store_icon_url(recipes[sid]["icon_url"])] if url]
    found, guard = {}, threading.Lock()
    until = time.monotonic() + 600

    def work():
        while time.monotonic() < until:
            with guard:
                if not todo:
                    return
                sid, url = todo.pop()
            body = store_fetch_icon(url)
            kind = store_icon_kind(body) if body else None
            if kind:
                found[sid] = (kind, body)

    threads = [threading.Thread(target=work, daemon=True) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(620)
    for row in rows:
        kind, body = found.get(row["id"], (None, None))
        if kind:
            row["icon"] = f"{row['id']}.{kind}"
            store_write(os.path.join(folder, "icons", row["icon"]), body)
            recipes[row["id"]]["icon_data"] = f"data:{STORE_ICON_TYPES[kind]};base64,{base64.b64encode(body).decode()}"
    job.say(f"{len(found)} ikoner hentet")


def store_write(path, body):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, "wb") as fh:
        fh.write(body)
        os.fchmod(fh.fileno(), 0o644)  # the helper's umask would hide it from the web page


def store_folder(path):
    os.makedirs(path, mode=0o755, exist_ok=True)
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != ROOT_UID:
        raise Refused(f"{path} er ikke en mappe, der tilhører root")
    os.chmod(path, 0o755)


def store_switch(name):
    """Makes <name> the store in use, in one step, and removes the others (also what a power cut left)."""
    link = os.path.join(STORE, ".next")
    if os.path.lexists(link):
        os.unlink(link)
    os.symlink(name, link)
    os.replace(link, store_current())
    for other in os.listdir(STORE):
        if other.startswith("v-") and other != name:
            shutil.rmtree(os.path.join(STORE, other), ignore_errors=True)


def store_work_refresh(conf, job, _spec):
    if docker("compose", "version", timeout=30, merge=False)[0]:
        raise Refused(STACK_NO_COMPOSE)
    store_folder(STORE)
    if free_gb(STORE) < 0.3:
        raise Refused("Der er ikke plads nok til butikken på systemdisken")
    job.step("Henter butikken")
    archive = store_download(job)
    try:
        sources = store_sources(archive)
    finally:
        os.unlink(archive)
    if not sources:
        raise Refused("Butikkens fil indeholder ingen apps")
    name = f"v-{secrets.token_hex(6)}"
    folder = os.path.join(STORE, name)
    try:
        for sub in ("", "recipes", "icons"):
            store_folder(os.path.join(folder, sub))
        memory = budget_meminfo()
        rows, recipes, failed = [], {}, 0
        for number_, app in enumerate(sorted(sources, key=str.lower)):
            if not number_ % 20:
                job.step(f"Gennemgår apps ({number_} af {len(sources)})")
            try:
                found = store_entry(conf, store_id(app, recipes), app, sources[app], memory[0] if memory else 8192)
            except Exception as exc:  # one odd recipe must not take the whole store with it
                job.say(f"{app} springes over: {clean(exc)}")
                failed += 1
                continue
            if found:
                rows.append(found[0])
                recipes[found[0]["id"]] = found[1]
        if not rows or failed > len(sources) // 2:
            raise Refused("Butikken kunne ikke læses. Den gamle bruges stadig. Se jobbets log.")
        job.step("Henter ikoner")
        store_icons(rows, recipes, folder, job)
        for sid, recipe in recipes.items():
            store_write(os.path.join(folder, "recipes", f"{sid}.json"), json.dumps(recipe, ensure_ascii=False).encode())
        index = {"release": STORE_TAG, "refreshed": int(time.time()), "skipped": failed, "apps": rows}
        store_write(os.path.join(folder, "index.json"), json.dumps(index, ensure_ascii=False).encode())
        os.sync()
        store_switch(name)
    except OSError as exc:
        shutil.rmtree(folder, ignore_errors=True)
        if exc.errno == errno.ENOSPC:
            raise Refused("Disken er fuld. Den gamle butik bruges stadig.") from None
        raise
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    job.say(f"{len(rows)} apps er klar")


def store_list(conf):
    index = store_index()
    installed = {r["store_id"] for r in stack_all() if r.get("store_id")}
    busy = next((j["id"] for j in (all_jobs() if os.path.isdir(os.path.join(STATE, "jobs")) else [])
                 if j.get("app") == "store" and j.get("state") in ("queued", "running")), None)
    return {"fetched": bool(index), "release": index.get("release", ""), "wanted": STORE_TAG,
            "refreshed": index.get("refreshed"), "job": busy,
            "apps": [{**{k: row.get(k) for k in ("id", "name", "tagline", "category", "version", "level", "reasons",
                                                 "wants_mb", "web_port", "icon")}, "installed": row["id"] in installed}
                     for row in index.get("apps", [])]}


def store_command(conf, args):
    if args == ["store", "list"]:
        return store_list(conf)
    if args == ["store", "refresh"]:
        if docker("compose", "version", timeout=30, merge=False)[0]:
            raise Refused(STACK_NO_COMPOSE)
        return queue_job(conf, "store", "store-refresh")
    if len(args) == 3 and args[1] == "get":
        recipe = store_recipe(args[2])
        return stack_describe(conf, {"store_id": recipe["id"]})
    raise Refused("Ukendt handling")


HANDLERS["store"] = store_command
WORK["store-refresh"] = store_work_refresh
