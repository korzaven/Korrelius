"""Temporarily use the bundled Legacy iOS Kit usbmuxd on Linux x86_64."""
import os
import platform
import shutil
import subprocess
import time

from . import log
from .context import REPO


class LegacyUsbMuxd:
    def __init__(self):
        self.process = None
        self.restore_system_service = False

    def start(self):
        if not (platform.system() == "Linux" and platform.machine() == "x86_64"):
            return
        if self.process and self.process.poll() is None:
            return
        if os.geteuid() != 0:
            log.die("LegacyKit usbmuxd needs root; please use sudo run ramdisk stage")

        daemon = os.path.join(REPO, "tools/host/vendor/linux/x86_64/usbmuxd-legacykit")
        if not os.path.isfile(daemon):
            log.die(f"missing LegacyKit usbmuxd: {daemon}")
        from . import vendor
        try:
            vendor.verify(daemon)        # 以 root 运行：先核对仓库清单里的 SHA-256
        except vendor.VendorError as exc:
            log.die(str(exc))
        if not shutil.which("systemctl"):
            log.die("Linux using on LegacyKit usbmuxd needs systemd/systemctl")

        active = subprocess.run(
            ["systemctl", "is-active", "--quiet", "usbmuxd.service"],
            check=False,
        ).returncode == 0
        self.restore_system_service = active
        if active:
            stopped = subprocess.run(
                ["systemctl", "stop", "usbmuxd.service"], capture_output=True
            )
            if stopped.returncode:
                self._restore()
                log.die("cannot pause the system usbmuxd.service, not started LegacyKit usbmuxd")

        try:
            self.process = subprocess.Popen(
                [daemon, "-pf"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
        except OSError as exc:
            self._restore()
            log.die(f"cannot start LegacyKit usbmuxd: {exc}")
        time.sleep(0.25)
        if self.process.poll() is not None:
            self.process = None
            self._restore()
            log.die("LegacyKit usbmuxd boot failed; please check /var/run/usbmuxd and the system log")

    def close(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.process = None
        self._restore()

    def _restore(self):
        if not self.restore_system_service:
            return
        started = subprocess.run(
            ["systemctl", "start", "usbmuxd.service"], capture_output=True
        )
        self.restore_system_service = False
        if started.returncode:
            log.warn("cannot automatically restore usbmuxd.service; please run sudo systemctl start usbmuxd")