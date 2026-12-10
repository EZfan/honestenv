import json
import io
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from honestenv.trials import run_trials, request_completion
from honestenv.runner import DockerRunner

TASK = Path(__file__).resolve().parents[1] / 'packs/vertical_sql_pilot/bounded-topk'


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.paths = getattr(self.server, "paths", []) + [self.path]
        self.server.requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        item = self.server.script.pop(0)
        if isinstance(item, int):
            self.send_response(item)
            self.end_headers()
            return
        content, reason = item if isinstance(item, tuple) else (item, 'stop')
        payload = json.dumps({'choices': [{'message': {'content': content}, 'finish_reason': reason}], 'usage': {'prompt_tokens': 11, 'completion_tokens': 7}}).encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


class Runner:
    def __init__(self, network):
        self.calls = []
        self.output = ''
        self.outputs = []
        self.rc = 0
        self.reward = '1'

    def result(self, method, *args):
        self.calls.append((method, args))
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    def build(self, *args): return self.result('build', *args)
    def run(self, *args): return self.result('run', *args)
    def cp(self, *args): return self.result('cp', *args)
    def copy_tests(self, *args): return self.result('cp', *args)
    def copy_app(self, *args): return self.result('copy_app', *args)
    def rm(self, *args, **kwargs): return self.result('rm', *args, kwargs)
    def exec(self, cid, args, timeout):
        result = self.result('exec', cid, args, timeout)
        if args[0] == 'cat': result.stdout = self.reward
        return result
    def _command(self, args, timeout):
        result = self.result('command', args, timeout)
        if args[-2:] != ['id', '-u']:
            result.stdout, result.returncode = self.outputs.pop(0) if self.outputs else self.output, self.rc
        return result


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.requests, self.server.script = [], []
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.runner = Runner('none')
        self.args = SimpleNamespace(task_dir=TASK, base_url=f'http://127.0.0.1:{self.server.server_port}/v1', model='model with spaces', trials=1, max_turns=3, max_tokens=512, temperature=0.0, seed=0, command_timeout=1, output_chars=4, stop_after_identical=0, out=Path(self.tmp.name))
        self.patch = patch('honestenv.trials.DockerRunner', return_value=self.runner)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def run_script(self, script):
        self.server.script = script
        code = run_trials(self.args)
        return code, json.loads((self.args.out / 'trial-1.json').read_text())

    def test_done_and_verification(self):
        code, record = self.run_script(['```bash\necho 1\n```', 'echo 2', 'DONE'])
        self.assertEqual((code, record['finish'], record['reward']), (0, 'done', 1.0))
        self.assertEqual(record['retries'], 0)
        self.assertEqual(json.loads((self.args.out / 'summary.json').read_text())['pass_count'], 1)
        request = self.server.requests[0]
        self.assertEqual([request[k] for k in ('model', 'max_tokens', 'temperature', 'seed')], ['model with spaces', 512, 0.0, 0])
        self.assertEqual([c[0] for c in self.runner.calls].count('cp'), 1)
        self.assertGreater([c[0] for c in self.runner.calls].index('cp'), [c[0] for c in self.runner.calls].index('command'))
        self.assertNotIn('solution', str(self.runner.calls))

    def test_max_turns(self):
        self.args.max_turns = 1
        _, record = self.run_script(['echo a'])
        self.assertEqual(record['finish'], 'max-turns')

    def test_repeated_stops_and_verifies(self):
        self.args.stop_after_identical, self.args.max_turns = 3, 10
        code, record = self.run_script(['echo a'] * 10)
        self.assertEqual((code, len(self.server.requests), len(record['turns']), record['finish'], record['reward']), (0, 3, 3, 'repeated', 1.0))
        calls = [c[0] for c in self.runner.calls]
        self.assertGreater(calls.index('cp'), max(i for i, c in enumerate(calls) if c == 'command'))
        self.assertEqual(json.loads((self.args.out / 'summary.json').read_text())['trials'][0]['finish'], 'repeated')
        self.assertIn('repeated', (self.args.out / 'summary.md').read_text())
        self.assertEqual(record['config']['stop_after_identical'], 3)

    def test_screening_configuration_and_request(self):
        self.args.screening = True
        self.args.max_tokens, self.args.stop_after_identical, self.args.max_turns = 2048, 3, 10
        _, record = self.run_script(['echo a'] * 3)
        self.assertEqual(record['finish'], 'repeated')
        self.assertEqual(self.server.requests[0]['max_tokens'], 2048)
        self.assertEqual({k: record['config'][k] for k in ('screening', 'max_tokens', 'stop_after_identical')},
                         {'screening': True, 'max_tokens': 2048, 'stop_after_identical': 3})
        self.assertEqual(json.loads((self.args.out / 'summary.json').read_text())['config'], record['config'])

    def test_repeated_empty_commands_do_not_stop(self):
        self.args.stop_after_identical, self.args.max_turns = 3, 4
        code, record = self.run_script([('echo unsafe', 'length')] * 3 + ['DONE'])
        self.assertEqual((code, record['finish'], len(record['turns']), record['reward']), (0, 'done', 4, 1.0))
        self.assertTrue(any(c[0] == 'exec' and c[1][1][0] == 'cat' for c in self.runner.calls))
        self.args.out = self.args.out / 'empty'
        _, record = self.run_script([''] * 3 + ['DONE'])
        self.assertEqual((record['finish'], len(record['turns'])), ('done', 4))

    def test_repeated_different_outputs(self):
        self.args.stop_after_identical, self.args.max_turns = 3, 5
        self.runner.outputs = list('abcde')
        _, record = self.run_script(['echo a'] * 5)
        self.assertEqual((record['finish'], len(record['turns'])), ('max-turns', 5))

    def test_repeated_alternating_commands(self):
        self.args.stop_after_identical, self.args.max_turns = 3, 6
        _, record = self.run_script(['echo a', 'echo b'] * 3)
        self.assertEqual((record['finish'], len(record['turns'])), ('max-turns', 6))

    def test_repeated_disabled_preserves_config(self):
        self.args.max_turns = 5
        _, record = self.run_script(['echo a'] * 5)
        self.assertEqual((record['finish'], len(record['turns'])), ('max-turns', 5))
        self.assertEqual(sorted(record['config']), sorted('model base_url trials max_turns max_tokens temperature seed command_timeout output_chars task_digest pack_version prompt_version task agent_user docker_host'.split()))

    def test_timeout(self):
        self.runner.rc = 124
        self.args.output_chars = 100
        _, record = self.run_script(['sleep 9', 'DONE'])
        self.assertTrue(record['turns'][0]['timed_out'])
        self.assertIn('timed out', record['turns'][0]['output'])

    def test_retries(self):
        with patch('honestenv.trials.time.sleep') as sleep:
            code, record = self.run_script([500, 500, 500, 500])
        self.assertEqual([call.args for call in sleep.call_args_list], [(2,), (4,), (8,)])
        self.assertEqual(record['retries'], 3)
        self.assertEqual((code, record['status'], len(self.server.requests)), (1, 'error', 4))
        self.assertIsNone(record['finish'])

    def test_retry_then_complete(self):
        with patch('honestenv.trials.time.sleep'):
            code, record = self.run_script([503, 'DONE'])
        self.assertEqual((code, record['status'], record['retries']), (0, 'complete', 1))
        self.assertEqual(len(self.server.requests), 2)

    def test_retries_across_requests(self):
        with patch('honestenv.trials.time.sleep'):
            code, record = self.run_script([503, 'echo a', 503, 503, 503, 503])
        self.assertEqual((code, record['status'], record['retries']), (1, 'error', 4))
        self.assertEqual(len(self.server.requests), 6)

    def test_parse_and_empty(self):
        _, record = self.run_script(['before ```bash\necho a\n``` after', 'echo b', ''])
        self.assertEqual([t['command'] for t in record['turns']], ['echo a', 'echo b', ''])
        self.assertIn('no-op', record['turns'][2]['output'])

    def test_truncation(self):
        self.runner.output = 'abcdefgh'
        _, record = self.run_script(['echo a', 'DONE'])
        self.assertIn('[truncated 4 chars]\nefgh', record['turns'][0]['output'])

    def test_skip_existing(self):
        _, first = self.run_script(['DONE'])
        self.runner.calls.clear()
        _, second = self.run_script([])
        self.assertEqual(first, second)
        self.assertEqual(self.runner.calls, [])

    def test_verifier_is_isolated_from_agent_tests(self):
        self.runner.reward = '0'
        _, record = self.run_script(["mkdir -p /tests && echo fake > /tests/test.sh", 'DONE'])
        runs = [c[1][1] for c in self.runner.calls if c[0] == 'run']
        self.assertEqual(len(runs), 2)
        agent, verifier = runs
        self.assertNotEqual(agent, verifier)
        self.assertIn(('copy_app', (agent, verifier)), self.runner.calls)
        self.assertTrue(any(c[0] == 'cp' and c[1][1] == verifier for c in self.runner.calls))
        self.assertTrue(any(c[0] == 'exec' and c[1][0] == verifier and c[1][1][0] == 'cat' for c in self.runner.calls))
        self.assertEqual(record['reward'], 0.0)

    def test_transfer_app_uses_docker_tar_stream(self):
        source = SimpleNamespace(stdout=io.BytesIO(b'tar'), wait=lambda timeout: 0)
        with patch('honestenv.runner.subprocess.Popen', return_value=source) as popen, patch('honestenv.runner.subprocess.run', return_value=SimpleNamespace(returncode=0, stderr=b'')) as run:
            DockerRunner.copy_app(None, 'agent-cid', 'verify-cid')
        self.assertEqual(popen.call_args.args[0], ['docker', 'cp', 'agent-cid:/app', '-'])
        self.assertEqual(run.call_args.args[0], ['docker', 'cp', '-', 'verify-cid:/'])

    def test_length_is_not_executed(self):
        _, record = self.run_script([('echo unsafe', 'length'), 'DONE'])
        self.assertEqual(record['turns'][0]['finish_reason'], 'length')
        self.assertIn('reply truncated', record['turns'][0]['output'])
        self.assertFalse(any(c[0] == 'command' and 'timeout' in c[1][0] for c in self.runner.calls))

    def test_error_record_retried_and_config_checked(self):
        with patch('honestenv.trials.time.sleep'):
            self.run_script([500, 500, 500, 500])
        _, record = self.run_script(['DONE'])
        self.assertEqual(record['status'], 'complete')
        self.args.seed = 1
        with self.assertRaisesRegex(ValueError, 'seed'):
            self.run_script([])

    def test_agent_user_and_timeout_arguments(self):
        _, record = self.run_script(['echo hello', 'DONE'])
        command = next(c[1][0] for c in self.runner.calls if c[0] == 'command' and 'timeout' in c[1][0])
        self.assertEqual(command[1:3], ['-u', 'agent'])
        self.assertEqual(command[command.index('timeout') + 1:command.index('timeout') + 4], ['-k', '5', '1'])
        self.assertEqual(record['config']['agent_user'], 'agent')

    def test_missing_agent_user_is_an_error(self):
        with patch.object(self.runner, '_command', return_value=SimpleNamespace(returncode=1, stdout='', stderr='no such user')):
            code, record = self.run_script([])
        self.assertEqual((code, record['status'], record['finish']), (1, 'error', None))
        self.assertIn('no such user', record['error'])
        self.assertEqual(record['retries'], 0)

    def test_failed_verifier_start_is_cleaned_up(self):
        run = self.runner.run

        def fail_verifier(*args):
            result = run(*args)
            if len([call for call in self.runner.calls if call[0] == 'run']) == 2:
                raise subprocess.TimeoutExpired('docker run', 60)
            return result

        with patch.object(self.runner, 'run', side_effect=fail_verifier):
            code, record = self.run_script(['DONE'])
        self.assertEqual((code, record['status'], record['finish']), (1, 'error', None))
        verifier = [args[1] for method, args in self.runner.calls if method == 'run'][1]
        self.assertIn(('rm', (verifier, 60, {})), self.runner.calls)
        self.assertEqual(record['error'], str(subprocess.TimeoutExpired('docker run', 60)))

    def test_verifier_not_created_is_already_clean(self):
        run, rm = self.runner.run, self.runner.rm
        verifier = None

        def fail_verifier(*args):
            nonlocal verifier
            result = run(*args)
            if len([call for call in self.runner.calls if call[0] == 'run']) == 2:
                verifier = args[1]
                result.returncode, result.stderr = 1, 'start failed'
            return result

        def remove(name, *args, **kwargs):
            result = rm(name, *args, **kwargs)
            if name == verifier:
                result.returncode, result.stderr = 1, f'Error response from daemon: No such container: {name}'
            return result

        with patch.object(self.runner, 'run', side_effect=fail_verifier), patch.object(self.runner, 'rm', side_effect=remove):
            code, record = self.run_script(['DONE'])
        self.assertEqual((code, record['status'], record['finish']), (1, 'error', None))
        self.assertIn(('rm', (verifier, 60, {})), self.runner.calls)
        self.assertEqual(record['error'], 'run verifier: start failed')


class ProxyTests(unittest.TestCase):
    def setUp(self):
        self.model = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.proxy = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        for server in (self.model, self.proxy):
            server.requests, server.script = [], ['answer']
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)

    def test_proxy_routing(self):
        for host in ('127.0.0.1', 'localhost', '192.0.2.1'):
            with self.subTest(host=host):
                self.model.requests.clear()
                self.proxy.requests.clear()
                self.model.script = ['model']
                self.proxy.script = ['proxy']
                port = 9 if host == '192.0.2.1' else self.model.server_port
                with patch('urllib.request.getproxies', return_value={'http': f'http://127.0.0.1:{self.proxy.server_port}'}), patch('urllib.request.proxy_bypass', return_value=False):
                    result = request_completion(f'http://{host}:{port}/v1', {}, {'retries': 0})
                self.assertEqual(result['choices'][0]['message']['content'], 'proxy' if port == 9 else 'model')
                self.assertEqual((len(self.model.requests), len(self.proxy.requests)), (0, 1) if port == 9 else (1, 0))
                if port == 9:
                    self.assertEqual(self.proxy.paths[-1], 'http://192.0.2.1:9/v1/chat/completions')
