#!/bin/bash
# Korrelius — one-click installer GUI (a local web page with a live log).
# macOS: double-click this file. First run sets everything up; later runs just launch.
# Works for every supported device: connect it in DFU and the model is detected, or pick it in the page.
cd "$(dirname "$0")" || exit 1

# First run: provision a repo-local Python 3.12 + dependencies + checkm8 tools (no Homebrew, no sudo).
if [ ! -x .venv/bin/python ]; then
  echo "First run — setting up Korrelius: downloading Python 3.12, dependencies, and the checkm8 tools."
  echo "This needs internet and takes a few minutes. Leave this window open."
  echo
  if [ ! -x tools/bootstrap.sh ]; then
    echo "Error: tools/bootstrap.sh is missing — is this the full repository?"
    read -r -p "Press Return to close. "
    exit 1
  fi
  if ! tools/bootstrap.sh; then
    echo
    echo "Setup failed (see the error above). Fix it, then run this again."
    read -r -p "Press Return to close. "
    exit 1
  fi
fi

echo "Starting the Korrelius installer at http://127.0.0.1:8756 — your browser will open."
echo "Keep this window open while you work; close it to stop."
echo
exec .venv/bin/python gui.py
