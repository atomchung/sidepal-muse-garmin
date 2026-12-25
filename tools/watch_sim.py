#!/usr/bin/env python3
"""Compile a watch face and run its tests in the Connect IQ simulator, on one or more watches. The same file
for every face: tools/core.json says where its parts are.

Programs are loaded with ciq-sim, the shared way to use the simulator on this Mac: it waits in line and
keeps the windows behind the app in use. The simulator's own language decides which words are tested.

For everyday changes use tools/face-runtime.cjs and tools/draw_face.py, which open no window. Run this
once before a commit or a release. --compile only builds, without the simulator: the real program and the
tests, with every warning.

Usage: SIGNING_KEY=... python3 -B tools/watch_sim.py [--compile] [--device ID[,ID...]] [test ...]
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(os.environ.get("FACE_ROOT") or Path(__file__).resolve().parents[1])
FOLDERS = json.loads((ROOT / "tools/core.json").read_text())["folders"]
PROJECT = (ROOT / FOLDERS["source"]).parent  # The folder of monkey.jungle and manifest.xml.
CIQ = Path.home() / "Library/Application Support/Garmin/ConnectIQ"
CIQ_SIM = Path.home() / ".local/bin/ciq-sim"
# One ID for every test build: a simulator that is already open cannot start a program with another ID.
TEST_ID = "51de9a1c0de0451de9a1c0de00000001"

os.environ.setdefault("JAVA_HOME", str(CIQ / "Toolchains/temurin-17-jre/Contents/Home"))
os.environ["PATH"] = os.environ["JAVA_HOME"] + "/bin:" + os.environ["PATH"]


def sdk() -> Path:
    return Path((CIQ / "current-sdk.cfg").read_text().strip()) / "bin"


def build(source: Path, program: Path, device: str, *options: str) -> None:
    for _ in range(2):
        done = subprocess.run([sdk() / "monkeyc", "-f", "monkey.jungle", "-d", device, "-y", os.environ["SIGNING_KEY"],
                               "-o", program, "-l", "0", *options], cwd=source, capture_output=True, text=True)
        # The compiler itself sometimes fails while the Mac is busy. The same source then builds.
        if "critical error has occurred" not in done.stdout + done.stderr:
            break
    if done.returncode:
        raise RuntimeError((done.stdout + done.stderr)[-2500:])


def copy(folder: Path) -> Path:
    """The watch face under the test app ID, so a run never touches the storage of a real build."""
    source = folder / "face"
    for part in [PROJECT / Path(FOLDERS["source"]).name, *PROJECT.glob("resources*")]:
        shutil.copytree(part, source / part.name)
    shutil.copy(PROJECT / "monkey.jungle", source)
    text, found = re.subn(r'(<iq:application\b[^>]*?\bid=")[0-9a-f]{32}"', rf'\g<1>{TEST_ID}"', (PROJECT / "manifest.xml").read_text())
    if found != 1:
        raise SystemExit("manifest.xml has no app ID to replace")
    (source / "manifest.xml").write_text(text)
    return source


def without_network(source: Path) -> None:
    """Keep the pairing and event code, drop the parts that send requests."""
    path = source / Path(FOLDERS["source"]).name / "Sync.mc"
    text = path.read_text()
    for start, end, between in (("    var last=", "\n}", ""),  # the body of schedule()
                                ("    function done", "    function pump", "    function done(state){}\n"),
                                ("        try{Communications", "    function received", "    }\n")):
        first = text.index(start)
        text = text[:first] + between + text[text.index(end, first):]
    path.write_text(text)


def passed(output: str) -> bool:
    return bool(re.search(r"^PASSED \(", output, re.MULTILINE)) and not re.search(r"^FAILED \(", output, re.MULTILINE)


def batches(names: list[str], room: int = 700) -> list[list[str]]:
    """The simulator cuts off a list of names near 1,000 characters, in the middle of one. No name at all means all tests."""
    out = [[]]
    for name in names:
        if out[-1] and len(" ".join([*out[-1], name])) > room:
            out.append([])
        out[-1].append(name)
    return out


def run(folder: Path, device: str, names: list[str], only_compile: bool = False) -> bool:
    """Compile and test one watch in a copy of its own."""
    source = copy(folder / device)
    program = folder / f"{device}.prg"
    try:
        if only_compile:
            build(source, program, device, "-r")
        size = program.stat().st_size if only_compile else 0
        without_network(source)
        for path in (ROOT / FOLDERS["tests"]).glob("*.mc"):
            target = source / Path(FOLDERS["source"]).name / path.name
            if target.exists():
                raise RuntimeError(f"{path.name} is both a test and a part of the face. Rename the test.")
            shutil.copy(path, target)
        build(source, program, device, "-t")
    except RuntimeError as problem:  # the other watches still run
        print(f"== {device}: FAILED to build\n{problem}", flush=True)
        return False
    if only_compile:
        print(f"== {device}: compiled, {size} bytes", flush=True)
        return True
    output, ok = "", True
    for some in batches(names):
        done = subprocess.run([CIQ_SIM, "run", program, device, "--seconds", "400", "-t", *some], capture_output=True, text=True)
        output += done.stdout + done.stderr
        ok = ok and done.returncode == 0 and passed(done.stdout + done.stderr)
    print(f"== {device}: {'passed' if ok else 'FAILED'}\n{output}", flush=True)
    return ok


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", default="fr57047mm", help="one or more watch IDs, separated by commas")
    parser.add_argument("--compile", action="store_true", help="build the program and the tests, and stop")
    parser.add_argument("tests", nargs="*")
    chosen = parser.parse_args()
    if not os.environ.get("SIGNING_KEY"):
        raise SystemExit("Set SIGNING_KEY to the developer key file.")
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(2) as pool:  # ciq-sim runs two at a time
        results = list(pool.map(lambda d: run(Path(folder), d, chosen.tests, chosen.compile), chosen.device.split(",")))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
