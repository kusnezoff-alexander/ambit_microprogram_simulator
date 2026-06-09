"""Generic backend verification harness.

Usage:
    python3 -m programs_src.verify add4   --backend ambit
    python3 -m programs_src.verify all    --backend ambit
    python3 -m programs_src.verify add4   --backend prada --programs-dir /tmp/prada_out

Structured output (one line per program):
    PASS <program> <n>/<total>
    FAIL <program> input=<hex>,... expected=<hex>,... got=<hex>,...
    ERROR <program> compile_failed: <message>
    ERROR <program> simulate_error: <message>

Each line type maps to exactly one root cause for Agent 3 to investigate:
    FAIL           → bug in simulate_one() / stepInstruction / reconstructOutput
    compile_failed → bug in compile() / tool invocation
    simulate_error → exception in simulate_one() (likely assertion or parse error)
"""

from __future__ import annotations

import argparse
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from programs_src.catalog import PROGRAMS, ProgramSpec


# ── Reference implementations ────────────────────────────────────────────────

def _reference(spec: ProgramSpec, input_values: list[int]) -> list[int]:
    """Compute reference output for a program from input port values."""
    name = spec.name
    n = spec.input_ports[0].bits
    mask = (1 << n) - 1

    if name == "fa":
        a, b, cin = input_values
        s = a ^ b ^ cin
        cout = (a & b) | (a & cin) | (b & cin)
        return [s, cout]

    elif name.startswith("add"):
        a, b = input_values
        out_mask = (1 << spec.output_ports[0].bits) - 1
        return [(a + b) & out_mask]

    elif name.startswith("sub"):
        a, b = input_values
        return [(a - b) & mask]

    elif name.startswith("mul"):
        a, b = input_values
        out_mask = (1 << spec.output_ports[0].bits) - 1
        return [(a * b) & out_mask]

    elif name.startswith("abs"):
        (a,) = input_values
        signed = a - (1 << n) if a >= (1 << (n - 1)) else a
        return [abs(signed) & mask]

    elif name.startswith("bitcount"):
        (a,) = input_values
        return [bin(a).count("1")]

    elif name.startswith("eq"):
        a, b = input_values
        return [1 if a == b else 0]

    elif name.startswith("ge"):
        a, b = input_values
        return [1 if a >= b else 0]

    elif name.startswith("gt"):
        a, b = input_values
        return [1 if a > b else 0]

    elif name.startswith("min"):
        a, b = input_values
        return [min(a, b)]

    elif name.startswith("max"):
        a, b = input_values
        return [max(a, b)]

    elif name.startswith("ifelse"):
        mask_val, src1, src2 = input_values
        # Per-bit MUX: for each bit position, select src1 if mask bit = 1, else src2
        result = 0
        for bit in range(n):
            if (mask_val >> bit) & 1:
                result |= ((src1 >> bit) & 1) << bit
            else:
                result |= ((src2 >> bit) & 1) << bit
        return [result]

    raise ValueError(f"No reference function for {name!r}")


# ── Corner case / random input generation ─────────────────────────────────────

def _corner_inputs(spec: ProgramSpec) -> list[list[int]]:
    """Return 8 representative input combinations."""
    port_bits = [p.bits for p in spec.input_ports]
    maxv = [(1 << b) - 1 for b in port_bits]
    half = [m // 2 for m in maxv]
    alt0 = [0x55555555 & m for m in maxv]
    alt1 = [0xAAAAAAAA & m for m in maxv]

    cases = [
        [0] * len(port_bits),                       # all zeros
        list(maxv),                                  # all max
        [1] * len(port_bits),                        # all ones
        [m - 1 if m > 0 else 0 for m in maxv],      # all max-1
        list(alt0),                                  # alternating 0101
        list(alt1),                                  # alternating 1010
        list(half),                                  # half-max
        [maxv[i] if i == 0 else 0 for i in range(len(port_bits))],  # only first port nonzero
    ]
    return cases


def _random_inputs(spec: ProgramSpec, count: int, rng: random.Random) -> list[list[int]]:
    port_bits = [p.bits for p in spec.input_ports]
    return [
        [rng.randint(0, (1 << b) - 1) for b in port_bits]
        for _ in range(count)
    ]


# ── Per-program test runner ───────────────────────────────────────────────────

def _run_one(program_name: str, backend_name: str, out_dir: Path) -> None:
    """Compile + test one program; print structured output lines."""
    from backends import get_backend

    if program_name not in PROGRAMS:
        print(f"ERROR {program_name} compile_failed: unknown program name")
        return

    spec = PROGRAMS[program_name]
    backend = get_backend(backend_name)

    # ── compile ───────────────────────────────────────────────────────────────
    try:
        result = backend.compile(spec, out_dir, cfg={})
    except Exception as exc:
        msg = str(exc).replace("\n", " ")
        print(f"ERROR {program_name} compile_failed: {msg}")
        return

    # ── build test vectors ────────────────────────────────────────────────────
    rng = random.Random(42)
    corner = _corner_inputs(spec)
    random_tests = _random_inputs(spec, 64, rng)
    all_tests = corner + random_tests

    passed = 0
    failed = 0

    for inputs in all_tests:
        expected = _reference(spec, inputs)

        try:
            got = backend.simulate_one(result, inputs)
        except Exception as exc:
            msg = str(exc).replace("\n", " ")
            print(f"ERROR {program_name} simulate_error: inputs={_fmt(inputs)} {msg}")
            return

        if got == expected:
            passed += 1
        else:
            failed += 1
            inp_s = _fmt(inputs)
            exp_s = _fmt(expected)
            got_s = _fmt(got)
            print(f"FAIL {program_name} input={inp_s} expected={exp_s} got={got_s}")
            if failed >= 5:
                break

    if failed == 0:
        print(f"PASS {program_name} {passed}/{len(all_tests)}")


def _fmt(values: list[int]) -> str:
    return ",".join(hex(v) for v in values)


# ── CLI ────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Verify PIM backend correctness")
    parser.add_argument("program", help='Program name or "all"')
    parser.add_argument("--backend", required=True, help="Backend name (e.g. ambit, reram, prada)")
    parser.add_argument("--programs-dir", default=None,
                        help="Directory for compiled outputs (default: programs_<backend>/)")
    args = parser.parse_args()

    out_dir = Path(args.programs_dir) if args.programs_dir else ROOT / f"programs_{args.backend}"

    names = list(PROGRAMS) if args.program == "all" else [args.program]
    for name in names:
        with tempfile.TemporaryDirectory() as td:
            _run_one(name, args.backend, Path(td))


if __name__ == "__main__":
    main()
