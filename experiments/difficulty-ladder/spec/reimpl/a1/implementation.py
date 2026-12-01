import json
import sys


def run(data):
    program = data['program']
    limit = data['limit']
    stack = []
    registers = {}
    output = []
    pc = 0
    steps = 0
    required = {
        'POP': 1, 'DUP': 1, 'SWAP': 2, 'OVER': 2, 'ROT': 3,
        'ADD': 2, 'SUB': 2, 'MUL': 2, 'DIV': 2, 'MOD': 2,
        'MIN': 2, 'MAX': 2, 'EQ': 2, 'LT': 2, 'NEG': 1,
        'STORE': 1, 'JZ': 1, 'OUT': 1,
    }
    binary = {'ADD', 'SUB', 'MUL', 'DIV', 'MOD', 'MIN', 'MAX', 'EQ', 'LT'}
    known = set(required) | {'PUSH', 'LOAD', 'JMP', 'HALT'}

    while True:
        if pc < 0 or pc >= len(program):
            status = 'end'
            break
        if steps == limit:
            status = 'limit'
            break
        instruction = program[pc]
        op = instruction[0]
        if op not in known:
            status = 'opcode'
            break
        if len(stack) < required.get(op, 0):
            status = 'underflow'
            break
        if op in ('DIV', 'MOD') and stack[-1] == 0:
            status = 'zero'
            break

        next_pc = pc + 1
        if op == 'PUSH':
            stack.append(instruction[1])
        elif op == 'POP':
            stack.pop()
        elif op == 'DUP':
            stack.append(stack[-1])
        elif op == 'SWAP':
            stack[-2], stack[-1] = stack[-1], stack[-2]
        elif op == 'OVER':
            stack.append(stack[-2])
        elif op == 'ROT':
            stack[-3:] = [stack[-2], stack[-1], stack[-3]]
        elif op in binary:
            b = stack.pop()
            a = stack.pop()
            if op == 'ADD': value = a + b
            elif op == 'SUB': value = a - b
            elif op == 'MUL': value = a * b
            elif op == 'DIV': value = a // b
            elif op == 'MOD': value = a % b
            elif op == 'MIN': value = min(a, b)
            elif op == 'MAX': value = max(a, b)
            elif op == 'EQ': value = int(a == b)
            else: value = int(a < b)
            stack.append(value)
        elif op == 'NEG':
            stack[-1] = -stack[-1]
        elif op == 'STORE':
            registers[instruction[1]] = stack.pop()
        elif op == 'LOAD':
            stack.append(registers.get(instruction[1], 0))
        elif op == 'JMP':
            next_pc = instruction[1]
        elif op == 'JZ':
            if stack.pop() == 0:
                next_pc = instruction[1]
        elif op == 'OUT':
            output.append(stack.pop())

        pc = next_pc
        steps += 1
        if op == 'HALT':
            status = 'halt'
            break

    return {'pc': pc, 'steps': steps, 'stack': stack,
            'registers': registers, 'output': output, 'status': status}


def main():
    # Python's default decimal conversion limit is incompatible with unbounded integers.
    if hasattr(sys, 'set_int_max_str_digits'):
        sys.set_int_max_str_digits(0)
    result = run(json.load(sys.stdin))
    print(json.dumps(result, sort_keys=True, separators=(',', ':')))


if __name__ == '__main__':
    main()
