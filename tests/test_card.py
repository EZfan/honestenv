import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from honestenv import __version__
from honestenv.card import build_card, render_markdown
from honestenv.freeze import freeze, retract
from honestenv.profile import profile_identity


class CardTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.pack = self.root / "pack"
        for name in ("one", "two"):
            task = self.pack / name
            task.mkdir(parents=True)
            (task / "task.toml").write_text("task")
            (task / "instruction.md").write_text("original")
        self.exposure = dict(at="2026-01-01T00:00:00Z", split="train", actor="reviewer", note="review")
        self.lineage = dict(generator="fixture", generator_version="1", seed=4, count_requested=2,
                            created_at="2026-01-01T00:00:00Z", excluded=[], exposure_log=[self.exposure],
                            tasks=[dict(id=name, family_id=name, split=split, structure=name,
                                        template="1", parameters_sha256="a" * 64)
                                   for name, split in (("one", "train"), ("two", "eval"))])
        self.write("pack/lineage.json", self.lineage)
        self.assertEqual(freeze(self.pack, "1", "2026-01-01"), "frozen")
        self.assertEqual(freeze(self.pack, "2", "2026-01-02", revise=True, reason="revision"), "revised")
        retract(self.pack, "two", "correction", "2026-01-03")
        self.frozen = json.loads((self.pack / "FREEZE.json").read_text())
        (self.pack / "LICENSE.md").write_bytes(b"Example license\n")
        identity = dict(tasks={str(self.pack / "one"): "a" * 64, str(self.root / "other"): "b" * 64},
                        tier="fast", version="0.3.0", plan_version="2", profile=profile_identity())
        self.static = dict(identity=identity, cache_key="a", complete=True,
                           results={"one:schema": dict(status="checked", passed=True, details="ok")})
        self.static_path = self.write("static.json", self.static)
        self.docker = dict(identity=dict(identity, tier="full", seed=0, network="none"),
                           cache_key="b", complete=True,
                           results={"one:case": dict(status="checked", passed=True)})
        self.docker["summary"] = dict(cases={"planned": 1, "status": {"checked": 1}, "rows": {}},
                                      kill_rate={"killed": 1, "judged": 1, "rate": 1.0, "reason": None},
                                      false_rejection_rate={"rejected": 0, "judged": 1, "rate": 0.0, "reason": None})
        self.docker_path = self.write("docker.json", self.docker)
        self.rows = [dict(task="one", planned=3, valid=3, solved=2, solve_rate=2 / 3),
                     dict(task="two", planned=2, valid=1, solved=1, solve_rate=1.0)]
        self.trials_path = self.write("trials.json", dict(tool_version="0.3.0", tasks=self.rows))
        self.notes = dict(known_limitations=["limited scope"], approved_exceptions=[],
                          review_record=["reviewed"], re_review_triggers=["revision"])
        self.notes_path = self.write("notes.json", self.notes)

    def write(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value))
        return path

    def test_full_inputs(self):
        card = build_card(self.pack, purpose="reference", audits=[self.static_path, self.docker_path],
                          trials=self.trials_path, notes=self.notes_path)
        self.assertEqual(list(card), ["schema", "tool_version", "pack", "purpose", "source",
                         "version", "frozen_on", "frozen_with", "revisions", "retracted",
                         "exposure", "license", "splits", "quality_profile", "audits", "trials", "notes", "missing"])
        self.assertEqual(card["schema"], 1)
        self.assertEqual(card["tool_version"], __version__)
        self.assertEqual(card["pack"], self.pack.name)
        self.assertEqual(card["purpose"], "reference")
        for field, source in (("source", "generator"), ("version", "version"), ("frozen_on", "frozen_on"),
                              ("frozen_with", "honestenv_version"), ("quality_profile", "quality_profile")):
            self.assertEqual(card[field], self.frozen[source])
        self.assertEqual(card["revisions"], 1)
        self.assertEqual(card["retracted"], ["two"])
        self.assertEqual(card["exposure"], dict(count=1, entries=[self.exposure]))
        self.assertEqual(card["license"], dict(file="LICENSE.md", sha256=hashlib.sha256(b"Example license\n").hexdigest()))
        self.assertEqual(card["splits"], dict(tasks=2, train=1, eval=1,
                         families={"one": dict(train=1, eval=0), "two": dict(train=0, eval=1)}))
        self.assertEqual(list(card["audits"]), ["fast", "full"])
        for tier, state in (("fast", self.static), ("full", self.docker)):
            entry = card["audits"][tier]
            self.assertEqual(entry, dict(tier=tier, tool_version=state["identity"]["version"],
                             plan_version=state["identity"]["plan_version"], profile=state["identity"]["profile"],
                             pack_tasks_covered=["one"], pack_tasks=2,
                             counts=dict(planned=1, completed=1, passed=1, defects=0, errors=0,
                                         skipped=0, generation_failed=0, unsupported=None),
                             complete=True, cases=state.get("summary", {}).get("cases"),
                             kill_rate=state.get("summary", {}).get("kill_rate"),
                             false_rejection_rate=state.get("summary", {}).get("false_rejection_rate")))
        self.assertEqual(card["trials"], dict(tasks=2, planned=5, valid=4, solved=3, rows=self.rows))
        self.assertEqual(card["notes"], self.notes)
        self.assertEqual(card["missing"], ["audits.fast.cases", "audits.fast.counts.unsupported",
                         "audits.fast.false_rejection_rate", "audits.fast.kill_rate",
                         "audits.full.counts.unsupported"])
        self.assertFalse(any(path.endswith(".reason") for path in card["missing"]))
        self.docker["summary"]["kill_rate"] = dict(judged=0, killed=0, rate=None, reason="no judged cases")
        path = self.write("docker.json", self.docker)
        missing = build_card(self.pack, purpose="reference", audits=[path],
                             trials=self.trials_path, notes=self.notes_path)["missing"]
        self.assertEqual(missing, ["audits.full.counts.unsupported", "audits.full.kill_rate.rate"])

    def test_missing_inputs(self):
        (self.pack / "lineage.json").unlink()
        (self.pack / "LICENSE.md").unlink()
        (self.pack / "FREEZE.json").unlink()
        freeze(self.pack, "1", "2026-01-01")
        card = build_card(self.pack, purpose="training")
        for field in ("source", "exposure", "license", "splits", "trials", "notes"):
            self.assertIsNone(card[field])
        self.assertEqual(card["audits"], {})
        self.assertEqual(card["missing"], ["exposure", "license", "notes", "source", "splits", "trials"])

    def test_duplicate_tiers(self):
        card = build_card(self.pack, purpose="reference", audits=[self.static_path] * 3)
        self.assertEqual(list(card["audits"]), ["fast", "fast-2", "fast-3"])
        self.assertEqual(card["audits"]["fast"], card["audits"]["fast-2"])

    def test_counts(self):
        self.docker["results"] = {name: dict(status=status, passed=passed) for name, status, passed in
                                  (("pass", "checked", True), ("defect", "checked", False),
                                   ("unknown", "checked", None), ("err", "error", None),
                                   ("timeout", "timeout", None), ("skip", "budget-skipped", None),
                                   ("generation", "generation-failed", None))}
        path = self.write("docker.json", self.docker)
        counts = build_card(self.pack, purpose="reference", audits=[path])["audits"]["full"]["counts"]
        self.assertEqual(counts, dict(planned=7, completed=3, passed=1, defects=1, errors=2, skipped=1,
                                      generation_failed=1, unsupported=None))
        self.assertEqual(sum(counts[k] for k in ("completed", "errors", "skipped", "generation_failed")), counts["planned"])

    def test_outside_trials(self):
        path = self.write("trials.json", dict(tasks=self.rows + [
            dict(task="outside", planned=10, valid=10, solved=10, solve_rate=1.0)]))
        self.assertEqual(build_card(self.pack, purpose="reference", trials=path)["trials"],
                         dict(tasks=2, planned=5, valid=4, solved=3, rows=self.rows))

    def test_unfrozen(self):
        (self.pack / "FREEZE.json").unlink()
        with self.assertRaisesRegex(ValueError, "not frozen$"):
            build_card(self.pack, purpose="reference")

    def test_invalid_notes(self):
        for value in (["valid", 1], "invalid", [" "], None):
            with self.subTest(value=value):
                path = self.write("notes.json", dict(review_record=value))
                with self.assertRaisesRegex(ValueError, "review_record"):
                    build_card(self.pack, purpose="reference", notes=path)
        with self.subTest(unknown_key=True):
            path = self.write("notes.json", {"known_limitation": ["typo"], "z": []})
            with self.assertRaisesRegex(ValueError, "notes.json: unknown notes key 'known_limitation'"):
                build_card(self.pack, purpose="reference", notes=path)
        with self.subTest(invalid_json=True):
            path = self.root / "notes.json"
            path.write_text("[")
            with self.assertRaisesRegex(ValueError, "notes.json:"):
                build_card(self.pack, purpose="reference", notes=path)

    def test_markdown(self):
        card = build_card(self.pack, purpose="reference", audits=[self.static_path], trials=self.trials_path)
        markdown = render_markdown(card)
        self.assertIn("# pack 2 (reference)", markdown)
        self.assertIn("| fast | 1/2 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | null | null |", markdown)
        self.assertIn("Trials: 2 tasks, 4/5 valid/planned, 3 solved.", markdown)
        self.assertIn("Exposure: 1 entries.", markdown)
        self.assertIn("Missing fields: " + ", ".join(card["missing"]) + ".", markdown)

    def test_invalid_audit(self):
        for state in ({}, {"identity": {}, "results": []}, {"identity": [], "results": {}},
                      dict(self.static, results={"x": {"status": "unknown"}}),
                      dict(self.static, results={"x": []}),
                      dict(self.static, summary=None), dict(self.static, summary=[]),
                      dict(self.static, identity={k: v for k, v in self.static["identity"].items() if k != "tasks"}),
                      dict(self.static, identity=dict(self.static["identity"], tasks="a.pdf")),
                      dict(self.static, identity=dict(self.static["identity"], tasks=["a.pdf"])),
                      dict(self.static, identity=dict(self.static["identity"], tasks={"a.pdf": None})),
                      dict(self.static, identity={k: v for k, v in self.static["identity"].items() if k != "tier"}),
                      dict(self.static, identity=dict(self.static["identity"], tier=None)),
                      dict(self.static, identity=dict(self.static["identity"], tier=" ")),
                      dict(self.static, identity=dict(self.static["identity"], tier=3))):
            with self.subTest(state=state):
                path = self.write("invalid.json", state)
                with self.assertRaisesRegex(ValueError, "invalid.json"):
                    build_card(self.pack, purpose="reference", audits=[path])

    def test_invalid_trials_rows(self):
        row = self.rows[0]
        for report in ({}, [], {"tasks": {}}, {"tasks": [3]},
                       {"tasks": [{k: v for k, v in row.items() if k != "valid"}]},
                       {"tasks": [{k: v for k, v in row.items() if k != "planned"}]},
                       {"tasks": [dict(row, valid="3")]}, {"tasks": [dict(row, planned="3")]},
                       {"tasks": [dict(row, task=3)]}, {"tasks": [dict(row, solved="3")]},
                       {"tasks": [dict(row, valid=True)]}, {"tasks": [dict(row, planned=True)]},
                       {"tasks": [dict(row, solved=True)]}):
            with self.subTest(report=report):
                path = self.write("invalid.json", report)
                with self.assertRaisesRegex(ValueError, "invalid.json:"):
                    build_card(self.pack, purpose="reference", trials=path)

    def test_partial_records(self):
        self.rows[0].update(planned=None, solve_rate=None, valid=0, solved=0)
        path = self.write("trials.json", {"tasks": self.rows})
        notes = self.write("notes.json", {"review_record": []})
        card = build_card(self.pack, purpose="reference", trials=path, notes=notes)
        self.assertEqual(card["trials"]["planned"], 2)
        self.assertEqual(card["missing"], ["notes.approved_exceptions", "notes.known_limitations",
                         "notes.re_review_triggers", "trials.rows.0.planned", "trials.rows.0.solve_rate"])
        self.assertIn("Trials: 2 tasks, 1 valid, 2 planned (plan not recorded for every task), 1 solved.",
                      render_markdown(card).splitlines())
