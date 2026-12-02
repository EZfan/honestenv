# Rainfall station report

Run `python /app/program.py INPUT OUTPUT`. INPUT is a JSON array of objects. Each has strings reading_id, station, region, status, day and unit, plus a nonnegative integer amount. Day is an ISO calendar date. Unit is mm or cm. There are no missing fields.

Retain the last occurrence of each reading_id in the input array before filtering. Deduplication must take expected linear time. Include only accepted or reviewed statuses. Normalize station names with Unicode NFKC followed by Python str.casefold(); do not change region or day. Exclude normalized stations exactly test or strasse.

Convert centimetres to millimetres by multiplying by 10; millimetres stay unchanged. A dry reading is zero mm, a wet reading is any nonzero reading, and a heavy reading is at least 10 mm.

For any group of included readings, its tally is an object with:
- readings, dry, wet, heavy: the number of readings in each category (readings counts all).
- rainfall_mm: sum in millimetres.
- mean_mm: rainfall_mm divided by readings, rounded to the nearest integer with exact halves rounded up; zero for an empty group.
- min_mm and max_mm: minimum and maximum in millimetres, or null if empty.
- range_mm: maximum minus minimum, or zero if empty.

The result is an object with overall, stations, regions and days.
- overall: the tally for all included readings, plus integer regions, stations and days giving the distinct counts of each label.
- stations: one object per distinct normalized station, with station (name), regions (sorted unique region strings for the station), the station tally, and days (daily objects restricted to the station). Order stations by descending rainfall_mm then ascending station name.
- regions: one object per region, with region (name), stations and days (distinct counts for that region), and its tally. Order by ascending region.
- days: one object per day, with day (date), stations (distinct station count on that day), and its tally. The same object layout is used for the station-specific days. Order days by ascending day string.

Use no empty groups except overall. All ordering of strings is Python's default lexicographical order. Save UTF-8 JSON using sort_keys=True, separators=(",", ":") and ensure_ascii=True, followed by exactly one newline.
