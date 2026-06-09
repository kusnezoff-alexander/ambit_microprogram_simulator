# Backend Spec: ReRAM (SIMPLER)

## One-Line Summary

ReRAM crossbar PIM using NOR2-based logic mapping; compiled via ABC technology mapper + SIMPLER_Mapping to row-activation sequences.

## Paper Summary

**SIMPLER** (Bhatt et al., DAC 2021) maps combinational circuits to ReRAM (Resistive RAM) crossbar arrays using NOR2 as the primitive operation. ReRAM cells can be programmed to low or high resistance, and when combined in a crossbar with a shared bitline, they implement a material-implication (IMP) or NOR2 operation depending on the driving circuit.

**Hardware model:** ReRAM crossbar with configurable row size (number of cells per row). Data is stored horizontally — each row holds one bit across the array. An instruction selects two input rows and computes NOR2 into an output row. The same operation is performed on all columns (bits in the row) simultaneously.

**Compilation pipeline:**
1. Combinational function → AIG (via programs.py)
2. AIG → NOR2-mapped netlist (via ABC + mcnc1_nor2 standard cell library)
3. NOR2 netlist → row-activation schedule (via SIMPLER_Mapping)

**Key parameters:** ROW_SIZE controls how many bits can be processed per cycle. Larger rows = fewer cycles but more area. SIMPLER finds the minimum number of rows and activation steps.

**Output format:** JSON file per row size, containing a sequence of operations on row indices.

**Implementation caveats:**
- SIMPLER_Mapping is called as a Python module (not a subprocess), which requires `import SIMPLER_Mapping` with the simpler_magic directory in sys.path
- SIMPLER_Mapping.SIMPLER_Main() changes the current working directory to the output dir; always restore with try/finally
- The JSON output format from SIMPLER_Mapping is not fully documented; inspect actual output files to understand structure
- The simulate_one() implementation in reram.py makes assumptions about the JSON format that may need adjustment after inspecting real output

## Hardware Model

- Memory type: ReRAM (Resistive RAM)
- Array organization: rows × cols; horizontal layout (each row = one bit position of a value)
- Primitive operation: NOR2 — `result = NOT(a OR b)` = `1 - (a | b)`
- Layout: **horizontal** — each row stores one bit; multiple values can be stored in different rows
- SIMD: all columns processed per row operation; row size = number of SIMD lanes

## Tool Invocation

Requires:
- ABC binary (`abc`) — for technology mapping
- `simpler_magic/` submodule — for SIMPLER_Mapping
- `simpler_magic/mcnc1_nor2.genlib` — NOR2 cell library
- `simpler_magic/abc.rc` — ABC configuration

### Example

```python
import subprocess, sys, os, tempfile
from programs_src.programs import build

# Step 1: Write AIG
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    aig_path = td / f"{spec.name}.aag"
    aig_path.write_text(build(spec.name).to_aag())

    # Step 2: ABC technology mapping to NOR2
    abc_script = f"source {abc_rc}\nread_aiger {aig_path}\nread_library {genlib}\n" \
                 "resyn\nresyn2\nresyn2rs\nstrash\nmap\n" \
                 f"write_verilog {mapped_v}\n"
    result = subprocess.run([str(abc_bin), "-f", str(script_path)], ...)

    # Step 3: SIMPLER row mapping
    sys.path.insert(0, str(simpler_dir))
    import SIMPLER_Mapping
    os.chdir(out_dir)  # SIMPLER writes output relative to cwd
    SIMPLER_Mapping.SIMPLER_Main(
        BenchmarkStrings=[str(mapped_v)],
        Max_num_gates=20000,
        ROW_SIZE=[32, 64, 128, 256],
        Benchmark_name=spec.name,
        generate_json=True,
        print_mapping=False,
        print_warnings=False,
        end_of_line_output=False,
    )
    # Output files: out_dir/JSON_{row_size}_{name}.json
```

## Output File Format

Extension: `.json` (one per row size)
Filename pattern: `JSON_{row_size}_{program_name}.json`

### Concrete Example

The exact JSON structure depends on the SIMPLER_Mapping version. Inspect actual output:

```bash
python -m programs_src.compile fa --backend reram --row-size 32
cat programs_reram/JSON_32_fa.json
```

The JSON is expected to contain a list of NOR2 operations. Common variants:
```json
[
  {"op": "NOR2", "in": [0, 1], "out": 2},
  {"op": "NOR2", "in": [2, 3], "out": 4},
  ...
]
```
or
```json
{
  "steps": [
    {"inputs": [0, 1], "output": 2},
    ...
  ]
}
```

### Format Description

Each operation reads two rows (input indices), computes NOR2, and writes to an output row.
Input bit indices: row 0 = first input bit, row (total_input_bits) = first output bit.
Constants: row -1 = GND (0), row -2 = VDD (1) by convention.

## Execution Semantics

### NOR2

Syntax: `{"in": [row_a, row_b], "out": row_c}`
Effect: `rows[row_c] = 1 - (rows[row_a] | rows[row_b])`

NOT(a): NOR2(a, 0) where row 0 = GND
OR(a,b): NOR2(NOR2(a,b), 0)
AND(a,b): NOR2(NOT(a), NOT(b)) = NOR2(NOR2(a,0), NOR2(b,0))

## Input Encoding

```
# For add4(a=5=0b0101, b=3=0b0011):
# Row 0: a[0] = 1   (LSB of a)
# Row 1: a[1] = 0
# Row 2: a[2] = 1
# Row 3: a[3] = 0
# Row 4: b[0] = 1   (LSB of b)
# Row 5: b[1] = 1
# Row 6: b[2] = 0
# Row 7: b[3] = 0
# (rows 8+ are intermediate/output rows)
```

Bit ordering: LSB-first (row 0 = bit 0)
Input rows: sequential, one row per bit, all input ports concatenated in port-declaration order

## Output Decoding

```
# Output rows immediately follow input rows by convention:
# row(total_input_bits + 0) = result[0]
# row(total_input_bits + 1) = result[1]
# ...
# Note: verify against actual SIMPLER output — this convention may vary
```

## Configuration Parameters

| Parameter | cfg key | Default | Description |
|-----------|---------|---------|-------------|
| `abc_bin` | `"abc_bin"` | `"abc"` | Path to ABC binary |
| `simpler_dir` | `"simpler_dir"` | `ROOT/simpler_magic` | Path to SIMPLER submodule |
| `row_sizes` | `"row_sizes"` | `[32, 64, 128, 256]` | Row sizes to generate |

## Reference Repository

URL: simpler_magic/ submodule in this repo
Key files:
- `simpler_magic/SIMPLER_Mapping.py` — SIMPLER_Main() implementation
- `simpler_magic/mcnc1_nor2.genlib` — NOR2 cell library for ABC
- `programs_reram/JSON_*.json` — example output files

## As-Built Notes

> NOTE: The simulate_one() in backends/reram.py makes assumptions about the SIMPLER JSON
> format. The exact keys ("in"/"inputs", "out"/"output", etc.) should be verified against
> actual output from SIMPLER_Mapping. Run:
>   python -m programs_src.compile fa --backend reram --row-size 32
>   cat programs_reram/JSON_32_fa.json
> and update reram.py's simulate_one() to match the actual format.
