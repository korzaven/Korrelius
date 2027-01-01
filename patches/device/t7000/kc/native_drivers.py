"""电源管理、充电、显示供电、面板、震动、音频驱动从原机 12.5.8 搬进来，触摸、串口换成原机的参数。

引擎会给驱动区扩容，原有驱动跟着挪位：按原版地址改内核的步骤都放在前面，Wi-Fi 在后面。
"""
from patches.device.t7000.kc import native_build
from patches.lib.epitaxy.classes import port
from patches.lib.kernel.step import KernelStep


class NativeDrivers(KernelStep):
    id = "kc.native_drivers"
    versions = ("ios14", "ios15")
    after = ("kc.boot_volumes", "kc.checkra1n", "kc.legacy_sep", "kc.rtbuddy_legacy", "kc.touchid", "kc.paleinfo_runtime",
             "kc.palera1n", "kc.ssv_livefs")
    note = "the original device driver: power management D2186, charging SN2400, display power Chestnut, panel Pinot, vibration DRV2604, audio CS42L67 (N61 13, 14 contains no audio); touch parameters"

    def ahead(self, ctx):
        port.ahead("patches.device.t7000.kc.native", REFRACT_NATIVE=f"{ctx.native}-{ctx.t['version'][3:]}")

    def build(self, ctx, source, work):
        return dict(output_kernel=native_build.step(ctx, source, int(ctx.t["version"][3:])))
