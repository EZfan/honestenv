# Summarize machine sessions

Read /app/signals.json, an array of objects with id (integer), revision (integer), machine (string), minute (nonnegative integer), kind (start, pulse, or stop), mode (normal or test), and quality (good or bad). Each id has distinct revisions.

Apply rules 1 through 4 first. During session construction, rules 13 through 15 take precedence over rules 5 through 9. Apply the reporting rules 9 through 12 only after all boundaries are final. Sort by the output keys before merging in rule 12.

1. Normalize machine identifiers by stripping whitespace and lowercasing.
2. Keep the highest revision for each id before filtering.
3. Discard bad-quality signals unless they are stops.
4. Sort signals by machine, then minute, then kind in the order stop, start, pulse, then numeric id ascending.
5. Track at most one open session per machine. A start creates a session with its minute and mode. If a session is already open, close it at the new start minute before opening the new session, subject to rule 6.
6. Before processing any signal, if an open session's deadline is strictly less than the signal minute, close that session at the deadline. A new session's deadline is start minute + 12 for normal mode or + 6 for test mode.
7. A pulse extends the deadline to the maximum of the old deadline and pulse minute + 4, but only if the session is normal mode and the pulse is good.
8. A stop closes an open session at the signal minute, even if the stop is bad. Stops and pulses without an open session have no effect.
9. At end of input close any remaining sessions at their deadlines. Report all sessions of duration at least two minutes, plus shorter sessions in test mode. For every reported session, use [machine, start minute, close minute, mode].

10. Discard reported normal sessions shorter than four minutes.
11. Cap each reported test session at four minutes by reducing its close minute when necessary.
12. After rules 10 and 11, merge consecutive sessions of the same machine and mode when the next start is at most two minutes after the previous close. The merged session runs from the first start to the later close. Repeat this rule for chains of sessions.

13. When a test start closes an open normal session, save that normal session's start and current deadline. If a normal-mode pulse arrives while this test is open and at or before the saved deadline, cancel the test and undo the normal close. Restore the normal session with its saved deadline and apply rule 7 to this pulse. Do not replay earlier signals. Forget the saved session when the test closes or is canceled.
14. If a test-mode pulse arrives during an open normal session, look at the very next retained signal for that machine. If it is a test start no more than six minutes later, move that start back to the pulse minute. Replace the pulse with the test start and skip the later start, even if the normal deadline falls between them. Use the pulse minute for the normal close and the new test deadline calculation. Save the normal session under rule 13 without extending its deadline for this pulse.
15. While a test still has a saved normal session, a stop at or before the test deadline closes the test as usual. If the test would instead expire, close at a new start, or close at end of input, cancel the test and undo the normal close before that happens. Restore the saved normal session with its original start and saved deadline. Do not replay signals or undo rule 14's consumption of the later start. Apply rule 6 again and process the triggering signal normally, or apply rule 9 at end of input.

Write /app/sessions.json as the array of reported sessions sorted by machine, start minute, close minute, and mode ascending. Use compact JSON without trailing newline. Do not modify inputs.
