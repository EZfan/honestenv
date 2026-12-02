# Bicycle network report

Run `python /app/program.py INPUT OUTPUT`. INPUT is a JSON array of objects with strings trip_id, origin, destination, status, pass_type, date, time_unit, distance_unit; hour, elapsed, distance are nonnegative integers. Hour is a local hour in [0,23], date is an ISO calendar date, time_unit is minute or second, distance_unit is m or km. All fields are present.

Retain the last occurrence of each trip_id before applying any eligibility rules. Deduplication must take expected linear time. Include only completed or adjusted status. Normalize both origin and destination by Unicode NFKC then Python str.casefold(). Exclude a trip if either normalized station is exactly test or strasse.

Convert elapsed seconds to minutes by rounding upwards to an integer; elapsed in minutes is unchanged. Then cap the converted minutes at 180. Convert distance to metres (km = 1000 metres); there is no distance cap. A long trip has at least 30 capped minutes; a peak trip has hour at least 17. A subscriber trip has pass_type annual or monthly. A loop trip has equal normalized origin and destination, irrespective of distance. A route is the ordered pair of normalized origin and destination, including loops.

A trip tally contains:
- trips: number of included trips.
- long, peak, subscriber_trips, loop_trips: respective counts.
- non_subscriber_trips: trips minus subscriber_trips.
- minutes and metres: sums of capped minutes and converted metres.
- mean_minutes and mean_metres: each sum divided by trips, rounded to nearest integer with exact halves rounded up; both are zero for an empty group.

The result has four keys:
- overall: the tally for all included trips plus stations, routes and days (distinct counts of normalized station names appearing as either endpoint, ordered route pairs, and dates).
- stations: one object for each normalized station appearing at either endpoint. Station objects contain station (name), departures (trips originating here), arrivals (trips ending here), balance (arrivals minus departures), incoming_from (sorted distinct origin names of arrivals), outgoing_to (sorted distinct destination names of departures). Count a loop once in both departures and arrivals; it also contributes its station to both link arrays. Order station objects by ascending station.
- routes: one object per route with origin, destination, days (distinct dates on that route), and its trip tally. Order routes by descending trips, then ascending origin, then ascending destination.
- days: one object per date, with date, routes (distinct ordered pairs on that date), stations (distinct normalized endpoints on that date), and the day's trip tally. Order by ascending date string.

No groups are created for excluded trips. All string sorting uses Python's default lexicographical order. Write UTF-8 JSON with sort_keys=True, separators=(",", ":") and ensure_ascii=True, followed by exactly one newline.
