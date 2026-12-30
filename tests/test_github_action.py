import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACTION = ROOT / "action.yml"
REQUIRED_INPUTS = (
    "task-path",
    "profile",
    "tier",
    "runtime-network",
    "timeout",
    "oracle",
    "no-oracle",
    "evidence-dir",
    "advisory",
    "changed-only",
    "comment-pr",
    "github-annotations",
    "python-version",
    "extra-args",
)
REQUIRED_OUTPUTS = ("verdict", "summary-path", "evidence-dir")
INPUT_INTERPOLATION = re.compile(r"\$\{\{\s*inputs\.[^}]+\}\}")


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


def run_scripts(text, data):
    if data is not None:
        scripts = []
        for step in data.get("runs", {}).get("steps", []):
            if isinstance(step, dict) and "run" in step:
                scripts.append(str(step["run"]))
        return scripts
    scripts = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        stripped = lines[index].lstrip()
        if stripped.startswith("run:"):
            value = stripped[4:].strip()
            if value in ("|", ">"):
                block = []
                index += 1
                while index < len(lines) and (not lines[index].strip() or lines[index].startswith(" " * 8) or lines[index].startswith("\t")):
                    block.append(lines[index])
                    index += 1
                scripts.append("\n".join(block))
                continue
            scripts.append(value)
        index += 1
    return scripts


class GitHubActionTests(unittest.TestCase):
    def test_action_yml_is_valid_and_complete(self):
        self.assertTrue(ACTION.is_file())
        text, data = load_action()
        self.assertIn("runs:", text)
        if data is not None:
            self.assertEqual(data["runs"]["using"], "composite")
            for name in REQUIRED_INPUTS:
                self.assertIn(name, data["inputs"])
            self.assertEqual(data["inputs"]["profile"]["default"], "audit")
            self.assertEqual(data["inputs"]["tier"]["default"], "static")
            self.assertEqual(data["inputs"]["runtime-network"]["default"], "auto")
            for name in REQUIRED_OUTPUTS:
                self.assertIn(name, data["outputs"])
        else:
            for name in REQUIRED_INPUTS + REQUIRED_OUTPUTS:
                self.assertRegex(text, rf"(?m)^  {re.escape(name)}:")
            self.assertIn("default: audit", text)
            self.assertIn("default: static", text)
            self.assertIn("default: auto", text)
            self.assertIn("using: composite", text)

    def test_run_scripts_do_not_interpolate_inputs(self):
        text, data = load_action()
        scripts = run_scripts(text, data)
        self.assertTrue(scripts)
        for script in scripts:
            self.assertIsNone(INPUT_INTERPOLATION.search(script), script)
            self.assertNotIn("${{ inputs.", script)

    def test_action_installs_from_action_path_and_preserves_exit_code(self):
        text, _ = load_action()
        runner = (ROOT / "scripts" / "honestenv_audit_action.py").read_text(encoding="utf-8")
        self.assertIn("github.action_path", text)
        self.assertIn("GH_TOKEN: ${{ github.token }}", text)
        self.assertIn("pip", runner)
        self.assertIn("install", runner)
        self.assertIn("GITHUB_STEP_SUMMARY", runner)
        self.assertIn("--summary-md", runner)
        self.assertIn("return code", runner)
        self.assertIn("honestenv", runner)
        self.assertIn("--adversarial", runner)
        self.assertTrue((ROOT / "scripts" / "honestenv_audit_action.py").is_file())
        text, data = load_action()
        if data is not None:
            for name in ("adversarial", "adversarial-mode", "adversarial-model",
                         "adversarial-base-url", "adversarial-api-key-env"):
                self.assertIn(name, data["inputs"])
            self.assertEqual(data["inputs"]["adversarial"]["default"], "")
