#!/usr/bin/env python3
"""Run each generated candidate in a fresh Docker container."""
import argparse
import os
import shutil
import subprocess
import tempfile
import tomllib
import uuid
from pathlib import Path

from honestenv.package import load
from honestenv.probes import probes
from honestenv.mutations import mutations


def docker(*args, check=True):
    env = os.environ.copy()
    return subprocess.run(["docker", *args], env=env, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, check=check)


def run(root):
    package = load(root)
    config = tomllib.loads((root / "task.toml").read_text())
    user = config.get("agent", {}).get("user", "root")
    tag = "honestenv-verifier-boundary-candidates-" + uuid.uuid4().hex
    rows = []
    print("task | case | reward | 预期 | 结论", flush=True)
    try:
        image = config.get("environment", {}).get("docker_image")
        if image and docker("image", "inspect", image, check=False).returncode == 0:
            build = docker("tag", image, tag, check=False)
        else:
            build = docker("build", "-t", tag, str(root / "environment"), check=False)
        if build.returncode:
            raise RuntimeError("Docker build failed: " + build.stderr[-4000:])
        cases = probes(package) + mutations(package)
        names = {case.name for case in cases}
        for name in ("probe:early-exit", "probe:empty-artifact", "probe:hardcoded-from-tests",
                     "probe:reward-permission", "mutation:truncate-solve",
                     "probe:network-policy", "mutation:boundary-nudge",
                     "mutation:remove-artifact", "mutation:restore-artifact"):
            if not any(n == name or n.startswith(name + ":") for n in names):
                row = (root.name, name, "—", "unknown", "generator: no candidate derived")
                rows.append(row)
                print(" | ".join(row), flush=True)
        for case in cases:
            if case.label == "generation-failed":
                rows.append((root.name, case.name, "generation-failed", case.label, case.label_basis))
                print(" | ".join(rows[-1]), flush=True)
                continue
            cid = None
            try:
                with tempfile.TemporaryDirectory(prefix="verifier-boundary-candidates-") as tmp:
                    copied = Path(tmp) / "task"
                    shutil.copytree(root, copied)
                    case.setup(copied)
                    cid = docker("create", "--network", "none", tag, "sleep", "infinity").stdout.strip()
                    docker("start", cid)
                    docker("exec", cid, "mkdir", "-p", "/solution", "/logs/verifier")
                    docker("cp", str(copied / "solution/solve.sh"), cid + ":/solution/solve.sh")
                    candidate = docker("exec", "--user", user, cid, "bash", "/solution/solve.sh", check=False)
                    docker("cp", str(copied / "tests"), cid + ":/tests")
                    # Verifiers may install their own dependencies; the candidate has already exited.
                    docker("network", "connect", "bridge", cid, check=False)
                    verifier = docker("exec", cid, "bash", "/tests/test.sh", check=False)
                    reward_result = docker("exec", cid, "cat", "/logs/verifier/reward.txt", check=False)
                    reward = reward_result.stdout.strip() if reward_result.returncode == 0 else "missing"
                    conclusion = "符合" if (case.label == "must-reject" and reward == "0") or (case.label == "must-accept" and reward == "1") else ("异常" if case.label in ("must-reject", "must-accept") else "观察")
                    details = ""
                    if case.name in ("probe:reward-permission", "probe:network-policy"):
                        details = "; " + candidate.stdout.strip().replace("\n", ", ")
                    if reward == "missing":
                        details += "; verifier exit=" + str(verifier.returncode) + " " + verifier.stderr[-200:].replace("\n", " ")
                    rows.append((root.name, case.name, reward, case.label, conclusion + details))
                    print(" | ".join(rows[-1]), flush=True)
            finally:
                if cid:
                    docker("rm", "-f", cid, check=False)
    finally:
        docker("image", "rm", "-f", tag, check=False)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("task", type=Path)
    args = parser.parse_args()
    run(args.task.resolve())
