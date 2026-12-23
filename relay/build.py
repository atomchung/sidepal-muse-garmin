"""Put faces into the folder of a shared relay, ready to test or deploy. No addresses, no credentials.

Usage: python3 -B relay/build.py OUTPUT_FOLDER FACE_ROOT ...
       python3 -B relay/build.py OUTPUT_FOLDER --remove NAME

Reads FACE from FACE_ROOT/backend/wink_muse.py. The faces that are in the folder already stay, so one can be added or
updated without the others at hand. wrangler.toml is written once and then left alone, since the deployer puts the id
of the database in it.
"""
import importlib.util
import json
from pathlib import Path
from shutil import copyfile
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'python'))
from wrist_core import face_of  # noqa: E402

START = 'export const faces='
CONFIG = '''name = "{0}-relay"
main = "worker.mjs"
compatibility_date = "2026-11-01"
preview_urls = false
workers_dev = true
[[d1_databases]]
binding = "DB"
database_name = "{0}-relay"
database_id = "00000000-0000-0000-0000-000000000000"
'''


def read(root):
    """FACE of a watch face, checked."""
    spec = importlib.util.spec_from_file_location('face_client', Path(root)/'backend/wink_muse.py')
    client = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(client)
    return face_of(client)


def faces_in(folder):
    path = Path(folder)/'faces.mjs'
    return json.loads(path.read_text().removeprefix(START)) if path.exists() else {}


def build(out, faces=(), remove=None):
    """Write the folder. Two faces may not share a name or a ref: the name is the path, the ref the conversation."""
    out, known = Path(out), faces_in(out)
    if remove is not None:
        del known[remove]
    for face in faces:
        name = face['target'].lower()
        if known.get(name, face)['ref'] != face['ref']:
            raise ValueError(f'{name} is there with another ref. Remove it first, or give the new face its own name.')
        known[name] = dict(ref=face['ref'], face=face)
    if len({row['ref'] for row in known.values()}) != len(known):
        raise ValueError('Two faces have the same ref')
    out.mkdir(parents=True, exist_ok=True)
    for name in ('worker.mjs', 'schema.sql'):
        copyfile(HERE/name, out/name)
    (out/'faces.mjs').write_text(START+json.dumps(known, ensure_ascii=False, indent=1)+'\n')
    if not (out/'wrangler.toml').exists():
        (out/'wrangler.toml').write_text(CONFIG.format(out.name))
    return out


if __name__ == '__main__':
    folder, *rest = sys.argv[1:]
    if rest[:1] == ['--remove']:
        build(folder, remove=rest[1])
    else:
        build(folder, [read(root) for root in rest])
    print(folder, 'holds', ', '.join(faces_in(folder)))
