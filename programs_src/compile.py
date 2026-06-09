#!/usr/bin/env python3
"""
Compile a named program to one or more backend microprogram formats.

Usage:
  python -m programs_src.compile add8 --backend ambit
  python -m programs_src.compile add8 --backend reram --row-size 32 64 128
  python -m programs_src.compile all  --backend ambit
  python -m programs_src.compile add8 --backend prada   # any registered backend

Backend requirements:
  ambit  : lime must be built  (lime/build/lime_ambit_benchmark)
  reram  : ABC binary + simpler_magic submodule present
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from programs_src.catalog import PROGRAMS
from backends import get_backend, list_backends


def main() -> None:
    parser = argparse.ArgumentParser(description="Compile programs to CIM microprograms")
    parser.add_argument("program", help='Program name or "all"')
    parser.add_argument("--backend", required=True,
                        help=f"Backend name. Available: {', '.join(list_backends()) or '(none found)'}")
    # ambit-specific
    parser.add_argument("--lime-bin",    default=str(ROOT / "lime/build/lime_ambit_benchmark"))
    parser.add_argument("--timeout",     type=int, default=120,
                        metavar="SEC",   help="Per-program timeout in seconds (ambit only)")
    # reram-specific
    parser.add_argument("--row-size",    type=int, nargs="+", default=[32, 64, 128, 256],
                        metavar="N",     help="ReRAM row sizes (reram only)")
    parser.add_argument("--abc-bin",     default="abc")
    parser.add_argument("--simpler-dir", default=str(ROOT / "simpler_magic"))
    # output directories (kept for backwards compatibility)
    parser.add_argument("--ambit-out",   default=str(ROOT / "programs"))
    parser.add_argument("--reram-out",   default=str(ROOT / "programs_reram"))
    parser.add_argument("--out-dir",     default=None,
                        help="Output directory (overrides --ambit-out / --reram-out)")
    args = parser.parse_args()

    try:
        backend = get_backend(args.backend)
    except KeyError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)

    # Build backend-specific cfg from CLI flags
    if args.backend == "ambit":
        cfg = {"lime_bin": args.lime_bin, "timeout": args.timeout}
        out_dir = Path(args.out_dir or args.ambit_out)
    elif args.backend == "reram":
        cfg = {
            "abc_bin": args.abc_bin,
            "simpler_dir": args.simpler_dir,
            "row_sizes": args.row_size,
        }
        out_dir = Path(args.out_dir or args.reram_out)
    else:
        cfg = {}
        out_dir = Path(args.out_dir or ROOT / f"programs_{args.backend}")

    names = list(PROGRAMS) if args.program == "all" else [args.program]

    for name in names:
        if name not in PROGRAMS:
            print(f"Unknown program: {name!r}. Available: {', '.join(PROGRAMS)}", file=sys.stderr)
            sys.exit(1)

        spec = PROGRAMS[name]
        try:
            result = backend.compile(spec, out_dir, cfg)
            for key, path in result.output_files.items():
                if key != "program" or len(result.output_files) == 1:
                    print(f"[{args.backend}] {name} → {path}")
        except RuntimeError as e:
            msg = str(e).split("\n")[0]
            if "timed out" in msg.lower():
                print(f"[{args.backend}] {name}: {msg} — skipping", file=sys.stderr)
            else:
                print(f"[{args.backend}] {name}: {msg}", file=sys.stderr)


if __name__ == "__main__":
    main()
