"""
Program catalog: all supported combinational programs and their port signatures.
"""

from __future__ import annotations
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Port:
    name: str
    bits: int   # 1 for scalar


@dataclass(frozen=True)
class ProgramSpec:
    name: str
    description: str
    input_ports: tuple[Port, ...]
    output_ports: tuple[Port, ...]


def _spec(name, desc, inp, out):
    return ProgramSpec(name, desc, tuple(inp), tuple(out))


PROGRAMS: dict[str, ProgramSpec] = {}

# ── full adder ─────────────────────────────────────────────────────────────────
PROGRAMS["fa"] = _spec(
    "fa", "1-bit full adder",
    [Port("a", 1), Port("b", 1), Port("cin", 1)],
    [Port("sum", 1), Port("cout", 1)],
)

# ── N-bit operations ───────────────────────────────────────────────────────────
for _n in [4, 8, 16, 32]:
    PROGRAMS[f"add{_n}"] = _spec(
        f"add{_n}", f"{_n}-bit ripple-carry adder",
        [Port("a", _n), Port("b", _n)],
        [Port("result", _n + 1)],
    )
    PROGRAMS[f"sub{_n}"] = _spec(
        f"sub{_n}", f"{_n}-bit subtractor (a − b, wrapping)",
        [Port("a", _n), Port("b", _n)],
        [Port("result", _n)],
    )
    PROGRAMS[f"mul{_n}"] = _spec(
        f"mul{_n}", f"{_n}×{_n}-bit carry-ripple multiplier",
        [Port("a", _n), Port("b", _n)],
        [Port("result", 2 * _n)],
    )
    PROGRAMS[f"abs{_n}"] = _spec(
        f"abs{_n}", f"{_n}-bit absolute value (two's-complement input)",
        [Port("a", _n)],
        [Port("result", _n)],
    )
    _bc_out = math.floor(math.log2(_n)) + 1
    PROGRAMS[f"bitcount{_n}"] = _spec(
        f"bitcount{_n}", f"{_n}-bit population count",
        [Port("a", _n)],
        [Port("result", _bc_out)],
    )
    for _op, _desc in [("eq", "equality"), ("ge", "≥"), ("gt", ">")]:
        PROGRAMS[f"{_op}{_n}"] = _spec(
            f"{_op}{_n}", f"{_n}-bit unsigned {_desc} comparison",
            [Port("a", _n), Port("b", _n)],
            [Port("result", 1)],
        )
    for _op, _desc in [("min", "minimum"), ("max", "maximum")]:
        PROGRAMS[f"{_op}{_n}"] = _spec(
            f"{_op}{_n}", f"{_n}-bit unsigned {_desc}",
            [Port("a", _n), Port("b", _n)],
            [Port("result", _n)],
        )
    PROGRAMS[f"ifelse{_n}"] = _spec(
        f"ifelse{_n}", f"{_n}-bit per-bit MUX (mask ? src1 : src2)",
        [Port("mask", _n), Port("src1", _n), Port("src2", _n)],
        [Port("result", _n)],
    )

PROGRAMS["ifelse64"] = _spec(
    "ifelse64", "64-bit per-bit MUX (mask ? src1 : src2)",
    [Port("mask", 64), Port("src1", 64), Port("src2", 64)],
    [Port("result", 64)],
)
