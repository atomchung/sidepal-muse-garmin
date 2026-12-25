"""Pack the core, the encryption, the toolkit and wrist_faces.py into the one file Muse runs. No credentials.

  python3 -B python/wrist_pack.py OUTPUT RELAY_URL

The tool starts with the face at RELAY_URL, read from its /face.json, and learns the others by itself. What Sidepal
can do comes from wrist_core.py instead, since its relay may still run an older version. A relay that serves the
tool calls assemble() with its own entry.
"""
from pathlib import Path
import json
import sys
from textwrap import indent
from urllib.request import Request, urlopen

from wrist_core import WINK

HERE = Path(__file__).resolve().parent
EXPORTS = ('run', 'writes', 'preview', 'client', 'explain', 'recent', 'kept', 'log_results', 'hook_events', 'answered', 'fresh_events',
           'since_look', 'quiet_status', 'pair', 'zone', 'load_settings')


def assemble(entry):
    """The tool's source for one home face: its url, ref and face."""
    core, seal, tools, faces = ((HERE/f'wrist_{name}.py').read_text() for name in ('core', 'seal', 'tools', 'faces'))
    seal = seal.replace('from wrist_core import is_sealed\n', '')

    def cut(text, start, end):
        if text.count(start) != 1 or text.count(end) != 1:
            raise ValueError('Review the packer: '+start)
        return text[:text.index(start)]+text[text.index(end):]
    tools = cut(tools, 'from wrist_core import', 'def require')
    tools = tools[:tools.index('def cli(')].replace('import wink_muse as client\n', '')
    imports = '\n'.join(line for line in tools.splitlines() if line.startswith(('import ', 'from ')))
    home = {k: entry[k] for k in ('url', 'ref', 'face') if entry.get(k)}
    return (core+'\n\n'+seal+'\n\n'+imports+'\n\n\ndef toolkit(client):\n'+indent(tools, '    ')+'\n    return SimpleNamespace('
            + ', '.join(f'{name}={name}' for name in EXPORTS)+')\n\n\n'
            + 'HOME_ENTRY = json.loads('+repr(json.dumps(home, ensure_ascii=False))+')\n\n'+faces)


if __name__ == '__main__':
    out, url = Path(sys.argv[1]), sys.argv[2].rstrip('/')
    with urlopen(Request(url+'/face.json', headers={'User-Agent': 'WristTools/1.0'}), timeout=15) as response:
        entry = json.load(response)
    if entry['ref'] == WINK['ref']:
        entry['face'] = WINK
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(assemble(dict(entry, url=url)))
    print(out)
