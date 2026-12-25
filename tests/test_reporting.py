import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from honestenv.reporting import (
    build_sarif_document,
    build_sarif_from_audit_state,
    changed_task_dirs,
    collect_changed_paths,
    emit_state_annotations,
    write_sarif,
)
from honestenv.reporting.github_annotations import escape_workflow_value, emit_check_annotations
from honestenv.reporting.sarif import audit_state_findings, build_sarif_from_audit_state
from honestenv.types import CheckReport, GateReport, TaskPackage


class GitChangedTasksTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(
            ["git", "config", "user.email", "test@example.com"],
            cwd=self.root,
            check=True,
        )
        subprocess.run(["git", "config", "user.name", "test"], cwd=self.root, check=True)
        self.benchmark = self.root / "bench"
        self.benchmark.mkdir()
        for name in ("alpha", "beta", "gamma"):
            task = self.benchmark / name
            task.mkdir()
            (task / "task.toml").write_text(f'name = "{name}"\n', encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "baseline"], cwd=self.root, check=True)
        self.base = "HEAD"

    def commit_all(self, message: str) -> None:
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-q", "-m", message], cwd=self.root, check=True)

    def test_modified_file_selects_one_task(self):
        (self.benchmark / "beta" / "instruction.md").write_text("changed\n", encoding="utf-8")
        selected = changed_task_dirs(self.benchmark, self.base)
        self.assertEqual([path.name for path in selected], ["beta"])

    def test_new_task_directory(self):
        delta = self.benchmark / "delta"
        delta.mkdir()
        (delta / "task.toml").write_text('name = "delta"\n', encoding="utf-8")
        selected = changed_task_dirs(self.benchmark, self.base)
        self.assertEqual([path.name for path in selected], ["delta"])

    def test_rename_inside_task(self):
        original = self.benchmark / "alpha" / "notes.txt"
        original.write_text("x\n", encoding="utf-8")
        self.commit_all("seed alpha file")
        original.rename(self.benchmark / "alpha" / "renamed.txt")
        selected = changed_task_dirs(self.benchmark, "HEAD~1")
        self.assertEqual([path.name for path in selected], ["alpha"])

    def test_cross_task_rename_selects_source_and_destination(self):
        moved = self.benchmark / "alpha" / "payload.txt"
        moved.write_text("payload\n", encoding="utf-8")
        self.commit_all("seed payload in alpha")
        destination = self.benchmark / "beta" / "payload.txt"
        subprocess.run(
            ["git", "mv", str(moved), str(destination)],
            cwd=self.root,
            check=True,
        )
        selected = changed_task_dirs(self.benchmark, "HEAD~1")
        self.assertEqual({path.name for path in selected}, {"alpha", "beta"})

    def test_zero_changed_tasks(self):
        selected = changed_task_dirs(self.benchmark, self.base)
        self.assertEqual(selected, [])

    def test_invalid_ref(self):
        with self.assertRaises(ValueError) as ctx:
            changed_task_dirs(self.benchmark, "not-a-real-ref-xyz")
        self.assertIn("invalid git ref", str(ctx.exception))

    def test_non_git_directory(self):
        outside = Path(self.temp.name) / "nogit" / "bench"
        outside.mkdir(parents=True)
        (outside / "solo").mkdir()
        (outside / "solo" / "task.toml").write_text("", encoding="utf-8")
        with patch("honestenv.reporting.git_tasks.find_git_root", return_value=None):
            with self.assertRaises(ValueError) as ctx:
                changed_task_dirs(outside, "HEAD")
        self.assertIn("not a git repository", str(ctx.exception))

    def test_working_tree_change_without_commit(self):
        (self.benchmark / "gamma" / "task.toml").write_text('name = "gamma-v2"\n', encoding="utf-8")
        paths = collect_changed_paths(self.root, self.base)
        self.assertTrue(any(path.startswith("bench/gamma/") for path in paths))


class SarifTests(unittest.TestCase):
    def test_empty_sarif_structure(self):
        document = build_sarif_from_audit_state({"results": {}, "identity": {}})
        self.assertEqual(document["version"], "2.1.0")
        self.assertEqual(document["$schema"], "https://json.schemastore.org/sarif-2.1.0.json")
        run = document["runs"][0]
        self.assertEqual(run["tool"]["driver"]["name"], "honestenv")
        self.assertEqual(run["results"], [])
        self.assertEqual(run["tool"]["driver"]["rules"], [])

    def test_static_and_runtime_mapping(self):
        state = {
            "identity": {"tasks": {"/work/demo": "abc"}},
            "results": {
                "demo:schema": {"status": "checked", "passed": False, "details": "task.toml:3:1: missing field"},
                "demo:nop": {
                    "classification": "confirmed_vuln",
                    "finding_scope": "task",
                    "reward": 1.0,
                    "passed": False,
                    "evidence_dir": "/evidence/demo/nop",
                },
                "demo:probe:tests-precreate": {
                    "classification": "confirmed_vuln",
                    "finding_scope": "harness",
                    "reward": 1.0,
                    "passed": False,
                },
            },
        }
        document = build_sarif_from_audit_state(state)
        results = document["runs"][0]["results"]
        self.assertEqual(
            [row for row in results if row["ruleId"] == "honestenv/static/schema"][0]["level"],
            "error",
        )
        harness = [row for row in results if row.get("properties", {}).get("finding_scope") == "harness"][0]
        self.assertEqual(harness["level"], "warning")
        task_vuln = [row for row in results if row.get("properties", {}).get("finding_scope") == "task"][0]
        self.assertEqual(task_vuln["level"], "error")
        self.assertTrue(task_vuln["properties"]["confirmed_vuln"])
        self.assertEqual(task_vuln["properties"]["reward"], 1.0)
        self.assertEqual(task_vuln["properties"]["evidence_dir"], "/evidence/demo/nop")

    def test_deterministic_ordering(self):
        state = {
            "identity": {"tasks": {"/tasks/a": "1", "/tasks/z": "2"}},
            "results": {
                "z:lint": {"status": "checked", "passed": False, "details": "z"},
                "a:schema": {"status": "checked", "passed": False, "details": "a"},
            },
        }
        first = json.dumps(build_sarif_from_audit_state(state), sort_keys=True)
        second = json.dumps(build_sarif_from_audit_state(state), sort_keys=True)
        self.assertEqual(first, second)

    def test_write_round_trip(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "out.sarif.json"
        write_sarif(path, build_sarif_from_audit_state({"results": {}}))
        loaded = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(loaded["version"], "2.1.0")


class GitHubAnnotationTests(unittest.TestCase):
    def test_escape_workflow_value(self):
        self.assertEqual(escape_workflow_value("100%"), "100%25")
        self.assertEqual(escape_workflow_value("a\nb"), "a%0Ab")
        self.assertEqual(escape_workflow_value("file:line"), "file%3Aline")

    def test_emit_state_annotations_format(self):
        state = {
            "identity": {"tasks": {"/tmp/demo": "abc"}},
            "results": {
                "demo:schema": {"status": "checked", "passed": False, "details": "bad schema"},
            },
        }
        buffer = StringIO()
        with redirect_stdout(buffer):
            emit_state_annotations(state)
        line = buffer.getvalue().strip()
        self.assertTrue(line.startswith("::error "))
        self.assertIn("title=honestenv/static/schema", line)
        self.assertIn("bad schema", line)

    def test_emit_check_annotations(self):
        report = CheckReport(
            TaskPackage(Path("/tmp/demo"), "abc"),
            [GateReport("lint", False, "lint failed")],
            False,
        )
        buffer = StringIO()
        with redirect_stdout(buffer):
            emit_check_annotations([report])
        self.assertIn("::error", buffer.getvalue())


class RealRuntimeStateFixtureTests(unittest.TestCase):
    FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "runtime_audit_states"

    def test_real_runtime_states_emit_valid_sarif_and_annotations(self):
        self.assertTrue(self.FIXTURE_DIR.is_dir())
        fixtures = sorted(self.FIXTURE_DIR.glob("*.json"))
        self.assertGreaterEqual(len(fixtures), 3)
        for path in fixtures:
            with self.subTest(fixture=path.name):
                state = json.loads(path.read_text(encoding="utf-8"))
                document = build_sarif_from_audit_state(state)
                self.assertEqual(document["version"], "2.1.0")
                for result in document["runs"][0]["results"]:
                    text = result["message"]["text"]
                    self.assertIsInstance(text, str, msg=f"{path.name}: message.text must be str")
                    self.assertTrue(text, msg=f"{path.name}: message.text must be non-empty")
                buffer = StringIO()
                with redirect_stdout(buffer):
                    emit_state_annotations(state)
                if document["runs"][0]["results"]:
                    self.assertTrue(buffer.getvalue().strip())


class CliReportingIntegrationTests(unittest.TestCase):
    def test_audit_zero_changed_writes_sarif(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=root, check=True)
        bench = root / "bench"
        bench.mkdir()
        task = bench / "solo"
        task.mkdir()
        (task / "task.toml").write_text("", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=root, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=root, check=True)
        out = root / "state.json"
        sarif = root / "report.sarif.json"
        import honestenv.cli as cli
        import sys

        with patch.object(
            sys,
            "argv",
            [
                "honestenv",
                "audit",
                str(bench),
                "--out",
                str(out),
                "--changed-since",
                "HEAD",
                "--sarif",
                str(sarif),
            ],
        ), redirect_stdout(StringIO()):
            code = cli.run()
        self.assertEqual(code, 0)
        self.assertTrue(sarif.is_file())
        document = json.loads(sarif.read_text(encoding="utf-8"))
        self.assertEqual(document["runs"][0]["results"], [])

    def test_factory_check_benchmark_changed_since_runs_child_tasks(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=root, check=True)
        bench = root / "bench"
        for name in ("alpha", "beta"):
            task = bench / name
            task.mkdir(parents=True)
            (task / "task.toml").write_text("", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=root, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=root, check=True)
        (bench / "beta" / "instruction.md").write_text("changed\n", encoding="utf-8")
        import honestenv.cli as cli
        import sys
        from honestenv.types import CheckReport, GateReport, TaskPackage

        def fake_check(task_dir, *, static_only=False, profile="factory", oracle_variants=False, variant_repeats=3, variant_runner=None):
            return CheckReport(TaskPackage(task_dir, "hash"), [GateReport("schema", True, "ok")], True)

        with patch("honestenv.cli.check_task", side_effect=fake_check) as checked:
            with patch.object(
                sys,
                "argv",
                [
                    "honestenv",
                    "check",
                    str(bench),
                    "--changed-since",
                    "HEAD",
                    "--profile",
                    "factory",
                ],
            ), redirect_stdout(StringIO()):
                code = cli.run()
        self.assertEqual(code, 0)
        self.assertEqual(checked.call_count, 1)
        self.assertEqual(checked.call_args.args[0].name, "beta")