#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建与安装入口。--device <设备> 选择设备（devices/ 下只有一台时可省略）。

阶段：
  init          补齐 donor 与 IPSW 派生输入（已有则跳过；all 会自动先跑）
  ramdisk       引导 SSH ramdisk（已在运行时直接沿用）
  extract-im4m  从 LLB 位置重提本机 IM4M，顺带备份原版 LLB（刷机后必做）
  volumes       建 System / Data 卷
  rootfs        清空目标 System 卷并写入系统镜像
  patch-rootfs  写入 overlay 补丁、初始化 Data、设置卷 role
  update        macOS 开着时经 SSH 换上变了的系统文件（--host；不加 --yes 只比较；--rollback 退回）
  rootfs-finalize  单独重试安装收尾
  install       volumes + rootfs + patch-rootfs
  build         构建 iBSS / iBEC / DeviceTree / TrustCache / KernelCache
  boot          经 DFU 发送启动链（缺启动包时先 build）
  all           端到端：上面全部
  list          列出当前选择的补丁
  status        读取设备上各卷的版本与 role（需要 ramdisk）

设备上的每个系统有一条记录（编号如 15-1：版本、System/Data 分区、自己的配置、启动包状态）。
volumes 到 boot 的阶段都作用于 --system 指定的系统；--system new:<版本> 新建一个，默认覆盖 s1s2 安装（s1/s2 被占时取最小空号）。
系统的查看、删除、认领、分区识别、donor 快照用 refract.py slots，见 slots --help。
LLB 位置（换成 logo 让设备默认进 DFU / 写回原版）用 refract.py llb status|dfu|restore；
平时保持原版 LLB（睡眠唤醒要靠它），dfu 只在 agent 调试需要重启自动回 DFU 时用；
原机 iOS 12 经 DFU 启动用 refract.py slots boot 12。
看设备串口、往串口控制台发命令用 refract.py serial，见 serial --help。
改了代码想知道启动组件变了哪里用 refract.py compare（两份代码各离线建一次再比，不碰设备），见 compare --help。
ports 里标了 experimental 的目标（从未构建或上机验证过）只能 list，其余阶段要加 --allow-experimental。

示例（macOS 上不需要 sudo；Linux 上写系统的阶段前面加 sudo）：
  python3 refract.py slots identify                             # 先识别设备分区
  python3 refract.py all --system new:15                   # 新装一个 iOS 15（默认覆盖 s1s2 安装）
  python3 refract.py all --system new:15 --slices 6/7 --jailbreak-mode rootful
  python3 refract.py boot --system 15-1                         # 启动已装的系统
  python3 refract.py build --system 14-1 --with watch --without camera   # 改配置并记住
"""
import os
import sys

sys.dont_write_bytecode = True                  # 仓库里不留 __pycache__（子进程同样）
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

import argparse
import json

REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)
import refract_deps

refract_deps.prepend_sys_path()

from core import target
if __name__ == "__main__":
    try:
        target.take_device_arg(sys.argv)      # 设备决定分区布局与状态目录，要先于其余 core 模块定下
    except KeyError as exc:
        sys.exit(f"[ERROR] {exc.args[0]}")
    if any(a in ("-h", "--help") for a in sys.argv):
        target.for_help()                     # 其余 core 模块一载入就要知道设备
    else:
        target.require()

from core import log, patch as patchmod
from core.context import Context


from core.flow import Flow


def build_parser():
    p = argparse.ArgumentParser(
        prog="refract.py",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=__doc__)
    p.add_argument("stage", choices=[
        "init", "ramdisk", "extract-im4m", "volumes", "rootfs", "patch-rootfs",
        "rootfs-finalize", "update", "build", "boot", "install", "all", "list", "status"])
    from core.target import devices, names
    p.add_argument("--device", default=None, metavar="DEVICE",
                   help=f"device ({' / '.join(devices())}), can be omitted when there is only one; can go in any position, slots/llb applies to the subcommands too")
    p.add_argument("--target", default=None,
                   help=f"target <device>-<system> ({' / '.join(names())}); use --system follows the version when, otherwise takes the device first system")
    p.add_argument("--features", default=None,
                   help="comma-separated, wholesale-replace the manifest features")
    p.add_argument("--with", dest="with_features", default=None, metavar="FEATURES",
                   help="comma-separated, on the manifest (or --features)append features on top of")
    p.add_argument("--without", dest="without_features", default=None, metavar="FEATURES",
                   help="comma-separated, from the manifest (or --features)remove features from")
    p.add_argument("--patches", default=None,
                   help="comma-separated KC patch ID, override KC feature selection; an empty string selects the base KC")
    p.add_argument("--exclude", default=None,
                   help="comma-separated patch ID, exclude the given patches")
    p.add_argument("--bootargs", default=None, help="override boot-args")
    p.add_argument("--data-protection", choices=["none", "encrypted"], default=None,
                   help="Data protection mode (uses the target configuration by default)")
    p.add_argument("--jailbreak-mode", choices=["rootless", "rootful"], default=None,
                   help="iOS15+ palera1n layout, default rootless; rootful targets the backend has not implemented refuse to actually run")
    p.add_argument("--n66-ipsw", default=None, help="the target version iPhone 6s Plus IPSW")
    p.add_argument("--j96-ipsw", default=None, help="the target version iPad mini 4 IPSW")
    p.add_argument("--system", default=None, metavar="ID",
                   help="system number (e.g. 15-1, slots list view)or new:<version> (create, overwrite by default s1s2 install). "
                        "volume number, volume name, configuration taken from the system record, the target follows the version, working directory build/systems/<number>; "
                        "given at the same time --features/--with/--without/--jailbreak-mode/--data-protection/--bootargs is recorded into that system"
                        " (or specify --workdir only takes effect this time when)")
    p.add_argument("--slices", default=None, metavar="SYS/DATA",
                   help="with --system new:<version> specify the partition number, e.g. 4/5; 1/2 = override s1s2 install (takes the stock System/Data, the stock system is voided, needs donor snapshot)")
    p.add_argument("--name", default=None,
                   help="with --system new:<version> specify the system name (System volume name, Data volume isname - Data), "
                        "default e.g. iOS 15, macOS 12; to rename an existing system use slots rename")
    p.add_argument("--workdir", default=None, help="build output directory")
    p.add_argument("--host", default="localhost", help="update: the running macOS address of (Wi-Fi on it is <name>.local; default localhost, with iproxy over USB)")
    p.add_argument("--port", type=int, default=2222, help="update: SSH port, default 2222")
    p.add_argument("--yes", action="store_true", help="update: swap in after comparing; without it, only compares")
    p.add_argument("--adopt", action="store_true", help="update: when there is no previous record, confirm the steps that can only be done in ramdisk the in-ramdisk steps are the same as at install")
    p.add_argument("--rollback", action="store_true", help="update: roll back the last online update")
    p.add_argument("--keep-data", action="store_true",
                   help="kept Data: on reinstall or up/downgrade, only replaces System, cannot write the old Data stops before acting")
    p.add_argument("--llb", choices=("dfu", "restore"), default=None,
                   help="all: after install, sets the boot mode before starting: dfu=boot defaults into DFU (only agent for debugging, waking drops DFU), restore=write back the original LLB (normal boot into iOS 12)")
    p.add_argument("--allow-experimental", action="store_true",
                   help="allow building, install ports marked as experimental targets (never built or validated on a device)")
    p.add_argument("--no-identity-check", action="store_true", help="boot does not verify device identity when")
    p.add_argument("--safe-mode", action="store_true",
                   help="jailbreak safe mode: does not run on this boot rc.d, does not load the jailbreak LaunchDaemons (boot-args add refract_safe=1, not recorded into the system)")
    return p


# 作用于某个系统的阶段（必须 --system）
SYSTEM_STAGES = {"volumes", "rootfs", "patch-rootfs", "rootfs-finalize", "update", "install", "all", "build", "boot"}
# 会读取设备端来源（SystemA）或清空分区的阶段；只有这些阶段需要 donor 门禁。
SLOT_DEVICE_STAGES = {"volumes", "rootfs", "patch-rootfs", "rootfs-finalize", "install", "all"}


def _split(text):
    return [x.strip() for x in (text or "").split(",") if x.strip()]


def _features(args, features, base):
    """按 --with / --without 增减功能。base：原来的功能。"""
    features = target.current_features([*features, *_split(args.with_features or "")], base)
    try:
        return target.drop_features(features, _split(args.without_features or ""))
    except ValueError as exc:
        log.die(str(exc))


def resolve_system(args):
    """--system：取出（或准备新建）系统记录，合上命令行给的配置。

    返回 (编号, 记录, 状态, commit)。记录里的配置已是合并后的；commit() 才真正写入（新建或改配置），
    由 make_flow 在补丁选择通过之后调用，命令行给错 feature 时不会把错配置记进去。"""
    from core import slots
    from core.slots_cli import state_path
    spec = args.system
    state = slots.load_state(state_path())
    if spec.startswith("new:"):
        version = spec[4:]
        if version not in slots.VERSION_TARGETS:
            log.die(f"version {version} not installable (optional {', '.join(slots.VERSION_TARGETS)})")
        if args.slices:
            try:
                system, data = (int(x.lstrip("s")) for x in args.slices.split("/"))
            except ValueError:
                log.die("--slices format should be 4/5")
        else:
            try:
                system, data = slots.default_slices(state, version)
            except slots.SlotError as exc:
                log.die(str(exc))
            if slots.is_overwrite_pair(system, data):
                log.log("overwrite by default s1s2 install (System s1 + Data s2, the stock system is voided); to install to free partitions use --slices")
        config = slots.default_config(version)
    else:
        if spec not in state["systems"]:
            log.die(f"no system {spec} (refract.py slots list view)")
        if args.slices:
            log.die("--slices only for new:<version>; the partitions of an existing system are changed in slots change in")
        if args.name:
            log.die("--name only for new:<version>; to rename an existing system use refract.py slots rename <number> <name>")
        config = dict(state["systems"][spec]["config"])
        version = state["systems"][spec]["version"]
    features = config["features"]
    if args.features is not None:
        features = _split(args.features)
    config["features"] = _features(args, features, config["features"])
    if args.jailbreak_mode:
        config["jailbreak_mode"] = args.jailbreak_mode
    if args.data_protection:
        config["data_protection"] = args.data_protection
    if args.bootargs is not None:
        config["bootargs"] = args.bootargs
    try:
        if spec.startswith("new:"):
            preview, sid = slots.new_system(state, version, system, data, config, name=args.name)

            def commit():
                holder = {}

                def create(st):
                    new, holder["id"] = slots.new_system(st, version, system, data, config, name=args.name)
                    return new
                slots.mutate(state_path(), create)
                if holder["id"] != sid:
                    log.die(f"number {sid} already taken, please retry")
                log.log(f"create a new system {sid}{preview['systems'][sid]['names']['system']}: System s{system} Data s{data}")
        else:
            sid = spec
            changed = config != state["systems"][sid]["config"]
            preview = slots.set_config(state, sid, config) if changed else state

            def commit():
                # 另指 --workdir 的试验性构建只在本次生效，不改系统记录
                if changed and args.workdir is None:
                    slots.mutate(state_path(), lambda st: slots.set_config(st, sid, config))
                    log.log(f"{sid} config has been updated")
    except slots.SlotError as exc:
        log.die(str(exc))
    return sid, preview["systems"][sid], preview, commit


def system_binding(sid, record, state, stage):
    """权限与 donor 门禁。返回 donor 快照目录或 None。build、boot 不碰分区，不做门禁。

    写盘阶段：目标为 s1，或者 s1 已不是原机系统时，必须有可用快照；否则设备端来源会读到错误的分区。
    没有快照、但 s1 上还是原机系统（或还没识别过）时不拦：进 ramdisk 后自动从 s1 抓（flow._need_ramdisk）。
    返回 (donor 快照目录或 None, 是否要自动抓)。
    """
    from core import slots
    from core.slots_cli import donor_ready, _donor_dir
    ready = donor_ready(state)
    auto = False
    if stage in SLOT_DEVICE_STAGES:
        s1 = str(slots.ORIGINAL_SLICES[0])
        native = state.get("content", {}).get(s1, slots.purpose(slots.NATIVE, "Sys")) == slots.purpose(slots.NATIVE, "Sys")
        if not ready:
            if not native:
                log.die("needs donor snapshot: s1 is no longer the stock system, the device-side source can only be read from the snapshot, and the snapshot is gone (re-capture after flashing)")
            auto = True
        for index in (record["system"], record["data"]):
            try:
                slots.check_format(state, index, ready or auto)
            except slots.SlotError as exc:
                log.die(str(exc))
    return (_donor_dir(state) if ready else None), auto


def make_flow(args):
    from core import slots
    workdir = args.workdir
    sid = record = commit = None
    if args.system:
        sid, record, state, commit = resolve_system(args)
        expected = slots.VERSION_TARGETS[record["version"]]
        if args.target and args.target != expected:
            log.die(f"system {sid} is iOS {record['version']}, the matching target {expected}, is not {args.target}")
        args.target = expected
        if workdir is None:
            workdir = os.path.join(REPO, "build", "systems", sid)
    elif args.stage in SYSTEM_STAGES:
        log.die(f"{args.stage} acts on a particular system: use --system specify the number (slots list view), or --system new:<version> create")
    if args.target is None:
        args.target = next(iter(slots.VERSION_TARGETS.values()))
    ctx = Context(args.target, workdir=workdir)
    from core.slots_cli import state_path
    slots.apply_layout(ctx.t, slots.load_state(state_path()))
    # 实验性目标：没有 --allow-experimental 时只许 list；要在新建系统记录（commit）之前拦下
    try:
        notice = target.experimental_gate(ctx.t, allow=args.allow_experimental,
                                          readonly=args.stage == "list")
    except target.ExperimentalTarget as exc:
        log.die(str(exc))
    if notice:
        log.warn(notice)
    if record:
        config = record["config"]
        ctx.slot = {"id": sid, "version": record["version"], "system": record["system"],
                    "data": record["data"], "names": dict(record["names"]), "preboot": record.get("preboot")}
        ctx.donor_dir, ctx.donor_auto = system_binding(sid, record, state, args.stage)
        ctx.keep_data = bool(getattr(args, "keep_data", False))
        ctx.llb_mode = getattr(args, "llb", None)
        if ctx.llb_mode == "dfu":           # 装之前就拦下，别等装完才报错
            from core import llb
            llb.check_dfu_allowed(ctx.t["device"])
        ctx.t["features"] = list(config["features"])
        overrides = target.apply_settings(ctx.t, config.get("settings"))
        if overrides:
            log.log("toggle overrides in the system record (slots set --setting): "
                    + ", ".join(f"{k}={v}" for k, v in sorted(overrides.items())))
        if record.get("settings_pending_rootfs") and args.stage in ("build", "boot"):
            log.warn(f"{sid} toggles were changed, but has not yet re-run patch-rootfs: the files on the device are still the old toggles, but the boot bundle was built with the new toggles"
                     f" (TrustCache may not pick up programs still on the device). first patch-rootfs --system {sid}, then build / boot")
        args.jailbreak_mode = config.get("jailbreak_mode")
        args.data_protection = config["data_protection"]
        args.bootargs = config.get("bootargs") or None
        args.features = args.with_features = args.without_features = None
    if args.bootargs:
        # 自定义值整体替换清单默认值；清单 bootargs_required 里的必需项缺了就补上
        try:
            ctx.t["bootargs"], added, overridden, dropped = target.merge_bootargs(
                args.bootargs, ctx.t.get("bootargs_required", ()))
        except target.BootArgsError as exc:
            log.die(str(exc))
        if dropped:
            log.warn(f"custom boot-args has duplicate keys, keeps only the last, removed: {' '.join(dropped)}")
        if added:
            log.log(f"custom boot-args missing required items, added: {' '.join(added)}")
        for want, have in overridden:
            log.warn(f"custom boot-args use {have} overrode a required item {want}, boots with the user values")
    if args.safe_mode:
        ctx.t["bootargs"] += " refract_safe=1"
    if args.data_protection:
        if args.data_protection not in ctx.t.get("data_protection_modes", ("none", "encrypted")):
            log.die(f"{ctx.t['name']} uses encrypted Data")
        ctx.t["data_protection"] = args.data_protection
    if args.n66_ipsw:
        ctx.set_ipsw_input("n66", args.n66_ipsw)
    if args.j96_ipsw:
        ctx.set_ipsw_input("j96", args.j96_ipsw)
    if args.features is not None:
        ctx.t["features"] = _features(args, _split(args.features), ctx.t["features"])
    elif args.with_features or args.without_features:
        ctx.t["features"] = _features(args, ctx.t["features"], ctx.t["features"])
    if args.patches is not None:
        ctx.t["kc_patches"] = [x.strip() for x in args.patches.split(",") if x.strip()]
    if args.exclude is not None:
        ctx.t["exclude"] = list(dict.fromkeys(ctx.t.get("exclude", []) +
                                    [x.strip() for x in args.exclude.split(",") if x.strip()]))
    from core.jailbreak_mode import configure, require_backend
    try:
        requested_mode = getattr(args, "jailbreak_mode", None)
        if requested_mode == "rootless" and "rootless" in (args.without_features or "").split(","):
            raise ValueError("--without rootless conflicts with --jailbreak-mode rootless")
        configure(ctx.t, requested_mode)
        require_backend(ctx.t, args.stage)
    except ValueError as exc:
        log.die(str(exc))
    selection = patchmod.select(ctx.t)
    try:
        require_backend(ctx.t, args.stage,
                        palera1n_active=any(p.id == "kc.palera1n" for p in selection["kc"]))
    except ValueError as exc:
        log.die(str(exc))
    if commit:
        commit()
    flow = Flow(ctx, selection,
                identity_check=not args.no_identity_check)
    return ctx, selection, flow


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    from core import gui_ask
    gui_ask.take_stdin()
    if argv and argv[0] == "llb":
        from core.llb import main as llb_main
        return _backup_after(llb_main(argv[1:]))
    if argv and argv[0] == "slots":
        from core.slots_cli import main as slots_main
        return _backup_after(slots_main(argv[1:]))
    if argv and argv[0] == "serial":
        from core.serial_console import main as serial_main
        return serial_main(argv[1:])
    if argv and argv[0] == "compare":
        from core.compare import main as compare_main
        return compare_main(argv[1:])
    args = build_parser().parse_args(argv)
    if args.stage in ("init", "all"):
        from core.host_deps import check_linux
        check_linux()
    ctx, selection, flow = make_flow(args)

    if args.stage == "list":
        log.log(f"target {ctx.t['name']}  features={ctx.t.get('features')}")
        from core.jailbreak_mode import palera1n_enabled, selected_mode
        if palera1n_enabled(ctx.t) and selected_mode(ctx.t):
            log.log(f"palera1n jailbreak mode={selected_mode(ctx.t)}")
        print(patchmod.summary(selection, ctx.t))
        return 0
    if args.stage != "status":
        from core import keep_awake
        keep_awake.start()

    dispatch = {
        "init": flow.init,
        "ramdisk": lambda: flow.ramdisk(only=True),
        "extract-im4m": flow.extract_im4m,
        "volumes": flow.volumes,
        "rootfs": flow.rootfs,
        "patch-rootfs": flow.patch_rootfs,
        "rootfs-finalize": flow.rootfs_finalize,
        "update": lambda: _update(args, ctx, selection),
        "build": flow.build,
        "boot": flow.boot,
        "install": flow.install,
        "all": flow.all,
        "status": flow.status,
    }
    try:
        dispatch[args.stage]()
    except BaseException:
        # 代次切换后的记录属于另一代，不能往里记
        if ctx.slot and args.stage == "all" and not getattr(ctx, "generation_switched", False):
            _record_partial_all(ctx, getattr(flow, "done_stages", ()))
        raise
    finally:
        flow.close()
    if ctx.slot:
        record_stage(ctx, args.stage)
    return _backup_after(0)


def _update(args, ctx, selection):
    from core import online
    if ctx.t["version"] != "macos12":
        log.die("online update only supports macOS")
    if args.rollback:
        online.rollback(ctx, selection, args.host, args.port)
    else:
        online.update(ctx, selection, args.host, args.port, args.yes, args.adopt)
        if args.yes:                         # 开关改过的，文件也换好了
            from core import slots
            from core.slots_cli import state_path
            slots.mutate(state_path(), lambda st: slots.clear_settings_pending(st, ctx.slot["id"]))


def _backup_after(code):
    """成功结束时，这次运行写过设备就再备份一次 state/（没写过不做事）。原样返回退出码。"""
    if not code:
        from core import state_backup
        state_backup.after()
    return code


def _record_partial_all(ctx, done):
    """all 中途失败（多为最后的启动）：已经完成的安装、构建照样记账，不因启动失败把系统记成未装。"""
    try:
        for stage in ("install", "build"):
            if stage in done:
                record_stage(ctx, stage)
        if "install" in done:
            _backup_after(0)            # 设备已经写完，只是后面的构建或启动没成
    except Exception as exc:
        log.warn(f"recording the completed stage failed: {exc}")


def record_stage(ctx, stage):
    """阶段完成后记账：补丁写完即已装；启动包按 boot.json 记下输入哈希。"""
    from core import slots
    from core.slots_cli import state_path, boot_sha
    from core.flow import rootfs_complete
    sid = ctx.slot["id"]
    if stage in ("patch-rootfs", "install", "all"):
        # rootfs 必须完整写完过（完成标记）才记已装；已记为已装的（早于标记功能装的）只补跑补丁时保持
        if rootfs_complete(ctx) or slots.load_state(state_path())["systems"][sid]["installed"]:
            slots.mutate(state_path(), lambda st: slots.clear_settings_pending(slots.record_installed(st, sid), sid))
            log.log(f"{sid} now marked installed")
        else:
            log.warn(f"{sid} rootfs was not fully written (missing the completion marker): not marked installed, re-run first rootfs or install")
    boot_json = ctx.wk("boot.json")
    if stage in ("build", "boot", "all") and os.path.isfile(boot_json):
        with open(boot_json, encoding="utf-8") as stream:
            sha = boot_sha(json.load(stream))
        slots.mutate(state_path(), lambda st: slots.record_boot(st, sid, sha))


def _terminate_as_interrupt(signum, frame):
    # GUI 的「取消」发 SIGTERM。默认处理会直接退出、不跑 finally，留下占端口的 iproxy；
    # 按 Ctrl-C 处理，让 flow.close() 照常收尾。并行 worker 被进程池结束时直接退出，不刷 traceback。
    if os.getpid() != _MAIN_PID:
        os._exit(1)
    raise KeyboardInterrupt


_MAIN_PID = os.getpid()


def _return_ownership(repo):
    """经 sudo 运行时（Linux），生成的文件（构建产物、__pycache__、工具编译结果…）归 root，之后不经 sudo 的阶段就写不进去。
    退出前把整个仓库里的文件属主还给调用 sudo 的用户（不进入挂载点）。"""
    uid, gid = os.environ.get("SUDO_UID"), os.environ.get("SUDO_GID")
    if os.geteuid() != 0 or not uid or not gid:
        return
    uid, gid = int(uid), int(gid)
    for current, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if not os.path.ismount(os.path.join(current, d))]
        for name in [*dirs, *files, None]:
            path = current if name is None else os.path.join(current, name)
            try:
                if os.lstat(path).st_uid != uid:
                    os.lchown(path, uid, gid)
            except OSError:
                pass


if __name__ == "__main__":
    import signal
    sys.stdout.reconfigure(line_buffering=True)          # 输出进管道时默认攒着，会等到退出才一起冒出来
    signal.signal(signal.SIGTERM, _terminate_as_interrupt)
    import atexit
    atexit.register(_return_ownership, os.path.dirname(os.path.abspath(__file__)))
    try:
        sys.exit(main())
    except log.Die as e:
        sys.exit(e.code if isinstance(e.code, int) else 1)
    except KeyboardInterrupt:
        sys.exit(130)
