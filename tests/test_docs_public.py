import re
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MULTI_RULE_DOCUMENTS = (
    "packs/multi_rule_factory/README.md",
    "experiments/multi-rule/summary.json", "experiments/multi-rule/run.py",
    "experiments/multi-rule/reimpl.json", "experiments/multi-rule/reimpl_verify.py",
    "experiments/multi-rule/rules.json",
    *(str(p.relative_to(ROOT)) for p in sorted((ROOT / "packs/multi_rule_factory").glob("*/instruction.md"))),
)
DOCUMENTS = (
    "README.md", "README.zh-CN.md", "CHANGELOG.md", "docs/audit.md",
    "docs/factory-openenv-preview.md", "docs/w17-pack-quality-card.md",
    "docs/w23-scale-quality-card.md", "docs/difficulty-calibration.md",
    "experiments/calibration-baseline/README.md",
    "docs/multi-rule-quality-card.md", "experiments/multi-rule/RESULTS.md", "packs/README.md",
    "experiments/README.md", "docs/hf-dataset.md",
    "docs/behavior-acceptance.md", "docs/verifier-comparison.md",
    "experiments/w25-issues/RESULTS.md", "experiments/w25-tb-shard4/REPORT.md",
    "experiments/w28y/RESULTS.md",
    "experiments/w25-tb-shard2/REPORT.md", "experiments/w25-tb-shard3/REPORT.md",
    "experiments/w25-tb-shard5/REPORT.md", "experiments/w29y/RESULTS.md",
    "experiments/w16/results/bounded-topk/summary.md",
    "experiments/w16/results/dirty-recovery/summary.md",
    "experiments/w16/results/joined-ledger/summary.md",
    "experiments/w16/results/precision-window/summary.md",
    "experiments/w16/results/schema-drift/summary.md",
    *MULTI_RULE_DOCUMENTS,
)
PATTERN = re.compile(
    r"(?<![\w/])W-?\d{2}\b|(?<![-\w])(?:workers?|workstreams?|work\s+streams?|worker_id|subagents?)(?![\w\x27])|dispatch:|"
    r"(?<![\w])coordinators?(?![\w])|协调者|"
    r"(?<![\w|])owners?(?![\w|])|Codex|\x2fUsers\x2f|\x2fprivate\x2f(?:tmp|var)|\x2fvar\x2ffolders\x2f|wang\x63ai2|(?:docker|podman)\.sock|coli\x6da|"
    r"unix://[^\s]+\.sock|"
    r"摸底|任务书|切片|派发|合入|验收|老板|orca|\bitems?\s*(?:[#:_-]\s*)?\d{2,}\b|~/",
    re.IGNORECASE,
)


def internal_markers(text):
    return [(i, line) for i, line in enumerate(text.splitlines(), 1) if PATTERN.search(line)]


class PublicDocsTest(unittest.TestCase):
    def test_public_docs_have_no_internal_markers(self):
        for name in DOCUMENTS:
            with self.subTest(document=name):
                matches = internal_markers((ROOT / name).read_text(encoding="utf-8"))
                self.assertEqual(matches, [])

    def test_multi_rule_scan_rejects_injected_internal_path(self):
        self.assertEqual(sum(name.endswith('/instruction.md') for name in DOCUMENTS if name.startswith("packs/multi_rule_factory/")), 40)
        for name in DOCUMENTS:
            with self.subTest(document=name):
                text = (ROOT / name).read_text(encoding="utf-8")
                self.assertTrue(internal_markers(text + "\n/Users/alice"))

    def test_legitimate_examples_do_not_match(self):
        examples = (
            "[#52](https://github.com/EZfan/honestenv/pull/52)",
            "See issue #27", "/app", "/app/result.json", "/workspace/output",
            "git worktree add --worktree example", "a task is checked",
            "|owner|status|", "--workers 4", "[--workers N]", "`--workers`", "task.toml",
            "docs/w17-pack-quality-card.md", "experiments/w23/RESULTS.md",
            "v0.2.0", "2026-11-29", "harbor>=0.27.0,<1.0",
            "honestenv audit tasks --out state.json", "Docker", "OpenEnv",
            "factory", "workerless", "worker_identifier", "workflow stream", "ownership", "PR #60", "Issue #15",
            "/app/report.tsv", "PR #57", "task", "agent", "workspace",
            "openenv/OpenEnv#1762", "experiments/w16/README.md",
            "merge", "item", "acceptance", "a slice of bread", "dispatch",
            "item 4 of the list", "the workers' logs", "the boss", "orchestra", "home directory", "coordinatorless",
        )
        self.assertGreaterEqual(len(examples), 20)
        for example in examples:
            with self.subTest(example=example):
                self.assertIsNone(PATTERN.search(example))

    def test_internal_examples_match(self):
        for example in ("wangcai2", "/private/var/folders/x", "unix:///x/custom.sock", "W23", "worker", "协调者", "owner", "Codex",
                        "/Users/name", "/private/tmp/x", "colima", "摸底", "任务书",
                        "The workers finished the audit.", "The coordinator approved it.",
                        "The owners reviewed it.", "See W-23 for details.",
                        "See w23 results.", "Results are in ~/Desktop/out.",
                        "Item 43 was closed.", "切片", "派发", "合入", "验收",
                        "老板", "orca", "subagent", "workstream", "work stream", "Work Streams", "work  stream", "worker_id", "worker_id=abc", "worker_id: 123", "| owner |", "W-27", "dispatch:abc", "item-43", "\x2fvar\x2ffolders\x2fab/cd/T/x", "unix:///run/user/501/podman/podman.sock"):
            with self.subTest(example=example):
                self.assertIsNotNone(PATTERN.search(example))

LOCAL_PATH_MARKERS = (
    b"/Users/", b"wangcai2", b"colima", b"/private/tmp", b"/private/var",
    b"/var/folders/", b"orca/workspaces",
)
LOCAL_PATH_ALLOWLIST = (
    ("tests/test_docs_public.py", "Contains the marker definitions and test examples."),
    ("packs/vertical_sql_pilot/bounded-topk/audit/REPLAY.md", "PR #72 revision 0.5.1 rewrites this line; remove this entry after merge."),
    ("packs/vertical_sql_pilot/dirty-recovery/audit/REPLAY.md", "PR #72 revision 0.5.1 rewrites this line; remove this entry after merge."),
    ("packs/vertical_sql_pilot/joined-ledger/audit/REPLAY.md", "PR #72 revision 0.5.1 rewrites this line; remove this entry after merge."),
    ("packs/vertical_sql_pilot/precision-window/audit/REPLAY.md", "PR #72 revision 0.5.1 rewrites this line; remove this entry after merge."),
    ("packs/vertical_sql_pilot/schema-drift/audit/REPLAY.md", "PR #72 revision 0.5.1 rewrites this line; remove this entry after merge."),
)


class PublicPathsTest(unittest.TestCase):
    def test_tracked_text_has_no_local_paths(self):
        required = {"README.md", "src/honestenv/cli.py", "pyproject.toml"}
        for name in required:
            self.assertTrue((ROOT / name).is_file(), f"Incorrect repository root: missing {name}")
        try:
            listing = subprocess.check_output(
                ["git", "-C", str(ROOT), "ls-files", "-z"], stderr=subprocess.STDOUT
            )
        except (OSError, subprocess.CalledProcessError) as exc:
            self.skipTest(f"Cannot obtain tracked files from Git checkout: {exc}")
        names = listing.decode("utf-8").split("\0")[:-1]
        self.assertTrue(names, "Git tracked file list is empty")
        allowed = dict(LOCAL_PATH_ALLOWLIST)
        scanned = set()
        binary = 0
        violations = []
        for name in names:
            if name in allowed:
                continue
            data = (ROOT / name).read_bytes()
            if b"\0" in data:
                binary += 1
                continue
            try:
                data.decode("utf-8")
            except UnicodeDecodeError:
                binary += 1
                continue
            scanned.add(name)
            for marker in LOCAL_PATH_MARKERS:
                if marker in data:
                    violations.append((name, marker.decode("utf-8")))
        self.assertTrue(required <= scanned, f"Required text files not scanned: {required - scanned}")
        self.assertGreaterEqual(len(scanned), 100)
        self.assertEqual(len(scanned) + binary + len(set(names) & allowed.keys()), len(names))
        self.assertEqual(violations, [], "Tracked text contains machine-specific paths")

    def test_local_path_allowlist_is_current(self):
        for name, reason in LOCAL_PATH_ALLOWLIST:
            with self.subTest(path=name):
                path = ROOT / name
                self.assertTrue(reason)
                self.assertTrue(path.is_file(), f"Stale allowlist entry: {name} is missing")
                data = path.read_bytes()
                self.assertTrue(any(marker in data for marker in LOCAL_PATH_MARKERS),
                                f"Stale allowlist entry: {name} contains no local path markers")

    def test_legitimate_paths_do_not_match(self):
        examples = (
            "DOCKER_HOST", "unix:///var/run/docker.sock", "/home/runner/work/honestenv/honestenv",
            "<local-model-dir>/Qwen3.8-27B-8bit", "<repo>/", "<home>/", "<tmp>/",
            "<docker-daemon>", "/app", "/tests", "/logs/verifier/reward.txt",
            "/tmp/honestenv-acceptance", "/tmp/honestenv-comparison", "/app/query.sql",
            "/app/scores.sqlite", "/tmp/candidate.sh", "/app/results.json",
            "experiments/w29x/run.py", "packs/vertical_sql_pilot/precision-window",
            "src/honestenv/cli.py", "pyproject.toml", "DOCKER_BUILDKIT=1",
        )
        self.assertGreaterEqual(len(examples), 20)
        for example in examples:
            with self.subTest(example=example):
                self.assertFalse(any(marker in example.encode("utf-8") for marker in LOCAL_PATH_MARKERS))
