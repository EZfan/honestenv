from pathlib import Path
import tempfile
import os
import subprocess
import time
from honestenv.factory import funnel

if not os.environ.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')
print('Docker daemon:', subprocess.check_output(['docker', 'info', '--format', '{{.Name}}'], text=True).strip(), flush=True)
started = time.monotonic()
with tempfile.TemporaryDirectory(prefix='honestenv-factory-sample-funnel-') as directory:
    root = Path(directory)
    state = funnel(7, 12, root / 'tasks', root / 'checkpoint.json')
    rows = []
    for item in state['items']:
        stages = item['stages']
        docker = stages.get('docker', {}).get('data', {})
        def reward(name):
            return str(docker.get(name, {}).get('reward', '-'))
        def status(name):
            return ('pass' if stages[name]['passed'] else 'fail') if name in stages else '-'
        repeat = stages.get('stability', {}).get('data', {})
        split = stages.get('split', {}).get('data', {}).get('split', '-')
        seconds = sum(x['seconds'] for x in stages.values())
        rows.append(f"| {item['spec']['id']} | {status('materialize')} | {status('static')} | {reward('oracle')} | {reward('nop')} | {repeat or '-'} | {split} | {item['reason'] or '-'} | {seconds:.2f} |")
    table = '\n'.join(['| spec | materialize | static | oracle | nop | repeats | split | excluded reason | 秒 |', '|---|---|---|---|---|---|---|---|---|', *rows])
    wall = time.monotonic() - started
    report = f'# Factory sample funnel run\n\nseed=7, count=12; wall={wall:.2f}s. Docker host: the selected local Docker daemon.\n\n{table}\n\nStage counts: `{state["stages"]}`\n'
    Path('experiments/factory-sample-funnel/RESULTS.md').write_text(report)
    print(report)
    if sum('split' in x['stages'] and x['stages']['split']['passed'] for x in state['items']) < 5:
        raise SystemExit('fewer than five completed')
