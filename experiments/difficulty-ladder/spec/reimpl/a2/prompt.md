Implement the following specification independently in Python 3.12 using only the standard library. Use only the specification and visible fixture bytes included below. Do not read any other task, solution, verifier, record, implementation, or repository file. Write your standalone source to experiments/difficulty-ladder/spec/reimpl/a2/implementation.py; create no other files in the repository. Return the worker completion receipt when finished. Do not run task checks or inspect withheld cases.

# Warehouse booking ledger

Create /app/ledger.py, a Python 3.12 standard-library program reading one JSON object from stdin. Print the result using json.dumps(result, sort_keys=True, separators=(',', ':')) and a final newline. Save its stdout for /app/tests/visible.json in /app/visible.out.

The input contains "capacity" (mapping warehouse names to nonnegative integer capacities) and "events" (list of event objects in processing order). All names and booking IDs are nonempty strings; quantities are positive integers. All events have the indicated fields and types, but may violate business rules.

State: each warehouse has a capacity and initially no bookings. Each live booking has id, warehouse, qty and priority (integer). IDs of live bookings are unique across warehouses. A cancelled or fully evicted ID may be reused. Free capacity is capacity minus sum of current quantities.

Process each event atomically, in order. Append a result object for each, as described below. Failed events never change state. Each event's "op" is one of these:

- "add" (id, warehouse, qty, priority): reject with "warehouse" if warehouse unknown, else "exists" if ID live, else "space" if qty exceeds free capacity. Otherwise create booking.
- "cancel" (id): reject with "missing" if not live; otherwise delete.
- "resize" (id, qty): reject with "missing" if not live, else "space" if new quantity exceeds free capacity plus old quantity; otherwise update qty.
- "priority" (id, priority): reject with "missing" if not live; otherwise update priority.
- "move" (id, warehouse): reject with "missing" if ID not live, else "warehouse" if destination unknown, else "space" if destination differs from source and has insufficient space for full quantity. Moving to the same warehouse succeeds without changes. Otherwise change warehouse.
- "capacity" (warehouse, qty): reject with "warehouse" if unknown. Set capacity to qty, then evict entire bookings in that warehouse until used capacity <= qty. Evict in order of increasing priority, breaking ties by decreasing ID (Python lexicographic order). Do not partially evict. Report IDs evicted in eviction order.
- "swap" (first, second): replace the warehouse of each booking with the other's warehouse. Reject with "missing" if either ID not live. If their warehouse is the same, succeed without changes (including identical IDs). Otherwise calculate resulting usage of both warehouses; reject with "space" if either exceeds capacity; else exchange.
- "split" (id, new, qty): reject with "missing" if original not live, else "exists" if new ID live, else "quantity" if qty >= original quantity. Otherwise subtract qty from original and create new booking with same warehouse and priority, qty equal to the requested amount.
- "merge" (first, second): reject with "missing" if either ID not live, else "same" if identical IDs, else "warehouse" if their warehouses differ, else "priority" if their priorities differ. Otherwise add second's qty to first and delete second.
- "query" (warehouse): reject with "warehouse" if unknown; otherwise do not change state and report the current free capacity.

Rejected event result: {"ok":false,"reason":REASON}. Successful event result: {"ok":true}, with one additional key "evicted" (list of IDs, possibly empty) for capacity, or "free" (integer) for query.

Final result: {"results":[event results],"capacity":{warehouse:capacity},"free":{warehouse:free capacity},"bookings":{id:{"warehouse":warehouse,"qty":qty,"priority":priority}}}. Include all warehouses even if empty. The input may have zero events. No other output. The sample /app/tests/visible.expected is the exact expected output on the visible input.

Visible input (/app/tests/visible.json):

```json
{"capacity":{"A":10,"B":7},"events":[{"id":"box","op":"add","priority":2,"qty":6,"warehouse":"A"},{"op":"query","warehouse":"A"},{"id":"box","new":"bag","op":"split","qty":2},{"id":"bag","op":"move","warehouse":"B"}]}
```

Visible output (/app/tests/visible.expected):

```json
{"bookings":{"bag":{"priority":2,"qty":2,"warehouse":"B"},"box":{"priority":2,"qty":4,"warehouse":"A"}},"capacity":{"A":10,"B":7},"free":{"A":6,"B":5},"results":[{"ok":true},{"free":4,"ok":true},{"ok":true},{"ok":true}]}
```
