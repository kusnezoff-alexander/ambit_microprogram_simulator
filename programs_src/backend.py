"""Backend protocol and result types for PIM microprogram compilation."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from programs_src.catalog import ProgramSpec


@dataclass
class BackendResult:
    program_name: str
    backend_name: str
    # backend-defined; key "program" = main artifact read by simulate_one()
    output_files: dict[str, Path]
    metadata: dict = field(default_factory=dict)
    # Standard advisory metadata keys (all optional):
    #   instruction_count: int   — number of primitive operations
    #   latency_cycles: int      — execution latency in memory cycles
    #   energy_pj: float         — energy estimate in picojoules
    #   area_cells: int          — memory cells used


@runtime_checkable
class Backend(Protocol):
    name: str          # used for --backend flag and registry key
    description: str

    def compile(
        self,
        spec: ProgramSpec,
        out_dir: Path,
        cfg: dict,
    ) -> BackendResult:
        """Compile a program to the backend's native microprogram format.

        Invoke whatever external tool this backend uses, write all output files
        under out_dir, and return a BackendResult with output_files populated.
        cfg is a backend-specific config dict (e.g. {"lime_bin": "...", "timeout": 120}).
        """
        ...

    def simulate_one(
        self,
        result: BackendResult,
        input_values: list[int],
    ) -> list[int]:
        """Simulate one execution of a compiled program.

        input_values: one integer per input port, in port-declaration order.
        Returns: one integer per output port, in port-declaration order.

        Always required — every digital PIM backend has deterministic execution
        semantics that can be implemented directly from the spec.
        """
        ...
