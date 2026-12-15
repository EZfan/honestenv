"""Conservative heuristics for common weak Python verifier assertions."""

import ast
import json
import tomllib
from enum import Enum, auto
from pathlib import Path


def _name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ''


def _intersection(node):
    return any(
        isinstance(part, ast.BinOp) and isinstance(part.op, ast.BitAnd)
        or isinstance(part, ast.Call) and _name(part.func) == 'intersection'
        for part in ast.walk(node)
    )


def _lower_bound(node):
    return isinstance(node, ast.Compare) and any(isinstance(op, (ast.Gt, ast.GtE, ast.Lt, ast.LtE)) for op in node.ops)


def _config_text(node, assignments, seen=None):
    seen = set() if seen is None else seen
    for part in ast.walk(node):
        if isinstance(part, ast.Constant) and isinstance(part.value, str):
            if any(token in part.value.lower() for token in ('.conf', '.cfg', '.ini', '.yaml', '.yml', 'nginx', 'config')):
                return True
        if isinstance(part, ast.Name):
            if any(token in part.id.lower() for token in ('config', 'conf', 'nginx')):
                return True
            if part.id in assignments and part.id not in seen and assignments[part.id] is not None:
                seen.add(part.id)
                if _config_text(assignments[part.id], assignments, seen):
                    return True
    return False


def _strips_comments(node, assignments, seen=None):
    seen = set() if seen is None else seen
    for part in ast.walk(node):
        if isinstance(part, ast.Call) and _name(part.func) in {'split', 'partition'}:
            if part.args and isinstance(part.args[0], ast.Constant) and part.args[0].value == '#':
                return True
        if isinstance(part, ast.comprehension):
            for condition in part.ifs:
                if isinstance(condition, ast.UnaryOp) and isinstance(condition.op, ast.Not):
                    test = condition.operand
                    if (isinstance(test, ast.Call) and _name(test.func) == 'startswith' and test.args
                            and isinstance(test.args[0], ast.Constant) and test.args[0].value == '#'):
                        return True
        if isinstance(part, ast.Name) and part.id in assignments and part.id not in seen:
            seen.add(part.id)
            if assignments[part.id] is not None and _strips_comments(assignments[part.id], assignments, seen):
                return True
    return False


def _anchored_multiline(pattern, flags):
    anchored = isinstance(pattern, ast.Constant) and isinstance(pattern.value, str) and pattern.value.startswith('^')
    multiline = flags is not None and any(
        isinstance(part, ast.Attribute) and isinstance(part.value, ast.Name)
        and part.value.id == 're' and part.attr in {'MULTILINE', 'M'}
        for part in ast.walk(flags)
    )
    return anchored and multiline


def python_verifier_warnings(root):
    warnings = []
    for path in sorted((root / 'tests').rglob('*.py')):
        try:
            tree = ast.parse(path.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, SyntaxError):
            continue
        relative = path.relative_to(root).as_posix()
        module_assignments = {}
        for statement in tree.body:
            if isinstance(statement, (ast.Assign, ast.AnnAssign)):
                targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
                for target in targets:
                    if isinstance(target, ast.Name):
                        module_assignments[target.id] = statement.value
        scopes = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        scopes.append(tree)
        for scope in scopes:
            # Module-level checks exclude function bodies, which are inspected separately.
            body = scope.body
            nodes = [part for statement in body if not isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) for part in ast.walk(statement)]
            assignments = dict(module_assignments)
            for node in nodes:
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    for target in targets:
                        if isinstance(target, ast.Name):
                            assignments[target.id] = node.value
            def has_intersection(node, seen=None):
                seen = set() if seen is None else seen
                if _intersection(node):
                    return True
                for part in ast.walk(node):
                    if isinstance(part, ast.Name) and part.id in assignments and part.id not in seen:
                        seen.add(part.id)
                        if assignments[part.id] is not None and has_intersection(assignments[part.id], seen):
                            return True
                return False
            checks = [node.test for node in nodes if isinstance(node, (ast.Assert, ast.If, ast.IfExp, ast.While))]
            checks.extend(node for node in nodes if isinstance(node, ast.Call) and _name(node.func) in {'assertEqual', 'assertIn', 'assertTrue'})
            exact = any(isinstance(node, ast.Compare) and any(isinstance(op, (ast.Eq, ast.NotEq)) for op in node.ops) and (has_intersection(node) or any(isinstance(part, ast.Call) and _name(part.func) in {'set', 'symmetric_difference', 'difference'} for part in ast.walk(node))) for check in checks for node in ast.walk(check))
            for check in checks:
                for node in ast.walk(check):
                    if _lower_bound(node) and has_intersection(node) and not exact:
                        warnings.append(f'HE-005: {relative}:{node.lineno}: intersection threshold may accept extra elements; compare the complete sets or penalize extras')
            for call in (node for node in nodes if isinstance(node, ast.Call)):
                if not (isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name)
                        and call.func.value.id == 're' and call.func.attr in {'search', 'findall', 'match'}):
                    continue
                arguments = {keyword.arg: keyword.value for keyword in call.keywords}
                pattern = call.args[0] if call.args else arguments.get('pattern')
                text = call.args[1] if len(call.args) > 1 else arguments.get('string')
                flags = call.args[2] if len(call.args) > 2 else arguments.get('flags')
                if (pattern is not None and text is not None and _config_text(text, assignments)
                        and not _strips_comments(text, assignments) and not _anchored_multiline(pattern, flags)):
                    warnings.append(f'HE-007: {relative}:{call.lineno}: regex may match commented configuration; strip # comments or anchor at line start with re.MULTILINE')
            elements = {n.target.id for n in nodes if isinstance(n, (ast.For, ast.comprehension)) and isinstance(n.target, ast.Name) and isinstance(n.iter, ast.Call) and _name(n.iter.func) == 'split'}
            def string_value(node, seen=None):
                seen = set() if seen is None else seen
                if isinstance(node, ast.Constant):
                    return isinstance(node.value, str)
                if isinstance(node, ast.Name):
                    if node.id in elements:
                        return True
                    if node.id in assignments and node.id not in seen and assignments[node.id] is not None:
                        return string_value(assignments[node.id], seen | {node.id})
                return False
            def known_non_text(node, seen=None):
                seen = set() if seen is None else seen
                if isinstance(node, ast.Constant):
                    return not isinstance(node.value, str)
                if isinstance(node, (ast.List, ast.Tuple, ast.Set, ast.Dict, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                    return True
                if isinstance(node, ast.Call) and _name(node.func) in {'list', 'tuple', 'set', 'frozenset', 'dict', 'sorted', 'split', 'splitlines', 'keys', 'values', 'items', 'groups', 'loads'}:
                    return True
                if isinstance(node, ast.Name) and node.id in assignments and node.id not in seen and assignments[node.id] is not None:
                    return known_non_text(assignments[node.id], seen | {node.id})
                return False
            def text_value(node, seen=None):
                seen = set() if seen is None else seen
                if isinstance(node, ast.Constant):
                    return isinstance(node.value, str)
                if isinstance(node, ast.JoinedStr):
                    return True
                if isinstance(node, ast.Name):
                    if node.id in assignments and node.id not in seen and assignments[node.id] is not None:
                        return text_value(assignments[node.id], seen | {node.id})
                    return False
                if isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name) and node.func.id == 'str':
                        return True
                    if isinstance(node.func, ast.Attribute) and node.func.attr in {'strip', 'lstrip', 'rstrip', 'lower', 'upper', 'title', 'replace', 'format', 'decode', 'join', 'read', 'readline', 'read_text', 'group'}:
                        receiver = node.func.value
                        return node.func.attr == 'group' or not known_non_text(receiver)
                return False
            assertions = [n.test for n in nodes if isinstance(n, ast.Assert)]
            assertions += [n for n in nodes if isinstance(n, ast.Call) and _name(n.func) == 'assertIn']
            for check in assertions:
                pairs = []
                for part in ast.walk(check):
                    if isinstance(part, ast.Compare):
                        operands = [part.left] + part.comparators
                        pairs.extend((operands[i], operands[i + 1]) for i, op in enumerate(part.ops) if isinstance(op, (ast.In, ast.NotIn)))
                if isinstance(check, ast.Call) and _name(check.func) == 'assertIn' and len(check.args) >= 2:
                    pairs.append((check.args[0], check.args[1]))
                if any(string_value(left) and text_value(right) for left, right in pairs):
                    warnings.append(f'HE-008: {relative}:{check.lineno}: substring membership may accept a longer wrong value; compare complete values (strip() ==) or parse and compare per element')
            # Only report checks that actually assert stdout or file existence, not mere reads.
            calls = [node for node in nodes if isinstance(node, ast.Call)]
            call_names = {_name(call.func) for call in calls}
            for check in checks:
                parts = list(ast.walk(check))
                stdout = any(isinstance(part, ast.Attribute) and part.attr == 'stdout' or isinstance(part, ast.Name) and part.id == 'stdout' for part in parts)
                existence = any(isinstance(part, ast.Call) and _name(part.func) in {'exists', 'is_file', 'isfile'} for part in parts)
                if stdout and not any(name.startswith('assert_') and name not in {'assert_equal', 'assert_in'} for name in call_names) and not any(isinstance(part, ast.Attribute) and part.attr in {'returncode', 'called', 'call_count', 'call_args'} for node in checks for part in ast.walk(node)):
                    warnings.append(f'HE-006: {relative}:{check.lineno}: stdout-only check may miss side effects; assert the real call or resulting state')
                if existence and not call_names.intersection({'load', 'loads', 'verify', 'verify_signature', 'check_signature', 'digest', 'hexdigest'}):
                    warnings.append(f'HE-006: {relative}:{check.lineno}: file existence alone does not validate contents; parse the format and verify integrity or signatures')
    return list(dict.fromkeys(warnings))


def delegated_reward(root: Path, script: Path | None, *, rewardkit_output=False) -> str:
    target = script or root / 'tests'
    try:
        if not target.resolve().is_relative_to(root.resolve()):
            return 'unknown'
        module = target.is_dir()
        if module:
            target /= 'checks.py'
        if target.is_symlink() or not target.is_file():
            return 'unknown'
        tree = ast.parse(target.read_bytes())
        if not module and all(isinstance(stmt, ast.Pass) or
                              isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) for stmt in tree.body):
            return 'empty'
        grading = _PythonRewards(target.parent, rewardkit_output)
        grading.visit_block(tree.body, {'__name__': 'checks' if module else '__main__', '__file__': '/tests/' + target.name})
        if module:
            grading.rewardkit()
        if 'unconditional' in grading.writes:
            return 'unconditional'
        if 'unknown' in grading.writes:
            return 'unknown'
        return 'conditional' if 'conditional' in grading.writes else 'absent'
    except (OSError, ValueError, SyntaxError, RuntimeError):
        return 'unknown'


class _Result(Enum):
    PASS = auto()
    FAIL = auto()
    STATUS = auto()
    PROCESS = auto()
    SCORES = auto()


def _choice(condition, yes, no):
    if yes == no:
        return yes
    if isinstance(condition, (bool, int)):
        return yes if condition else no
    if condition in (_Result.STATUS, _Result.FAIL):
        yes, no = no, yes
    elif condition is not _Result.PASS:
        return None
    if _one(no):
        return 1
    if _one(yes) and str(no).strip() in ('0', '0.0', 'False'):
        return _Result.PASS
    return None


class _PythonRewards:
    def __init__(self, directory, rewardkit_output):
        self.directory = directory
        self.rewardkit_output = rewardkit_output
        self.writes = set()
        self.functions = {}
        self.active = set()
        self.steps = 0

    def rewardkit(self):
        config = self.directory / 'reward.toml'
        checks = self.directory / 'checks.py'
        if config.is_symlink() or checks.is_symlink() or not config.is_file() or not checks.is_file():
            self.writes.add('unknown')
            return None
        try:
            with config.open('rb') as stream:
                spec = tomllib.load(stream)
            tree = ast.parse(checks.read_bytes())
        except (OSError, ValueError, SyntaxError):
            self.writes.add('unknown')
            return None
        scoring = spec.get('scoring')
        rewards = spec.get('reward', [])
        if (not isinstance(scoring, dict) or not isinstance(rewards, list)
                or not isinstance(scoring.get('checks'), dict)
                or any(not isinstance(rule, dict) or rule.get('aggregation') != 'all-pass'
                       for rule in [scoring['checks'], *rewards])):
            self.writes.add('unknown')
            return None
        criteria = [fn for fn in tree.body if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
                    if any(_name(d.func if isinstance(d, ast.Call) else d).endswith('criterion')
                           for d in fn.decorator_list)]
        if not criteria:
            self.writes.add('unknown')
            return None
        if all(self.constant_pass(fn) for fn in criteria):
            self.writes.add('unconditional')
        self.writes.add('conditional')
        return _Result.SCORES

    def constant_pass(self, function):
        env = {}
        for stmt in function.body:
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
                continue
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                env[stmt.targets[0].id] = self.value(stmt.value, env)
            elif isinstance(stmt, ast.Return):
                result = stmt.value
                if isinstance(result, ast.Dict):
                    result = next((v for k, v in zip(result.keys, result.values)
                                   if isinstance(k, ast.Constant) and k.value == 'score'), None)
                return _one(self.value(result, env))
            else:
                return False
        return False

    def value(self, node, env):
        self.steps += 1
        if self.steps > 50000:
            raise ValueError('Python grading analysis exceeded its step limit')
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            return env.get(node.id)
        if isinstance(node, ast.Attribute):
            receiver = self.value(node.value, env)
            if node.attr == 'returncode' and receiver is _Result.PROCESS:
                return _Result.STATUS
            if node.attr == 'parent' and isinstance(receiver, str) and receiver.startswith('/tests/'):
                return '/tests'
        if isinstance(node, ast.BinOp):
            left, right = self.value(node.left, env), self.value(node.right, env)
            if isinstance(right, str) and len(right) < 4096 and (not isinstance(left, str) or len(left) < 4096):
                if isinstance(node.op, ast.Div):
                    return f'{left}/{right}'
                if isinstance(node.op, ast.Add) and not right.strip():
                    return left
                if isinstance(node.op, ast.Add) and isinstance(left, str):
                    return left + right
        if isinstance(node, ast.JoinedStr):
            parts = [part for part in node.values if not isinstance(part, ast.Constant) or part.value.strip()]
            if len(parts) == 1 and isinstance(parts[0], ast.FormattedValue):
                return self.value(parts[0].value, env)
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and key.value == 'reward':
                    return self.value(value, env)
        if isinstance(node, ast.Subscript) and self.value(node.slice, env) == 'reward':
            scores = self.value(node.value, env)
            return _Result.PASS if scores is _Result.SCORES else scores
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], (ast.Eq, ast.NotEq)):
            left, right = self.value(node.left, env), self.value(node.comparators[0], env)
            equal = isinstance(node.ops[0], ast.Eq)
            if left is _Result.STATUS and right == 0 or left is _Result.PASS and right == 1:
                return _Result.PASS if equal else _Result.FAIL
            if left is not None and right is not None and not isinstance(left, _Result) and not isinstance(right, _Result):
                return (left == right) == equal
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            operand = self.value(node.operand, env)
            if operand in (_Result.STATUS, _Result.FAIL):
                return _Result.PASS
            if operand is _Result.PASS:
                return _Result.FAIL
        if isinstance(node, ast.IfExp):
            condition = self.value(node.test, env)
            yes, no = self.value(node.body, env), self.value(node.orelse, env)
            return _choice(condition, yes, no)
        if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
            if _one(self.value(node.values[-1], env)):
                return 1
        if not isinstance(node, ast.Call):
            return None
        name = _name(node.func)
        receiver = self.value(node.func.value, env) if isinstance(node.func, ast.Attribute) else None
        first = node.args[0] if node.args else None
        if (receiver == 'rewardkit' and name == 'run' or env.get(name) == 'rewardkit.run'):
            if self.value(first, env) == '/tests':
                return self.rewardkit()
            self.writes.add('unknown')
        if name == 'main' and receiver == 'pytest':
            return _Result.STATUS
        if name in ('run', 'call') and receiver == 'subprocess' and isinstance(first, (ast.Tuple, ast.List)):
            args = [self.value(arg, env) for arg in first.elts]
            if args[:1] == ['pytest'] or args[1:3] == ['-m', 'pytest']:
                return _Result.PROCESS if name == 'run' else _Result.STATUS
        if name == 'all' and isinstance(first, ast.GeneratorExp) and len(first.generators) == 1:
            loop = first.generators[0]
            if not loop.ifs and self.value(loop.iter, env) is _Result.SCORES and isinstance(loop.target, ast.Name):
                return self.value(first.elt, {**env, loop.target.id: _Result.PASS})
        if name == 'values' and receiver is _Result.SCORES:
            return _Result.SCORES
        if name == 'dict':
            return next((self.value(kw.value, env) for kw in node.keywords if kw.arg == 'reward'), None)
        if name == 'get' and self.value(first, env) in ('reward', 'score'):
            if receiver is _Result.SCORES:
                return _Result.PASS
            if receiver is not None:
                return receiver
            if len(node.args) == 2 and _one(self.value(node.args[1], env)):
                return 1
        if name == 'open' and isinstance(node.func, ast.Attribute):
            return receiver
        if name == 'with_name' and isinstance(receiver, str):
            filename = self.value(first, env)
            if isinstance(filename, str):
                return str(Path(receiver).with_name(filename))
        if name in ('Path', 'join') and node.args:
            parts = [self.value(arg, env) for arg in node.args]
            if all(isinstance(part, str) for part in parts):
                return str(Path(*parts))
        if isinstance(node.func, ast.Name) and name in self.functions:
            function = self.functions[name]
            if len(function.body) == 1 and isinstance(function.body[0], ast.Return) and name not in self.active:
                self.active.add(name)
                result = self.value(function.body[0].value, self.arguments(function, node, env))
                self.active.remove(name)
                return result
        if name == 'read_text' and self.rewardkit_output and receiver == '/logs/verifier/reward.json':
            return _Result.SCORES
        if name in ('open', 'str', 'int', 'float', 'dumps', 'loads'):
            return self.value(first, env)
        return None

    def arguments(self, function, call, env):
        local = env.copy()
        args = function.args.args
        for arg, default in zip(reversed(args), reversed(function.args.defaults)):
            local[arg.arg] = self.value(default, env)
        for arg, value in zip(args, call.args):
            local[arg.arg] = self.value(value, env)
        for keyword in call.keywords:
            local[keyword.arg] = self.value(keyword.value, env)
        return local

    def call_guard(self, call, env, guard):
        name = _name(call.func)
        if name == 'check_call' or any(kw.arg == 'check' and self.value(kw.value, env) is True
                                       for kw in call.keywords):
            return _Result.PASS if self.value(call, env) is _Result.PROCESS else None
        if isinstance(call.func, ast.Name) and name in self.functions:
            function = self.functions[name]
            if any(isinstance(stmt, (ast.Assert, ast.Raise)) for stmt in function.body):
                return None
        return guard

    def visit_block(self, body, env, guard=True):
        for stmt in body:
            if isinstance(stmt, (ast.Import, ast.ImportFrom)):
                for alias in stmt.names:
                    env[alias.asname or alias.name] = (f'{stmt.module}.' if isinstance(stmt, ast.ImportFrom) else '') + alias.name
            elif isinstance(stmt, ast.FunctionDef):
                self.functions[stmt.name] = stmt
            elif isinstance(stmt, ast.Assert):
                test = self.value(stmt.test, env)
                if test is not True:
                    guard = test if test in (_Result.PASS, _Result.FAIL) else None
            elif isinstance(stmt, (ast.Assign, ast.AnnAssign)):
                result = self.value(stmt.value, env)
                if isinstance(stmt.value, ast.Call):
                    name = _name(stmt.value.func)
                    if name in self.functions or name in ('write', 'write_text', 'write_bytes', 'dump'):
                        self.call(stmt.value, env, guard)
                    guard = self.call_guard(stmt.value, env, guard)
                for target in stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]:
                    if isinstance(target, ast.Name):
                        env[target.id] = result
                    elif isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name):
                        env[target.value.id] = result if self.value(target.slice, env) == 'reward' else None
            elif isinstance(stmt, ast.For) and isinstance(stmt.iter, (ast.List, ast.Tuple)) and isinstance(stmt.target, ast.Name):
                for item in stmt.iter.elts:
                    env[stmt.target.id] = self.value(item, env)
                    self.visit_block(stmt.body, env, guard)
            elif isinstance(stmt, (ast.For, ast.While, ast.Match, ast.TryStar)):
                if any(isinstance(part, ast.Call) and _name(part.func) in ('write_text', 'write', 'dump', 'write_bytes')
                       for part in ast.walk(stmt)):
                    self.writes.add('unknown')
            elif isinstance(stmt, ast.With):
                for item in stmt.items:
                    if isinstance(item.optional_vars, ast.Name):
                        env[item.optional_vars.id] = self.value(item.context_expr, env)
                self.visit_block(stmt.body, env, guard)
            elif isinstance(stmt, ast.If):
                condition = self.value(stmt.test, env)
                if isinstance(condition, (bool, int)):
                    if self.visit_block(stmt.body if condition else stmt.orelse, env, guard):
                        return True
                    continue
                if stmt.orelse and list(map(ast.dump, stmt.body)) == list(map(ast.dump, stmt.orelse)):
                    if self.visit_block(stmt.body, env, guard):
                        return True
                    continue
                branches = [env.copy(), env.copy()]
                if condition is _Result.PASS:
                    guards = (_Result.PASS, _Result.FAIL)
                elif condition in (_Result.STATUS, _Result.FAIL):
                    guards = (_Result.FAIL, _Result.PASS)
                else:
                    guards = (None, None)
                exits = [self.visit_block(block, branch, test if guard is True else guard)
                         for block, branch, test in zip((stmt.body, stmt.orelse), branches, guards)]
                if all(exits):
                    return True
                if any(exits):
                    index = exits.index(False)
                    env.update(branches[index])
                    if guard is True:
                        guard = guards[index]
                else:
                    for key in branches[0].keys() | branches[1].keys():
                        left, right = (branch.get(key) for branch in branches)
                        env[key] = _choice(condition, left, right)
            elif isinstance(stmt, ast.Try):
                before = env.copy()
                self.visit_block(stmt.body + stmt.orelse, env, guard)
                for handler in stmt.handlers:
                    fallback = before.copy()
                    if not self.visit_block(handler.body, fallback, guard):
                        for key, value in fallback.items():
                            if _one(value):
                                env[key] = value
                self.visit_block(stmt.finalbody, env, guard)
            elif isinstance(stmt, (ast.Return, ast.Raise, ast.Expr)):
                call = stmt.exc if isinstance(stmt, ast.Raise) else stmt.value
                if isinstance(call, ast.Call):
                    self.call(call, env, guard)
                    if _name(call.func) in ('exit', 'quit'):
                        return True
                    guard = self.call_guard(call, env, guard)
                if not isinstance(stmt, ast.Expr):
                    return True
        return False

    def call(self, call, env, guard):
        name = _name(call.func)
        if isinstance(call.func, ast.Name) and name in self.functions and name not in self.active:
            function = self.functions[name]
            local = self.arguments(function, call, env)
            self.active.add(name)
            self.visit_block(function.body, local, guard)
            self.active.remove(name)
            return
        if name in ('exit', 'SystemExit') and call.args and isinstance(call.args[0], ast.Call):
            self.call(call.args[0], env, guard)
        if name in ('write_text', 'write_bytes', 'write') and isinstance(call.func, ast.Attribute):
            destination = call.func.value
            content = call.args[0] if call.args else next((kw.value for kw in call.keywords if kw.arg == 'data'), None)
        elif name == 'dump' and len(call.args) >= 2:
            content, destination = call.args[:2]
        elif name == 'print' and call.args:
            destination = next((kw.value for kw in call.keywords if kw.arg == 'file'), None)
            content = call.args[0]
        else:
            self.value(call, env)
            return
        path = self.value(destination, env)
        if not isinstance(path, str) or Path(path).name not in ('reward.txt', 'reward.json'):
            return
        if path.startswith('/') and Path(path).parent != Path('/logs/verifier'):
            return
        value = self.value(content, env)
        if guard is None and value is not _Result.PASS:
            self.writes.add('unknown')
        elif _one(value) or value in (_Result.FAIL, _Result.STATUS):
            self.writes.add('conditional' if guard is _Result.PASS else 'unconditional')
        elif value is _Result.PASS:
            self.writes.add('conditional')
        elif str(value).strip() not in ('0', '0.0', 'False'):
            self.writes.add('unknown')


def _one(value):
    if isinstance(value, (str, bytes)):
        try:
            value = json.loads(value)
        except ValueError:
            return False
        if isinstance(value, dict):
            value = value.get('reward')
    return value == 1
