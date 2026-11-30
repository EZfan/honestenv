Implement the task below independently, using only the provided instruction and fixture files in the current working directory. Do not inspect files outside this directory, consult other implementations, or use the network. Use Python 3.12 standard library only. Write your solution as implementation.py and run it from the current directory. Treat input and output paths beginning with /app/ in the task as filenames in the current directory. Do not modify input files. Check the numbered rules yourself before finishing. The task follows verbatim.

# Allocate event tickets

Read /app/requests.json, an array of objects with id, revision, member, tier (vip or regular), window (early or late), status (open or cancelled), quantity (positive integer), partial (boolean), and event. Read /app/events.json, an object mapping event to capacity and reserve (nonnegative integers, reserve <= capacity).

Process the following rules in numbered order, except rules 6–9 are applied together to each request in the order set by rule 5.

1. Normalize member by stripping surrounding whitespace and lowercasing.
2. Keep only the greatest numeric revision for each id. Revisions for an id are distinct integers.
3. Ignore cancelled requests after revision selection.
4. Ignore late requests unless tier is vip.
5. Process requests by event ascending, vip before regular, then id ascending (numeric). All quantities and ids are integers.
6. Each normalized member may receive at most four tickets per event, counting allocations already made. Cap requested quantity to remaining member allowance.
7. For each event, track total remaining capacity and the remaining reserve. VIP allocations consume reserve before unreserved capacity; regular requests can use only unreserved capacity.
8. If partial is false and tier is regular, reject the whole request unless its original quantity fits both its remaining member allowance and available capacity. VIP requests can receive partial allocations regardless of partial.
9. For each processed request, record its granted quantity and waiting quantity (original quantity minus granted quantity), including requests granted zero. Debit capacity and member allowance only by granted quantity.

Write /app/allocations.json as an array of [id, granted, waiting] in processing order, using compact JSON (comma and colon separators without spaces), no trailing newline. Do not modify inputs.
