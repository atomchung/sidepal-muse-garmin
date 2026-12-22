"""Write a third face for tests: Wink's relay with another FACE, no art and no watch side.

Usage: python3 -B assistant/sample_face.py WINK_ROOT OUTPUT_ROOT
"""
from pathlib import Path
import re
from shutil import copytree
import sys

FACE = '''
FACE = dict(
    target='Sample', ref=REF, label='範例錶面', moods=True, text=20, choice=3, replies=True,
    actions=dict(walk='Walks along.', sit='Sits down and rests.', dislike='Turns away, not amused.', happy='Laughs and bounces.',
                 cool='Puts on sunglasses.', stomp='Stamps its feet.', wave='Waves hello.', sad='Droops.', sleep='Sleeps.'),
    gestures=dict(greet=dict(action='wave'), tease=dict(action='cool'), celebrate=dict(action='happy'),
                  relax=dict(action='sit'), leave=dict(action='dislike')))
'''


def write(wink, out):
    """Copy the relay and give its client another name, folder and FACE."""
    copytree(Path(wink)/'backend', Path(out)/'backend')
    client = Path(out)/'backend/wink_muse.py'
    source = client.read_text()
    for pattern, value in ((r"'pacepal-wink'", "'wrist-sample'"), (r"^BASE = .*$", "BASE = 'https://wrist.invalid/v1/muse'"),
                           (r"^REF = .*$", "REF = 'sample-main'\n"+FACE)):
        source, found = re.subn(pattern, lambda _: value, source, flags=re.M)
        assert found == 1, pattern
    client.write_text(source)


if __name__ == '__main__':
    write(*sys.argv[1:3])
