#!/usr/bin/env python3
"""Read-only Mac/Python/tool audit, usable even with the system Python 3.9."""
import argparse
import json
from pathlib import Path
import platform
import subprocess
import sys

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
import refract_deps
from core.context import load_target
from core.host import MIN_PYTHON, host_arch, macho_arches, tool_issue, architecture_issue


def probe(command, env=None):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30, env=env)
        return result.returncode, (result.stdout + result.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)


def audit(target):
    checks = []

    def add(name, status, detail, **extra):
        checks.append(dict(name=name, status=status, detail=detail, **extra))

    linux = platform.system() == "Linux"
    add("host", "ok" if platform.system() in ("Darwin", "Linux") else "error",
        f"{platform.system()} {platform.release()} / {host_arch()}")
    add("python", "ok" if sys.version_info >= MIN_PYTHON else "error",
        f"{platform.python_version()} / {sys.executable} (requires 3.10+)")
    if linux:
        for sdk in ("macosx", "iphoneos"):
            add(sdk + "-sdk", "ok", "Linux use tools/bin in iPhoneOS SDK (setup download)")
    else:
        for sdk in ("macosx", "iphoneos"):
            code, output = probe(["xcrun", "--sdk", sdk, "--show-sdk-path"])
            add(sdk + "-sdk", ("warn" if sdk == "iphoneos" else "error") if code else "ok", output)

    tools = dict(target["tools"])
    tools["kpf-test"] = ("tools/checkra1n-kpf/checkra1n/kpf-test/kpf-test.linux" if linux
                         else "tools/checkra1n-kpf/checkra1n/kpf-test/kpf-test.macos")
    for key, candidates in tools.items():
        candidates = candidates if isinstance(candidates, (list, tuple)) else [candidates]
        problems = []
        for candidate in candidates:
            path = REPO / candidate
            issue = tool_issue(path)
            if key == "kpf-test":
                issue = issue or architecture_issue(path)
            if issue is None:
                add(key, "ok", "/".join(macho_arches(path)) or "script", path=str(path))
                break
            problems.append(f"{candidate}: {issue}")
        else:
            add(key, "error", "; ".join(problems))

    imports = ("capstone", "numpy", "PIL")
    script = ("import importlib; "
              f"modules = [importlib.import_module(n) for n in {imports!r}]; "
              "import capstone; "
              "md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN); "
              "assert next(md.disasm(bytes.fromhex('1f2003d5'), 0)).mnemonic == 'nop'; "
              "print('\\n'.join(m.__name__ + ': ' + str(m.__file__) for m in modules))")
    pydeps = refract_deps.PYDEPS
    env = refract_deps.probe_env()
    code, output = probe([sys.executable, "-c", script], env=env)
    add("python-imports", "error" if code else "ok", output)
    marker = refract_deps.read_marker()
    if marker is None:
        add("pydeps-host", "warn" if pydeps.is_dir() else "error",
            "the deps directory has no host marker; please run tools/setup.py for the current OS/Python reinstall")
    elif marker != refract_deps.signature():
        add("pydeps-host", "warn",
            f"dependency marker {marker.get('system')}/{marker.get('machine')}/py{marker.get('python')} "
            f"and the current {refract_deps.signature()} does not match; please run tools/setup.py")
    else:
        add("pydeps-host", "ok", f"{pydeps} matches the current host")
    if pydeps.is_dir():
        code, output = probe([sys.executable, "-S", "-c", script], env=env)
        add("legacy-pydeps", "error" if code else "ok", output)
        library = pydeps / "capstone" / "lib" / refract_deps.native_library()
        if not library.is_file():
            add("capstone-native", "error",
                f"missing {library.name} ({platform.system()} needs this library); run tools/setup.py reinstall dependencies")
        else:
            issue = architecture_issue(library)
            add("capstone-native", "error" if issue else "ok",
                issue or "/".join(macho_arches(library)) or library.name, path=str(library))
    else:
        add("legacy-pydeps", "error", "tools/bin/pydeps does not exist; run tools/setup.py install the current host dependencies")
    return dict(target=target["name"], checks=checks,
                ok=not any(item["status"] == "error" for item in checks))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", default="n56-ios15")
    parser.add_argument("--json", action="store_true", help="output a machine-readable report")
    args = parser.parse_args(argv)
    report = audit(load_target(args.target))
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        for item in report["checks"]:
            print(f"[{item['status'].upper()}] {item['name']}: {item['detail']}")
        print("\nenvironment ready" if report["ok"] else "\nfix via: tools/bootstrap.sh --host-only")
        if platform.system() == "Linux":
            print("Linux uses apfs-fuse / ldid; does not need Xcode. ")
        else:
            print("iPhoneOS SDK only the device-side helpers need it; the host build does not need full Xcode. ")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
