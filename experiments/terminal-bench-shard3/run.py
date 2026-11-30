#!/usr/bin/env python3
import hashlib, json, os, pathlib, subprocess, sys, time, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
REV = '3e235dff6880252a587fa479c09bcb1e16edf2eb'
BASE = 'https://huggingface.co/datasets/harborframework/terminal-bench-2.1/resolve/' + REV + '/'
API = 'https://huggingface.co/api/datasets/harborframework/terminal-bench-2.1/tree/' + REV + '/tasks/'
NAMES = 'install-windows-3.11 kv-store-grpc large-scale-text-editing largest-eigenval llm-inference-batching-scheduler mailman make-doom-for-mips make-mips-interpreter mcmc-sampling-stan merge-diff-arc-agi-task model-extraction-relu-logits modernize-scientific-stack mteb-leaderboard mteb-retrieve multi-source-data-merger'.split()

def run(args, log, timeout=600):
    try:
        p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        log.write_bytes(p.stdout)
        return p.returncode
    except subprocess.TimeoutExpired as e:
        log.write_bytes((e.stdout or b'') + ('\nTIMEOUT %s seconds\n' % timeout).encode())
        return 124

def fetch(name):
    req = urllib.request.Request(API + name + '?recursive=true&expand=false&limit=1000', headers={'User-Agent':'terminal-bench-shard3'})
    with urllib.request.urlopen(req, timeout=60) as f: entries = json.load(f)
    for e in entries:
        if e['type'] != 'file': continue
        path = e['path']; target = HERE / 'upstream' / path
        if target.exists(): continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(BASE + path, timeout=120) as f: target.write_bytes(f.read())

def clean_completed_images_if_needed():
    for attempt in range(2):
        p = subprocess.run(['docker','system','df','--format','{{json .}}'],text=True,capture_output=True,timeout=30)
        if p.returncode == 0: break
        time.sleep(2)
    if p.returncode != 0:
        raise RuntimeError('cannot inspect Docker image usage: ' + p.stderr)
    lines = p.stdout.splitlines()
    for line in lines:
        row = json.loads(line)
        if row.get('Type') != 'Images': continue
        size = row['Size'].strip().upper()
        if size.endswith('GB') and float(size[:-2].strip()) > 22:
            tags = subprocess.check_output(['docker','images','--format','{{.Repository}}'],text=True,timeout=30).splitlines()
            for tag in tags:
                if tag.startswith('terminal-bench-shard3-'):
                    used = subprocess.check_output(['docker','ps','-aq','--filter','ancestor='+tag],text=True,timeout=30).strip()
                    if not used:
                        subprocess.run(['docker','image','rm',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)

def task(name):
    started = time.monotonic()
    clean_completed_images_if_needed()
    out = HERE / 'results' / name; out.mkdir(parents=True, exist_ok=True)
    result = {'task':name}; d = HERE / 'upstream' / 'tasks' / name
    if not all((d / p).exists() for p in ('environment/Dockerfile', 'solution/solve.sh', 'tests/test.sh')):
        result['source_error'] = 'local snapshot incomplete; download forbidden'; save(out, result); return
    tag = 'terminal-bench-shard3-' + name
    result['build_rc'] = run(['docker','build','-t',tag,str(d/'environment')],out/'build.log',900)
    if result['build_rc'] not in (0, 124):
        log = (out/'build.log').read_text(errors='replace').lower()
        if any(x in log for x in ('temporary failure', 'connection reset', 'network is unreachable', 'connection timed out', 'failed to fetch', 'could not resolve')):
            (out/'build-first-attempt.log').write_bytes((out/'build.log').read_bytes())
            result['build_retry_rc'] = run(['docker','build','-t',tag,str(d/'environment')],out/'build.log',min(900, max(1, int(2400 - (time.monotonic()-started)))))
            result['build_rc'] = result['build_retry_rc']
    if result['build_rc'] != 0:
        subprocess.run(['docker','image','rm',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
        save(out,result); return
    for case in ('nop','oracle'):
        if time.monotonic() - started >= 2400:
            result['budget_exhausted'] = True
            break
        cid = ''
        try:
            cid = subprocess.check_output(['docker','create','--workdir','/app','--entrypoint','/bin/bash',tag,'-c','sleep infinity'],text=True,timeout=30).strip()
            subprocess.run(['docker','start',cid],check=True,stdout=subprocess.DEVNULL,timeout=30)
            subprocess.run(['docker','exec',cid,'mkdir','-p','/tests','/logs/verifier'],check=True,timeout=30)
            subprocess.run(['docker','cp',str(d/'tests')+'/.',cid+':/tests/'],check=True,timeout=60)
            subprocess.run(['docker','cp',str(d/'solution'/'solve.sh'),cid+':/solve.sh'],check=True,timeout=60)
            record = {}; result[case] = record
            if case == 'oracle':
                record['solve_rc'] = run(['docker','exec',cid,'bash','/solve.sh'],out/'oracle-solve.log',min(600, max(1, int(2400 - (time.monotonic()-started)))))
                if record['solve_rc'] == 124:
                    record['skipped'] = 'solve timeout'
                    break
            record['verifier_rc'] = run(['docker','exec',cid,'bash','/tests/test.sh'],out/(case+'-verifier.log'),min(600, max(1, int(2400 - (time.monotonic()-started)))))
            p = subprocess.run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,timeout=30)
            record['reward'] = p.stdout.strip() or None
            if record['verifier_rc'] == 124: break
        except Exception as e: result[case] = {'error':repr(e)}
        finally:
            if cid: subprocess.run(['docker','rm','-f',cid],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
    subprocess.run(['docker','image','rm',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
    save(out,result)

def save(out,result):
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)

if __name__ == '__main__':
    if not os.environ.get('DOCKER_HOST'):
        raise SystemExit('Set DOCKER_HOST')
    print('Docker daemon:', subprocess.check_output(['docker','info','--format','{{.Name}}'],text=True,timeout=30).strip(), flush=True)
    for name in (sys.argv[1:] or NAMES): task(name)
