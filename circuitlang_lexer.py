"""
CircuitLang Lexer  (v3 — EBNF-aligned)
---------------------------------------
Token seti doğrudan EBNF kurallarından türetilmiştir.

EBNF kaynaklı değişiklikler (v2 → v3):
  + propagate, until, stable  → KEYWORD olarak geri eklendi  (<propagate_loop>)
  + true, false               → BOOL_LIT token'ı eklendi      (<bool_literal>)
  + bus                       → KEYWORD'den TYPE'a taşındı    (<type> kuralı)
  + %                         → OP'e eklendi                  (<multiplicative_op>)
  - gate                      → kaldırıldı (yeni syntax yok)
"""

import re


# ---------------------------------------------------------------------------
# Exception
# ---------------------------------------------------------------------------

class LexError(Exception):
    def __init__(self, char: str, line: int):
        super().__init__(f"Unrecognized character {char!r} at line {line}")
        self.char = char
        self.line = line


# ---------------------------------------------------------------------------
# Token kategorileri  (EBNF'den türetildi)
# ---------------------------------------------------------------------------

# <statement> / <circuit_decl> / <simulation_block> / <if_statement> /
# <propagate_loop> / <instance_stmt> / <print_stmt> içinde geçen anahtar kelimeler
KEYWORDS = frozenset({
    "circuit",    # <circuit_decl>
    "input",      # <port_direction>
    "output",     # <port_direction>
    "wire",       # <wire_decl>
    "if",         # <if_statement>
    "else",       # <if_statement>
    "simulate",   # <simulation_block>
    "propagate",  # <propagate_loop>
    "until",      # <propagate_loop>
    "stable",     # <propagate_loop>
    "instance",   # <instance_stmt>
    "print",      # <print_stmt>
})

# <type> ::= "bit" | "int" | "bool" | "bus" "[" <int_literal> "]"
PRIMITIVE_TYPES = frozenset({"bit", "int", "bool", "bus"})

# <gate_name> ::= "AND" | "OR" | "NOT" | "XOR" | "NAND" | "NOR"
GATE_TYPES = frozenset({"AND", "OR", "NOT", "XOR", "NAND", "NOR"})

# <bool_literal> ::= "true" | "false"
BOOL_LITERALS = frozenset({"true", "false"})

ALL_RESERVED = KEYWORDS | PRIMITIVE_TYPES | GATE_TYPES | BOOL_LITERALS


# ---------------------------------------------------------------------------
# Pattern listesi  — sıralama önceliği belirler
# ---------------------------------------------------------------------------

TOKEN_SPEC = [
    # Boşluk ve yorum — atlanır
    ("WHITESPACE",  r"[ \t\r\n]+"),
    ("COMMENT",     r"//[^\n]*"),

    # Sayısal literaller
    # BIT_LIT: yalnız 0 ya da 1, ardından rakam gelmiyor
    # INT_LIT: bir veya daha fazla rakam
    # Sıralama önemli: BIT_LIT önce denenir
    ("BIT_LIT",     r"[01](?![0-9])"),
    ("INT_LIT",     r"[0-9]+"),

    # Tanımlayıcılar — post-match aşamasında alt türlere ayrılır:
    # KEYWORD / TYPE / GATE_TYPE / BOOL_LIT / IDENT
    ("IDENT",       r"[a-zA-Z_][a-zA-Z0-9_]*"),

    # Operatörler: önce iki karakterli, sonra tek karakterli
    # % eklendi: <multiplicative_op> ::= "*" | "/" | "%"
    ("OP",          r"==|!=|<=|>="),
    ("OP",          r"[=<>&|^~+\-*/%]"),

    # Ayraçlar
    ("SEP",         r"[(){}\[\],:;]"),
]

# Master regex: her pattern'e benzersiz grup adı ver, hepsini | ile birleştir
_PARTS: list[str] = []
_INDEX: list[str] = []

for _type, _pat in TOKEN_SPEC:
    _gname = f"G{len(_PARTS)}"
    _PARTS.append(f"(?P<{_gname}>{_pat})")
    _INDEX.append(_type)

MASTER_RE = re.compile("|".join(_PARTS))


# ---------------------------------------------------------------------------
# Lexer
# ---------------------------------------------------------------------------

def lex(source: str) -> list[tuple[str, str, int]]:
    """
    Kaynak kodu tokenize eder.

    Döndürür
    --------
    list[tuple[token_type, value, line_number]]

    Hata
    ----
    LexError — tanınmayan karakter ile karşılaşılırsa.
    """
    tokens: list[tuple[str, str, int]] = []
    line = 1
    pos = 0
    length = len(source)

    while pos < length:
        m = MASTER_RE.match(source, pos)

        if m is None:
            raise LexError(source[pos], line)

        # Hangi grubun eşleştiğini bul
        value = token_type = None
        for i in range(len(_INDEX)):
            v = m.group(f"G{i}")
            if v is not None:
                value = v
                token_type = _INDEX[i]
                break

        pos = m.end()
        newlines = value.count("\n")

        # Boşluk ve yorumları atla (satır sayacını güncelle)
        if token_type in ("WHITESPACE", "COMMENT"):
            line += newlines
            continue

        # IDENT'i EBNF kategorilerine göre ayır
        if token_type == "IDENT":
            if value in BOOL_LITERALS:
                token_type = "BOOL_LIT"
            elif value in GATE_TYPES:
                token_type = "GATE_TYPE"
            elif value in PRIMITIVE_TYPES:
                token_type = "TYPE"
            elif value in KEYWORDS:
                token_type = "KEYWORD"
            # else: kullanıcı tanımlı IDENT olarak kalır

        tokens.append((token_type, value, line))
        line += newlines

    return tokens


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    SAMPLE_1 = """\
circuit HalfAdder(input bit a, input bit b, output bit sum, output bit carry) {
    wire s : bit = XOR(a, b);
    wire c : bit = AND(a, b);
    sum = s;
    carry = c;
}

simulate {
    wire a     : bit = 1;
    wire b     : bit = 0;
    wire sum   : bit = 0;
    wire carry : bit = 0;

    instance HalfAdder h1(a, b, sum, carry);

    propagate until stable {
        print(sum);
    }
}
"""

    SAMPLE_2 = """\
circuit BusExample(input bus[4] data, output bit low) {
    wire i        : int = 2 + 3 * 4;
    wire selected : bit = data[0] & data[1] | data[2] ^ data[3];
    low = selected;
}

simulate {
    wire data : bus[4] = 0;
    wire out  : bit   = false;

    instance BusExample bx(data, out);

    if (out == true) {
        print(out);
    } else {
        print(data[0]);
    }
}
"""

    for label, src in [("HalfAdder", SAMPLE_1), ("BusExample", SAMPLE_2)]:
        print(f"\n{'='*52}")
        print(f"  {label}")
        print(f"{'='*52}")
        print(f"{'TOKEN_TYPE':<12} {'VALUE':<22} {'LINE'}")
        print("-" * 48)
        for ttype, val, ln in lex(src):
            print(f"{ttype:<12} {val!r:<22} {ln}")
