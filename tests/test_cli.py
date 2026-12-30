import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from unittest.mock import patch

import honestenv
from honestenv import cli
from honestenv.factory import write_lineage
from honestenv.freeze import digest_json
from honestenv.profile import profile_identity
from honestenv.types import GateReport


class CLITest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.task = self.root / "task"
        self.task.mkdir()
        files = {
            "instruction.md": "Complete the task.\n",
            "task.toml": (
                'schema_version = "1.4"\nartifacts = ["/app/program.py"]\n'
                '[environment]\ndocker_image = "alpine@sha256:' + 'a' * 64 + '"\n'
                'network_mode = "no-network"\n[verifier]\nenvironment_mode = "separate"\n'
                'timeout_sec = 30.0\n[agent]\nuser = "agent"\n'
            ),
            "tests/test.sh": "#!/bin/sh\nif python /app/program.py; then\n echo 1 > /logs/verifier/reward.txt\nfi\n",
            "solution/solve.sh": "#!/bin/sh\n",
        }
        for name, content in files.items():
            path = self.task / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        lint = patch("honestenv.cli.check_lint", return_value=GateReport("lint", True, "clean"))
        self.mock_lint = lint.start()
        self.addCleanup(lint.stop)
        agent = patch(
            "honestenv.cli.check_agent",
            side_effect=lambda package, *, agent, expected_reward: GateReport(agent, True, f"Reward {expected_reward}"),
        )
        self.mock_agent = agent.start()
        self.addCleanup(agent.stop)

    def run_cli(self, *args):
        with patch("sys.argv", ["honestenv", *map(str, args)]):
            with self.assertRaises(SystemExit) as result:
                cli.main()
            return result.exception.code

    def test_version_flag(self):
        with patch("sys.argv", ["honestenv", "--version"]):
            stdout = io.StringIO()
            with redirect_stdout(stdout), self.assertRaises(SystemExit) as exited:
                cli.main()
            self.assertEqual(exited.exception.code, 0)
            self.assertEqual(stdout.getvalue().strip(), f"honestenv {honestenv.__version__}")

    def test_python_module_entrypoint(self):
        import sys

        result = subprocess.run(
            [sys.executable, "-m", "honestenv", "--version"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), f"honestenv {honestenv.__version__}")

    def test_help_shows_examples_and_command_guidance(self):
        for args, expected in (
            (("--help",), ("examples:", "honestenv init my-org/my-task", "--static-only")),
            (("check", "--help"), ("skip Docker oracle/nop trials", "--profile audit")),
            (("audit", "--help"), ("--tier static needs no Docker",)),
        ):
            with self.subTest(args=args):
                stdout = io.StringIO()
                with patch("sys.argv", ["honestenv", *args]), redirect_stdout(stdout), \
                        self.assertRaises(SystemExit) as exited:
                    cli.main()
                self.assertEqual(exited.exception.code, 0)
                rendered = " ".join(stdout.getvalue().split())
                for text in expected:
                    self.assertIn(text, rendered)

    def test_trial_rejects_invalid_stop_after_identical(self):
        for value in (1, -1):
            out = self.root / 'out'
            self.assertEqual(self.run_cli('trial', self.task, '--base-url', 'http://127.0.0.1:1/v1', '--model', 'm', '--out', out, '--stop-after-identical', value), 2)
            self.assertFalse(out.exists())

    def test_trial_screening_defaults_and_conflicts(self):
        base = ('trial', self.task, '--base-url', 'http://localhost/v1', '--model', 'm', '--out', self.root / 'out')
        for flags, expected in (((), (512, 0, False)), (('--screening',), (2048, 3, True)),
                                (('--screening', '--max-tokens', '2048', '--stop-after-identical', '3'), (2048, 3, True))):
            with self.subTest(flags=flags), patch('honestenv.trials.run_trials', return_value=0) as run:
                self.assertEqual(self.run_cli(*base, *flags), 0)
                args = run.call_args.args[0]
                self.assertEqual((args.max_tokens, args.stop_after_identical, args.screening), expected)
        for flags in (('--max-tokens', '512'), ('--stop-after-identical', '0')):
            with self.subTest(flags=flags), patch('honestenv.trials.run_trials') as run:
                self.assertEqual(self.run_cli(*base, '--screening', *flags), 2)
                run.assert_not_called()

    def test_record_exposure(self):
        write_lineage({"config": {"seed": 0, "count": 0}, "items": []}, self.root)
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(self.run_cli("record-exposure", self.root, "--split", "train", "--actor", "tester", "--note", "review"), 0)
        entry = json.loads(stdout.getvalue())
        self.assertEqual(set(entry), {"at", "split", "actor", "note"})
        self.assertEqual({k: entry[k] for k in ("split", "actor", "note")}, {"split": "train", "actor": "tester", "note": "review"})
        self.assertEqual(json.loads((self.root / "lineage.json").read_text())["exposure_log"], [entry])

    def test_record_exposure_warns_for_eval_and_all(self):
        write_lineage({"config": {"seed": 0, "count": 0}, "items": []}, self.root)
        for split in ("eval", "all"):
            with self.subTest(split=split):
                stdout = io.StringIO()
                with redirect_stdout(stdout):
                    self.assertEqual(self.run_cli("record-exposure", self.root, "--split", split, "--actor", "tester", "--note", "review"), 0)
                self.assertEqual(json.loads(stdout.getvalue())["warning"], "eval split exposed; hold-out status changed")

    def test_record_exposure_missing_lineage(self):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(self.run_cli("record-exposure", self.root, "--split", "train", "--actor", "tester", "--note", "review"), 2)
        self.assertIn("honestenv: invalid or missing lineage manifest", stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())

    def test_record_exposure_rejects_invalid_split(self):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(self.run_cli("record-exposure", self.root, "--split", "bogus", "--actor", "tester", "--note", "review"), 2)
        self.assertIn("invalid choice: 'bogus'", stderr.getvalue())

    def test_record_exposure_requires_actor_and_note(self):
        write_lineage({"config": {"seed": 0, "count": 0}, "items": []}, self.root)
        for required, supplied in (("--actor", ("--note", "review")), ("--note", ("--actor", "tester"))):
            with self.subTest(required=required):
                stderr = io.StringIO()
                with redirect_stderr(stderr):
                    self.assertEqual(self.run_cli("record-exposure", self.root, "--split", "train", *supplied), 2)
                self.assertIn(f"the following arguments are required: {required}", stderr.getvalue())
                self.assertNotIn("Traceback", stderr.getvalue())
        self.assertEqual(json.loads((self.root / "lineage.json").read_text())["exposure_log"], [])

    def test_card(self):
        pack = self.root / "pack"
        pack.mkdir()
        shutil.copytree(self.task, pack / "one")
        shutil.copytree(self.task, pack / "two")
        self.assertEqual(self.run_cli("freeze", pack, "--version", "1", "--date", "2026-01-01"), 0)
        out = self.root / "card.json"
        markdown = self.root / "card.md"
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(self.run_cli("card", pack, "--out", out, "--purpose", "reference",
                                          "--markdown", markdown), 0)
        card = json.loads(out.read_text())
        self.assertEqual(card["pack"], "pack")
        self.assertEqual(card["version"], "1")
        self.assertEqual(card["missing"], ["exposure", "license", "notes", "source", "splits", "trials"])
        self.assertEqual(json.loads(stdout.getvalue()), card["missing"])
        self.assertTrue(out.read_bytes().endswith(b"\n"))
        self.assertIn("# pack 1 (reference)", markdown.read_text())

    def test_card_input_errors(self):
        pack = self.root / "pack"
        pack.mkdir()
        shutil.copytree(self.task, pack / "one")
        self.assertEqual(self.run_cli("freeze", pack, "--version", "1", "--date", "2026-01-01"), 0)
        out = self.root / "card.json"
        notes = self.root / "notes.json"
        notes.write_text("[]")
        for target, options, message in ((self.task, (), "not frozen"),
                                         (pack, ("--audit", self.root / "absent.json"), "absent.json"),
                                         (pack, ("--notes", notes), "notes.json")):
            with self.subTest(target=target, options=options):
                stderr = io.StringIO()
                with redirect_stderr(stderr):
                    self.assertEqual(self.run_cli("card", target, "--out", out, "--purpose", "reference", *options), 2)
                lines = stderr.getvalue().splitlines()
                self.assertEqual(len(lines), 1)
                self.assertTrue(lines[0].startswith("honestenv: "))
                self.assertIn(message, lines[0])
                self.assertNotIn("Traceback", stderr.getvalue())
                self.assertFalse(out.exists())

    def test_external_audit_matches_check_and_separates_resume_state(self):
        config = self.task / "task.toml"
        config.write_text(config.read_text().replace('"1.4"', '"1.0"').replace('user = "agent"', 'user = "root"'))
        (self.root / "dataset.toml").write_text('[metadata.harbor.lint]\nrules = ["rules"]\n')
        report = self.root / "report.json"
        state = self.root / "state.json"
        subprocess.run(["honestenv", "check", self.task, "--profile", "audit", "--static-only", "--out", report],
                       capture_output=True, check=True)
        gates = json.loads(report.read_text())["gates"]
        self.assertIn("[root-agent]", gates[1]["details"])
        self.assertIn("dataset.toml lists lint rules", gates[1]["details"])
        command = ["honestenv", "audit", self.root, "--out", state]
        for tier in ("static", "fast"):
            result = subprocess.run([*command, "--profile", "audit", "--tier", tier], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)["results"], {
                f"task:{name}": {"status": "checked", "passed": gate["passed"], "details": gate["details"]}
                for name, gate in zip(
                    ("schema", "lint", "baseline", "reward-contract", "verifier-fn"),
                    gates,
                    strict=True,
                )
            })
        resumed = subprocess.run([*command, "--resume"], capture_output=True, text=True)
        self.assertEqual(resumed.returncode, 2)
        self.assertIn("resume state does not match", resumed.stderr)

        broken = self.root / "broken"
        broken.mkdir()
        (broken / "instruction.md").write_text("Missing task config")
        config.write_text("invalid = [")
        result = subprocess.run([*command, "--profile", "audit"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        rows = json.loads(state.read_text())["results"]
        self.assertEqual(set(rows), {"task:schema", "broken:schema"})
        self.assertIn("Cannot parse task.toml", rows["task:schema"]["details"])
        self.assertIn("Missing task.toml", rows["broken:schema"]["details"])

    def test_external_audit_dispatches_runtime_tiers_and_rejects_plugins(self):
        state = self.root / "state.json"
        for tier in ("docker", "full"):
            args = ("audit", self.task, "--profile", "audit", "--tier", tier, "--out", state)
            with self.subTest(tier=tier), patch("honestenv.runtime_audit.audit_runtime") as runtime:
                with redirect_stderr(io.StringIO()) as error:
                    self.assertEqual(self.run_cli(*args, "--plugin", "example"), 2)
                self.assertIn("--plugin is unavailable", error.getvalue())
                runtime.assert_not_called()
                self.assertFalse(state.exists())

                runtime.return_value = {"complete": True, "results": {}}
                self.assertEqual(self.run_cli(*args), 0)
                runtime.assert_called_once()
                self.assertEqual(runtime.call_args.kwargs["tier"], tier)

    def test_check_writes_report_and_returns_gate_status(self):
        output = self.root / "report.json"
        self.assertEqual(self.run_cli("check", self.task, "--out", output), 0)
        report = json.loads(output.read_text(encoding="utf-8"))
        self.assertTrue(report["passed"])
        self.assertEqual(report["package"]["root"], str(self.task.resolve()))
        self.assertEqual(
            [gate["name"] for gate in report["gates"]],
            ["schema", "lint", "factory", "reward-contract", "verifier-fn", "oracle", "nop"],
        )
        self.mock_lint.return_value = GateReport("lint", False, "issues")
        self.assertEqual(self.run_cli("check", self.task, "--out", output), 1)
        self.assertFalse(json.loads(output.read_text(encoding="utf-8"))["passed"])

    def test_check_rejects_non_task_paths_with_guidance(self):
        empty = self.root / "empty"
        empty.mkdir()
        cases = (
            (self.root / "missing", "task directory does not exist"),
            (empty, "not a task directory"),
        )
        for path, message in cases:
            with self.subTest(path=path):
                stderr = io.StringIO()
                with redirect_stderr(stderr):
                    self.assertEqual(self.run_cli("check", path, "--static-only"), 2)
                self.assertIn(message, stderr.getvalue())
        folder = self.root / "folder"
        (folder / "one").mkdir(parents=True)
        (folder / "one" / "task.toml").write_text("", encoding="utf-8")
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(self.run_cli("check", folder, "--static-only"), 2)
        self.assertIn("is a folder of tasks", stderr.getvalue())
        self.assertIn("--profile audit", stderr.getvalue())

    def test_check_static_only_skips_runtime(self):
        self.assertEqual(self.run_cli("check", self.task, "--static-only"), 0)
        self.mock_agent.assert_not_called()

    def test_test_gates_checks_each_task_with_static_only(self):
        tasks = self.root / "tasks"
        tasks.mkdir()
        self.task.rename(tasks / "valid")
        invalid = tasks / "invalid"
        invalid.mkdir()
        (invalid / "task.toml").write_text("", encoding="utf-8")
        (tasks / "ignored").mkdir()
        old_cwd = Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, old_cwd)
        self.assertEqual(self.run_cli("test-gates", "--static-only"), 1)
        self.assertEqual(self.mock_lint.call_count, 2)
        self.mock_agent.assert_not_called()
        (invalid / "task.toml").unlink()
        self.assertEqual(self.run_cli("test-gates"), 0)
        self.assertEqual(self.mock_agent.call_count, 2)

    def test_test_gates_missing_or_empty_tasks_dir_is_an_error(self):
        old_cwd = Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, old_cwd)
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(self.run_cli("test-gates", "--static-only"), 2)
        self.assertIn("no tasks/ directory", stderr.getvalue())
        (self.root / "tasks" / "not-a-task").mkdir(parents=True)
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(self.run_cli("test-gates", "--static-only"), 2)
        self.assertIn("no tasks found under tasks/", stderr.getvalue())

    def test_pack_copies_only_passing_task(self):
        destination = self.root / "dataset"
        self.mock_lint.return_value = GateReport("lint", False, "issues")
        self.assertEqual(self.run_cli("pack", self.task, "--into", destination), 1)
        self.assertFalse(destination.exists())
        self.mock_lint.return_value = GateReport("lint", True, "clean")
        self.assertEqual(self.run_cli("pack", self.task, "--into", destination), 0)
        self.assertEqual((destination / "task" / "instruction.md").read_text(), "Complete the task.\n")

    def test_pack_checks_and_delivers_snapshot_when_source_changes(self):
        dataset = self.root / "dataset"
        (self.task / "tests/test.sh").chmod(0o755)
        report_path = self.root / "report.json"
        self.assertEqual(self.run_cli("check", self.task, "--static-only", "--out", report_path), 0)
        report = json.loads(report_path.read_text())
        def edit_source(package, *, agent, expected_reward):
            (self.task / "instruction.md").write_text("changed source\n")
            return GateReport(agent, True, "ok")
        self.mock_agent.side_effect = edit_source
        self.assertEqual(self.run_cli("pack", self.task, "--into", dataset), 0)
        self.assertEqual((dataset / "task" / "instruction.md").read_text(), "Complete the task.\n")
        self.assertEqual((dataset / "task" / "tests/test.sh").stat().st_mode & 0o777, 0o755)
        from honestenv.package import load
        manifest = json.loads((dataset / "dataset-manifest.json").read_text())
        self.assertEqual(manifest["tasks"]["task"]["content_sha256"], load(dataset / "task").content_hash)
        self.assertEqual(report["package"]["content_hash"], manifest["tasks"]["task"]["content_sha256"])
        self.assertEqual(self.run_cli("verify-pack", dataset), 0)

    def test_pack_rejects_snapshot_changed_during_check(self):
        dataset = self.root / "dataset"
        def edit_snapshot(package, *, agent, expected_reward):
            (package.root / "instruction.md").write_text("changed snapshot\n")
            return GateReport(agent, True, "ok")
        self.mock_agent.side_effect = edit_snapshot
        self.assertEqual(self.run_cli("pack", self.task, "--into", dataset), 1)
        self.assertFalse((dataset / "task").exists())
        self.assertFalse((dataset / "dataset-manifest.json").exists())

    def test_manifest_failure_removes_new_task_and_keeps_manifest(self):
        dataset = self.root / "dataset"
        self.assertEqual(self.run_cli("pack", self.task, "--into", dataset), 0)
        original = (dataset / "dataset-manifest.json").read_bytes()
        second = self.root / "second"
        shutil.copytree(self.task, second)
        with patch("honestenv.cli.os.replace", side_effect=OSError("write failed")):
            self.assertEqual(self.run_cli("pack", second, "--into", dataset), 1)
        self.assertFalse((dataset / "second").exists())
        self.assertEqual((dataset / "dataset-manifest.json").read_bytes(), original)
        self.assertEqual(self.run_cli("verify-pack", dataset), 0)

    def test_verify_pack_detects_changes_and_unlisted_tasks(self):
        dataset = self.root / "dataset"
        self.assertEqual(self.run_cli("verify-pack", dataset), 1)
        self.assertEqual(self.run_cli("pack", self.task, "--into", dataset), 0)
        manifest_path = dataset / "dataset-manifest.json"
        original = manifest_path.read_text(encoding="utf-8")
        manifest = json.loads(original)
        self.assertEqual(manifest["tasks"]["task"]["schema_version"], "1.4")
        self.assertEqual(manifest["tasks"]["task"]["honestenv_version"], honestenv.__version__)
        self.assertTrue(manifest["tasks"]["task"]["checked_at"].endswith("Z"))
        self.assertEqual(self.run_cli("verify-pack", dataset), 0)
        packed_file = dataset / "task" / "instruction.md"
        packed_file.write_text("changed\n", encoding="utf-8")
        self.assertEqual(self.run_cli("verify-pack", dataset), 1)
        packed_file.write_text("Complete the task.\n", encoding="utf-8")
        manifest["tasks"]["task"]["schema_version"] = "9.9"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        self.assertEqual(self.run_cli("verify-pack", dataset), 1)
        manifest_path.write_text("{", encoding="utf-8")
        self.assertEqual(self.run_cli("verify-pack", dataset), 1)
        manifest_path.write_text(original, encoding="utf-8")
        extra = dataset / "extra"
        extra.mkdir()
        (extra / "task.toml").write_text('', encoding="utf-8")
        self.assertEqual(self.run_cli("verify-pack", dataset), 1)

    def test_pack_merges_manifest_and_failed_copy_leaves_it_unchanged(self):
        dataset = self.root / "dataset"
        self.assertEqual(self.run_cli("pack", self.task, "--into", dataset), 0)
        manifest_path = dataset / "dataset-manifest.json"
        original = manifest_path.read_text(encoding="utf-8")
        self.assertEqual(self.run_cli("pack", self.task, "--into", dataset), 1)
        self.assertEqual(manifest_path.read_text(encoding="utf-8"), original)
        second = self.root / "second"
        shutil.copytree(self.task, second)
        self.assertEqual(self.run_cli("pack", second, "--into", dataset), 0)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(set(manifest["tasks"]), {"task", "second"})
        self.assertEqual(manifest["tasks"]["task"], json.loads(original)["tasks"]["task"])
        self.assertEqual(self.run_cli("verify-pack", dataset), 0)

    def test_pack_records_check_identity_and_evidence(self):
        dataset = self.root / "dataset"
        self.assertEqual(self.run_cli("pack", self.task, "--into", dataset), 0)
        entry = json.loads((dataset / "dataset-manifest.json").read_text())["tasks"]["task"]
        self.assertEqual(set(entry), {
            "content_sha256", "schema_version", "checked_at", "honestenv_version",
            "spec_sha256", "harbor_version", "quality_profile", "check_sha256", "evidence_sha256", "result",
        })
        self.assertEqual(entry["spec_sha256"], hashlib.sha256((dataset / "task/task.toml").read_bytes()).hexdigest())
        self.assertEqual(entry["quality_profile"], profile_identity())
        self.assertEqual(entry["check_sha256"], digest_json({
            "gates": ["schema", "lint", "factory", "reward-contract", "verifier-fn", "oracle", "nop"],
            "expected_rewards": {"oracle": 1.0, "nop": 0.0},
        }))
        self.assertEqual(entry["evidence_sha256"], digest_json({
            "content_sha256": entry["content_sha256"],
            "gates": [
                ["schema", True],
                ["lint", True],
                ["factory", True],
                ["reward-contract", True],
                ["verifier-fn", True],
                ["oracle", True],
                ["nop", True],
            ],
            "passed": True,
        }))
        self.assertEqual(entry["result"], "passed")
        self.assertEqual(entry["harbor_version"], version("harbor"))

    def test_pack_records_unknown_harbor_version(self):
        dataset = self.root / "dataset"
        with patch("honestenv.cli.version", side_effect=PackageNotFoundError("harbor")):
            self.assertEqual(self.run_cli("pack", self.task, "--into", dataset), 0)
        entry = json.loads((dataset / "dataset-manifest.json").read_text())["tasks"]["task"]
        self.assertEqual(entry["harbor_version"], "unknown")

    def test_pack_identity_is_independent_of_snapshot_path(self):
        entries = []
        with patch("honestenv.cli.check_lint", side_effect=lambda package: GateReport("lint", True, f"clean {package.root}")):
            for name in ("first", "second"):
                dataset = self.root / name
                self.assertEqual(self.run_cli("pack", self.task, "--into", dataset), 0)
                entry = json.loads((dataset / "dataset-manifest.json").read_text())["tasks"]["task"]
                del entry["checked_at"]
                entries.append(entry)
        self.assertEqual(*entries)

    def test_verify_pack_accepts_legacy_and_mixed_entries(self):
        dataset = self.root / "dataset"
        self.assertEqual(self.run_cli("pack", self.task, "--into", dataset), 0)
        manifest_path = dataset / "dataset-manifest.json"
        manifest = json.loads(manifest_path.read_text())
        legacy = {key: manifest["tasks"]["task"][key] for key in (
            "content_sha256", "schema_version", "checked_at", "honestenv_version",
        )}
        manifest["tasks"]["task"] = legacy
        manifest_path.write_text(json.dumps(manifest))
        self.assertEqual(self.run_cli("verify-pack", dataset), 0)
        second = self.root / "second"
        shutil.copytree(self.task, second)
        self.assertEqual(self.run_cli("pack", second, "--into", dataset), 0)
        manifest = json.loads(manifest_path.read_text())
        self.assertEqual(manifest["tasks"]["task"], legacy)
        self.assertEqual(len(manifest["tasks"]["second"]), 10)
        self.assertEqual(self.run_cli("verify-pack", dataset), 0)

    def assert_invalid_manifest_entry(self, dataset, entry, field):
        (dataset / "dataset-manifest.json").write_text(json.dumps({"tasks": {"task": entry}}))
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(self.run_cli("verify-pack", dataset), 1)
        self.assertIn(field, stderr.getvalue())
        self.assertIn("task", stderr.getvalue())

    def test_verify_pack_rejects_partial_or_extra_fields(self):
        dataset = self.root / "dataset"
        self.assertEqual(self.run_cli("pack", self.task, "--into", dataset), 0)
        entry = json.loads((dataset / "dataset-manifest.json").read_text())["tasks"]["task"]
        incomplete = entry.copy()
        for field in ("spec_sha256", "check_sha256", "evidence_sha256", "quality_profile", "result"):
            with self.subTest(field=field):
                del incomplete[field]
                self.assert_invalid_manifest_entry(dataset, incomplete, field)
        self.assert_invalid_manifest_entry(dataset, {**entry, "extra": "value"}, "extra")

    def test_verify_pack_rejects_spec_hash_mismatch(self):
        dataset = self.root / "dataset"
        self.assertEqual(self.run_cli("pack", self.task, "--into", dataset), 0)
        entry = json.loads((dataset / "dataset-manifest.json").read_text())["tasks"]["task"]
        self.assert_invalid_manifest_entry(dataset, {**entry, "spec_sha256": "0" * 64}, "spec_sha256")

    def test_verify_pack_rejects_malformed_check_provenance(self):
        dataset = self.root / "dataset"
        self.assertEqual(self.run_cli("pack", self.task, "--into", dataset), 0)
        entry = json.loads((dataset / "dataset-manifest.json").read_text())["tasks"]["task"]
        profile = entry["quality_profile"]
        invalid = {
            "result": ["failed", True, None],
            "harbor_version": ["", 1],
            "quality_profile": [None, [], {}, {**profile, "name": ""}, {**profile, "version": 0},
                                {**profile, "version": True}, {**profile, "version": 1.0},
                                {**profile, "digest": "A" * 64}, {**profile, "extra": "value"}],
        }
        for field in ("content_sha256", "spec_sha256", "check_sha256", "evidence_sha256"):
            invalid[field] = ["a" * 63, "A" * 64, "g" * 64, 1]
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    self.assert_invalid_manifest_entry(dataset, {**entry, field: value}, field)


if __name__ == "__main__":
    unittest.main()
