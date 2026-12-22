"""Merge local WR1 logs. Ignore unrelated device lines and never print their contents."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import re
from zoneinfo import ZoneInfo

ENTRY = re.compile(r"\bWR1 (\d{10}) (init|show|hide|shown|hidden|timer|sendFailed|"
                   r"(?:send|reply)\.(?:get|poll|greet|choice|view)|done\.[a-z]+) (-?\d+)$")


def timeline(paths, zone):
    events = []
    last = {}
    for path in paths:
        with path.open(encoding="utf-8", errors="replace") as source:
            for line in source:
                entry = ENTRY.search(line.strip())
                if entry:
                    stamp, event, value = entry.groups()
                    events.append((int(stamp), path.stem.upper(), event, value))
    for stamp, face, event, value in sorted(events, key=lambda row: row[0]):
        local = datetime.fromtimestamp(stamp, timezone.utc).astimezone(zone)
        gap = ""
        if event == "timer":
            if face in last:
                gap = f"  interval={stamp - last[face]}s"
            last[face] = stamp
        yield f"{local.isoformat()}  {face}  {event} {value}{gap}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path, nargs="+")
    parser.add_argument("--zone", default="UTC")
    args = parser.parse_args()
    found = False
    for row in timeline(args.logs, ZoneInfo(args.zone)):
        print(row)
        found = True
    if not found:
        parser.exit(1, "No WR1 records found. Check the device logs and build.\n")
