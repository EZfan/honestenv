#!/bin/sh
set -eu
cat > /app/machine.py <<'PYTHON'
import json
import sys


class Machine:
    def __init__(self, data):
        self.program = data["program"]
        self.limit = data["limit"]
        self.pc = 0
        self.stack = []
        self.registers = {}
        self.output = []
        self.steps = 0
        self.status = None

    def need(self, count):
        if len(self.stack) < count:
            self.status = "underflow"
            return False
        return True

    def binary(self, opcode):
        if not self.need(2):
            return
        a, b = self.stack[-2:]
        if opcode in ("DIV", "MOD") and b == 0:
            self.status = "zero"
            return
        if opcode == "ADD":
            value = a + b
        elif opcode == "SUB":
            value = a - b
        elif opcode == "MUL":
            value = a * b
        elif opcode == "DIV":
            value = a // b
        elif opcode == "MOD":
            value = a % b
        elif opcode == "MIN":
            value = min(a, b)
        elif opcode == "MAX":
            value = max(a, b)
        elif opcode == "EQ":
            value = int(a == b)
        else:
            value = int(a < b)
        self.stack[-2:] = [value]

    def stack_instruction(self, opcode):
        if opcode == "POP":
            if self.need(1):
                self.stack.pop()
        elif opcode == "DUP":
            if self.need(1):
                self.stack.append(self.stack[-1])
        elif opcode == "SWAP":
            if self.need(2):
                self.stack[-2], self.stack[-1] = (
                    self.stack[-1], self.stack[-2]
                )
        elif opcode == "OVER":
            if self.need(2):
                self.stack.append(self.stack[-2])
        elif opcode == "ROT":
            if self.need(3):
                a, b, c = self.stack[-3:]
                self.stack[-3:] = [b, c, a]
        elif opcode == "NEG":
            if self.need(1):
                self.stack[-1] = -self.stack[-1]

    def execute(self, instruction):
        opcode, *args = instruction
        next_pc = self.pc + 1
        if opcode == "PUSH":
            self.stack.append(args[0])
        elif opcode in ("POP", "DUP", "SWAP", "OVER", "ROT", "NEG"):
            self.stack_instruction(opcode)
        elif opcode in (
            "ADD", "SUB", "MUL", "DIV", "MOD",
            "MIN", "MAX", "EQ", "LT"
        ):
            self.binary(opcode)
        elif opcode == "STORE":
            if self.need(1):
                self.registers[args[0]] = self.stack.pop()
        elif opcode == "LOAD":
            self.stack.append(self.registers.get(args[0], 0))
        elif opcode == "JMP":
            next_pc = args[0]
        elif opcode == "JZ":
            if self.need(1):
                if self.stack.pop() == 0:
                    next_pc = args[0]
        elif opcode == "OUT":
            if self.need(1):
                self.output.append(self.stack.pop())
        elif opcode == "HALT":
            self.status = "halt"
        else:
            self.status = "opcode"
        if self.status is None or self.status == "halt":
            self.pc = next_pc
            self.steps += 1

    def run(self):
        while self.status is None:
            if not 0 <= self.pc < len(self.program):
                self.status = "end"
                break
            if self.steps == self.limit:
                self.status = "limit"
                break
            instruction = self.program[self.pc]
            self.execute(instruction)
        return {
            "pc": self.pc,
            "steps": self.steps,
            "stack": self.stack,
            "registers": self.registers,
            "output": self.output,
            "status": self.status,
        }


def main():
    machine = Machine(json.load(sys.stdin))
    result = machine.run()
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
PYTHON
python /app/machine.py < /app/tests/visible.json > /app/visible.out
