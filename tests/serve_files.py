#!/usr/bin/env python3
"""Kiosk Warden with fake_machine and real files, for looking at and clicking through the Files page.

  proeverum start <name> --in <repo> --env FAKE_FILES_ROOT=/some/empty/folder -- 'python3 -B tests/serve_files.py serve'

The "files" commands are answered by the helper's own file code (rootsrc/66_files.py) working on example folders in
FAKE_FILES_ROOT; shares and disks are made-up answers; everything else is fake_machine. Login admin / test1234.

FAKE_FILES_ROOT/control.json changes what the machine does, at any time:
  {"helper": "missing" | "old" | "dead", "list_delay": 3, "copy_delay": 0.4, "upload_delay": 0.1, "fail_copy": true,
   "empty_shares": true}

Only example data; nothing here touches a real machine.
"""
import errno
import importlib.util
import json
import os
import pathlib
import signal
import struct
import subprocess
import sys
import time
import zlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fake_machine  # noqa: E402


def base():
    return pathlib.Path(os.path.realpath(os.environ["FAKE_FILES_ROOT"]))


def control():
    try:
        return json.loads((base() / "control.json").read_text())
    except (OSError, ValueError):
        return {}


SHARES = (("Familie", False), ("Film", False), ("Time Machine", True))


def helper_module():
    spec = importlib.util.spec_from_file_location("kw_files_helper", os.environ["FAKE_FILES_HELPER"])
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    t = base()
    settings = {"STATE": str(t / "state"), "DATA": str(t / "data"), "APPS": str(t / "etc" / "apps"), "ROOT_UID": os.getuid(),
                "CONFIG": str(t / "etc" / "machine.json"), "STANDBY": str(t / "etc" / "standby.json"),
                "RESERVE_ROOT": str(t / "reserve"), "RESERVE_OPEN": str(t / "reserve" / "kiosk"),
                "ZIGBEE_ROOT": str(t / "zigbee"), "DRIVES": str(t / "drev"), "HELPER": os.path.abspath(__file__)}
    for name, value in settings.items():
        setattr(m, name, value)
    m.containers = lambda: None
    m.file_identity = lambda: (os.getuid(), os.getgid())
    m.file_drop = lambda identity=None: os.umask(0o007)  # the room may run as one user; nothing to give up
    shares = [] if control().get("empty_shares") else [
        {"name": n, "path": str(t / "reserve" / "kiosk" / "delt" / n), "folder": "delt/" + n, "time_machine": tm}
        for n, tm in SHARES]
    m.share_folders = lambda conf: list(shares)
    m.share_uses = lambda conf, path: [s["name"] for s in shares if m.path_inside(s["path"], path)]

    def run(args, timeout=20, merge=True, log=None):
        if args[:1] == ["systemd-run"]:
            jid = args[-1]
            done = subprocess.Popen([sys.executable, "-B", os.path.abspath(__file__), "job", jid], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            (t / f"pid-{jid}").write_text(str(done.pid))
        elif args[:2] == ["systemctl", "stop"]:
            jid = args[2].removeprefix("kiosk-warden-job-").removesuffix(".service")
            try:
                os.killpg(int((t / f"pid-{jid}").read_text()), signal.SIGKILL)
            except (OSError, ValueError):
                pass
        return 0, ""

    m.run = run
    return m


def files_command(args):
    m = helper_module()
    if args[0] == "job":
        how = control()
        copy = m.file_copy_data

        def slow(sfd, sname, dfd, dname, state):
            time.sleep(float(how.get("copy_delay", 0)))
            if how.get("fail_copy") and sname.startswith("Forsikring"):
                raise OSError(errno.ENOSPC, "full")
            return copy(sfd, sname, dfd, dname, state)

        m.file_copy_data = slow
        m.FILE_CHUNK = 64 * 1024
    elif args[:2] == ["files", "upload"] and control().get("upload_delay"):
        write, pause = m.file_write, float(control()["upload_delay"])
        m.file_write = lambda fd, data: (time.sleep(pause), write(fd, data))[1]
        m.FILE_CHUNK = 64 * 1024
    try:
        reply = m.answer(args)
    except m.Refused as exc:
        reply = {"ok": False, "error": str(exc)}
        print(json.dumps(reply, ensure_ascii=False), flush=True)
        return 3
    if reply is not None:
        print(json.dumps({"ok": True, **reply}, ensure_ascii=False), flush=True)
    return 0


def share_status():
    t = base()
    rows = []
    for name, tm in SHARES:
        rows.append({"name": name, "place": "data", "folder": "delt/" + name, "state": "ok", "why": "", "time_machine": tm,
                     "path": str(t / "reserve" / "kiosk" / "delt" / name)})
    if control().get("empty_shares"):
        rows = []
    else:
        rows.append({"name": "Kamera", "place": "usb", "folder": "Kamera", "state": "nodrive", "time_machine": False,
                     "why": "Stedet kan ikke bruges. Er drevet sat i?"})
    return {"ok": True, "installed": True, "running": True, "ready": True, "broken": "", "shares": rows, "users": [], "places": []}


def disks_list():
    return {"ok": True, "disks": [], "drives": [], "places": [], "bad_places": [
        {"id": "usb", "name": "USB-drev", "path": "/srv/drev/usb",
         "error": "Drevet er ikke sat i eller ikke monteret. Sæt det i, og prøv igen."}]}


# ---------------------------------------------------------------- example data

def png(width, height, sky, ground, sun):
    """A small landscape, so the thumbnails look like pictures."""
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            f = y / height
            if (x - width * .72) ** 2 + (y - height * .34) ** 2 < (height * .11) ** 2:
                colour = sun
            elif y > height * (.62 + .09 * abs(((x / width) * 3) % 2 - 1)):
                colour = tuple(int(c * (1.15 - f * .55)) for c in ground)
            else:
                colour = tuple(min(255, int(c + (255 - c) * f * .7)) for c in sky)
            rows.extend(min(255, c) for c in colour)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 6)) + chunk(b"IEND", b""))


def make(path, data=b"", size=None, days=3):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if size is None else b"\0" * size)
    stamp = time.time() - days * 86400
    os.utime(path, (stamp, stamp))


def example():
    t = base()
    for name in ("state", "data", "etc"):
        (t / name).mkdir(parents=True, exist_ok=True)
        os.chmod(t / name, 0o700)
    data = t / "reserve" / "kiosk"
    data.mkdir(parents=True, exist_ok=True)
    os.chmod(t / "reserve", 0o755)
    os.chmod(data, 0o755)
    config = t / "etc" / "machine.json"
    config.write_text(json.dumps({"min_free_gb": 0, "places": [
        {"id": "data", "name": "Data", "path": str(data), "min_free_gb": 0},
        {"id": "usb", "name": "USB-drev", "path": str(t / "drev" / "usb"), "min_free_gb": 0}]}))
    config.chmod(0o644)
    family = data / "delt" / "Familie"
    for folder in ("Billeder", "Dokumenter", "Ferie 2026", "Musik", "Opskrifter"):
        (family / folder).mkdir(parents=True, exist_ok=True)
    make(family / "Madplan uge 1.pdf", size=182_000, days=0)
    make(family / "Forsikring.pdf", size=1_240_000, days=41)
    make(family / "Budget.xlsx", size=48_300, days=9)
    make(family / ".DS_Store", size=6148)
    ferie = family / "Ferie 2026"
    pictures = (("Stranden.png", (86, 160, 214), (214, 188, 130), (255, 244, 200)), ("Solnedgang.png", (232, 122, 86), (72, 52, 80), (255, 214, 140)),
                ("Skoven.png", (150, 196, 224), (62, 110, 62), (255, 250, 220)), ("Havnen om aftenen.png", (58, 76, 132), (40, 58, 84), (240, 236, 210)),
                ("Morgen.png", (190, 200, 224), (128, 132, 92), (255, 226, 170)))
    for n, (name, sky, ground, sun) in enumerate(pictures):
        make(ferie / name, png(960, 640, sky, ground, sun), days=150 + n)
    make(ferie / "Video fra båden.mp4", size=8_400_000, days=152)
    make(ferie / "Pakkeliste.txt", b"Solcreme\nBadetoej\n", days=190)
    make(ferie / "Billetter" / "Faerge.pdf", size=92_000, days=200)
    make(family / "Dokumenter" / "Kontrakt.docx", size=84_000, days=70)
    make(family / "Dokumenter" / "Kvitteringer.zip", size=3_100_000, days=12)
    make(family / "Musik" / "Sang til mor.mp3", size=4_200_000, days=300)
    make(family / "Opskrifter" / "Boller.md", b"# Boller\n", days=2)
    link = family / "Genvej til Film"
    if not link.is_symlink():
        link.symlink_to("../Film")
    make(data / "delt" / "Film" / "Sommerfilm 2025.mp4", size=12_000_000, days=380)
    (data / "delt" / "Time Machine" / "Johns MacBook.sparsebundle").mkdir(parents=True, exist_ok=True)
    trash = family / "Papirkurv"
    make(trash / "Gammel liste.txt", b"x" * 310, days=20)
    make(trash / "Ferie 2026" / "Sløret billede.png", png(320, 214, (150, 150, 160), (90, 90, 100), (210, 210, 210)), days=149)
    (data / "filer").mkdir(exist_ok=True)
    make(data / "filer" / "Sikkerhedskopi.tar.gz", size=2_400_000, days=1)


def serve():
    t = base()
    example()
    sys.path.insert(0, str(HERE))
    import root_build
    os.environ["FAKE_FILES_HELPER"] = root_build.build()
    original = fake_machine.helper

    def helper(args, state):
        if args[:2] == ["share", "status"]:
            return share_status()
        if args[:2] == ["disks", "list"]:
            return disks_list()
        return original(args, state)

    fake_machine.helper = helper
    # The pages run this file as the helper, so that "files" goes to the real code.
    fake_machine.__file__ = os.path.abspath(__file__)
    fake_machine.serve()
    return t


def main():
    args = sys.argv[1:]
    if args == ["serve"]:
        return serve()
    how = control()
    if args[:1] in (["files"], ["job"]):
        if how.get("helper") == "missing":
            print(json.dumps({"ok": False, "error": "Serverdelen er ikke sat op endnu.", "missing": True}))
            return 0
        if how.get("helper") == "old":
            print(json.dumps({"ok": False, "error": "Ukendt handling"}))
            return 3
        if how.get("helper") == "dead":
            print("garbage")
            return 1
        if args[:2] == ["files", "list"] and how.get("list_delay"):
            time.sleep(float(how["list_delay"]))
        return files_command(args)
    original = fake_machine.helper

    def helper(a, state):
        if a[:2] == ["share", "status"]:
            return share_status()
        if a[:2] == ["disks", "list"]:
            return disks_list()
        return original(a, state)

    fake_machine.helper = helper
    return fake_machine.main()


if __name__ == "__main__":
    sys.exit(main() or 0)
