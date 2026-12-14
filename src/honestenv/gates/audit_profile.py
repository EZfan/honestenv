import operator
import os
import re
import shlex
import shutil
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
    failures = _reward_failures(script, warnings, package.root)
    return _report("factory", failures, warnings)


def _integer_expression(left, sign, right):
    if sign is None:
        return str(int(left))
    operation = operator.add if sign == "+" else operator.sub
    return str(operation(int(left), int(right)))


def _shell_line(line, lines, substitutions):
    stack = []
    quote = None
    start = 0
    parts = []
    while True:
        for match in re.finditer(r"""\\.|\$\(\(\s*(\d+)\s*(?:([+-])\s*(\d+)\s*)?\)\)|\$\(|\$|\(\)|"""
                                 r"""\bcase(?=\s+\S+\s+in\b)|\besac\b|"""
                                 r"""(?<!\S)(?:\d+|\{[a-zA-Z_]\w*})(?=>)|[()'"`#]""", line):
            token = match[0]
            if token == quote:
                if quote == '"' and re.match(r"\w", line[match.end():match.end()+1]):
                    prefix = line[start:match.start()]
                    parts.append(re.sub(r"\$([a-zA-Z_]\w*)$", r"${\1}", prefix))
                    start = match.start()
                quote = None
            elif token == "\\$" or (token == "$" and quote == "'"):
                parts.append(line[start:match.start()] + "\0literal")
                start = match.end()
            elif quote == "'" or token.startswith("\\"):
                continue
            elif not quote and token in ("'", '"'):
                quote = token
            elif token.startswith("$(("):
                parts.append(line[start:match.start()] + _integer_expression(*match.groups()))
                start = match.end()
            elif not quote and (token.isdecimal() or token.startswith("{")):
                parts.append(line[start:match.start()] + "\0fd" + token + " ")
                start = match.end()
            elif not quote and token == "#" and (not match.start() or line[match.start()-1] in " \t;|&("):
                line = line[:match.start()]
                break
            elif stack and not quote and token == stack[-1][0]:
                parts.append(line[start:match.start()])
                _, quote, outer, opening = stack.pop()
                body = "".join(parts)
                parts = outer
                if opening in ("(", "case"):
                    parts.extend((opening, body, token))
                else:
                    parts.append(f"$\0{len(substitutions)}\0")
                    substitutions.append(body)
                start = match.end()
            elif token in ("$(", "`") or (stack and not quote and token in ("(", "case")):
                parts.append(line[start:match.start()])
                closing = {"`": "`", "case": "esac"}.get(token, ")")
                stack.append((closing, quote, parts, token))
                parts = []
                quote = None
                start = match.end()
            elif not stack and not quote and token in ("(", ")"):
                parts.extend((line[start:match.start()], f" \0{token} "))
                start = match.end()
        if not stack:
            return "".join(parts) + line[start:]
        parts.append(line[start:] + "\n")
        line = next(lines, None)
        if line is None:
            raise ValueError("unterminated substitution")
        start = 0


def _statements(script, substitutions):
    lines = iter(script.replace("\\\n", "").splitlines())
    pattern = None
    command = []
    for line in lines:
        if re.search(r"\bfor\s*\(\(", line):
            while "))" not in line:
                continuation = next(lines, None)
                if continuation is None:
                    raise ValueError("missing arithmetic header")
                line += " " + continuation
            line = re.sub(r"\bfor\s*\(\((.*?)\)\)\s*;?", r"for '((\1))'; ", line)
        line = _shell_line(line, lines, substitutions)
        if pattern is not None or "case" in line or ";;" in line:
            line = re.sub(r"""(["'])([^"']*)\1(?=\s*\x00\))""", lambda match: match[1] + escape(match[2]) + match[1], line)
        lexer = shlex.shlex(line, posix=True, punctuation_chars=";&|<>")
        lexer.commenters = ""
        lexer.whitespace_split = True
        words = list(lexer)
        for index in range(len(words)):
            if words[index:index+2] == ["\0(", "\0("] and words[index+3:index+5] == ["\0)", "\0)"]:
                expression = words[index+2]
                if expression.isdecimal():
                    words[index:index+5] = ["false" if int(expression) == 0 else "true"]
                elif re.search(r"\+\+|--|=", expression):
                    words[index:index+5] = ["\0arithmetic", expression]
        for index, word in enumerate(words):
            if word != "<<":
                continue
            delimiter = words[index + 1]
            strip_tabs = delimiter.startswith("-")
            quoted = re.search(r"""<<-?\s*['"\\]""" + re.escape(delimiter.lstrip("-")), line)
            body = []
            for line in lines:
                if strip_tabs:
                    line = line.lstrip("\t")
                if line == delimiter.removeprefix("-"):
                    break
                body.append((line.replace("$", "\0literal") if quoted else line) + "\n")
            else:
                raise ValueError("unterminated heredoc")
            words[index + 1] = "".join(body)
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
                prefix, closing, word = word.removeprefix("\0").partition(")")
                pattern += prefix
                if not closing:
                    continue
                yield tuple(pattern.removeprefix("(").split("|"))
                pattern = None
                if not word:
                    continue
            if command and command[0] == "[[" and word in ("&&", "||"):
                yield [*command, "]]"]
                yield word
                command = ["[["]
            elif word == "in" and len(command) == 2 and command[0] == "case":
                yield command
                command = []
                pattern = ""
            elif word in ("\0(", "\0)", ";", ";;", ";&", ";;&", "&&", "||"):
                if word == "\0(" and command == ["!"]:
                    command = []
                    yield "!("
                    continue
                if command:
                    yield command
                    command = []
                yield word.removeprefix("\0")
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


_Descriptors = frozenset[tuple[str, str | None]]


@dataclass(frozen=True)
class _Path:
    success: bool = True
    command_not_found: bool = False
    check: bool | None = None
    reward: str | None = None
    argument: str | None = None
    errexit: bool = False
    saved: tuple[str, bool] | None = None
    predicate: tuple[tuple[str, ...], bool] | None = None
    control: str | None = None
    explicit_failure: bool = False
    variables: frozenset[tuple[str, str | None]] = frozenset()
    stdin: str | None = None
    descriptors: _Descriptors = frozenset({("1", None)})
    streams: tuple[tuple[str | None, str | None, _Descriptors, str | None], ...] = ()
    capture_buffer: str | None = ""
    captured: str | None = None

    def capture(self, redirects=(), *, piped=False):
        _, stdin, descriptors = _redirects(redirects, self, piped=piped)
        stream = self.stdin, self.capture_buffer, self.descriptors, descriptors["1"]
        descriptors["1"] = None
        return replace(self, streams=self.streams + (stream,), descriptors=frozenset(descriptors.items()),
                       stdin=self.stdin if stdin is None else stdin, capture_buffer="")

    def assign(self, name, value=None, *, unset=False):
        variables = dict(self.variables)
        if unset:
            variables[name] = None
        elif value is None or "$" in value:
            variables[name] = "\0unknown"
        else:
            variables[name] = value
        return replace(self, variables=frozenset(variables.items()))

    def resolve(self, word, *, output=False):
        if word in ("$1", "${1}"):
            return self.argument
        if "$" not in word:
            return word
        if re.fullmatch(r"\$\x00\d+\x00", word):
            return self.captured.rstrip("\n") if self.captured is not None else None
        suffix = re.fullmatch(r"(\$\{\w+\})([^$]+)", word)
        if suffix:
            value = self.resolve(suffix[1], output=output)
            return None if value is None else value + suffix[2]
        substring = re.fullmatch(r"\$\{(\w+):(0|[1-9]\d{0,8})(?::(0|[1-9]\d{0,8}))?}", word)
        if substring:
            value = self.resolve("$" + substring[1])
            if value is None:
                return None
            offset = int(substring[2])
            return value[offset:] if substring[3] is None else value[offset:offset + int(substring[3])]
        length = re.fullmatch(r"\${#(\w+)}", word)
        if length:
            value = self.resolve("$" + length[1])
            return str(len(value)) if value is not None else None
        match = re.fullmatch(r"\$(?:([a-zA-Z_]\w*)|\{(\w+)(?:(:?)([-+])([^$}]*))?\})", word)
        if not match:
            return None
        name, braced, colon, operator, operand = match.groups()
        variables = dict(self.variables)
        name = name or braced
        if output and not operator and name not in variables and name.isidentifier():
            if name in ("OPTIND", "LINENO", "RANDOM", "SECONDS", "BASH_SUBSHELL", "PIPESTATUS"):
                return None
            value = os.environ.get(name, "")
            return value if value in ("", "0", "1") else None
        if name not in variables or variables[name] == "\0unknown":
            return None
        value = variables[name]
        present = bool(value) if colon else value is not None
        if operator == "+":
            return operand if present else ""
        if operator == "-" and not present:
            return operand
        return value or ""


_REDIRECTS = (">", ">>", ">|", ">&", "<", "<<", "<<<", "&>")


def _compound(token):
    return token in ("(", "!(", "{", "if", "while", "until") or (
        isinstance(token, list) and token[0] in ("case", "for", "select")
    )


def _redirects(words, path, *, piped=False):
    args = []
    stdin = None
    descriptors = dict(path.descriptors)
    if piped:
        descriptors["1"] = None
    tokens = iter(words)
    for word in tokens:
        descriptor = "1"
        if word.startswith("\0fd"):
            descriptor = word[3:]
            word = next(tokens, None)
        if word not in _REDIRECTS:
            args.append(word)
            continue
        target = next(tokens, None)
        if target is None:
            raise ValueError("missing redirect target")
        if word in ("<<", "<<<"):
            stdin = target + ("\n" if word == "<<<" else "")
        elif word == "<":
            stdin = None
        else:
            target = path.resolve(target) or target
            source = target.removesuffix("-")
            if source.startswith("$"):
                source = "{" + source.strip("${}") + "}"
            if word == ">&" and (source.isdecimal() or source in descriptors):
                descriptors[descriptor] = descriptors.get(source, "")
                if target.endswith("-"):
                    descriptors[source] = ""
            else:
                descriptors[descriptor] = target
    return args, stdin, descriptors


def _output(name, args, stdin):
    if None in args:
        return None
    if name == "head" and args in (["-n0"], ["-n", "0"], ["-c", "0"]):
        return ""
    if name == "expr" and len(args) == 3 and args[1] in ("+", "-"):
        if all(re.fullmatch(r"-?[0-9]{1,100}", number) for number in args[::2]):
            return _integer_expression(*args) + "\n"
    if stdin is not None and "\0" not in stdin:
        if name == "cut" and len(args) == 1 and re.fullmatch(r"-c[1-9][0-9]{0,8}", args[0]) and stdin.isascii():
            index = int(args[0][2:]) - 1
            return "".join(line[index:index+1] + "\n" for line in stdin.splitlines())
        if name == "rev" and not args:
            return "\n".join(line[::-1] for line in stdin.split("\n"))
        if name == "tr" and len(args) == 2 and all(re.fullmatch(r"[a-zA-Z0-9]+", arg) for arg in args):
            if len(args[0]) == len(args[1]):
                return stdin.translate(str.maketrans(*args))
        if name == "sed" and len(args) == 1:
            substitution = re.fullmatch(r"s/([a-zA-Z0-9]+)/([a-zA-Z0-9]*)/(g?)", args[0])
            if substitution:
                pattern, replacement, global_flag = substitution.groups()
                if len(stdin) * max(1, len(replacement)) > 4096:
                    return None
                return "\n".join(line.replace(pattern, replacement, -1 if global_flag else 1)
                                 for line in stdin.split("\n"))
    if name == "date" and (not args or len(args) == 1 and re.fullmatch(r"\+(?:%[YymdHMSF]|[- /:])+", args[0])):
        return "\0date\n"
    if name == "tee" or (name == "cat" and args in ([], ["-"])):
        return stdin
    if name == "echo":
        if args and re.fullmatch(r"-[neE]+", args[0]):
            option, *args = args
            if "e" in option and any("\\" in arg for arg in args):
                return None
            if "n" in option:
                return " ".join(args)
        return " ".join(args) + "\n"
    if name == "printf" and args:
        template = args[0].replace("\\n", "\n")
        if "\\" in template:
            return None
        if len(args) == 1 and "%" not in template:
            return template
        if len(args) == 2 and re.fullmatch(r"[^%]*%[sd][^%]*", template):
            return template.replace("%d", "%s").replace("%s", args[1])
    if name == "seq" and (args == ["1"] or len(args) == 2 and args[0] == args[1] and args[0].isdecimal()):
        return args[0] + "\n"
    if name == "head" and args in (["-1"], ["-n1"], ["-n", "1"]) and stdin is not None:
        return "".join(stdin.splitlines(keepends=True)[:1])
    if name == "awk" and args and all(re.fullmatch(r"\w+=.*", arg) for arg in args[1:]):
        match = re.fullmatch(r"\s*BEGIN\s*\{\s*print\s+(0|[1-9][0-9]*|[a-z_]\w*)\s*;?\s*\}\s*", args[0])
        if match:
            return (match[1] if match[1].isdigit() else "") + "\n"
    if name in ("python", "python3") and len(args) == 2 and args[0] == "-c":
        match = re.fullmatch(r"print\(\s*([0-9]+)\s*(?:([+-])\s*([0-9]+))?\s*\)\s*;?\s*", args[1])
        if match:
            return _integer_expression(*match.groups()) + "\n"
    return None


_SHELL_BUILTINS = frozenset("""
    alias bg bind break builtin caller cd command compgen complete compopt continue declare dirs disown echo
    enable eval exec exit export false fc fg getopts hash help history jobs kill let local logout mapfile
    popd printf pushd pwd read readarray readonly return set shift shopt source suspend test times trap true
    type typeset ulimit umask unalias unset wait
""".split())


class _RewardAnalysis:
    def __init__(self, script, root):
        self.root = root
        self.can_lookup = True
        self.ignore_errexit = False
        self.bash = bool(re.match(r"#!.*\bbash\b", script))
        self.failures = []
        self.functions = {}
        self.substitutions = []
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
                "then", "else", "elif", "fi", "}", ")", "do", "done", ";;", ";&", ";;&", "esac",
            ):
                tokens.append(token)
                break
            if isinstance(token, str) and token in (";", "&&", "||"):
                operator = token
                continue
            active = {p for p in paths if not p.control and (operator == ";" or p.success == (operator == "&&"))}
            paths -= active
            tested = condition or bool(tokens and tokens[-1] in ("&&", "||"))
            if isinstance(token, list):
                assignment = len(token) == 1 and bool(re.match(r"\w+=.*\$\x00", token[0]))
                active = self.expand(token, active, tested and assignment)
            redirects, group_tested = self.group_suffix(tokens) if _compound(token) else ([], False)
            if isinstance(token, list) and token[0] in self.functions:
                for index, word in enumerate(token):
                    if word in (*_REDIRECTS, "|") or word.startswith("\0fd"):
                        token, redirects = token[:index], token[index:]
                        break
            if redirects:
                end = redirects.index("|") if "|" in redirects else len(redirects)
                pipeline = redirects[end+1:]
                active = {p.capture(redirects[:end], piped=bool(pipeline)) for p in active}
            if token == "if":
                active = self.branch(tokens, active)
            elif token in ("(", "!(", "{"):
                closing = "}" if token == "{" else ")"
                outer_ignore = self.ignore_errexit
                self.ignore_errexit = outer_ignore or group_tested or condition or token == "!("
                if closing == ")":
                    active = self.subshell(tokens, active, condition or token == "!(")
                    if token == "!(":
                        active = {replace(p, success=not p.success) for p in active}
                    elif not self.ignore_errexit:
                        active = {p for p in active if p.success or not p.errexit}
                else:
                    active = self.block(tokens, active)
                self.ignore_errexit = outer_ignore
                if tokens.pop() != closing:
                    raise ValueError("missing " + closing)
            elif isinstance(token, str) and token.endswith("()"):
                if tokens.pop() != "{":
                    raise ValueError("missing function body")
                body = tokens.copy()
                self.block(tokens, set())
                if active:
                    self.functions[token[:-2]] = body[len(tokens):]
                if tokens.pop() != "}":
                    raise ValueError("missing }")
            elif token in ("while", "until") or (isinstance(token, list) and token[0] in ("for", "select")):
                active = self.loop(token, tokens, active)
            elif isinstance(token, list) and token[0] == "case":
                active = self.case(token[1], tokens, active)
            elif isinstance(token, list):
                if assignment:
                    variable = token[0].split("=", 1)[0]
                    value = token[0].split("=", 1)[1]
                    active = {p.assign(variable, p.resolve(value)) for p in active if p.success or tested or not p.errexit}
                else:
                    active = {result for path in active for result in self.command(token, path, tested)}
                    if token[0] not in (":", "true", "set", "cd") and any(not p.command_not_found for p in active):
                        self.can_lookup = False
            else:
                raise ValueError("unsupported syntax")
            if redirects:
                restored = set()
                for path in active:
                    stdin, buffer, descriptors, destination = path.streams[-1]
                    parent = replace(path, streams=path.streams[:-1], stdin=stdin, capture_buffer=buffer,
                                     descriptors=descriptors)
                    output = path.capture_buffer
                    if destination is not None or not pipeline:
                        parent = self.write(destination, output, parent)
                        output = ""
                    restored.add(self.pipeline(pipeline, parent, output) if pipeline else parent)
                active = restored
            paths |= active
            operator = ";"
        return paths

    @staticmethod
    def group_suffix(tokens):
        depth = 1
        for index in range(len(tokens) - 1, 0, -1):
            if _compound(tokens[index]):
                depth += 1
            elif tokens[index] in (")", "}", "fi", "done", "esac"):
                depth -= 1
                if depth == 0:
                    redirect = tokens[index-1]
                    if isinstance(redirect, list) and (redirect[0] in (*_REDIRECTS, "|") or redirect[0].startswith("\0fd")):
                        redirects = tokens.pop(index-1)
                        index -= 1
                    else:
                        redirects = []
                    return redirects, index > 0 and tokens[index-1] in ("&&", "||")
        return [], False

    def expand(self, words, paths, tested):
        for word in words:
            if "\0" not in word:
                continue
            parameters = []
            for match in re.finditer(r"\$\{(?:(\w+)(:?)([-+=?]))?|\}|\$\x00(\d+)\x00", word):
                if match[0] == "}":
                    if parameters:
                        parameters.pop()
                    continue
                if not match[4]:
                    parameters.append(match.groups()[:3])
                    continue
                selected = paths.copy()
                for variable, colon, operator in parameters:
                    for path in selected.copy():
                        variables = dict(path.variables)
                        if variable not in variables or variables[variable] == "\0unknown":
                            self.unknown = True
                            selected.remove(path)
                        else:
                            value = variables[variable]
                            present = bool(value) if colon else value is not None
                            if present != (operator == "+"):
                                selected.remove(path)
                if not selected:
                    continue
                script = self.substitutions[int(match[4])]
                body = list(_statements(script, self.substitutions))
                expanded = self.subshell(body[::-1], selected, tested, capture=True)
                expanded = {replace(p, captured="1") if p.reward and body == [["cat", p.reward], ";"] else p
                            for p in expanded}
                for variable, _, operator in reversed(parameters):
                    if operator == "?":
                        expanded = set()
                    elif operator == "=":
                        expanded = {p.assign(variable, p.captured) for p in expanded}
                paths = (paths - selected) | expanded
        return paths

    def subshell(self, tokens, paths, tested, *, capture=False):
        functions = self.functions
        result = set()
        if not paths:
            self.block(tokens, set(), condition=tested)
        for index, path in enumerate(paths, 1):
            self.functions = functions.copy()
            body = tokens.copy() if index < len(paths) else tokens
            initial = replace(path.capture(), errexit=path.errexit and not self.bash, reward=None) if capture else path
            for child in self.block(body, {initial}, condition=tested):
                result.add(replace(path, success=child.success, check=child.check,
                                   reward=child.reward or (path.reward if capture else None),
                                   capture_buffer=path.capture_buffer if capture else child.capture_buffer,
                                   captured=child.capture_buffer if capture else path.captured,
                                   stdin=path.stdin if capture else child.stdin,
                                   explicit_failure=child.explicit_failure))
        self.functions = functions
        return result

    def loop(self, header, tokens, paths):
        result = set()
        if isinstance(header, list):
            if tokens.pop() != ";":
                raise ValueError("missing for separator")
            values = header[3:]
            if header[1].startswith("(("):
                initial, condition, _ = header[1][2:-2].replace(" ", "").split(";")
                comparison = re.fullmatch(r"(\w+)=(-?\d+);\1(<=|>=|==|!=|<|>)(-?\d+)", initial + ";" + condition)
                operators = {"<": operator.lt, ">": operator.gt, "==": operator.eq,
                             "<=": operator.le, ">=": operator.ge, "!=": operator.ne}
                if comparison:
                    _, left, relation, right = comparison.groups()
                    condition = "1" if operators[relation](int(left), int(right)) else "0"
                if condition == "0":
                    result, paths = paths, set()
                else:
                    self.unknown = True
                    values = [None]
            elif len(header) == 2 or any("$" in word or "`" in word for word in values):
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
        choices = paths.copy() if isinstance(header, list) and header[0] == "select" else None
        for index, value in enumerate(values or [None]):
            if choices is not None:
                result.update(paths)
                paths = choices.copy()
            if isinstance(header, list) and not header[1].startswith("(("):
                paths = {p.assign(header[1], value) for p in paths}
                self.loop_values = outer_values.copy()
                for variable in ("$" + header[1], "${" + header[1] + "}"):
                    self.loop_values[variable] = variable if value is None else value
            paths = self.block(body.copy() if index else tokens, paths)
            if not index:
                body = body[len(tokens):]
            result.update(replace(p, control=None) for p in paths if p.control == "break")
            result.update(p for p in paths if p.control in ("return", "exit"))
            paths = {replace(p, control=None) for p in paths if p.control in (None, "continue")}
            if not paths and choices is None:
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
        if path.command_not_found and not path.success:
            words = ["127" if word == "$?" else word for word in words]
        name, *args = words
        path = replace(path, explicit_failure=False, command_not_found=False)
        if name in ("command", "builtin") and args and not args[0].startswith("-"):
            return self.command(args, path, tested)
        if name == "!":
            return {replace(p, success=not p.success) for p in self.command(args, path, True)}
        if name in self.functions:
            argument = path.resolve(args[0]) if args else None
            if args and argument is None:
                status = self.status(args[0], path)
                if status is not None:
                    argument = "0" if status else "1"
            local = replace(path, argument=argument)
            results = self.block(self.functions[name].copy(), {local}, condition=tested)
            return {replace(p, argument=path.argument, control=None if p.control == "return" else p.control)
                    for p in results}
        if name in ("break", "continue"):
            return {replace(path, control=name, success=True)}
        if name == "return":
            success = self.status(args[0] if args else "$?", path)
            if success is None:
                self.unknown = True
            return {replace(path, control="return", success=ok, explicit_failure=success is False)
                    for ok in (True, False) if success is None or success == ok}
        if name == "\0arithmetic":
            mutation = re.fullmatch(r"(\w+)(\+\+|--)", args[0])
            if mutation:
                value = dict(path.variables).get(mutation[1])
                if value and value.isdecimal():
                    updated = int(value) + (1 if mutation[2] == "++" else -1)
                    return {path.assign(mutation[1], str(updated))}
            self.unknown = True
            return {replace(path, variables=frozenset(), saved=None)}
        if name == "set":
            for arg in args:
                if re.fullmatch(r"[-+]\w*e\w*", arg):
                    path = replace(path, errexit=arg.startswith("-"))
        if name == "cd" and "|" not in args:
            targets, _, _ = _redirects(args, path)
            if len(targets) == 1 and targets[0].startswith("/"):
                directory = Path(targets[0])
                normalized = os.path.normpath(directory)
                if directory.is_relative_to("/tests") and Path(normalized).is_relative_to("/tests"):
                    if (self.root / directory.relative_to("/")).is_dir():
                        return {replace(path.assign("PWD", normalized), success=True)}
                    if self.can_lookup and re.fullmatch(r"[/\w.-]+", targets[0]):
                        control = "exit" if path.errexit and not tested and not self.ignore_errexit else None
                        return {replace(path, success=False, control=control)}
                path = path.assign("PWD", normalized if directory.is_dir() else None)
            elif targets != ["."]:
                path = path.assign("PWD")
        elif name in ("pushd", "popd", "eval", "source", "."):
            path = path.assign("PWD")
        if name == "unset":
            for variable in args:
                path = path.assign(variable, unset=True)
            return {replace(path, success=True)}
        if name in ("export", "declare", "typeset", "local", "readonly") or all(re.match(r"\w+=", word) for word in words):
            for word in words:
                if re.match(r"\w+=", word):
                    variable, value = word.split("=", 1)
                    path = path.assign(variable, path.resolve(value))
        elif re.match(r"\w+=", name) or "$" in name:
            path = path.assign("PWD")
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
                return {replace(path, control="exit", success=success is not False)}
            return {replace(path, success=False, explicit_failure=True)}
        if name == "rm" and any(_reward_path(arg) for arg in args):
            path = replace(path, reward=None)
        if name == "exec" and "|" not in args:
            command, _, descriptors = _redirects(args, path)
            if not command:
                return {replace(path, descriptors=frozenset(descriptors.items()), success=True)}
            return self.command(args, path, tested)
        if name == "printf" and args[:1] == ["-v"] and len(args) >= 3 and "|" not in args:
            arguments, _, _ = _redirects(args[2:], path)
            value = _output(name, [path.resolve(word) for word in arguments], None)
            return {replace(path.assign(args[1], value), success=True)}
        if name == "read":
            names, source, _ = _redirects(args, path)
            stdin = path.stdin if source is None else source
            if stdin is not None:
                line, newline, rest = stdin.partition("\n")
                if len(names) == 1:
                    path = path.assign(names[0], line.strip())
                return {replace(path, stdin=rest if source is None else path.stdin, success=bool(newline))}
            for variable in names:
                path = path.assign(variable)
            return {replace(path, success=ok) for ok in (True, False)}
        if name in ("echo", "printf", "cat", "seq", "yes", "head", "tee", "awk", *_REDIRECTS) or (
            name in ("python", "python3") and args[:1] == ["-c"] and _output(name, args[:2], None) is not None
        ):
            return {replace(self.pipeline(words, path, path.stdin), success=True)}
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
        delegated = verifier and executable and name not in ("trap", "rm", "chmod", "cp")
        if delegated:
            self.delegated = True
        elif "|" not in words and self.missing_command(name, path):
            control = "exit" if path.errexit and not tested and not self.ignore_errexit else None
            return {replace(path, success=False, command_not_found=True, control=control)}
        elif name not in (":", "true", "set", "export") and (
            path.streams or dict(path.descriptors)["1"] is not None or "|" in words
            or any(word in _REDIRECTS for word in words)
        ):
            path = self.pipeline(words, path, path.stdin)
        if not delegated and not (tested and re.search(r"\b(?:python[\d.]*|grep|cmp|diff|verify|check)\b", name)):
            if tested and name not in ("true", ":", "set") and "=" not in name:
                self.unknown = True
                return {replace(path, success=ok, check=path.check if path.check is not None else True)
                        for ok in (True, False)}
            return {replace(path, success=True)}
        return {replace(path, success=ok, check=ok) for ok in (True, False) if ok or tested or not path.errexit}

    def missing_command(self, name, path):
        directory = path.resolve("$PWD")
        if not self.can_lookup or not directory or "PATH" in dict(path.variables):
            return False
        if name in self.functions or name in _SHELL_BUILTINS:
            return False
        if "command_not_found_handle" in self.functions or "BASH_ENV" in os.environ:
            return False
        if f"BASH_FUNC_{name}%%" in os.environ or "BASH_FUNC_command_not_found_handle%%" in os.environ:
            return False
        directory = Path(directory)
        roots = (self.root, directory)
        if directory.is_relative_to("/tests"):
            roots = (self.root / directory.relative_to("/"),)
        if re.fullmatch(r"[a-zA-Z_][\w.-]*", name):
            return shutil.which(name) is None and not any(
                (root / folder / name).exists()
                for folder in os.get_exec_path() if not os.path.isabs(folder)
                for root in roots
            )
        if re.fullmatch(r"(?:[\w.-]+/)+[\w.-]+", name) and ".." not in Path(name).parts:
            return not any((root / name).exists() for root in roots)
        return False

    def pipeline(self, words, path, stdin):
        while words:
            self.steps += 1
            if self.steps > 10000:
                raise ValueError("analysis limit")
            end = words.index("|") if "|" in words else len(words)
            stage = words[:end]
            words = words[end+1:]
            command, source, descriptors = _redirects(stage, path, piped=bool(words))
            destination = descriptors["1"]
            if source is not None:
                stdin = source
                if "<<<" in stage or "$" in source:
                    value = path.resolve(source[:-1])
                    stdin = None if value is None else value + "\n"
            for index, name in enumerate(command):
                if not re.match(r"\w+=", name):
                    break
            else:
                return path
            args = [path.resolve(word, output=True) for word in command[index+1:]]
            if name == "yes" and words[:1] == ["head"] and destination is None and None not in args:
                stdin = " ".join(args) + "\n"
                continue
            output = _output(name, args, stdin)
            if output is None and index == 0 and self.missing_command(name, path):
                output = ""
            self.can_lookup = False
            if name == "tee":
                for target in args:
                    if target and _reward_path(target):
                        path = self.write(target, output, path)
            if destination is not None or not words:
                path = self.write(destination, output, path)
            stdin = output if destination is None else ""
        return path

    def write(self, destination, value, path):
        if destination is None:
            if not path.streams:
                return path
            buffer = path.capture_buffer
            if buffer is None or value is None or len(buffer) + len(value) > 4096:
                return replace(path, capture_buffer=None)
            return replace(path, capture_buffer=buffer + value)
        if not _reward_path(destination):
            return path
        if value is None and not path.check:
            if path.check is None:
                self.failures.append("reward: unconditional write with unknown reward content")
            else:
                self.failures.append("reward: unknown reward content after failed check")
            return path
        if value is not None:
            value = value.strip()
        if value and re.fullmatch(r"1(?:\.0+)?", value):
            self.wrote = True
            if path.check is None:
                self.failures.append("reward: unconditional reward 1 write")
            elif not path.check:
                self.failures.append("reward: reward 1 after failed check")
            return replace(path, reward=destination)
        if value == "0":
            return replace(path, reward=None)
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
            values = path.resolve(left), path.resolve(right)
            if None not in values and (right != "0" or "$" not in left):
                return {replace(path, success=(values[0] == values[1]) == equal)}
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
        if value == "$1":
            value = path.argument or ""
        if value == "$?":
            return path.success
        if value.isdecimal():
            return int(value) == 0
        if path.saved and value.strip("${}") == path.saved[0]:
            return path.saved[1]
        return None


def _reward_path(word):
    return word.endswith(("/reward.txt", "/reward.json")) or bool(re.fullmatch(r"\$\{?\w*reward\w*\}?", word, re.I))


def _reward_failures(script, warnings, root):
    analysis = _RewardAnalysis(script, root)
    try:
        if "\0" in script:
            raise ValueError("invalid shell script")
        tokens = list(_statements(script, analysis.substitutions))
        tokens.reverse()
        remaining = analysis.block(tokens, {_Path().assign("PWD", os.getcwd())})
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
