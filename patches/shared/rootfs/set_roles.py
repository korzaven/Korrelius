# -*- coding: utf-8 -*-
"""卷卸载后设置目标 System/Data 的 role。只有原机那一对卷（s1/s2，覆盖安装时也是）带 role，别的卷写 0：
原机 15 按 role 找卷，容器里多一对就反复重启。refract 的 iOS 按设备树卷表找卷，不看 role。

macOS（volumes.volume_group）的内核和 apfs_boot_util 靠 role 认卷组，装在哪都要写，连同卷组一起写。

原机卷不带 role 时（iPod touch 6 的 12.5.8 刷机后 s1、s2 都是 0），容器里就没有 System role：15 的 fsck -q 用
APFS.framework 的 APFSContainerGetBootDevice 找开机容器，它只认 role 含 System 的卷，找不到就报
"failed to get boot container"、退出 8，launchd 随即 panic（boot task failure: fsck - exited due to exit(8)）。
这时 role 写给装上的这一对（不是原机那一对：按 role 找 Data 的程序会找到它自己的 Data，不会去碰原机的加密 Data）。
容器里已有别的卷带 System role（原机卷带 role 的机器）时照旧写 0。"""
from core import apfs as apfs_mod
from core.apfs import Apfs
from core.patch import Patch
from core.slots import ORIGINAL_SLICES


class RootfsSetRoles(Patch):
    id = "rootfs.set_roles"
    layer = "rootfs"
    role = "finalize"
    feature = "core"
    scope = "device"
    after = ("rootfs.finish",)
    last = True          # apply() 里 installation.close() 卸载 System/Data，必须是 finalize 最后一步
    note = "write only to the original device volume pair System/Data role, write the rest 0"

    def apply(self, ctx, art=None):
        if ctx.t["volumes"].get("single_volume"):
            from core import log
            log.log("single_volume: skip set_roles (single volume, no write System/Data role)")
            return
        ctx.installation.close()
        mounts = ctx.t["mounts"]
        system, data = mounts["system_b"], mounts["data_b"]
        if ctx.t["volumes"].get("volume_group"):
            # inode 空间在建卷时已切到高位（flow._slot_prepare_volumes），这里补角色、特性位与卷组 UUID
            Apfs(ctx).update_superblocks({
                system: dict(role=1, features_or=apfs_mod.VOLGRP_SYSTEM_INO_SPACE, volume_group=data),
                data: dict(role=0x40, features_or=apfs_mod.VOLGRP_SYSTEM_INO_SPACE, volume_group=data),
            }, write=True)
            return
        apfs = Apfs(ctx)
        holder = apfs.slice_by_role(1)
        # 装在别的分区、容器里又没有别的卷带 System role 时，这一对自己带 role（覆盖原机 System 的照旧）
        own_roles = system not in ORIGINAL_SLICES and (holder is None or holder == system)
        if own_roles:
            from core import log
            log.log(f"the container has no other volume group System role (the original device volume lacks role): s{system}/s{data} write System/Data role, "
                    "15 fsck rely on it to find the boot container")
        apfs.update_superblocks({
            system: dict(role=1 if system in ORIGINAL_SLICES or own_roles else 0),
            data: dict(role=0x40 if data in ORIGINAL_SLICES or own_roles else 0),
        }, write=True)
