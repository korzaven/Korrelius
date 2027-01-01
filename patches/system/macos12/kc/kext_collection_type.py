"""已加载 kext 的集合种类报 Primary（kernelmanagerd 按 bundle id 查路径，磁盘图标要用）。"""
import struct

from patches.lib.kernel.step import KernelStep
from patches.system.macos12.kc import _sites


class KextCollectionType(KernelStep):
    id = "kc.kext_collection_type"
    feature = "macos"
    note = "already loaded kext the metaclass reports Primary (kernelmanagerd by bundle id look up the path, the disk icon should use)"

    def edit(self, ctx, ed):
        cfg = _sites.load(ctx, "KEXT_COLLECTION_TYPE")
        names, old, new = cfg["names"], cfg["old"], cfg["new"]
        kernel, data = ed.kernel, ed.data
        if kernel.read(old, 3) != b"??\0" or kernel.read(new, 8) != b"Primary\0":
            raise ValueError("kext metaclass name-table string changed")
        off = kernel.offset(names + 8, 8)                       # 表按 kc_type + 1 索引，改 kc_type 0 那项
        if struct.unpack_from("<Q", data, off)[0] != old:
            raise ValueError("kext metaclass name-table entry changed")
        struct.pack_into("<Q", data, off, new)
