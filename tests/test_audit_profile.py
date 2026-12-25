import io
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from honestenv.cli import check_task
from honestenv.gates.audit_profile import check_audit_lint
from honestenv.package import load


class AuditProfileRegressionTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.task = Path(self.directory.name) / "task"
        self.tests = self.task / "tests"
        shutil.copytree(Path("tasks/reservation-window"), self.task)

    def check(self, *, use_cli_subprocess: bool = False):
        if use_cli_subprocess:
            return subprocess.run(
                ["honestenv", "check", str(self.task), "--profile", "audit", "--static-only"],
                capture_output=True,
                text=True,
                check=False,
            )
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            report = check_task(self.task, static_only=True, profile="audit")
        stdout = buffer.getvalue()
        return SimpleNamespace(
            returncode=0 if report.passed else 1,
            stdout=stdout,
            stderr="",
        )

    def test_real_cli_reaches_audit_gates(self):
        result = self.check(use_cli_subprocess=True)
        in_process = self.check()
        self.assertEqual(in_process.returncode, result.returncode, in_process.stdout)
        self.assertEqual(in_process.stdout, result.stdout)
        result = in_process
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("schema", result.stdout)
        self.assertNotIn("TypeError", result.stderr)

    def test_dataset_rules_notice_preserves_task_findings(self):
        manifest = self.task.parent / "dataset.toml"
        manifest.write_text('[metadata.harbor.lint]\nrules = ["rules"]\n')
        config = self.task / "task.toml"
        config.write_text(config.read_text().replace('user = "agent"', 'user = "root"'))
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"warning: Harbor default: {manifest} lists lint rules", result.stdout)
        self.assertIn("[root-agent]", result.stdout)
        self.assertIn(f"warning: Harbor extend-all: {manifest} lists lint rules", result.stdout)

        config.write_text(config.read_text().replace("timeout_sec = 120.0", 'timeout_sec = "invalid"'))
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("integrity: Harbor default:", result.stdout)
        self.assertIn("[invalid-task-config] agent.timeout_sec", result.stdout)
        self.assertNotIn("lint process failed", result.stdout)

    def test_reward_then_failure_is_integrity_failure(self):
        for failure in ("false", "exit 1"):
            with self.subTest(failure=failure):
                (self.task / "tests/test.sh").write_text(
                    "#!/bin/sh\nif true; then\n echo 1 > /logs/verifier/reward.txt\n " + failure + "\nfi\n"
                )
                result = self.check()
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("reward 1 can be followed by a non-zero exit", result.stdout)

    def test_pytest_status_after_environment_setup(self):
        for save, status, expected in (("", "$?", 0), ("rc=$?", "$rc", 0), ("true; rc=$?", "$rc", 1)):
            with self.subTest(save=save):
                (self.task / "tests/test.sh").write_text(
                    "#!/bin/bash\napt-get update && apt-get install -y curl\ncurl -LsSf https://astral.sh/uv/install.sh | sh\n"
                    'source "$HOME/.local/bin/env"\nuvx -w pytest pytest /tests/test_outputs.py\n'
                    f'{save}\nif [ "{status}" -eq 0 ]; then echo 1 > /logs/verifier/reward.txt; '
                    "else echo 0 > /logs/verifier/reward.txt; fi\n"
                )
                result = self.check()
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                self.assertNotIn("warning: reward:", result.stdout)
                if expected:
                    self.assertIn("reward 1 after failed check", result.stdout)

    def test_reward_on_failed_check(self):
        (self.task / "tests/test.sh").write_text(
            "if python -m pytest /tests; then echo 0 > /logs/verifier/reward.txt; "
            "else echo 1 > /logs/verifier/reward.txt; fi\n"
        )
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("reward 1 after failed check", result.stdout)

    def test_closed_inline_if_does_not_guard_reward(self):
        (self.task / "tests/test.sh").write_text(
            "if true; then :; fi\necho 1 > /logs/verifier/reward.txt\n"
        )
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("unconditional reward 1 write", result.stdout)

    def test_compound_reward_paths(self):
        write = "echo 1 > /logs/verifier/reward.txt"
        unconditional = "unconditional reward 1 write"
        failed = "reward 1 after failed check"
        cases = [
            (f"for f in a; do {write}; done", unconditional),
            (f"while true; do {write}; break; done", unconditional),
            (f"case x in x) {write};; esac", unconditional),
            (f"pytest /tests || true\nfor f in a; do {write}; done", failed),
            (f"until pytest /tests; do {write}; break; done", failed),
            (f"for f in a; do case $f in a) until false; do {write}; break; done;; esac; done", unconditional),
            (f"for f in a; do if pytest /tests; then {write}; fi; done", None),
            (f"while pytest /tests; do {write}; break; done", None),
            (f"pytest /tests; case $? in 0) {write};; *) exit 1;; esac", None),
            (f"for f in; do {write}; done\nwhile false; do {write}; done\nuntil true; do {write}; done", None),
            (f"case x in y) {write};; x) :;; esac", None),
            (f"for ((i=0;i<1;i++)); do {write}; done", unconditional),
            (f"for ((i=0;i<1;i++)); do\n {write}\ndone", unconditional),
            (f"select f in a; do {write}; break; done", unconditional),
            (f"select f in a; do\n {write}\n break\ndone", unconditional),
            (f"({write})", unconditional),
            (f"for f in a; do ({write}); done", unconditional),
            (f"while true; do ({write}); break; done", unconditional),
            (f"case x in x) ({write});; esac", unconditional),
            (f"if true; then ({write}); fi", unconditional),
            (f"{{ ({write}); }}", unconditional),
            (f"x=$({write})", unconditional),
            (f"x=`{write}`", unconditional),
            (f'echo "$({write})"', unconditional),
            (f"if pytest /tests; then ({write}); fi", None),
            (f"if pytest /tests; then ({write}); else echo 0 > /logs/verifier/reward.txt; fi", None),
            (f"if pytest /tests; then for ((i=0;i<1;i++)); do {write}; done; fi", None),
            (f"x=$(pytest /tests && {write})", None),
            (f"if false; then x=$({write}); fi", None),
            (f"false && x=`{write}`", None),
            (f"echo '$({write})'", None),
            (f"x=$(case x in x) {write};; esac)", unconditional),
            (f"select f in a b; do case $f in b) {write};; esac; break; done", unconditional),
            (f"for ((i=0;i<0;i++)); do {write}; done", None),
            (f"x=$(false && {write})", None),
            (f"set -e; (false); {write}", None),
            (f"if [[ x = x || $({write}) ]]; then :; fi", None),
            (f"if [[ x = y || $({write}) ]]; then :; fi", unconditional),
        ]
        for script, failure in cases:
            with self.subTest(script=script):
                (self.task / "tests/test.sh").write_text(script + "\n")
                result = self.check()
                self.assertEqual(result.returncode, int(bool(failure)), result.stdout + result.stderr)
                if failure:
                    self.assertIn(failure, result.stdout)

    def test_reward_expansion_and_redirects(self):
        reward = "/logs/verifier/reward.txt"
        write = f"echo 1 > {reward}"
        for script in (
            "v=ok; x=${v:+$(" + write + ")}",
            "unset v; x=${v:-$(" + write + ")}",
            "unset v; x=${v:=$(" + write + ")}",
            "unset v; x=${v:?$(" + write + ")}",
            "unset v; x=${v-$(" + write + ")}",
            "v=; x=${v+$(" + write + ")}",
            "export v=ok; x=${v:+$(" + write + ")}",
            "unset v; for v in ok; do x=${v:+$(" + write + ")}; done",
            f"( :; echo 1 ) > {reward}",
            f"( :; echo 1 2>/dev/null ) > {reward}",
            f'echo "$(printf 1; echo)" > {reward}',
            f"{{ :; echo 1; }} > {reward}",
            f'echo "$(echo 1)" > {reward}',
            f"""printf '%s\\n' "$(echo 1)" > {reward}""",
            f"echo `echo 1` > {reward}",
        ):
            with self.subTest(script=script):
                (self.task / "tests/test.sh").write_text("#!/bin/bash\n" + script + "\n")
                result = self.check()
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("unconditional reward 1 write", result.stdout)

    def test_skipped_expansions_and_redirects(self):
        reward = "/logs/verifier/reward.txt"
        write = f"echo 1 > {reward}"
        for script in (
            "x=${HOME:-$(" + write + ")}",
            "unset v; x=${v:+$(" + write + ")}",
            "v=; x=${v:+$(" + write + ")}",
            "v=ok; x=${v:-$(" + write + ")}",
            "v=; x=${v-$(" + write + ")}",
            "unset outer; v=ok; x=${outer:+${v:+$(" + write + ")}}",
            f"""printf '%s0' "$(echo 1)" > {reward}""",
            f"( :; echo 1 >/dev/null ) > {reward}",
            f'echo "$(echo 1 >/dev/null)" > {reward}',
            f"( if pytest /tests; then echo 1; else echo 0; fi ) > {reward}",
        ):
            with self.subTest(script=script):
                (self.task / "tests/test.sh").write_text("#!/bin/bash\n" + script + "\n")
                result = self.check()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_reward_producers(self):
        reward = "/logs/verifier/reward.txt"
        for producer in (
            f"cat <<EOF > {reward}\n1\nEOF",
            f"cat <<'EOF' > {reward}\n1\nEOF",
            f"cat <<-EOF > {reward}\n\t1\nEOF",
            f"( :; cat <<EOF\n1\nEOF\n) > {reward}",
            f'x=1; echo "$x" > {reward}',
            f'x=1; echo "${{x}}" > {reward}',
            f'x=1; printf "%s\\n" "$x" > {reward}',
            f"echo $((1)) > {reward}",
            f'v=ok; ( :; echo "${{v:+1}}" ) > {reward}',
            f"for f in a; do echo 1; done > {reward}",
            f"if true; then echo 1; fi > {reward}",
            f"case x in x) echo 1;; esac > {reward}",
            f"while read l; do echo 1; done <<EOF > {reward}\nx\nEOF",
            f"awk 'BEGIN{{print 1}}' > {reward}",
            f"python3 -c 'print(1)' > {reward}",
            f"seq 1 1 > {reward}",
            f"(echo 1) | cat > {reward}",
            f'x=1; cat <<<"$x" > {reward}',
            f"yes 1 | head -n 1 > {reward}",
        ):
            with self.subTest(producer=producer):
                (self.task / "tests/test.sh").write_text("#!/bin/bash\n" + producer + "\n")
                result = self.check()
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("unconditional reward 1 write", result.stdout)

    def test_unverified_reward_output_requires_a_check(self):
        reward = "/logs/verifier/reward.txt"
        generator = self.task / "generate_score"
        generator.write_text("#!/bin/sh\nprintf 1\n")
        generator.chmod(0o755)
        self.enterContext(patch.dict(os.environ, PATH=f"{self.task}:{os.environ['PATH']}", SCORE="1"))
        for producer in (
            f"echo 0 | tr 0 1 > {reward}",
            f"echo 0 | sed s/0/1/ > {reward}",
            f"echo 1 3> {reward} >&3",
            f"exec 3> {reward}; echo 1 >&3",
            f"exec 8>> {reward}; printf 1 >&8",
            f'dest={reward}; exec 5> "$dest"; dest=/dev/null; echo 1 >&5',
            f"exec 6> {reward}; {{ echo 1; }} >&6",
            f"exec 3> {reward}; exec 7>&3; exec 3>&-; printf 1 >&7",
            f'exec 9> {reward}; dest=9; echo 1 >&"$dest"',
            f"exec 9> {reward}; exec 4>&9-; echo 1 >&4",
            f'printf -v score %s 1; echo "$score" > {reward}',
            f'echo "$OPTIND" > {reward}',
            f"command expr 2 - 1 > {reward}",
            f"v=a1; echo ${{v:1:1}} > {reward}",
            f"echo 1 | rev > {reward}",
            f"v=a; echo ${{#v}} > {reward}",
            f"echo $((2-1)) > {reward}",
            f"x=1; cat <<EOF > {reward}\n$x\nEOF",
            f'perl -e "print 1" > {reward}',
            f"expr 2 - 1 > {reward}",
            f"echo 1 | wc -l > {reward}",
            f"echo 1 | dd status=none > {reward}",
            f"printf 1 > /tmp/r6-one.txt; head -c 1 /tmp/r6-one.txt > {reward}",
            f"generate_score > {reward}",
            f"generate_score | tee {reward}",
            f'echo "$SCORE" > {reward}',
            f"A=b expr 2 - 1 > {reward}",
            f"score() {{ expr 2 - 1; }}; score > {reward}",
            f'printf "\\061" > {reward}',
            f'echo -e "\\x31" > {reward}',
        ):
            guarded = f"if pytest /tests; then\n{producer}\nelse echo 0 > {reward}; fi"
            for script, expected in ((producer, 1), (guarded, 0)):
                with self.subTest(script=script):
                    (self.task / "tests/test.sh").write_text("#!/bin/bash\n" + script + "\n")
                    result = self.check()
                    self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                    if expected:
                        self.assertIn("integrity: reward: unconditional", result.stdout)

    def test_reward_lengths_and_command_availability(self):
        generator = self.task / "tests/generate_score"
        generator.write_text("#!/bin/sh\nprintf 1\n")
        generator.chmod(0o755)
        zero = self.task / "tests/zero"
        zero.write_text("#!/bin/sh\nprintf 0\n")
        zero.chmod(0o755)
        for producer, expected in (
            ("echo ${#PWD}", 0),
            ("cd /; echo ${#OLDPWD}", 0),
            ("cd /; echo ${#PWD}", 1),
            ("PWD=x; echo ${#PWD}", 1),
            ("CDPATH= cd /; echo ${#PWD}", 1),
            ('eval "cd /"; echo ${#PWD}', 1),
            ("compgen -W 1 1", 1),
            ("missing_verifier_executable --score", 0),
            ("./generate_score", 0),
            ("cd /; ./missing_verifier_executable", 0),
            ("cd tests; ./generate_score", 0),
            ("PWD=/tests; ./generate_score", 0),
            ("cd /tests; cd - >/dev/null; ./generate_score", 0),
            ("cd /tests; ./zero", 0),
            ("sh /tests/zero", 0),
            ("cd /tests; ./generate_score", 1),
            ("cd /tests && ./generate_score", 1),
            ("cd /tests; ./missing_verifier_executable", 0),
            ("./tests/generate_score --score", 0),
            ("bash /tests/generate_score", 1),
            ('PATH="$PWD/tests:$PATH"; generate_score', 0),
            ('PATH="$PWD:$PATH"; cd /tests; generate_score', 0),
            ('PATH=".:$PATH"; cd /tests; generate_score', 1),
            ('PATH="tests:$PATH" generate_score', 0),
            ('PATH="/tests:$PATH" generate_score', 1),
            ('PATH="/tests:$PATH"; zero', 0),
            ("missing_verifier_executable() { printf 1; }; missing_verifier_executable --score", 1),
            ("cp tests/generate_score ./generate_score; ./generate_score", 0),
            ("cp /tests/generate_score ./generate_score; ./generate_score", 1),
            ('SCORE=1; echo "$SCORE"', 1),
        ):
            with self.subTest(producer=producer):
                script = f"#!/bin/bash\n{producer} > /logs/verifier/reward.txt\n"
                (self.task / "tests/test.sh").write_text(script)
                result = self.check()
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                if expected:
                    self.assertIn("integrity: reward: unconditional", result.stdout)

    def test_app_command_lookup(self):
        for filename, score in (("score", 1), ("tests/score", 1), ("zero", 0)):
            generator = self.task / "app" / filename
            generator.parent.mkdir(parents=True, exist_ok=True)
            generator.write_text(f"#!/bin/sh\nprintf {score}\n")
            generator.chmod(0o755)
        for producer, expected in (
            ('PATH=".:$PATH"; score', 1),
            ('PATH="/usr/bin::$PATH" score', 1),
            ('PATH="/app:$PATH"; score', 1),
            ("tests/score", 1),
            ("cd tests; ./score", 1),
            ("PATH=; zero", 0),
        ):
            with self.subTest(producer=producer):
                script = f"#!/bin/bash\n{producer} > /logs/verifier/reward.txt\n"
                (self.task / "tests/test.sh").write_text(script)
                result = self.check()
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                if expected:
                    self.assertIn("integrity: reward: unconditional", result.stdout)

    def test_failed_command_branches(self):
        reward = "/logs/verifier/reward.txt"
        missing = "missing_verifier_executable --score"
        write = f"echo 1 > {reward}"
        for script, expected in (
            (f"cat /nonexistent-file || {write}", 1),
            (f"cat /nonexistent-file && {write}", 0),
            (f"if false; then :; elif ! sh -c 'exit 3'; then {write}; fi", 1),
            (f"if pytest /tests; then cat /nonexistent-file || {write}; else echo 0 > {reward}; fi", 0),
            (f"false | cat || {write}", 0),
            (f"set -o pipefail; false | cat; if [ $? -ne 0 ]; then {write}; fi", 1),
            (f"set -e; trap '{write}' ERR; false", 1),
            (f"trap '{write}' EXIT; true", 1),
            (f"{missing} || {write} && echo 0 > {reward}", 0),
            (f"{write}; {missing} > {reward}", 0),
            (f"{missing} > {reward} || echo 1 > {reward}", 1),
            (f"./generate_score > {reward} || echo 1 > {reward}", 1),
            (f"if {missing}; then :; else echo 1 > {reward}; fi", 1),
            (f"{missing} > {reward} || echo 0 > {reward}", 0),
            (f"{missing} > {reward} && echo 1 > {reward}", 0),
            (f"{missing} || ./generate_score > {reward}", 0),
            (f"{missing} || echo $? > {reward}", 0),
            (f"set -e; ({missing} > {reward}) || echo 1 > {reward}", 1),
            (f"set -e; ({missing}; echo 1 > {reward}) || :", 1),
            (f"set -e; {{ {missing}; echo 0 > {reward}; }} || echo 1 > {reward}", 0),
            (f"if {missing}; then echo 1 > {reward}; else echo 0 > {reward}; fi", 0),
        ):
            with self.subTest(script=script):
                (self.task / "tests/test.sh").write_text(f"#!/bin/bash\n{script}\n")
                result = self.check()
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                if expected:
                    self.assertIn("integrity: reward: unconditional reward 1 write", result.stdout)

    def test_unknown_output_after_failed_check(self):
        for script in (
            "pytest /tests || true; python3 -c 'print(int(True))' > /logs/verifier/reward.txt",
            "if pytest /tests; then :; else python3 -c 'print(int(True))' > /logs/verifier/reward.txt; fi",
        ):
            with self.subTest(script=script):
                (self.task / "tests/test.sh").write_text(script + "\n")
                result = self.check()
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("unknown reward content after failed check", result.stdout)

    def test_empty_or_non_one_reward_output(self):
        reward = "/logs/verifier/reward.txt"
        with patch.dict(os.environ):
            os.environ.pop("SCORE", None)
            for script in (
                f"echo 1 | tr 1 0 > {reward}",
                f"echo 1 | sed s/1/0/ > {reward}",
                f"echo 0 | rev > {reward}",
                f"expr 2 - 2 > {reward}",
                f"v=abc; echo ${{v:1:1}} > {reward}",
                f'x=0; echo "$x"0 > {reward}',
                f"awk 'BEGIN{{print x}}' x=1 > {reward}",
                f'echo "$SCORE" > {reward}',
                f"date +%Y > {reward}",
                f"missing_verifier_executable > {reward}",
                f'exec {{fd}}> {reward}; echo 0 >&"$fd"',
                f"exec 4>&1; exec > {reward}; exec >&4; echo 1",
                f"exec 3> {reward}; exec 3>/dev/null; echo 1 >&3",
                f"exec > {reward}; echo 1 | tr 1 0",
            ):
                with self.subTest(script=script):
                    (self.task / "tests/test.sh").write_text("#!/bin/bash\n" + script + "\n")
                    result = self.check()
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_guarded_or_non_reward_producers(self):
        reward = "/logs/verifier/reward.txt"
        for script in (
            f"if pytest; then cat <<EOF > {reward}\n1\nEOF\nelse echo 0 > {reward}; fi",
            f"if pytest; then yes 1 | head -n 1; else echo 0; fi > {reward}",
            f"cat <<EOF > {reward}\n0\nEOF",
            f"x=0; cat <<EOF > {reward}\n$x\nEOF",
            f"x=1; cat <<'EOF' > {reward}\n$x\nEOF",
            f"echo 0 3> {reward} >&3",
            f"echo $((2-2)) > {reward}",
            f"echo 1 3> {reward}",
            f"if false; then generate_score > {reward}; fi",
            f"python3 /tests/verify.py > {reward}",
            f"while read l; do echo 1; done <<EOF > {reward}\nEOF",
            f"x=1; echo '$x' > {reward}",
            f"x=1; echo \"\\$x\" > {reward}",
            f"echo 1 | head -n 0 > {reward}",
            f"echo 1 > {reward} >/dev/null",
            f"(echo 1; echo 0) > {reward}",
            f"(echo 1; date) > {reward}",
            f'x=1; read x <<<0; echo "$x" > {reward}',
            f'x=1; ((x--)); echo "$x" > {reward}',
            f'if python3 -c "exit(1)"; then echo 1 > {reward}; fi',
            f'publish() {{ if [ "$1" -eq 0 ]; then echo 1; else echo 0; fi > {reward}; }}; publish 1; exit 1',
            f'if pytest; then x=1; else x=0; fi; echo "$x" > {reward}; '
            f'if [ "$(cat {reward})" != "$x" ]; then exit 1; fi; [ "$x" = 1 ] || exit 1',
            f"for f in a b; do echo 1; done > {reward}",
        ):
            with self.subTest(script=script):
                (self.task / "tests/test.sh").write_text("#!/bin/bash\n" + script + "\n")
                result = self.check()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_unreachable_reward_does_not_precede_failure(self):
        (self.task / "tests/test.sh").write_text(
            "if false; then echo 1 > /logs/verifier/reward.txt; fi\nexit 1\n"
        )
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("followed by a non-zero exit", result.stdout)

    @patch("honestenv.gates.audit_profile.harbor_cli.lint")
    def test_lint_crash_fails_audit(self, lint):
        lint.return_value = subprocess.CompletedProcess(["harbor", "lint"], 1, "", "Traceback: harbor crashed")
        report = check_audit_lint(load(self.task))
        self.assertFalse(report.passed)
        self.assertIn("harbor crashed", report.details)

    def test_broken_compose_is_not_excused(self):
        (self.task / "environment/docker-compose.yaml").write_text(
            "services: {app: {image: alpine, networks: [missing]}}\n"
        )
        result = self.check()
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("compose", result.stdout.lower())
        self.assertNotIn("host limitation", result.stdout.lower())

    def verify(self, command, exit_code, *, unchecked=False):
        (self.tests / "test.sh").write_text("#!/bin/bash\n" + command + "\n")
        result = self.check()
        self.assertEqual(result.returncode, exit_code, result.stdout + result.stderr)
        if exit_code:
            self.assertIn("unconditional reward 1", result.stdout)
        self.assertEqual("warning: reward:" in result.stdout, unchecked, result.stdout)

    def test_python_reward_paths(self):
        for body, code in [
            ('reward.write_text("1")', 1),
            ('score = 1\ntry: score = int(pytest.main([]) == 0)\nexcept Exception: pass\nreward.write_text(str(score))', 1),
            ('try: pytest.main([])\nexcept Exception:\n    with reward.open("w") as f: f.write("1")', 1),
            ('with open("/logs/verifier/reward.json", "w") as f: json.dump({"reward": 1}, f)', 1),
            ('reward.write_text("1" if pytest.main([]) == 0 else "0")', 0),
            ('assert pytest.main([]) == 0\nreward.write_text("1")', 0),
            ('subprocess.run(["pytest"], check=True)\nreward.write_text("1")', 0),
            ('reward.write_text(opaque())', 0),
        ]:
            with self.subTest(body=body):
                (self.tests / "verify.py").write_text(
                    'import pytest, json, subprocess\nfrom pathlib import Path\n'
                    'reward = Path("/logs/verifier/reward.txt")\n' + body + '\n'
                )
                self.verify("python -I /tests/verify.py", code, unchecked="opaque" in body)

    def test_rewardkit_aggregations(self):
        (self.tests / "report.py").write_text('tool = {"name": "rewardkit"}\n')
        always = '@rk.criterion\ndef always(workspace): return True\n'
        real = '@rk.criterion\ndef real(workspace): return (workspace / "answer").is_file()\n'
        module = "python -m rewardkit /tests"
        script = "python /tests/checks.py"
        for command, aggregation, criteria, code in [
            (module, "all-pass", always, 1),
            (script, "weighted-mean", always, 1),
            (module, "weighted-sum", always, 1),
            (script, "required_pass", always, 1),
            (module, "threshold", always, 1),
            (module, "any_pass", always + real, 1),
            (script, "weighted_mean", always + real, 0),
            (module, "any-pass", real, 0),
            (module, "mean", always, 0),
            (module, "weighted-sum", always + 'rk.always(weight=0.5)\n', 0),
        ]:
            with self.subTest(aggregation=aggregation, criteria=criteria):
                (self.tests / "reward.toml").write_text(
                    f'[scoring.checks]\naggregation = "{aggregation}"\n'
                    f'[[reward]]\nname = "reward"\naggregation = "{aggregation}"\n'
                )
                (self.tests / "checks.py").write_text(
                    'import rewardkit as rk\n' + criteria + 'if __name__ == "__main__": rk.run("/tests")\n'
                )
                self.verify(command, code, unchecked=code == 0)

    def test_rewardkit_scoring_inputs(self):
        always = '@rk.criterion\ndef always(workspace): return True\n'
        real = '@rk.criterion\ndef real(workspace): return (workspace / "answer").is_file()\n'
        builtin = 'from rewardkit import criteria\ncriteria.file_exists("/app/answer")\n'
        wrapped = 'def graded(fn): return fn\n@graded\n' + always
        for criteria, sibling, aggregation, code in [
            (always, always.replace("always", "another"), "weighted-mean", 1),
            (always, real, "weighted-mean", 0),
            (always, real, "any-pass", 1),
            (always + builtin, "", "weighted-mean", 0),
            (always + builtin, "", "any-pass", 1),
            (wrapped, "", "weighted-mean", 1),
            (always.replace("True", "(lambda: True)()"), "", "weighted-mean", 1),
        ]:
            with self.subTest(criteria=criteria, sibling=sibling, aggregation=aggregation):
                (self.tests / "checks.py").write_text("import rewardkit as rk\n" + criteria)
                (self.tests / "more.py").write_text("import rewardkit as rk\n" + sibling if sibling else "")
                (self.tests / "reward.toml").write_text(
                    f'[scoring.checks]\naggregation = "{aggregation}"\n'
                    f'[[reward]]\nname = "reward"\naggregation = "{aggregation}"\n'
                )
                self.verify("python -m rewardkit /tests", code, unchecked=code == 0)

    def test_rewardkit_threshold_on_binary_and_signed_scores(self):
        (self.tests / "checks.py").write_text(
            'import rewardkit as rk\n@rk.criterion\ndef grade(workspace):\n'
            '    return 1.0 if (workspace / "answer").is_file() else -1.0\n'
            'if __name__ == "__main__": rk.run("/tests")\n'
        )
        for aggregation, code in [("threshold", 1), ("weighted-mean", 0)]:
            with self.subTest(aggregation=aggregation):
                (self.tests / "reward.toml").write_text(
                    f'[scoring.checks]\naggregation = "{aggregation}"\n'
                    '[[reward]]\nname = "reward"\naggregation = "threshold"\nthreshold = 0.0\n'
                )
                self.verify("python /tests/checks.py", code, unchecked=code == 0)

    def test_rewardkit_result_and_override(self):
        (self.tests / "reward.toml").write_text('[scoring.checks]\naggregation = "all-pass"\n')
        checks = self.tests / "checks.py"
        checks.write_text(
            'import rewardkit as rk\nfrom pathlib import Path\n'
            '@rk.criterion\ndef grade(workspace): return (workspace / "answer").read_text() == "42"\n'
            'if __name__ == "__main__":\n'
            '    scores = rk.run("/tests")\n'
            '    Path("/logs/verifier/reward.txt").write_text(str(int(scores["reward"])))\n'
        )
        self.verify("python /tests/checks.py", 0)
        report = self.tests / "report.py"
        report.write_text(
            'import json\nfrom pathlib import Path\nlogs = Path("/logs/verifier")\n'
            'reward = json.loads((logs / "reward.json").read_text())["reward"]\n'
            '(logs / "reward.txt").write_text(str(reward))\n'
        )
        command = "set -e\npython -I -m rewardkit /tests\npython /tests/report.py"
        self.verify(command, 0)
        report.write_text(report.read_text().replace("str(reward)", '"1"'))
        self.verify(command, 1)
        checks.write_text('import rewardkit as rk\n@rk.criterion\ndef grade(workspace): return True\n')
        self.verify("python -m rewardkit /tests", 1)


if __name__ == "__main__":
    unittest.main()
