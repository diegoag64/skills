"""Integration tests on macOS. All writes go under a fresh temporary HOME."""
import os
import json
import runpy
from unittest.mock import patch
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'scripts/exact-review-cache'


class ReviewCache(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()

    def cli(self, *args, fails=False):
        result = subprocess.run([CLI, *args], env=dict(os.environ, HOME=str(self.home)),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode != 0, fails, result.stderr)
        return result.stdout + result.stderr

    def create(self, design=False):
        repo = 'exact-design' if design else 'exact-engine-vfx'
        run = Path(self.cli('start', repo, 'pr-1', '--owner', 'one', '--base', 'a',
                            '--head', 'b').strip())
        self.assertTrue(run.is_relative_to(self.home))
        profile = run / 'head' / ('.exact/exact3-target-1234567/debug' if design
                                  else 'target/studio-cli/debug')
        profile.mkdir(parents=True)
        (profile / '.cargo-lock').touch()
        (profile / 'object').write_bytes(b'a' * 16384)
        return run, profile

    def test_lifecycle(self):
        run, profile = self.create()
        other, active = self.create()
        self.assertNotEqual(run, other)
        proof = run / 'evidence/test.png'
        proof.touch()
        (profile / 'link').symlink_to(proof)
        self.cli('finish', run)
        self.assertIn('completed', self.cli('status'))
        self.cli('clean', fails=True)
        self.assertIn('Would remove', self.cli('clean', '--completed', '--dry-run'))
        self.assertTrue(profile.exists())
        self.cli('clean', '--completed', '--run', run)
        self.assertFalse(profile.exists())
        self.assertTrue(active.exists() and proof.exists())
        self.cli('clean', '--completed')
        self.assertTrue(active.exists())

    def test_changed(self):
        run, profile = self.create(True)
        self.cli('finish', run)
        (profile / 'later').touch()
        self.assertIn('changed', self.cli('clean', '--completed', fails=True))
        self.assertTrue(profile.exists())

    def test_open_file(self):
        run, profile = self.create(True)
        self.cli('finish', run)
        with (profile / 'object').open():
            self.assertIn('active review', self.cli('clean', '--completed', fails=True))
        self.assertTrue(profile.exists())
        self.cli('clean', '--completed')
        self.assertFalse(profile.exists())

    def test_threshold_and_tampering(self):
        run, profile = self.create()
        self.cli('finish', run)
        manifest = run / 'manifest.json'
        data = json.loads(manifest.read_text())
        record = next(iter(data['profiles'].values()))
        record['allocated'] = 15 * 1024 ** 3
        manifest.write_text(json.dumps(data))
        self.assertIn('15 GiB threshold', self.cli('status'))
        data['profiles']['../../outside'] = record
        manifest.write_text(json.dumps(data))
        self.cli('clean', '--completed', fails=True)
        self.assertTrue(profile.exists())

    def test_inspection_unavailable(self):
        idle = runpy.run_path(str(CLI))['idle']
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 1, b'', b'')):
            with self.assertRaisesRegex(ValueError, 'cannot verify'):
                idle(self.home)

    def test_escape(self):
        run, profile = self.create()
        outside = self.home / 'outside'
        profile.rename(outside)
        profile.symlink_to(outside)
        self.cli('finish', run, fails=True)
        self.cli('clean', '--completed', '--run', outside, fails=True)
        self.cli('start', 'exact-design', '..', '--base', 'a', '--head', 'b',
                 '--owner', 'me', fails=True)
        self.assertTrue((outside / 'object').exists())


if __name__ == '__main__':
    unittest.main()
