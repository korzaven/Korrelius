#!/bin/bash
# Korrelius — tether-boot the connected device into its installed system.
# checkm8 is tethered, so EVERY power-on needs this. Put the device in DFU, then double-click.
# Works for any supported model: the connected device is detected automatically.
cd "$(dirname "$0")" || exit 1

if [ ! -x .venv/bin/python ]; then
  echo "Set up Korrelius first: double-click start-korrelius.command (or run tools/bootstrap.sh)."
  read -r -p "Press Return to close. "
  exit 1
fi

echo "Put your device in DFU first (power it off, then hold the button combo for your model)."
echo "Detecting the connected device…"

PLAN=$(.venv/bin/python - <<'PY'
import sys
try:
    from core import target
    dev = target.connected()
    if not dev:
        print("NONE"); sys.exit(0)
    target.use(dev)
    from core import slots
    from core.slots_cli import state_path
    state = slots.load_state(state_path())
    installed = [sid for sid, r in state["systems"].items() if r.get("installed")]
    if len(installed) == 1:
        print("BOOT", dev, installed[0])
    elif not installed:
        print("NOSYS", dev)
    else:
        print("MANY", dev)
except Exception as exc:
    print("ERR", exc)
PY
)
set -- $PLAN
case "$1" in
  BOOT)
    echo "Booting $2 → system $3. Keep this window open until it says the boot chain was sent."
    echo
    exec env REFRACT_DEVICE="$2" .venv/bin/python refract.py boot --system "$3" --allow-experimental
    ;;
  NOSYS)
    echo "$2 is connected but has no system installed yet — run start-korrelius.command to install one."
    ;;
  MANY)
    echo "$2 has more than one system installed — opening the installer so you can pick which one to boot."
    exec .venv/bin/python gui.py
    ;;
  NONE)
    echo "No device detected in DFU. Opening the installer; put your device in DFU and it is detected there."
    exec .venv/bin/python gui.py
    ;;
  *)
    echo "Could not read the device state ($PLAN). Opening the installer instead."
    exec .venv/bin/python gui.py
    ;;
esac
read -r -p "Press Return to close. "
