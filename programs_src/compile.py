#!/usr/bin/env python3
"""
Compile a named program to one or more backend microprogram formats.

Usage:
  python -m programs_src.compile add8 --backend ambit
  python -m programs_src.compile add8 --backend reram --row-size 32 64 128
  python -m programs_src.compile all  --backend ambit

Backend requirements
  ambit  : lime must be built  (lime/build/lime_ambit_benchmark)
  reram  : ABC binary + simpler_magic submodule present
"""

from __future__ import annotations

import argparse
import contextlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

# ── locate repo root (parent of this file's directory) ────────────────────────
ROOT = Path(__file__).resolve().parent.parent

# ── import siblings ───────────────────────────────────────────────────────────
sys.path.insert(0, str(ROOT))
from programs_src.catalog import PROGRAMS
from programs_src.programs import build


# ── helpers ───────────────────────────────────────────────────────────────────

def _write_aig(name: str, tmp_dir: Path) -> Path:
    aig_path = tmp_dir / f"{name}.aag"
    aig_path.write_text(build(name).to_aag())
    return aig_path


def compile_ambit(name: str, lime_bin: Path, out_dir: Path, timeout: int = 120) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    spec = PROGRAMS[name]

    # Prefer lime's native named key — avoids AIG → MIG conversion overhead
    if spec.lime_key is not None:
        arg: str | Path = spec.lime_key
        ctx = contextlib.nullcontext()
    else:
        _td = tempfile.TemporaryDirectory()
        aig = _write_aig(name, Path(_td.name))
        arg = aig
        ctx = _td

    with ctx:
        try:
            result = subprocess.run(
                [str(lime_bin), str(arg)],
                capture_output=True, text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            print(f"[ambit] {name}: timed out after {timeout}s — skipping", file=sys.stderr)
            return

    if result.returncode != 0:
        print(f"[ambit] {name}: lime failed\n{result.stderr}", file=sys.stderr)
        return
    (out_dir / f"{name}.txt").write_text(result.stdout)
    print(f"[ambit] {name} → {out_dir / (name + '.txt')}")


def compile_reram(
    name: str,
    abc_bin: Path,
    simpler_dir: Path,
    row_sizes: list[int],
    out_dir: Path,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    genlib  = simpler_dir / "mcnc1_nor2.genlib"
    abc_rc  = simpler_dir / "abc.rc"

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        aig_path   = _write_aig(name, td)
        mapped_v   = td / f"{name}_mapped.v"

        abc_script = (
            f'source {abc_rc}\n'
            f'read_aiger {aig_path}\n'
            f'read_library {genlib}\n'
            'resyn\nresyn2\nresyn2rs\nstrash\nmap\n'
            f'write_verilog {mapped_v}\n'
        )
        script_path = td / "run.abc"
        script_path.write_text(abc_script)

        result = subprocess.run(
            [str(abc_bin), "-f", str(script_path)],
            capture_output=True, text=True,
        )
        if result.returncode != 0 or not mapped_v.exists():
            print(f"[reram] {name}: ABC failed\n{result.stderr}", file=sys.stderr)
            return

        sys.path.insert(0, str(simpler_dir))
        import SIMPLER_Mapping

        prev_cwd = os.getcwd()
        try:
            os.chdir(out_dir)
            SIMPLER_Mapping.SIMPLER_Main(
                BenchmarkStrings=[str(mapped_v)],
                Max_num_gates=20000,
                ROW_SIZE=row_sizes,
                Benchmark_name=name,
                generate_json=True,
                print_mapping=False,
                print_warnings=False,
                end_of_line_output=False,
            )
        finally:
            os.chdir(prev_cwd)

    for rs in row_sizes:
        p = out_dir / f"JSON_{rs}_{name}.json"
        if p.exists():
            print(f"[reram] {name} row={rs} → {p}")
        else:
            print(f"[reram] {name} row={rs}: no output (program may be too large)", file=sys.stderr)


# ── CLI ────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Compile programs to CIM microprograms")
    parser.add_argument("program", help='Program name or "all"')
    parser.add_argument("--backend", choices=["ambit", "reram"], required=True)
    parser.add_argument("--row-size", type=int, nargs="+", default=[32, 64, 128, 256],
                        metavar="N", help="ReRAM row sizes (reram only)")
    parser.add_argument("--lime-bin",    default=str(ROOT / "lime/build/lime_ambit_benchmark"))
    parser.add_argument("--abc-bin",     default="abc")
    parser.add_argument("--simpler-dir", default=str(ROOT / "simpler_magic"))
    parser.add_argument("--ambit-out",   default=str(ROOT / "programs"))
    parser.add_argument("--reram-out",   default=str(ROOT / "programs_reram"))
    parser.add_argument("--timeout", type=int, default=120,
                        metavar="SEC", help="Per-program timeout in seconds (ambit only, default 120)")
    args = parser.parse_args()

    names = list(PROGRAMS) if args.program == "all" else [args.program]

    for name in names:
        if name not in PROGRAMS:
            print(f"Unknown program: {name!r}. Available: {', '.join(PROGRAMS)}", file=sys.stderr)
            sys.exit(1)

        if args.backend == "ambit":
            compile_ambit(name, Path(args.lime_bin), Path(args.ambit_out), timeout=args.timeout)
        else:
            compile_reram(
                name,
                Path(args.abc_bin),
                Path(args.simpler_dir),
                args.row_size,
                Path(args.reram_out),
            )


if __name__ == "__main__":
    main()
