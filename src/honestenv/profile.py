"""Describe the checks in the versioned audit quality profile."""
from .freeze import digest_json

PROFILE_NAME = "honestenv-core"
PROFILE_VERSION = 2


def quality_profile():
    profile = {
        "name": PROFILE_NAME,
        "version": PROFILE_VERSION,
        "checks": {
            "static": ["schema", "lint", "baseline"],
            "docker": {
                "baseline": ["nop", "tests-precreate"],
                "probes": ["early-exit", "empty-artifact", "hardcoded-from-tests", "reward-permission", "answer-leak", "network-policy"],
                "mutations": ["truncate-solve", "remove-artifact", "restore-artifact", "boundary-nudge", "drop-order-by", "drop-having"],
            },
        },
        "labels": {
            "must-reject": "Pass when every reward is 0.",
            "must-accept": "Pass when every reward is 1.",
            "unknown": "Observe the rewards without requiring a particular judgment.",
            "generation-failed": "Record a generation failure without a candidate judgment.",
        },
        "thresholds": {
            "exit_0": "Require a complete audit; generation-failed results are allowed, and all checked results must pass or have no required judgment with no explicit failure, with zero verifier exit codes and no missing rewards.",
        },
        "exceptions": [],
        "repeats_default": 1,
    }
    return {**profile, "digest": digest_json(profile)}


def profile_identity():
    profile = quality_profile()
    return {key: profile[key] for key in ("name", "version", "digest")}
