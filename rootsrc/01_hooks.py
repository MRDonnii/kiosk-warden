# Hooks the modules fill in. They share one namespace with the core, so a module adds to these and never replaces them.
#
# HANDLERS: first word of the command -> func(conf, args) -> dict. args is the whole command, the first word included.
#   A stream (see webui/stream.py) writes one JSON line and then its bytes to standard output itself and returns None.
# RECOVER: job "what" -> func(conf, job) for a job that died. The job's lock is held, and "phase" may be None (the job never
#   started). A module's "what" must not be one of APP_JOBS; its jobs never get the app clean-up, also without a hook.
# BEFORE_TAKEOVER: func(conf, run), run is the reserve's Run. AT_BOOT: func(conf), only from "recover --boot".
# AFTER_FEATURE: func(conf, name). The feature installer calls run_hooks(AFTER_FEATURE, conf, name) when the packages of
#   the feature "compose", "shares" or "vms" are in place.
# DRIVE_BACK: func(conf, mountpoint), when one of our drives was mounted: at boot, and after somebody put it in again.
# DRIVE_GONE: func(conf, mountpoint), when one of our drives was taken out while it was mounted. Whatever still holds it open
#   must let go; the dead mount is taken away afterwards.
HANDLERS = {}
RECOVER = {}
BEFORE_TAKEOVER = []
AT_BOOT = []
AFTER_FEATURE = []
DRIVE_BACK = []
DRIVE_GONE = []
APP_JOBS = ("install", "edit", "update", "backup", "restore")
HOOK_SECONDS = 90  # the longest wait for a hook, and for all of BEFORE_TAKEOVER's together
# The "app" of a job is its lock name: <id> (also "share", "store", "feature"), vm-<id> or disk-<something>.
JOB_APP = re.compile(r"[a-z0-9][a-z0-9-]{1,30}|vm-[a-z0-9][a-z0-9-]{1,30}|disk-[A-Za-z0-9][A-Za-z0-9_.:+-]{0,99}")


def run_hooks(hooks, *args, together=False):
    """A module's hook must never stop or stall what it is hooked into: errors are only logged, a hang is left behind.
    together: HOOK_SECONDS is for all of them; a later hook is still started, but may get no waiting time."""
    deadline = time.monotonic() + HOOK_SECONDS
    for hook in list(hooks):
        def attempt(hook=hook):
            try:
                hook(*args)
            except BaseException:
                print(traceback.format_exc(), file=sys.stderr)

        thread = threading.Thread(target=attempt, daemon=True)
        try:
            thread.start()
        except RuntimeError:  # no more threads: go on without this hook
            continue
        thread.join(max(0, deadline - time.monotonic()) if together else HOOK_SECONDS)


def recover_other(conf, job):
    """A module's clean-up of its own job. A broken one must not stop the listing or the other jobs."""
    hook = RECOVER.get(job.get("what"))
    if not hook:
        return
    try:
        hook(conf, job)
    except Refused:
        raise
    except Exception as exc:
        print(traceback.format_exc(), file=sys.stderr)
        raise Refused(f"Den lykkedes ikke ({type(exc).__name__}). Prøv handlingen igen.") from None
