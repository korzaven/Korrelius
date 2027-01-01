"""LLB 位置：取本机 ticket（IM4M）、备份原版 LLB、换成 logo 让设备默认进 DFU、写回原版。

N56 没有 NOR。ASP 存储下挂三个块设备：LLB（IOLLBFirmwareDevice，SecureROM 读）、固件区
（IOFirmwareDevice，iBoot/logo/DeviceTree 等依次排列，LLB 和 iBoot 读）、panic 日志。
SecureROM 只认 LLB 位置上类型为 illb 的 img4；换成 logo（同一张 ticket，类型不对）就加载失败
落进 DFU。写入做法照 restored_external，见 core/device/refract-llb.c。

备份放 <这一代>/llb/<ECID>/llb.img4（target.generation_dir）：每次读到原版 LLB 都更新（刷机后 ticket 会变），读到 logo 时不动。
"""
import os
import tempfile

from . import img4, log, target
from .context import REPO
from .iosbuild import build_macho, ios_sdk
from .tools import run

LLB_CLASS = "IOLLBFirmwareDevice"
FIRMWARE_CLASS = "IOFirmwareDevice"
TOOL_MOUNT = "/mnt4"          # ramdisk 根只读；/mnt1、/mnt5–7 由安装和卷识别占用
TOOL = f"{TOOL_MOUNT}/refract-llb"


def _write_atomic(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def check_dfu_allowed(device):
    """机型定义里写了 llb_dfu_blocked（原因）就不许把开机改成默认进 DFU。写回原版不受影响。"""
    reason = device.get("llb_dfu_blocked")
    if reason:
        log.die(f"{device['name']} cannot be set to boot by default into DFU: {reason}")


def iokit_headers(sdk, tmp):
    """iPhoneOS SDK 里没有 IOKit 头文件时（旧 Xcode），借 macOS SDK 的，返回要加的编译参数。
    tmp 里只放头文件，链接仍用 iPhoneOS SDK 的 IOKit。"""
    if os.path.isfile(os.path.join(sdk, "System/Library/Frameworks/IOKit.framework/Headers/IOKitLib.h")):
        return []
    mac = run(["xcrun", "--sdk", "macosx", "--show-sdk-path"]).stdout.decode().strip()
    framework = os.path.join(tmp, "IOKit.framework")
    os.mkdir(framework)
    os.symlink(os.path.join(mac, "System/Library/Frameworks/IOKit.framework/Headers"), os.path.join(framework, "Headers"))
    return ["-F", tmp, "-idirafter", os.path.join(mac, "usr/include")]


class Llb:
    def __init__(self, ctx, rd):
        self.ctx, self.rd = ctx, rd
        self._ready = False

    # ---- 设备端工具 ----
    def _helper(self):
        output = self.ctx.wk("refract-llb")
        with tempfile.TemporaryDirectory() as tmp:
            build_macho(self.ctx.local("core/device/refract-llb.c"), output, optimize="-Os", frameworks=("IOKit", "CoreFoundation"),
                        cflags=("-Wall", "-Werror", *iokit_headers(ios_sdk(), tmp)))
        run(["codesign", "-s", "-", "-f", "--generate-entitlement-der", "--entitlements", self.ctx.local("core/device/refract-llb.entitlements"), output])
        return output

    def _tool(self):
        if self._ready:
            return
        self.rd.ensure()
        # 线不稳时 SSH 会中途断开，这几步都能重做。内存盘只在 ramdisk 的 RAM 里，重启即消失；已挂上就不再建
        self.rd._sh_retry(f'/sbin/mount | grep -q " on {TOOL_MOUNT} " || {{ '
                          f'd=$(/usr/sbin/hdik -nomount ram://8192 | grep -o "/dev/disk[0-9]*" | head -1) && '
                          f'/sbin/newfs_hfs "$d" >/dev/null && /sbin/mount_hfs "$d" {TOOL_MOUNT}; }}', what="create the RAM disk")
        self.rd._sh_retry(f"rm -f {TOOL}", what="remove old tools")      # 覆盖同名可执行文件会因签名缓存被杀，先删
        self.rd._deploy_file(self._helper(), TOOL)
        self.rd._sh_retry(f"chmod 755 {TOOL}", what="set tool permissions")
        self._ready = True

    def node(self, cls):
        self._tool()
        return "/dev/" + self.rd._sh_retry(f"{TOOL} node {cls}", what="find the device node").decode().strip()

    def _read(self, cls):
        return self.rd._sh_retry(f"dd if={self.node(cls)} bs=4096 2>/dev/null", what="read the firmware region", timeout=300)

    def current(self):
        items = img4.split(self._read(LLB_CLASS))
        if not items:
            log.die("LLB the location does not start with img4, cannot be recognized, does nothing")
        return items[0]

    # ---- 备份与 ticket ----
    def backup_path(self):
        ecid = self.rd.device_ecid or self.rd.read_ecid_ramdisk()
        if not ecid:
            log.die("cannot read the device ECID, cannot locate LLB backup")
        return os.path.join(target.generation_dir(), "llb", ecid, "llb.img4")

    def extract_im4m(self):
        """读 LLB 位置：原版就更新备份；取出 ticket 写到 <这一代>/IM4M.bin。"""
        kind, image = self.current()
        if kind not in ("illb", "logo"):
            log.die(f"LLB location is an unknown type {kind}, does not extract")
        # 先取出 ticket（IMG4 能完整解析）再动备份；备份与 IM4M 都先写临时文件再替换，中途失败不留半个文件
        im4m = img4.ticket(image)
        if kind == "illb":
            path = self.backup_path()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            _write_atomic(path, image)
            log.log(f"LLB is the original, backed up → {path}")
        else:
            log.log("LLB location is currently logo (defaults into DFU), ticket identical, extract as usual")
        out = os.path.join(target.generation_dir(), "IM4M.bin")
        _write_atomic(out, im4m)
        log.log(f"new IM4M: {out} ({os.path.getsize(out)} bytes)")
        return out

    # ---- 写入 ----
    def _write(self, image, expect):
        from . import state_backup
        state_backup.before()
        self._tool()
        staged = f"{TOOL_MOUNT}/llb-new.img4"
        with tempfile.NamedTemporaryFile(suffix=".img4") as f:
            f.write(image)
            f.flush()
            self.rd._deploy_file(f.name, staged)
        log.log(self.rd.sh(f"{TOOL} write {staged}", timeout=120).decode().strip())
        kind, now = self.current()
        if kind != expect or now != image:
            log.die(f"re-reading after the write does not match (type {kind}), do not reboot, investigate first")

    def _backup_for(self, image):
        """本机备份必须存在，且和当前 LLB 位置上的 IMG4 是同一张 ticket。"""
        path = self.backup_path()
        if not os.path.exists(path):
            log.die(f"no local original LLB backup ({path}): run first while in the stock state extract-im4m or llb status")
        with open(path, "rb") as f:
            backup = f.read()
        if img4.split(backup)[0][0] != "illb" or img4.ticket(backup) != img4.ticket(image):
            log.die("local LLB the backup and the device current ticket mismatch (may have been re-flashed), re-back-up first")
        return backup

    def dfu(self):
        """LLB 位置写入固件区里的 logo，此后开机默认进 DFU。"""
        check_dfu_allowed(self.ctx.t["device"])
        kind, image = self.current()
        if kind == "logo":
            log.log("LLB location is already logo, no need to write again")
            return
        if kind != "illb":
            log.die(f"LLB location is an unknown type {kind}, do not write")
        self.extract_im4m()                     # 先刷新备份
        self._backup_for(image)
        logo = next((data for k, data in img4.split(self._read(FIRMWARE_CLASS)) if k == "logo"), None)
        if logo is None:
            log.die("not found in the firmware region logo")
        if img4.ticket(logo) != img4.ticket(image):
            log.die("firmware region logo ticket and LLB differs, do not write")
        log.log(f"LLB write the location logo ({len(logo)} bytes)…")
        self._write(logo, "logo")
        log.log("done: from now on boots by default into DFU; restore with refract.py llb restore")

    def restore(self):
        """LLB 位置写回本机原版备份，恢复正常开机。"""
        kind, image = self.current()
        if kind == "illb":
            log.log("LLB the location is already the original, no need to write back")
            return
        backup = self._backup_for(image)
        log.log(f"LLB write the location back to the original ({len(backup)} bytes)…")
        self._write(backup, "illb")
        log.log("done: normal boot restored")

    def status(self):
        kind, image = self.current()
        path = self.backup_path()
        state = {"illb": "original LLB (normal boot)", "logo": "logo (defaults into DFU)"}.get(kind, f"unknown type {kind}")
        log.log(f"LLB location: {state}, {len(image)} bytes")
        log.log(f"local backup: {path if os.path.exists(path) else 'none'}")


def main(argv):
    import argparse
    from . import keep_awake
    from .context import Context
    from .ramdisk import Ramdisk
    p = argparse.ArgumentParser(prog="refract.py llb",
                                description="LLB location: status view; dfu change to logo, boot defaults into DFU; restore write back the original")
    p.add_argument("action", choices=["status", "dfu", "restore"])
    args = p.parse_args(argv)
    if args.action != "status":
        keep_awake.start()
    ctx = Context(target.native(), workdir=os.path.join(REPO, "build", "llb"))
    rd = Ramdisk(ctx)
    try:
        getattr(Llb(ctx, rd), args.action)()
    finally:
        rd.close()
    return 0
