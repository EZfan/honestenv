# Freight settlement report

The command is `python /app/program.py INPUT OUTPUT`. INPUT is a JSON array of objects with shipment_id, customer, status, zone, pieces, actual_g, length_cm, width_cm, height_cm, declared_cents and fuel_bp. The first four fields are strings, the others nonnegative integers; pieces is positive. Dimensions may be zero. The three zones and listed tariff rates are exhaustive.

Retain the last occurrence of each shipment_id before filtering; deduplication must take expected linear time in the number of records. Only paid and cleared shipments contribute.

Volume in cubic centimeters is length_cm × width_cm × height_cm. Dimensional grams are volume divided by 5 rounded up to an integer gram. Billable grams are the maximum of actual and dimensional grams; billable kg is billable grams divided by 1000 rounded up. A shipment is bulk if billable kg is at least 10. For local, regional and remote respectively, ordinary per-kg rates are 100, 140, 200 cents; bulk per-kg rates are 80, 110, 160. Freight is the selected rate times billable kg. Handling rates per piece are 20, 30, 50 cents respectively.

Insurance is 250 basis points of declared_cents capped at 20000 cents. Fuel is fuel_bp basis points of freight alone; handling is excluded. Each basis-point calculation rounds to nearest integer cent, with exact halves rounded up. Total is freight plus handling plus insurance plus fuel.

A totals object contains shipments (count), pieces, kg, bulk_count, freight, handling, insurance, fuel and total (sums). Return a JSON object with overall totals and accounts (one row per customer with at least one eligible shipment). Each account row contains customer, totals fields, and zones: one object per zone with zone and the totals fields, sorted by zone ascending. Sort accounts by descending total then ascending customer. Serialize with sorted keys, compact separators and a final newline.
