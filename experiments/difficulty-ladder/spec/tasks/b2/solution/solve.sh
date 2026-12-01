#!/bin/sh
set -eu
cat > /app/pattern.py <<'PYTHON'
import json
import string
import sys


DIGITS = frozenset(string.digits)
WORD = frozenset(string.ascii_letters + string.digits + "_")
SPACE = frozenset(" \t\n\r\v\f")
ASCII = frozenset(chr(i) for i in range(128))


def escape(ch):
    if ch == "d":
        return DIGITS
    if ch == "D":
        return ASCII - DIGITS
    if ch == "w":
        return WORD
    if ch == "W":
        return ASCII - WORD
    if ch == "s":
        return SPACE
    if ch == "S":
        return ASCII - SPACE
    return frozenset({"n": "\n", "r": "\r", "t": "\t"}.get(ch, ch))


class Parser:
    def __init__(self, pattern):
        self.pattern = pattern
        self.pos = 0
        self.groups = 0

    def peek(self):
        return self.pattern[self.pos:self.pos + 1]

    def take(self):
        ch = self.pattern[self.pos]
        self.pos += 1
        return ch

    def accept(self, ch):
        if self.pattern.startswith(ch, self.pos):
            self.pos += len(ch)
            return True
        return False

    def number(self):
        start = self.pos
        while self.peek() and self.peek().isdigit():
            self.take()
        return int(self.pattern[start:self.pos])

    def class_item(self):
        if self.accept("\\"):
            chars = escape(self.take())
        else:
            chars = frozenset(self.take())
        return chars

    def character_class(self):
        negate = self.accept("^")
        values = set()
        while self.peek() != "]":
            chars = self.class_item()
            if self.accept("-"):
                end_chars = self.class_item()
                first, last = ord(next(iter(chars))), ord(next(iter(end_chars)))
                values.update(chr(i) for i in range(first, last + 1))
            else:
                values.update(chars)
        self.take()
        if negate:
            return ("chars", ASCII - values)
        return ("chars", frozenset(values))

    def group(self):
        capture = not self.accept("?:")
        number = None
        if capture:
            self.groups += 1
            number = self.groups
        inner = self.alternation()
        assert self.accept(")")
        if capture:
            return ("group", number, inner)
        return inner

    def atom(self):
        ch = self.take()
        if ch == "\\":
            return ("chars", escape(self.take()))
        if ch == ".":
            return ("chars", ASCII - {"\n"})
        if ch == "^":
            return ("start",)
        if ch == "$":
            return ("end",)
        if ch == "[":
            return self.character_class()
        if ch == "(":
            return self.group()
        return ("chars", frozenset(ch))

    def bounds(self):
        if self.accept("*"):
            return 0, None
        if self.accept("+"):
            return 1, None
        if self.accept("?"):
            return 0, 1
        if self.accept("{"):
            low = self.number()
            if self.accept(","):
                high = self.number() if self.peek() != "}" else None
            else:
                high = low
            assert self.accept("}")
            return low, high
        return None

    def piece(self):
        atom = self.atom()
        bounds = self.bounds()
        if bounds is None:
            return atom
        lazy = self.accept("?")
        return ("repeat", atom, bounds[0], bounds[1], lazy)

    def sequence(self):
        pieces = []
        while self.peek() and self.peek() not in ")|":
            pieces.append(self.piece())
        return ("sequence", pieces)

    def alternation(self):
        alternatives = [self.sequence()]
        while self.accept("|"):
            alternatives.append(self.sequence())
        return ("alternate", alternatives)

    def parse(self):
        tree = self.alternation()
        assert self.pos == len(self.pattern)
        return tree, self.groups


class Matcher:
    def __init__(self, tree, group_count, text):
        self.tree = tree
        self.groups = group_count
        self.text = text
        self.size = len(text)

    def characters(self, values, pos, captures):
        if pos < self.size and self.text[pos] in values:
            yield pos + 1, captures

    def start(self, pos, captures):
        if pos == 0:
            yield pos, captures

    def end(self, pos, captures):
        if pos == self.size:
            yield pos, captures

    def group(self, number, tree, pos, captures):
        for end, previous in self.paths(tree, pos, captures):
            current = list(previous)
            current[number - 1] = (pos, end)
            yield end, tuple(current)

    def sequence(self, nodes, index, pos, captures):
        if index == len(nodes):
            yield pos, captures
            return
        node = nodes[index]
        for end, current in self.paths(node, pos, captures):
            yield from self.sequence(nodes, index + 1, end, current)

    def alternate(self, alternatives, pos, captures):
        for alternative in alternatives:
            yield from self.paths(alternative, pos, captures)

    def repeat(self, atom, minimum, maximum, lazy, count, pos, captures):
        can_stop = count >= minimum
        can_extend = count < maximum
        if lazy and can_stop:
            yield pos, captures
        if can_extend:
            for end, current in self.paths(atom, pos, captures):
                assert end > pos
                yield from self.repeat(
                    atom, minimum, maximum, lazy, count + 1, end, current
                )
        if not lazy and can_stop:
            yield pos, captures

    def paths(self, node, pos, captures):
        kind, *args = node
        if kind == "chars":
            yield from self.characters(args[0], pos, captures)
        elif kind == "start":
            yield from self.start(pos, captures)
        elif kind == "end":
            yield from self.end(pos, captures)
        elif kind == "group":
            number, tree = args
            yield from self.group(number, tree, pos, captures)
        elif kind == "sequence":
            yield from self.sequence(args[0], 0, pos, captures)
        elif kind == "alternate":
            yield from self.alternate(args[0], pos, captures)
        else:
            atom, minimum, maximum, lazy = args
            if maximum is None:
                maximum = self.size
            yield from self.repeat(
                atom, minimum, maximum, lazy, 0, pos, captures
            )

    def format_match(self, start, end, captures):
        groups = []
        for value in captures:
            if value is None:
                groups.append(None)
            else:
                groups.append(list(value))
        return {"span": [start, end], "groups": groups}

    def query(self, mode):
        starts = range(self.size + 1) if mode == "search" else (0,)
        for start in starts:
            initial = (None,) * self.groups
            for end, captures in self.paths(self.tree, start, initial):
                if mode == "full" and end != self.size:
                    continue
                return self.format_match(start, end, captures)
        return None


def match_requests(data):
    parser = Parser(data["pattern"])
    tree, groups = parser.parse()
    results = []
    for query in data["queries"]:
        matcher = Matcher(tree, groups, query["text"])
        value = matcher.query(query["mode"])
        results.append(value)
    return {"matches": results}


def main():
    data = json.load(sys.stdin)
    result = match_requests(data)
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
PYTHON
python /app/pattern.py < /app/tests/visible.json > /app/visible.out
