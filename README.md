# Korrelius

**A friendly, English, multi‑device installer for running newer iOS — and even macOS — on old A7/A8 iPhones, iPods and iPads, tethered via checkm8.**

Korrelius is a fork of [**refract**](https://github.com/CelestialSayuki/refract) by CelestialSayuki.
refract is the engine that ports newer systems onto unsupported A‑series devices; all of that work is its
authors'. Korrelius adds the **iPod touch 6** (A8 / T7000) as a target, a one‑click English installer with a
live log and device picker, and a handful of fixes that apply to the whole A8 family. Everything here is
GPLv3, same as refract. What Korrelius changed over refract is listed in
[`CHANGELOG.korrelius.md`](CHANGELOG.korrelius.md).

refract's own README is kept as [`README.refract.md`](README.refract.md). Korrelius's own port notes and
evidence are in [`docs/n102/`](docs/n102/).

---

## What this is

A way to boot a newer Apple OS on an A7/A8 device that Apple abandoned years ago. It works by transplanting
the device's own stock drivers and SEP into a newer iPad‑derived kernel, then fixing up the boot chain,
filesystem roles, and activation so the system comes up to the home screen.

It is **tethered**: the device boots only with a computer attached, through the checkm8 bootrom exploit.
Every power‑on needs DFU + one step. There is no untethered or permanent install, and this is inherent to
checkm8 on this hardware — not something a future version fixes.

It is **experimental**, and how far it has been proven differs per device (see the table). Treat it as a
research project, keep a way back to stock, and expect rough edges.

![The Korrelius installer — an all‑black local web GUI with a live log](docs/gui.png)

## Supported devices

The installer detects whichever device you connect in DFU, or you can pick a model in the page. The app's
**About** panel always shows the full, live list for your copy and which systems each model can take.

| Device | Chip | Systems | Proven |
|---|---|---|---|
| **iPod touch 6** (`iPod7,1` / N102) | A8 | iOS 15.8.8 | End‑to‑end on one unit — Korrelius's reference target |
| **iPad Air 1** (`iPad4,1` / J71) | A7 | iOS 13 · 14 · 15 · 16, macOS 12\* | From refract's A7 family; not yet re‑validated under Korrelius |
| **iPad mini 2** (`iPad4,4` / J85) | A7 | iOS 13 · 14 · 15 · 16, macOS 12\* | From refract's A7 family; not yet re‑validated under Korrelius |
| refract's other A7/A8/A8X models (iPhone 5s, iPhone 6/6+, iPad Air 2, iPad mini 4 …) | A7–A8X | see **About** | Upstream refract support |

\* **macOS 12** on the A7 iPads is refract's experimental single‑volume port (macOS 12.6 userland on an
iPadOS 15 kernel). Enable **experimental** to see it. It is the least‑proven path — expect to iterate.

### iPod touch 6 — detailed status

This is the target Korrelius was built around and taken end‑to‑end.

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

- A **supported device** from the table above, and the ability to enter **DFU**.
- A **Mac (Apple Silicon or Intel) or Linux** host. The installer's first run provisions its own Python
  3.12 + dependencies + checkm8 tools (no Homebrew, no admin on macOS).
- **checkm8** access (the bundled `gaster`) and a USB cable.
- **Your own IPSWs** — not distributed here. refract downloads them from Apple automatically if you let it,
  or you can drop them in yourself. Each port pulls the device's own stock firmware (for its drivers/SEP)
  plus a donor of the target system; the installer tells you exactly which files it needs and fetches them.

## Install — the easy way (GUI)

Korrelius ships a local web installer with a live log, a device picker, and one button per stage. This is
the recommended path and it is the same for every device.

1. **Restore the device to its stock iOS** with Finder/iTunes (iOS 12.5.8 for A7/A8), and leave it at the
   Hello screen.
2. **Launch the installer:**
   - **macOS** — double‑click `start-korrelius.command` (first time: right‑click → Open to clear
     Gatekeeper). First run sets everything up; later runs just launch.
   - **Linux** — run `python3 gui.py`.

   It opens `http://127.0.0.1:8756` in your browser.
3. **Pick your device**, or put it in **DFU** and it is detected automatically (the picker is at the top of
   the page). Connect it in DFU when asked.
4. Choose the **system** you want (for experimental targets like macOS 12, enable **experimental** in
   **Options**), then run **End to end**. Watch the log; the first run restores a clean system, builds, and
   boots. The first boot to the home screen takes a few minutes.
5. **Every later boot** (after any power‑off): double‑click `boot-korrelius.command` — it detects the
   connected device and boots its installed system. (Or open the GUI and run **Boot system**.)

## Install — command line

The GUI runs these for you; this is the same flow by hand. Set `REFRACT_DEVICE` to your model (for example
`n102`, `j71`, `j85` — the app's About lists the names), or put the device in DFU and pass `--device`.

1. **Restore the device to its stock iOS** with Finder/iTunes, and let it sit at the Hello screen.
2. **Set up the toolchain** and confirm it's healthy:
   ```
   REFRACT_DEVICE=j71 ./refract.py doctor
   ```
3. **Build and boot** your chosen system (first run restores a clean system, then builds and boots):
   ```
   REFRACT_DEVICE=j71 ./refract.py all --system 15 --allow-experimental
   ```
   Use `--system 16` for iOS 16, or `--system macos12` for the experimental macOS path. It will ask for DFU;
   follow the prompts.
4. **Every subsequent boot** (after any power‑off), put the device in DFU and run the same with `boot`:
   ```
   REFRACT_DEVICE=j71 ./refract.py boot --system 15 --allow-experimental
   ```

## How the hard parts work (iPod touch 6)

Porting iOS 15 to the iPod needed three problems solved beyond refract's existing A8 phone support:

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
- **Korrelius** — the iPod touch 6 port, the English multi‑device installer, and the fixes above, by Korzaven. GPLv3.

This program is free software under the GNU General Public License v3 (see [`LICENSE`](LICENSE)). It comes
with no warranty. It is not affiliated with or endorsed by Apple. "iPod touch", "iPad", "iOS" and "macOS"
are trademarks of Apple Inc.
