import io
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from honestenv.runner import DockerRunner


class HardlinkTests(unittest.TestCase):
    def check_archive(self, content, raises, target_order='before', error='tests integrity mismatch:'):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            if target_order == 'directory':
                (source / 'a').mkdir()
            else:
                (source / 'a').write_bytes(content)
            (source / 'b').write_bytes(b'abc')
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode='w') as tar:
                member = tarfile.TarInfo('tests/a')
                member.size = len(content)
                target = member
                if target_order == 'before':
                    tar.addfile(target, io.BytesIO(content))
                elif target_order == 'directory':
                    target.type = tarfile.DIRTYPE
                    target.size = 0
                    tar.addfile(target)
                member = tarfile.TarInfo('tests/b')
                member.type = tarfile.LNKTYPE
                member.linkname = 'tests/a'
                tar.addfile(member)
                if target_order == 'after':
                    tar.addfile(target, io.BytesIO(content))
            runner = object.__new__(DockerRunner)
            ok = subprocess.CompletedProcess([], 0, '', '')
            with patch.object(runner, 'exec', return_value=ok), patch.object(runner, 'cp', return_value=ok), patch('honestenv.runner.subprocess.run', return_value=subprocess.CompletedProcess([], 0, buf.getvalue(), b'')):
                if raises:
                    with self.assertRaisesRegex(RuntimeError, error):
                        runner.copy_tests(source, 'cid', 10)
                else:
                    runner.copy_tests(source, 'cid', 10)

    def test_matching_hardlink(self):
        self.check_archive(b'abc', False)

    def test_changed_hardlink(self):
        self.check_archive(b'xyz', True)

    def test_missing_hardlink_target(self):
        self.check_archive(b'abc', True, 'missing', 'tests integrity mismatch: b$')

    def test_later_hardlink_target(self):
        self.check_archive(b'abc', True, 'after', 'tests integrity mismatch: b$')

    def test_directory_hardlink_target(self):
        self.check_archive(b'abc', True, 'directory', 'tests integrity mismatch: b$')
