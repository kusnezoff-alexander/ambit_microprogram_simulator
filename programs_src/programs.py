"""
AIG builders for each program in the catalog.
Each build_* function populates an AIGBuilder and returns it.

Port ordering matches catalog.py and the Sem7 utils.h implementations exactly,
so that the existing compiled programs/*.txt and programs_reram/*.json remain
bit-for-bit compatible with new compilations.
"""

from __future__ import annotations
from collections import deque

from .aig import AIGBuilder, half_adder, full_adder


# ── internal helpers ───────────────────────────────────────────────────────────

def _ripple_gt(b: AIGBuilder, a: list[int], x: list[int]) -> int:
    """Return literal for unsigned (a > x).  MSB-first scan, port of ripple_gt()."""
    n = len(a)
    gt = 0           # FALSE
    eq_so_far = 1    # TRUE  — constant-propagation handles first iteration cheaply
    for i in range(n - 1, -1, -1):
        not_xi          = b.not_(x[i])
        ai_and_not_xi   = b.and_(a[i], not_xi)
        gt              = b.or_(gt, b.and_(eq_so_far, ai_and_not_xi))
        eq_so_far       = b.and_(eq_so_far, b.not_(b.xor_(a[i], x[i])))
    return gt


def _twos_complement(b: AIGBuilder, a: list[int]) -> list[int]:
    """Return ~a + 1 as a list of n literals (same width, no overflow bit)."""
    n = len(a)
    neg = [0] * n
    # Bit 0: neg[0] = a[0], carry = ~a[0]
    neg[0] = a[0]
    carry = b.not_(a[0])
    for i in range(1, n):
        na_i   = b.not_(a[i])
        neg[i] = b.xor_(na_i, carry)
        carry  = b.and_(na_i, carry)
    return neg


# ── program builders ───────────────────────────────────────────────────────────

def build_fa() -> AIGBuilder:
    b = AIGBuilder()
    a, x, cin = b.input(), b.input(), b.input()
    s, cout = full_adder(b, a, x, cin)
    b.output(s)
    b.output(cout)
    return b


def build_add(n: int) -> AIGBuilder:
    """N-bit + N-bit → N+1-bit  (carry_ripple_adder_inplace with cin=0)."""
    b = AIGBuilder()
    a = [b.input() for _ in range(n)]
    x = [b.input() for _ in range(n)]
    carry = 0   # cin = FALSE; constant propagation turns bit-0 into a half-adder
    for i in range(n):
        s, carry = full_adder(b, a[i], x[i], carry)
        b.output(s)
    b.output(carry)
    return b


def build_sub(n: int) -> AIGBuilder:
    """N-bit a − b (wrapping two's complement).  Implemented as a + ~b + 1."""
    b = AIGBuilder()
    a = [b.input() for _ in range(n)]
    x = [b.input() for _ in range(n)]
    carry = 1   # cin = TRUE; constant propagation handles bit-0 correctly
    for i in range(n):
        s, carry = full_adder(b, a[i], b.not_(x[i]), carry)
        b.output(s)
    # carry_out discarded (wrapping)
    return b


def build_mul(n: int) -> AIGBuilder:
    """N×N → 2N-bit carry-ripple multiplier.  Direct port of mockturtle's
    carry_ripple_multiplier()."""
    builder = AIGBuilder()
    a = [builder.input() for _ in range(n)]
    bv = [builder.input() for _ in range(n)]

    res = [0] * (2 * n)   # constant FALSE initially
    tmp = [0] * (2 * n)

    for j in range(n):
        for i in range(n):
            pp = builder.and_(a[i], bv[j])
            s, c = full_adder(builder, pp, tmp[n + i], tmp[i])
            if i > 0:
                tmp[n + i - 1] = s
            else:
                res[j] = s
            tmp[i] = c

    carry = 0
    tmp[2 * n - 1] = 0

    for i in range(n):
        s, carry = full_adder(builder, tmp[i], tmp[n + i], carry)
        res[n + i] = s

    for lit in res:
        builder.output(lit)
    return builder


def build_abs(n: int) -> AIGBuilder:
    """N-bit absolute value of a two's-complement signed integer."""
    b = AIGBuilder()
    a = [b.input() for _ in range(n)]
    sign     = a[n - 1]
    not_sign = b.not_(sign)
    neg      = _twos_complement(b, a)
    for i in range(n):
        t = b.and_(sign,     neg[i])
        f = b.and_(not_sign, a[i])
        b.output(b.or_(t, f))
    return b


def build_bitcount(n: int) -> AIGBuilder:
    """Population count.  Direct port of mockturtle's sideways_sum_adder()."""
    b = AIGBuilder()
    a = [b.input() for _ in range(n)]

    out_n, tmp = 1, n
    while tmp >> 1:
        out_n += 1
        tmp >>= 1

    res        = [0] * out_n
    output_idx = 0
    first      = deque(a)
    second: deque[int] = deque()

    while True:
        while first:
            if len(first) == 1:
                res[output_idx] = first.popleft()
                output_idx += 1
            elif len(first) == 2:
                p, q = first.popleft(), first.popleft()
                s, c = half_adder(b, p, q)
                first.append(s)
                second.append(c)
            else:
                p, q, r = first.popleft(), first.popleft(), first.popleft()
                s, c = full_adder(b, p, q, r)
                first.append(s)
                second.append(c)
        if not second:
            break
        first, second = second, first

    for lit in res:
        b.output(lit)
    return b


def build_eq(n: int) -> AIGBuilder:
    """N-bit equality: 1 iff a == b."""
    b = AIGBuilder()
    a = [b.input() for _ in range(n)]
    x = [b.input() for _ in range(n)]
    neq = b.xor_(a[0], x[0])
    for i in range(1, n):
        neq = b.or_(neq, b.xor_(a[i], x[i]))
    b.output(b.not_(neq))
    return b


def build_ge(n: int) -> AIGBuilder:
    """N-bit unsigned ≥."""
    b = AIGBuilder()
    a = [b.input() for _ in range(n)]
    x = [b.input() for _ in range(n)]
    gt  = _ripple_gt(b, a, x)
    neq = b.xor_(a[0], x[0])
    for i in range(1, n):
        neq = b.or_(neq, b.xor_(a[i], x[i]))
    b.output(b.or_(gt, b.not_(neq)))
    return b


def build_gt(n: int) -> AIGBuilder:
    """N-bit unsigned >."""
    b = AIGBuilder()
    a = [b.input() for _ in range(n)]
    x = [b.input() for _ in range(n)]
    b.output(_ripple_gt(b, a, x))
    return b


def build_min(n: int) -> AIGBuilder:
    """N-bit unsigned minimum."""
    b = AIGBuilder()
    a = [b.input() for _ in range(n)]
    x = [b.input() for _ in range(n)]
    gt     = _ripple_gt(b, a, x)
    not_gt = b.not_(gt)
    for i in range(n):
        b.output(b.or_(b.and_(gt, x[i]), b.and_(not_gt, a[i])))
    return b


def build_max(n: int) -> AIGBuilder:
    """N-bit unsigned maximum."""
    b = AIGBuilder()
    a = [b.input() for _ in range(n)]
    x = [b.input() for _ in range(n)]
    gt     = _ripple_gt(b, a, x)
    not_gt = b.not_(gt)
    for i in range(n):
        b.output(b.or_(b.and_(gt, a[i]), b.and_(not_gt, x[i])))
    return b


def build_ifelse(n: int) -> AIGBuilder:
    """N-bit per-bit MUX: result[i] = mask[i] ? src1[i] : src2[i]."""
    b = AIGBuilder()
    mask = [b.input() for _ in range(n)]
    src1 = [b.input() for _ in range(n)]
    src2 = [b.input() for _ in range(n)]
    for i in range(n):
        nm = b.not_(mask[i])
        b.output(b.or_(b.and_(mask[i], src1[i]), b.and_(nm, src2[i])))
    return b


# ── dispatch ───────────────────────────────────────────────────────────────────

def build(name: str) -> AIGBuilder:
    """Build and return the AIGBuilder for the named program."""
    if name == "fa":
        return build_fa()
    for prefix, fn in [
        ("add",      build_add),
        ("sub",      build_sub),
        ("mul",      build_mul),
        ("abs",      build_abs),
        ("bitcount", build_bitcount),
        ("eq",       build_eq),
        ("ge",       build_ge),
        ("gt",       build_gt),
        ("min",      build_min),
        ("max",      build_max),
        ("ifelse",   build_ifelse),
    ]:
        if name.startswith(prefix):
            try:
                n = int(name[len(prefix):])
            except ValueError:
                break
            return fn(n)
    raise ValueError(f"unknown program: {name!r}")
