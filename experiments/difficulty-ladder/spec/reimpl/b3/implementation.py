import json
import re
import sys


class SheetError(Exception):
    pass


def fail(code):
    raise SheetError(code)


def tokenize(text):
    tokens = []
    i = 0
    while i < len(text):
        c = text[i]
        if c in ' \t\r\n':
            i += 1
        elif '0' <= c <= '9':
            j = i + 1
            while j < len(text) and '0' <= text[j] <= '9':
                j += 1
            tokens.append(('INT', int(text[i:j])))
            i = j
        elif 'A' <= c <= 'Z':
            j = i + 1
            while j < len(text) and ('A' <= text[j] <= 'Z' or '0' <= text[j] <= '9'):
                j += 1
            word = text[i:j]
            if re.fullmatch(r'[A-Z]+[1-9][0-9]*', word):
                tokens.append(('REF', word))
            elif re.fullmatch(r'[A-Z]+', word):
                tokens.append(('NAME', word))
            else:
                fail('#PARSE!')
            i = j
        elif text[i:i + 2] in ('<>', '<=', '>='):
            tokens.append((text[i:i + 2], text[i:i + 2]))
            i += 2
        elif c in '+-*/%=<>() :,':
            tokens.append((c, c))
            i += 1
        else:
            fail('#PARSE!')
    tokens.append(('EOF', None))
    return tokens


class Parser:
    def __init__(self, text):
        self.tokens = tokenize(text)
        self.pos = 0

    def take(self, kind):
        if self.tokens[self.pos][0] != kind:
            fail('#PARSE!')
        token = self.tokens[self.pos]
        self.pos += 1
        return token[1]

    def parse(self):
        node = self.expr(0)
        self.take('EOF')
        return node

    def expr(self, min_precedence):
        if self.tokens[self.pos][0] in ('+', '-'):
            op = self.tokens[self.pos][0]
            self.pos += 1
            left = ('unary', op, self.expr(4))
        else:
            left = self.primary()
        precedence = {'=': 1, '<>': 1, '<': 1, '<=': 1, '>': 1, '>=': 1,
                      '+': 2, '-': 2, '*': 3, '/': 3, '%': 3}
        while True:
            op = self.tokens[self.pos][0]
            level = precedence.get(op, 0)
            if level < min_precedence or not level:
                break
            self.pos += 1
            right = self.expr(level + 1)
            left = ('binary', op, left, right)
        return left

    def primary(self):
        kind, value = self.tokens[self.pos]
        if kind == 'INT':
            self.pos += 1
            return ('int', value)
        if kind == 'REF':
            self.pos += 1
            if self.tokens[self.pos][0] == ':':
                self.pos += 1
                return ('range', value, self.take('REF'))
            return ('ref', value)
        if kind == 'NAME':
            self.pos += 1
            self.take('(')
            args = []
            if self.tokens[self.pos][0] != ')':
                args.append(self.expr(1))
                while self.tokens[self.pos][0] == ',':
                    self.pos += 1
                    args.append(self.expr(1))
            self.take(')')
            return ('call', value, args)
        if kind == '(':
            self.pos += 1
            node = self.expr(1)
            self.take(')')
            return node
        fail('#PARSE!')


def address_parts(address):
    i = 0
    col = 0
    while i < len(address) and 'A' <= address[i] <= 'Z':
        col = col * 26 + ord(address[i]) - ord('A') + 1
        i += 1
    return col, int(address[i:])


def address(col, row):
    letters = ''
    while col:
        col, rem = divmod(col - 1, 26)
        letters = chr(ord('A') + rem) + letters
    return letters + str(row)


class Sheet:
    def __init__(self, cells):
        self.cells = cells
        self.active = set()

    def cell(self, name):
        if name in self.active:
            fail('#CYCLE!')
        self.active.add(name)
        try:
            value = self.cells.get(name, 0)
            if isinstance(value, str):
                value = self.evaluate(Parser(value[1:]).parse())
                return self.scalar(value)
            return value
        finally:
            self.active.remove(name)

    @staticmethod
    def scalar(value):
        if isinstance(value, list):
            fail('#VALUE!')
        return value

    def evaluate(self, node):
        kind = node[0]
        if kind == 'int':
            return node[1]
        if kind == 'ref':
            return self.cell(node[1])
        if kind == 'range':
            c1, r1 = address_parts(node[1])
            c2, r2 = address_parts(node[2])
            return [self.cell(address(c, r)) for r in range(min(r1, r2), max(r1, r2) + 1)
                    for c in range(min(c1, c2), max(c1, c2) + 1)]
        if kind == 'unary':
            value = self.scalar(self.evaluate(node[2]))
            return value if node[1] == '+' else -value
        if kind == 'binary':
            a = self.scalar(self.evaluate(node[2]))
            b = self.scalar(self.evaluate(node[3]))
            op = node[1]
            if op == '+': return a + b
            if op == '-': return a - b
            if op == '*': return a * b
            if op in ('/', '%') and b == 0: fail('#DIV0!')
            if op == '/': return a // b
            if op == '%': return a % b
            if op == '=': return int(a == b)
            if op == '<>': return int(a != b)
            if op == '<': return int(a < b)
            if op == '<=': return int(a <= b)
            if op == '>': return int(a > b)
            return int(a >= b)
        name, args = node[1], node[2]
        arities = {'ABS': 1, 'IF': 3, 'CLAMP': 3, 'SUM': None, 'MIN': None,
                   'MAX': None, 'COUNT': None, 'AVG': None, 'AND': None, 'OR': None}
        if name not in arities:
            fail('#NAME!')
        expected = arities[name]
        if (expected is None and not args) or (expected is not None and len(args) != expected):
            fail('#ARITY!')
        if name == 'IF':
            condition = self.scalar(self.evaluate(args[0]))
            return self.scalar(self.evaluate(args[1] if condition else args[2]))
        if name == 'ABS':
            return abs(self.scalar(self.evaluate(args[0])))
        if name == 'CLAMP':
            value, low, high = (self.scalar(self.evaluate(arg)) for arg in args)
            return min(max(value, low), high)
        if name in ('AND', 'OR'):
            for arg in args:
                value = self.scalar(self.evaluate(arg))
                if name == 'AND' and not value: return 0
                if name == 'OR' and value: return 1
            return int(name == 'AND')
        values = []
        for arg in args:
            value = self.evaluate(arg)
            values.extend(value if isinstance(value, list) else [value])
        if name == 'SUM': return sum(values)
        if name == 'MIN': return min(values)
        if name == 'MAX': return max(values)
        if name == 'COUNT': return len(values)
        return sum(values) // len(values)


def main():
    data = json.load(sys.stdin)
    sheet = Sheet(data['cells'])
    values = []
    for query in data['queries']:
        try:
            values.append(sheet.cell(query))
        except SheetError as exc:
            values.append(str(exc))
    print(json.dumps({'values': values}, sort_keys=True, separators=(',', ':')))


if __name__ == '__main__':
    main()
