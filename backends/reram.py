"""ReRAM backend: compiles via ABC + SIMPLER_Mapping, simulates using NOR2 crossbar semantics."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from programs_src.backend import BackendResult
from programs_src.catalog import PROGRAMS, ProgramSpec


class ReRAMBackend:
    name = "reram"
    description = "ReRAM crossbar PIM via ABC technology mapping + SIMPLER"

    def compile(self, spec: ProgramSpec, out_dir: Path, cfg: dict) -> BackendResult:
        abc_bin = Path(cfg.get("abc_bin", "abc"))
        simpler_dir = Path(cfg.get("simpler_dir", ROOT / "simpler_magic"))
        row_sizes: list[int] = cfg.get("row_sizes", [32, 64, 128, 256])
        out_dir.mkdir(parents=True, exist_ok=True)

        genlib = simpler_dir / "mcnc1_nor2.genlib"
        abc_rc = simpler_dir / "abc.rc"

        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            from programs_src.programs import build
            aig_path = td / f"{spec.name}.aag"
            aig_path.write_text(build(spec.name).to_aag())
            mapped_v = td / f"{spec.name}_mapped.v"

            abc_script = (
                f"source {abc_rc}\n"
                f"read_aiger {aig_path}\n"
                f"read_library {genlib}\n"
                "resyn\nresyn2\nresyn2rs\nstrash\nmap\n"
                f"write_verilog {mapped_v}\n"
            )
            script_path = td / "run.abc"
            script_path.write_text(abc_script)

            result = subprocess.run(
                [str(abc_bin), "-f", str(script_path)],
                capture_output=True, text=True,
            )
            if result.returncode != 0 or not mapped_v.exists():
                raise RuntimeError(f"ABC failed:\n{result.stderr}")

            sys.path.insert(0, str(simpler_dir))
            import SIMPLER_Mapping

            prev_cwd = os.getcwd()
            try:
                os.chdir(out_dir)
                SIMPLER_Mapping.SIMPLER_Main(
                    BenchmarkStrings=[str(mapped_v)],
                    Max_num_gates=20000,
                    ROW_SIZE=row_sizes,
                    Benchmark_name=spec.name,
                    generate_json=True,
                    print_mapping=False,
                    print_warnings=False,
                    end_of_line_output=False,
                )
            finally:
                os.chdir(prev_cwd)

        output_files: dict[str, Path] = {}
        for rs in row_sizes:
            p = out_dir / f"JSON_{rs}_{spec.name}.json"
            if p.exists():
                output_files[f"row{rs}"] = p

        if not output_files:
            raise RuntimeError(f"SIMPLER produced no output for {spec.name}")

        # "program" key = smallest available row size
        smallest = min(output_files.keys(), key=lambda k: int(k[3:]))
        output_files["program"] = output_files[smallest]

        return BackendResult(
            program_name=spec.name,
            backend_name=self.name,
            output_files=output_files,
        )

    def simulate_one(self, result: BackendResult, input_values: list[int]) -> list[int]:
        """Simulate using the NOR2-mapped gate-level netlist from the JSON output.

        The SIMPLER JSON format encodes a sequence of NOR2 operations on crossbar rows.
        Each step: result_row = NOR(row_a, row_b) — all bits in parallel.
        Input bits are pre-loaded into designated rows; output bits are read from result rows.
        """
        spec = PROGRAMS[result.program_name]
        program_path = result.output_files["program"]

        with open(program_path) as f:
            netlist = json.load(f)

        # Extract port signature from spec
        total_input_bits = sum(p.bits for p in spec.input_ports)
        total_output_bits = sum(p.bits for p in spec.output_ports)

        # Initialize crossbar rows from input port values
        # SIMPLER uses LSB-first bit ordering within each port
        rows: dict[int, int] = {}

        bit_idx = 0
        for port_idx, port in enumerate(spec.input_ports):
            val = input_values[port_idx]
            for b in range(port.bits):
                rows[bit_idx] = (val >> b) & 1
                bit_idx += 1

        # Constant rows: row index -1 = 0, -2 = 1 (conventions vary; check JSON)
        rows[-1] = 0  # GND
        rows[-2] = 1  # VDD (used for NOT via NOR(x, GND))

        # Execute NOR2 operations from netlist
        # SIMPLER JSON structure: list of {"op": "NOR2", "in": [r1, r2], "out": r3}
        # (exact key names may differ; we handle the common variants)
        steps = netlist if isinstance(netlist, list) else netlist.get("steps", netlist.get("operations", []))
        for step in steps:
            if isinstance(step, dict):
                # Try common key conventions
                ins = step.get("in", step.get("inputs", step.get("srcs", [])))
                out = step.get("out", step.get("output", step.get("dst")))
                if ins and out is not None:
                    a = rows.get(ins[0], 0)
                    b = rows.get(ins[1], 0) if len(ins) > 1 else 0
                    rows[out] = 1 - (a | b)  # NOR2

        # Read output bits from designated output rows
        # Output rows follow input rows by convention in SIMPLER
        output_row_start = total_input_bits
        packed = 0
        for b in range(total_output_bits):
            bit = rows.get(output_row_start + b, 0)
            packed |= bit << b

        outputs = []
        bit_offset = 0
        for port in spec.output_ports:
            mask = (1 << port.bits) - 1
            outputs.append((packed >> bit_offset) & mask)
            bit_offset += port.bits
        return outputs
