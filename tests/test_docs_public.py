import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = (
    "README.md", "README.zh-CN.md", "CHANGELOG.md", "docs/audit.md",
    "docs/factory-openenv-preview.md", "docs/w17-pack-quality-card.md",
    "docs/w23-scale-quality-card.md", "docs/difficulty-calibration.md",
    "experiments/calibration-baseline/README.md",
)
PATTERN = re.compile(
    r"(?<![\w/])W-?\d{2}\b|(?<![-\w])(?:workers?|workstreams?|subagents?)(?![\w\x27])|dispatch:|"
    r"(?<![\w])coordinators?(?![\w])|协调者|"
    r"(?<![\w|])owners?(?![\w|])|Codex|\x2fUsers\x2f|\x2fprivate\x2f(?:tmp|var)|\x2fvar\x2ffolders\x2f|wang\x63ai2|(?:docker|podman)\.sock|coli\x6da|"
    r"摸底|任务书|切片|派发|合入|验收|老板|orca|\bitems?\s*(?:[#:_-]\s*)?\d{2,}\b|~/",
    re.IGNORECASE,
)


class PublicDocsTest(unittest.TestCase):
    def test_public_docs_have_no_internal_markers(self):
        for name in DOCUMENTS:
            with self.subTest(document=name):
                matches = [(i, line) for i, line in enumerate(
                    (ROOT / name).read_text(encoding="utf-8").splitlines(), 1
                ) if PATTERN.search(line)]
                self.assertEqual(matches, [])

    def test_legitimate_examples_do_not_match(self):
        examples = (
            "[#52](https://github.com/EZfan/honestenv/pull/52)",
            "See issue #27", "/app", "/app/result.json", "/workspace/output",
            "git worktree add --worktree example", "a task is checked",
            "|owner|status|", "--workers 4", "[--workers N]", "`--workers`", "task.toml",
            "docs/w17-pack-quality-card.md", "experiments/w23/RESULTS.md",
            "v0.2.0", "2026-11-29", "harbor>=0.27.0,<1.0",
            "honestenv audit tasks --out state.json", "Docker", "OpenEnv",
            "factory", "workerless", "ownership", "PR #60", "Issue #15",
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
        for example in ("W23", "worker", "协调者", "owner", "Codex",
                        "/Users/name", "/private/tmp/x", "colima", "摸底", "任务书",
                        "The workers finished the audit.", "The coordinator approved it.",
                        "The owners reviewed it.", "See W-23 for details.",
                        "See w23 results.", "Results are in ~/Desktop/out.",
                        "Item 43 was closed.", "切片", "派发", "合入", "验收",
                        "老板", "orca", "subagent", "workstream", "dispatch:abc", "item-43", "\x2fvar\x2ffolders\x2fab/cd/T/x", "unix:///run/user/501/podman/podman.sock"):
            with self.subTest(example=example):
                self.assertIsNotNone(PATTERN.search(example))
