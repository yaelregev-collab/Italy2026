#!/bin/sh
# Rebuilds the Bocharest Trip 2026 screen from the map export. Run from the repo root.
TRIP_TITLE="Bocharest Trip 2026" \
TRIP_ACCENT="#123478" TRIP_ACCENT_DARK="#5b8def" \
TRIP_SKIP_LAYERS="8/12" \
python3 tools/build_page.py trips/bucharest/map.kmz trips/bucharest/addresses.json > app/src/bucharest/assets/index.html
