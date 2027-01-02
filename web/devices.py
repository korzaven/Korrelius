"""Which device we operate on: follow whatever is connected over USB, or the one the user picked in the UI; switch in-process when it changes."""
import os
import sys
import threading

from core import target
from web.paths import REPO
from web.runner import RUNNER

pinned = False              # --device was given at startup: stays on that device, ignores what is connected
_unsupported = None         # an unsupported model is attached: do not reuse the last device until it is unplugged or swapped
_seen = None                # last model recognised: irecovery cannot read a device in normal boot or the ramdisk, so fall back to this
_selected = None            # device the user picked in the UI while nothing is in DFU/recovery yet
_switch_lock = threading.Lock()


def init(argv):
    """Take --device. If pinned, lock to it (and confirm it resolves). Otherwise start device-free:
    the page detects a connected device, or the user picks one from the list."""
    global pinned
    pinned = any(a == "--device" or a.startswith("--device=") for a in argv)
    target.take_device_arg(argv)
    if pinned:
        target.require()
        return
    connected = target.connected()
    if connected:
        target.use(connected)


def supported():
    """Every model the installer can build for, for the device picker: [{"name", "label"}]."""
    return [{"name": name, "label": target.label(name)} for name in target.devices()]


def select(name):
    """The user picked a device in the UI (used when nothing is in DFU/recovery yet).
    A device physically in iBoot mode still takes precedence over this."""
    global _selected
    if not pinned and name in target.devices():
        _selected = name
        _switch(name)
    return current()


def _last_known():
    """The device target would resolve to, or None instead of raising when it cannot decide."""
    try:
        return target.current()
    except KeyError:
        return None


def _has_irecovery():
    tool = target.TOOLS["irecovery"]
    return any(os.path.exists(os.path.join(REPO, rel)) for rel in ([tool] if isinstance(tool, str) else tool))


def _detect():
    global _seen, _unsupported
    if not target.present():
        _seen = _unsupported = None
        return _selected                      # nothing attached: honour the user's pick, if any
    name, other = target.probe()
    if name or other:
        _seen, _unsupported = name, other
    if _unsupported:
        return None
    if _seen:
        return _seen
    return _selected or _last_known()         # attached but in normal mode: the pick, or the last device


def _switch(name):
    """Several core modules evaluate the current device at import time (state dir, version tables…); drop those
    modules so they re-import against the new device. That is why web/ imports core inside functions, except core.target."""
    with _switch_lock:
        if name == _last_known():
            return
        target.use(name)
        for mod in list(sys.modules):
            if mod.split(".")[0] in ("core", "patches", "ports", "systems", "devices") and mod != "core.target":
                del sys.modules[mod]


def current():
    """The active device {"device", "name"}; device is None when none is usable, with unsupported set for an
    unrecognised model. Does not re-detect while a stage is running or when the device is pinned.
    selected=True means the shown device is the user's pick, not one detected over USB yet."""
    name = target.current() if pinned else (_last_known() if RUNNER.running() else _detect())
    if not name and _unsupported:
        return {"device": None, "name": "", "unsupported": _unsupported}
    if not name:
        return {"device": None, "name": "", "irecovery": _has_irecovery()}
    _switch(name)
    return {"device": name, "name": target.label(name), "selected": not pinned and name == _selected and not _seen}
