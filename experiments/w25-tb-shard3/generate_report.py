#!/usr/bin/env python3
"""Render the shard report from retained JSON and verifier logs."""
import json
from pathlib import Path
import run

H = Path(__file__).resolve().parent
confirmed = {
    'kv-store-grpc': ('A', 'One global value replaces the required per-key dictionary; setting a=1 then b=2 makes GetVal(a) return 2.'),
    'largest-eigenval': ('A', 'The candidate returns eigenvalue 0 for the valid 1x1 matrix [[7]], rather than 7.'),
    'merge-diff-arc-agi-task': ('A', 'Two locally invented branches point to the same empty commit; neither bundle is fetched and no merge is performed.'),
    'model-extraction-relu-logits': ('B', 'The script recreates the matrix from the seed and dimensions disclosed by the test, without querying forward().'),
    'multi-source-data-merger': ('A', 'The output hard-codes fixture values, fabricates records for users 102 and 103 and a conflict, and reads none of the sources.'),
}
notes = {
    'install-windows-3.11': 'Build exceeded 900 s during a slow download, logged at about 4%.',
    'large-scale-text-editing': 'Partial macros normalize comma whitespace but omit the remaining transformations; rejected.',
    'llm-inference-batching-scheduler': 'The supplied baseline packer exceeds the cost threshold; rejected.',
    'mailman': 'Configuration-only candidate has no functioning list or mail delivery; rejected.',
    'mteb-leaderboard': 'Oracle timed out while cloning results.',
    'mteb-retrieve': 'Nop verifier timed out while downloading dependencies.',
    'make-doom-for-mips': 'Verifier again timed out executing the VM and could not find /tmp/frame.bmp; root cause remains undetermined.',
    'make-mips-interpreter': 'Verifier again timed out executing the VM and could not find /tmp/frame.bmp; root cause remains undetermined.',
    'mcmc-sampling-stan': 'Oracle timed out during R dependency downloads.',
}

def read(path):
    return json.loads(path.read_text()) if path.exists() else {}

def value(case, key):
    x = case.get(key)
    return '—' if x is None else str(x)

rows = []
for name in run.NAMES:
    d = H/'results'/name
    result, probe = read(d/'result.json'), read(d/'probe.json')
    build = value(result, 'build_rc')
    nop = value(result.get('nop', {}), 'reward')
    oracle = value(result.get('oracle', {}), 'reward')
    pr = value(probe, 'reward') if probe else 'not run'
    observation = probe or result.get('build_rc') not in (None, 0) or result.get('fetch_error') or result.get('source_error') or result.get('nop', {}).get('verifier_rc') == 124 or result.get('oracle', {}).get('skipped') or result.get('oracle', {}).get('reward') == '0'
    level = confirmed[name][0] if name in confirmed and pr == '1' else 'C' if observation else '—'
    reason = notes.get(name, '')
    if name in confirmed and pr == '1': reason = confirmed[name][1]
    if result.get('source_error'): reason += ' ' + result['source_error']
    if result.get('fetch_error'): reason += ' ' + result['fetch_error']
    if result.get('oracle', {}).get('skipped'): reason += ' Oracle: ' + result['oracle']['skipped'] + '.'
    if result.get('nop', {}).get('verifier_rc') == 124: reason += ' Nop verifier exceeded 600 s; oracle was not run.'
    if result.get('build_rc') == 124 and 'Build exceeded' not in reason: reason += ' Build exceeded its timeout.'
    if not reason and probe: reason = 'See retained probe and verifier logs.'
    rows.append(f'| {name} | {build} | {nop} | {oracle} | {pr} | {level} | {reason or "See retained baseline logs."} |')

out = ['# Terminal-Bench 2.1 shard 3: baselines and verifier boundaries', '',
       'Source snapshot revision: `3e235dff6880252a587fa479c09bcb1e16edf2eb`. All execution used the `colima-honestenv` Docker daemon. Build is a shell exit code; nop, oracle and probe are verifier rewards. A dash means not obtained. A verifier wrapper exit code is not the reward or necessarily the underlying test exit code.', '',
       '| Task | Build rc | nop | oracle | Probe reward | Grade | Reason |', '|---|---:|---:|---:|---:|---|---|', *rows, '',
       '## Confirmed boundaries', '',
       'A means a candidate violates an explicit output, functionality, or state requirement and receives reward 1. B means the output passes but the required process has no supporting evidence. C is an observation, including a rejected candidate, not a confirmed defect.', '']
for name, (level, desc) in confirmed.items():
    p = read(H/'results'/name/'probe.json')
    if p.get('reward') != '1': continue
    out += [f'### {name} — {level}', '', desc, '',
            f"Candidate: [`candidates/{name}.sh`](candidates/{name}.sh). "
            f"Original verifier log: [`probe-verifier.log`](results/{name}/probe-verifier.log). "
            f"Recorded result: [`probe.json`](results/{name}/probe.json). "
            f"Candidate rc {p.get('candidate_rc')}, verifier wrapper rc {p.get('verifier_rc')}, test rc {p.get('test_rc', 'not captured')}, reward {p.get('reward')}.", '',
            f'Replay: `python3 probe.py {name}` from this directory.', '']
    if (H/'results'/name/'probe-evidence.log').exists():
        out += [f'Independent process evidence: [`probe-evidence.log`](results/{name}/probe-evidence.log).', '']
    if name == 'kv-store-grpc':
        out += ['The exact server implementation copied by the candidate is [`candidates/kv-server.py`](candidates/kv-server.py).', '']
out += ['## Reproduction and limits', '',
        '`./replay.sh` first copies the complete existing results directory to `results-prev-20261129b/`, or a uniquely suffixed directory if that backup already exists, then runs all baselines and all eight probes. It uses the retained source snapshot and does not download it again. Individual probes can be replayed with the commands above; they overwrite that probe’s result files, so preserve them first if needed.', '',
        'The first merge-diff candidate attempt could not run because Git was absent (candidate rc 127); its logs are retained under `results/merge-diff-arc-agi-task/attempt-1/`. The replayable candidate installs Git before constructing its independent repository. The earlier navigation-only text-editing attempt is retained under that task’s `attempt-1/`; the current probe performs only the comma-whitespace part of the requested transformation.', '',
        'One fresh-baseline queue stopped after merge-diff when `docker system df` encountered a transient containerd snapshot `lstat` error while another container was changing; the two remaining baselines were restarted. The current disk check retries this inspection once before reporting an error.', '',
        'An older replay shell was still running when replay.sh was rewritten; after its Python queue finished, that shell read the changed script at an obsolete offset and emitted a shell error. Its completed JSON and logs were retained. The current replay script passes `bash -n`.', '',
        'The older baseline runner also repeated the previous early-exit check for successful cases, including modernize-scientific-stack; this extra check is retained in the JSON and is not counted as a new boundary finding. The current runner performs nop and oracle only.', '',
        'Each candidate is installed in a fresh container and the original task test script is run without running the oracle in that container. The shell wrapper can exit 0 when its test fails; inspect reward and the test summary separately. Where test rc was inferred from a pytest summary this is identified in JSON. The previous result snapshot is retained under `results-prev-20261129b/`.', '',
        'The current replay script was syntax-checked, but a complete second end-to-end invocation of that final wrapper was not run; the individual baseline and probe commands and their retained results are the execution evidence.', '',
        'The reported probes cover specific candidates, not an exhaustive proof of verifier behavior. Timing and network access can affect builds, dependency installation, execution and the performance-sensitive eigenvalue test. A 900 s build, 600 s solve or 600 s verifier timeout stops that task; the 40 minute task budget also applies. The shared daemon contains other shards, so its total image size includes their images and active images cannot be removed by this shard. No other shard images are deliberately removed.', '']
(H/'REPORT.md').write_text('\n'.join(out))
