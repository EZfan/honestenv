import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLISH = ROOT / ".github" / "workflows" / "publish.yml"


class PublishWorkflowTests(unittest.TestCase):
    def test_publish_workflow_polls_main_ci_with_timeout(self):
        text = PUBLISH.read_text(encoding="utf-8")
        self.assertIn("deadline=$((SECONDS + 5400))", text)
        self.assertIn("gh run list --workflow ci.yml", text)
        self.assertIn('conclusion == "failure"', text)
        self.assertIn("Timed out waiting for main CI success", text)

    def test_publish_still_verifies_tag_against_package_version(self):
        text = PUBLISH.read_text(encoding="utf-8")
        self.assertRegex(text, re.compile(r"honestenv\.__version__"))