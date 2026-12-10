import json
import ipaddress
import os
import re
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
import urllib.parse
import uuid
from pathlib import Path

from .freeze import task_digest, digest_json
from .package import load
from .runner import DockerRunner, _reward_path

PROMPT_VERSION = 'react-v1'
SYSTEM = 'You are solving a task in a terminal. Reply with exactly one bash command in a ```bash fenced block. When finished, reply only DONE. Do not explain.'
PROTOCOL = '\n\nReply with one bash command in a ```bash fenced block per turn. When finished, reply only DONE. Do not explain.'


class LoopbackProxyHandler(urllib.request.ProxyHandler):
    def proxy_open(self, req, proxy, type):
        host = urllib.parse.urlsplit("http://" + req.host).hostname
        try:
            loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            loopback = host == "localhost"
        if loopback:
            return None
        return super().proxy_open(req, proxy, type)


def request_completion(base_url, body, result):
    request = urllib.request.Request(base_url.rstrip('/') + '/chat/completions', data=json.dumps(body).encode(),
                                     headers={'Content-Type': 'application/json'})
    opener = urllib.request.build_opener(LoopbackProxyHandler())
    for attempt in range(4):
        if attempt:
            result['retries'] += 1
        try:
            with opener.open(request, timeout=300) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            error.close()
            if error.code < 500 or attempt == 3:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == 3:
                raise
        time.sleep(2 ** (attempt + 1))


def atomic_write(path, content):
    descriptor, temporary = tempfile.mkstemp(prefix=".trial-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(content)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def run_trials(args):
    root = args.task_dir.resolve()
    package = load(root)
    with (root / 'task.toml').open('rb') as f:
        task_config = tomllib.load(f)
    verify_timeout = task_config.get('verifier', {}).get('timeout_sec', 60)
    agent_user = task_config.get('agent', {}).get('user', 'root')
    instruction = (root / 'instruction.md').read_text(encoding='utf-8')
    config = {key: getattr(args, key) for key in ('model', 'base_url', 'trials', 'max_turns', 'max_tokens', 'temperature', 'seed', 'command_timeout', 'output_chars')}
    if getattr(args, "screening", False):
        config["screening"] = True
    if args.stop_after_identical:
        config["stop_after_identical"] = args.stop_after_identical
    freeze_path = root.parent / 'FREEZE.json'
    pack_version = json.loads(freeze_path.read_text(encoding='utf-8'))['version'] if freeze_path.exists() else None
    config.update(task_digest=digest_json(task_digest(root)), pack_version=pack_version, prompt_version=PROMPT_VERSION, task=os.path.relpath(root, Path.cwd()), agent_user=agent_user,
                  docker_host=Path(os.environ.get('DOCKER_HOST', '')).name)
    args.out.mkdir(parents=True, exist_ok=True)
    runner = DockerRunner(network='none')
    tag = 'honestenv-trial-' + package.content_hash[:12]
    results = []
    built = False
    for k in range(1, args.trials + 1):
        path = args.out / f'trial-{k}.json'
        if path.exists():
            existing = json.loads(path.read_text(encoding='utf-8'))
            if existing.get('status') == 'complete':
                old_config = existing['config']
                keys = sorted((old_config.keys() | config.keys()) - {'trials', 'task'})
                differences = [f"{key}: {old_config.get(key)!r} != {config.get(key)!r}" for key in keys if key not in old_config or key not in config or old_config[key] != config[key]]
                if differences:
                    raise ValueError('existing trial config differs: ' + '; '.join(differences))
                results.append(existing)
                continue
        start = time.monotonic()
        result = dict(config=config, status='error', finish=None, reward=None, turns=[],
                      totokens={'prompt': 0, 'completion': 0}, wall_s=0, verify_rc=None, retries=0)
        cid = 'honestenv-trial-' + uuid.uuid4().hex
        created = False
        verifier = 'honestenv-trial-' + uuid.uuid4().hex
        verifier_created = False
        try:
            def checked(value, stage):
                if value.returncode:
                    raise RuntimeError(f'{stage}: {value.stderr}')
                return value
            checked(runner.build(root / 'environment', tag, 600), 'build')
            built = True
            created = True
            checked(runner.run(tag, cid, 60), 'run')
            checked(runner._command(['exec', '-u', agent_user, cid, 'id', '-u'], 60), 'agent user')
            messages = [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': instruction + PROTOCOL}]
            result['finish'] = 'max-turns'
            for turn in range(1, args.max_turns + 1):
                body = dict(model=args.model, messages=messages, max_tokens=args.max_tokens,
                            temperature=args.temperature, seed=args.seed)
                started = time.monotonic()
                response = request_completion(args.base_url, body, result)
                latency = time.monotonic() - started
                choice = response['choices'][0]
                content = choice['message']['content'] or ''
                usage = response['usage']
                prompt_tokens = usage['prompt_tokens']
                completion_tokens = usage['completion_tokens']
                result['totokens']['prompt'] += prompt_tokens
                result['totokens']['completion'] += completion_tokens
                record = dict(turn=turn, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
                              latency_s=latency, finish_reason=choice.get('finish_reason'), command='', rc=None, timed_out=False, output='')
                result['turns'].append(record)
                if record['finish_reason'] == 'length':
                    record['output'] = 'reply truncated; send one shorter command'
                    messages.extend([{'role': 'assistant', 'content': content}, {'role': 'user', 'content': record['output']}])
                    continue
                match = re.search(r'```bash\s*\n?(.*?)```', content, re.DOTALL)
                command = (match.group(1) if match else content.replace('```', '')).strip()
                if command == 'DONE':
                    result['finish'] = 'done'
                    break
                record['command'] = command
                if command:
                    execution = runner._command(['exec', '-u', agent_user, '-w', '/app', cid, 'timeout', '-k', '5', str(args.command_timeout), 'bash', '-c', command], args.command_timeout + 30)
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
                n = args.stop_after_identical
                if command and n and len(result["turns"]) >= n and all(t["command"] == command and t["output"] == record["output"] for t in result["turns"][-n:]):
                    result["finish"] = "repeated"
                    break
            verifier_created = True
            checked(runner.run(tag, verifier, 60), 'run verifier')
            runner.copy_app(cid, verifier)
            runner.copy_tests(root / 'tests', verifier, 60)
            checked(runner.exec(verifier, ['chmod', '+x', '/tests/test.sh'], 60), 'chmod')
            reward_path = _reward_path(root)
            checked(runner.exec(verifier, ['mkdir', '-p', str(Path(reward_path).parent)], 60), 'create reward directory')
            checked(runner.exec(verifier, ['rm', '-f', reward_path], 60), 'clear reward')
            verification = runner.exec(verifier, ['bash', '/tests/test.sh'], verify_timeout)
            result['verify_rc'] = verification.returncode
            reward = runner.exec(verifier, ['cat', reward_path], 60)
            try:
                result['reward'] = float(reward.stdout.strip()) if reward.returncode == 0 else None
            except ValueError:
                pass
            result['status'] = 'complete'
        except Exception as error:
            result['finish'] = None
            result['error'] = str(error)
        finally:
            for container in ([verifier] if verifier_created else []) + ([cid] if created else []):
                try:
                    removed = runner.rm(container, 60)
                    if removed.returncode and 'No such container' not in removed.stderr:
                        raise RuntimeError(removed.stderr)
                except Exception as error:
                    result['status'] = 'error'
                    result['finish'] = None
                    result['error'] = result.get('error', '') + f'; cleanup: {error}'
            result['wall_s'] = time.monotonic() - start
        atomic_write(path, json.dumps(result, indent=2) + '\n')
        results.append(result)
    cleanup_error = False
    if built:
        try:
            removed = runner.rm(tag, 60, image=True)
            if removed.returncode:
                raise RuntimeError(removed.stderr)
        except Exception as error:
            cleanup_error = True
            print(f'image cleanup: {error}', file=sys.stderr)
    summary = dict(config=config, trials=[dict(reward=r['reward'], finish=r['finish'], turns=len(r['turns']),
                                              tokens=r['totokens'], wall_s=r['wall_s'], status=r['status']) for r in results],
                   pass_count=sum(r['reward'] == 1.0 for r in results))
    atomic_write(args.out / 'summary.json', json.dumps(summary, indent=2) + '\n')
    lines = ['# Trial summary', '', f"Passes: {summary['pass_count']}/{args.trials}", '', '| Trial | Reward | Finish | Turns | Prompt tokens | Completion tokens | Wall seconds |', '| --- | --- | --- | --- | --- | --- | --- |']
    for i, r in enumerate(summary['trials'], 1):
        lines.append(f"| {i} | {r['reward']} | {r['finish']} | {r['turns']} | {r['tokens']['prompt']} | {r['tokens']['completion']} | {r['wall_s']:.1f} |")
    lines.extend(['', '## Configuration', '', '```json', json.dumps(config, indent=2), '```'])
    atomic_write(args.out / 'summary.md', '\n'.join(lines) + '\n')
    return int(cleanup_error or any(r['status'] != 'complete' for r in results))
