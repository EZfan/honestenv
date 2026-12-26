import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACTION = ROOT / "action.yml"
RUNNER = ROOT / "scripts" / "honestenv_composite_action.py"

REQUIRED_INPUTS = (
    "command",
    "target",
    "args",
    "python-version",
    "honestenv-version",
    "sarif-file",
    "github-annotations",
)
REQUIRED_OUTPUTS = ("exit-code", "sarif-file", "summary")


def load_action():
    text = ACTION.read_text(encoding="utf-8")
    try:
        import yaml
    except ImportError:
        return text, None
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise AssertionError("action.yml must parse as a mapping")
    return text, data


def load_runner():
    spec = importlib.util.spec_from_file_location("honestenv_composite_action", RUNNER)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class CompositeGitHubActionTests(unittest.TestCase):
    def test_action_yml_inputs_and_outputs(self):
        self.assertTrue(ACTION.is_file())
        text, data = load_action()
        self.assertIn("using: composite", text)
        if data is not None:
            self.assertEqual(data["runs"]["using"], "composite")
            for name in REQUIRED_INPUTS:
                self.assertIn(name, data["inputs"])
            self.assertEqual(data["inputs"]["command"]["default"], "check")
            self.assertEqual(data["inputs"]["target"]["default"], ".")
            self.assertEqual(data["inputs"]["github-annotations"]["default"], "true")
            for name in REQUIRED_OUTPUTS:
                self.assertIn(name, data["outputs"])
        else:
            for name in REQUIRED_INPUTS + REQUIRED_OUTPUTS:
                self.assertRegex(text, rf"(?m)^  {re.escape(name)}:")

    def test_command_assembly(self):
        module = load_runner()
        import os
        from unittest import mock

        with mock.patch.dict(
            os.environ,
            {
                "COMMAND": "check",
                "TARGET": "tasks/demo",
                "ARGS": "--static-only",
                "GITHUB_ANNOTATIONS": "true",
            },
            clear=False,
        ):
            check_cmd = module.build_command(sarif_path=None, summary_path=Path("/tmp/summary.md"))
        self.assertEqual(check_cmd[:3], ["honestenv", "check", "tasks/demo"])
        self.assertIn("--static-only", check_cmd)

        with mock.patch.dict(
            os.environ,
            {
                "COMMAND": "audit-traces",
                "TARGET": "rollouts.jsonl",
                "ARGS": "--format jsonl",
                "GITHUB_ANNOTATIONS": "true",
            },
            clear=False,
        ):
            audit_cmd = module.build_command(
                sarif_path=Path("/tmp/results.sarif"),
                summary_path=Path("/tmp/summary.md"),
            )
        self.assertIn("audit-traces", audit_cmd)
        self.assertIn("--sarif", audit_cmd)
        self.assertIn("--github-annotations", audit_cmd)

        with mock.patch.dict(
            os.environ,
            {"COMMAND": "rl-gate", "TARGET": "trials", "ARGS": "--adapter jsonl"},
            clear=False,
        ):
            rl_cmd = module.build_command(sarif_path=Path("/tmp/out.sarif"), summary_path=Path("/tmp/summary.md"))
        self.assertEqual(rl_cmd[1], "rl-gate")
        self.assertIn("--format", rl_cmd)
        self.assertIn("sarif", rl_cmd)

    def test_runner_mentions_action_path_install(self):
        text = RUNNER.read_text(encoding="utf-8")
        self.assertIn("honestenv-version", text.lower())
        self.assertIn("local", text)
        self.assertIn("GITHUB_OUTPUT", text)