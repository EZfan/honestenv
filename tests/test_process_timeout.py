import subprocess
import time
import unittest
import uuid

from honestenv.process_timeout import run_with_timeout


class ProcessTimeoutTests(unittest.TestCase):
    def test_sigterm_ignoring_grandchild_is_killed(self):
        marker = f"honestenv-pg-timeout-{uuid.uuid4().hex}"
        argv = [
            "bash",
            "-c",
            (
                f"export HONESTENV_PG_MARKER={marker}; "
                "bash -c 'trap \"\" TERM; while true; do sleep 1; done' & "
                "wait"
            ),
        ]
        _, error = run_with_timeout(argv, timeout=0.3, grace=0.3)
        self.assertIsInstance(error, subprocess.TimeoutExpired)
        time.sleep(0.2)
        lingering = subprocess.run(
            ["pgrep", "-f", marker],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(lingering.returncode, 1)
        self.assertEqual(lingering.stdout.strip(), "")


if __name__ == "__main__":
    unittest.main()