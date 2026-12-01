Implement the following specification independently in Python 3.12 using only the standard library. Use only the specification and visible fixture bytes included below. Do not read any other task, solution, verifier, record, implementation, or repository file. Write your standalone source to experiments/difficulty-ladder/spec/reimpl/b1/implementation.py; create no other files in the repository. Return the worker completion receipt when finished. Do not run task checks or inspect withheld cases.

# Integer statement language

Implement /app/language.py with the Python 3.12 standard library. The input is one JSON object with a single string key "source". Interpret that source and print one compact JSON object using json.dumps(result, sort_keys=True, separators=(',', ':')) plus newline. Save the program's stdout for /app/tests/visible.json in /app/visible.out. Both the program and output file are required.

Source is ASCII. Offsets are zero-based character indices. A lexical pass reads the entire source before parsing. Skip space, tab, CR, LF and comments starting with # through but not including the next newline or end. Tokens are nonnegative decimal integers (leading zeros allowed), identifiers matching [A-Za-z_][A-Za-z_0-9]*, reserved words let, set, print, assert, if, else, repeat, and symbols + - * / % ! == != < <= > >= && || = ( ) { } , ; . The final dot in this sentence is punctuation, not a token. Recognize two-character symbols before one-character symbols. A character not beginning any token causes a lex error at its offset. End of input has offset len(source).

Parse all tokens before any evaluation. The grammar (quoted words and symbols are tokens; ID excludes reserved words; INT is an integer):
- program: zero or more statements then EOF.
- block: "{" zero or more statements "}".
- statement: "let" ID "=" expr ";" | "set" ID "=" expr ";" | "print" expr ";" | "assert" expr ";" | "if" expr block ["else" block] | "repeat" expr block.
- primary: INT | ID | ID "(" [expr ("," expr)*] ")" | "(" expr ")".
- unary: ("+" | "-" | "!") unary | primary.
- binary operators, in descending precedence: * / %, then + -, then < <= > >=, then == !=, then &&, then ||. Each level is left associative. expr is the lowest precedence level. No assignment expressions.
- A missing or unexpected token causes a parse error at the current token's offset (EOF if at the end). When choosing a statement or primary, a token that does not start any alternative is unexpected.

Evaluation is left to right, with a single global variable mapping, initially empty. Every expression evaluates to an unbounded integer. Arithmetic uses Python integer operations, including // for / and Python remainder for %. A zero right operand to / or % causes error kind "zero" at the operator offset. Comparison results are 0 or 1, as in Python; comparisons are independent binary operations, not chained. Unary ! returns 1 for zero, 0 otherwise; unary + and - have their usual meanings. && returns 0 without evaluating its right operand if the left is zero, otherwise 1 if its right is nonzero else 0. || returns 1 without evaluating its right operand if left nonzero, otherwise 1 if right nonzero else 0. Other binary operations evaluate both operands, left then right.

A bare ID looks up a variable; missing variable causes error "name" at that ID. The four built-in calls are abs(x), min(x,y), max(x,y), clamp(x,lo,hi), where clamp is min(max(x,lo),hi) (reversed bounds are allowed). Unknown call name causes "function" at that ID, and a wrong argument count causes "arity" there. Check call name and argument count before evaluating arguments, then evaluate arguments left to right.

Execute statements in order. let checks that the variable does not already exist, else "duplicate" at the ID; set checks that it exists, else "name" at the ID. Both checks occur before evaluating their right-hand expressions; update the variable only after successful evaluation. print appends a successfully evaluated expression value to the output integer list. assert evaluates its expression and causes "assert" at the assert keyword if the value is zero. if evaluates condition once and runs the first block if nonzero, the optional else block otherwise. repeat evaluates count once; if outside 0..20, error "range" at the repeat keyword; else execute the block exactly count times, with changes persisting between iterations. Variables never have local scope. No trailing semicolons after block statements. Inputs are short enough for all valid programs to finish within one second.

Stop at the first error. No error reverses earlier successful effects; in particular an error inside a block preserves prior successful statements. For lex or parse errors no evaluation occurs. The exact result keys are "variables" (mapping of current variable names to integers), "output" (list of printed integers), and "error" (null for success or {"kind":K,"at":OFFSET}). The visible case and expected output are under /app/tests/visible.json and /app/tests/visible.expected.

Visible input (/app/tests/visible.json):

```json
{"source":"let x = 3; repeat 2 {set x=x*2; print x;} if x >= 12 {print clamp(x, -1, 10);} else {print 0;}"}
```

Visible output (/app/tests/visible.expected):

```json
{"error":null,"output":[6,12,10],"variables":{"x":12}}
```
