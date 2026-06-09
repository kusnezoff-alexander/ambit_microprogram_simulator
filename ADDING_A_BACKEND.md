# Adding a New PIM Backend

This guide explains how to add a new Processing-in-Memory (PIM) backend to this simulator. It is read by both humans and agents.

The automated path is: `python agents/add_backend.py --paper <url> --name <name>`

The manual path is everything below.

---

## Architecture Overview

The simulator has two halves connected by a file on disk:

```
Python half                    disk                   JavaScript half
─────────────────────────────────────────────────────────────────────
ProgramSpec (catalog.py)
    ↓
backend.compile()  ──────→  output_files["program"]  ──────→  parseProgram()
                                                                    ↓
backend.simulate_one() ←──  (same file)              ←──  stepInstruction()
                                                            reconstructOutput()
```

**The output file format is the single most important thing to get right.** Everything else follows from it.

The Python side:
- `backends/<name>.py` — implements `Backend` protocol: `compile()` + `simulate_one()`
- `programs_src/backend.py` — `Backend` protocol definition and `BackendResult`
- `backends/__init__.py` — auto-discovers all backends by scanning `backends/*.py`

The JavaScript side:
- `js/<name>.js` — calls `registerBackend({...})` with 7 required methods
- `visualize_program.html` — one `<script src="js/<name>.js"></script>` line

---

## Step 0: Read the Reference Backend

Before writing any code, read the Ambit reference implementation:
- `backends/ambit.py` — complete Python implementation
- `js/ambit.js` — complete JavaScript implementation
- `backends/specs/ambit.md` — complete spec file

---

## Step 1: Write the Spec File

Create `backends/specs/<name>.md` using the template in `backends/specs/template.md`.

The 7 facts you must extract from the paper/repo before writing code:

1. **Instruction types and syntax** — exactly what operations exist and how they're written
2. **Memory model** — vertical (Ambit-like) or horizontal (ReRAM-like), how rows/cols map to data
3. **Tool invocation** — exact command + arguments + a working Python `subprocess.run()` call
4. **Output file format** — paste a 5–20 line excerpt from a real output file (CRITICAL)
5. **Input encoding** — how input port bits are loaded into the memory array before execution
6. **Output decoding** — which rows/registers hold result bits after execution
7. **N-row activation → MAJ_N mapping** — how many rows can be activated simultaneously and what
   majority function this computes. **Must be verified, not assumed:**
   - N simultaneous independent rows → MAJ_N (result = 1 iff ≥⌈N/2⌉+1 rows hold 1)
   - N rows with some duplicated → MAJ_{distinct_count} (duplicates don't add information)
   - Even-N activations with independent inputs: the tie case (exactly N/2 ones) leaves the
     bitline at Vdd/2 and produces undefined output — check whether the paper avoids this case
     or adds a tie-breaking mechanism (e.g., an extra row pre-charged to a default value).
   - PRADA example: 6RA uses rows X,X,Y,Y,Z,Z (3 pairs), so it computes MAJ3 (not MAJ6).
     However, 6RA with 6 independent inputs CAN compute MAJ6 for non-tie inputs.
   - Record the mapping in the spec as: `nRA → MAJ_n (N independent inputs)` or
     `nRA → MAJ_k (N=2k rows, each row duplicated once, for sensing voltage compensation)`

Write `UNKNOWN — needs manual fill-in` + `Suggested: <inference>` for anything undetermined.

---

## Step 2: Python `compile()`

```python
# In backends/<name>.py

class MyBackend:
    name = "name"         # must match --backend flag and JS registerBackend({name: ...})
    description = "..."

    def compile(self, spec: ProgramSpec, out_dir: Path, cfg: dict) -> BackendResult:
        out_dir.mkdir(parents=True, exist_ok=True)

        # 1. Get tool path from cfg
        tool_bin = Path(cfg.get("tool_binary", "default_path"))

        # 2. Optionally generate AIG (for tools that take AIGER input)
        # from programs_src.programs import build
        # aig_path = out_dir / f"{spec.name}.aag"
        # aig_path.write_text(build(spec.name).to_aag())

        # 3. Run the tool
        result = subprocess.run(
            [str(tool_bin), ...],
            capture_output=True, text=True, timeout=cfg.get("timeout", 120),
        )
        if result.returncode != 0:
            raise RuntimeError(f"tool failed:\n{result.stderr}")

        # 4. Write output file
        out_path = out_dir / f"{spec.name}.ext"
        out_path.write_text(result.stdout)

        return BackendResult(
            program_name=spec.name,
            backend_name=self.name,
            output_files={"program": out_path},
            metadata={"instruction_count": ...},
        )
```

**Self-test before handing off:**
```bash
python3 -m programs_src.compile fa --backend <name>
```
Fix any errors in this session before calling `programs_src.verify`.

---

## Step 3: Python `simulate_one()`

`simulate_one()` is always required — every digital PIM backend has deterministic execution semantics implementable directly from the spec.

```python
def simulate_one(self, result: BackendResult, input_values: list[int]) -> list[int]:
    """
    input_values: one integer per input port, port-declaration order.
      e.g. add4(a=5, b=3) → input_values = [5, 3]
      e.g. abs4(a=7)      → input_values = [7]

    Returns: one integer per output port, port-declaration order.
      e.g. add4 → [8]
      e.g. fa   → [sum_bit, cout_bit]
    """
    spec = PROGRAMS[result.program_name]
    program_path = result.output_files["program"]

    # 1. Parse the program file (your format)
    # 2. Initialize state: expand input_values to individual bits
    bitwidth = spec.input_ports[0].bits
    flat_bits = []
    for port_idx, port in enumerate(spec.input_ports):
        val = input_values[port_idx]
        for i in range(port.bits):
            flat_bits.append((val >> i) & 1)

    # 3. Execute instructions according to spec's execution semantics
    # ... (backend-specific)

    # 4. Unpack output: emulator returns packed integer, decode per output port
    packed = ...  # your execution result
    outputs = []
    bit_offset = 0
    for port in spec.output_ports:
        mask = (1 << port.bits) - 1
        outputs.append((packed >> bit_offset) & mask)
        bit_offset += port.bits
    return outputs
```

See `backends/ambit.py`'s `Emulator` class for a complete example of this pattern.

---

## Step 4: JavaScript Backend

Create `js/<name>.js`. The file must call `registerBackend({...})` at module level with these 7 methods:

```javascript
registerBackend({
    name: '<name>',   // must match backends/<name>.py's self.name

    // 1. Parse the output file text into a program object
    parseProgram(text) {
        // Returns: { instructions: [...], inputs: [...], outputs: [...], metadata: {...} }
        // Instructions: whatever format makes stepInstruction() clean
    },

    // 2. Execute one instruction, mutating registers in place
    stepInstruction(instr, registers, cfg) {
        // instr: one element from parseProgram().instructions
        // registers: object mapping register names to integer values
        // cfg: { bitwidth: N }  where N = number of input bits per operand
        // Mutates registers — no return value
    },

    // 3. Initialize registers from input bit arrays
    initRegisters(program, inputBitArrays, cfg) {
        // inputBitArrays: [[bit0, bit1, ...], [bit0, bit1, ...], ...]
        //   one array per input port, bits in LSB-first order
        // Returns: initial registers object
    },

    // 4. Return the set of memory cells activated by an instruction (for visualization)
    getActivatedCells(instr) {
        // Returns: Set of strings, e.g. new Set(["I0", "T1", "O0"])
    },

    // 5. Read the final output from registers
    reconstructOutput(registers, program, cfg) {
        // Returns: array of integers, one per output port
        // e.g. [8] for add4, [sum, cout] for fa
    },

    // 6. Compute performance statistics from a program object
    getStats(program) {
        // Returns: { instructionCount: N, ... }
    },

    // 7. Format statistics as HTML for the UI
    formatStats(counts, timings) {
        // Returns: HTML string for the stats panel
    },
});
```

See `js/ambit.js` for a complete working reference.

### Add the script tag

In `visualize_program.html`, add ONE line (in the same `<head>` block as the other backend scripts):
```html
<script src="js/<name>.js"></script>
```

---

## Step 5: Verify

```bash
# Python verification
python3 -m programs_src.verify fa    --backend <name>    # self-test: should pass immediately
python3 -m programs_src.verify add4  --backend <name>    # first real test
python3 -m programs_src.verify all   --backend <name>    # full suite

# JavaScript cross-validation (requires node)
node agents/test_js_backend.mjs --backend <name> --programs-dir programs_<name>
```

Structured output lines (one per program):
```
PASS <program> <n>/<total>
FAIL <program> input=<hex>,... expected=<hex>,... got=<hex>,...
ERROR <program> compile_failed: <message>
ERROR <program> simulate_error: <message>
```

Each error type maps to one place to look:
- `compile_failed` → `backends/<name>.py` `compile()` + spec Tool Invocation section
- `simulate_error` → exception in `simulate_one()`, likely parse or index error
- `FAIL` → semantic bug in `simulate_one()` / `stepInstruction()` / `reconstructOutput()`

---

## Step 6: Update the Spec

Fill in the `## As-Built Notes` section of `backends/specs/<name>.md` with:
- Actual output format excerpt from a verified program
- Any deviations from the paper spec
- Test result summary

---

## Common Pitfalls

**Wrong output file format:** The format must match exactly between `compile()` (Python writer) and `parseProgram()` (JS reader). Paste a real output file excerpt in the spec before writing either.

**Bit ordering:** LSB-first is the convention used by all existing backends (bit 0 = least significant). Confirm your backend uses the same ordering.

**Single vs multi-output programs:** `simulate_one()` returns `list[int]`, one per output port. Most programs have one output port. `fa` has two (sum, cout). The return must match `spec.output_ports`.

**simulate_one() vs the JS simulator:** These must agree. The Python function is the oracle; the JS simulator is verified against it. Run both.

**AIGER → MIG bug (Ambit only):** lime's e-graph rewriter produces wrong programs from AIGER for XOR-heavy circuits. Always use `lime_key` — this bug only affects Ambit.

---

## Worked Example: Diagnosing a FAIL

Suppose `programs_src.verify add4 --backend prada` outputs:
```
FAIL add4 input=0x5,0x3 expected=0x8 got=0xc
```

Investigation steps:
1. Compute expected manually: add4(5, 3) = 8 = 0b01000 (5-bit result)
2. Got 0xc = 12 = 0b01100 — bits 2 and 3 are set instead of just bit 3
3. This looks like a shift-by-1 error in bit position 2
4. Check `simulate_one()`: how are output bits collected? Look at the output decoding section of the spec
5. Check `stepInstruction()`: does the instruction at bit position 2 compute the right thing?
6. Narrow down: add a print for the intermediate register state at bit position 2

Common causes:
- Off-by-one in output row index
- Wrong bit ordering (MSB-first vs LSB-first)
- MAJ/NOR operation applied in wrong direction (negation error)
- Carry propagation stopped one step too early

---

## Phase Commands for Resuming

If the verify budget (8 iterations) is exhausted:

**Re-run Agent 2 (rewrite implementation):**
```bash
python agents/add_backend.py --name <name> --phase implement
```

**Manual edit + fresh verify budget:**
```bash
# Edit backends/<name>.py or js/<name>.js manually
python agents/add_backend.py --name <name> --phase verify
```

**Fresh research pass (update spec):**
```bash
python agents/add_backend.py --paper <url> --name <name> --phase research
```

---

## Committing the Result

After all tests pass, the orchestrator prints the exact commands to run:
```bash
git add backends/<name>.py backends/specs/<name>.md js/<name>.js visualize_program.html
git commit -m "Add <name> PIM backend"
git push
```

Stage, review, and push when ready.
