# Gallery session report

Run `python /app/program.py INPUT OUTPUT`. INPUT is a JSON array of objects with visit_id, gallery, category, status, date, condition and unit (strings), duration and visitors (nonnegative integers). Date is an ISO calendar date. Unit is minute or hour. Every field is present.

Retain the last occurrence of each visit_id before filtering. Deduplication must take expected linear time. Include exactly open and archived statuses. Normalize category using Unicode NFKC then Python str.casefold(); exclude normalized categories test and strasse. Gallery, condition and date are kept exactly as supplied.

Convert duration to minutes (hour = 60 minutes), then cap minutes at 180. Cap visitors at 80. A long session has at least 60 capped minutes. A busy session has at least 20 capped visitors. A session needs attention if condition is fair or poor.

Each tally has:
- sessions: count of included sessions; days: number of distinct date strings.
- long, busy, attention: counts according to the rules above.
- minutes, visitors: sums of the capped values.
- mean_minutes, mean_visitors: respective sum divided by sessions, rounded to nearest integer with exact halves rounded up, or zero if sessions is zero.
- workload: minutes + 3 times visitors (using the sums).

The result has overall, galleries and categories.
- overall: tally across all included sessions plus galleries and categories (distinct counts).
- galleries: one object per distinct gallery with gallery (name), its tally, categories (category objects within that gallery), and conditions (one object per condition with condition and sessions). Order galleries by descending workload then ascending gallery name; order conditions by ascending condition.
- categories: one object per normalized category with category (name) and its tally across all galleries. The same layout is used for gallery-specific category objects. Order category objects by ascending category name.

Only included sessions create groups. String ordering is Python's default lexicographical order. Write UTF-8 JSON with sort_keys=True, separators=(",", ":") and ensure_ascii=True, followed by exactly one newline.
