"""
Template backend — copy this file to backends/<name>.py and fill in the TODOs.

Required reading before implementing:
  - ADDING_A_BACKEND.md (comprehensive guide, worked example)
  - backends/specs/<name>.md (your spec file, written by Agent 1)
  - backends/ambit.py (reference implementation)

The only contract between the Python and JavaScript halves of this backend is the
output file format — the file written by compile() and read by parseProgram() in
js/<name>.js. Get this format exactly right before implementing anything else.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from programs_src.backend import BackendResult
from programs_src.catalog import PROGRAMS, ProgramSpec


class TemplateBackend:
    # TODO: change both to match your backend
    name = "template"
    description = "TODO: one-line description of this PIM backend"

    def compile(self, spec: ProgramSpec, out_dir: Path, cfg: dict) -> BackendResult:
        """Compile spec to this backend's microprogram format.

        cfg keys you should document and use:
          cfg.get("tool_binary", "default_tool_path")
          cfg.get("timeout", 120)
          cfg.get("any_backend_specific_param", default)

        Steps:
          1. Get the tool binary path from cfg (with a sensible default).
          2. Optionally build the AIG: `from programs_src.programs import build; aig = build(spec.name)`
          3. Run the tool and capture output.
          4. Write output file(s) to out_dir.
          5. Return BackendResult with output_files["program"] = path to main artifact.
        """
        out_dir.mkdir(parents=True, exist_ok=True)

        # TODO: get tool path from cfg
        tool_bin = Path(cfg.get("tool_binary", "TODO_tool_binary"))

        # TODO: build AIG if needed (remove if your backend uses a different input format)
        # from programs_src.programs import build
        # import tempfile
        # with tempfile.TemporaryDirectory() as td:
        #     aig_path = Path(td) / f"{spec.name}.aag"
        #     aig_path.write_text(build(spec.name).to_aag())
        #     result = subprocess.run([str(tool_bin), str(aig_path)], ...)

        # TODO: run the tool
        # result = subprocess.run([str(tool_bin), ...], capture_output=True, text=True, timeout=...)
        # if result.returncode != 0:
        #     raise RuntimeError(f"tool failed:\n{result.stderr}")

        # TODO: write output file
        # out_path = out_dir / f"{spec.name}.TODO_EXTENSION"
        # out_path.write_text(result.stdout)

        raise NotImplementedError("TODO: implement compile()")

        # return BackendResult(
        #     program_name=spec.name,
        #     backend_name=self.name,
        #     output_files={"program": out_path},
        #     metadata={"instruction_count": ...},
        # )

    def simulate_one(self, result: BackendResult, input_values: list[int]) -> list[int]:
        """Simulate one execution of the compiled program.

        input_values: one integer per input port, in port-declaration order.
          e.g. for add4(a=5, b=3): input_values = [5, 3]
          e.g. for abs4(a=7):      input_values = [7]

        Returns: one integer per output port, in port-declaration order.
          e.g. for add4 → [8]
          e.g. for fa   → [sum_bit, cout_bit]

        Implementation steps:
          1. Get spec from PROGRAMS[result.program_name] for port signature.
          2. Expand port integers to whatever format your backend uses.
          3. Execute the program according to the spec's execution semantics.
          4. Collect output values and return as list[int], one per output port.

        See backends/ambit.py for a complete example.
        """
        spec = PROGRAMS[result.program_name]
        program_path = result.output_files["program"]

        # TODO: parse the program file
        # TODO: initialize state from input_values
        # TODO: execute instructions
        # TODO: collect outputs

        raise NotImplementedError("TODO: implement simulate_one()")

        # Return one integer per output port
        # return [output_value]
