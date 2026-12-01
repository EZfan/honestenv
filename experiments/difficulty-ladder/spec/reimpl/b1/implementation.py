import json
import sys


class LanguageError(Exception):
    def __init__(self, kind, at):
        self.kind = kind
        self.at = at


KEYWORDS = {'let', 'set', 'print', 'assert', 'if', 'else', 'repeat'}
TWO = {'==', '!=', '<=', '>=', '&&', '||'}
ONE = set('+-*/%!<>=(){},;')


def tokenize(source):
    tokens = []
    i = 0
    while i < len(source):
        c = source[i]
        if c in ' \t\r\n':
            i += 1
        elif c == '#':
            while i < len(source) and source[i] != '\n':
                i += 1
        elif '0' <= c <= '9':
            start = i
            while i < len(source) and '0' <= source[i] <= '9':
                i += 1
            tokens.append(('INT', source[start:i], start))
        elif 'A' <= c <= 'Z' or 'a' <= c <= 'z' or c == '_':
            start = i
            i += 1
            while i < len(source) and ('A' <= source[i] <= 'Z' or 'a' <= source[i] <= 'z' or '0' <= source[i] <= '9' or source[i] == '_'):
                i += 1
            word = source[start:i]
            tokens.append((word if word in KEYWORDS else 'ID', word, start))
        elif source[i:i + 2] in TWO:
            tokens.append((source[i:i + 2], source[i:i + 2], i))
            i += 2
        elif c in ONE:
            tokens.append((c, c, i))
            i += 1
        else:
            raise LanguageError('lex', i)
    tokens.append(('EOF', '', len(source)))
    return tokens


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.i = 0

    def take(self, kind):
        token = self.tokens[self.i]
        if token[0] != kind:
            raise LanguageError('parse', token[2])
        self.i += 1
        return token

    def program(self):
        statements = []
        while self.tokens[self.i][0] != 'EOF':
            statements.append(self.statement())
        return statements

    def block(self):
        self.take('{')
        statements = []
        while self.tokens[self.i][0] not in ('}', 'EOF'):
            statements.append(self.statement())
        self.take('}')
        return statements

    def statement(self):
        token = self.tokens[self.i]
        kind = token[0]
        if kind in ('let', 'set'):
            self.i += 1
            name = self.take('ID')
            self.take('=')
            expr = self.expr()
            self.take(';')
            return (kind, name, expr)
        if kind in ('print', 'assert'):
            self.i += 1
            expr = self.expr()
            self.take(';')
            return (kind, token, expr)
        if kind == 'if':
            self.i += 1
            condition = self.expr()
            yes = self.block()
            no = []
            if self.tokens[self.i][0] == 'else':
                self.i += 1
                no = self.block()
            return (kind, condition, yes, no)
        if kind == 'repeat':
            self.i += 1
            count = self.expr()
            return (kind, token, count, self.block())
        raise LanguageError('parse', token[2])

    def expr(self, level=0):
        levels = (('||',), ('&&',), ('==', '!='), ('<', '<=', '>', '>='), ('+', '-'), ('*', '/', '%'))
        if level == len(levels):
            return self.unary()
        left = self.expr(level + 1)
        while self.tokens[self.i][0] in levels[level]:
            op = self.tokens[self.i]
            self.i += 1
            left = ('binary', op, left, self.expr(level + 1))
        return left

    def unary(self):
        token = self.tokens[self.i]
        if token[0] in ('+', '-', '!'):
            self.i += 1
            return ('unary', token, self.unary())
        if token[0] == 'INT':
            self.i += 1
            return ('int', token[1])
        if token[0] == 'ID':
            self.i += 1
            if self.tokens[self.i][0] != '(':
                return ('var', token)
            self.i += 1
            args = []
            if self.tokens[self.i][0] != ')':
                args.append(self.expr())
                while self.tokens[self.i][0] == ',':
                    self.i += 1
                    args.append(self.expr())
            self.take(')')
            return ('call', token, args)
        if token[0] == '(':
            self.i += 1
            result = self.expr()
            self.take(')')
            return result
        raise LanguageError('parse', token[2])


class Interpreter:
    def __init__(self):
        self.variables = {}
        self.output = []

    def evaluate(self, node):
        kind = node[0]
        if kind == 'int':
            return int(node[1])
        if kind == 'var':
            token = node[1]
            if token[1] not in self.variables:
                raise LanguageError('name', token[2])
            return self.variables[token[1]]
        if kind == 'call':
            token, args = node[1:]
            arities = {'abs': 1, 'min': 2, 'max': 2, 'clamp': 3}
            name = token[1]
            if name not in arities:
                raise LanguageError('function', token[2])
            if len(args) != arities[name]:
                raise LanguageError('arity', token[2])
            values = [self.evaluate(arg) for arg in args]
            if name == 'abs':
                return abs(values[0])
            if name == 'min':
                return min(values)
            if name == 'max':
                return max(values)
            return min(max(values[0], values[1]), values[2])
        if kind == 'unary':
            op = node[1][0]
            value = self.evaluate(node[2])
            return +value if op == '+' else -value if op == '-' else int(value == 0)
        op = node[1][0]
        left = self.evaluate(node[2])
        if op == '&&' and left == 0:
            return 0
        if op == '||' and left != 0:
            return 1
        right = self.evaluate(node[3])
        if op in ('/', '%') and right == 0:
            raise LanguageError('zero', node[1][2])
        if op == '+': return left + right
        if op == '-': return left - right
        if op == '*': return left * right
        if op == '/': return left // right
        if op == '%': return left % right
        if op == '<': return int(left < right)
        if op == '<=': return int(left <= right)
        if op == '>': return int(left > right)
        if op == '>=': return int(left >= right)
        if op == '==': return int(left == right)
        if op == '!=': return int(left != right)
        return int(right != 0)

    def execute(self, statements):
        for statement in statements:
            kind = statement[0]
            if kind in ('let', 'set'):
                token = statement[1]
                exists = token[1] in self.variables
                if kind == 'let' and exists:
                    raise LanguageError('duplicate', token[2])
                if kind == 'set' and not exists:
                    raise LanguageError('name', token[2])
                self.variables[token[1]] = self.evaluate(statement[2])
            elif kind == 'print':
                self.output.append(self.evaluate(statement[2]))
            elif kind == 'assert':
                if self.evaluate(statement[2]) == 0:
                    raise LanguageError('assert', statement[1][2])
            elif kind == 'if':
                self.execute(statement[2] if self.evaluate(statement[1]) else statement[3])
            else:
                count = self.evaluate(statement[2])
                if not 0 <= count <= 20:
                    raise LanguageError('range', statement[1][2])
                for _ in range(count):
                    self.execute(statement[3])


def main():
    if hasattr(sys, 'set_int_max_str_digits'):
        sys.set_int_max_str_digits(0)
    source = json.load(sys.stdin)['source']
    interpreter = Interpreter()
    error = None
    try:
        program = Parser(tokenize(source)).program()
        interpreter.execute(program)
    except LanguageError as exc:
        error = {'kind': exc.kind, 'at': exc.at}
    result = {'variables': interpreter.variables, 'output': interpreter.output, 'error': error}
    print(json.dumps(result, sort_keys=True, separators=(',', ':')))


if __name__ == '__main__':
    main()
