# iPod touch 6 (`n102`)

iPod7,1, N102AP, A8 (T7000, CPID 0x7000, BDID 0x10), 1 GB RAM, 4-inch 640×1136 @2x. Last official system: iOS 12.5.8 (16H88).

Status: **boots to SpringBoard on iOS 15.8.8 (19H422), tethered; validated end-to-end on one unit** (2027-01-01). Only `n102-ios15` exists. Added on branch `ipod-n102`.

## Recipe (iOS 15.8.8, 19H422)

| Part | Source | Why |
| --- | --- | --- |
| Kernel | J96 (iPad mini 4) 15.8.8 `kernelcache.release.ipad5` | Same as N56/N61 15. Already contains **AppleCS42L81Audio 550.3** and **AppleCS35L19Amp 550.3**, the iPod's codec and speaker amp. |
| Native drivers moved in | iPod's own 12.5.8 `kernelcache.release.n102`: AppleD2186PMU, ApplePinotLCD, AppleChestnutDisplayPMU | J96 has D2207PMU and an eDP panel; the iPod has a D2186 PMU and a Pinot MIPI panel like the iPhone 6. |
| Userland | iPhone SE (N69, iPhone8,4) 15.8.8, `098-68807-067.dmg` | refract's rule: an A9 iPhone with the same screen. Plan B: iPod touch 7 (N112) `098-68748-067.dmg`. |
| Volume table | N69 15.8.8 DeviceTree `/filesystems/fstab` | iOS 12 device trees (N61, N102) have no `/filesystems` node; without it iOS 15 never mounts Data at `/private/var` (root stays `ro` by design → errno 30 everywhere). |
| SEP | iPod's own 12.5.8 SEP via refract's legacy SEP bridge | as N56/N61 |

## Bring-up: what it took to actually boot

Three problems stood between "kernel loads" and "home screen", each found from on-device evidence (panic logs, disassembly of the stock binaries):

1. **`fsck` / volume roles → `launchd` panic.** The kernel booted and panicked ~6 s in with
   `userspace panic: boot task failure: fsck - exited due to exit(8)`. iOS 15's `fsck -q` finds the boot
   container through `APFSContainerGetBootDevice`, which only recognises a volume carrying the APFS
   **System** role. A Finder restore of 12.5.8 leaves every volume role-less (`role 0`), so the lookup
   found nothing and returned 8. Fix: `patches/shared/rootfs/set_roles.py` gives the installed iOS 15
   System/Data pair their roles when the container has none, leaving the stock iOS 12 volumes untouched.
2. **Activation with a dead Wi-Fi chip.** The device came up `Unactivated` and stuck at the Hello screen;
   USB activation failed on-device with `-42052` (FairPlay signature), and the chip can't reach a network.
   `mobileactivationd` contains Apple's own **hactivation** short-circuit (`"Hactivation is enabled, short
   circuiting activation state to Activated."`), gated by an enable-check that returns false on production
   fuses. Fix: force that check true (8-byte patch at the getter, 8 callers) in the activation step,
   re-signed and trust-cached. Opt-in via `"hactivation": True` in `devices/n102.py`. For owners of
   devices that cannot activate; not an Activation Lock bypass.
3. **`watchdogd` crash-loop.** After boot, `watchdogd` hit `EXC_BREAKPOINT` every 10 s. It finds the
   primary power chip by the `IOPMUPrimary` property, which the A8 12.5.8 kernels never set on
   `AppleD2186PMU` (confirmed: `IOPMUPrimary` appears nowhere in either the iphone7 or n102 12.5.8 kernel).
   Fix: add it in the driver transplant (`patches/device/t7000/kc/native.py`), exactly as the A7 path
   already did for `AppleD2089PMU`. Fixes all of refract's A8 targets.

## Hardware vs N61 (from the 12.5.8 device trees and kernels)

- N61 only: baseband (n41), Touch ID (mesa), NFC (stockholm), vibrator drv2604, ALS ct819, charger sn2400, gas gauge bq27540, codec cs42l67.
- N102 only: codec `audio-control,cs42l81`, touch `multi-touch,n102`.
- Shared: pmu d2186, `lcd,pinot`, `display-pmu,chestnut`, backlight lm3534, speaker amp cs35l19, adbe0, BCM4345 Wi-Fi/BT.
- The N102 12.5.8 kernel's kext set is the iphone7 kernel's minus the N61-only parts, plus AppleCS42L81Audio and AppleMultitouchSPIN102.

## Values in `devices/n102.py` and where they come from

| Key | Value | Evidence |
| --- | --- | --- |
| product_id | `610d7a6bff211f3c5d3abc39ffb51c930cd0d874` | DeviceTree.n102ap `/product/product-id` (same parser reproduces N61's value from N61's tree) |
| touch / fallback | `multi-touch,n102` / `multi-touch,j96` | node at `arm-io/spi2/multi-touch`, same path as N61 |
| touch_merge | `C1F58,1` | 12.5.8 AppleMultitouchSPIN102 personality (N61 `C1F59,1`, N56 `C1F5A,1`) |
| wifi_firmware / wifi_nvram | `bacchus` / `("u__m-3.7",)` | 12.5.8 rootfs `usr/share/firmware/wifi/C-4345__s-B1/`: `bacchus.{trx,clmb,txcb}` + one `P-bacchus_M-CORO_V-u__m-3.7.txt` (iPhones ship four NVRAM files) |
| regulatory | `{"A1574": "A"}` | single image `RegulatoryInfo-N102AP_2only_@2x~iphone.png`, no A/B |
| hactivation | `True` | Wi-Fi chip dead → can't activate with Apple; see bring-up §2 |
| thermal | `None` (patch excluded) | 12.5.8 ThermalMonitor is byte-identical to N56/N61's (sha256 `e183e798e323904a…`) and contains the N102 class `tm0f077a4571c1177f8b9399c0dc4843a4` = "tm"+md5("N102"); the product-ID compare is still to be found |
| cl_platform | `None` (motion excluded) | CoreLocation hardware enum not looked up yet |
| donor_whitelist | N102 paths | all present in the 12.5.8 rootfs except factorydata and sep-firmware.img4, which only exist on a restored device |

## Kernel addresses (`patches/device/t7000/kc/native.py`)

native.py hard-codes addresses in the iphone7 12.5.8 kernel. `kernelcache.release.n102` is the same XNU build with a different layout, so every one of them was located again (`N102_MOVE`, used through `k12()`):

- Method: masked instruction windows (branch targets, ADR/ADRP pages, literal loads and imm12 fields masked), then each pair re-checked over 32 instructions forward and 8 back.
- XNU core and AppleARMPlatform watchdog: −0x24000 (all 32/32 and 8/8).
- AppleD2186PMU: +0x67d8 (32/32, 8/8).
- `__DATA` watchdog command table: −0x90000 (3/3 code references). `_sysctl__kern_children` / `_sysctl__debug_children`: −0x91000 (160/165 and 33/38 `oid_parent` pointers agree).
- AppleARMFunctionCharger helpers in AppleARMPMU: 1–3 at +0xa5c40, 5 at +0xa5c28. Helper 4 (`w2 = 8`) was dead-stripped from the N102 kernel (`udf` padding in its place) and is not needed.
- `versions.SOURCES12["n102"] = (0xfffffff007c8cd60, 0xfffffff007cb76c0)`.

## Excluded for now (`ports/n102.py`)

`kc.touchid`, `rootfs.nfc` (no hardware), `rootfs.motion` (needs `cl_platform`), `rootfs.thermal` (needs the product-ID compare). Baseband and factorydata drop out with the `baseband` feature, as on Wi-Fi iPads.

## Confirmed on-device (one unit, iOS 15.8.8)

- **Working:** boot to SpringBoard, display, multitouch, camera, audio/speaker, buttons, storage, SEP,
  activation (hactivation). **Battery fully reports** — 1080 mAh design capacity, voltage, temperature,
  charge state, charger detection (the "no gas gauge" risk below is resolved).
- **Dead on this unit:** Wi-Fi / Bluetooth — the physical chip is broken; bring-up on a good chip is untested.

## Open risks / unverified

- `uart_fifo` writes N56's FIFO values; assumed identical on the iPod (same A8 UART), not verified. Affects the motion coprocessor link only.
- Accelerometer/motion and ambient light are not transplanted.
- Byte-patches written against the N66/N71 userland (bluetoothd, camera, activation) are applied to the N69 binaries; the build stops with a clear error if a site doesn't match.
