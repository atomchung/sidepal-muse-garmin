#!/usr/bin/env python3
"""List Toybox functions a face calls that a supported watch lacks. Calling one ends the face.

A call is fine when the source asks first with `has :name`. Needs the SDK's device files, not the simulator.

Usage, from a face: python3 -B tools/check_api.py
"""
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(os.environ.get('FACE_ROOT') or Path(__file__).resolve().parents[1])
DEVICES = Path.home() / 'Library/Application Support/Garmin/ConnectIQ/Devices'
FOLDER = ROOT / json.loads((ROOT / 'tools/core.json').read_text())['folders']['source']

source = '\n'.join(p.read_text() for p in sorted(FOLDER.glob('*.mc')))
named = re.findall(r'\b[A-Z]\w*\.([A-Za-z_]\w+)', source) + re.findall(r'\.([a-z]\w+)\(', source)
used = set(named) - set(re.findall(r'\bhas :(\w+)', source))
offers = {}
for watch in re.findall(r'<iq:product id="([^"]+)"', (FOLDER.parent / 'manifest.xml').read_text()):
    listing = next((DEVICES / watch).glob('*api.debug.xml'))
    offers[watch] = set(re.findall(r'"([A-Za-z_]\w+)"', listing.read_text(errors='replace')))
if not used or not offers:
    raise SystemExit('No calls or no watches found')
known = set.union(*offers.values())
missing = {name: [w for w in offers if name not in offers[w]] for name in sorted(used & known)}
missing = {name: watches for name, watches in missing.items() if watches}
for name, watches in missing.items():
    print(f"{name}: missing on {', '.join(watches)}")
print(f'{len(offers)} watches, {len(used & known)} calls, {len(missing)} unguarded')
sys.exit(bool(missing))
