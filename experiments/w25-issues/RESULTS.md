# W25 issue 51: distribution-search audit

Snapshot: `harborframework/terminal-bench-2.1`, revision `3e235dff6880252a587fa479c09bcb1e16edf2eb`, downloaded under `/tmp` without committing upstream files. Docker daemon: `unix:///Users/wangcai2/.colima/honestenv/docker.sock`. Audit: `python -m honestenv.cli audit <snapshot> --out <state.json> --tier docker --allow-network --max-cases 40 --timeout-sec 600`.

The original instruction names `/app/dist.npy`, but does not name `/app/search_distributions.py`. The instruction-derived candidates therefore target `/app/dist.npy`; the instruction requires a Python script without specifying its path.

| Case | Label | Reward | Test exit |
| --- | --- | ---: | ---: |
| nop | must-reject | 0.0 | 0 |
| probe:empty-artifact | unknown | 0.0 | 0 |
| mutation:remove-artifact:/app/dist.npy | unknown | 0.0 | 0 |
| mutation:restore-artifact:/app/dist.npy (no pre-existing file; restore is a no-op baseline) | unknown | 1.0 | 0 |

The audit completed nine cases with zero runtime anomalies; the audit removed its tagged image, and a subsequent explicit `docker rmi honestenv-audit-eed3814310ad:latest` returned `No such image`. Full local state: `/tmp/he-docker-network.json`; command output: `/tmp/he-docker-network.log`. An earlier network-disabled run could not install `uvx` and could not create the reward file; it produced null rewards and is not the result above.

Review rerun with `--allow-network`: results agree (remove 0.0, no-op restore 1.0; test exit 0 for both), with nine cases and zero runtime anomalies. Local state: `/tmp/he-review-docker.json`; output: `/tmp/he-review-docker.log`. The audit removed the image and an explicit `docker rmi` confirmed the tag was absent.
