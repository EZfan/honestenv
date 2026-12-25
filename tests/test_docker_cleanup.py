import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from honestenv.docker_cleanup import (
    cleanup_compose_project,
    cleanup_trial_resources,
    compose_project_name,
)


def _project_from_filter_arg(filter_arg: str) -> str:
    return filter_arg.rsplit("=", 1)[-1]


class DockerCleanupTests(unittest.TestCase):
    def test_compose_project_matches_harbor_session(self):
        self.assertEqual(compose_project_name("trial-1"), "trial-1__env")

    @patch("honestenv.docker_cleanup._run_docker")
    def test_unrelated_containers_are_not_removed(self, run_docker):
        calls = []

        def side_effect(args, timeout):
            calls.append(args)
            if args[:3] == ["ps", "-aq", "--filter"]:
                return subprocess.CompletedProcess(args, 0, "scoped-id\n", ""), None
            if args[:3] == ["network", "ls", "-q"]:
                return subprocess.CompletedProcess(args, 0, "", ""), None
            if args[:2] == ["rm", "-f"]:
                self.assertEqual(args[2:], ["scoped-id"])
                return subprocess.CompletedProcess(args, 0, "", ""), None
            if args[0] == "ps":
                raise AssertionError(f"unscoped docker ps: {args}")
            return subprocess.CompletedProcess(args, 0, "", ""), None

        run_docker.side_effect = side_effect
        jobs = Path("/tmp/honestenv-jobs")
        with patch("honestenv.docker_cleanup.trial_names_in_jobs", return_value=["scoped-trial"]):
            with patch(
                "honestenv.docker_cleanup.compose_project_name",
                return_value="scoped-project",
            ):
                ok, message = cleanup_trial_resources(jobs)
        self.assertTrue(ok)
        self.assertEqual(message, "")
        self.assertTrue(
            any(
                args[:3] == ["ps", "-aq", "--filter"]
                and "label=com.docker.compose.project=scoped-project" in args[3]
                for args in calls
            )
        )

    @patch("honestenv.docker_cleanup._run_docker")
    def test_concurrent_workers_only_remove_matching_project(self, run_docker):
        removed = []

        def side_effect(args, timeout):
            if args[:3] == ["ps", "-aq", "--filter"]:
                project = _project_from_filter_arg(args[3])
                if project == "worker-a__env":
                    return subprocess.CompletedProcess(args, 0, "cid-a\n", ""), None
                return subprocess.CompletedProcess(args, 0, "", ""), None
            if args[:3] == ["network", "ls", "-q"]:
                return subprocess.CompletedProcess(args, 0, "", ""), None
            if args[:2] == ["rm", "-f"]:
                removed.extend(args[2:])
                return subprocess.CompletedProcess(args, 0, "", ""), None
            return subprocess.CompletedProcess(args, 0, "", ""), None

        run_docker.side_effect = side_effect
        with patch("honestenv.docker_cleanup.trial_names_in_jobs", return_value=["worker-a"]):
            ok, _ = cleanup_trial_resources(Path("/tmp/jobs-a"))
        self.assertTrue(ok)
        self.assertEqual(removed, ["cid-a"])
        removed.clear()
        with patch("honestenv.docker_cleanup.trial_names_in_jobs", return_value=["worker-b"]):
            ok, _ = cleanup_trial_resources(Path("/tmp/jobs-b"))
        self.assertTrue(ok)
        self.assertEqual(removed, [])

    @patch("honestenv.docker_cleanup._run_docker")
    def test_list_failure_deletes_nothing(self, run_docker):
        run_docker.return_value = (None, "daemon down")
        ok, message = cleanup_compose_project("trial__env")
        self.assertFalse(ok)
        self.assertIn("daemon down", message)
        self.assertEqual(run_docker.call_count, 1)

    @patch("honestenv.docker_cleanup._run_docker")
    def test_cleanup_removes_networks_for_project(self, run_docker):
        calls = []

        def side_effect(args, timeout):
            calls.append(args)
            if args[:3] == ["ps", "-aq", "--filter"]:
                return subprocess.CompletedProcess(args, 0, "", ""), None
            if args[:3] == ["network", "ls", "-q"]:
                return subprocess.CompletedProcess(args, 0, "net1\n", ""), None
            if args[:2] == ["network", "rm"]:
                return subprocess.CompletedProcess(args, 0, "", ""), None
            if args[:2] == ["rm", "-f"]:
                return subprocess.CompletedProcess(args, 0, "", ""), None
            return subprocess.CompletedProcess(args, 0, "", ""), None

        run_docker.side_effect = side_effect
        ok, message = cleanup_compose_project("trial__env")
        self.assertTrue(ok)
        self.assertEqual(message, "")
        self.assertIn(["network", "rm", "net1"], calls)


if __name__ == "__main__":
    unittest.main()