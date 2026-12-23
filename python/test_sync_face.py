"""A sync never loses work done in a face, and never leaves one face new and another old."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME / 'tools'))
import sync_face  # noqa: E402

FACE = '''from wrist_core import COMMON_LIMITS, REACTIONS
REF = 'sample-main'
FACE = dict(target='Sample', ref=REF, label='Sample', moods=True, text=COMMON_LIMITS['text'], choice=COMMON_LIMITS['choice'],
            actions={name: 'Moves.' for name in REACTIONS}, gestures={name: dict(action=name) for name in REACTIONS})
'''


class SyncTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.face = Path(folder.name).resolve()
        for name in ('tools', 'backend'):
            (self.face / name).mkdir()
        (self.face / 'tools/core.json').write_text(json.dumps(dict(
            name='Sample', endpoint='BASE_URL', install='side', languages=['eng', 'zht', 'zhs'],
            folders=dict(source='source', resources='resources', tests='tests'))))
        (self.face / 'backend/wink_muse.py').write_text(FACE)
        self.head = subprocess.check_output(['git', '-C', HOME, 'rev-parse', 'HEAD'], text=True).strip()
        self.copy = self.face / 'source/WristController.mc'

    def everything(self):
        return {str(p.relative_to(self.face)): p.read_bytes() for p in self.face.rglob('*') if p.is_file()}

    def test_a_new_face_gets_everything_and_a_second_sync_changes_nothing(self):
        sync_face.sync(self.face, self.head)
        self.assertEqual(sync_face.check(self.face), self.head)
        before = self.everything()
        sync_face.sync(self.face, self.head)
        self.assertEqual(self.everything(), before)

    def test_work_in_the_face_is_refused_before_anything_is_written(self):
        def edited():
            self.copy.write_text('mine')

        def deleted():
            self.copy.unlink()

        def folder():
            self.copy.unlink()
            self.copy.mkdir()
        sync_face.sync(self.face, self.head)
        good = self.copy.read_bytes()
        for change in (edited, deleted, folder):
            with self.subTest(change.__name__):
                change()
                before = self.everything()
                with self.assertRaisesRegex(SystemExit, 'nothing was written: source/WristController.mc'):
                    sync_face.sync(self.face, self.head)
                self.assertEqual(self.everything(), before)
                if self.copy.is_dir():
                    self.copy.rmdir()
                self.copy.write_bytes(good)

    def test_a_file_of_the_face_in_the_place_of_a_new_copy_is_kept(self):
        self.copy.parent.mkdir()
        self.copy.write_text('mine')
        with self.assertRaisesRegex(SystemExit, 'nothing was written'):
            sync_face.sync(self.face, self.head)
        self.assertEqual(self.copy.read_text(), 'mine')


if __name__ == '__main__':
    unittest.main()
