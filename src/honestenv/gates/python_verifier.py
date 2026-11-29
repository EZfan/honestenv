"""Conservative heuristics for common weak Python verifier assertions."""

import ast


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
