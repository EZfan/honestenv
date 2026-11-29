import json
import re
import subprocess
import time
import tomllib
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from .package import load
from .runner import DockerRunner, _reward_path

PROMPT_VERSION = 'react-v1'
SYSTEM = 'You are solving a task in a terminal. Reply with exactly one bash command in a ```bash fenced block. When finished, reply only DONE. Do not explain.'
PROTOCOL = '\n\nReply with one bash command in a ```bash fenced block per turn. When finished, reply only DONE. Do not explain.'


def request_completion(base_url, body):
    request = urllib.request.Request(base_url.rstrip('/') + '/chat/completions', data=json.dumps(body).encode(),
                                     headers={'Content-Type': 'application/json'})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code < 500 or attempt == 3:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == 3:
                raise
        time.sleep(2 ** (attempt + 1))


def run_trials(args):
    root = args.task_dir.resolve()
    package = load(root)
    with (root / 'task.toml').open('rb') as f:
        verify_timeout = tomllib.load(f).get('verifier', {}).get('timeout_sec', 60)
    instruction = (root / 'instruction.md').read_text(encoding='utf-8')
    config = {key: getattr(args, key) for key in ('model', 'base_url', 'trials', 'max_turns', 'max_tokens', 'temperature', 'seed', 'command_timeout', 'output_chars')}
    config.update(prompt_version=PROMPT_VERSION, task=str(root))
    args.out.mkdir(parents=True, exist_ok=True)
    runner = DockerRunner(network='none')
    tag = 'honestenv-trial-' + package.content_hash[:12]
    results = []
    for k in range(1, args.trials + 1):
        path = args.out / f'trial-{k}.json'
        if path.exists():
            results.append(json.loads(path.read_text(encoding='utf-8')))
            continue
        start = time.monotonic()
        result = dict(config=config, status='error', finish=None, reward=None, turns=[],
                      totokens={'prompt': 0, 'completion': 0}, wall_s=0, verify_rc=None)
        cid = 'honestenv-trial-' + uuid.uuid4().hex
        created = False
        try:
            def checked(value, stage):
                if value.returncode:
                    raise RuntimeError(f'{stage}: {value.stderr}')
                return value
            checked(runner.build(root / 'environment', tag, 600), 'build')
            created = True
            checked(runner.run(tag, cid, 60), 'run')
            messages = [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': instruction + PROTOCOL}]
            result['finish'] = 'max-turns'
            for turn in range(1, args.max_turns + 1):
                body = dict(model=args.model, messages=messages, max_tokens=args.max_tokens,
                            temperature=args.temperature, seed=args.seed)
                started = time.monotonic()
                response = request_completion(args.base_url, body)
                latency = time.monotonic() - started
                content = response['choices'][0]['message']['content'] or ''
                usage = response['usage']
                prompt_tokens = usage['prompt_tokens']
                completion_tokens = usage['completion_tokens']
                result['totokens']['prompt'] += prompt_tokens
                result['totokens']['completion'] += completion_tokens
                record = dict(turn=turn, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
                              latency_s=latency, command='', rc=None, timed_out=False, output='')
                result['turns'].append(record)
                if content.strip() == 'DONE':
                    result['finish'] = 'done'
                    break
                match = re.search(r'```bash\s*\n?(.*?)```', content, re.DOTALL)
                command = (match.group(1) if match else content.replace('```', '')).strip()
                record['command'] = command
                if command:
                    execution = runner._command(['exec', '-w', '/app', cid, 'timeout', str(args.command_timeout), 'bash', '-c', command], args.command_timeout + 30)
                    record['rc'] = execution.returncode
                    record['timed_out'] = execution.returncode == 124
                    output = execution.stdout + execution.stderr
                    if record['timed_out']:
                        output += f'\n[command timed out after {args.command_timeout}s]'
                    if len(output) > args.output_chars:
                        output = f'[truncated {len(output) - args.output_chars} chars]\n' + output[-args.output_chars:]
                else:
                    output = '[no-op: empty command]'
                record['output'] = f'$ {command}\n{output}'
                messages.extend([{'role': 'assistant', 'content': content}, {'role': 'user', 'content': record['output']}])
            checked(runner.cp(root / 'tests', f'{cid}:/tests', 60), 'copy tests')
            checked(runner.exec(cid, ['chmod', '+x', '/tests/test.sh'], 60), 'chmod')
            reward_path = _reward_path(root)
            checked(runner.exec(cid, ['rm', '-f', reward_path], 60), 'clear reward')
            verification = runner.exec(cid, ['bash', '/tests/test.sh'], verify_timeout)
            result['verify_rc'] = verification.returncode
            reward = runner.exec(cid, ['cat', reward_path], 60)
            try:
                result['reward'] = float(reward.stdout.strip()) if reward.returncode == 0 else None
            except ValueError:
                pass
            result['status'] = 'complete'
        except Exception as error:
            result['error'] = str(error)
        finally:
            if created:
                try:
                    removed = runner.rm(cid, 60)
                    if removed.returncode:
                        raise RuntimeError(removed.stderr)
                except Exception as error:
                    result['status'] = 'error'
                    result['error'] = result.get('error', '') + f'; cleanup: {error}'
            result['wall_s'] = time.monotonic() - start
        path.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
        results.append(result)
    summary = dict(config=config, trials=[dict(reward=r['reward'], finish=r['finish'], turns=len(r['turns']),
                                              tokens=r['totokens'], wall_s=r['wall_s'], status=r['status']) for r in results],
                   pass_count=sum(r['reward'] == 1.0 for r in results))
    (args.out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    lines = ['# Trial summary', '', f"Passes: {summary['pass_count']}/{args.trials}", '', '| Trial | Reward | Finish | Turns | Prompt tokens | Completion tokens | Wall seconds |', '| --- | --- | --- | --- | --- | --- | --- |']
    for i, r in enumerate(summary['trials'], 1):
        lines.append(f"| {i} | {r['reward']} | {r['finish']} | {r['turns']} | {r['tokens']['prompt']} | {r['tokens']['completion']} | {r['wall_s']:.1f} |")
    lines.extend(['', '## Configuration', '', '```json', json.dumps(config, indent=2), '```'])
    (args.out / 'summary.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return int(any(r['status'] == 'error' for r in results))
