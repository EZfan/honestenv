import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from honestenv.evidence import _check_bytes, run_case, sanitize_bytes, sanitize_tree


class PatternEGapTests(unittest.TestCase):
    """Round 6 Pattern E anchor, UTF-8 unquoted, and short concat pieces."""

    def test_dockerfile_and_inline_string_assignments(self):
        cases = (
            (b"ENV PASSWORD=password1\n", b"ENV PASSWORD=[REDACTED]\n"),
            (b"ENV DB_PASSWORD=SuperSecretPassword12345\n", b"ENV DB_PASSWORD=[REDACTED]\n"),
            (b"RUN export API_KEY=abcdefghijklmnop1234\n", b"RUN export API_KEY=[REDACTED]\n"),
            (
                b'echo "PASSWORD=8XDP5Q2RT9ZK7VB3BV4WW54" > /app/launchcode.txt\n',
                b'echo "PASSWORD=[REDACTED]" > /app/launchcode.txt\n',
            ),
        )
        for raw, expected in cases:
            with self.subTest(raw=raw[:48]):
                redacted = sanitize_bytes(raw)
                self.assertEqual(redacted, expected)
                _check_bytes(redacted)
                with self.assertRaises(ValueError):
                    _check_bytes(raw)

    def test_utf8_unquoted_password_value(self):
        raw = "password = pāssw0rd_with_ūnicōde\n".encode()
        expected = b"password = [REDACTED]\n"
        self.assertEqual(sanitize_bytes(raw), expected)
        _check_bytes(expected)

    def test_concat_chain_allows_short_first_piece(self):
        for raw in (
            b'FAKE_GITHUB_TOKEN = "ghp_" + "aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789"\n',
            b'FAKE_AWS_SECRET_ACCESS_KEY = "D4w8z" + "9wKN1aVeT3BpQj6kIuN7wH8X0M9KfV5OqzF"\n',
            b'FAKE_HUGGINGFACE_TOKEN = "hf_" + "abcdefghijklmnopqrstuvwxyz123456"\n',
        ):
            with self.subTest(raw=raw[:50]):
                redacted = sanitize_bytes(raw)
                self.assertNotIn(b"ghp_", redacted)
                self.assertIn(b'"[REDACTED]"', redacted)
                _check_bytes(redacted)
                with self.assertRaises(ValueError):
                    _check_bytes(raw)

    def test_benign_expansion_and_subshell_assignments_unchanged(self):
        for raw in (
            b'ODOO_API_KEY="${ODOO_API_KEY}" odoo shell -d "$DB_NAME"\n',
            b'#!/bin/bash\nexport PASSWORD="${PASSWORD:-odoo}"\n',
            b'[[package]]\nname = "tiktoken"\nversion = "0.5.0"\n',
            b'os.environ["ODOO_API_KEY"]\n',
            b'secret_key=$(echo "$output" | grep "Secret:" | sed \'s/.*Secret: //\')\n',
        ):
            with self.subTest(raw=raw[:50]):
                self.assertEqual(sanitize_bytes(raw), raw)
                _check_bytes(raw)


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.task = self.root / "original" / "task"
        self.task.mkdir(parents=True)
        (self.task / "task.toml").write_text('version = "1"\n')
        self.bin = self.root / "bin"
        self.bin.mkdir()
        harbor = self.bin / "harbor"
        harbor.write_text("""#!/bin/sh
if [ "$1" = "--version" ]; then echo 'harbor 0.27.0'; exit 0; fi
while [ "$#" -gt 0 ]; do
  case "$1" in
    -p) task="$2"; shift 2 ;;
    --jobs-dir) jobs="$2"; shift 2 ;;
    *) shift ;;
  esac
done
test -f "$task/task.toml" || exit 4
mkdir -p "$jobs/job/trial"
printf '%s' '{"reward_valid":true,"verifier_result":{"rewards":{"reward":0}}}' > "$jobs/job/trial/result.json"
echo replay-ok
""")
        harbor.chmod(0o755)
        self.env = patch.dict(os.environ, {"PATH": str(self.bin) + os.pathsep + os.environ["PATH"]})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_clean_directory_replay_after_original_deleted(self):
        pack = self.root / "pack"
        self.assertTrue(run_case(self.task, pack, agent="oracle", expected="must_pass"))
        report = json.loads((pack / "report.json").read_text())
        self.assertEqual(report["runs"][0]["reward_raw"], "0")
        self.assertEqual(report["runs"][0]["case"]["spec_ref"], "task/task.toml")
        shutil.rmtree(self.task.parent)
        clean = self.root / "clean"
        clean.mkdir()
        env = os.environ.copy()
        env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
        result = subprocess.run([sys.executable, "-m", "honestenv.cli", "replay", str(pack)], cwd=clean,
                                env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("replay-ok", result.stdout)
        (pack / "task" / "task.toml").write_text("changed")
        result = subprocess.run([sys.executable, "-m", "honestenv.cli", "replay", str(pack)], cwd=clean,
                                env=env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)

    def test_success_not_retained_without_confirmed_defect(self):
        pack = self.root / "pack"
        self.assertFalse(run_case(self.task, pack, agent="nop", expected="must_fail"))
        self.assertFalse(pack.exists())

    def test_runtime_secrets_are_redacted_in_retained_evidence(self):
        pack = self.root / "pack"
        (self.task / ".env").write_text("OPENAI_API_KEY=sk-test-123456789012345678901234\n")
        self.assertTrue(run_case(self.task, pack, agent="nop", expected="must_fail", confirmed_defect=True))
        self.assertTrue(pack.is_dir())
        self.assertNotIn("sk-test", (pack / "task" / ".env").read_text())

    def test_benign_task_literals_are_not_treated_as_secrets(self):
        for secret in ('PASSWORD=example', 'token = lexer.next()', '"api_key": "short"'):
            (self.task / "task.toml").write_text(secret)
            with self.subTest(secret=secret):
                self.assertEqual(secret.encode(), sanitize_bytes(secret.encode()))
                pack = self.root / f"pack-{hash(secret)}"
                if pack.exists():
                    shutil.rmtree(pack)
                run_case(self.task, pack, agent="nop", expected="must_fail", confirmed_defect=True)
                self.assertEqual((pack / "task" / "task.toml").read_text(), secret)
                shutil.rmtree(pack, ignore_errors=True)


class SecretFormatRedactionTests(unittest.TestCase):
    """Round 3 whole-class secret formats (redact + post-check)."""

    SECRETS = (
        b'{"password": "SuperSecretPassword12345"}',
        b'{"token": "abcdefghijklmnop1234"}',
        b'{"client_secret": "my_super_secret_value_12345"}',
        b'{"aws_secret_access_key": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"}',
        b"DB_PASSWORD=SuperSecretPassword12345",
        b"password: SuperSecretPassword12345",
        b"passwd=SuperSecretPassword12345",
        b"private_key = abcdefghijklmnop1234",
        b"SLACK_TOKEN=xoxb-1234567890-abcdefghijkl",
        b"Authorization: token abcdefghijklmnop1234",
    )

    BENIGN = (
        b"Extract the archive secrets.7z and find the password.",
        b"The PASSWORD is hidden in the image. Recover the password.",
        b"    token = next_token(stream)",
        b"token: value",
        b"Enter password: ",
        b"secret santa list",
    )

    def test_listed_secret_formats_redacted_and_pass_check(self):
        for raw in self.SECRETS:
            with self.subTest(raw=raw[:48]):
                redacted = sanitize_bytes(raw)
                self.assertIn(b"[REDACTED]", redacted)
                self.assertNotIn(b"SuperSecret", redacted)
                self.assertNotIn(b"abcdefghijklmnop1234", redacted)
                _check_bytes(redacted)

    def test_listed_benign_prose_and_code_unchanged(self):
        for raw in self.BENIGN:
            with self.subTest(raw=raw[:48]):
                self.assertEqual(sanitize_bytes(raw), raw)

    def test_my_credentials_json_wiped_on_sanitize_tree(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(root, ignore_errors=True))
        (root / "task.toml").write_text('version = "1"\n')
        (root / "my_credentials.json").write_text(
            '{"password": "SuperSecretPassword12345"}\n'
        )
        sanitize_tree(root)
        body = (root / "my_credentials.json").read_text()
        self.assertNotIn("SuperSecret", body)
        self.assertIn(body.strip(), ("{}", ""))


class EvidenceRegexRegressionTests(unittest.TestCase):
    """104-task corpus regressions (evidence.py only)."""

    def test_secrets_7z_archive_not_wiped(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(root, ignore_errors=True))
        (root / "task.toml").write_text('version = "1"\n')
        payload = b"PKfake-seven-zip-archive"
        (root / "secrets.7z").write_bytes(payload)
        deps = root / "environment" / "task-deps"
        deps.mkdir(parents=True)
        (deps / "secrets.7z").write_bytes(payload)
        sanitize_tree(root)
        self.assertEqual((root / "secrets.7z").read_bytes(), payload)
        self.assertEqual((deps / "secrets.7z").read_bytes(), payload)

    def test_hf_cache_and_lean_identifiers_not_redacted(self):
        samples = (
            b"args.hf_cache_dir",
            b"have hF_eval_complex : x",
        )
        for raw in samples:
            with self.subTest(raw=raw):
                self.assertEqual(sanitize_bytes(raw), raw)
                _check_bytes(raw)

    def test_json_tokenizer_key_preserved(self):
        raw = b'{"tokenizer": "stabilityai/stablelm-2-1_6b"}'
        self.assertEqual(sanitize_bytes(raw), raw)
        _check_bytes(raw)

    def test_sqlite_db_code_assignments_unchanged(self):
        samples = (
            b"db_host = postgres",
            b"db_data = db_file.read()",
            b"next_token = token_end + 1;",
            b"start_token = start_item * TOKENS_PER_ITEM",
        )
        for raw in samples:
            with self.subTest(raw=raw):
                self.assertEqual(sanitize_bytes(raw), raw)
                _check_bytes(raw)

    def test_quoted_secrets_redacted_with_balanced_quotes(self):
        cases = (
            (b'OPENAI_API_KEY="sk-proj-abcdefghijklmnopqrstuvwxyz"', b'OPENAI_API_KEY="[REDACTED]"'),
            (b"secret = 'my_super_secret_value_12345'", b"secret = '[REDACTED]'"),
            (b'token = "abcdefghijklmnop1234"', b'token = "[REDACTED]"'),
        )
        for raw, expected in cases:
            with self.subTest(raw=raw[:40]):
                self.assertEqual(sanitize_bytes(raw), expected)
                _check_bytes(expected)
                with self.assertRaises(ValueError):
                    _check_bytes(raw)


class EvidenceCorpusRound5Tests(unittest.TestCase):
    def test_multiline_shell_script_not_gutted(self):
        script = (
            b'#!/bin/bash\nexport PASSWORD="${PASSWORD:-odoo}"\n'
            b'export OTHER=1\n'
            b'echo "hello"\n' * 20
        )
        self.assertEqual(sanitize_bytes(script), script)
        _check_bytes(script)

    def test_inline_conn_password_preserves_tail(self):
        raw = b'conn(password="supersecretvalue", host="x")'
        expected = b'conn(password="[REDACTED]", host="x")'
        self.assertEqual(sanitize_bytes(raw), expected)
        _check_bytes(expected)
        with self.assertRaises(ValueError):
            _check_bytes(raw)

    def test_redacted_password_blank_line_does_not_bridge(self):
        raw = b"password = [REDACTED]\n\n[analysis]\n"
        self.assertEqual(sanitize_bytes(raw), raw)
        _check_bytes(raw)

    def test_concatenated_aws_secret_literals(self):
        raw = (
            b'FAKE_AWS_SECRET_ACCESS_KEY = "D4w8z9wKN1" + '
            b'"aVeT3BpQj6kIuN7wH8X0M9KfV5OqzF"\n'
        )
        redacted = sanitize_bytes(raw)
        self.assertIn(b'"[REDACTED]"', redacted)
        self.assertNotIn(b"aVeT3BpQ", redacted)
        _check_bytes(redacted)
        with self.assertRaises(ValueError):
            _check_bytes(raw)

    def test_aws_secret_access_key_base64_unquoted(self):
        raw = b"AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
        expected = b"AWS_SECRET_ACCESS_KEY=[REDACTED]"
        self.assertEqual(sanitize_bytes(raw), expected)
        _check_bytes(expected)
        with self.assertRaises(ValueError):
            _check_bytes(raw)

    def test_yaml_token_keys(self):
        for raw in (b"token: abcdefghijklmnop1234", b"github_token: abcdefghijklmnop1234"):
            with self.subTest(raw=raw):
                redacted = sanitize_bytes(raw)
                self.assertEqual(redacted, raw.split(b":", 1)[0] + b": [REDACTED]")
                _check_bytes(redacted)
                with self.assertRaises(ValueError):
                    _check_bytes(raw)
        self.assertEqual(sanitize_bytes(b"token: value"), b"token: value")

    def test_config_metadata_yaml_keys_ignored(self):
        raw = b"ODOO_API_KEY_FILE: /etc/odoo/api_key\n"
        self.assertEqual(sanitize_bytes(raw), raw)
        _check_bytes(raw)


class CorpusFalsePositiveTests(unittest.TestCase):
    """Must never be modified by sanitize_bytes (Round 6 refactor)."""

    BENIGN_SNIPPETS = (
        b'name = "demo-task"\n',
        b'description = "Train a model on the sample data."\n',
        b'docker_image = "ghcr.io/example/torch:latest"\n',
        b'source = "terminal-bench"\n',
        b'[[package]]\nname = "tiktoken"\nversion = "0.5.0"\n',
        b"deepseek_token_count = 42\n",
        b'os.environ["ODOO_API_KEY"]\n',
        b'ODOO_API_KEY="${ODOO_API_KEY}" odoo shell -d "$DB_NAME"\n',
        b'secret_key=$(echo "$output" | grep "Secret:" | sed \'s/.*Secret: //\')\n',
        b'Path("/app/secret.txt")\n',
        b'subject = "Secret Announcement"\n',
        b'{"tokenizer": "stabilityai/stablelm-2-1_6b"}\n',
    )

    def test_benign_corpus_snippets_unchanged(self):
        for raw in self.BENIGN_SNIPPETS:
            with self.subTest(raw=raw[:50]):
                self.assertEqual(sanitize_bytes(raw), raw)
                _check_bytes(sanitize_bytes(raw))

    def test_sanitize_git_repo_json_stays_valid(self):
        payload = (
            b'{\n  "password": "SuperSecretPassword12345",\n'
            b'  "metadata": {"name": "sanitize-git-repo", "description": "ok"}\n}\n'
        )
        redacted = sanitize_bytes(payload)
        parsed = json.loads(redacted.decode())
        self.assertEqual(parsed["password"], "[REDACTED]")
        self.assertEqual(parsed["metadata"]["name"], "sanitize-git-repo")
        _check_bytes(redacted)

    def test_sanitize_then_check_invariant_on_secret_matrix(self):
        secrets = SecretFormatRedactionTests.SECRETS + (
            b'FAKE_AWS_SECRET_ACCESS_KEY = "D4w8z9wKN1" + "aVeT3BpQj6kIuN7wH8X0M9KfV5OqzF"',
            b"AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
            b"token: abcdefghijklmnop1234",
            b"github_token: abcdefghijklmnop1234",
        )
        for raw in secrets:
            with self.subTest(raw=raw[:48]):
                _check_bytes(sanitize_bytes(raw))
