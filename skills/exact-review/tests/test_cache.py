"""Integration tests on macOS. All writes go under a fresh temporary HOME."""
import os
import json
import runpy
from unittest.mock import patch
from pathlib import Path
import subprocess
import sys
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

    def test_launching_shell_is_not_activity(self):
        run, profile = self.create()
        self.cli('finish', run)
        other = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)', str(run)])
        self.addCleanup(other.kill)
        self.assertIn('active review', self.cli('clean', '--completed', '--run', run, fails=True))
        other.kill()
        other.wait()
        subprocess.run(['/bin/sh', '-c', f'"{CLI}" clean --completed --run "{run}"; :'], check=True,
                       env=dict(os.environ, HOME=str(self.home)), capture_output=True)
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
        self.cli('finish', run)
        self.cli('clean', '--completed', '--run', outside, fails=True)
        self.cli('clean', '--completed', '--run', run)
        self.assertFalse(os.path.lexists(profile))
        self.cli('start', 'exact-design', '..', '--base', 'a', '--head', 'b',
                 '--owner', 'me', fails=True)
        self.cli('start', '../outside', 'pr-1', '--base', 'a', '--head', 'b',
                 '--owner', 'me', fails=True)
        self.assertTrue((outside / 'object').exists())

    def test_cleans_every_build_folder(self):
        run = Path(self.cli('start', 'exact-sample-app', 'pr-2', '--owner', 'one',
                            '--base', 'a', '--head', 'b').strip())
        for side in ('base', 'head'):
            locked = run / side / 'target/tests/debug'
            locked.mkdir(parents=True)
            (locked / 'object').write_bytes(b'a' * 16384)
            locked.chmod(0o500)
        (run / 'evidence/log.txt').touch()
        self.cli('finish', run)
        self.assertIn('Would remove', self.cli('clean', '--dry-run', '--run', run))
        self.cli('clean', '--completed', '--run', run)
        self.assertFalse((run / 'base').exists() or (run / 'head').exists())
        self.assertTrue((run / 'evidence/log.txt').exists())
        self.assertEqual(json.loads((run / 'manifest.json').read_text())['state'], 'cleaned')

    def test_nested_checkouts_and_revisions(self):
        repo = self.home / 'repo'
        git = lambda *args: subprocess.run(['git', '-C', repo, *args], check=True,
                                           capture_output=True, text=True).stdout.strip()
        repo.mkdir()
        git('init', '--quiet')
        git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '--quiet', '--allow-empty', '-m', 'a')
        result = subprocess.run([CLI, 'start', 'exact-sample-app', 'pr-4', '--owner', 'one',
                                 '--base', 'HEAD', '--head', 'local-diff'], cwd=repo, text=True,
                                capture_output=True, env=dict(os.environ, HOME=str(self.home)))
        run = Path(result.stdout.strip())
        data = json.loads((run / 'manifest.json').read_text())
        self.assertEqual((data['base'], data['head']), (git('rev-parse', 'HEAD'), 'local-diff'))
        dependency = run / 'head/.deps/game/.git'
        dependency.mkdir(parents=True)
        self.cli('finish', run)
        (dependency / 'index').touch()
        self.cli('clean', '--completed', '--run', run)
        self.assertFalse((run / 'head').exists())
        other = Path(self.cli('start', 'exact-sample-app', 'pr-5', '--owner', 'one',
                              '--base', 'a', '--head', 'b').strip())
        (other / 'head/sub').mkdir()
        (other / 'head/sub/.git').write_text('gitdir: /elsewhere\n')
        self.assertIn('linked worktree', self.cli('finish', other, fails=True))

    def test_seed_clones_a_completed_run(self):
        run, profile = self.create()
        self.cli('start', 'exact-engine-vfx', 'pr-1', '--owner', 'two', '--base', 'a',
                 '--head', 'b', '--seed', run, fails=True)
        self.cli('finish', run)
        self.cli('start', 'exact-design', 'pr-1', '--owner', 'two', '--base', 'a',
                 '--head', 'b', '--seed', run, fails=True)
        seeded = Path(self.cli('start', 'exact-engine-vfx', 'pr-1-r2', '--owner', 'two',
                               '--base', 'a', '--head', 'c', '--seed', run).strip())
        copy = seeded / profile.relative_to(run) / 'object'
        self.assertEqual(copy.read_bytes(), (profile / 'object').read_bytes())
        self.assertEqual(json.loads((seeded / 'manifest.json').read_text())['seed'], str(run))

    def test_start_warns_about_a_full_cache(self):
        run, _ = self.create()
        self.cli('finish', run)
        manifest = run / 'manifest.json'
        data = json.loads(manifest.read_text())
        next(iter(data['profiles'].values()))['allocated'] = 50 * 1024 ** 3
        manifest.write_text(json.dumps(data))
        self.assertIn('50 GiB', self.cli('start', 'exact-design', 'pr-3', '--owner', 'one',
                                         '--base', 'a', '--head', 'b'))


if __name__ == '__main__':
    unittest.main()
