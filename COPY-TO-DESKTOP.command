#!/bin/bash
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="/Users/yaogan/Desktop/海信home/connectlife-cloud"
mkdir -p "$DEST"
rsync -a --delete \
  --exclude 'COPY-TO-DESKTOP.command' \
  --exclude '.sync-marker' \
  --exclude '__pycache__' \
  --exclude 'dist' \
  --exclude 'build' \
  --exclude '*.egg-info' \
  "$SRC/" "$DEST/"
echo "Synced 0.4.0 to $DEST"
git -C "$DEST" log -1 --oneline || true
read -r -p "Press Enter to close"
