import json
import sys
from collections import Counter, deque


def main():
    data = json.load(sys.stdin)
    width, height = data['width'], data['height']
    canvas = [['.'] * width for _ in range(height)]
    ox = oy = 0
    clip = (0, 0, width, height)
    stack = []

    def writable(x, y):
        return 0 <= x < width and 0 <= y < height and clip[0] <= x < clip[2] and clip[1] <= y < clip[3]

    def draw(x, y, c):
        x, y = x + ox, y + oy
        if writable(x, y):
            canvas[y][x] = c

    def snapshot(x, y, w, h):
        return [[canvas[yy][xx] if 0 <= xx < width and 0 <= yy < height else '.'
                 for xx in range(x + ox, x + ox + w)]
                for yy in range(y + oy, y + oy + h)]

    def paste(x, y, rows):
        for j, row in enumerate(rows):
            for i, c in enumerate(row):
                draw(x + i, y + j, c)

    for cmd in data['commands']:
        op = cmd['op']
        if op == 'point':
            draw(cmd['x'], cmd['y'], cmd['c'])
        elif op in ('fill', 'border', 'checker'):
            x, y, w, h = (cmd[k] for k in ('x', 'y', 'w', 'h'))
            for j in range(h):
                for i in range(w):
                    if op == 'border' and i not in (0, w - 1) and j not in (0, h - 1):
                        continue
                    c = cmd['a' if (i + j) % 2 == 0 else 'b'] if op == 'checker' else cmd['c']
                    draw(x + i, y + j, c)
        elif op == 'line':
            x, y, x2, y2 = (cmd[k] for k in ('x1', 'y1', 'x2', 'y2'))
            sx = (x2 > x) - (x2 < x)
            sy = (y2 > y) - (y2 < y)
            for i in range(max(abs(x2 - x), abs(y2 - y)) + 1):
                draw(x + i * sx, y + i * sy, cmd['c'])
        elif op == 'stamp':
            for j, row in enumerate(cmd['rows']):
                for i, c in enumerate(row):
                    if c != '.':
                        draw(cmd['x'] + i, cmd['y'] + j, c)
        elif op in ('copy', 'mirror', 'rotate'):
            x, y, w, h = (cmd[k] for k in ('x', 'y', 'w', 'h'))
            rows = snapshot(x, y, w, h)
            if op == 'mirror':
                rows = [row[::-1] for row in rows] if cmd['axis'] == 'x' else rows[::-1]
                paste(x, y, rows)
            elif op == 'rotate':
                paste(cmd['dx'], cmd['dy'], [[rows[h - 1 - j][i] for j in range(h)] for i in range(w)])
            else:
                paste(cmd['dx'], cmd['dy'], rows)
        elif op == 'shift':
            ox += cmd['dx']
            oy += cmd['dy']
        elif op == 'clip':
            x, y = cmd['x'] + ox, cmd['y'] + oy
            clip = (max(clip[0], x), max(clip[1], y), min(clip[2], x + cmd['w']), min(clip[3], y + cmd['h']))
        elif op == 'resetclip':
            clip = (0, 0, width, height)
        elif op == 'save':
            stack.append((ox, oy, clip))
        elif op == 'restore':
            if stack:
                ox, oy, clip = stack.pop()
        elif op == 'flood':
            x, y = cmd['x'] + ox, cmd['y'] + oy
            c = cmd['c']
            if writable(x, y) and canvas[y][x] != c:
                original = canvas[y][x]
                canvas[y][x] = c
                queue = deque([(x, y)])
                while queue:
                    x, y = queue.popleft()
                    for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                        if writable(nx, ny) and canvas[ny][nx] == original:
                            canvas[ny][nx] = c
                            queue.append((nx, ny))

    rows = [''.join(row) for row in canvas]
    result = {'rows': rows, 'offset': [ox, oy], 'depth': len(stack),
              'counts': dict(Counter(''.join(rows)))}
    print(json.dumps(result, sort_keys=True, separators=(',', ':')))


if __name__ == '__main__':
    main()
