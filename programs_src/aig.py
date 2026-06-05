"""
Minimal AIG (And-Inverter Graph) builder that emits ASCII AIGER format (.aag).

Literals:  0 = constant FALSE,  1 = constant TRUE
           2*var = positive,  2*var+1 = negative (inverted)
"""

from __future__ import annotations


class AIGBuilder:
    def __init__(self) -> None:
        self._inputs: list[int] = []        # variable indices of inputs
        self._gates: list[tuple[int,int,int]] = []  # (lhs_lit, rhs0_lit, rhs1_lit)
        self._outputs: list[int] = []
        self._next_var: int = 1

    def _alloc(self) -> int:
        v = self._next_var
        self._next_var += 1
        return v

    # ── primary input ──────────────────────────────────────────────────────────

    def input(self) -> int:
        v = self._alloc()
        self._inputs.append(v)
        return v * 2

    # ── logic operations ───────────────────────────────────────────────────────

    @staticmethod
    def not_(a: int) -> int:
        return a ^ 1

    def and_(self, a: int, b: int) -> int:
        if a == 0 or b == 0:   return 0
        if a == 1:              return b
        if b == 1:              return a
        if a == b:              return a
        if a == (b ^ 1):        return 0
        v = self._alloc()
        lit = v * 2
        self._gates.append((lit, a, b))
        return lit

    def or_(self, a: int, b: int) -> int:
        return self.not_(self.and_(self.not_(a), self.not_(b)))

    def xor_(self, a: int, b: int) -> int:
        if a == 0:       return b
        if b == 0:       return a
        if a == 1:       return self.not_(b)
        if b == 1:       return self.not_(a)
        if a == b:       return 0
        if a == (b ^ 1): return 1
        return self.or_(self.and_(a, self.not_(b)),
                        self.and_(self.not_(a), b))

    # ── primary output ─────────────────────────────────────────────────────────

    def output(self, lit: int) -> None:
        self._outputs.append(lit)

    # ── serialisation ──────────────────────────────────────────────────────────

    def to_aag(self) -> str:
        M = self._next_var - 1
        I = len(self._inputs)
        O = len(self._outputs)
        A = len(self._gates)
        lines = [f"aag {M} {I} 0 {O} {A}"]
        for v in self._inputs:
            lines.append(str(v * 2))
        for lit in self._outputs:
            lines.append(str(lit))
        for lhs, r0, r1 in self._gates:
            lines.append(f"{lhs} {r0} {r1}")
        return "\n".join(lines) + "\n"


# ── combinational building blocks ──────────────────────────────────────────────

def half_adder(b: AIGBuilder, a: int, x: int) -> tuple[int, int]:
    """Returns (sum, cout)."""
    return b.xor_(a, x), b.and_(a, x)


def full_adder(b: AIGBuilder, a: int, x: int, c: int) -> tuple[int, int]:
    """Returns (sum, cout)."""
    xax = b.xor_(a, x)
    s   = b.xor_(xax, c)
    ax  = b.and_(a, x)
    xc  = b.and_(xax, c)
    return s, b.or_(ax, xc)
