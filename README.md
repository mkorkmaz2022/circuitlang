# CircuitLang — D2 Part 1 Implementation

**CSE 341 — Concepts of Programming Languages**  
Gebze Technical University, Spring 2026  
Student: Muhammed Korkmaz

---

## Part 1 Scope

| Component | Status |
|-----------|--------|
| Lexer | Complete (`circuitlang_lexer.py`) |
| Recursive-descent parser | Complete (`circuitlang_parser.py`) |
| AST dataclasses with structural TypeNode | Complete |
| `--dump-ast` output | Complete |
| Line + column numbered error messages | Complete |
| Type checker | Reserved for Part 2 |
| Interpreter | Reserved for Part 2 |

---

## Requirements

- Python 3.10 or newer
- No external packages — only the standard library

---

## Files

```
circuitlang_parser.py            Main implementation (lexer + parser + AST + CLI)
circuitlang_lexer.py             Standalone lexer (for reference / journal)
README.md                        This file
examples/
    valid/
        01_half_adder.cl
        02_bus_and_precedence.cl
        03_control_and_propagate.cl
    invalid/
        01_missing_semicolon.cl
        02_bad_propagate.cl
        03_chained_comparison.cl
        04_missing_port_name.cl
        05_bad_expression.cl
```

---

## How to run

```bash
# Parse a valid program
python3 circuitlang_parser.py examples/valid/01_half_adder.cl

# Dump the AST
python3 circuitlang_parser.py examples/valid/01_half_adder.cl --dump-ast

# Run all examples manually
for f in examples/valid/*.cl; do python3 circuitlang_parser.py "$f"; done
for f in examples/invalid/*.cl; do python3 circuitlang_parser.py "$f"; done
```

---

## Port declaration syntax

Port declarations follow the form `direction name : type`:

```
circuit HalfAdder(input a : bit, input b : bit,
                  output sum : bit, output carry : bit) { ... }
```

This mirrors wire declarations (`wire x : bit = ...`) for consistency.

---

## Token taxonomy

| Token type | Examples |
|-----------|---------|
| `CONTROL_KW` | `circuit`, `wire`, `if`, `propagate`, `until`, `stable`, ... |
| `TYPE` | `bit`, `int`, `bool`, `bus` |
| `GATE` | `AND`, `OR`, `NOT`, `XOR`, `NAND`, `NOR` |
| `BOOL` | `true`, `false` |
| `BIT` | `0`, `1` (negative lookahead: `[01](?![0-9])`) |
| `INT` | `2`, `16`, `42` |
| `IDENT` | `HalfAdder`, `sum`, `carry_out` |
| `OP` | `==`, `!=`, `+`, `&`, `;`, `{`, ... |

---

## Operator precedence (D1 §3.2)

| Level | Operators | Associativity |
|-------|-----------|---------------|
| 1 | `== != < <= > >=` | Non-associative |
| 2 | `\|` | Left |
| 3 | `^` | Left |
| 4 | `&` | Left |
| 5 | `+ -` | Left |
| 6 | `* / %` | Left |
| 7 | `~ -` (unary) | Right |
| 8 | Gate calls, literals, `(expr)` | — |

---

## AST nodes

| Node | Key fields |
|------|-----------|
| `Program` | `circuits`, `simulate` |
| `CircuitDecl` | `name`, `ports`, `body`, `line` |
| `PortDecl` | `direction`, `name`, `type_`, `line` |
| `TypeNode` | `BitType` / `IntType` / `BoolType` / `BusType(size)` |
| `WireDecl` | `name`, `type_`, `init`, `line` |
| `WireAssign` | `target`, `value`, `line` |
| `IfStmt` | `condition`, `then_body`, `else_body`, `line` |
| `PropagateLoop` | `body`, `line` |
| `InstanceStmt` | `circuit_name`, `instance_name`, `args`, `line` |
| `PrintStmt` | `expr`, `line` |
| `BinOp` | `op`, `left`, `right`, `line` |
| `UnaryOp` | `op`, `operand`, `line` |
| `GateExpr` | `gate`, `args`, `line` |
| `Ident` | `name`, `line` |
| `Subscript` | `name`, `index`, `line` |
| `Literal` | `value`, `kind` (`bit`/`int`/`bool`), `line` |
