Implement the following specification independently in Python 3.12 using only the standard library. Use only the specification and visible fixture bytes included below. Do not read any other task, solution, verifier, record, implementation, or repository file. Write your standalone source to experiments/difficulty-ladder/spec/reimpl/b2/implementation.py; create no other files in the repository. Return the worker completion receipt when finished. Do not run task checks or inspect withheld cases.

# Ordered pattern matcher

Create /app/pattern.py using Python 3.12's standard library. Read one JSON object containing "pattern" (string) and "queries" (list of objects with "text" string and "mode" equal to "search" or "full"). Print compact JSON using json.dumps(result, sort_keys=True, separators=(',', ':')) and a newline. Save stdout for /app/tests/visible.json as /app/visible.out.

Patterns and texts contain only ASCII. All patterns are syntactically valid under the grammar below. Matching uses character indices; spans are half-open [start,end]. Empty sequences and alternatives are valid. There is no case folding, multiline mode or implicit anchoring.

Grammar:
- alternation: sequence ("|" sequence)*.
- sequence: zero or more pieces.
- piece: atom optionally followed by exactly one quantifier.
- atom: literal, escape, ".", "^", "$", character class, "(" alternation ")" (capturing), or "(?:" alternation ")" (noncapturing).
- Quantifier: "*", "+", "?", "{m}", "{m,n}", or "{m,}", optionally followed by "?" (lazy). m,n are nonnegative decimal integers ≤20, m≤n. "*" means 0 or more, "+" 1 or more, "?" 0 or 1, "{m}" exactly m, "{m,n}" inclusive interval, "{m,}" m or more. Only atoms whose every successful match consumes at least one character may be quantified; e.g. a group with an empty alternative is not quantified.
- Literal: any ASCII character except \ . ^ $ [ ] ( ) { } * + ? | . The spaces in this enumeration are separators, not exclusions: unescaped space is literal.
- Escape: a backslash followed by d, D, w, W, s, S, n, r, t, or any non-alphanumeric ASCII character. \d matches digits 0–9, \w matches ASCII letters, digits and underscore, \s matches space, tab, LF, CR, vertical tab and form feed. Uppercase D/W/S complement the corresponding set over ASCII. \n, \r, \t match LF, CR, tab respectively. Other permitted escapes match the escaped character literally.
- Character class: "[" optionally "^" then one or more class items then "]". A class item is an escape, a literal other than unescaped ], \, -, or a range of two single literal characters separated by "-". Escape characters that denote a class set cannot be range endpoints. Range endpoints are ordered by ASCII code; the range includes both endpoints. A literal "^" is allowed except in the first position of the class. Combine items by union, then complement if the initial "^" was present.
- "." matches one ASCII character except LF. "^" matches at index 0 only; "$" matches at index len(text) only. They consume no characters.

Matching enumerates candidate paths in the following order. Alternation enumerates alternatives left to right. A sequence enumerates the first piece's candidate paths, and for each such path evaluates all remaining pieces in the same manner before trying the first piece's next path. A nonquantified group enumerates paths of its inner alternation. A greedy quantifier tries one more inner-atom match first (enumerating its paths in order and recursively continuing), unless the maximum is reached, then tries stopping if at least the minimum repetitions matched. A lazy quantifier tries stopping first when allowed, then tries matching one more atom if below maximum. For an unbounded quantifier the ASCII text length is a sufficient maximum because each iteration consumes ≥1 characters. If matching cannot continue, that path fails. There is no commitment to a match until the complete pattern is matched (and the full-mode end condition holds).

Capturing group numbers begin at 1, assigned by the opening parenthesis positions in the pattern excluding noncapturing groups. Each candidate path has its own captures, initially null for every group. A successful capturing group match overwrites that group's span with the start/end indices of that occurrence. Captures made inside repeated groups retain their most recent successful participation on the current path, even if a later occurrence does not enter that inner group. Abandoning a path abandons its capture changes.

For a search query, try start indices from 0 through len(text) in order and return the first candidate path that completes the whole pattern, with no restriction on end index. For a full query, try only start 0, skipping paths whose end is not len(text), returning the first candidate that meets the condition. Return null if no qualifying path. For a success return {"span":[start,end],"groups":[span-or-null for groups 1..N]}. The final result is {"matches":[query results in input order]}. Input sizes and path counts are bounded so that straightforward path enumeration completes within one second.

The exact visible expected result is /app/tests/visible.expected.

Visible input (/app/tests/visible.json):

```json
{"pattern":"^(a|ab)+b$","queries":[{"mode":"search","text":"abab"},{"mode":"full","text":"aaab"},{"mode":"search","text":"aaba"}]}
```

Visible output (/app/tests/visible.expected):

```json
{"matches":[{"groups":[[2,3]],"span":[0,4]},{"groups":[[2,3]],"span":[0,4]},null]}
```
