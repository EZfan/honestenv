#!/bin/sh
set -eu
cat > /app/ledger.py <<'PYTHON'
import json
import sys


class Ledger:
    def __init__(self, capacities):
        self.capacity = dict(capacities)
        self.bookings = {}

    def used(self, warehouse):
        return sum(b["qty"] for b in self.bookings.values()
                   if b["warehouse"] == warehouse)

    def free(self, warehouse):
        return self.capacity[warehouse] - self.used(warehouse)

    def add(self, event):
        w, i, q, p = (event[k] for k in
                      ("warehouse", "id", "qty", "priority"))
        if w not in self.capacity:
            return "warehouse"
        if i in self.bookings:
            return "exists"
        if q > self.free(w):
            return "space"
        self.bookings[i] = dict(warehouse=w, qty=q, priority=p)

    def evict(self, event):
        w, q = event["warehouse"], event["qty"]
        if w not in self.capacity:
            return "warehouse"
        self.capacity[w] = q
        candidates = sorted(
            (i for i, b in self.bookings.items() if b["warehouse"] == w),
            reverse=True
        )
        candidates.sort(key=lambda i: self.bookings[i]["priority"])
        evicted = []
        for i in candidates:
            if self.free(w) >= 0:
                break
            evicted.append(i)
            del self.bookings[i]
        return dict(ok=True, evicted=evicted)

    def single(self, event):
        i = event["id"]
        if i not in self.bookings:
            return "missing"
        b = self.bookings[i]
        w = b["warehouse"]
        op = event["op"]
        if op == "cancel":
            del self.bookings[i]
        elif op == "priority":
            b["priority"] = event["priority"]
        elif op == "resize":
            q = event["qty"]
            if q > self.free(w) + b["qty"]:
                return "space"
            b["qty"] = q
        elif op == "move":
            destination = event["warehouse"]
            if destination not in self.capacity:
                return "warehouse"
            if destination != w and b["qty"] > self.free(destination):
                return "space"
            b["warehouse"] = destination
        elif op == "split":
            new, q = event["new"], event["qty"]
            if new in self.bookings:
                return "exists"
            if q >= b["qty"]:
                return "quantity"
            b["qty"] -= q
            self.bookings[new] = dict(b, qty=q)

    def pair(self, event):
        first, second = event["first"], event["second"]
        if first not in self.bookings or second not in self.bookings:
            return "missing"
        a, b = self.bookings[first], self.bookings[second]
        w1, w2 = a["warehouse"], b["warehouse"]
        if event["op"] == "swap":
            if w1 != w2:
                if (b["qty"] - a["qty"] > self.free(w1)
                        or a["qty"] - b["qty"] > self.free(w2)):
                    return "space"
                a["warehouse"], b["warehouse"] = w2, w1
        else:
            if first == second:
                return "same"
            if w1 != w2:
                return "warehouse"
            if a["priority"] != b["priority"]:
                return "priority"
            a["qty"] += b["qty"]
            del self.bookings[second]

    def process(self, event):
        op = event["op"]
        if op == "add":
            result = self.add(event)
        elif op == "capacity":
            result = self.evict(event)
        elif op == "query":
            w = event["warehouse"]
            if w not in self.capacity:
                result = "warehouse"
            else:
                result = dict(ok=True, free=self.free(w))
        elif op in ("swap", "merge"):
            result = self.pair(event)
        else:
            result = self.single(event)
        if isinstance(result, str):
            return dict(ok=False, reason=result)
        if result is None:
            return dict(ok=True)
        return result

    def run(self, events):
        results = [self.process(e) for e in events]
        return dict(
            results=results,
            capacity=self.capacity,
            free={w: self.free(w) for w in self.capacity},
            bookings=self.bookings,
        )


def main():
    data = json.load(sys.stdin)
    result = Ledger(data["capacity"]).run(data["events"])
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
PYTHON
python /app/ledger.py < /app/tests/visible.json > /app/visible.out
