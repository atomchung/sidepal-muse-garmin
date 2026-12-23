#!/usr/bin/env python3
"""Prove that every face still talks with its wearer in the same way. No simulator, no network, about a minute.

Usage: python3 -B tools/check_faces.py [--sync] FACE...

FACE is the folder of a face that has tools/core.json. After a change in Wrist Core, commit it and run this with
--sync: every face gets that commit first. Without --sync a face that is behind is a failure. Then, for each face:
the copies are untouched, FACE is usable, no supported watch lacks a function the face calls, and the shared and
own tests of the watch pass in all its languages.
With Sidepal, whose relay also runs in Python, among the faces, the relays are compared; with Jolly as well, one
tool for Muse is used with all of them. What did not run is said at the end, and then the exit code is 2.
"""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

HOME = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HOME / 'tools'), str(HOME / 'relay')]
import sync_face  # noqa: E402
from build import build, read  # noqa: E402

CIQ = Path.home() / 'Library/Application Support/Garmin/ConnectIQ/Devices'
NODE = ['node', '--expose-internals', 'tools/face-runtime.cjs', 'test']


def run(command, folder, **environment) -> tuple[bool, str]:
    done = subprocess.run(command, cwd=folder, capture_output=True, text=True,
                          env={**{k: v for k, v in os.environ.items() if not k.startswith('FACE_')}, **environment})
    return done.returncode == 0, done.stdout + done.stderr


def expected(face: Path, tests: str) -> int:
    """How many tests must have run: every one in the folder and every check of the runtime itself."""
    own = sum(path.read_text().count('(:test)') for path in (face / tests).glob('*.mc'))
    checks = (face / 'tools/face-runtime.cjs').read_text().partition('\nconst checks = {')[2].partition('\n};')[0]
    shared = len(re.findall(r'^  \w+\(\) \{$', checks, re.M))
    if not own or not shared:
        raise SystemExit(f'{face}: no tests found')
    return own + shared


def watch(face: Path, tests: str, language: str) -> tuple[bool, str, int]:
    ok, said = run(NODE, face, FACE_LANG=language)
    count, want = re.search(r'\(passed=(\d+), failed=0\)', said), expected(face, tests)
    if ok and (not count or int(count[1]) != want):
        return False, f'{count[1] if count else 0} tests ran instead of {want}', 0
    return ok, said, want if ok else 0


def watches(face: Path) -> tuple[bool, str, int]:
    ok, said = run([sys.executable, '-B', 'tools/check_api.py'], face)
    count = re.search(r'^(\d+) watches', said, re.M)
    return ok and bool(count), said, int(count[1]) if count else 0


def unit(folder: Path) -> tuple[bool, str, int]:
    ok, said = run([sys.executable, '-B', '-m', 'unittest', 'discover'], folder)
    count = re.search(r'^Ran (\d+) tests?', said, re.M)
    return ok and bool(count) and int(count[1]) > 0, said, int(count[1]) if count else 0


def script(*command) -> tuple[bool, str, int]:
    ok, said = run([sys.executable, '-B', *map(str, command)], HOME)
    count = len(re.findall(r'PASS$|are the same', said, re.M))
    return ok and count > 0, said, count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('faces', nargs='+', type=Path)
    parser.add_argument('--sync', action='store_true')
    given, began = parser.parse_args(), time.monotonic()

    def git(*arguments):
        return subprocess.check_output(['git', '-C', HOME, *arguments], text=True).strip()
    head = git('rev-parse', 'HEAD')
    if git('status', '--porcelain'):
        raise SystemExit('Commit Wrist Core first: faces only take commits.')
    roots, jobs, skipped = {}, {}, []
    faces = [path.resolve() for path in given.faces]
    if given.sync:  # All of them can take it, or none does.
        for face, planned in [(face, sync_face.plan(face, head)) for face in faces]:
            sync_face.write(face, planned)
    for face in faces:
        if (at := sync_face.check(face)) != head:
            raise SystemExit(f'{face} has Wrist Core {at[:12]} and this is {head[:12]}. Add --sync.')
        listed, files = json.loads((face / 'tools/core.lock.json').read_text())['sha256'], sync_face.plan(face, head)['files']
        if listed != {name: sync_face.digest(data) for name, data in files.items()}:
            raise SystemExit(f'{face}: tools/core.lock.json does not list what this commit gives. Add --sync.')
        config = sync_face.settings(face)
        name = read(face)['target'].lower()
        if roots.setdefault(name, face) != face:
            raise SystemExit(f'Two folders of {name}')
        for language in config['languages']:
            jobs[f'{name} watch {language}'] = (watch, face, config['folders']['tests'], language)
        if CIQ.exists():
            jobs[f'{name} on every watch'] = (watches, face)
        if 'backend' in config['folders']:
            jobs[f'{name} backend'] = (unit, face / config['folders']['backend'])
    jobs['core'] = (unit, HOME / 'python')
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(max(2, (os.cpu_count() or 4) // 2)) as pool:
        home = roots.get('wink')
        if home:
            jobs['relays compared'] = (script, 'relay/test.py', home)
        else:
            skipped.append('relays compared: needs Sidepal')
        if home and 'jolly' in roots:
            build(Path(tmp) / 'jolly', [read(roots['jolly'])])
            others = [name for name in roots if name not in ('wink', 'jolly')]
            if not others:
                skipped.append('one tool for a third face: only a made-up one was used')
            for name in others or ['sample']:
                if name == 'sample':
                    subprocess.run([sys.executable, '-B', HOME / 'assistant/sample_face.py', home, Path(tmp) / name], check=True)
                else:
                    build(Path(tmp) / name, [read(roots[name])])
                jobs[f'one tool: wink, jolly, {name}'] = (script, 'assistant/test.py', home, Path(tmp) / 'jolly', Path(tmp) / name)
        else:
            skipped.append('one tool for all faces: needs Sidepal and Jolly')
        running = {name: pool.submit(*job) for name, job in jobs.items()}
        failed, total = [], 0
        for name, job in running.items():
            ok, said, count = job.result()
            total += count
            print(f"{'ok  ' if ok else 'FAIL'} {name}: {count}")
            if not ok:
                failed.append(name)
                print('    ' + '\n    '.join(said.strip().splitlines()[-25:]))
    if not CIQ.exists():
        skipped.append('functions missing on a watch: needs the Connect IQ SDK')
    for what in skipped:
        print('not run', what)
    print(f"{'FAILED ' + ', '.join(failed) if failed else 'PASSED IN PART' if skipped else 'PASSED'}: {len(roots)} faces ({', '.join(roots)}), "
          f'{len(jobs)} jobs, {total} checks, '
          f'{time.monotonic() - began:.0f} s, Wrist Core {head[:12]}')
    return 1 if failed else 2 if skipped else 0


if __name__ == '__main__':
    raise SystemExit(main())
