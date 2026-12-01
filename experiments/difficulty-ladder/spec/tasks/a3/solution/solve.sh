#!/bin/sh
set -eu
cat > /app/canvas.py <<'PYTHON'
import json
import sys
from collections import Counter


class Canvas:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.cells = [["."] * width for _ in range(height)]
        self.offset = (0, 0)
        self.clip = (0, 0, width, height)
        self.saved = []

    def absolute(self, x, y):
        ox, oy = self.offset
        return x + ox, y + oy

    def inside(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height

    def writable(self, x, y):
        l, t, r, b = self.clip
        return self.inside(x, y) and l <= x < r and t <= y < b

    def put(self, x, y, c):
        x, y = self.absolute(x, y)
        if self.writable(x, y):
            self.cells[y][x] = c

    def get(self, x, y):
        x, y = self.absolute(x, y)
        return self.cells[y][x] if self.inside(x, y) else "."

    def rectangle(self, cmd):
        x, y, w, h = (cmd[k] for k in ("x", "y", "w", "h"))
        op = cmd["op"]
        for row in range(h):
            for col in range(w):
                if op == "border" and not (
                    row in (0, h - 1) or col in (0, w - 1)
                ):
                    continue
                c = cmd["a" if (col + row) % 2 == 0 else "b"] if op == "checker" else cmd["c"]
                self.put(x + col, y + row, c)

    def line(self, cmd):
        x, y, end_x, end_y = (cmd[k] for k in ("x1", "y1", "x2", "y2"))
        step_x = (end_x > x) - (end_x < x)
        step_y = (end_y > y) - (end_y < y)
        for _ in range(max(abs(end_x - x), abs(end_y - y)) + 1):
            self.put(x, y, cmd["c"])
            x += step_x
            y += step_y

    def paint(self, x, y, rows, transparent=False):
        for row, values in enumerate(rows):
            for col, value in enumerate(values):
                if not transparent or value != ".":
                    self.put(x + col, y + row, value)

    def transform(self, cmd):
        x, y, w, h = (cmd[k] for k in ("x", "y", "w", "h"))
        rows = [[self.get(x + col, y + row) for col in range(w)]
                for row in range(h)]
        op = cmd["op"]
        if op == "mirror":
            if cmd["axis"] == "x":
                rows = [r[::-1] for r in rows]
            else:
                rows = rows[::-1]
        else:
            x, y = cmd["dx"], cmd["dy"]
            if op == "rotate":
                rows = list(zip(*rows[::-1]))
        self.paint(x, y, rows)

    def flood(self, cmd):
        x, y = self.absolute(cmd["x"], cmd["y"])
        if not self.writable(x, y):
            return
        old, new = self.cells[y][x], cmd["c"]
        if old == new:
            return
        queue = [(x, y)]
        self.cells[y][x] = new
        while queue:
            x, y = queue.pop()
            for nx, ny in ((x-1,y), (x+1,y), (x,y-1), (x,y+1)):
                if self.writable(nx, ny) and self.cells[ny][nx] == old:
                    self.cells[ny][nx] = new
                    queue.append((nx, ny))

    def state_command(self, cmd):
        op = cmd["op"]
        if op == "shift":
            self.offset = self.absolute(cmd["dx"], cmd["dy"])
        elif op == "clip":
            x, y = self.absolute(cmd["x"], cmd["y"])
            l, t, r, b = self.clip
            self.clip = (max(l,x), max(t,y), min(r,x+cmd["w"]), min(b,y+cmd["h"]))
        elif op == "resetclip":
            self.clip = (0, 0, self.width, self.height)
        elif op == "save":
            self.saved.append((self.offset, self.clip))
        elif op == "restore" and self.saved:
            self.offset, self.clip = self.saved.pop()

    def run(self, commands):
        for cmd in commands:
            op = cmd["op"]
            if op == "point":
                self.put(cmd["x"], cmd["y"], cmd["c"])
            elif op in ("fill", "border", "checker"):
                self.rectangle(cmd)
            elif op == "line":
                self.line(cmd)
            elif op == "stamp":
                self.paint(cmd["x"], cmd["y"], cmd["rows"], True)
            elif op in ("copy", "mirror", "rotate"):
                self.transform(cmd)
            elif op == "flood":
                self.flood(cmd)
            else:
                self.state_command(cmd)
        rows = ["".join(row) for row in self.cells]
        return dict(rows=rows, offset=list(self.offset), depth=len(self.saved),
                    counts=dict(Counter("".join(rows))))


def main():
    data = json.load(sys.stdin)
    result = Canvas(data["width"], data["height"]).run(data["commands"])
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
PYTHON
python /app/canvas.py < /app/tests/visible.json > /app/visible.out
