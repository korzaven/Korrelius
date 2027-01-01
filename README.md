# Korrelius

**iOS 15.8.8 on the iPod touch 6 (iPod7,1 / N102), tethered via checkm8.**

Korrelius is a fork of [**refract**](https://github.com/CelestialSayuki/refract) by CelestialSayuki.
refract is the engine that ports newer iOS onto unsupported A‑series devices; all of that work is its
authors'. Korrelius adds the **iPod touch 6** (A8 / T7000) as a target, plus a handful of fixes that
apply to the whole A8 family. Everything here is GPLv3, same as refract. What Korrelius changed over
refract is listed in [`CHANGELOG.korrelius.md`](CHANGELOG.korrelius.md).

refract's own README is kept as [`README.refract.md`](README.refract.md); its other-language versions
(`README.en.md`, `README.fr.md`, `README.ja.md`, `README.zh-TW.md`) are unchanged. Korrelius's own
port notes and evidence are in [`docs/n102/`](docs/n102/).

---

## What this is

A way to boot **iOS 15.8.8 (19H422)** on an **iPod touch 6** that shipped with iOS 8 and was
abandoned at iOS 12.5.8. It works by transplanting the device's own iOS 12 drivers and SEP into an
iPad‑derived iOS 15 kernel, fixing up the boot chain, filesystem roles, and activation so the system
comes up to SpringBoard.

It is **tethered**: the device boots only with the computer attached, through the checkm8 bootrom
exploit. Every power‑on needs DFU + one command. There is no untethered or permanent install, and
this is inherent to checkm8 on this hardware — not something a future version fixes.

It is **experimental**. It has been taken end‑to‑end on exactly one unit. Treat it as a research
project, keep a way back to stock, and expect rough edges.

![The Korrelius installer — an all‑black local web GUI with a live log](docs/gui.png)

## Status on the iPod touch 6

| Subsystem | State |
|---|---|
| Boot to SpringBoard (iOS 15.8.8) | Working (tethered) |
| Display, multitouch | Working |
| Camera (front/rear), photos | Working |
| Audio / speaker, volume + power buttons | Working |
| Battery level, charging, thermal reporting | Working |
| Storage, SEP (legacy‑SEP bridge), activation | Working |
| `watchdogd` (system watchdog daemon) | Working (see the IOPMUPrimary fix) |
| Wi‑Fi / Bluetooth | **Hardware‑dependent.** Dead on the test unit (broken chip); untested on a good chip |
| Accelerometer / motion, ambient light | Not transplanted (excluded); untested |
| Untethered boot | Not possible (checkm8) |

## Requirements

- An **iPod touch 6** (`iPod7,1`, board `N102AP`, A8 / T7000). Nothing else — the offsets and driver
  set are specific to this model.
- A **Mac (Apple Silicon or Intel) or Linux** host with the refract toolchain (the `doctor` command
  checks it and installs what it can).
- **checkm8** access (the bundled `gaster`), a USB cable, and the ability to enter DFU.
- **Your own IPSWs** — not distributed here:
  - `iPodtouch_12.5.8_16H88_Restore.ipsw` (the device's own stock firmware, for its drivers/SEP)
  - `iPhone_4.0_64bit_15.8.8_19H422_Restore.ipsw` (iPhone SE 1st‑gen, the iOS 15 userland donor)

  refract downloads these from Apple automatically if you let it; you can also drop them in yourself.

## Install — the easy way (GUI)

Korrelius ships a local web installer with a live log (the all‑black interface you see in `docs/`).
It drives the same steps as the command line, with device detection and one button per stage. This is
the recommended path.

1. **Restore the iPod to stock iOS 12.5.8** with Finder/iTunes, and leave it at the Hello screen.
2. **Launch the installer:**
   - **macOS** — double‑click `start-korrelius.command` (first time: right‑click → Open to clear
     Gatekeeper), or run `python3 gui.py`.
   - **Linux** — run `python3 gui.py`.

   It opens `http://127.0.0.1:8756` in your browser.
3. Put the iPod in **DFU** when asked. The GUI detects it as **“iPod touch (6th generation)”**.
4. Choose system **iOS 15.8.8**, enable **experimental** in **Options**, then run **End to end**.
   Watch the log; the first run restores a clean system (~5 GB), builds, and boots. The first boot to
   the home screen takes a few minutes (it prepares its data on first run).
5. **Every later boot** (after any power‑off): double‑click `boot-korrelius.command`, put the iPod in DFU when asked, and wait for it to say the boot chain was sent. (Or open the GUI again and run **Boot system**.)

## Install — command line

The exact commands the port was validated with (the GUI runs these for you). Read
`docs/n102/README.md` for the evidence behind each one.

1. **Restore the iPod to stock iOS 12.5.8** with Finder/iTunes, and let it sit at the Hello screen.
2. **Set up the toolchain** and confirm it's healthy:
   ```
   REFRACT_DEVICE=n102 ./refract.py doctor
   ```
3. **Build and boot** iOS 15 (first run restores a clean system, ~5 GB, then builds and boots):
   ```
   REFRACT_DEVICE=n102 ./refract.py all --system 15 --allow-experimental
   ```
   It will ask for DFU; follow the prompts. The first boot to the home screen takes a few minutes
   (it prepares its data on first run).
4. **Every subsequent boot** (after any power‑off), put the device in DFU and run:
   ```
   REFRACT_DEVICE=n102 ./refract.py boot --system 15 --allow-experimental
   ```

## How the hard parts work

Porting iOS 15 to this device needed three problems solved beyond refract's existing A8 phone support:

- **Filesystem roles / `fsck`.** iOS 15's `launchd` runs `fsck -q`, which finds the boot container via
  `APFSContainerGetBootDevice` — it only recognises a volume carrying the APFS **System** role. A Finder
  restore of iOS 12.5.8 leaves every volume role‑less, so the check found nothing, returned exit 8, and
  `launchd` panicked. Korrelius gives the installed iOS 15 pair the System/Data roles when the container
  has none, leaving the stock iOS 12 volumes untouched.
- **Activation without a network.** The test unit's Wi‑Fi chip is dead, so it can't activate with Apple
  (and on‑device FairPlay signing fails with `‑42052`). Korrelius turns on Apple's **own** built‑in
  *hactivation* short‑circuit in `mobileactivationd` (an 8‑byte patch, re‑signed and trust‑cached by
  refract's activation step), so the device reports `Activated` locally. This is **opt‑in per device**
  (`"hactivation": True` in `devices/n102.py`) and is meant for devices whose owner cannot reach Apple
  activation. It is **not** an Activation Lock / iCloud bypass and does nothing for a device you don't own.
- **`watchdogd` / `IOPMUPrimary`.** `watchdogd` finds the primary power chip by the `IOPMUPrimary`
  property, which the A8 12.5.8 kernels don't set on `AppleD2186PMU`; without it the daemon asserted and
  crash‑looped every 10 s. Korrelius adds the property in the driver transplant (the A7 path already did
  this for its PMU). This fixes all of refract's A8 targets, not just the iPod.

## Credits & license

- **refract** — the engine, by [CelestialSayuki](https://github.com/CelestialSayuki/refract). GPLv3.
- **Korrelius** — the iPod touch 6 port and the fixes above, by Korzaven. GPLv3.

This program is free software under the GNU General Public License v3 (see [`LICENSE`](LICENSE)). It
comes with no warranty. It is not affiliated with or endorsed by Apple. "iPod touch" and "iOS" are
trademarks of Apple Inc.
