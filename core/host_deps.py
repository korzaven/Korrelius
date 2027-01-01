"""Linux 宿主依赖预检：init（和 all）一开始就把缺的命令、开发包一次列全，不等到构建中途才报错。

只检查、不安装（不用 sudo）。macOS 直接放行。只用标准库：tools/bootstrap.sh 在装 venv 之前就会调用它。
"""
import platform
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from core import vendor  # noqa: E402

# (命令, apt 包, 用途)。每次 init 都要用到。
COMMANDS = [
    ("git", "git", "fetch submodules, clone the source"),
    ("make", "build-essential", "build the jailbreak kernel patcher"),
    ("cc", "build-essential", "C compiler"),
    ("clang", "clang", "Linux compile on ARM64 assembly and kernel patches"),
    ("ld64.lld", "lld", "clang cross-link Mach-O"),
    ("llvm-install-name-tool", "llvm", "fix the library paths in the jailbreak tools"),
    ("7z", "p7zip-full", "unpack checkra1n DMG"),
    ("bsdtar", "libarchive-tools", "unpack Cydia base package"),
    ("zstd", "zstd", "unpack the jailbreak base package"),
    ("curl", "curl", "download IPSW and checkra1n"),
    ("ssh", "openssh-client", "SSH ramdisk generate and fetch SHSH"),
    ("lsusb", "usbutils", "SSHRD waiting for the device to enter DFU"),
    ("systemctl", "systemd", "pause and resume the system usbmuxd"),
]

# 只在仓库自带的预编译二进制不可信（架构不同或被改）时才需要现场编译。
APFS_FUSE = REPO / "tools/host/vendor/linux" / platform.machine() / "apfs-fuse"
LDID = REPO / "tools/host/vendor/linux" / platform.machine() / "ldid"


def find(command):
    """PATH 里没有时再看 clang 自己的目录：Debian / Ubuntu 的 ld64.lld、llvm-install-name-tool 只放在 /usr/lib/llvm-*/bin。"""
    clang = shutil.which("clang")
    return shutil.which(command) or (clang and shutil.which(command, path=str(Path(clang).resolve().parent)))


def _pkg_config(name):
    if shutil.which("pkg-config") is None:
        return False
    return subprocess.run(["pkg-config", "--exists", name],
                          capture_output=True).returncode == 0


def missing():
    """返回 [(缺的东西, apt 包, 用途)]，按 apt 包去重前的顺序排列。"""
    out = []
    for cmd, pkg, why in COMMANDS:
        if find(cmd) is None:
            out.append((cmd, pkg, why))
    if not vendor.trusted(str(APFS_FUSE)) and shutil.which("cmake") is None:
        out.append(("cmake", "cmake", "build locally apfs-fuse"))
    if not vendor.trusted(str(LDID)):
        for cmd, pkg in (("c++", "build-essential"), ("pkg-config", "pkg-config")):
            if shutil.which(cmd) is None:
                out.append((cmd, pkg, "build locally ldid"))
        for name, pkg in (("libplist-2.0", "libplist-dev"), ("openssl", "libssl-dev")):
            if not _pkg_config(name):
                out.append((f"{name} development files", pkg, "build locally ldid"))
    return out


def check_linux():
    """Linux 上有缺失就列出全部并退出；macOS 或齐全时直接返回。"""
    if platform.system() != "Linux":
        return
    gaps = missing()
    if not gaps:
        return
    lines = ["missing host dependencies (install them first, then run, this check does not install anything automatically): "]
    packages = []
    for what, pkg, why in gaps:
        lines.append(f"  - {what}: {why} (apt package {pkg})")
        if pkg not in packages:
            packages.append(pkg)
    lines.append("install command: ")
    lines.append("  sudo apt install " + " ".join(packages))
    raise SystemExit("\n".join(lines))


if __name__ == "__main__":
    check_linux()
