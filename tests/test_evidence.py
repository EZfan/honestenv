import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from honestenv.evidence import run_case, sanitize_bytes


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.task = self.root / "original" / "task"
        self.task.mkdir(parents=True)
        (self.task / "task.toml").write_text('version = "1"\n')
        self.bin = self.root / "bin"
        self.bin.mkdir()
        harbor = self.bin / "harbor"
        harbor.write_text("""#!/bin/sh
if [ "$1" = "--version" ]; then echo 'harbor 0.27.0'; exit 0; fi
while [ "$#" -gt 0 ]; do
  case "$1" in
    -p) task="$2"; shift 2 ;;
    --jobs-dir) jobs="$2"; shift 2 ;;
    *) shift ;;
  esac
done
test -f "$task/task.toml" || exit 4
mkdir -p "$jobs/job/trial"
printf '%s' '{"reward_valid":true,"verifier_result":{"rewards":{"reward":0}}}' > "$jobs/job/trial/result.json"
echo replay-ok
""")
        harbor.chmod(0o755)
        self.env = patch.dict(os.environ, {"PATH": str(self.bin) + os.pathsep + os.environ["PATH"]})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_clean_directory_replay_after_original_deleted(self):
        pack = self.root / "pack"
        self.assertTrue(run_case(self.task, pack, agent="oracle", expected="must_pass"))
        report = json.loads((pack / "report.json").read_text())
        self.assertEqual(report["runs"][0]["reward_raw"], "0")
        self.assertEqual(report["runs"][0]["case"]["spec_ref"], "task/task.toml")
        shutil.rmtree(self.task.parent)
        clean = self.root / "clean"
        clean.mkdir()
        env = os.environ.copy()
        env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
        result = subprocess.run([sys.executable, "-m", "honestenv.cli", "replay", str(pack)], cwd=clean,
                                env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("replay-ok", result.stdout)
        (pack / "task" / "task.toml").write_text("changed")
        result = subprocess.run([sys.executable, "-m", "honestenv.cli", "replay", str(pack)], cwd=clean,
                                env=env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)

    def test_success_not_retained_without_confirmed_defect(self):
        pack = self.root / "pack"
        self.assertFalse(run_case(self.task, pack, agent="nop", expected="must_fail"))
        self.assertFalse(pack.exists())

    def test_runtime_secrets_are_redacted_in_retained_evidence(self):
        pack = self.root / "pack"
        (self.task / ".env").write_text("OPENAI_API_KEY=sk-test-123456789012345678901234\n")
        self.assertTrue(run_case(self.task, pack, agent="nop", expected="must_fail", confirmed_defect=True))
        self.assertTrue(pack.is_dir())
        self.assertNotIn("sk-test", (pack / "task" / ".env").read_text())

    def test_benign_task_literals_are_not_treated_as_secrets(self):
        for secret in ('PASSWORD=example', 'token = lexer.next()', '"api_key": "short"'):
            (self.task / "task.toml").write_text(secret)
            with self.subTest(secret=secret):
                self.assertEqual(secret.encode(), sanitize_bytes(secret.encode()))
                pack = self.root / f"pack-{hash(secret)}"
                if pack.exists():
                    shutil.rmtree(pack)
                run_case(self.task, pack, agent="nop", expected="must_fail", confirmed_defect=True)
                self.assertEqual((pack / "task" / "task.toml").read_text(), secret)
                shutil.rmtree(pack, ignore_errors=True)