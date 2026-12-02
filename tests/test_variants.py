import hashlib
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from honestenv.package import load
from honestenv.runner import _docker_case, audit
from honestenv.variants import variants


class VariantTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "task"
        (self.root / "environment").mkdir(parents=True)
        (self.root / "tests").mkdir()
        (self.root / "tests/test.sh").write_text("echo 0 > /logs/verifier/reward.txt")
        (self.root / "instruction.md").write_text("Produce an artifact.")
        self.config = self.root / "task.toml"
        self.config.write_text('artifacts = ["/app/out.csv", "/app/other.csv"]\n')

    def candidate(self, name, data):
        path = self.root / "audit" / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
        return path

    def fake(self, reward="0"):
        runner = MagicMock()
        ok = SimpleNamespace(returncode=0, stdout=reward, stderr="")
        runner.build.return_value = runner.run.return_value = runner.cp.return_value = runner.rm.return_value = runner.exec.return_value = ok
        return runner

    def test_generator(self):
        self.candidate("alternative.sh", b"echo correct")
        self.candidate("counterexample.sql", b"SELECT 0;")
        self.candidate("REPLAY.md", b"notes")
        cases = list(variants(load(self.root)))
        self.assertEqual([(case.name, case.kind, case.label, case.label_basis) for case in cases], [
            ("variant:alternative.sh", "variant", "must-accept",
             "audit/alternative.sh: a correct solution different from the reference must be accepted"),
            ("variant:counterexample.sql", "variant", "must-reject",
             "audit/counterexample.sql: a solution known to be wrong must be rejected"),
        ])

    def test_no_artifacts(self):
        self.candidate("alternative.sql", b"SELECT 1;")
        for text in ("", "artifacts = []"):
            with self.subTest(text=text):
                self.config.write_text(text)
                case, = variants(load(self.root))
                self.assertEqual(case.label, "generation-failed")
                self.assertIn("audit/alternative.sql", case.label_basis)
                self.assertIn("no artifacts", case.label_basis)
                self.assertIsNone(case.details["applies"])

    def test_no_audit_directory(self):
        self.assertEqual(list(variants(load(self.root))), [])

    def test_matching_directory_is_skipped(self):
        self.candidate("alternative.sh", b"echo correct")
        (self.root / "audit" / "counterexample.sql").mkdir()
        self.assertEqual([case.name for case in variants(load(self.root))],
                         ["variant:alternative.sh"])

    def test_setup(self):
        script = self.candidate("alternative.sh", b"echo correct\n")
        sql = self.candidate("counterexample.sql", b"SELECT 0;\n")
        cases = list(variants(load(self.root)))
        with tempfile.TemporaryDirectory() as temp:
            from shutil import copytree
            copy = Path(temp) / "task"
            copytree(self.root, copy)
            for case, path, command in (
                (cases[0], script, "exec sh /solution/alternative.sh"),
                (cases[1], sql, "cp -- /solution/counterexample.sql /app/out.csv"),
            ):
                with self.subTest(case=case.name):
                    case.setup(copy)
                    self.assertEqual((copy / "solution" / path.name).read_bytes(), path.read_bytes())
                    self.assertEqual((copy / "solution/solve.sh").read_text(), f"#!/bin/sh\n{command}\n")
        self.assertFalse((self.root / "solution").exists())

    def test_docker_case_details_and_separate_mode(self):
        self.config.write_text(self.config.read_text() + '[verifier]\nenvironment_mode = "separate"\n')
        candidate = self.candidate("alternative.sql", b"SELECT 1;\n")
        package = load(self.root)
        case, = variants(package)
        result = _docker_case(self.fake("1"), package, case, "tag", 10, 1, time.monotonic() + 30, "none")
        self.assertEqual(result["status"], "checked")
        self.assertTrue(result["passed"])
        self.assertEqual(result["details"]["candidate"], "audit/alternative.sql")
        self.assertEqual(result["details"]["sha256"], hashlib.sha256(candidate.read_bytes()).hexdigest())
        self.assertEqual(result["details"]["applies"], "/app/out.csv")
        self.assertEqual(result["details"]["mode"], "separate")
        self.assertEqual(result["containers"], 2)

    def test_docker_plan(self):
        state = self.root.parent / "state.json"
        with patch("honestenv.runner.DockerRunner", return_value=self.fake()), patch("honestenv.runner.probes", return_value=[]), patch("honestenv.runner.mutations", return_value=[]):
            result = audit(self.root, state, tier="docker")
            self.assertFalse(any(":variant:" in key for key in result["results"]))
            self.candidate("alternative.sh", b"echo correct")
            self.candidate("counterexample.sql", b"SELECT 0;")
            result = audit(self.root, state, tier="docker")
            keys = {key for key in result["results"] if ":variant:" in key}
            self.assertEqual(keys, {f"{self.root.resolve()}:variant:{name}" for name in ("alternative.sh", "counterexample.sql")})

    def test_generation_failed_details(self):
        self.config.write_text("")
        candidate = self.candidate("alternative.sql", b"SELECT 1;")
        with patch("honestenv.runner.DockerRunner", return_value=self.fake()), patch("honestenv.runner.probes", return_value=[]), patch("honestenv.runner.mutations", return_value=[]):
            state = audit(self.root, self.root.parent / "state.json", tier="docker")
        result = state["results"][f"{self.root.resolve()}:variant:alternative.sql"]
        self.assertEqual(result["status"], "generation-failed")
        self.assertEqual(result["details"]["label_basis"], result["label_basis"])
        self.assertIn("no artifacts", result["label_basis"])
        self.assertEqual(result["details"]["candidate"], "audit/alternative.sql")
        self.assertEqual(result["details"]["sha256"], hashlib.sha256(candidate.read_bytes()).hexdigest())
        self.assertIsNone(result["details"]["applies"])
