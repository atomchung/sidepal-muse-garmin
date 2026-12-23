#!/usr/bin/env python3
"""Copy Wrist Core into a face, or check that a face still has it unchanged.

From Wrist Core:  python3 -B tools/sync_face.py FACE [--revision SHA]   copy a commit (default: HEAD)
From a face:      python3 -B tools/sync_core.py                         check the copies against the lock

The face describes itself in tools/core.json: its name, its relay, how it is installed, its languages and
its folders. Everything else about talking with the wearer comes from here. The relay is an address, or the
name of a (:background) constant that a file outside Git defines. Two folders are optional: `backend` for the
tool that Muse runs, and `relay` for a face that is also deployed on its own. What the face can do is FACE in
backend/wink_muse.py.
"""
import argparse
import hashlib
import json
import re
import runpy
import subprocess
import sys
import types
from pathlib import Path
from xml.sax.saxutils import escape

HOME = Path(__file__).resolve().parents[1]
PLACEHOLDER = '"https://wrist.invalid/v1/muse/watch/"'
LANGUAGES = ('eng', 'zht', 'zhs', 'jpn', 'fre')
INSTALLS = ('store', 'side')  # 'side' has no phone settings, so its pairing steps begin in Muse.
FOLDERS, OPTIONAL = ('source', 'resources', 'tests'), ('backend', 'relay')
FACE = 'backend/wink_muse.py'
COPIES = {'backend': {f'{n}.py': f'python/{n}.py' for n in
                      ('wrist_core', 'wrist_tools', 'wrist_faces', 'wrist_pack', 'test_wrist_core')},
          'relay': {'worker.mjs': 'relay/worker.mjs', 'schema.sql': 'relay/schema.sql', 'muse.md': 'SKILL.md'},
          'source': {f'{n}.mc': f'watch/{n}.mc' for n in ('Sync', 'WristInteraction', 'WristController', 'WristText')},
          'resources': {'wrist-properties.xml': 'watch/properties.xml'},
          'tests': {**{f'{n}.mc': f'watch/tests/{n}.mc' for n in ('Delivery', 'Interaction')}, 'wrist-scenes.json': 'watch/tests/scenes.json'},
          'tools': {'sync_core.py': 'tools/sync_face.py', **{n: f'tools/{n}' for n in ('face-runtime.cjs', 'draw_face.py', 'watch_sim.py', 'check_api.py')}}}


def settings(face: Path) -> dict:
    """The face's own description, refused when a part is missing or misspelled."""
    config = json.loads((face / 'tools/core.json').read_text())
    if set(config) != {'name', 'endpoint', 'install', 'languages', 'folders'}:
        raise SystemExit('tools/core.json needs name, endpoint, install, languages and folders')
    if config['install'] not in INSTALLS:
        raise SystemExit(f'install is one of {INSTALLS}')
    if config['languages'][:1] != ['eng'] or not {'zht', 'zhs'} <= set(config['languages']) <= set(LANGUAGES):
        raise SystemExit(f'languages starts with eng, has zht and zhs, and comes from {LANGUAGES}')
    if not set(FOLDERS) <= set(config['folders']) <= {*FOLDERS, *OPTIONAL}:
        raise SystemExit(f'folders names {FOLDERS} and may name {OPTIONAL}')
    return config


def transport(raw: bytes, endpoint: str) -> bytes:
    text = raw.decode()
    if text.count(PLACEHOLDER) != 1:
        raise SystemExit('Sync.mc no longer has exactly one placeholder address')
    if re.fullmatch(r'[A-Z][A-Z_]*', endpoint):
        return text.replace(PLACEHOLDER, endpoint + '+"/v1/muse/watch/"').encode()
    if not re.fullmatch(r'https://[\w.-]+(/[\w-]+)*/v1/muse/watch/', endpoint):
        raise SystemExit('endpoint is an https address that ends in /v1/muse/watch/, or the name of a constant')
    return text.replace(PLACEHOLDER, json.dumps(endpoint)).encode()


def strings(raw: bytes, config: dict, language: str) -> bytes:
    """The words of the shared flow in one language."""
    words = dict(json.loads(raw)[language])
    steps = words.pop('Guide')[config['install']]
    words.update({f'Guide{i + 1}': step for i, step in enumerate(steps)})
    lines = [f'  <string id="{k}">{escape(v.replace("{name}", config["name"]))}</string>' for k, v in words.items()]
    return '\n'.join(['<!-- From Wrist Core, watch/strings.json. Do not edit. -->', '<strings>', *lines, '</strings>', '']).encode()


def build(config: dict, read, face: dict) -> dict:
    """Every file the face gets, by its path in the face. `read` returns a file of Wrist Core."""
    files = {}
    for kind, names in COPIES.items():
        if kind != 'tools' and kind not in config['folders']:
            continue
        folder = 'tools' if kind == 'tools' else config['folders'][kind]
        for name, source in names.items():
            files[f'{folder}/{name}'] = read(source)
    sync = f"{config['folders']['source']}/Sync.mc"
    files[sync] = transport(files[sync], config['endpoint'])
    for language in config['languages']:
        folder = config['folders']['resources'] + ('' if language == 'eng' else f'-{language}')
        files[f'{folder}/wrist-strings.xml'] = strings(read('watch/strings.json'), config, language)
    if 'relay' in config['folders']:
        known = {face['target'].lower(): {'ref': face['ref'], 'face': face}}
        files[f"{config['folders']['relay']}/faces.mjs"] = ('export const faces=' + json.dumps(known, ensure_ascii=False, indent=1) + '\n').encode()
    return files


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def abilities(face: Path, read) -> dict:
    """FACE, refused when Wrist Core could not use it."""
    core = types.ModuleType('wrist_core')
    exec(read('python/wrist_core.py'), core.__dict__)
    before = sys.modules.get('wrist_core')
    sys.modules['wrist_core'] = core  # For a FACE that uses it: the first time there is no copy yet.
    try:
        return core.face_of(types.SimpleNamespace(**runpy.run_path(str(face / FACE))))
    except ValueError as error:
        raise SystemExit(f'{FACE}: {error}. See check_face in python/wrist_core.py.') from error
    finally:
        if before is None:
            del sys.modules['wrist_core']
        else:
            sys.modules['wrist_core'] = before


def check(face: Path) -> str:
    """Compare the copies with the lock. Returns the commit they came from."""
    config = settings(face)
    lock = json.loads((face / 'tools/core.lock.json').read_text())
    if lock['config'] != digest(json.dumps(config, sort_keys=True).encode()):
        raise SystemExit('tools/core.json changed. Sync again.')
    if lock['face'] != digest((face / FACE).read_bytes()):
        raise SystemExit(f'{FACE} changed. Sync again.')
    drift = [name for name, sha in lock['sha256'].items()
             if not (face / name).is_file() or digest((face / name).read_bytes()) != sha]
    if drift:
        raise SystemExit('Changed here instead of in Wrist Core: ' + ', '.join(drift))
    print(f"{config['name']}: Wrist Core {lock['commit'][:12]} ({len(lock['sha256'])} files)")
    return lock['commit']


def plan(face: Path, revision: str) -> dict:
    """Everything a sync would change, before anything is written. A copy edited in the face is never replaced."""
    def git(*arguments: str) -> bytes:
        return subprocess.check_output(['git', '-C', HOME, *arguments])
    commit = git('rev-parse', '--verify', revision + '^{commit}').decode().strip()
    config = settings(face)
    def read(name: str) -> bytes:
        return git('show', f'{commit}:{name}')
    files = build(config, read, abilities(face, read))
    path = face / 'tools/core.lock.json'
    old = json.loads(path.read_text())['sha256'] if path.exists() else {}
    outside = [name for name in {*old, *files} if not (face / name).resolve().is_relative_to(face.resolve())]
    if outside:
        raise SystemExit(f'{face}: not inside the face: ' + ', '.join(sorted(outside)))

    def untouched(name: str) -> bool:
        path = face / name
        if not path.exists():
            return name not in old or name not in files  # Deleting a copy is a change too, unless it goes anyway.
        return path.is_file() and digest(path.read_bytes()) in (old.get(name), digest(files[name]) if name in files else None)
    if edited := [name for name in {*old, *files} if not untouched(name)]:
        raise SystemExit(f'{face}: changed there and not in Wrist Core, nothing was written: ' + ', '.join(sorted(edited)))
    return {'commit': commit, 'config': config, 'files': files, 'gone': set(old) - set(files)}


def sync(face: Path, revision: str) -> None:
    write(face, plan(face, revision))


def write(face: Path, planned: dict) -> None:
    commit, config, files = planned['commit'], planned['config'], planned['files']
    path = face / 'tools/core.lock.json'
    for name in planned['gone']:
        (face / name).unlink(missing_ok=True)  # no longer part of the core
    for name, data in files.items():
        (face / name).parent.mkdir(parents=True, exist_ok=True)
        (face / name).write_bytes(data)
    lock = {'commit': commit, 'config': digest(json.dumps(config, sort_keys=True).encode()),
            'face': digest((face / FACE).read_bytes()),
            'sha256': {name: digest(data) for name, data in sorted(files.items())}}
    path.write_text(json.dumps(lock, indent=2) + '\n')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('face', nargs='?', type=Path)
    parser.add_argument('--revision', default='HEAD')
    given = parser.parse_args()
    if given.face:
        sync(given.face.resolve(), given.revision)
    check((given.face or HOME).resolve())


if __name__ == '__main__':
    main()
