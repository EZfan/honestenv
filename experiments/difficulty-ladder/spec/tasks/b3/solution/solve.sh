#!/bin/sh
set -eu
cat > /app/sheet.py <<'PYTHON'
import json
import re
import sys


REFERENCE = re.compile(r"[A-Z]+[1-9][0-9]*")
NAME = re.compile(r"[A-Z]+")
LEVELS = [
    {"=", "<>", "<", "<=", ">", ">="},
    {"+", "-"},
    {"*", "/", "%"},
]


class SheetError(Exception):
    pass


def lex(source):
    tokens = []
    i = 0
    while i < len(source):
        ch = source[i]
        if ch in " \t\r\n":
            i += 1
            continue
        start = i
        if "0" <= ch <= "9":
            while i < len(source) and "0" <= source[i] <= "9":
                i += 1
            tokens.append(("INT", int(source[start:i])))
            continue
        if "A" <= ch <= "Z":
            while i < len(source) and (
                "A" <= source[i] <= "Z" or "0" <= source[i] <= "9"
            ):
                i += 1
            token = source[start:i]
            if REFERENCE.fullmatch(token):
                tokens.append(("REF", token))
            elif NAME.fullmatch(token):
                tokens.append(("NAME", token))
            else:
                raise SheetError("#PARSE!")
            continue
        pair = source[i:i+2]
        if pair in ("<>", "<=", ">="):
            tokens.append((pair, pair))
            i += 2
        elif ch in "+-*/%=<>():,":
            tokens.append((ch, ch))
            i += 1
        else:
            raise SheetError("#PARSE!")
    tokens.append(("EOF", None))
    return tokens


class Parser:
    def __init__(self, source):
        self.tokens = lex(source)
        self.pos = 0

    def peek(self):
        return self.tokens[self.pos][0]

    def take(self):
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def accept(self, kind):
        if self.peek() == kind:
            return self.take()
        return None

    def expect(self, kind):
        result = self.accept(kind)
        if result is None:
            raise SheetError("#PARSE!")
        return result[1]

    def primary(self):
        token = self.peek()
        if token == "INT":
            return ("int", self.take()[1])
        if token == "REF":
            first = self.take()[1]
            if self.accept(":"):
                second = self.expect("REF")
                return ("range", first, second)
            return ("ref", first)
        if token == "NAME":
            name = self.take()[1]
            self.expect("(")
            args = []
            if self.peek() != ")":
                args.append(self.expression())
                while self.accept(","):
                    args.append(self.expression())
            self.expect(")")
            return ("call", name, args)
        if self.accept("("):
            node = self.expression()
            self.expect(")")
            return node
        raise SheetError("#PARSE!")

    def unary(self):
        token = self.peek()
        if token in ("+", "-"):
            self.take()
            return ("unary", token, self.unary())
        return self.primary()

    def expression(self, level=0):
        if level == len(LEVELS):
            return self.unary()
        left = self.expression(level + 1)
        while self.peek() in LEVELS[level]:
            op = self.take()[0]
            right = self.expression(level + 1)
            left = ("binary", op, left, right)
        return left

    def parse(self):
        result = self.expression()
        self.expect("EOF")
        return result


def coordinates(address):
    column = 0
    index = 0
    while index < len(address) and "A" <= address[index] <= "Z":
        column = column * 26 + ord(address[index]) - ord("A") + 1
        index += 1
    row = int(address[index:])
    return column, row


def address(column, row):
    letters = []
    while column:
        column, remainder = divmod(column - 1, 26)
        letters.append(chr(ord("A") + remainder))
    return "".join(reversed(letters)) + str(row)


def scalar(value):
    if not isinstance(value, int):
        raise SheetError("#VALUE!")
    return value


class Evaluator:
    def __init__(self, cells):
        self.cells = cells
        self.active = set()

    def cell(self, name):
        if name in self.active:
            raise SheetError("#CYCLE!")
        self.active.add(name)
        try:
            value = self.cells.get(name, 0)
            if isinstance(value, int):
                return value
            node = Parser(value[1:]).parse()
            return scalar(self.evaluate(node))
        finally:
            self.active.remove(name)

    def rectangle(self, first, second):
        c1, r1 = coordinates(first)
        c2, r2 = coordinates(second)
        left, right = sorted((c1, c2))
        top, bottom = sorted((r1, r2))
        values = []
        for row in range(top, bottom + 1):
            for col in range(left, right + 1):
                values.append(self.cell(address(col, row)))
        return values

    def binary(self, op, lhs, rhs):
        a = scalar(self.evaluate(lhs))
        b = scalar(self.evaluate(rhs))
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op in ("/", "%"):
            if b == 0:
                raise SheetError("#DIV0!")
            if op == "/":
                return a // b
            return a % b
        if op == "=":
            return int(a == b)
        if op == "<>":
            return int(a != b)
        if op == "<":
            return int(a < b)
        if op == "<=":
            return int(a <= b)
        if op == ">":
            return int(a > b)
        return int(a >= b)

    def aggregate(self, name, args):
        values = []
        for arg in args:
            value = self.evaluate(arg)
            if isinstance(value, list):
                values.extend(value)
            else:
                values.append(value)
        if name == "SUM":
            return sum(values)
        if name == "MIN":
            return min(values)
        if name == "MAX":
            return max(values)
        if name == "COUNT":
            return len(values)
        return sum(values) // len(values)

    def logic(self, name, args):
        for arg in args:
            value = scalar(self.evaluate(arg))
            if name == "AND" and not value:
                return 0
            if name == "OR" and value:
                return 1
        return int(name == "AND")

    def call(self, name, args):
        fixed = {"ABS": 1, "IF": 3, "CLAMP": 3}
        aggregates = {"SUM", "MIN", "MAX", "COUNT", "AVG"}
        variable = aggregates | {"AND", "OR"}
        if name in fixed:
            if len(args) != fixed[name]:
                raise SheetError("#ARITY!")
        elif name in variable:
            if not args:
                raise SheetError("#ARITY!")
        else:
            raise SheetError("#NAME!")
        if name in aggregates:
            return self.aggregate(name, args)
        if name in ("AND", "OR"):
            return self.logic(name, args)
        if name == "IF":
            condition = scalar(self.evaluate(args[0]))
            chosen = args[1] if condition else args[2]
            return scalar(self.evaluate(chosen))
        if name == "ABS":
            return abs(scalar(self.evaluate(args[0])))
        value, low, high = [scalar(self.evaluate(arg)) for arg in args]
        return min(max(value, low), high)

    def evaluate(self, node):
        kind, *args = node
        if kind == "int":
            return args[0]
        if kind == "ref":
            return self.cell(args[0])
        if kind == "range":
            return self.rectangle(args[0], args[1])
        if kind == "unary":
            op, child = args
            value = scalar(self.evaluate(child))
            return value if op == "+" else -value
        if kind == "binary":
            return self.binary(*args)
        return self.call(*args)

    def query(self, name):
        try:
            return self.cell(name)
        except SheetError as exc:
            return str(exc)


def execute(data):
    values = []
    for query in data["queries"]:
        evaluator = Evaluator(data["cells"])
        values.append(evaluator.query(query))
    return {"values": values}


def main():
    data = json.load(sys.stdin)
    print(json.dumps(execute(data), sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
PYTHON
python /app/sheet.py < /app/tests/visible.json > /app/visible.out
