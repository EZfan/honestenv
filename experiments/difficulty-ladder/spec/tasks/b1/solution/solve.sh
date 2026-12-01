#!/bin/sh
set -eu
cat > /app/language.py <<'PYTHON'
import json
import sys


KEYWORDS = {"let", "set", "print", "assert", "if", "else", "repeat"}
DOUBLE = {"==", "!=", "<=", ">=", "&&", "||"}
SINGLE = set("+-*/%!<>=(){},;")
LEVELS = [
    {"||"}, {"&&"}, {"==", "!="}, {"<", "<=", ">", ">="},
    {"+", "-"}, {"*", "/", "%"},
]


class LanguageError(Exception):
    def __init__(self, kind, offset):
        self.kind = kind
        self.offset = offset


def lex(source):
    tokens = []
    i = 0
    while i < len(source):
        ch = source[i]
        start = i
        if ch in " \t\r\n":
            i += 1
            continue
        if ch == "#":
            while i < len(source) and source[i] != "\n":
                i += 1
            continue
        if ch.isdigit():
            i += 1
            while i < len(source) and source[i].isdigit():
                i += 1
            tokens.append(("INT", int(source[start:i]), start))
            continue
        if ch.isalpha() or ch == "_":
            i += 1
            while i < len(source) and (
                source[i].isalnum() or source[i] == "_"
            ):
                i += 1
            word = source[start:i]
            tokens.append((word if word in KEYWORDS else "ID", word, start))
            continue
        pair = source[i:i+2]
        if pair in DOUBLE:
            tokens.append((pair, pair, i))
            i += 2
        elif ch in SINGLE:
            tokens.append((ch, ch, i))
            i += 1
        else:
            raise LanguageError("lex", i)
    tokens.append(("EOF", None, len(source)))
    return tokens


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def current(self):
        return self.tokens[self.pos]

    def take(self):
        token = self.current()
        self.pos += 1
        return token

    def accept(self, kind):
        if self.current()[0] == kind:
            return self.take()
        return None

    def expect(self, kind):
        token = self.accept(kind)
        if token is None:
            raise LanguageError("parse", self.current()[2])
        return token

    def primary(self):
        kind, value, offset = self.current()
        if kind == "INT":
            self.take()
            return ("int", value, offset)
        if kind == "ID":
            self.take()
            if self.accept("(") is None:
                return ("var", value, offset)
            args = []
            if self.current()[0] != ")":
                args.append(self.expression())
                while self.accept(",") is not None:
                    args.append(self.expression())
            self.expect(")")
            return ("call", value, offset, args)
        if self.accept("(") is not None:
            result = self.expression()
            self.expect(")")
            return result
        raise LanguageError("parse", offset)

    def unary(self):
        kind, _, offset = self.current()
        if kind in ("+", "-", "!"):
            self.take()
            return ("unary", kind, offset, self.unary())
        return self.primary()

    def expression(self, level=0):
        if level == len(LEVELS):
            return self.unary()
        left = self.expression(level + 1)
        while self.current()[0] in LEVELS[level]:
            op, _, offset = self.take()
            right = self.expression(level + 1)
            left = ("binary", op, offset, left, right)
        return left

    def block(self):
        self.expect("{")
        statements = []
        while self.current()[0] != "}":
            statements.append(self.statement())
        self.expect("}")
        return statements

    def statement(self):
        kind, _, offset = self.current()
        if kind in ("let", "set"):
            self.take()
            _, name, name_offset = self.expect("ID")
            self.expect("=")
            expr = self.expression()
            self.expect(";")
            return (kind, name, name_offset, expr)
        if kind in ("print", "assert"):
            self.take()
            expr = self.expression()
            self.expect(";")
            return (kind, offset, expr)
        if kind == "if":
            self.take()
            condition = self.expression()
            yes = self.block()
            no = self.block() if self.accept("else") else []
            return ("if", condition, yes, no)
        if kind == "repeat":
            self.take()
            count = self.expression()
            statements = self.block()
            return ("repeat", offset, count, statements)
        raise LanguageError("parse", offset)

    def program(self):
        result = []
        while self.current()[0] != "EOF":
            result.append(self.statement())
        return result


class Interpreter:
    def __init__(self):
        self.variables = {}
        self.output = []

    def call(self, name, offset, args):
        arities = {"abs": 1, "min": 2, "max": 2, "clamp": 3}
        if name not in arities:
            raise LanguageError("function", offset)
        if len(args) != arities[name]:
            raise LanguageError("arity", offset)
        values = [self.evaluate(arg) for arg in args]
        if name == "abs":
            return abs(values[0])
        if name == "min":
            return min(values)
        if name == "max":
            return max(values)
        x, lo, hi = values
        return min(max(x, lo), hi)

    def unary(self, op, node):
        value = self.evaluate(node)
        if op == "+":
            return value
        if op == "-":
            return -value
        return int(value == 0)

    def binary(self, op, offset, lhs, rhs):
        a = self.evaluate(lhs)
        if op == "&&":
            if a == 0:
                return 0
            return int(self.evaluate(rhs) != 0)
        if op == "||":
            if a != 0:
                return 1
            return int(self.evaluate(rhs) != 0)
        b = self.evaluate(rhs)
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op in ("/", "%"):
            if b == 0:
                raise LanguageError("zero", offset)
            if op == "/":
                return a // b
            return a % b
        if op == "==":
            return int(a == b)
        if op == "!=":
            return int(a != b)
        if op == "<":
            return int(a < b)
        if op == "<=":
            return int(a <= b)
        if op == ">":
            return int(a > b)
        return int(a >= b)

    def evaluate(self, node):
        kind, value, offset, *args = node
        if kind == "int":
            return value
        if kind == "var":
            if value not in self.variables:
                raise LanguageError("name", offset)
            return self.variables[value]
        if kind == "call":
            return self.call(value, offset, args[0])
        if kind == "unary":
            return self.unary(value, args[0])
        return self.binary(value, offset, args[0], args[1])

    def assignment(self, statement):
        kind, name, offset, node = statement
        exists = name in self.variables
        if kind == "let" and exists:
            raise LanguageError("duplicate", offset)
        if kind == "set" and not exists:
            raise LanguageError("name", offset)
        self.variables[name] = self.evaluate(node)

    def statement(self, statement):
        kind, *args = statement
        if kind in ("let", "set"):
            self.assignment(statement)
        elif kind == "print":
            value = self.evaluate(args[1])
            self.output.append(value)
        elif kind == "assert":
            if self.evaluate(args[1]) == 0:
                raise LanguageError("assert", args[0])
        elif kind == "if":
            condition, yes, no = args
            self.block(yes if self.evaluate(condition) else no)
        else:
            offset, count, body = args
            n = self.evaluate(count)
            if not 0 <= n <= 20:
                raise LanguageError("range", offset)
            for _ in range(n):
                self.block(body)

    def block(self, statements):
        for statement in statements:
            self.statement(statement)

    def run(self, source):
        error = None
        try:
            tokens = lex(source)
            tree = Parser(tokens).program()
            self.block(tree)
        except LanguageError as exc:
            error = {"kind": exc.kind, "at": exc.offset}
        return {
            "variables": self.variables,
            "output": self.output,
            "error": error,
        }


def main():
    source = json.load(sys.stdin)["source"]
    result = Interpreter().run(source)
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
PYTHON
python /app/language.py < /app/tests/visible.json > /app/visible.out
