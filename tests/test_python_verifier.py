import tempfile
import unittest
from pathlib import Path

from honestenv.gates.python_verifier import python_verifier_warnings


class PythonVerifierTest(unittest.TestCase):
    def warnings(self, source):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'tests').mkdir()
            (root / 'tests' / 'verify.py').write_text(source)
            return python_verifier_warnings(root)

    def test_intersection_thresholds(self):
        for source in ('assert len(actual & expected) > 2',
                       'score = len(actual.intersection(expected))\nassert score >= 2'):
            with self.subTest(source=source):
                result = self.warnings(source)
                self.assertTrue(any('HE-005: tests/verify.py:' in item for item in result))
                self.assertIn('complete sets', result[0])

    def test_exact_and_unrelated_comparisons(self):
        for source in ('assert set(actual) == set(expected)',
                       'assert len(actual & expected) > 2 and set(actual) == set(expected)',
                       'assert score > 2', 'assert len(actual) > 2'):
            with self.subTest(source=source):
                self.assertFalse(any('HE-005' in item for item in self.warnings(source)))

    def test_stdout_and_file_checks(self):
        for source in ('assert result.stdout == "ok"', 'assert output.exists()'):
            with self.subTest(source=source):
                result = self.warnings(source)
                self.assertTrue(any('HE-006: tests/verify.py:1:' in item for item in result))
        for source in ('assert result.stdout == "ok"\nassert mock.called',
                       'assert output.exists()\ndata = json.loads(output.read_text())',
                       'assert output.exists()\nkey.verify(signature, data)',
                       'assert result.returncode == 0'):
            with self.subTest(source=source):
                self.assertFalse(any('HE-006' in item for item in self.warnings(source)))

    def test_ignores_comments_and_bad_python(self):
        self.assertFalse(self.warnings('# assert output.exists()\n'))
        self.assertFalse(self.warnings('assert ('))

    def test_config_regex_comment_risk(self):
        for method in ('search', 'findall', 'match'):
            for source in (
                f'assert re.{method}(r"rate=10r/s", config_text)',
                f'text = Path("/etc/nginx/nginx.conf").read_text()\nassert re.{method}(r"rate=10r/s", text)',
                f'output = subprocess.run(["nginx", "-T"]).stdout\nassert re.{method}(r"^rate=10r/s", output)',
                f'assert re.{method}(pattern="rate=10r/s", string=config, flags=re.MULTILINE)',
            ):
                with self.subTest(source=source):
                    self.assertTrue(any('HE-007: tests/verify.py:' in item for item in self.warnings(source)))

    def test_safe_or_unrelated_regex(self):
        for source in (
            'assert re.search("rate", ordinary_text)',
            'assert re.search(r"^rate=10r/s", config, re.MULTILINE)',
            'assert re.findall(r"^rate=10r/s", config, flags=re.M | re.I)',
            'clean = "\\n".join(line for line in config.splitlines() if not line.lstrip().startswith("#"))\nassert re.search("rate", clean)',
            'clean = "\\n".join(line.split("#", 1)[0] for line in config.splitlines())\nassert re.search("rate", clean)',
        ):
            with self.subTest(source=source):
                self.assertFalse(any('HE-007' in item for item in self.warnings(source)))

    def test_substring_membership(self):
        for source in ('expected_output = "79586"\nassert expected_output in actual_output',
                       'for c in soln.split():\n    assert c in data',
                       'self.assertIn("value", output)'):
            self.assertEqual(len([w for w in self.warnings(source) if 'HE-008' in w]), 1)
        for source in ('assert value == actual', 'assert re.fullmatch("x", actual)',
                       'parsed_list = data.split()\nassert "x" in parsed_list',
                       'match = re.fullmatch("x", data)\nassert "x" in match',
                       'groups = re.search("x", data).groups()\nassert "x" in groups'):
            self.assertFalse(any('HE-008' in w for w in self.warnings(source)))


if __name__ == '__main__':
    unittest.main()
