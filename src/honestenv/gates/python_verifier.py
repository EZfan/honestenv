"""Conservative heuristics for common weak Python verifier assertions."""

import ast
import json
import math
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
        if target.is_symlink() or not (module or target.is_file()):
            return 'unknown'
        grading = _PythonRewards(target.parent, rewardkit_output)
        if target.is_file():
            tree = ast.parse(target.read_bytes())
            if not module and all(isinstance(stmt, ast.Pass) or
                                  isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
                                  for stmt in tree.body):
                return 'empty'
            grading.visit_block(tree.body, {'__name__': 'checks' if module else '__main__',
                                           '__file__': '/tests/' + target.name})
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
    PATH = auto()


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


def _rewardkit_bindings(tree):
    imports = {}
    bindings = {'bool': bool}
    identities = {}
    for stmt in tree.body:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            for alias in stmt.names:
                if isinstance(stmt, ast.Import):
                    name = alias.asname or alias.name.split('.')[0]
                    source = alias.name if alias.asname else name
                else:
                    name = alias.asname or alias.name
                    source = f'{stmt.module}.{alias.name}' if not stmt.level else ''
                if source.split('.')[0] == 'rewardkit':
                    imports[name] = source
                bindings[name] = {'pathlib': 'pathlib', 'pathlib.Path': Path}.get(source)
                identities.pop(name, None)
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bindings[stmt.name] = None
            identities.pop(stmt.name, None)
            if (isinstance(stmt, ast.FunctionDef) and not stmt.decorator_list and len(stmt.args.args) == 1
                    and not stmt.args.posonlyargs and len(stmt.body) == 1 and isinstance(stmt.body[0], ast.Return)
                    and isinstance(stmt.body[0].value, ast.Name) and stmt.body[0].value.id == stmt.args.args[0].arg):
                identities[stmt.name] = stmt.lineno
        else:
            for node in ast.walk(stmt):
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                    bindings[node.id] = None
                    identities.pop(node.id, None)
    return imports, bindings, identities


def _imported_name(node, imports):
    if isinstance(node, ast.Attribute):
        base = _imported_name(node.value, imports)
        return f'{base}.{node.attr}' if base else ''
    return imports.get(_name(node), '')


def _criterion_name(node, imports):
    node = node.func if isinstance(node, ast.Call) else node
    return (_imported_name(node, imports) in ('rewardkit.criterion', 'rewardkit.session.criterion')
            or _name(node) == 'criterion' or _name(node).endswith('_criterion'))


def _rewardkit_number(value):
    if isinstance(value, (str, int, float)):
        value = float(value)
        if math.isfinite(value):
            return value
    raise ValueError('Invalid RewardKit number')


def _rewardkit_rule(rule, *, output=False):
    keys = {'aggregation', 'threshold', 'name', 'weights'} if output else {'aggregation', 'threshold'}
    if not isinstance(rule, dict) or set(rule) - keys:
        raise ValueError('Unsupported RewardKit scoring rule')
    aggregation = rule.get('aggregation', 'weighted-mean')
    if aggregation not in ('all-pass', 'all_pass', 'any-pass', 'any_pass', 'required-pass',
                            'required_pass', 'weighted-mean', 'weighted_mean', 'weighted-sum', 'threshold'):
        raise ValueError('Invalid RewardKit aggregation')
    return aggregation.replace('_', '-'), _rewardkit_number(rule.get('threshold', 0.5))


_BINARY_SCORE = (0.0, 1.0)
_UNKNOWN_SCORE = (-math.inf, math.inf)
_BUILTIN_CRITERIA = frozenset({
    'command_output_contains', 'command_output_matches', 'command_output_matches_regex',
    'command_succeeds', 'csv_cell_equals', 'diff_ratio', 'file_contains', 'file_contains_regex',
    'file_exists', 'file_matches', 'file_not_exists', 'files_equal', 'http_response_contains',
    'http_status_equals', 'image_similarity', 'image_size_equals', 'json_key_equals',
    'json_path_equals', 'sqlite_query_equals', 'trajectory_tool_not_used', 'trajectory_tool_used',
    'trajectory_turn_count', 'xlsx_cell_equals',
})


def _score_bounds(value):
    if value is _Result.PASS:
        return _BINARY_SCORE
    if isinstance(value, tuple):
        return value
    return (value, value) if isinstance(value, float) else _UNKNOWN_SCORE


def _rewardkit_aggregate(scores, rule):
    aggregation, threshold = rule
    if aggregation != 'weighted-sum' and any(weight < 0 for _, weight in scores):
        raise ValueError('Invalid RewardKit weight')
    bounds = [_score_bounds(value) for value, _ in scores]
    if aggregation in ('all-pass', 'required-pass', 'any-pass'):
        combine = any if aggregation == 'any-pass' else all
        low, high = (float(combine(value >= 1 for value in endpoints)) for endpoints in zip(*bounds))
        if low != high and aggregation == 'all-pass':
            return _Result.PASS
    else:
        weighted = [sorted((a * weight, b * weight))
                    for (a, b), (_, weight) in zip(bounds, scores) if weight]
        low = sum(a for a, _ in weighted)
        high = sum(b for _, b in weighted)
        if aggregation != 'weighted-sum':
            weight = sum(weight for _, weight in scores)
            if weight:
                low, high = low / weight, high / weight
        if math.isnan(low) or math.isnan(high):
            return _UNKNOWN_SCORE
        if aggregation == 'threshold':
            low, high = float(low >= threshold), float(high >= threshold)
    if low == high:
        return _rewardkit_number(low)
    return low, high


def _rewardkit_output(inputs, rewards, root, children):
    outputs = {}
    for output in rewards:
        rule = _rewardkit_rule(output, output=True)
        name = output.get('name')
        weights = output.get('weights', {})
        if root and (not isinstance(name, str) or not name or children and name in inputs):
            raise ValueError('Invalid RewardKit output name')
        if not root and name is not None or name in outputs:
            raise ValueError('Unexpected RewardKit output name')
        if not isinstance(weights, dict) or weights.keys() - inputs.keys():
            raise ValueError('Invalid RewardKit output weights')
        outputs[name] = rule, weights
    if root and children and 'reward' not in outputs:
        return None
    rule, weights = outputs.get('reward' if root else None, (_rewardkit_rule({}), {}))
    scores = [(value, _rewardkit_number(weights.get(name, 1.0))) for name, value in sorted(inputs.items())]
    if len(scores) == 1 and rule[0] == 'weighted-mean':
        value, weight = scores[0]
        if value is _Result.PASS and weight > 0:
            return value
    result = _rewardkit_aggregate(scores, rule)
    if isinstance(result, tuple):
        return tuple(round(bound, 4) for bound in result)
    return round(result, 4) if isinstance(result, float) else result


class _PythonRewards:
    def __init__(self, directory, rewardkit_output):
        self.directory = directory
        self.rewardkit_output = rewardkit_output
        self.writes = set()
        self.functions = {}
        self.active = set()
        self.steps = 0

    def rewardkit(self):
        try:
            reward = self.rewardkit_score(self.directory, {})
        except (OSError, ValueError, SyntaxError, OverflowError):
            reward = None
        if reward == 1.0 or reward == (1.0, 1.0):
            self.writes.add('unconditional')
        elif reward is _Result.PASS:
            self.writes.add('conditional')
        else:
            self.writes.add('unknown')
            return None
        return _Result.SCORES

    def rewardkit_score(self, directory, factories):
        root = directory == self.directory
        config = directory / 'reward.toml'
        paths = sorted(directory.iterdir())
        if any(path.is_symlink() for path in paths):
            raise ValueError('Unsupported RewardKit symlink')
        spec = tomllib.loads(config.read_text(encoding='utf-8')) if config.exists() else {}
        scoring = spec.get('scoring', {})
        rewards = spec.get('reward', [])
        if (set(spec) - {'scoring', 'reward'} or not isinstance(scoring, dict)
                or not isinstance(rewards, list) or not root and len(rewards) > 1):
            raise ValueError('Unsupported RewardKit configuration')
        inputs = {}
        for path in paths:
            if path.is_dir() or path == config:
                continue
            if path.suffix == '.toml':
                if {'judge', 'criterion'} & tomllib.loads(path.read_text(encoding='utf-8')).keys():
                    raise ValueError('Unsupported RewardKit judge')
            elif path.suffix == '.py':
                rule = _rewardkit_rule(scoring.get(path.stem, {}))
                scores = self.rewardkit_criteria(ast.parse(path.read_bytes()), rule[0] == 'all-pass', factories)
                if scores is None:
                    raise ValueError('Unsupported RewardKit registration')
                if scores:
                    inputs[path.stem] = _rewardkit_aggregate(scores, rule)
        if scoring.keys() - inputs.keys():
            raise ValueError('Unknown RewardKit scoring input')
        children = {}
        for path in paths:
            if path.is_dir() and not path.name.startswith(('.', '__')):
                score = self.rewardkit_score(path, factories)
                if score is not None:
                    children[path.name] = score
        if inputs.keys() & children.keys() or rewards and not (inputs or children):
            raise ValueError('Invalid RewardKit inputs')
        inputs.update(children)
        if not inputs:
            return None
        return _rewardkit_output(inputs, rewards, root, bool(children))

    def rewardkit_criteria(self, tree, all_pass, factories):
        imports, bindings, identities = _rewardkit_bindings(tree)
        functions = {}
        automatic = {}
        decorators = set()
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            active = [d for d in fn.decorator_list
                      if not (isinstance(d, ast.Name) and identities.get(d.id, fn.lineno) < fn.lineno)]
            criteria = [d for d in active if _criterion_name(d, imports)]
            if not criteria:
                continue
            if fn not in tree.body or fn.name in functions or isinstance(fn, ast.AsyncFunctionDef):
                return None
            decorator = criteria[0]
            decorators.add(decorator)
            target = decorator.func if isinstance(decorator, ast.Call) else decorator
            direct = _imported_name(target, imports) in ('rewardkit.criterion', 'rewardkit.session.criterion')
            if not direct and not (all_pass and imports and _name(target).endswith('_criterion')):
                return None
            options = {kw.arg: kw.value for kw in decorator.keywords} if isinstance(decorator, ast.Call) else {}
            if (isinstance(decorator, ast.Call) and decorator.args or set(options) - {'description', 'shared'}
                    or any(not isinstance(option, ast.Constant) for option in options.values())
                    or 'shared' in options and type(options['shared'].value) is not bool
                    or 'description' in options and not isinstance(options['description'].value, str)):
                return None
            args = fn.args
            if not args.args or args.posonlyargs or args.vararg or args.kwarg or args.kwonlyargs:
                return None
            value = self.criterion_value(fn, bindings)
            if not direct or len(active) != 1:
                if not all_pass or isinstance(value, float):
                    return None
                value = None
            parameters = [arg.arg for arg in args.args[1:]]
            functions[fn.name] = value, parameters
            if not parameters and ('shared' not in options or not options['shared'].value):
                automatic[fn.name] = (value, 1.0)

        factories.update(functions)
        registrations = []
        statements = {stmt.value for stmt in tree.body if isinstance(stmt, ast.Expr)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and _imported_name(node.value, imports).startswith('rewardkit'):
                return None
            if not isinstance(node, ast.Call) or node in decorators:
                continue
            qualified = _imported_name(node.func, imports)
            if not qualified.startswith('rewardkit.') or qualified in (
                    'rewardkit.run', 'rewardkit.Worker', 'rewardkit.WorkerError', 'rewardkit.WorkerSetupError'):
                continue
            if qualified == 'rewardkit.criterion' and all_pass and all(v is None for v, _ in functions.values()):
                continue
            name = qualified.rsplit('.', 1)[-1]
            options = {kw.arg: kw.value for kw in node.keywords}
            if name in factories:
                value, parameters = factories[name]
                if all_pass and value is None:
                    registrations.append((None, 1.0))
                    continue
                if (len(node.args) > len(parameters)
                        or set(options) - {'weight', 'name', 'isolated'} != set(parameters[len(node.args):])):
                    return None
            elif name in _BUILTIN_CRITERIA and qualified in (f'rewardkit.{name}', f'rewardkit.criteria.{name}'):
                value = _BINARY_SCORE
            else:
                return None
            if node not in statements:
                return None
            weight = _rewardkit_number(ast.literal_eval(options['weight'])) if 'weight' in options else 1.0
            automatic.pop(name, None)
            registrations.append((value, weight))
        return [*automatic.values(), *registrations]

    def criterion_value(self, function, bindings):
        env = bindings.copy()
        env.update((arg.arg, None) for arg in function.args.args)
        env[function.args.args[0].arg] = _Result.PATH
        for stmt in function.body:
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
                continue
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                env[stmt.targets[0].id] = self.criterion_expression(stmt.value, env)
            elif isinstance(stmt, ast.Return):
                result = stmt.value
                if isinstance(result, ast.Dict):
                    fields = {key.value: value for key, value in zip(result.keys, result.values)
                              if isinstance(key, ast.Constant)}
                    if len(fields) != len(result.keys) or fields.keys() - {'score', 'reasoning', 'confidence', 'model'}:
                        raise ValueError('Unsupported RewardKit result')
                    if 'confidence' in fields and not 0 <= _rewardkit_number(ast.literal_eval(fields['confidence'])) <= 1:
                        raise ValueError('Invalid RewardKit confidence')
                    result = fields.get('score')
                value = self.criterion_expression(result, env)
                return value if isinstance(value, (float, tuple)) else None
            else:
                return None
        return None

    def criterion_expression(self, node, env):
        self.step()
        if isinstance(node, (ast.Constant, ast.Name)):
            value = self.value(node, env)
            return _rewardkit_number(value) if type(value) in (float, int, bool) else value
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            if self.criterion_expression(node.left, env) is _Result.PATH:
                return _Result.PATH
        if isinstance(node, ast.UnaryOp):
            value = self.criterion_expression(node.operand, env)
            if isinstance(node.op, ast.Not):
                return float(not value) if isinstance(value, float) else _BINARY_SCORE
            if isinstance(node.op, (ast.USub, ast.UAdd)) and isinstance(value, float):
                return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.IfExp):
            condition = self.criterion_expression(node.test, env)
            if isinstance(condition, float):
                return self.criterion_expression(node.body if condition else node.orelse, env)
            yes = self.criterion_expression(node.body, env)
            no = self.criterion_expression(node.orelse, env)
            if yes == no:
                return yes
            a, b = _score_bounds(yes), _score_bounds(no)
            return min(a[0], b[0]), max(a[1], b[1])
        if isinstance(node, ast.Compare):
            operands = [self.criterion_expression(part, env) for part in (node.left, *node.comparators)]
            if all(isinstance(value, (float, str)) for value in operands):
                value = self.value(node, env)
                if isinstance(value, bool):
                    return float(value)
            return _BINARY_SCORE
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Lambda) and not (node.args or node.keywords):
                args = node.func.args
                if not (args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg) and len(args.args) == len(args.defaults):
                    local = {arg.arg: self.criterion_expression(default, env)
                             for arg, default in zip(args.args, args.defaults)}
                    return self.criterion_expression(node.func.body, {**env, **local})
            if isinstance(node.func, ast.Attribute):
                receiver = self.criterion_expression(node.func.value, env)
                if node.func.attr == 'Path' and receiver == 'pathlib':
                    return _Result.PATH
                if node.func.attr in ('exists', 'is_file', 'is_dir') and receiver is _Result.PATH:
                    return _BINARY_SCORE
            elif isinstance(node.func, ast.Name):
                if env.get(node.func.id) is Path:
                    return _Result.PATH
                if env.get(node.func.id) is bool:
                    return _BINARY_SCORE
        return None

    def step(self):
        self.steps += 1
        if self.steps > 50000:
            raise ValueError('Python grading analysis exceeded its step limit')

    def value(self, node, env):
        self.step()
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
