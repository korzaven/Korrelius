"""iPod touch 6（N102AP，iPod7,1）：机型自身，与装哪个系统无关。

native  原机最后一个官方系统。s1/s2 上的就是它；iBSS/iBEC、SEP 固件、开机 logo 与 donor 快照都从这里取。
slices  原机分区：系统、数据。iPod 没有基带，也就没有基带卷（上机后以 slots identify 为准）。

硬件取自本机 12.5.8（16H88）IPSW 的 DeviceTree.n102ap 与 kernelcache.release.n102，对照 N61：
  有：arm-io,t7000 / pmu,d2186 / multi-touch,n102 / audio-control,cs42l81 / audio-control,cs35l19 /
      lcd,pinot / display-pmu,chestnut / backlight,lm3534 / BCM4345（C-4345__s-B1，前缀 bacchus）
  没有：基带、Touch ID（mesa）、NFC（stockholm）、震动（drv2604）、环境光（ct819）、
        充电 IC（sn2400）、电量计（bq27540）
12.5.8 内核是 kernelcache.release.n102（不是 N56/N61 共用的 iphone7），驱动版本相同、排布不同，地址见 kc/native.py。
J96 的 15.8.8 内核自带 AppleCS42L81Audio 与 AppleCS35L19Amp，所以音频不用从原机搬。
"""

DEVICE = {
    "id": "n102",
    "name": "iPod touch (6th generation)",
    "soc": "t7000",
    "model": "n102ap",
    "product": "iPod7,1",
    "pmu": "d2186",
    "product_id": "610d7a6bff211f3c5d3abc39ffb51c930cd0d874",      # 设备树 /product 的 product-id
    "cl_platform": None,            # CoreLocation 的硬件枚举：还没查（rootfs.motion 先排除）
    "touch": "multi-touch,n102",
    "touch_fallback": "multi-touch,j96",
    "touch_merge": "C1F58,1",       # 触摸 personality 的 mt-merge-personality（12.5.8 AppleMultitouchSPIN102）
    "wifi_firmware": "bacchus",     # Wi-Fi B1 固件文件名前缀（usr/share/firmware/wifi/C-4345__s-B1/bacchus.*）
    "wifi_nvram": ("u__m-3.7",),    # 12.5.8 的 C-4345__s-B1 里只有 P-bacchus_M-CORO_V-u__m-3.7.txt 一份 NVRAM（iPhone 是四份）
    "baseband": None,
    "codec": "CS42L81",
    "charger": None,
    # 法规图只有一张 RegulatoryInfo-N102AP_2only_@2x~iphone.png，不分 A/B；A 表示不用换
    "regulatory": {"variants": {"A1574": "A"}, "suffix": "_2only_@2x~iphone.png"},
    # 热管理：12.5.8 ThermalMonitor 与 N56/N61 逐字节相同（sha256 e183e798…），本机产品类 tm+md5("N102") 在里面；
    # 产品 ID 比较还没查，rootfs.thermal 先排除
    "thermal": None,
    "memory": {"base": 0x800000000, "size": 0x40000000},
    # Wi-Fi 芯片坏了，连不上网也无法向苹果激活（USB 激活报 -42052，设备端 FairPlay 签名失败）。
    # 打开后 rootfs.activation 把 mobileactivationd 的 hactivation 开关改成恒真，激活状态短路成 Activated
    # （苹果自带的 Hactivation 路径，不联网、不伪造记录），开机直接进桌面，不卡激活。
    "hactivation": True,

    "native": {
        "version": "12",
        "profile": "n102",
        "build": "16H88",
        "ipsw": "iPodtouch_12.5.8_16H88_Restore.ipsw",
        "rootfs_entry": "038-87235-065.dmg",
    },
    "slices": {"system": 1, "data": 2},
    # 覆盖 s1 前要快照下来的原机文件（路径都在 12.5.8 系统镜像里核对过，factorydata 与 sep-firmware 只在设备上）
    "donor_whitelist": (
        # 版本确认：覆盖前必须能读到本机版本，用于校验快照来源
        "System/Library/CoreServices/SystemVersion.plist",
        # Wi-Fi B1 固件
        "usr/share/firmware/wifi/C-4345__s-B1",
        # 蓝牙工具
        "usr/sbin/BlueTool",
        # 触摸与机型文件
        "usr/share/firmware/multitouch/N102.mtprops",
        "System/Library/LaunchDaemons/com.apple.jetsamproperties.N102.plist",
        "System/Library/Frameworks/MediaToolbox.framework/N102",
        "System/Library/PrivateFrameworks/ACTFramework.framework/N102",
        "System/Library/ProductDocuments/RegulatoryImages",
        "System/Library/Watchdog/ThermalMonitor.bundle/N102AP.bundle/Info.plist",
        "Library/Audio/Tunings/N102",
        # 出厂校准数据
        "System/Library/Caches/com.apple.factorydata",
        # SEP 固件（ramdisk.SEP_FIRMWARE、finish 阶段 cp，加密 Data 与 systembag 依赖）
        "usr/standalone/firmware/sep-firmware.img4",
        # 蓝牙守护进程（bluetoothd 补丁的来源）
        "usr/sbin/bluetoothd",
    ),

    "ramdisk": {"version": "12.5.8", "password": "alpine", "port": 2225},
}
