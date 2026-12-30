import importlib.util
import io
import json
import os
import re
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
ACTION = ROOT / "ci" / "action.yml"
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
        raise AssertionError("ci/action.yml must parse as a mapping")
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
        self.assertIn("../scripts/honestenv_composite_action.py", text)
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

    def test_repo_root_resolves_ci_action_path(self):
        module = load_runner()
        fake_ci = ROOT / "ci"
        self.assertEqual(module.repo_root(fake_ci), ROOT.resolve())

    def test_command_assembly(self):
        module = load_runner()
        import os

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
            extra = module.supplemental_commands(
                sarif_path=Path("/tmp/out.sarif"),
                summary_path=Path("/tmp/summary.md"),
            )
            self.assertEqual(len(extra), 1)
            self.assertIn("markdown", extra[0])

        with mock.patch.dict(
            os.environ,
            {
                "COMMAND": "check",
                "TARGET": "tasks/demo",
                "ARGS": "",
                "GITHUB_ANNOTATIONS": "true",
            },
            clear=False,
        ):
            check_cmd = module.build_command(sarif_path=Path("/tmp/check.sarif"), summary_path=Path("/tmp/summary.md"))
        self.assertIn("--md", check_cmd)
        self.assertIn("--sarif", check_cmd)
        self.assertIn("--github-annotations", check_cmd)

    def test_install_from_repo_root_when_local_or_empty(self):
        module = load_runner()
        calls: list[list[str]] = []

        def fake_check_call(cmd):
            calls.append(list(cmd))

        with mock.patch.object(module.subprocess, "check_call", side_effect=fake_check_call):
            with mock.patch.dict(
                module.os.environ,
                {"ACTION_PATH": str(ROOT / "ci"), "HONESTENV_VERSION": ""},
                clear=False,
            ):
                module.install_honestenv()
            with mock.patch.dict(
                module.os.environ,
                {"ACTION_PATH": str(ROOT / "ci"), "HONESTENV_VERSION": "local"},
                clear=False,
            ):
                module.install_honestenv()
        self.assertEqual(len(calls), 2)
        for cmd in calls:
            self.assertEqual(cmd[-1], str(ROOT.resolve()))

    def test_pr_comment_updates_existing_when_marker_present(self):
        module = load_runner()
        summary = Path("/tmp/honestenv-ci-summary-sticky.md")
        summary.write_text("# updated summary", encoding="utf-8")
        event = {"pull_request": {"number": 42, "head": {"repo": {"fork": False}}}}
        event_path = summary.with_suffix(".event.json")
        event_path.write_text(json.dumps(event), encoding="utf-8")
        env = {
            "GITHUB_ANNOTATIONS": "true",
            "GITHUB_EVENT_NAME": "pull_request",
            "GITHUB_EVENT_PATH": str(event_path),
            "GH_TOKEN": "token",
            "GITHUB_API_URL": "https://example.test",
            "GITHUB_REPOSITORY": "org/repo",
        }
        calls: list[tuple[str, str]] = []

        class FakeResponse:
            def __init__(self, payload):
                self._payload = payload

            def read(self):
                return json.dumps(self._payload).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_urlopen(request):
            calls.append((request.get_method(), request.full_url))
            if request.get_method() == "GET":
                return FakeResponse([{"id": 99, "body": f"{module.COMMENT_MARKER}\nold"}])
            return FakeResponse({})

        with mock.patch.dict(os.environ, env, clear=False), mock.patch.object(module, "urlopen", fake_urlopen):
            self.assertTrue(module.post_pr_summary_comment(summary))
        methods = [method for method, _url in calls]
        self.assertIn("GET", methods)
        self.assertIn("PATCH", methods)
        patch_url = next(url for method, url in calls if method == "PATCH")
        self.assertIn("/issues/comments/99", patch_url)

    def test_fork_pr_comment_403_is_graceful(self):
        module = load_runner()
        summary = Path("/tmp/honestenv-ci-summary-test.md")
        summary.write_text("# summary", encoding="utf-8")
        event = {"pull_request": {"number": 9, "head": {"repo": {"fork": True}}}}
        event_path = summary.with_suffix(".event.json")
        event_path.write_text(json.dumps(event), encoding="utf-8")
        env = {
            "GITHUB_ANNOTATIONS": "true",
            "GITHUB_EVENT_NAME": "pull_request",
            "GITHUB_EVENT_PATH": str(event_path),
            "GH_TOKEN": "token",
            "GITHUB_API_URL": "https://example.test",
            "GITHUB_REPOSITORY": "org/repo",
        }
        error = HTTPError("https://example.test", 403, "forbidden", {}, None)
        output = io.StringIO()
        with mock.patch.dict(os.environ, env, clear=False), mock.patch.object(
            module, "urlopen", side_effect=error
        ), mock.patch("sys.stdout", output):
            self.assertTrue(module.post_pr_summary_comment(summary))
        self.assertIn("read-only", output.getvalue())

    def test_runner_mentions_action_path_install(self):
        text = RUNNER.read_text(encoding="utf-8")
        self.assertIn("HONESTENV_VERSION", text)
        self.assertIn("repo_root", text)
        self.assertIn("GITHUB_OUTPUT", text)

    def test_ci_action_passes_gh_token(self):
        text = ACTION.read_text(encoding="utf-8")
        self.assertIn("GH_TOKEN: ${{ github.token }}", text)