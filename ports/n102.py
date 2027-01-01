"""iPod touch 6（N102）能装的系统。键是 systems/ 下的系统名。

只做 15：J96 15.8.8 内核 + 屏幕相同（4 英寸 640×1136 @2x）的 A9 iPhone SE（N69）系统镜像，卷表取自 N69 的设备树
（没有基带卷，Baseband-Data 由 dt.base 去掉）。从没在设备上跑过，标实验性。
16 没做：没有哪台 4 英寸设备跑过 iOS 16，16 的用户态是 iPhone 8 一类。
写法和 ports/t7000.py 的 15 一样，只是不经 ports()：那里会顺带登记 13、14，N69 的那两份 IPSW 没有收录。

iPod 没有的硬件，对应补丁先排除：
  kc.touchid      没有 Touch ID
  rootfs.nfc      没有 NFC
  rootfs.motion   CoreLocation 的硬件枚举（cl_platform）还没查
  rootfs.thermal  12.5.8 ThermalMonitor 里本机产品 ID 的比较还没查
基带（含 factorydata）随 baseband 功能一起不选，和 Wi-Fi 版 iPad 一样。
"""
from ports.donors import donor

BUILD = "19H422"
USERLAND = "n69"

PORTS = {
    "ios15": {
        "experimental": True,
        "features": ["core", "wifi", "bluetooth", "palera1n", "rootless"],
        "userland": USERLAND,
        "source_profiles": {USERLAND: donor(USERLAND, BUILD), "j96": donor("j96", BUILD)},
        "derived": {"kernel": f"j96-{BUILD}/KernelCache", "trustcache": f"{USERLAND}-{BUILD}/StaticTrustCache",
                    "fstab_dt": f"{USERLAND}-{BUILD}/DeviceTree.jsonc"},
        "default_placement": "new",
        "refract_boot_logo": False,          # boot_art 没有 640×1136 的图（bootlogo.PANELS 没有 N102），用原机 IPSW 的苹果原标
        "exclude": ["kc.touchid", "rootfs.nfc", "rootfs.motion", "rootfs.thermal"],
    },
}
