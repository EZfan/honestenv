import json
import sys


ASCII = set(map(chr, range(128)))
DIGITS = set('0123456789')
WORD = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_')
SPACE = set(' \t\n\r\v\f')


class Parser:
    def __init__(self, pattern):
        self.pattern = pattern
        self.i = 0
        self.groups = 0

    def escape(self):
        self.i += 1
        c = self.pattern[self.i]
        self.i += 1
        sets = {'d': DIGITS, 'w': WORD, 's': SPACE}
        if c in sets:
            return sets[c]
        if c in 'DWS':
            return ASCII - sets[c.lower()]
        return { {'n': '\n', 'r': '\r', 't': '\t'}.get(c, c) }

    def class_item(self):
        if self.pattern[self.i] == '\\':
            return self.escape()
        c = self.pattern[self.i]
        self.i += 1
        return {c}

    def atom(self):
        p = self.pattern
        c = p[self.i]
        if c == '(':
            self.i += 1
            if p.startswith('?:', self.i):
                self.i += 2
                number = None
            else:
                self.groups += 1
                number = self.groups
            inner = self.alternation()
            self.i += 1
            return ('group', number, inner)
        if c == '[':
            self.i += 1
            negated = p[self.i] == '^'
            if negated:
                self.i += 1
            chars = set()
            while p[self.i] != ']':
                item = self.class_item()
                if self.i < len(p) and p[self.i] == '-':
                    self.i += 1
                    end = self.class_item()
                    item = set(map(chr, range(ord(next(iter(item))), ord(next(iter(end))) + 1)))
                chars.update(item)
            self.i += 1
            return ('chars', ASCII - chars if negated else chars)
        if c == '\\':
            return ('chars', self.escape())
        self.i += 1
        if c == '.':
            return ('chars', ASCII - {'\n'})
        if c in '^$':
            return (c,)
        return ('chars', {c})

    def piece(self):
        atom = self.atom()
        p = self.pattern
        if self.i >= len(p) or p[self.i] not in '*+?{':
            return atom
        c = p[self.i]
        self.i += 1
        if c == '*':
            minimum, maximum = 0, None
        elif c == '+':
            minimum, maximum = 1, None
        elif c == '?':
            minimum, maximum = 0, 1
        else:
            start = self.i
            while p[self.i].isdigit():
                self.i += 1
            minimum = int(p[start:self.i])
            if p[self.i] == '}':
                maximum = minimum
            else:
                self.i += 1
                start = self.i
                while p[self.i].isdigit():
                    self.i += 1
                maximum = int(p[start:self.i]) if self.i > start else None
            self.i += 1
        lazy = self.i < len(p) and p[self.i] == '?'
        if lazy:
            self.i += 1
        return ('repeat', atom, minimum, maximum, lazy)

    def alternation(self):
        alternatives = []
        while True:
            sequence = []
            while self.i < len(self.pattern) and self.pattern[self.i] not in ')|':
                sequence.append(self.piece())
            alternatives.append(sequence)
            if self.i >= len(self.pattern) or self.pattern[self.i] != '|':
                return alternatives
            self.i += 1


def match_alternation(alternatives, text, pos, captures):
    for sequence in alternatives:
        yield from match_sequence(sequence, 0, text, pos, captures)


def match_sequence(sequence, index, text, pos, captures):
    if index == len(sequence):
        yield pos, captures
        return
    for end, updated in match_atom(sequence[index], text, pos, captures):
        yield from match_sequence(sequence, index + 1, text, end, updated)


def match_atom(atom, text, pos, captures):
    kind = atom[0]
    if kind == 'chars':
        if pos < len(text) and text[pos] in atom[1]:
            yield pos + 1, captures
    elif kind == '^':
        if pos == 0:
            yield pos, captures
    elif kind == '$':
        if pos == len(text):
            yield pos, captures
    elif kind == 'group':
        for end, updated in match_alternation(atom[2], text, pos, captures):
            if atom[1] is not None:
                updated = updated.copy()
                updated[atom[1] - 1] = [pos, end]
            yield end, updated
    else:
        _, inner, minimum, maximum, lazy = atom
        limit = len(text) if maximum is None else maximum

        def repeat(count, at, current):
            if lazy and count >= minimum:
                yield at, current
            if count < limit:
                for end, updated in match_atom(inner, text, at, current):
                    yield from repeat(count + 1, end, updated)
            if not lazy and count >= minimum:
                yield at, current

        yield from repeat(0, pos, captures)


def main():
    data = json.load(sys.stdin)
    parser = Parser(data['pattern'])
    pattern = parser.alternation()
    results = []
    for query in data['queries']:
        text = query['text']
        starts = range(len(text) + 1) if query['mode'] == 'search' else (0,)
        result = None
        for start in starts:
            for end, captures in match_alternation(pattern, text, start, [None] * parser.groups):
                if query['mode'] == 'search' or end == len(text):
                    result = {'span': [start, end], 'groups': captures}
                    break
            if result is not None:
                break
        results.append(result)
    print(json.dumps({'matches': results}, sort_keys=True, separators=(',', ':')))


if __name__ == '__main__':
    main()
