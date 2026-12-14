import re
import shlex
import subprocess
import tomllib
from dataclasses import dataclass, replace
from fnmatch import fnmatchcase
from glob import escape
from pathlib import Path

from .. import harbor_cli
from ..types import GateReport, TaskPackage
from .baseline import nondeterministic_material, policy_findings


def _report(name, failures, warnings):
    details = ["integrity: " + reason for reason in dict.fromkeys(failures)]
    details.extend("warning: " + reason for reason in dict.fromkeys(warnings))
    return GateReport(name, not failures, "; ".join(details) or "Audit checks passed")


def _validate_compose(root: Path, failures, warnings) -> bool:
    files = [root / "environment/docker-compose.yaml", root / "tests/docker-compose.yaml"]
    files.extend(root.glob("steps/*/tests/docker-compose.yaml"))
    files = [path for path in files if path.is_file()]
    if not files:
        return False

    from harbor.environments.docker import COMPOSE_PREBUILT_PATH
    from harbor.lint.compose import ComposeLoadError, _compose_env
    from harbor.lint.task import TaskConfig, TaskPaths, _compose_contexts

    config = tomllib.loads((root / "task.toml").read_text(encoding="utf-8"))
    if "schema_version" in config:
        config["schema_version"] = str(config["schema_version"])
    contexts = _compose_contexts(TaskConfig.model_validate(config), TaskPaths(root))
    probe = subprocess.run(
        ["docker", "compose", "config", "--no-env-resolution", "--help"],
        capture_output=True, text=True, timeout=30,
    )
    unsupported = "unknown flag: --no-env-resolution" in probe.stderr
    for path in files:
        command = [
            "docker", "compose", "--project-name", "harbor-lint", "--project-directory", str(path.parent),
            "--profile", "*", "-f", str(COMPOSE_PREBUILT_PATH), "-f", str(path), "config", "--quiet",
        ]
        if not unsupported:
            command.append("--no-env-resolution")
        for variables in contexts.get(path, [{}]):
            try:
                env = _compose_env(path, variables)
            except ComposeLoadError as error:
                failures.append(f"compose: {error}")
                return False
            result = subprocess.run(command, capture_output=True, text=True, env=env, timeout=30)
            if result.returncode:
                failures.append(f"compose: invalid merged configuration for {path.relative_to(root)}")
                return False
    if unsupported:
        warnings.append("host limitation: Docker Compose lacks --no-env-resolution; merged configuration validated")
    return unsupported


def check_audit_lint(package: TaskPackage) -> GateReport:
    warnings = []
    failures = []
    try:
        host_limitation = _validate_compose(package.root, failures, warnings)
        for extended in (False, True):
            label = "Harbor extend-all" if extended else "Harbor default"
            result = harbor_cli.lint(package.root, extend_select_all=extended)
            output = (result.stdout + "\n" + result.stderr).strip()
            lines = output.splitlines()
            findings = lines and all(re.search(r"\[[a-z][a-z0-9-]*\]\s+", line) for line in lines)
            if "Traceback" in output or (result.returncode and (result.returncode != 1 or not findings)):
                failures.append(f"{label}: lint process failed: {output or 'no diagnostic'}")
                continue
            for line in lines:
                if host_limitation and "[invalid-task-config] Docker Compose could not load" in line:
                    continue
                numeric_version = "[invalid-task-config] schema_version: Invalid configuration (string_type)" in line
                target = failures if "[invalid-task-config]" in line and not numeric_version else warnings
                target.append(f"{label}: {line}")
    except ValueError:
        failures.append("compose: invalid Harbor task configuration")
    except (OSError, subprocess.TimeoutExpired, ImportError) as error:
        failures.append(f"lint process failed: {error}")
    return _report("lint", failures, warnings)


def check_audit_baseline(package: TaskPackage) -> GateReport:
    with (package.root / "task.toml").open("rb") as task_file:
        config = tomllib.load(task_file)
    warnings, script, _ = policy_findings(package, config, audit=True)
    warnings.extend(nondeterministic_material(script)[0])
    failures = _reward_failures(script, warnings)
    return _report("factory", failures, warnings)


def _statements(script):
    lines = iter(script.replace("\\\n", "").splitlines())
    pattern = None
    command = []
    for line in lines:
        if pattern is not None or "case" in line or ";;" in line:
            line = re.sub(r"""(["'])([^"']*)\1(?=\s*\))""", lambda match: match[1] + escape(match[2]) + match[1], line)
        lexer = shlex.shlex(line, posix=True, punctuation_chars=";&|<>")
        lexer.whitespace_split = True
        words = list(lexer)
        if "<<" in words:
            end = words[words.index("<<") + 1].lstrip("-")
            if not any(body.lstrip("\t") == end for body in lines):
                raise ValueError("unterminated heredoc")
        if words and re.fullmatch(r"\w+\(\)\{", words[0]):
            words = [words[0][:-1], "{", *words[1:]]
        if words and words[0] == "function":
            words = [words[1].removesuffix("()") + "()", *words[2:]]
        elif len(words) > 1 and words[1] == "()":
            words = [words[0] + "()", *words[2:]]
        for word in words:
            if pattern is not None:
                if word == "esac" and not pattern:
                    pattern = None
                    yield word
                    continue
                prefix, closing, word = word.partition(")")
                pattern += prefix
                if not closing:
                    continue
                yield tuple(pattern.removeprefix("(").split("|"))
                pattern = None
                if not word:
                    continue
            if word == "in" and len(command) == 2 and command[0] == "case":
                yield command
                command = []
                pattern = ""
            elif word in (";", ";;", ";&", ";;&", "&&", "||"):
                if command:
                    yield command
                    command = []
                yield word
                if word in (";;", ";&", ";;&"):
                    pattern = ""
            elif not command and word in (
                "if", "then", "elif", "else", "fi", "{", "}", "while", "until", "do", "done", "esac",
            ):
                yield word
            elif not command and re.fullmatch(r"\w+\(\)", word):
                yield word
            else:
                command.append(word)
        if command and not (command[0] == "case" and len(command) == 2):
            yield command
            command = []
            yield ";"


@dataclass(frozen=True)
class _Path:
    success: bool = True
    check: bool | None = None
    reward: bool = False
    errexit: bool = False
    saved: tuple[str, bool] | None = None
    predicate: tuple[tuple[str, ...], bool] | None = None
    control: str | None = None
    explicit_failure: bool = False


class _RewardAnalysis:
    def __init__(self):
        self.failures = []
        self.functions = {}
        self.loop_values = {}
        self.unknown = False
        self.delegated = False
        self.wrote = False
        self.steps = 0

    def block(self, tokens, paths, *, condition=False):
        operator = ";"
        while tokens:
            token = tokens.pop()
            self.steps += 1
            if self.steps > 10000 or len(paths) > 128:
                raise ValueError("analysis limit")
            if isinstance(token, str) and token in (
                "then", "else", "elif", "fi", "}", "do", "done", ";;", ";&", ";;&", "esac",
            ):
                tokens.append(token)
                break
            if isinstance(token, str) and token in (";", "&&", "||"):
                operator = token
                continue
            active = {p for p in paths if not p.control and (operator == ";" or p.success == (operator == "&&"))}
            paths -= active
            if token == "if":
                active = self.branch(tokens, active)
            elif token == "{":
                active = self.block(tokens, active)
                if tokens.pop() != "}":
                    raise ValueError("missing }")
            elif isinstance(token, str) and token.endswith("()"):
                if tokens.pop() != "{":
                    raise ValueError("missing function body")
                body = tokens.copy()
                self.block(tokens, set())
                if active:
                    self.functions[token[:-2]] = body[len(tokens):]
                if tokens.pop() != "}":
                    raise ValueError("missing }")
            elif token in ("while", "until") or (isinstance(token, list) and token[0] == "for"):
                active = self.loop(token, tokens, active)
            elif isinstance(token, list) and token[0] == "case":
                active = self.case(token[1], tokens, active)
            elif isinstance(token, list):
                tested = condition or (tokens and tokens[-1] in ("&&", "||"))
                active = {result for path in active for result in self.command(token, path, tested)}
            else:
                raise ValueError("unsupported syntax")
            paths |= active
            operator = ";"
        return paths

    def loop(self, header, tokens, paths):
        result = set()
        if isinstance(header, list):
            if tokens.pop() != ";":
                raise ValueError("missing for separator")
            values = header[3:]
            if len(header) == 2 or any("$" in word or "`" in word for word in values):
                self.unknown = True
                result = paths.copy()
                values = [None]
            elif not values:
                result, paths = paths, set()
        else:
            condition = tokens.copy()
            tested = self.block(tokens, paths, condition=True)
            condition = condition[len(tokens):]
            paths = {p for p in tested if p.success == (header == "while")}
            result = tested - paths
            values = [None]
        if tokens.pop() != "do":
            raise ValueError("missing do")
        result = {replace(p, success=True, explicit_failure=False) for p in result}
        body = tokens.copy()
        outer_values = self.loop_values
        for index, value in enumerate(values or [None]):
            if isinstance(header, list):
                self.loop_values = outer_values.copy()
                for variable in ("$" + header[1], "${" + header[1] + "}"):
                    self.loop_values[variable] = variable if value is None else value
            paths = self.block(body.copy() if index else tokens, paths)
            if not index:
                body = body[len(tokens):]
            result.update(replace(p, control=None) for p in paths if p.control == "break")
            result.update(p for p in paths if p.control == "return")
            paths = {replace(p, control=None) for p in paths if p.control in (None, "continue")}
            if not paths:
                break
        self.loop_values = outer_values
        if tokens.pop() != "done":
            raise ValueError("missing done")
        if isinstance(header, list):
            return result | paths
        if paths:
            self.unknown = True
            tested = self.block(condition, paths, condition=True)
            result.update(replace(p, success=True, explicit_failure=False)
                          for p in tested if p.success != (header == "while"))
        return result

    def case(self, subject, tokens, paths):
        subject = self.loop_values.get(subject, subject)
        result = set()
        fallthrough = set()
        while tokens[-1] != "esac":
            patterns = tokens.pop()
            if not isinstance(patterns, tuple):
                raise ValueError("missing case pattern")
            matched = set()
            for path in paths.copy():
                status = self.status(subject, path) if "$" in subject else None
                if "$" not in subject or status is True:
                    value = "0" if status is True else subject
                    if not any(fnmatchcase(value, pattern) for pattern in patterns):
                        continue
                elif status is False and patterns == ("0",):
                    continue
                elif "*" not in patterns:
                    self.unknown = True
                    matched.add(path)
                    continue
                matched.add(path)
                paths.remove(path)
            branch = self.block(tokens, matched | fallthrough)
            fallthrough = set()
            if tokens[-1] == ";&":
                fallthrough = branch
            elif tokens[-1] == ";;&":
                paths |= branch
            else:
                result |= branch
            if tokens[-1] != "esac":
                tokens.pop()
        tokens.pop()
        return result | fallthrough | {replace(p, success=True) for p in paths}

    def branch(self, tokens, paths):
        result = set()
        while True:
            tested = self.block(tokens, paths, condition=True)
            if tokens.pop() != "then":
                raise ValueError("missing then")
            result |= self.block(tokens, {p for p in tested if p.success})
            paths = {p for p in tested if not p.success}
            delimiter = tokens.pop()
            if delimiter == "elif":
                continue
            if delimiter == "else":
                result |= self.block(tokens, paths)
                delimiter = tokens.pop()
            else:
                result |= {replace(p, success=True) for p in paths}
            if delimiter != "fi":
                raise ValueError("missing fi")
            return result

    def command(self, words, path, tested):
        name, *args = words
        path = replace(path, explicit_failure=False)
        if name == "!":
            return {replace(p, success=not p.success) for p in self.command(args, path, True)}
        if name in self.functions:
            results = self.block(self.functions[name].copy(), {path}, condition=tested)
            return {replace(p, control=None) if p.control == "return" else p for p in results}
        if name in ("break", "continue"):
            return {replace(path, control=name, success=True)}
        if name == "return":
            success = self.status(args[0] if args else "$?", path)
            if success is None:
                self.unknown = True
            return {replace(path, control="return", success=ok, explicit_failure=success is False)
                    for ok in (True, False) if success is None or success == ok}
        if name == "set":
            for arg in args:
                if re.fullmatch(r"[-+]\w*e\w*", arg):
                    path = replace(path, errexit=arg.startswith("-"))
        if name.endswith("=$?"):
            path = replace(path, saved=(name[:-3], path.success))
        elif re.fullmatch(r"\w+=\d+", name):
            variable, value = name.split("=")
            path = replace(path, saved=(variable, value == "0"))
        if name in ("exit", "false"):
            status = args[0] if args and name == "exit" else ("1" if name == "false" else "$?")
            success = self.status(status, path)
            if success is None:
                self.unknown = True
            if path.reward and success is False and (name == "exit" or not tested):
                self.failures.append("reward: reward 1 can be followed by a non-zero exit")
            if name == "exit" or (path.errexit and not tested):
                return set()
            return {replace(path, success=False, explicit_failure=True)}
        if name == "rm" and any(_reward_path(arg) for arg in args):
            path = replace(path, reward=False)
        if name in ("echo", "printf"):
            return {replace(self.write(name, args, path), success=True)}
        if name == "read":
            return {replace(path, success=ok) for ok in (True, False)}
        if name in ("[", "[[", "test"):
            args = [self.loop_values.get(arg, arg) for arg in args]
            return self.test(args if name == "test" else args[:-1], path)
        if name in ("eval", "source", ".", "trap") or "|" in words or "$(" in name:
            self.unknown = True
        command = " ".join(words)
        verifier = re.search(
            r"\bpytest\b|(?:/tests/|\b(?:verify|checks|test_)\w*)[\w./-]*\.(?:py|mjs|js)\b|\brewardkit\b",
            command, re.I,
        )
        executable = re.search(r"(?:^|[ /])(?:pytest|python[\d.]*|node|rewardkit|[\w.-]+\.py)(?: |$)", command)
        if verifier and executable and name not in ("trap", "rm", "chmod", "cp"):
            self.delegated = True
        elif not (tested and re.search(r"\b(?:python[\d.]*|grep|cmp|diff|verify|check)\b", name)):
            if tested and name not in ("true", ":", "set") and "=" not in name:
                self.unknown = True
                return {replace(path, success=ok, check=path.check if path.check is not None else True)
                        for ok in (True, False)}
            return {replace(path, success=True)}
        return {replace(path, success=ok, check=ok) for ok in (True, False) if ok or tested or not path.errexit}

    def write(self, name, args, path):
        for index, arg in enumerate(args[:-1]):
            if arg in (">", ">>", "|") and any(_reward_path(item) for item in args[index+1:]):
                value = args[:index]
                if name == "echo" and value and value[0] in ("-n", "-e", "-ne"):
                    value = value[1:]
                if name == "printf" and value and value[0].startswith(("%s", "%d")):
                    value = value[1:]
                if len(value) == 1 and re.fullmatch(r"1(?:\.0+)?(?:\\n)?", value[0]):
                    self.wrote = True
                    if path.check is None:
                        self.failures.append("reward: unconditional reward 1 write")
                    elif not path.check:
                        self.failures.append("reward: reward 1 after failed check")
                    path = replace(path, reward=True)
                elif value == ["0"]:
                    path = replace(path, reward=False)
                else:
                    self.unknown = True
        return path

    def test(self, args, path):
        if args and args[0] == "!":
            return {replace(p, success=not p.success) for p in self.test(args[1:], path)}
        if not args or (len(args) == 1 and "$" not in args[0]):
            return {replace(path, success=bool(args and args[0]))}
        if len(args) == 3 and args[1] in ("-eq", "=", "==", "-ne", "!="):
            left, operator, right = args
            equal = operator in ("-eq", "=", "==")
            if "$" not in left + right:
                return {replace(path, success=(left == right) == equal)}
            if right == "0":
                success = self.status(left, path)
                if success is None:
                    self.unknown = True
                return {replace(path, success=ok == equal, check=ok if left != "$?" else ok and path.check)
                        for ok in (True, False) if success is None or success == ok}
        predicate = tuple(args)
        if path.predicate and path.predicate[0] == predicate:
            return {replace(path, success=path.predicate[1])}
        return {replace(path, success=ok, predicate=(predicate, ok),
                        check=path.check if path.check is not None else ok) for ok in (True, False)}

    @staticmethod
    def status(value, path):
        if value == "$?":
            return path.success
        if value.isdecimal():
            return int(value) == 0
        if path.saved and value.strip("${}") == path.saved[0]:
            return path.saved[1]
        return None


def _reward_path(word):
    return word.endswith(("/reward.txt", "/reward.json")) or bool(re.fullmatch(r"\$\{?\w*reward\w*\}?", word, re.I))


def _reward_failures(script, warnings):
    analysis = _RewardAnalysis()
    try:
        tokens = list(_statements(script))
        tokens.reverse()
        remaining = analysis.block(tokens, {_Path()})
        if any(p.reward and not p.success and p.explicit_failure for p in remaining):
            analysis.failures.append("reward: reward 1 can be followed by a non-zero exit")
        if tokens:
            analysis.unknown = True
    except (ValueError, IndexError, RecursionError):
        analysis.unknown = True
    if analysis.unknown or not (analysis.wrote or analysis.delegated):
        warnings.append("reward: unknown shell control flow or reward source")
    elif analysis.delegated and not analysis.wrote:
        warnings.append("reward: delegated verifier, grading logic unchecked")
    return list(dict.fromkeys(analysis.failures))
