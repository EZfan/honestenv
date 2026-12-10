import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from honestenv import __version__, cli
from honestenv.calibrate import summarize


class CalibrateTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.config = {
            "model": "model", "base_url": "https://example.com", "trials": 5,
            "max_turns": 30, "max_tokens": 512, "temperature": 0, "seed": 0,
            "prompt_version": "react-v1", "pack_version": None, "task_digest": "abc",
        }

    def directory(self, label, rewards=(), **updates):
        directory = self.root / label
        directory.mkdir()
        for index, reward in enumerate(rewards, 1):
            self.record(directory, index, reward=reward, **updates)
        return directory

    def record(self, directory, index, **updates):
        record = {
            "config": self.config, "status": "complete", "finish": "done",
            "reward": 1.0, "turns": [{}], "totokens": {"prompt": 1000, "completion": 500},
            "wall_s": 2.5, "verify_rc": 0,
        }
        record.update(updates)
        path = directory / f"trial-{index}.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        return path

    def cli(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch("sys.argv", ["honestenv", "calibrate", *map(str, args)]):
            with redirect_stdout(stdout), redirect_stderr(stderr), self.assertRaises(SystemExit) as exit:
                cli.main()
        return exit.exception.code, stdout.getvalue(), stderr.getvalue()

    def test_screening_outcomes_and_evidence(self):
        self.config.update(max_tokens=2048, screening=True, stop_after_identical=3)
        directory = self.directory("screening")
        def turn(command, reason="stop"):
            return {"command": command, "finish_reason": reason}
        cases = [
            (1, [turn("x", "length")], "solved"),
            (0, [turn("", "length")], "length-truncation"),
            (0, [turn("x"), turn("x "), turn("x\n"), turn("y")], "repeated-command"),
            (0, [turn("  <tool_call>abc")], "tool-markup"),
            (0, [turn("<function=foo>")], "tool-markup"),
            (0, [turn("x"), turn("y"), turn("x")], "other-unsolved"),
            (0, [{}], "missing-evidence"),
            (None, [turn("x")], "unavailable"),
        ]
        for index, (reward, turns, _) in enumerate(cases, 1):
            self.record(directory, index, reward=reward, turns=turns)
        self.record(directory, 9, reward=0, turns=[turn("")] * 3, finish="repeated")
        task = summarize([directory], ks=[1])["tasks"][0]
        self.assertEqual(task["config"]["screening"], True)
        self.assertEqual(task["config"]["stop_after_identical"], 3)
        views = [trial["screening"] for trial in task["trials"]]
        self.assertEqual([view["outcome"] for view in views],
                         [case[2] for case in cases] + ["repeated-command"])
        self.assertTrue(views[0]["length_truncation"])
        self.assertEqual(views[6]["missing_evidence"], ["finish_reason", "command"])
        self.assertIsNone(views[6]["length_truncation"])
        self.assertIsNone(views[6]["tool_markup"])
        self.assertEqual(task["screening_outcomes"]["tool-markup"], 2)
        self.assertEqual((task["valid"], task["solved"]), (8, 1))

    def test_estimators_and_equal_task_weighting(self):
        dirs = [
            self.directory("two-of-five", [1, 1, 0, 0, 0]),
            self.directory("four-of-five", [1, 1, 1, 1, 0]),
            self.directory("two-of-three", [1, 1, 0]),
        ]
        report = summarize(dirs, ks=[1, 2, 5])
        self.assertEqual(report["tool_version"], __version__)
        a, b, c = report["tasks"]
        self.assertEqual(a["pass_at_k"], {"1": 2/5, "2": 7/10, "5": 1})
        self.assertEqual(a["pass_pow_k"], {"1": 2/5, "2": 1/10, "5": 0})
        self.assertEqual(b["pass_at_k"]["5"], 1)
        self.assertEqual(b["pass_pow_k"]["1"], 4/5)
        self.assertEqual(b["pass_pow_k"]["5"], 0)
        self.assertEqual(c["pass_at_k"]["1"], 2/3)
        self.assertEqual(c["pass_pow_k"]["1"], 2/3)
        self.assertIsNone(c["pass_at_k"]["5"])
        self.assertIsNone(c["pass_pow_k"]["5"])
        self.assertAlmostEqual(report["summary"]["mean_solve_rate"], (2/5 + 4/5 + 2/3)/3)

    def test_error_classes_and_precedence(self):
        directory = self.directory("errors", [None, 0.5])
        examples = [
            ("docker timed out", "timeout"), ("TimeoutExpired", "timeout"),
            ("No such container: HTTP 500", "docker"), ("image cleanup", "docker"),
            ("Connection refused during cleanup", "model-service"),
            ("status code 500", "model-service"), ("cleanup failed", "cleanup"),
            ("unknown exception", "other"),
        ]
        for index, (message, _) in enumerate(examples, 3):
            self.record(directory, index, status="error", reward=1.0, error=message)
        task = summarize([directory])["tasks"][0]
        self.assertEqual(task["valid"], 1)
        self.assertEqual(task["solved"], 0)
        self.assertEqual(task["error_classes"], {
            "timeout": 2, "docker": 2, "model-service": 2, "cleanup": 1, "other": 1,
            "missing-reward": 1,
        })
        by_file = {t["file"]: t for t in task["trials"]}
        self.assertEqual(by_file["trial-1.json"]["class"], "missing-reward")
        self.assertEqual(by_file["trial-2.json"]["class"], "unsolved")
        for index, (_, expected) in enumerate(examples, 3):
            self.assertEqual(by_file[f"trial-{index}.json"]["class"], "invalid")
            self.assertEqual(by_file[f"trial-{index}.json"]["error_class"], expected)

    def test_review_leads_and_no_lead(self):
        cases = [
            ("all-solved", [1, 1, 1], {}),
            ("none-solved", [0, 0, 0], {}),
            ("invalid-trials", [0], {"status": "error", "error": "docker"}),
            ("repeated-commands", [0], {"finish": "repeated"}),
            ("turn-limit", [1], {"finish": "max-turns"}),
            ("verifier-nonzero", [None], {"verify_rc": 1}),
            ("few-trials", [1], {}),
        ]
        for label, rewards, updates in cases:
            with self.subTest(lead=label):
                directory = self.directory(label, rewards, **updates)
                task = summarize([directory], ks=[1, 2])["tasks"][0]
                self.assertIn(label, [lead.split(":")[0] for lead in task["review_leads"]])
        clean = self.directory("no-lead", [1, 0], config={**self.config, "trials": 2})
        self.assertEqual(summarize([clean], ks=[1, 2])["tasks"][0]["review_leads"], [])

    def test_completion_rate_and_coverage(self):
        full = self.directory("full", [1, 0, 1, 0, 1])
        partial = self.directory("partial", [1, 0])
        unknown = self.directory("unknown", [1], config={key: value for key, value in self.config.items()
                                                       if key != "trials"})
        self.record(partial, 3, status="error", error="HTTP 503")
        a, b, c = summarize([full, partial, unknown], ks=[1])["tasks"]
        self.assertEqual(a["completion_rate"], 1)
        self.assertFalse(any(lead.startswith("coverage-insufficient:") for lead in a["review_leads"]))
        self.assertEqual(b["completion_rate"], 2/5)
        self.assertEqual(b["solve_rate"], 1/2)
        self.assertIn("coverage-insufficient: Fewer valid trials than planned (2/5).", b["review_leads"])
        self.assertIsNone(c["completion_rate"])
        self.assertIn("coverage-insufficient: Planned count unknown (valid trials: 1).", c["review_leads"])
        for task in (a, b, c):
            self.assertEqual(task["valid"] + sum(task["error_classes"].values()), len(task["trials"]))

    def test_retry_counts(self):
        directory = self.directory("retries", [1])
        self.record(directory, 2, retries=2, reward=0)
        self.record(directory, 3, retries=3, status="error", error="HTTP 503")
        task = summarize([directory])["tasks"][0]
        self.assertEqual([t["retries"] for t in task["trials"]], [0, 2, 3])
        self.assertEqual(task["retries"], 5)
        self.assertEqual(task["valid"], 2)
        self.assertEqual(task["solve_rate"], 1/2)

    def test_invalid_retries(self):
        directory = self.directory("invalid-retries")
        for retries in (-1, "1", True, 1.0, None):
            with self.subTest(retries=retries):
                path = self.record(directory, 1, retries=retries)
                with self.assertRaisesRegex(ValueError, "retries must be a non-negative integer") as error:
                    summarize([directory])
                self.assertEqual(str(error.exception), f"{path}: retries must be a non-negative integer")

    def test_invalid_planned_count(self):
        directory = self.directory("invalid-planned-count")
        for planned in (0, -1, 3.0, "3", True, None):
            with self.subTest(planned=planned):
                path = self.record(directory, 1, config={**self.config, "trials": planned})
                with self.assertRaisesRegex(ValueError, "config.trials must be a positive integer") as error:
                    summarize([directory])
                self.assertEqual(str(error.exception), f"{path}: config.trials must be a positive integer")
        self.record(directory, 1, config={**self.config, "trials": 1})
        self.assertEqual(summarize([directory])["tasks"][0]["planned"], 1)
        self.config.pop("trials")
        self.record(directory, 1)
        self.assertIsNone(summarize([directory])["tasks"][0]["planned"])

    def test_summary_coverage_and_retries(self):
        a = self.directory("zeta", [1, 0], retries=1)
        b = self.directory("alpha", [1], config={**self.config, "trials": 3}, retries=2)
        report = summarize([a, b])["summary"]
        self.assertEqual({key: report[key] for key in ("planned_trials", "valid_trials",
                                                       "completion_rate", "retries", "tasks_with_retries")},
                         {"planned_trials": 8, "valid_trials": 3, "completion_rate": 3/8,
                          "retries": 4, "tasks_with_retries": ["alpha", "zeta"]})
        self.record(a, 2, reward=0)
        self.config.pop("trials")
        c = self.directory("unplanned", [1, 1, 1])
        self.record(c, 1, retries=1)
        report = summarize([a, b, c])["summary"]
        self.assertEqual({key: report[key] for key in ("planned_trials", "valid_trials",
                                                       "completion_rate", "retries", "tasks_with_retries")},
                         {"planned_trials": 8, "valid_trials": 3, "completion_rate": 3/8,
                          "retries": 4, "tasks_with_retries": ["alpha", "unplanned", "zeta"]})
        self.assertEqual(report["tasks_with_valid_trials"], 3)
        self.assertEqual(report["mean_solve_rate"], (0.5 + 1 + 1)/3)
        self.assertEqual(report["all_solved"], ["alpha", "unplanned"])
        full = self.directory("planned", [1, 1, 1], config={**self.config, "trials": 3})
        report = summarize([full, c])["summary"]
        self.assertEqual((report["planned_trials"], report["valid_trials"], report["completion_rate"]),
                         (3, 3, 1.0))
        a = self.directory("unknown-a", [1])
        b = self.directory("unknown-b", [0, 1])
        report = summarize([a, b])["summary"]
        self.assertEqual({key: report[key] for key in ("planned_trials", "valid_trials",
                                                       "completion_rate", "retries", "tasks_with_retries")},
                         {"planned_trials": 0, "valid_trials": 0, "completion_rate": None,
                          "retries": 0, "tasks_with_retries": []})

    def test_cost_tokens_wall_finish(self):
        directory = self.directory("cost", [1, 0])
        self.record(directory, 2, reward=0, finish="repeated", wall_s=5)
        self.record(directory, 3, status="error", wall_s=100, error="timeout")
        task = summarize([directory], price_in=2, price_out=4)["tasks"][0]
        self.assertEqual(task["tokens"], {"prompt": 3000, "completion": 1500})
        self.assertEqual(task["cost_usd"], 0.012)
        self.assertEqual(task["wall_s"], {"total": 7.5, "max": 5})
        self.assertEqual(task["finish"], {"done": 1, "max-turns": 0, "repeated": 1, "none": 0})
        self.assertEqual(task["trials"][0]["turns"], 1)
        self.assertIsNone(summarize([directory])["tasks"][0]["cost_usd"])
        self.assertIsNone(summarize([directory], price_in=2)["tasks"][0]["cost_usd"])

    def test_no_valid_trials(self):
        directory = self.directory("missing", [None])
        report = summarize([directory])
        task = report["tasks"][0]
        self.assertIsNone(task["solve_rate"])
        self.assertEqual(task["pass_at_k"], {"1": None, "5": None})
        self.assertEqual(task["pass_pow_k"], {"1": None, "5": None})
        self.assertEqual(task["wall_s"], {"total": 0, "max": 0})
        self.assertEqual(report["summary"], {
            "tasks": 1, "tasks_with_valid_trials": 0, "mean_solve_rate": None,
            "planned_trials": 5, "valid_trials": 0, "completion_rate": 0,
            "retries": 0, "tasks_with_retries": [],
            "all_solved": [], "none_solved": [], "tasks_with_invalid_trials": ["missing"],
        })

    def test_config_reuse_and_ignored_files(self):
        directory = self.directory("resumed", [1])
        self.record(directory, 1, config={**self.config, "trials": 1, "task": "old"})
        self.record(directory, 2, config={**self.config, "trials": 2, "task": "new"})
        report = summarize([directory])
        task = report["tasks"][0]
        self.assertEqual(task["planned"], 2)
        self.assertNotIn("base_url", task["config"])
        for name in ("summary.json", "summary.md", "notes.json"):
            (directory / name).write_text("not JSON", encoding="utf-8")
        self.assertEqual(summarize([directory]), report)

    def test_mixed_config(self):
        directory = self.directory("mixed", [1])
        self.record(directory, 2, config={**self.config, "max_turns": 20})
        code, _, error = self.cli(directory, "--out", self.root / "report.json")
        self.assertEqual(code, 2)
        self.assertIn("max_turns: 30 != 20", error)

    def test_invalid_inputs(self):
        empty = self.directory("empty")
        malformed = self.directory("malformed")
        path = malformed / "trial-1.json"
        for contents in ("{", "[]", '{"config": {}}', '{"status": "complete"}'):
            path.write_text(contents, encoding="utf-8")
            with self.subTest(contents=contents):
                self.assertEqual(self.cli(malformed, "--out", self.root / "report.json")[0], 2)
        for directory in (empty, self.root / "absent"):
            self.assertEqual(self.cli(directory, "--out", self.root / "report.json")[0], 2)
        code, _, error = self.cli(path, "--out", self.root / "report.json")
        self.assertEqual(code, 2)
        self.assertIn("not a directory", error)
        valid = self.directory("valid", [1])
        for ks, message in (("0", "ks must be integers of at least 1"),
                            ("-1", "ks must be integers of at least 1"),
                            ("1,1", "ks must not repeat")):
            with self.subTest(ks=ks):
                code, _, error = self.cli(valid, "--out", self.root / "report.json", "--ks", ks)
                self.assertEqual(code, 2)
                self.assertIn(f"honestenv: {message}", error)
        for options in (("--ks", "1,abc"), ("--ks", ""), ("--price-in", "-1"), ("--price-out", "nan")):
            with self.subTest(options=options):
                self.assertEqual(self.cli(valid, "--out", self.root / "report.json", *options)[0], 2)

    def test_cli_report_and_stdout(self):
        a = self.directory("first", [1, 1])
        b = self.directory("second", [0, 0])
        self.config["trials"] = 16
        c = self.directory("precision", [1] * 13 + [0] * 3)
        out = self.root / "nested" / "report.json"
        code, table, error = self.cli(b, a, c, "--ks", "1,2", "--out", out)
        self.assertEqual((code, error), (0, ""))
        self.assertIn("| Solve rate | Completion rate |", table.splitlines()[0])
        self.assertIn("| Retries | Errors |", table.splitlines()[0])
        self.assertIn("Screening outcomes", table)
        self.assertIn("solved: 2", table)
        self.assertIn("| second |", table)
        self.assertIn("| first |", table)
        self.assertIn("| precision | 16 | 16 | 13 | 0.8125 |", table)
        self.assertLess(table.index("| second |"), table.index("| first |"))
        report = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(report, summarize([b, a, c], ks=[1, 2]))
        self.assertEqual(report["summary"]["all_solved"], ["first"])
        self.assertEqual(report["summary"]["none_solved"], ["second"])
        previous = out.read_bytes()
        self.assertEqual(self.cli(b, a, c, "--ks", "1,2", "--out", out)[0], 0)
        self.assertEqual(out.read_bytes(), previous)


if __name__ == "__main__":
    unittest.main()
