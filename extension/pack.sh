#!/usr/bin/env sh
# Rebuild the zip served from JobPilot Settings. Run from the repo root.
set -e
cd "$(dirname "$0")"
rm -f ../frontend/public/jobpilot-extension.zip
zip -qr ../frontend/public/jobpilot-extension.zip . -x "tests/*" "pack.sh" "*.DS_Store" "__pycache__/*"
echo "Built frontend/public/jobpilot-extension.zip"
