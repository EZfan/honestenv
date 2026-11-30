Implement the following specification independently in Python 3.12 using only the standard library. Use only the specification and visible fixture bytes included below. Do not read any other task, solution, verifier, record, implementation, or repository file. Write your standalone source to experiments/difficulty-ladder/spec/reimpl/a1/implementation.py; create no other files in the repository. Return the worker completion receipt when finished. Do not run task checks or inspect withheld cases.

# Stack machine

Implement /app/machine.py using Python 3.12's standard library. It reads one JSON object from stdin and prints one JSON object to stdout using json.dumps(result, sort_keys=True, separators=(',', ':')) followed by a newline. Run it on /app/tests/visible.json and save stdout as /app/visible.out. Both files are required.

The input object has "program" (a list of nonempty arrays of instructions) and "limit" (a positive integer). Each instruction starts with an uppercase opcode. Its remaining items are operands; all operands have the specified type. Inputs are well-formed JSON. Integers are unbounded. The program counter pc starts at 0, the stack is empty (bottom first), registers are empty, and output is an empty list.

Each successful instruction consumes one step; an error consumes none. Set next pc to pc+1 unless stated otherwise. Before fetching, if pc is outside the program, stop with status "end"; otherwise if steps equals limit, stop with "limit". A HALT instruction consumes one step and stops with "halt"; pc advances by one even then.

Instructions, with operands in parentheses:
- PUSH(n): push integer n.
- POP: discard top.
- DUP: push a copy of top.
- SWAP: exchange the top two.
- OVER: copy the second item from top onto top.
- ROT: replace the top three items [a,b,c] by [b,c,a].
- ADD, SUB, MUL, DIV, MOD, MIN, MAX, EQ, LT: pop b then a, push respectively a+b, a-b, a*b, a//b, a%b, min(a,b), max(a,b), int(a==b), int(a<b). DIV and MOD use Python floor semantics.
- NEG: replace top x with -x.
- STORE(name): pop top and assign to register name (a string).
- LOAD(name): push the value of register name, defaulting to zero without creating a register.
- JMP(target): set next pc to target (integer, including out-of-range targets).
- JZ(target): pop top, setting next pc to target exactly when it was zero.
- OUT: pop top and append it to output.
- HALT: stop as described above.

For any instruction requiring stack items, if too few exist stop immediately with "underflow". If DIV or MOD has zero divisor, stop with "zero". An unrecognized opcode stops with "opcode". No failing instruction changes any state (including pc and step count). No other errors occur.

The result object has exactly six keys: "pc", "steps", "stack", "registers", "output", "status". Each is the final value defined above.

For example, {"program":[["PUSH",4],["DUP"],["MUL"],["OUT"],["HALT"]],"limit":10} produces {"output":[16],"pc":5,"registers":{},"stack":[],"status":"halt","steps":5} plus newline. The visible case and exact expected result are in /app/tests/visible.json and /app/tests/visible.expected. Other cases follow the same specification.

Visible input (/app/tests/visible.json):

```json
{"limit":10,"program":[["PUSH",4],["DUP"],["MUL"],["OUT"],["HALT"]]}
```

Visible output (/app/tests/visible.expected):

```json
{"output":[16],"pc":5,"registers":{},"stack":[],"status":"halt","steps":5}
```
