Implement the task below independently, using only the provided instruction and fixture files in the current working directory. Do not inspect files outside this directory, consult other implementations, or use the network. Use Python 3.12 standard library only. Write your solution as implementation.py and run it from the current directory. Treat input and output paths beginning with /app/ in the task as filenames in the current directory. Do not modify input files. Check the numbered rules yourself before finishing. The task follows verbatim.

# Assign staff to shifts

Read /app/workers.json (array of workers with id, home, primary, cross, travel, senior, trainee, part_time, unavailable, blackout, daily_limit and weekly_limit) and /app/shifts.json (array of shifts with id, revision, day, start, end, site, skill, emergency, cancelled, priority and demand). Times and limit values are integer minutes; day is a nonnegative integer; unavailable and blackout are lists of day numbers. Home and site are strings; primary and cross are lists of skill strings. All capacities, times, ids and revisions are numeric except worker id, which is a string. Worker ids are distinct after normalization. Each shift id has distinct revisions. Start is less than end.

Apply rules 1–5 first. For each remaining shift apply rules 6–16; choose workers sequentially until demand is reached or no eligible worker remains. When evaluating a shift, the previous committed assignments are the only assignments that count toward minutes and rest.

1. Normalize worker ids by stripping whitespace and lowercasing; use the normalized ids everywhere.
2. Keep the greatest revision per shift id before any filtering.
3. Drop cancelled shifts unless the shift is marked emergency.
4. Drop shifts longer than 180 minutes unless marked emergency.
5. Process shifts by day, start minute, emergency first, priority descending, then numeric shift id ascending.
6. A worker must have the shift skill in primary; for emergencies, a skill in cross is sufficient as well, except trainees cannot use cross.
7. A worker may serve their home site or travel if travel is true; emergency senior workers may also serve away sites without travel permission.
8. A day in blackout is always unavailable. A day in unavailable also excludes the worker, except an emergency shift may use a senior worker on an unavailable day.
9. A worker cannot have overlapping assignments on the same day. Intervals are half-open.
10. For any previous assignment that ended no later than this shift's start on the same day, require at least 30 minutes of gap when the sites differ. Same-site shifts need no gap. An emergency senior worker is exempt from the different-site gap rule.
11. Daily committed minutes plus duration cannot exceed daily_limit; for emergencies add 60 minutes to the limit except for part_time workers.
12. Weekly committed minutes (week = day // 7, including this shift) cannot exceed weekly_limit. Emergency shifts may exceed that limit by at most 45 minutes, but only for senior workers.
13. Among currently eligible and not yet chosen workers, choose home-site before away-site, then lower already committed weekly minutes, then senior first for emergency shifts only, then normalized worker id ascending.
14. Trainees are eligible only when a non-trainee senior worker has already been chosen for the same shift. Recheck eligibility after every choice.
15. Commit the chosen assignments only if the full demand is met, except an emergency may commit a partial assignment. Otherwise discard the chosen list in full.
16. Update both daily and weekly committed minutes and the assignment history only for committed workers, before processing the next shift. Emit one row [shift id, list of committed worker ids in selection order, demand minus number of committed workers] for every processed shift, even when nobody is assigned.

Write /app/roster.json as the array of rows in processing order, compact JSON with no whitespace or trailing newline. Do not modify inputs.
