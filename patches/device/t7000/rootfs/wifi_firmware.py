"""BCM4345 B1 的 Wi-Fi / 蓝牙固件目录，取自本机。"""
import os

from core.overlay import SourceItem, SourceOverlay
from patches.lib.model import hw


NVRAM = ("m__m-3.7", "m__m-5.1", "t__m-3.7", "u__m-3.7")     # N56 / N61 的 12.5.8 各带这四份 NVRAM


def b1_files(ctx):
    """该机型板上的 B1 固件文件名（N56 是 barbera.*，N61 是 tempranillo.*，N102 是 bacchus.*；目录布局相同）。
    NVRAM 份数按机型：iPod touch 6 的 12.5.8 只带 V-u__m-3.7 一份，设备文件里用 wifi_nvram 写明。"""
    prefix = hw(ctx)["wifi_firmware"]
    return (*(f"{prefix}.{ext}" for ext in ("trx", "clmb", "txcb")),
            *(f"P-{prefix}_M-CORO_V-{variant}.txt" for variant in hw(ctx).get("wifi_nvram", NVRAM)))


class WifiFirmware(SourceOverlay):
    id = "rootfs.wifi_firmware"
    feature = "wifi"
    scope = "device"
    note = "this device B1 Wi-Fi / the Bluetooth firmware directory"
    items = (
        SourceItem(
            source="device_s1:usr/share/firmware/wifi/C-4345__s-B1",
            dest="usr/share/firmware/wifi/C-4345__s-B1",
            op="copy",
            depends_on_signing=False,
        ),
    )

    def apply(self, ctx, art=None):
        ctx.verify_device_system(ctx.ssh)
        names = b1_files(ctx)
        if ctx.donor_dir:
            # 快照模式：B1 固件从本地快照复制，这里只检查快照中的文件非空。
            base = os.path.join(ctx.donor_dir, "usr/share/firmware/wifi/C-4345__s-B1")
            for name in names:
                if not os.path.getsize(os.path.join(base, name)) > 0:
                    raise SystemExit(f"donor in the snapshot B1 the firmware is empty: {name}")
        else:
            base = "/mnt1/usr/share/firmware/wifi/C-4345__s-B1"
            ctx.ssh.sh(" && ".join(f'test -s "{base}/{name}"' for name in names))
        super().apply(ctx, art)
