"""Build one WristTools.py that lets a single Muse schedule drive every face the wearer has.

Usage:
  python3 -B assistant/build.py OUTPUT FACE_ROOT[=CLIENT] [FACE_ROOT[=CLIENT] ...]

FACE_ROOT is the checkout of a face. Its name in the tool is its target in lower case. The shared
files come from this repo's python/. The build refuses when a face carries a different copy, so the
tool matches the core every face was tested with. The client defaults to backend/wink_muse.py. Pass
a configured one instead, either a wink_muse.py or a packed WristTools.py, to reach a private
service. The output embeds the service addresses: write it under private/ and never commit it.
"""
import ast
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import sys
from textwrap import indent
from types import SimpleNamespace

CORE = Path(__file__).resolve().parents[1]/'python'
sys.path.insert(0, str(CORE))
from wrist_core import face_of  # noqa: E402

TOOLKIT_MARK = '"""Muse wrist toolkit'
MAIN_MARK = "if __name__=="
EXPORTS = ('run', 'build', 'client', 'explain', 'recent', 'log_results', 'hook_events', 'fresh_events', 'pair')


def client_source(path):
    """Return a client's module body without its CLI entry point or a packed toolkit."""
    text = Path(path).read_text().replace("if __name__ ==", MAIN_MARK)
    for mark in (TOOLKIT_MARK, MAIN_MARK):
        if mark in text:
            return text.split(mark)[0]
    raise SystemExit(f'{path}: not a Wrist client')


def describe(source):
    """The face a client belongs to and its folder under ~, read without running the client."""
    values = {n.targets[0].id: n.value for n in ast.parse(source).body
              if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
    plain = {'dict': dict, '__builtins__': {}}  # REF and FACE are plain data, written as literals or dict().
    for key in ('REF', 'FACE'):
        if key in values:
            plain[key] = eval(compile(ast.Expression(values[key]), key, 'eval'), plain)
    parts = [n for n in ast.walk(values['HOME']) if isinstance(n, ast.Constant)]
    folder = '/'.join(n.value for n in sorted(parts, key=lambda n: n.col_offset))
    return face_of(SimpleNamespace(**{k: plain[k] for k in ('REF', 'FACE') if k in plain})), folder


def load(argument):
    """One face from FACE_ROOT[=CLIENT]."""
    root, _, client = argument.partition('=')
    root = Path(root)
    for name in ('wrist_core.py', 'wrist_tools.py'):
        copies = [path for path in (root/'backend'/name, root/'wrist'/name) if path.is_file()]
        if not copies or any(path.read_bytes() != (CORE/name).read_bytes() for path in copies):
            raise SystemExit(f"{name} in {root} differs from Wrist Core; run that face's sync_core.py first")
    source = client_source(client or root/'backend'/'wink_muse.py')
    face, folder = describe(source)
    adapters = sorted((root/'wrist').glob('*_adapter.py'))
    return SimpleNamespace(name=face['target'].lower(), ref=face['ref'], label=face.get('label', face['target']),
                           source=source, folder=folder, adapters=[path.read_text() for path in adapters])


def listed(words, last):
    return '、'.join(words[:-1])+last+words[-1] if len(words) > 1 else words[0]


def build(out, arguments):
    """Write the routed tool and the message for Muse beside it."""
    faces = [load(argument) for argument in arguments]
    for key in ('name', 'ref', 'folder'):
        if len({getattr(face, key) for face in faces}) != len(faces):
            raise SystemExit(f'Two faces share one {key}')
    s = (CORE/'wrist_core.py').read_text() + '\nfrom types import SimpleNamespace\n'
    for face in faces:
        s += f'\ndef {face.name}_client():\n' + indent(face.source, '    ') + '\n    return SimpleNamespace(**locals())\n'
    t = (CORE/'wrist_tools.py').read_text()
    t = t[:t.index('from wrist_core import')] + t[t.index('def require'):]
    t = t[:t.index('# The packer')] + t[t.index('def profile'):]
    t = t[:t.index('def cli')].replace('import wink_muse as client', '')
    s += '\ndef toolkit(client):\n' + indent(t, '    ')
    for face in faces:
        for adapter in face.adapters:
            s += f'    if client.REF=={face.ref!r}:\n' + indent(adapter, '        ') + '\n'
    s += '\n    return SimpleNamespace(' + ', '.join(f'{k}={k}' for k in EXPORTS) + ')\n'
    s += '\nFACES = {' + ', '.join(f'{face.name!r}: {face.name}_client' for face in faces) + '}\n'
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(s + Path(__file__).with_name('router.py').read_text())
    digest = sha256(out.read_bytes()).hexdigest()
    note = Path(__file__).with_name('Muse.txt').read_text()
    for mark, value in dict(SHA256=digest, FACES=listed([face.label for face in faces], '和'),
                            FOLDERS=listed([face.folder for face in faces], ' 與 '),
                            USE=listed(['use '+face.name for face in faces], ' 或 '),
                            PAIR=listed(['pair '+face.name for face in faces], ' 或 ')).items():
        if '{{'+mark+'}}' not in note:
            raise SystemExit(f'assistant/Muse.txt needs {{{{{mark}}}}}')
        note = note.replace('{{'+mark+'}}', value)
    out.with_name('Muse.txt').write_text(note)
    print(digest, out.name, *(face.name for face in faces))


if __name__ == '__main__':
    p = ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('output')
    p.add_argument('faces', nargs='+', metavar='FACE_ROOT[=CLIENT]')
    a = p.parse_args()
    build(a.output, a.faces)
