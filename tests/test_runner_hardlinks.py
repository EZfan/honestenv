import io
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from honestenv.runner import DockerRunner


class HardlinkTests(unittest.TestCase):
    def check_archive(self, content, raises):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            (source / 'a').write_bytes(content)
            (source / 'b').write_bytes(b'abc')
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode='w') as tar:
                member = tarfile.TarInfo('tests/a')
                member.size = len(content)
                tar.addfile(member, io.BytesIO(content))
                member = tarfile.TarInfo('tests/b')
                member.type = tarfile.LNKTYPE
                member.linkname = 'tests/a'
                tar.addfile(member)
            runner = object.__new__(DockerRunner)
            ok = subprocess.CompletedProcess([], 0, '', '')
            with patch.object(runner, 'exec', return_value=ok), patch.object(runner, 'cp', return_value=ok), patch('honestenv.runner.subprocess.run', return_value=subprocess.CompletedProcess([], 0, buf.getvalue(), b'')):
                if raises:
                    with self.assertRaisesRegex(RuntimeError, 'tests integrity mismatch:'):
                        runner.copy_tests(source, 'cid', 10)
                else:
                    runner.copy_tests(source, 'cid', 10)

    def test_matching_hardlink(self):
        self.check_archive(b'abc', False)

    def test_changed_hardlink(self):
        self.check_archive(b'xyz', True)
