Implement the following specification independently in Python 3.12 using only the standard library. Use only the specification and visible fixture bytes included below. Do not read any other task, solution, verifier, record, implementation, or repository file. Write your standalone source to experiments/difficulty-ladder/spec/reimpl/b3/implementation.py; create no other files in the repository. Return the worker completion receipt when finished. Do not run task checks or inspect withheld cases.

# Integer spreadsheet

Implement /app/sheet.py using the Python 3.12 standard library. Read one JSON object from stdin, with "cells" mapping cell addresses to integers or formula strings beginning with "=" and "queries" a list of cell addresses. Print compact JSON using json.dumps(result, sort_keys=True, separators=(',', ':')) and newline. Save stdout for /app/tests/visible.json in /app/visible.out.

Addresses are uppercase letters followed by a positive decimal row number with no leading zero. Column numbering is bijective base 26: A=1, Z=26, AA=27, AB=28. All addresses used as cell keys, queries, or references are well formed with column and row numbers at most 60. Missing cells have integer value 0. A cell's formula is the text after the initial "=". Formula text is ASCII, and names are case sensitive.

Lexical rules: skip space, tab, CR and LF. Tokens are decimal integers (leading zeros allowed), references matching [A-Z]+[1-9][0-9]*, names matching [A-Z]+, and symbols + - * / % = <> < <= > >= ( ) : , . The final dot is punctuation, not a token. Read the longest consecutive ASCII letter/digit run when a token starts with an uppercase letter, then classify as reference or name; if neither, it is invalid. A token starting with a digit reads consecutive digits only. Read two-character symbols before one-character symbols. Unrecognized tokens cause a parse error. EOF follows the last token.

Grammar:
- primary: INT | REF | REF ":" REF | NAME "(" [expr ("," expr)*] ")" | "(" expr ")".
- unary: ("+" | "-") unary | primary.
- expr: left-associative binary operators, in descending precedence: * / %, then + -, then = <> < <= > >= (one level). There are no chained comparisons with special semantics.
- Parse the entire formula to EOF before evaluation of that formula. Any invalid, unexpected or missing token produces "#PARSE!".

A reference yields the referenced cell value. A range yields a list of cell values: the rectangle between the two references inclusive, normalizing each dimension independently (endpoints may be reversed); enumerate by increasing row, then increasing column. Whenever range elements are evaluated, an error in any element immediately stops that operation. The range result is not a scalar, even for a one-cell range. A reference always produces an integer or error, never a range.

All arithmetic is integer, / uses Python floor division and % uses Python remainder. Comparison operators return 1 for true and 0 for false. Unary plus and minus, and every binary operator, require integer operands. Evaluate the left operand and check its scalar type before evaluating the right; operand errors propagate. A list where a scalar is needed causes "#VALUE!". Zero divisor or remainder denominator causes "#DIV0!".

Function names and arities (checked before evaluation of any arguments):
- ABS(expr) takes one scalar and returns its absolute value.
- IF(condition, yes, no) takes three arguments. Evaluate condition as scalar, then only the chosen branch (yes if nonzero, no otherwise), requiring its result to be scalar.
- SUM, MIN, MAX, COUNT, AVG each take one or more arguments, each an integer or a range. Evaluate arguments left to right, flatten each range in order, producing a list of integers. SUM gives the total, MIN/MAX the extreme, COUNT the length (including missing cells as zero), AVG the floor of sum divided by length.
- CLAMP(value, low, high) takes three scalar arguments and returns min(max(value,low),high). Evaluate and check each argument left to right.
- AND and OR take one or more scalar arguments, evaluated in order. AND stops at the first zero and returns 0, else 1; OR stops at the first nonzero and returns 1, else 0.
- An unknown name raises "#NAME!", a known name with wrong argument count raises "#ARITY!".

Cell evaluation: for each query independently begin with an empty active-cell stack. When evaluating a cell already on the current stack, raise "#CYCLE!" immediately, even if it is a direct self-reference. For a new cell, push it, read its integer or parse/evaluate its formula (or return zero for missing), requiring a scalar result, then pop it even when evaluation failed. Errors propagate through evaluated references, ranges, operands and selected branches unchanged. A dependency in an unselected branch is never evaluated. There is no precomputed global dependency error and no cross-query cache. Inputs are bounded so this recursive evaluation completes within one second.

Each query result is the integer value, or the exact error string. Final object: {"values":[query results in the given order]}. The sample expected output is /app/tests/visible.expected.

Visible input (/app/tests/visible.json):

```json
{"cells":{"A1":3,"A2":5,"B1":"=A1+A2*2","B2":"=SUM(A1:B1)","C1":"=IF(B2>10, B2, 0)"},"queries":["C1","B1","B2","Z1"]}
```

Visible output (/app/tests/visible.expected):

```json
{"values":[16,13,16,0]}
```
