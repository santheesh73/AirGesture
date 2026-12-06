#!/usr/bin/env bash
# Spark installer for macOS (Apple Silicon) and Linux (X11).
# Run it from the Spark folder:  bash install.sh
set -euo pipefail
cd "$(dirname "$0")"

echo "[spark] Installing Spark. This takes a few minutes the first time."

# Find a supported Python (3.10 - 3.13), newest first.
PY=""
for v in python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$v" >/dev/null 2>&1 &&
       "$v" -c 'import sys; sys.exit(not (3,10) <= sys.version_info[:2] <= (3,13))' 2>/dev/null; then
        PY="$v"; break
    fi
done
if [ -z "$PY" ]; then
    echo "[spark] Python 3.10 - 3.13 was not found. Install Python 3.12 and run this again." >&2
    exit 1
fi
echo "[spark] Using $PY"

if [ "$(uname)" = "Linux" ] && command -v apt >/dev/null 2>&1; then
    if ! dpkg -s libegl1 libgles2 >/dev/null 2>&1; then
        echo "[spark] MediaPipe needs libegl1 and libgles2. Install them with:"
        echo "        sudo apt install libegl1 libgles2 python3-venv"
    fi
fi

[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --upgrade pip >/dev/null
.venv/bin/python -m pip install -r requirements.txt

echo
echo "[spark] Done! Start Spark with:  .venv/bin/python -m spark"
echo "        Spark starts LOCKED: hold an open palm to the camera for 1 second."
