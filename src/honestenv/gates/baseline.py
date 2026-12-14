"""Static factory policy checks independent of Harbor.

Headroom Policy: verifier.timeout_sec must be finite, positive, and at least
15 seconds. When metadata.expected_oracle_runtime_sec is finite and positive,
the timeout must also be at least three times that expected runtime.
"""

import ipaddress
import ast
import math
import re
import shlex
import tomllib
from urllib.parse import urlsplit

from ..types import GateReport, TaskPackage
from .python_verifier import python_verifier_warnings


PIN = re.compile(r"@sha256:[0-9a-fA-F]{64}$")
REWARD_ONE = re.compile(r"\b(?:echo\s+['\"]?1(?:\.0+)?['\"]?|printf\s+['\"]?1(?:\.0+)?(?:\\n)?['\"]?)\s*(?:>|\|)")


def delegated_verifier(root, script, artifacts):
    for line in script.splitlines():
        if line.lstrip().startswith('#'):
            continue
        match = re.search(r"\bpython(?:3(?:\.\d+)?)?\s+(?:-\w+\s+)*(?:/tests/|tests/|\./)([\w.-]+\.py)(?:\s|;|$)", line)
        if not match:
            continue
        try:
            source = (root / 'tests' / match.group(1)).read_text(encoding='utf-8')
            tree = ast.parse(source)
        except (OSError, UnicodeError, SyntaxError):
            continue
        # Require an actual write call, a reward path, a value of one, and
        # some conditional logic referencing the packaged artifact.
        calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
        writes = any(isinstance(call.func, ast.Attribute) and call.func.attr in {'write', 'write_text'} and call.args and isinstance(call.args[0], ast.Constant) and str(call.args[0].value).strip() in {'1', '1.0'} for call in calls)
        if writes and '/logs/verifier/reward.txt' in source and any(isinstance(node, (ast.If, ast.IfExp, ast.Assert)) for node in ast.walk(tree)) and any(isinstance(item, str) and (item in source or item.rsplit('/', 1)[-1].removesuffix('.py') in source) for item in artifacts):
            return True
    return False


def grep_warnings(script, artifacts):
    warnings = []
    for number, line in enumerate(script.splitlines(), 1):
        try:
            lexer = shlex.shlex(line, posix=True, punctuation_chars=';|&<>')
            lexer.whitespace_split = True
            words = list(lexer)
        except ValueError:
            continue
        for i, word in enumerate(words):
            if word != 'grep':
                continue
            args = []
            for arg in words[i + 1:]:
                if arg in {';', '|', '&&', '||', ')'}:
                    break
                args.append(arg)
            if not any(item in args for item in artifacts if isinstance(item, str)):
                continue
            options = [arg for arg in args if arg.startswith('-')]
            positional = [arg for arg in args if not arg.startswith('-')]
            if not positional:
                continue
            pattern = positional[0]
            if '--line-regexp' in options or any(not opt.startswith('--') and 'x' in opt[1:] for opt in options) or (pattern.startswith('^') and pattern.endswith('$')):
                continue
            warnings.append(f"HE-004: tests/test.sh:{number}: grep uses an unanchored pattern on a packaged artifact; use -Fx or ^...$")
    return warnings


def nondeterministic_material(script):
    """Inspect shell command positions; exemptions apply only to their own line.

    This is a conservative static shell check, not a shell interpreter. Dynamic
    command names and code passed to other interpreters are outside its scope.
    """
    findings, exemptions = [], []
    for number, line in enumerate(script.splitlines(), 1):
        # Locate real comments and active expansions without treating single
        # quoted text or escaped dollar signs as shell expansion.
        quote = None
        active = []
        comment = ''
        i = 0
        while i < len(line):
            char = line[i]
            if char == "\\" and quote != "'":
                active.extend('  ')
                i += 2
                continue
            if char in {"'", '"'} and (quote is None or quote == char):
                quote = char if quote is None else None
                active.append(' ')
            elif char == '#' and quote is None and (i == 0 or line[i - 1].isspace()):
                comment = line[i:]
                break
            else:
                active.append(char if quote != "'" else ' ')
            i += 1
        code = line[:i]
        expanded = ''.join(active)
        evidence = []
        if re.search(r"\$(?:RANDOM\b|\{RANDOM\b)", expanded):
            evidence.append('$RANDOM expansion')
        try:
            lexer = shlex.shlex(code, posix=True, punctuation_chars='();|&<>')
            lexer.whitespace_split = True
            words = list(lexer)
        except ValueError:
            words = []
        if any(re.search(r"/dev/(?:urandom|random)\b", word) for word in words):
            evidence.append('random device')
        # Substitutions execute even inside double quotes. Feed their command
        # bodies back through the same command-position check.
        for body in re.findall(r"\$\(([^()]*)\)|`([^`]*)`", expanded):
            nested, _ = nondeterministic_material(next((part for part in body if part), ''))
            if nested:
                evidence.append('nondeterministic command substitution')
        start = True
        for index, word in enumerate(words):
            if word in {';', ';;', '|', '||', '&', '&&', '(', ')'}:
                start = True
                continue
            if start and (re.match(r'^[A-Za-z_][A-Za-z_0-9]*=', word)
                          or word in {'if', 'then', 'elif', 'else', 'do', '!', 'env', 'command', 'exec'}):
                continue
            if not start:
                continue
            start = False
            command = word.rsplit('/', 1)[-1]
            if command == 'shuf':
                evidence.append('shuf command')
            if command == 'date':
                args = []
                for arg in words[index + 1:]:
                    if arg and all(char in '();|&<>' for char in arg):
                        break
                    args.append(arg)
                fixed = any(
                    (arg in {'-d', '--date', '-r', '--reference'} and n + 1 < len(args)
                     and bool(args[n + 1]))
                    or (arg.startswith(('--date=', '--reference=')) and bool(arg.split('=', 1)[1]))
                    or (arg.startswith(('-d', '-r')) and len(arg) > 2 and not arg.startswith('--'))
                    for n, arg in enumerate(args)
                )
                if not fixed:
                    evidence.append('date reads current time (no -d/--date/-r input)')
        # Keep the pre-existing Python entropy checks for embedded verifier code.
        if re.search(r'\b(?:import random|from random import|random\.|time\.time|datetime\.now)\b', expanded):
            evidence.append('Python randomness/current time')
        if not evidence:
            continue
        location = f'HE-003: tests/test.sh:{number}:'
        allow = re.fullmatch(r'#\s*honestenv-allow:\s*HE-003\s+\((.+)\)\s*', comment)
        if allow and allow.group(1).strip():
            exemptions.append(f'{location} exempted ({allow.group(1).strip()}): {", ".join(evidence)}')
        else:
            findings.append(f'{location} reward: nondeterministic test material: {", ".join(evidence)}; '
                            'use fixed inputs or a same-line # honestenv-allow: HE-003 (<reason>)')
    return findings, exemptions


def check_baseline(package: TaskPackage) -> GateReport:
    try:
        with (package.root / "task.toml").open("rb") as task_file:
            config = tomllib.load(task_file)
    except (OSError, UnicodeError, tomllib.TOMLDecodeError):
        return GateReport("factory", False, "Cannot parse task.toml")

    violations, script, artifacts = policy_findings(package, config, audit=False)
    rewards = list(REWARD_ONE.finditer(script))
    delegated = delegated_verifier(package.root, script, artifacts)
    references_artifact = any(isinstance(item, str) and (item in script or item.rsplit("/", 1)[-1].removesuffix(".py") in script) for item in artifacts)
    if not rewards and not delegated:
        violations.append("reward: no reward 1 write found")
    elif rewards:
        for reward in rewards:
            before = script[:reward.start()]
            condition = re.search(r"\bif\b((?:(?!\bfi\b).)*?)\bthen\b(?:(?!\b(?:fi|else|elif)\b).)*$", before, re.S)
            if not condition or not any(isinstance(item, str) and (item in condition.group(1) or item.rsplit("/", 1)[-1].removesuffix(".py") in condition.group(1)) for item in artifacts):
                violations.append("reward: reward 1 is not conditional on a check of a packaged artifact")
            if re.search(r"\bexit\s+[1-9][0-9]*\b", script[reward.end():]):
                violations.append("reward: reward 1 can be followed by a non-zero exit")
    if not references_artifact and not delegated:
        violations.append("reward: test does not reference a packaged artifact")
    nondeterministic, exemptions = nondeterministic_material(script)
    violations.extend(nondeterministic)
    details = "; ".join(violations) if violations else "Factory policy checks passed"
    if exemptions:
        details += "; " + "; ".join(exemptions)
    return GateReport("factory", not violations, details)


def policy_findings(package: TaskPackage, config: dict, *, audit: bool):
    violations = []

    def table(name):
        value = config.get(name, {})
        return value if isinstance(value, dict) else {}

    environment = table("environment")
    agent = table("agent")
    verifier = table("verifier")
    metadata = table("metadata")
    image = environment.get("docker_image")
    if image is not None and (not isinstance(image, str) or not PIN.search(image) or image.startswith("@")):
        violations.append("image: environment.docker_image must be digest-pinned")

    dockerfiles = []
    for name in ("environment/Dockerfile", "tests/Dockerfile"):
        path = package.root / name
        if not path.is_file():
            continue
        try:
            contents = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            violations.append(f"image: cannot read {name}")
            continue
        dockerfiles.append((name, contents))
        stages = set()
        for line in contents.splitlines():
            if audit and re.match(r"\s*from\s+\S+\s+import\s", line):
                continue
            match = re.match(r"\s*FROM\s+(?:--\S+\s+)*(\S+)(?:\s+AS\s+(\S+))?", line, re.I)
            if match:
                reference, stage = match.groups()
                if reference.lower() != "scratch" and reference.lower() not in stages and (not PIN.search(reference) or reference.startswith("@")):
                    violations.append(f"image: {name} FROM {reference} must be digest-pinned")
                if stage:
                    stages.add(stage.lower())
        if re.search(r"--network(?:=|\s+)host\b", contents, re.I):
            violations.append(f"network: {name} uses host networking")

    if verifier.get("environment_mode") != "separate":
        violations.append('verifier: environment_mode must be explicitly "separate"')
    mode = agent.get("network_mode", environment.get("network_mode", "public"))
    if mode == "allowlist":
        hosts = environment.get("allowed_hosts")
        if not isinstance(hosts, list) or not hosts or any(not isinstance(host, str) or not host.strip() or host.strip() in {"*", "0.0.0.0/0", "::/0"} for host in hosts):
            violations.append("network: allowlist must contain restricted allowed_hosts")
    elif mode != "no-network":
        violations.append("network: effective agent policy must be restricted")

    def positive_number(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0

    timeout = verifier.get("timeout_sec")
    expected = metadata.get("expected_oracle_runtime_sec")
    if not positive_number(timeout) or timeout < 15:
        violations.append("headroom: verifier.timeout_sec must be finite and at least 15 seconds")
    elif positive_number(expected) and timeout < 3 * expected:
        violations.append("headroom: verifier.timeout_sec must be at least three times expected oracle runtime")

    user = agent.get("user")
    if not isinstance(user, (str, int)) or isinstance(user, bool) or str(user).strip().lower() in {"", "root", "0"}:
        violations.append("agent: user must be present and non-root")

    script_path = package.root / "tests/test.sh"
    try:
        script = script_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        script = ""
        violations.append("reward: cannot read tests/test.sh")

    for name, contents in dockerfiles + [("tests/test.sh", script)]:
        category = "build-network" if audit and name.endswith("Dockerfile") else "test-network"
        for line in contents.splitlines():
            if line.lstrip().startswith("#") or not re.search(r"\b(?:curl|wget|git\s+clone|fetch|httpie)\b", line, re.I):
                continue
            urls = re.findall(r"(?:https?|git|ssh)://[^\s'\";]+", line, re.I)
            for url in urls:
                host = urlsplit(url).hostname
                try:
                    local = host is not None and ipaddress.ip_address(host).is_loopback
                except ValueError:
                    local = host is not None and host.lower() == "localhost"
                if not local:
                    violations.append(f"{category}: {name} fetches a public host")
            if not urls:
                target = re.search(r"\b(?:curl|wget|fetch|httpie|git\s+clone)\s+(?:-\S+\s+)*([^\s;]+)", line, re.I)
                if target:
                    host = target.group(1).split("/", 1)[0].split(":", 1)[0].split("@")[-1]
                    try:
                        local = ipaddress.ip_address(host.strip("[]")).is_loopback
                    except ValueError:
                        local = host.lower() == "localhost"
                    if not local:
                        violations.append(f"{category}: {name} fetches a public host")

    artifacts = config.get("artifacts", [])
    artifacts = artifacts if isinstance(artifacts, list) else []
    violations.extend(grep_warnings(script, artifacts))
    violations.extend(python_verifier_warnings(package.root))
    return violations, script, artifacts
