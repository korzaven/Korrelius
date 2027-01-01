# Korrelius — changes over refract

Korrelius is forked from [refract](https://github.com/CelestialSayuki/refract) at commit `b35d488`.
Per the GPLv3, this file records what Korrelius changed. The refract engine and its existing device
support are unchanged except where noted; the fixes below are additive.

## New: iPod touch 6 (iPod7,1 / N102, A8 / T7000) target

- **`devices/n102.py`** *(new)* — device definition: SoC `t7000`, model `n102ap`, 1 GB RAM, the N102
  touch/Wi‑Fi/codec identifiers, no baseband/charger/vibrator, native iOS 12.5.8 (`16H88`) profile, the
  donor whitelist, and the SSH ramdisk settings. Also sets `"hactivation": True` (see below) and
  `"wifi_nvram"` (the single NVRAM file this board ships, vs four on the iPhones).
- **`ports/n102.py`** *(new)* — the iOS 15 port recipe: iPhone SE (`n69`) 19H422 userland + iPad mini 4
  (`j96`) 15.8.8 kernel + the device's own iOS 12 SEP via the legacy‑SEP bridge, with the hardware that
  this board lacks excluded (`touchid`, `nfc`, `motion`, `thermal`).
- **`ports/ipsw_sources.py`** — added Apple source entries (URL + SHA‑256 + size) for
  `iPodtouch_12.5.8_16H88` and `iPhone_4.0_64bit_15.8.8_19H422`, and the `iPodtouch` / `iPhone_4.0_64bit`
  IPSW families.
- **`ports/donors.py`** — registered the iPhone SE 19H422 rootfs DMG as a donor.
- **`docs/n102/`** *(new)* — the technical write‑up and the evidence (kernel address mapping method,
  device‑tree diffs, driver transplant, the fixes below).

## Device‑tree and kernel adaptation for A8 without the iPhone's extras

- **`patches/device/t7000/dt/compatible.py`** — return cleanly when there is no `stockholm` (NFC) node,
  which the iPod lacks, instead of dereferencing it.
- **`patches/shared/kc/carry/versions.py`** — added the N102 iOS 12 merged‑kernelcache source window.
- **`patches/device/t7000/kc/native.py`** — map every hard‑coded iPhone‑7 (`kernelcache.release.iphone7`)
  12.5.8 address to the same site in `kernelcache.release.n102` (the `N102_MOVE` table, verified by a
  masked‑instruction matcher), so the A8 driver transplant works from the iPod's own kernel.
- **`patches/device/t7000/rootfs/wifi_firmware.py`** — the Wi‑Fi firmware NVRAM file list is now
  per‑device; the iPod ships one `V‑u` NVRAM file where the iPhones ship four.
- **`patches/device/t7000/rootfs/blur_quality.py`** — added the N102 blur‑quality entry.
- **`patches/device/t7000/ios15/rootfs/camera.py`** — the shared‑cache device‑name edit is length‑safe
  for `N102` (the replacement string no longer overruns the 8‑byte slot).
- **`core/target.py`** — a booted iPod enumerates on USB as `iPod`, so that name now counts as a running
  device (otherwise a successful boot was never recognised).

## General fixes (apply to more than the iPod)

- **`patches/shared/rootfs/set_roles.py`** — when the APFS container has **no** volume carrying the
  System role (as after a stock restore that left the original pair role‑less), give the installed iOS 15
  System/Data pair their roles. Without this, iOS 15's `fsck -q` can't find the boot container, exits 8,
  and `launchd` panics. The stock volumes are left untouched. *(+ `core/test_set_roles.py`.)*
- **`patches/shared/rootfs/activation.py`** + **`patches/system/ios15/rootfs/activation.py`** — optional
  **hactivation**: for a device that opts in (`"hactivation"` in its `devices/*.py`), force Apple's own
  built‑in *hactivation* path in `mobileactivationd` (an 8‑byte patch at the enable‑check, re‑signed and
  trust‑cached by the existing activation step) so the device reports `Activated` without reaching Apple.
  For owners of devices that cannot activate (e.g. no working Wi‑Fi). Not an Activation Lock bypass.
  *(+ `core/test_hactivation.py`.)*
- **`patches/device/t7000/kc/native.py`** — add `IOPMUPrimary` to the A8 `AppleD2186PMU` driver in the
  transplant, so `watchdogd` can find the primary power chip and stops asserting/crash‑looping. The A7
  path already did this for its PMU; the A8 path was missing it. Fixes all A8 targets.

## Not included / left for later

- No untethered boot (checkm8 limitation).
- Accelerometer/motion and ambient‑light sensors are not transplanted.
- Validated on a single iPod touch 6 whose Wi‑Fi/Bluetooth chip is physically dead; Wi‑Fi/BT bring‑up on
  a good chip is untested.
