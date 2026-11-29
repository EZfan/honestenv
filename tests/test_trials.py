import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from honestenv.trials import run_trials

TASK = Path(__file__).resolve().parents[1] / 'packs/vertical_sql_pilot/bounded-topk'


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        item = self.server.script.pop(0)
        if isinstance(item, int):
            self.send_response(item)
            self.end_headers()
            return
        payload = json.dumps({'choices': [{'message': {'content': item}, 'finish_reason': 'stop'}], 'usage': {'prompt_tokens': 11, 'completion_tokens': 7}}).encode()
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
        self.rc = 0
        self.reward = '1'

    def result(self, method, *args):
        self.calls.append((method, args))
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    def build(self, *args): return self.result('build', *args)
    def run(self, *args): return self.result('run', *args)
    def cp(self, *args): return self.result('cp', *args)
    def rm(self, *args): return self.result('rm', *args)
    def exec(self, cid, args, timeout):
        result = self.result('exec', cid, args, timeout)
        if args[0] == 'cat': result.stdout = self.reward
        return result
    def _command(self, args, timeout):
        result = self.result('command', args, timeout)
        result.stdout, result.returncode = self.output, self.rc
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
        self.args = SimpleNamespace(task_dir=TASK, base_url=f'http://127.0.0.1:{self.server.server_port}/v1', model='model with spaces', trials=1, max_turns=3, max_tokens=512, temperature=0.0, seed=0, command_timeout=1, output_chars=4, out=Path(self.tmp.name))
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

    def test_timeout(self):
        self.runner.rc = 124
        self.args.output_chars = 100
        _, record = self.run_script(['sleep 9', 'DONE'])
        self.assertTrue(record['turns'][0]['timed_out'])
        self.assertIn('timed out', record['turns'][0]['output'])

    def test_retries(self):
        with patch('honestenv.trials.time.sleep'):
            code, record = self.run_script([500, 500, 500, 500])
        self.assertEqual((code, record['status'], len(self.server.requests)), (1, 'error', 4))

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
