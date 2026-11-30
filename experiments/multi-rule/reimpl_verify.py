"""Replay the independent implementations against regenerated inputs."""
import ast
import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'src'))
from honestenv import factory

TEMPLATES = ('ranked-window', 'dedup-reversal', 'nearest-rank-p95', 'normalized-join-orphans')
SEEDS = (3, 17, 31)


def digest(path):
    data = path.read_bytes()
    return {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def prepare(template, seed, workspace):
    spec = list(factory.generate(seed, 4, 'multi-rule-v1'))[TEMPLATES.index(template)]
    task = factory.materialize(spec, workspace / 'task')
    app = workspace / 'app'
    app.mkdir()
    generator = (task / 'environment/generate.py').read_text().replace("Path('/app')", "Path('.')")
    subprocess.run([sys.executable, '-c', generator], cwd=app, check=True)
    inputs = [{'name': p.name, **digest(p)} for p in sorted(app.iterdir())]
    shutil.copyfile(task / 'instruction.md', app / 'instruction.md')
    output = Path(tomllib.loads((task / 'task.toml').read_text())['artifacts'][0]).name
    tree = ast.parse((task / 'tests/verify.py').read_text())
    value, = [ast.literal_eval(node.args[0]) for node in ast.walk(tree)
              if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
              and node.func.attr == 'b64decode']
    expected = base64.b64decode(value)
    return app, output, expected, {
        'template': template, 'seed': seed, 'task_id': spec['id'],
        'instruction_sha256': digest(app / 'instruction.md')['sha256'],
        'inputs': inputs, 'expected': {'bytes': len(expected), 'sha256': hashlib.sha256(expected).hexdigest()},
    }


def main():
    records = json.loads((HERE / 'reimpl.json').read_text())
    required = {(t, s) for t in TEMPLATES for s in SEEDS}
    if len(records) != len(required) or {(r['template'], r['seed']) for r in records} != required:
        print('Missing or duplicate comparison cells')
        return 1
    passed = 0
    for entry in records:
        template, seed = entry['template'], entry['seed']
        label = f'{template}-{seed}'
        archived = HERE / 'reimpl' / label
        try:
            with tempfile.TemporaryDirectory(prefix='multi-rule-reimpl-') as tmp:
                app, output, expected, metadata = prepare(template, seed, Path(tmp))
                for key, value in metadata.items():
                    if entry[key] != value:
                        raise ValueError(f'{key} differs')
                shutil.copyfile(archived / 'implementation.py', app / 'implementation.py')
                (app / 'instruction.md').unlink()
                subprocess.run([sys.executable, 'implementation.py'], cwd=app, check=True)
                if digest(app / output) != entry['output'] or digest(archived / output) != entry['output']:
                    raise ValueError('output byte count or digest differs')
                if (app / output).read_bytes() != expected or entry['match'] is not True:
                    raise ValueError('output does not match reference')
                if (app / output).read_bytes() != (archived / output).read_bytes():
                    raise ValueError('archived output differs')
            print(f'{label}: match')
            passed += 1
        except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
            print(f'{label}: {exc}', file=sys.stderr)
    print(f'{passed}/{len(required)} byte-identical independent comparisons')
    return 0 if passed == len(required) else 1


if __name__ == '__main__':
    sys.exit(main())
