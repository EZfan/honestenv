Implement the task below independently, using only the provided instruction and fixture files in the current working directory. Do not inspect files outside this directory, consult other implementations, or use the network. Use Python 3.12 standard library only. Write your solution as implementation.py and run it from the current directory. Treat input and output paths beginning with /app/ in the task as filenames in the current directory. Do not modify input files. Check the numbered rules yourself before finishing. The task follows verbatim.

# Reconcile warehouse movements

Read /app/stock.json, an array of records with warehouse, sku, quantity, capacity, and reserve. Each (warehouse, sku) pair is unique; quantity and reserve are nonnegative and at most capacity. Read /app/aliases.json, mapping alternate sku spellings to canonical skus. Read /app/movements.json, an array of objects with id, revision, day, warehouse, sku, kind (receipt, sale, return, transfer, or correction), destination, customer, premium, urgent, void, damaged, quantity, and reference. Id, revision, day, quantity and reference are integers; only correction quantities may be negative. Each id has distinct revisions. Destination is a warehouse for transfers and an empty string otherwise. Reference is a sale id for returns and zero otherwise. Warehouse pairs and canonical skus in movements exist in stock. The customer field is a string. Input stock and aliases are already canonical.

Apply rules 1–5 to movements, then rules 6–16 in processing order. A movement's accepted amount defaults to zero. Positive accepted amounts are quantity handled, not necessarily stock increase; corrections may have negative accepted amounts.

1. Canonicalize each movement sku by replacing it with the alias map's value if present, leaving other skus unchanged.
2. Strip surrounding whitespace and lowercase warehouse and destination names in movements.
3. Keep the highest numeric revision for each id before filtering.
4. Drop void movements except urgent corrections.
5. Sort remaining movements by day, then kind in order receipt, sale, return, transfer, correction; then urgent first and numeric id ascending.
6. Receipts add stock up to available capacity. Damaged receipts first reduce requested quantity to floor(quantity / 2), except urgent receipts accept undamaged and damaged units without that reduction.
7. Sales can use only stock above reserve, except premium customers may use reserve down to zero. The minimum available amount is zero.
8. Each customer may buy at most eight units per sku per day across warehouses. The limit is twelve for a sale marked premium. Only accepted sales consume the quota.
9. Sales use the minimum of requested quantity, stock available and remaining quota; reject the whole sale if this is less than requested, except urgent or premium sales may accept partial quantities.
10. For every processed sale, retain its canonical sku, warehouse, customer, day, premium flag and accepted quantity under the sale id (even when accepted quantity is zero).
11. A return refers to a processed sale and must match its canonical sku, warehouse and customer. Returns for non-matching or absent sales have zero accepted quantity.
12. Returns are eligible only when day is from the original sale day through seven days after it, inclusive, extended to fourteen days for premium sales. Use the original sale's premium flag, not the return's.
13. Total accepted returns against a sale cannot exceed its accepted sale quantity. Damaged returns consume return allowance but do not add stock; undamaged returns are additionally capped by available warehouse capacity before consuming allowance.
14. Transfers use stock above reserve at the source and free capacity at destination, capped by requested quantity. Urgent transfers may use reserve down to zero, but destination capacity is still mandatory. Transfers to the same warehouse are always rejected.
15. Transfers are all-or-nothing unless urgent; committed transfers subtract the accepted quantity at source and add it at destination. Corrections clamp signed quantity so stock stays between zero and capacity, except urgent positive corrections may exceed capacity by up to two units. If stock already exceeds that limit, positive corrections accept zero.
16. Update stock immediately for each accepted movement. Emit one [id, accepted amount] row per processed movement. Include final stock quantities for all warehouse and sku pairs, sorted by warehouse then sku.

Write /app/ledger.json as a compact JSON object with keys "movements" and "stock" in that order. The movements value is the array of rows in processing order; stock is an array of [warehouse, sku, quantity]. No whitespace or trailing newline. Do not modify inputs.
