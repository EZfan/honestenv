import ast
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
PREFIX = """Implement the task below independently, using only the provided instruction and fixture files in the current working directory. Do not inspect files outside this directory, consult other implementations, or use the network. Use Python 3.12 standard library only. Write your solution as implementation.py and run it from the current directory. Treat input and output paths beginning with /app/ in the task as filenames in the current directory. Do not modify input files. Check the numbered rules yourself before finishing. The task follows verbatim.

"""


def digest(data):
    return {'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}


def prepare(root, probe, app):
    task=root/'tasks'/probe
    app.mkdir()
    code=(task/'environment/generate.py').read_text().replace('/app',str(app))
    subprocess.run([sys.executable,'-c',code],cwd=app,check=True)
    inputs=[{'name':p.name,**digest(p.read_bytes())} for p in sorted(app.iterdir())]
    verifier=ast.parse((task/'tests/verify.py').read_text())
    fixtures,=[ast.literal_eval(n.value) for n in verifier.body
              if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='FIXTURES' for t in n.targets)]
    if {f"/app/{item['name']}":item['sha256'] for item in inputs}!=fixtures:
        raise ValueError(f'{probe}: regenerated fixture digests differ')
    expected_literal,=[ast.literal_eval(n.args[0]) for n in ast.walk(verifier)
                      if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='b64decode']
    expected=base64.b64decode(expected_literal)
    instruction=(task/'instruction.md').read_bytes()
    prompt=PREFIX.encode()+instruction
    output=Path(tomllib.loads((task/'task.toml').read_text())['artifacts'][0]).name
    return inputs,expected,instruction,prompt,output


def check_reference(root,probe,workspace,expected,output):
    app=workspace/'reference'
    prepare(root,probe,app)
    solution=(root/'tasks'/probe/'solution/solve.sh').read_text().replace('/app',str(app))
    env={**os.environ,'PATH':str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH']}
    subprocess.run(['sh'],input=solution,text=True,cwd=app,env=env,check=True)
    if (app/output).read_bytes()!=expected:
        raise ValueError(f'{probe}: reference output differs from verifier')


def replay(root):
    summary=json.loads((root/'summary.json').read_text())
    required={probe for probe,item in summary.items() if item.get('status')=='complete' and item.get('admitted')}
    records=json.loads((root/'reimpl.json').read_text())
    if len(records)!=len(required) or {entry['probe'] for entry in records}!=required:
        raise ValueError('independent comparison set differs from admitted probes')
    for entry in records:
        probe=entry['probe']
        archive=root/'reimpl'/probe
        with tempfile.TemporaryDirectory(prefix='difficulty-rules-replay-') as tmp:
            workspace=Path(tmp)
            app=workspace/'app'
            inputs,expected,instruction,prompt,output=prepare(root,probe,app)
            if entry['inputs']!=inputs or entry['instruction']!=digest(instruction):
                raise ValueError(f'{probe}: input or instruction evidence differs')
            if (archive/'prompt.md').read_bytes()!=prompt or entry['prompt']!=digest(prompt):
                raise ValueError(f'{probe}: original prompt differs')
            if entry['implementation']!=digest((archive/'implementation.py').read_bytes()):
                raise ValueError(f'{probe}: implementation digest differs')
            check_reference(root,probe,workspace,expected,output)
            (app/'instruction.md').write_bytes(instruction)
            shutil.copyfile(archive/'implementation.py',app/'implementation.py')
            subprocess.run([sys.executable,'implementation.py'],cwd=app,check=True)
            actual=(app/output).read_bytes()
            if any(digest((app/item['name']).read_bytes())!={
                   'bytes':item['bytes'],'sha256':item['sha256']} for item in inputs):
                raise ValueError(f'{probe}: implementation modified an input')
            if (entry['expected']!=digest(expected) or entry['output']!=digest(actual)
                    or entry['output_name']!=output or not entry['match']
                    or actual!=expected or actual!=(archive/output).read_bytes()):
                raise ValueError(f'{probe}: independent output differs')
        print(f'{probe}: byte-identical')
    print(f'{len(records)}/{len(required)} byte-identical independent implementations')


if __name__=='__main__':
    try:
        replay(ROOT)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        print(f'error: {exc}',file=sys.stderr)
        sys.exit(1)
