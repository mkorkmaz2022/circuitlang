"""
CircuitLang Recursive-Descent Parser
=====================================
Usage:
    python circuitlang_parser.py source.cl           # parse only
    python circuitlang_parser.py source.cl --dump-ast # parse + print AST

Token type taxonomy
--------------------
Numeric:
  TT_BIT        bare "0" or "1"           -> bit literal / valid bus size
  TT_INT        2-9 or any multi-digit    -> int literal / bus size

Keyword categories (all resolved at lex time, no post-hoc value checks):
  TT_CONTROL_KW circuit, simulate, wire, if, else, propagate, until,
                stable, instance, print, input, output
  TT_TYPE       bit, int, bool, bus
  TT_GATE       AND, OR, NOT, XOR, NAND, NOR
  TT_BOOL       true, false

Other:
  TT_IDENT      user-defined identifiers
  TT_OP         operators and punctuation
  TT_EOF        end of input

Parser dispatch
---------------
  control flow  -> _check(TT_CONTROL_KW, 'if') / 'wire' / 'circuit' etc.
  type position -> _check(TT_TYPE)               (no value check needed)
  gate call     -> _check(TT_GATE)               (no value check needed)
  bool literal  -> _check(TT_BOOL)               (no value check needed)
"""

from __future__ import annotations
import sys
import argparse
from dataclasses import dataclass
from typing import Optional, Union


# ---------------------------------------------------------------------------
# AST -- expressions
# ---------------------------------------------------------------------------

@dataclass
class Ident:
    name: str
    line: int

@dataclass
class Literal:
    value: Union[int, bool]
    kind:  str               # 'bit' | 'int' | 'bool'
    line:  int

@dataclass
class BinOp:
    op:    str
    left:  "Expr"
    right: "Expr"
    line:  int

@dataclass
class UnaryOp:
    op:      str
    operand: "Expr"
    line:    int

@dataclass
class GateExpr:
    gate: str
    args: list["Expr"]
    line: int

@dataclass
class Subscript:
    name:  str
    index: "Expr"
    line:  int

Expr = Union[BinOp, UnaryOp, GateExpr, Subscript, Ident, Literal]


# ---------------------------------------------------------------------------
# AST -- types
# ---------------------------------------------------------------------------

@dataclass
class BitType:
    line: int

@dataclass
class IntType:
    line: int

@dataclass
class BoolType:
    line: int

@dataclass
class BusType:
    size: int   # always >= 1
    line: int

Type = Union[BitType, IntType, BoolType, BusType]


# ---------------------------------------------------------------------------
# AST -- statements and declarations
# ---------------------------------------------------------------------------

@dataclass
class PortDecl:
    direction: str   # 'input' | 'output'
    name:      str
    type_:     Type
    line:      int

@dataclass
class WireDecl:
    name:  str
    type_: Type
    init:  Expr
    line:  int

@dataclass
class WireAssign:
    target: Union[Ident, Subscript]
    value:  Expr
    line:   int

@dataclass
class IfStmt:
    condition: Expr
    then_body: list["Stmt"]
    else_body: list["Stmt"]
    line:      int

@dataclass
class PropagateLoop:
    body: list["Stmt"]
    line: int

@dataclass
class InstanceStmt:
    circuit_name:  str
    instance_name: str
    args:          list[Expr]
    line:          int

@dataclass
class PrintStmt:
    expr: Expr
    line: int

Stmt = Union[WireDecl, WireAssign, IfStmt, PropagateLoop, InstanceStmt, PrintStmt]

@dataclass
class CircuitDecl:
    name:  str
    ports: list[PortDecl]
    body:  list[Stmt]
    line:  int

@dataclass
class Program:
    circuits: list[CircuitDecl]
    simulate: list[Stmt]


# ---------------------------------------------------------------------------
# Lexer
# ---------------------------------------------------------------------------

# ── Token type constants ─────────────────────────────────────────────────────

TT_BIT        = 'BIT'         # "0" | "1"
TT_INT        = 'INT'         # 2, 3, 42, ...
TT_CONTROL_KW = 'CONTROL_KW'  # circuit, simulate, wire, if, else, ...
TT_TYPE       = 'TYPE'        # bit, int, bool, bus
TT_GATE       = 'GATE'        # AND, OR, NOT, XOR, NAND, NOR
TT_BOOL       = 'BOOL'        # true, false
TT_IDENT      = 'IDENT'       # user identifiers
TT_OP         = 'OP'          # operators and punctuation
TT_EOF        = 'EOF'

# ── Keyword sets (checked in this order inside tokenize) ─────────────────────

CONTROL_KEYWORDS: frozenset[str] = frozenset({
    'circuit', 'simulate', 'wire', 'if', 'else',
    'propagate', 'until', 'stable',
    'instance', 'print', 'input', 'output',
})

TYPE_KEYWORDS: frozenset[str] = frozenset({
    'bit', 'int', 'bool', 'bus',
})

GATE_NAMES: frozenset[str] = frozenset({
    'AND', 'OR', 'NOT', 'XOR', 'NAND', 'NOR',
})

BOOL_LITERALS: frozenset[str] = frozenset({
    'true', 'false',
})


@dataclass
class Token:
    type:  str
    value: str
    line:  int
    col:   int = 1

    def __repr__(self) -> str:
        return (f"Token({self.type}, {self.value!r}, "
                f"line={self.line}, col={self.col})")


def _classify_word(word: str) -> str:
    """Return the token type for an alphabetic word.

    Checked in priority order so that each category is mutually exclusive
    and the mapping is documented in one place.
    """
    if word in CONTROL_KEYWORDS: return TT_CONTROL_KW
    if word in TYPE_KEYWORDS:    return TT_TYPE
    if word in GATE_NAMES:       return TT_GATE
    if word in BOOL_LITERALS:    return TT_BOOL
    return TT_IDENT


def tokenize(src: str) -> list[Token]:
    tokens: list[Token] = []
    line = 1
    col  = 1
    i    = 0
    n    = len(src)

    while i < n:

        # ── Whitespace ───────────────────────────────────────────────────────
        if src[i] in ' \t\r':
            col += 1; i += 1; continue
        if src[i] == '\n':
            line += 1; col = 1; i += 1; continue

        # ── Line comments ────────────────────────────────────────────────────
        if src[i:i+2] == '//':
            while i < n and src[i] != '\n':
                col += 1; i += 1
            continue

        # ── Multi-character operators ────────────────────────────────────────
        if src[i:i+2] in ('==', '!=', '<=', '>='):
            tokens.append(Token(TT_OP, src[i:i+2], line, col))
            col += 2; i += 2; continue

        # ── Single-character operators / punctuation ─────────────────────────
        if src[i] in '(){},;:[]|^&+-*/%~<>=!':
            tokens.append(Token(TT_OP, src[i], line, col))
            col += 1; i += 1; continue

        # ── Numeric literals ─────────────────────────────────────────────────
        #   Scan the full digit run, then classify by the raw string:
        #     raw in ("0","1")  ->  TT_BIT
        #     anything else    ->  TT_INT
        if src[i].isdigit():
            start_col = col
            j = i
            while j < n and src[j].isdigit():
                j += 1; col += 1
            raw = src[i:j]
            tt  = TT_BIT if raw in ('0', '1') else TT_INT
            tokens.append(Token(tt, raw, line, start_col))
            i = j
            continue

        # ── Words: control keywords, types, gates, booleans, identifiers ─────
        #   _classify_word() checks the four keyword sets in priority order.
        if src[i].isalpha() or src[i] == '_':
            start_col = col
            j = i
            while j < n and (src[j].isalnum() or src[j] == '_'):
                j += 1; col += 1
            word = src[i:j]
            tokens.append(Token(_classify_word(word), word, line, start_col))
            i = j
            continue

        raise SyntaxError(
            f"Unknown character {src[i]!r} at line {line}, column {col}"
        )

    tokens.append(Token(TT_EOF, '', line, col))
    return tokens


# ---------------------------------------------------------------------------
# ParseError
# ---------------------------------------------------------------------------

class ParseError(Exception):
    def __init__(self, msg: str, line: int, col: int):
        super().__init__(f"Line {line}, column {col}: {msg}")
        self.line = line
        self.col  = col


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

class Parser:
    def __init__(self, tokens: list[Token]):
        self._tokens = tokens
        self._pos    = 0

    # ── Token navigation helpers ─────────────────────────────────────────────

    def _peek(self) -> Token:
        return self._tokens[self._pos]

    def _advance(self) -> Token:
        tok = self._tokens[self._pos]; self._pos += 1; return tok

    def _at_end(self) -> bool:
        return self._peek().type == TT_EOF

    def _check(self, type_: str, value: Optional[str] = None) -> bool:
        tok = self._peek()
        return tok.type == type_ and (value is None or tok.value == value)

    def _match(self, type_: str, value: Optional[str] = None) -> Optional[Token]:
        return self._advance() if self._check(type_, value) else None

    def _tok_desc(self, tok: Token) -> str:
        return "end of file" if tok.type == TT_EOF else f"{tok.type} {tok.value!r}"

    def _expect(self, type_: str, value: Optional[str] = None,
                context: str = "") -> Token:
        tok = self._match(type_, value)
        if tok is None:
            cur  = self._peek()
            want = repr(value) if value else type_
            ctx  = f" {context};" if context else ""
            raise ParseError(
                f"expected {want}{ctx} got {self._tok_desc(cur)}",
                cur.line, cur.col,
            )
        return tok

    # ── Top-level ────────────────────────────────────────────────────────────

    def parse_program(self) -> Program:
        circuits: list[CircuitDecl] = []
        while self._check(TT_CONTROL_KW, 'circuit'):
            circuits.append(self.parse_circuit_decl())
        sim = self.parse_simulation_block()
        if not self._at_end():
            cur = self._peek()
            raise ParseError(
                f"unexpected {self._tok_desc(cur)} after top-level declarations",
                cur.line, cur.col,
            )
        return Program(circuits=circuits, simulate=sim)

    # ── Circuit declaration ──────────────────────────────────────────────────

    def parse_circuit_decl(self) -> CircuitDecl:
        tok  = self._expect(TT_CONTROL_KW, 'circuit')
        name = self._expect(TT_IDENT, context="after 'circuit'").value
        self._expect(TT_OP, '(', context=f"after circuit name '{name}'")
        ports: list[PortDecl] = []
        if not self._check(TT_OP, ')'):
            ports = self.parse_port_list()
        self._expect(TT_OP, ')', context="to close port list")
        self._expect(TT_OP, '{', context="to open circuit body")
        body = self.parse_statement_list('}')
        self._expect(TT_OP, '}', context="to close circuit body")
        return CircuitDecl(name=name, ports=ports, body=body, line=tok.line)

    def parse_port_list(self) -> list[PortDecl]:
        ports = [self.parse_port_decl()]
        while self._match(TT_OP, ','):
            ports.append(self.parse_port_decl())
        return ports

    def parse_port_decl(self) -> PortDecl:
        # direction: TT_CONTROL_KW 'input' | 'output'
        tok = self._peek()
        if not (tok.type == TT_CONTROL_KW and tok.value in ('input', 'output')):
            raise ParseError(
                f"expected 'input' or 'output' as port direction; "
                f"got {self._tok_desc(tok)}",
                tok.line, tok.col,
            )
        direction = self._advance().value
        name_tok  = self._expect(TT_IDENT,
                                 context=f"as port name after '{direction}'")
        self._expect(TT_OP, ':', context=f"after port name '{name_tok.value}'")
        return PortDecl(direction=direction, name=name_tok.value,
                        type_=self.parse_type(), line=tok.line)

    # ── Type parser ──────────────────────────────────────────────────────────
    #
    # Dispatch purely on TT_TYPE — no value checks needed at call sites.
    # bus[N] accepts TT_BIT ('1') and TT_INT ('8','16',...) as the size.
    #
    def parse_type(self) -> Type:
        # Expect a TT_TYPE token
        tok = self._peek()
        if tok.type != TT_TYPE:
            raise ParseError(
                f"expected a type ('bit', 'int', 'bool', or 'bus[N]'); "
                f"got {self._tok_desc(tok)}",
                tok.line, tok.col,
            )
        self._advance()

        if tok.value == 'bit':  return BitType(line=tok.line)
        if tok.value == 'int':  return IntType(line=tok.line)
        if tok.value == 'bool': return BoolType(line=tok.line)

        # tok.value == 'bus'
        self._expect(TT_OP, '[', context="after 'bus'")
        size_tok = self._peek()
        if size_tok.type not in (TT_BIT, TT_INT):
            raise ParseError(
                f"expected an integer size after 'bus['; "
                f"got {self._tok_desc(size_tok)}",
                size_tok.line, size_tok.col,
            )
        self._advance()
        size = int(size_tok.value)
        if size < 1:
            raise ParseError(
                f"bus size must be >= 1; got {size}",
                size_tok.line, size_tok.col,
            )
        self._expect(TT_OP, ']', context="to close bus size")
        return BusType(size=size, line=tok.line)

    # ── Simulation block ─────────────────────────────────────────────────────

    def parse_simulation_block(self) -> list[Stmt]:
        self._expect(TT_CONTROL_KW, 'simulate',
                     context="expected top-level 'simulate' block")
        self._expect(TT_OP, '{', context="to open simulate block")
        body = self.parse_statement_list('}')
        self._expect(TT_OP, '}', context="to close simulate block")
        return body

    # ── Statements ───────────────────────────────────────────────────────────

    def parse_statement_list(self, until: str) -> list[Stmt]:
        stmts: list[Stmt] = []
        while not self._check(TT_OP, until) and not self._at_end():
            stmts.append(self.parse_statement())
        return stmts

    def parse_statement(self) -> Stmt:
        tok = self._peek()

        # All control keywords that can start a statement
        if tok.type == TT_CONTROL_KW:
            if tok.value == 'wire':
                stmt = self.parse_wire_decl()
                self._expect(TT_OP, ';', context="after wire declaration")
                return stmt
            if tok.value == 'if':
                return self.parse_if_statement()
            if tok.value == 'propagate':
                return self.parse_propagate_loop()
            if tok.value == 'instance':
                stmt = self.parse_instance_stmt()
                self._expect(TT_OP, ';', context="after instance statement")
                return stmt
            if tok.value == 'print':
                stmt = self.parse_print_stmt()
                self._expect(TT_OP, ';', context="after print statement")
                return stmt

        # Identifier-started assignment
        if tok.type == TT_IDENT:
            stmt = self.parse_wire_assignment()
            self._expect(TT_OP, ';', context="after wire assignment")
            return stmt

        raise ParseError(
            f"unexpected {self._tok_desc(tok)} at start of statement",
            tok.line, tok.col,
        )

    def parse_wire_decl(self) -> WireDecl:
        tok  = self._expect(TT_CONTROL_KW, 'wire')
        name = self._expect(TT_IDENT, context="as wire name after 'wire'").value
        self._expect(TT_OP, ':', context=f"after wire name '{name}'")
        type_ = self.parse_type()
        self._expect(TT_OP, '=',
                     context=f"after wire type in declaration of '{name}'")
        return WireDecl(name=name, type_=type_,
                        init=self.parse_expression(), line=tok.line)

    def parse_wire_assignment(self) -> WireAssign:
        name_tok = self._expect(TT_IDENT)
        if self._match(TT_OP, '['):
            index = self.parse_expression()
            self._expect(TT_OP, ']',
                         context=f"to close subscript on '{name_tok.value}'")
            target: Union[Ident, Subscript] = Subscript(
                name=name_tok.value, index=index, line=name_tok.line)
        else:
            target = Ident(name=name_tok.value, line=name_tok.line)
        self._expect(TT_OP, '=',
                     context=f"in assignment to '{name_tok.value}'")
        return WireAssign(target=target, value=self.parse_expression(),
                          line=name_tok.line)

    def parse_if_statement(self) -> IfStmt:
        tok = self._expect(TT_CONTROL_KW, 'if')
        self._expect(TT_OP, '(', context="after 'if'")
        cond = self.parse_expression()
        self._expect(TT_OP, ')', context="to close if condition")
        self._expect(TT_OP, '{', context="to open if body")
        then_body = self.parse_statement_list('}')
        self._expect(TT_OP, '}', context="to close if body")
        else_body: list[Stmt] = []
        if self._match(TT_CONTROL_KW, 'else'):
            self._expect(TT_OP, '{', context="to open else body")
            else_body = self.parse_statement_list('}')
            self._expect(TT_OP, '}', context="to close else body")
        return IfStmt(condition=cond, then_body=then_body,
                      else_body=else_body, line=tok.line)

    def parse_propagate_loop(self) -> PropagateLoop:
        tok = self._expect(TT_CONTROL_KW, 'propagate')
        self._expect(TT_CONTROL_KW, 'until',  context="after 'propagate'")
        self._expect(TT_CONTROL_KW, 'stable', context="after 'propagate until'")
        self._expect(TT_OP, '{', context="to open propagate body")
        body = self.parse_statement_list('}')
        self._expect(TT_OP, '}', context="to close propagate body")
        return PropagateLoop(body=body, line=tok.line)

    def parse_instance_stmt(self) -> InstanceStmt:
        tok           = self._expect(TT_CONTROL_KW, 'instance')
        circuit_name  = self._expect(
            TT_IDENT, context="as circuit type after 'instance'").value
        instance_name = self._expect(
            TT_IDENT,
            context=f"as instance name after '{circuit_name}'").value
        self._expect(TT_OP, '(',
                     context=f"after instance name '{instance_name}'")
        args: list[Expr] = []
        if not self._check(TT_OP, ')'):
            args = self.parse_argument_list()
        self._expect(TT_OP, ')', context="to close instance argument list")
        return InstanceStmt(circuit_name=circuit_name,
                            instance_name=instance_name,
                            args=args, line=tok.line)

    def parse_argument_list(self) -> list[Expr]:
        args = [self.parse_expression()]
        while self._match(TT_OP, ','):
            args.append(self.parse_expression())
        return args

    def parse_print_stmt(self) -> PrintStmt:
        tok = self._expect(TT_CONTROL_KW, 'print')
        self._expect(TT_OP, '(', context="after 'print'")
        expr = self.parse_expression()
        self._expect(TT_OP, ')', context="to close print argument")
        return PrintStmt(expr=expr, line=tok.line)

    # ── Expressions: all binary operators LEFT-associative via while loops ───

    def parse_expression(self) -> Expr:
        return self.parse_comparison_expr()

    def parse_comparison_expr(self) -> Expr:
        # Level 1: == != < <= > >=  non-associative (at most one per expr)
        left = self.parse_bitwise_or_expr()
        tok  = self._peek()
        if tok.value in ('==', '!=', '<', '<=', '>', '>='):
            op_tok = self._advance()
            left   = BinOp(op=op_tok.value, left=left,
                           right=self.parse_bitwise_or_expr(),
                           line=op_tok.line)
        return left

    def parse_bitwise_or_expr(self) -> Expr:
        left = self.parse_bitwise_xor_expr()
        while self._check(TT_OP, '|'):
            op_tok = self._advance()
            left   = BinOp(op='|', left=left,
                           right=self.parse_bitwise_xor_expr(),
                           line=op_tok.line)
        return left

    def parse_bitwise_xor_expr(self) -> Expr:
        left = self.parse_bitwise_and_expr()
        while self._check(TT_OP, '^'):
            op_tok = self._advance()
            left   = BinOp(op='^', left=left,
                           right=self.parse_bitwise_and_expr(),
                           line=op_tok.line)
        return left

    def parse_bitwise_and_expr(self) -> Expr:
        left = self.parse_additive_expr()
        while self._check(TT_OP, '&'):
            op_tok = self._advance()
            left   = BinOp(op='&', left=left,
                           right=self.parse_additive_expr(),
                           line=op_tok.line)
        return left

    def parse_additive_expr(self) -> Expr:
        left = self.parse_multiplicative_expr()
        while self._peek().value in ('+', '-'):
            op_tok = self._advance()
            left   = BinOp(op=op_tok.value, left=left,
                           right=self.parse_multiplicative_expr(),
                           line=op_tok.line)
        return left

    def parse_multiplicative_expr(self) -> Expr:
        left = self.parse_unary_expr()
        while self._peek().value in ('*', '/', '%'):
            op_tok = self._advance()
            left   = BinOp(op=op_tok.value, left=left,
                           right=self.parse_unary_expr(),
                           line=op_tok.line)
        return left

    def parse_unary_expr(self) -> Expr:
        tok = self._peek()
        if tok.type == TT_OP and tok.value in ('~', '-'):
            op_tok = self._advance()
            return UnaryOp(op=op_tok.value,
                           operand=self.parse_unary_expr(),
                           line=op_tok.line)
        return self.parse_primary_or_gate()

    def parse_primary_or_gate(self) -> Expr:
        # TT_GATE dispatch: no value list needed
        if self._check(TT_GATE):
            return self.parse_gate_expr()
        return self.parse_primary_expr()

    def parse_gate_expr(self) -> GateExpr:
        gate_tok = self._advance()   # TT_GATE token
        self._expect(TT_OP, '(', context=f"after gate '{gate_tok.value}'")
        args: list[Expr] = [self.parse_expression()]
        while self._match(TT_OP, ','):
            args.append(self.parse_expression())
        self._expect(TT_OP, ')',
                     context=f"to close '{gate_tok.value}' argument list")
        return GateExpr(gate=gate_tok.value, args=args, line=gate_tok.line)

    # ── Primary expressions ──────────────────────────────────────────────────
    #
    # TT_BOOL  -> Literal(kind='bool')  no value list check needed
    # TT_BIT   -> Literal(kind='bit')   token type IS the kind
    # TT_INT   -> Literal(kind='int')   token type IS the kind
    # TT_IDENT -> Ident or Subscript
    #
    def parse_primary_expr(self) -> Expr:
        tok = self._peek()

        if tok.type == TT_OP and tok.value == '(':
            self._advance()
            expr = self.parse_expression()
            self._expect(TT_OP, ')', context="to close parenthesised expression")
            return expr

        # TT_BOOL: dispatch by type, not by value list
        if tok.type == TT_BOOL:
            self._advance()
            return Literal(value=(tok.value == 'true'),
                           kind='bool', line=tok.line)

        if tok.type == TT_BIT:
            self._advance()
            return Literal(value=int(tok.value), kind='bit', line=tok.line)

        if tok.type == TT_INT:
            self._advance()
            return Literal(value=int(tok.value), kind='int', line=tok.line)

        if tok.type == TT_IDENT:
            self._advance()
            if self._match(TT_OP, '['):
                index = self.parse_expression()
                self._expect(TT_OP, ']',
                             context=f"to close subscript on '{tok.value}'")
                return Subscript(name=tok.value, index=index, line=tok.line)
            return Ident(name=tok.value, line=tok.line)

        raise ParseError(
            f"expected an expression (identifier, literal, gate call, or '('); "
            f"got {self._tok_desc(tok)}",
            tok.line, tok.col,
        )


# ---------------------------------------------------------------------------
# AST pretty-printer
# ---------------------------------------------------------------------------

def _type_desc(t: Type) -> str:
    if isinstance(t, BitType):  return "bit"
    if isinstance(t, IntType):  return "int"
    if isinstance(t, BoolType): return "bool"
    if isinstance(t, BusType):  return f"bus[{t.size}]"
    return repr(t)


def dump_ast(node, indent: int = 0) -> None:
    pad = "  " * indent
    if isinstance(node, Program):
        print(f"{pad}Program")
        for c in node.circuits:  dump_ast(c, indent + 1)
        print(f"{pad}  simulate:")
        for s in node.simulate:  dump_ast(s, indent + 2)
    elif isinstance(node, CircuitDecl):
        print(f"{pad}CircuitDecl name={node.name!r} line={node.line}")
        for p in node.ports:     dump_ast(p, indent + 1)
        for s in node.body:      dump_ast(s, indent + 1)
    elif isinstance(node, PortDecl):
        print(f"{pad}PortDecl dir={node.direction} name={node.name!r}"
              f" type={_type_desc(node.type_)} line={node.line}")
    elif isinstance(node, WireDecl):
        print(f"{pad}WireDecl name={node.name!r}"
              f" type={_type_desc(node.type_)} line={node.line}")
        dump_ast(node.init, indent + 1)
    elif isinstance(node, WireAssign):
        print(f"{pad}WireAssign line={node.line}")
        dump_ast(node.target, indent + 1)
        dump_ast(node.value,  indent + 1)
    elif isinstance(node, IfStmt):
        print(f"{pad}IfStmt line={node.line}")
        print(f"{pad}  condition:")
        dump_ast(node.condition, indent + 2)
        print(f"{pad}  then:")
        for s in node.then_body: dump_ast(s, indent + 2)
        if node.else_body:
            print(f"{pad}  else:")
            for s in node.else_body: dump_ast(s, indent + 2)
    elif isinstance(node, PropagateLoop):
        print(f"{pad}PropagateLoop line={node.line}")
        for s in node.body:      dump_ast(s, indent + 1)
    elif isinstance(node, InstanceStmt):
        print(f"{pad}InstanceStmt circuit={node.circuit_name!r}"
              f" name={node.instance_name!r} line={node.line}")
        for a in node.args:      dump_ast(a, indent + 1)
    elif isinstance(node, PrintStmt):
        print(f"{pad}PrintStmt line={node.line}")
        dump_ast(node.expr, indent + 1)
    elif isinstance(node, BinOp):
        print(f"{pad}BinOp op={node.op!r} line={node.line}")
        dump_ast(node.left,  indent + 1)
        dump_ast(node.right, indent + 1)
    elif isinstance(node, UnaryOp):
        print(f"{pad}UnaryOp op={node.op!r} line={node.line}")
        dump_ast(node.operand, indent + 1)
    elif isinstance(node, GateExpr):
        print(f"{pad}GateExpr gate={node.gate!r} line={node.line}")
        for a in node.args:      dump_ast(a, indent + 1)
    elif isinstance(node, Subscript):
        print(f"{pad}Subscript name={node.name!r} line={node.line}")
        dump_ast(node.index, indent + 1)
    elif isinstance(node, Ident):
        print(f"{pad}Ident name={node.name!r} line={node.line}")
    elif isinstance(node, Literal):
        print(f"{pad}Literal value={node.value!r} kind={node.kind!r}"
              f" line={node.line}")
    else:
        print(f"{pad}<unknown node {type(node).__name__}>")


# ---------------------------------------------------------------------------
# Public API + CLI
# ---------------------------------------------------------------------------

def parse(src: str) -> Program:
    return Parser(tokenize(src)).parse_program()


def main() -> None:
    ap = argparse.ArgumentParser(description="CircuitLang parser")
    ap.add_argument("source", help="Source file (.cl) to parse")
    ap.add_argument("--dump-ast", action="store_true",
                    help="Print the AST in indented form")
    args = ap.parse_args()

    with open(args.source) as f:
        src = f.read()

    try:
        program = parse(src)
    except ParseError as e:
        print(f"ParseError: {e}", file=sys.stderr)
        sys.exit(1)

    if args.dump_ast:
        dump_ast(program)
    else:
        print("Parse successful.")


if __name__ == "__main__":
    main()
