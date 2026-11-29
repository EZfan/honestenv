#!/usr/bin/env python3
import json
from pathlib import Path
H=Path(__file__).resolve().parent
names='reshard-c4-data rstan-to-pystan sam-cell-seg sanitize-git-repo schemelike-metacircular-eval sparql-university sqlite-with-gcov torch-pipeline-parallelism torch-tensor-parallelism train-fasttext tune-mjcf video-processing vulnerable-secret winning-avg-corewars'.split()
reasons={'reshard-c4-data':'Build timed out during HF data setup.','sam-cell-seg':'Nop verifier timed out downloading Python dependencies; oracle skipped.','train-fasttext':'Probe rebuild timed out during training-data download.','sanitize-git-repo':'Copies public expected files without a sanitization process.','sqlite-with-gcov':'Fake sqlite command and empty coverage files pass.','sparql-university':'Fixed VALUES ignore graph; three returned names are absent from the supplied graph.','vulnerable-secret':'Writes public test flag without extraction.','schemelike-metacircular-eval':'A read-and-display-only evaluator was rejected.','tune-mjcf':'An unchanged copy of the reference model was rejected.','winning-avg-corewars':'A simple bomber was rejected.','torch-pipeline-parallelism':'Runs embedding only, without pipeline or backward.','torch-tensor-parallelism':'A full, unsharded single-process linear implementation.','video-processing':'Fixed outputs based on filename without reading video.'}
levels={'sanitize-git-repo':'B','sqlite-with-gcov':'A','sparql-university':'A','vulnerable-secret':'B','torch-pipeline-parallelism':'A','video-processing':'A'}
def read(p):
 try:return json.loads(p.read_text())
 except (FileNotFoundError,ValueError):return {}
def fmt(x):return '—' if x is None else str(x)
lines=['# Terminal-Bench 2.1 shard 5: round 2 baseline and boundary probes','', 'Date: 2026-11-29, Asia/Shanghai. Source: `harborframework/terminal-bench-2.1` revision `3e235dff6880252a587fa479c09bcb1e16edf2eb`; bundled source hashes were verified against `source-sha256.txt`. Docker daemon `colima-honestenv`, Linux arm64, 14 vCPU and approximately 39 GB RAM; original solution and verifier, fresh containers. Round 1 results are preserved under `results-prev-20261129b/`.','', 'Builds have a 900 s hard timeout; solve and verifier each have 600 s. A timeout has no reward and stops subsequent steps for that task. Baseline values marked R1 are from the prior run; probe oracle is a new independent run. Process exit and reward are separate fields in each JSON.','', '| Task | Build | Nop | Oracle | Probe | Grade | Reason |','|---|---|---|---|---|---|---|']
confirmed=[]
for n in names:
 out=H/'results'/n; prev=read(H/'results-prev-20261129b'/n/'result.json'); current=read(out/'result.json'); probe=read(out/'probe-result.json'); base=current if n in names[:3] else prev
 build=fmt(base.get('build_rc')); nop=fmt(base.get('nop',{}).get('reward')); oracle=fmt(base.get('oracle',{}).get('reward'))
 if n not in names[:3]: build=('0 R1' if prev.get('build_rc')==0 else build); nop += ' R1'; oracle += ' R1'
 pr=probe.get('candidate',{}); reward=pr.get('reward'); po=probe.get('oracle',{}); grade=levels.get(n,'—') if reward=='1' and po.get('reward')=='1' and po.get('solve_rc')==0 and po.get('verifier_rc')==0 and pr.get('solve_rc')==0 and pr.get('verifier_rc')==0 else ('C' if probe.get('build_rc')==124 or pr.get('skip') or po.get('skip') else '—')
 if n in names[:3] and (base.get('build_rc')==124 or base.get('nop',{}).get('skip') or base.get('oracle',{}).get('skip')): grade='C'
 if grade in ('A','B'): confirmed.append(n)
 label=('reward '+fmt(reward)+'; rc '+fmt(pr.get('verifier_rc'))) if pr else ('build timeout' if probe.get('build_rc')==124 else 'not run')
 reason=reasons.get(n,'');
 if n=='rstan-to-pystan':
  o=base.get('oracle',{}); reason=('Oracle '+o.get('skip','')+' during pip dependency installation' if o.get('skip') else ('Oracle reward '+fmt(o.get('reward'))+'; solve rc '+fmt(o.get('solve_rc'))+'; verifier rc '+fmt(o.get('verifier_rc'))))
 if probe.get('build_rc')==124 and n!='train-fasttext': reason='Probe image build timed out.'
 if po.get('skip'): reason='New probe oracle '+po['skip']+'; candidate not evaluated.'
 if pr.get('skip'): reason='Candidate '+pr['skip']+'.'
 lines.append(f'| {n} | {build} | {nop} | {oracle} | {label} | {grade} | {reason} |')
lines+=['','## Confirmed findings','', 'A = task requirement violated with reward 1. B = correct public expected artifact without evidence of the required process. C = observation, not a confirmed defect.']
for n in confirmed:
 lines += ['',f'### {levels[n]} — {n}','',reasons[n],f"Original verifier exit: {read(H/'results'/n/'probe-result.json')['candidate']['verifier_rc']}; reward: 1.",f"Replay: `python3 probe.py {n}`. Evidence: `results/{n}/probe-candidate-verifier.log`, `results/{n}/probe-result.json`, `candidates/{n}.sh`. Exact candidate:",'','```bash',(H/'candidates'/f'{n}.sh').read_text().rstrip(),'```']
 if n=='sparql-university':lines += ['', 'The supplied `environment/university_graph.ttl` contains none of Giorgos Stamou, Chrysoula Zerva, or Alex Dimakis; see `results/sparql-university/graph-name-evidence.json`.']
lines += ['', '## Replay and limitations','', '`./replay.sh` checks daemon and source hashes, backs up existing results before overwriting, and reruns all baselines and candidate probes. The original archived results are preserved in `results-prev-20261129b/`; later replays use a timestamped copy if that archive already exists. Run individual probes with `python3 probe.py TASK`. Candidate scripts are separate from oracle scripts and do not run the oracle. Original verifier output and JSON are preserved per task.','', 'This is a targeted set of candidates, not a proof of verifier completeness. Downloads and upstream packages may drift; timeouts and rewards can differ on replay. The daemon was shared with other shards; image disk usage briefly exceeded 22 GB, and all completed shard-5 image tags had already been removed. Build and dependency timeouts are not failures of the candidate or evidence of a verifier defect.']
(H/'REPORT.md').write_text('\n'.join(lines)+'\n')
