"""激活用的 UIK 改用 SEA 引用密钥：15 起 mobileactivationd 让 SEP 维护系统 UIK，原机 12 的 SEP 固件不支持（AppleKeyStore selector 43 失败）。

- bump / commit 走静态链入的 aks_system_key_operation(2, op)：每处调用把 mov w0,#2 改成 #-2，bl 改到 SecKeyCopySystemKey 的存根，op 仍在 x1。
- 加载 /usr/lib/refract-mobileactivation.dylib（activation.m），接管 SecKeyCopySystemKey：type 2 / 3（已提交、待提交的 UIK）和 -2 用
  系统容器 Library/uik 里存的引用密钥，生成参数同 14；其余类型照旧。
- 各系统的地址和 activation.m 在 system/<系统>/rootfs；存取引用密钥的部分都一样，在 activation.h。
- 15 另有自己的 copy_uik，入口也接到 SecKeyCopySystemKey 的存根，w0 的 0x40000000 位标出是它调的。
- 16 自带的 legacy UIK 路径只认 Library/uik/uik.pem，不建这个文件就不会触发。type 9（DAK）不管，失败只记日志。
"""
import hashlib
from pathlib import Path
import struct
from typing import NamedTuple

from core.iosbuild import build_macho, classic_fixups
from core.overlay import SourceItem, SourceOverlay
from patches.lib.epitaxy import isa
from patches.lib.model import hw
from patches.lib.userland import macho_patch

DAEMON = "usr/libexec/mobileactivationd"
LIBRARY = "usr/lib/refract-mobileactivation.dylib"
BASE = 0x100000000


class Site(NamedTuple):
    """一个系统的 mobileactivationd：原件、两个函数、UIK 调用点。"""
    sha256: str
    operation: int          # aks_system_key_operation
    stub: int               # SecKeyCopySystemKey 的存根
    calls: tuple            # bl aks_system_key_operation
    w0: int = 16            # mov w0,#2 在 bl 前多少字节；mov w1 紧跟其后
    copy_uik: tuple = ()    # copy_uik 的 (文件偏移, 原来开头 8 字节)
    hactivation: int = 0    # hactivation 开关常函数的文件偏移（开头 stp x20,x19 / stp x29,x30）；0 表示这个版本没填


def patch_data(source, site, hactivate=False):
    if hashlib.sha256(source).hexdigest() != site.sha256:
        raise ValueError("mobileactivationd not the original of this version")
    data = bytearray(source)
    if hactivate:
        # 没有网络、无法向苹果激活的机型（Wi-Fi 坏的 iPod touch 6）用苹果自带的 hactivation：
        # 把判断 hactivation 是否开启的常函数（8 个调用点共用）改成恒真 `mov w0,#1; ret`，
        # 激活状态直接短路成 Activated，不联网、不伪造激活记录；入口 stp/stp 还没压栈，提前 ret 不破坏栈。
        if not site.hactivation:
            raise ValueError("of this version mobileactivationd not filled hactivation offset")
        macho_patch.edit(data, ((site.hactivation, 0xa9be4ff4, 0x52800020),        # stp x20,x19 → mov w0,#1
                                (site.hactivation + 4, 0xa9017bfd, 0xd65f03c0)),    # stp x29,x30 → ret
                         "mobileactivationd")
    for call in site.calls:
        argument = call - site.w0 - BASE
        if (struct.unpack_from("<I", data, argument + 4)[0] & ~(3 << 5)) != 0x52800001:         # mov w1, #1/#2
            raise ValueError(f"UIK the call site changed: {call:#x}")
        macho_patch.edit(data, ((argument, 0x52800040, 0x12800020),                              # mov w0, #2 → #-2
                                (call - BASE, isa.bl(call, site.operation), isa.bl(call, site.stub))), "mobileactivationd")
    if site.copy_uik:
        offset, before = site.copy_uik
        code = struct.pack("<2I", 0x32020000, isa.b(BASE + offset + 4, site.stub))              # orr w0, w0, #0x40000000; b 存根
        macho_patch.edit(data, ((offset, before, code),), "mobileactivationd")
    macho_patch.add_library(data, LIBRARY)
    return data


class Activation(SourceOverlay):
    feature = "core"
    note = "the activated one UIK switch to SEA referenced key"
    site = adapter = None           # 各系统填：Site、activation.m
    items = (SourceItem(source="patch:daemon", dest=DAEMON, op="copy", depends_on_signing=True, mode=0o755, uid=0, gid=0),
             SourceItem(source="patch:library", dest=LIBRARY, op="copy", depends_on_signing=True, mode=0o755, uid=0, gid=0))

    def patch(self, ctx, name, item):
        output = Path(ctx.wk("activation")) / Path(item.dest).name
        output.parent.mkdir(parents=True, exist_ok=True)
        if name == "library":
            build_macho(self.adapter, output, f"{ctx.t['version'][3:]}.0", "-Os", frameworks=("Foundation", "Security"), dylib="/" + LIBRARY,
                        cflags=("-fobjc-arc", "-Wl,-not_for_dyld_shared_cache", "-Wl,-undefined,dynamic_lookup", *classic_fixups(),
                                "-include", str(Path(__file__).with_name("activation.h"))))
        else:
            output.write_bytes(patch_data((Path(ctx.mount_userland()) / DAEMON).read_bytes(), self.site,
                                          hactivate=bool(hw(ctx).get("hactivation"))))
        macho_patch.sign(output, macho_patch.PRESERVE, *macho_patch.PAGE_4K, verify=True)
        return str(output)
