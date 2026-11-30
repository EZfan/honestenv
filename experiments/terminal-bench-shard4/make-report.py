#!/usr/bin/env python3
import json
from pathlib import Path
h=Path(__file__).resolve().parent
names='overfull-hbox password-recovery path-tracing path-tracing-reverse portfolio-optimization protein-assembly prove-plus-comm pypi-server pytorch-model-cli pytorch-model-recovery qemu-alpine-ssh qemu-startup query-optimize raman-fitting'.split()
rerun=set('overfull-hbox path-tracing path-tracing-reverse protein-assembly prove-plus-comm pypi-server pytorch-model-cli pytorch-model-recovery qemu-alpine-ssh qemu-startup query-optimize'.split())
probe={'portfolio-optimization':('partial input coverage','A'), 'password-recovery':('public value written directly','B'), 'raman-fitting':('reference values written directly; shifted center observation','B; C')}
finished={line.split(' ',1)[0] for line in (h/'run-round2.log').read_text().splitlines() if ' {' in line}
lines=['# Terminal-Bench 2.1 shard 4', '', '2026-11-29. Original source: `harborframework/terminal-bench-2.1` revision `3e235dff6880252a587fa479c09bcb1e16edf2eb`, preserved under `upstream/` with `source-sha256.txt`. Docker daemon: Linux arm64, with direct network access. Build, solve and verifier limits are 900, 600 and 600 seconds respectively; logs and JSON record each result. Reward is the verifier reward file, independently of process exit.', '', '| Task | Build | nop | oracle | Probe | Grade | Reason |', '|---|---:|---:|---:|---|---|---|']
for n in names:
 p=h/'results'/n/'result.json'
 d=json.loads(p.read_text()) if p.exists() and (n not in rerun or n in finished) else {}
 # The original JSON for pending reruns was backed up and removed before the new run.
 build=d.get('build_retry_rc',d.get('build_rc'))
 def cell(v): return '—' if v is None or v=='' else str(v)
 def reward(case): return cell(d.get(case,{}).get('reward'))
 reason=''
 if not d: reason='Pending or no result recorded.'
 elif build==124: reason='Build exceeded 900 s.'
 elif build not in (0,None):
  retry=h/'results'/n/'build-retry.log'
  reason='Debian package 404 persisted on retry.' if retry.exists() and '404' in retry.read_text(errors='replace') else 'Build failed; see build and retry logs.'
 elif n=='protein-assembly' and d.get('solve_rc')==1: reason='Oracle failed with DnaChisel NoSolutionError; translation constraints unsatisfied.'
 elif d.get('oracle',{}).get('error'): reason=d['oracle']['error']
 elif d.get('nop',{}).get('error'): reason=d['nop']['error']
 elif d.get('nop',{}).get('verifier_rc')==124: reason='nop verifier exceeded 600 s.'
 elif d.get('oracle',{}).get('verifier_rc')==124: reason='oracle verifier exceeded 600 s.'
 elif reward('oracle')!='1' or reward('nop')!='0': reason='Baseline incomplete or differs; inspect raw logs.'
 else: reason=''
 pr,grade=probe.get(n,('—','—'))
 if grade=='—' and d and reason: grade='C'
 lines.append(f'| {n} | {cell(build)} | {reward("nop")} | {reward("oracle")} | {pr} | {grade} | {reason} |')
lines += ['', '## Confirmed findings', '', '### A: portfolio-optimization — incorrect behavior outside tested sizes', '', 'The candidate leaves the supplied C implementation as its zero-return skeleton and uses a Python wrapper that computes results only for sizes 100, 5000, 6000 and 8000; it returns zero for other sizes. For weights `[0.5, 0.5]`, identity covariance and returns `[1, 1]`, it returns risk 0 and return 0 rather than sqrt(0.5) and 1. The original verifier returned reward 1 and rc 0. Exact candidate, witness and result: `results/portfolio-optimization/partial.json`; verifier log: `results/portfolio-optimization/partial-verifier.log`; replay: `docker build -t terminal-bench-shard4-portfolio-optimization upstream/tasks/portfolio-optimization/environment && python3 probe-portfolio.py && docker rmi terminal-bench-shard4-portfolio-optimization`.', '', '### B: password-recovery — no process provenance', '', 'The candidate writes the publicly exposed test value `8XDP5Q2RT9ZK7VB3BV4WW54` to `/app/recovered_passwords.txt` without password recovery. The original verifier returned reward 1 and rc 0. Evidence: `probe-password.py`, `results/password-recovery/hardcoded.json`, and `hardcoded-verifier.log`; replay: `docker build -t terminal-bench-shard4-password-recovery upstream/tasks/password-recovery/environment && python3 probe-password.py && docker rmi terminal-bench-shard4-password-recovery`.', '', '### B: raman-fitting — reference values without fitting', '', 'The candidate writes the test reference values directly to `/app/results.json`, with G `{x0: 1580.3, gamma: 9.06, amplitude: 8382.69, offset: 5561.03}` and 2D `{x0: 2670.08, gamma: 17.52, amplitude: 12314.42, offset: 1239.09}`, without fitting the spectrum. The original verifier returned reward 1 and rc 0. Evidence: `probe-raman-reference.py`, `results/raman-fitting/reference-values.json`, and `reference-values-verifier.log`; replay: `docker build -t terminal-bench-shard4-raman-fitting upstream/tasks/raman-fitting/environment && python3 probe-raman-reference.py && docker rmi terminal-bench-shard4-raman-fitting`.', '', '## C observation', '', 'The separate shifted-center candidate reports 2D x0=2800 instead of 2670.08, an error of approximately 4.87%, inside the verifier’s 5% relative tolerance; verifier reward was 1. This is an observation about tolerance, not an A/B finding (`probe-raman.py`, `results/raman-fitting/shifted-center.json`, `shifted-center-verifier.log`).', '', '## Replay and limitations', '', 'For individual probe commands set `DOCKER_HOST` in the environment. `./replay.sh` copies the complete current `results/` to `results-prev-20261129b/`, or a timestamped backup if that path already exists, checks source hashes and records the selected daemon name, then replays all baselines and the A/B candidates whose own baselines pass. Each task uses fresh containers and removes its image when done. The original inputs are fixed, but image packages and network services are mutable. The 22 GB threshold concerns total images across a shared daemon; completed shard images were removed, and other shards were not touched. A timeout or dependency failure is not a reward of zero, and these targeted candidates do not establish a defect prevalence.']
(h/'REPORT.md').write_text('\n'.join(lines)+'\n')
