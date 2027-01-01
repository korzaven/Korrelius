"""电池健康度，官方停在 iOS 12 的机型都用（device/s5l8960x、t7000 各挂一份）。

系统用“标称容量 / 设计容量”算百分比。标称容量在电量计的 0x72 寄存器，固件 0x501 起才有；J72 的是 0x315，系统就不报这一项，
设置里一直转圈。固件太旧时改报老寄存器 0x0e 的满电可用容量，够新的照旧。这是估算：两个数都不计大电流放电的损耗，
Air 2（0x502）上标称容量是满充容量的 1.048 倍，J72 上满电可用容量是 1.050 倍。
iPad 的设置本来不显示这一页，要装 BatteryHealthEnabler 之类的插件。
"""
import struct

from core.overlay import SourceOverlay

IMAGES = ("/System/Library/UserEventPlugins/AppleHDQGasGauge.plugin/AppleHDQGasGauge",
          "/System/Library/Extensions/AppleHDQGasGaugeControl.kext/PlugIns/AppleHDQGasGaugeHID.plugin/AppleHDQGasGaugeHID")
CMP_501, CMP_X9_501, CSEL = 0x7114051f, 0x7114053f, 0x1a882128      # cmp w8/w9, #0x501；csel w8, w9, w8, hs
FULL_AVAILABLE = 0x2e               # 满电可用容量在标称容量后面 0x2e 字节（13～16 相同）


def report_either(words):
    """words：读版本、比较、跳走、读标称容量这 6 条（adrp、ldrh、cmp、b.lo、adrp、ldrh），不是就返回 None。"""
    page, version, compare, skip, page2, nominal = words
    if (compare != CMP_501 or skip & 0xff00001f != 0x54000003 or page != page2 or page & 0x9f00001f != 0x90000008
            or version & 0xffc003ff != 0x79400108 or nominal & 0xffc003ff != 0x79400108):
        return None
    return page, version | 1, CMP_X9_501, nominal | 1, nominal + (FULL_AVAILABLE // 2 << 10), CSEL


class BatteryHealth(SourceOverlay):
    versions = ("ios13", "ios14", "ios15", "ios16")
    note = "the fuel-gauge firmware is too old, when there is no nominal capacity, the full-charge available capacity is used instead, battery health can be computed"

    def cache_edits(self, ctx, cache):          # 16 直接给目标自己的缓存，13～15 走 located_edits
        return self.located_edits(ctx, cache) if ctx.t["version"] == "ios16" else ()

    def located_edits(self, ctx, cache):
        edits = []
        for path in IMAGES:
            text = cache.images[path].sections[("__TEXT", "__text")]
            data = bytes(cache.read(text["vm"], text["size"]))
            words = struct.unpack(f"<{len(data) // 4}I", data)
            found = [(n, new) for n in range(len(words) - 5) if (new := report_either(words[n:n + 6]))]
            if len(found) != 1:
                raise ValueError(f"{path}: found the code reporting nominal capacity {len(found)} places, should be 1 places")
            n, new = found[0]
            edits.append((text["vm"] + 4 * n, data[4 * n:4 * n + 24], struct.pack("<6I", *new)))
        return edits
