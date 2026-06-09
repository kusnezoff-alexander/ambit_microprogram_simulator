"""Ambit backend: compiles programs using the lime e-graph optimizer, simulates using AAP/AP semantics."""

from __future__ import annotations

import contextlib
import subprocess
import sys
import tempfile
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from programs_src.backend import BackendResult
from programs_src.catalog import PROGRAMS, ProgramSpec


# ── Ambit emulator ────────────────────────────────────────────────────────────

@dataclass
class AAPInstruction:
    args: List[str]

    def __str__(self):
        return f"AAP {' '.join(self.args)}"


@dataclass
class APInstruction:
    args: List[str]

    def __str__(self):
        return f"AP {' '.join(self.args)}"


class Program:
    def __init__(self, instructions, num_inputs: int, num_outputs: int, bitwidth: int):
        self.instructions = instructions
        self.num_inputs = num_inputs
        self.num_outputs = num_outputs
        self.bitwidth = bitwidth

    @classmethod
    def parse_file(cls, filepath: str) -> "Program":
        instructions = []
        num_inputs = 0
        num_outputs = 0
        bitwidth = 0

        with open(filepath) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue

                if line.startswith("AAP "):
                    args = _parse_args(line[4:])
                    instructions.append(AAPInstruction(args))
                    for arg in args:
                        if arg.startswith("I"):
                            try:
                                num_inputs = max(num_inputs, int(arg[1:]) + 1)
                            except ValueError:
                                pass
                        if arg.startswith("O"):
                            try:
                                num_outputs = max(num_outputs, int(arg[1:]) + 1)
                            except ValueError:
                                pass

                elif line.startswith("AP "):
                    args = _parse_args(line[3:])
                    instructions.append(APInstruction(args))
                    for arg in args:
                        if arg.startswith("O"):
                            try:
                                num_outputs = max(num_outputs, int(arg[1:]) + 1)
                            except ValueError:
                                pass

        import re
        m = re.search(r"(\d+)\.txt$", filepath)
        if m:
            bitwidth = int(m.group(1))

        return cls(instructions, num_inputs, num_outputs, bitwidth)

    @classmethod
    def parse_text(cls, text: str, bitwidth: int) -> "Program":
        import tempfile, os
        with tempfile.NamedTemporaryFile(mode="w", suffix=f"{bitwidth}.txt", delete=False) as f:
            f.write(text)
            fname = f.name
        try:
            return cls.parse_file(fname)
        finally:
            os.unlink(fname)


def _parse_args(rest: str) -> List[str]:
    """Split an AAP/AP argument string, respecting [...] bracket groups."""
    args = []
    current = ""
    in_bracket = False
    for ch in rest:
        if ch == "[":
            in_bracket = True
            current += ch
        elif ch == "]":
            in_bracket = False
            current += ch
        elif ch == " " and not in_bracket:
            if current:
                args.append(current)
                current = ""
        else:
            current += ch
    if current:
        args.append(current)
    return args


class Emulator:
    def __init__(self, bitwidth: int = 8):
        self.registers: Dict[str, Optional[int]] = defaultdict(lambda: None)
        self.bitwidth = bitwidth

    def _get_register_value(self, reg: str, col: int, input_values: List[int]) -> Optional[int]:
        if reg.startswith("I"):
            idx = int(reg[1:])
            actual_idx = col * self.bitwidth + idx
            if actual_idx < len(input_values):
                return input_values[actual_idx]
        elif reg.startswith("T"):
            idx = int(reg[1:])
            arr = self.registers.get(f"T{idx}")
            if isinstance(arr, list) and col < len(arr):
                return arr[col]
            return arr
        elif reg.startswith("S"):
            idx = int(reg[1:])
            arr = self.registers.get(f"S{idx}")
            if isinstance(arr, list) and col < len(arr):
                return arr[col]
            return arr
        elif reg == "C0":
            return 0
        elif reg == "C1":
            return 1
        elif reg.startswith("DCC"):
            idx = int(reg[3:])
            arr = self.registers.get(f"DCC{idx}")
            if isinstance(arr, list) and col < len(arr):
                return arr[col]
            return arr
        elif reg.startswith("O"):
            idx = int(reg[1:])
            arr = self.registers.get(f"O{idx}")
            if isinstance(arr, list) and col < len(arr):
                return arr[col]
            return arr
        return None

    def get_register_bit(self, reg: str, col: int, input_values: List[int]) -> int:
        reg = reg.strip()
        negated = False
        if reg.startswith("~"):
            reg = reg[1:]
            negated = True
        val = self._get_register_value(reg, col, input_values)
        if val is None:
            val = 0
        if negated:
            val = 1 - val
        return val

    def set_register_bit(self, reg: str, col: int, value: int, input_values: List[int]):
        reg = reg.strip()
        if reg.startswith("~"):
            reg = reg[1:]
            value = 1 - value
        if reg not in self.registers:
            self.registers[reg] = [None] * self.bitwidth
        arr = self.registers[reg]
        if isinstance(arr, list) and col < len(arr):
            arr[col] = value

    def run_aap(self, args: List[str], input_values: List[int]):
        """AAP semantics:
        - AAP [a,b,c] dest  → MAJ3(a,b,c) → written to all bracketed args AND dest
        - AAP src [a,b]     → copy src to all destinations in brackets
        - AAP src dest      → simple copy
        """
        bracketed_args: List[str] = []
        non_bracketed: List[str] = []
        for arg in args:
            if arg.startswith("[") and arg.endswith("]"):
                bracketed_args = [p.strip() for p in arg[1:-1].split(",")]
            else:
                non_bracketed.append(arg)

        num_cols = self.bitwidth

        if len(bracketed_args) >= 3 and non_bracketed:
            dest = non_bracketed[-1]
            for c in range(num_cols):
                a = self.get_register_bit(bracketed_args[0], c, input_values)
                b = self.get_register_bit(bracketed_args[1], c, input_values)
                cc = self.get_register_bit(bracketed_args[2], c, input_values)
                result = (a & b) | (a & cc) | (b & cc)
                for r in bracketed_args:
                    self.set_register_bit(r, c, result, input_values)
                self.set_register_bit(dest, c, result, input_values)

        elif bracketed_args and non_bracketed:
            src = non_bracketed[0]
            for c in range(num_cols):
                val = self.get_register_bit(src, c, input_values)
                for d in bracketed_args:
                    self.set_register_bit(d, c, val, input_values)

        elif len(non_bracketed) == 2:
            src, dest = non_bracketed[0], non_bracketed[1]
            for c in range(num_cols):
                val = self.get_register_bit(src, c, input_values)
                self.set_register_bit(dest, c, val, input_values)

    def run_ap(self, args: List[str], input_values: List[int]):
        """AP [a,b,c] — MAJ3 in-place, writes to ALL bracketed args."""
        bracketed_args: List[str] = []
        for arg in args:
            if arg.startswith("[") and arg.endswith("]"):
                bracketed_args = [p.strip() for p in arg[1:-1].split(",")]

        if len(bracketed_args) >= 3:
            for c in range(self.bitwidth):
                a = self.get_register_bit(bracketed_args[0], c, input_values)
                b = self.get_register_bit(bracketed_args[1], c, input_values)
                cc = self.get_register_bit(bracketed_args[2], c, input_values)
                result = (a & b) | (a & cc) | (b & cc)
                for r in bracketed_args:
                    self.set_register_bit(r, c, result, input_values)

    def run_program(self, program: Program, input_values: List[int]) -> int:
        """Run a program; return packed output integer (O0=bit0, O1=bit1, ...)."""
        self.registers.clear()
        for instr in program.instructions:
            if isinstance(instr, AAPInstruction):
                self.run_aap(instr.args, input_values)
            elif isinstance(instr, APInstruction):
                self.run_ap(instr.args, input_values)

        output = 0
        for bit_pos in range(program.num_outputs):
            arr = self.registers.get(f"O{bit_pos}")
            if arr is not None:
                bit = arr[0] if isinstance(arr, list) else arr
                if bit == 1:
                    output |= 1 << bit_pos
        return output


# ── Backend implementation ────────────────────────────────────────────────────

class AmbitBackend:
    name = "ambit"
    description = "Ambit bulk-bitwise PIM (lime e-graph optimizer)"

    def compile(self, spec: ProgramSpec, out_dir: Path, cfg: dict) -> BackendResult:
        lime_bin = Path(cfg.get("lime_bin", ROOT / "lime/build/lime_ambit_benchmark"))
        timeout = int(cfg.get("timeout", 120))
        out_dir.mkdir(parents=True, exist_ok=True)

        if spec.lime_key is not None:
            arg: str = spec.lime_key
            ctx = contextlib.nullcontext()
        else:
            _td = tempfile.TemporaryDirectory()
            from programs_src.programs import build
            aig_path = Path(_td.name) / f"{spec.name}.aag"
            aig_path.write_text(build(spec.name).to_aag())
            arg = str(aig_path)
            ctx = _td

        with ctx:
            try:
                result = subprocess.run(
                    [str(lime_bin), str(arg)],
                    capture_output=True, text=True, timeout=timeout,
                )
            except subprocess.TimeoutExpired:
                raise RuntimeError(f"lime timed out after {timeout}s")

        if result.returncode != 0:
            raise RuntimeError(f"lime failed:\n{result.stderr}")

        out_path = out_dir / f"{spec.name}.txt"
        out_path.write_text(result.stdout)

        prog = Program.parse_text(result.stdout, spec.input_ports[0].bits)
        metadata = {
            "instruction_count": len(prog.instructions),
        }

        return BackendResult(
            program_name=spec.name,
            backend_name=self.name,
            output_files={"program": out_path},
            metadata=metadata,
        )

    def simulate_one(self, result: BackendResult, input_values: list[int]) -> list[int]:
        spec = PROGRAMS[result.program_name]
        program_path = result.output_files["program"]
        bitwidth = spec.input_ports[0].bits

        program = Program.parse_file(str(program_path))
        emulator = Emulator(bitwidth=bitwidth)

        flat_bits: List[int] = []
        for port_idx, port in enumerate(spec.input_ports):
            val = input_values[port_idx]
            for i in range(port.bits):
                flat_bits.append((val >> i) & 1)

        packed = emulator.run_program(program, flat_bits)

        outputs = []
        bit_offset = 0
        for port in spec.output_ports:
            mask = (1 << port.bits) - 1
            outputs.append((packed >> bit_offset) & mask)
            bit_offset += port.bits
        return outputs
