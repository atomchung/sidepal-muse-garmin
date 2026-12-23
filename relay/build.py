"""Make the Worker of one face, ready to test or deploy. No addresses, no credentials.

Usage: python3 -B relay/build.py FACE_ROOT OUTPUT_FOLDER

Reads FACE from FACE_ROOT/backend/wink_muse.py. wrangler.toml is written once and then left alone, since the
deployer puts the id of the database in it.
"""
import importlib.util
import json
from pathlib import Path
from shutil import copyfile
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'python'))
from wrist_core import face_of  # noqa: E402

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


def build(root, out):
    spec = importlib.util.spec_from_file_location('face_client', Path(root)/'backend/wink_muse.py')
    client = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(client)
    face = face_of(client)
    if not face['moods']:
        raise ValueError('This relay is for faces with moods')
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for name in ('worker.mjs', 'schema.sql'):
        copyfile(HERE/name, out/name)
    (out/'face.mjs').write_text('export const ref={}\nexport const face={}\n'.format(
        json.dumps(face['ref']), json.dumps(face, ensure_ascii=False, indent=1)))
    if not (out/'wrangler.toml').exists():
        (out/'wrangler.toml').write_text(CONFIG.format(face['target'].lower()))
    return out


if __name__ == '__main__':
    print(build(*sys.argv[1:3]))
