#!/bin/bash
# Korrelius — tether-boot an already-installed iPod touch 6 into iOS 15.8.8.
# checkm8 is tethered, so EVERY power-on needs this. Double-click on macOS.
cd "$(dirname "$0")" || exit 1

if [ ! -x .venv/bin/python ]; then
  echo "Set up Korrelius first: double-click start-korrelius.command (or run tools/bootstrap.sh)."
  read -r -p "Press Return to close. "
  exit 1
fi

echo "Booting iOS 15.8.8 on your iPod touch 6."
echo "When asked, put the iPod in DFU: power it off, then hold Home + Power together."
echo "Keep this window open until it says the boot chain was sent."
echo
exec env REFRACT_DEVICE=n102 .venv/bin/python refract.py boot --system 15 --allow-experimental
