# Backend Spec: Ambit

## One-Line Summary

Bulk-bitwise DRAM with AAP (copy+MAJ3) and AP (in-place MAJ3) operations; compiled by the lime e-graph optimizer.

## Paper Summary

**Ambit** (Seshadri et al., MICRO 2017 / ACM TOCS 2019) enables bulk-bitwise AND, OR, and NOT operations directly in DRAM without moving data to the CPU. The key insight is that activating three rows simultaneously in a DRAM subarray causes a MAJ3 (majority-of-three) operation in the sense amplifiers — an emergent effect of how DRAM charge sharing works.

**Hardware model:** Standard DRAM subarray augmented with triple-row activation. Two special rows (DCC0, DCC1 = Dual-Contact Cells, pre-charged to 0 and 1) enable NOT-like operations. A copy row (C0 pre-charged to 0, C1 to 1) supports initialization.

**Key design decisions:**
- MAJ3 is the universal primitive: AND(a,b) = MAJ3(a,b,0), OR(a,b) = MAJ3(a,b,1), NOT(a) = MAJ3(a,~a,x) for any x
- Vertical data layout: each bit position occupies a different row; all columns of the array compute the same operation in SIMD parallel
- Two instruction types: AAP (Activate-Activate-Precharge — allocates temp rows then computes) and AP (Activate-Precharge — in-place)

**lime optimizer:** The lime tool performs e-graph rewriting to find an optimal AAP/AP program from a MIG (Majority Invertible Graph) representation. Input can be a named native key (preferred) or an AIGER file.

**Critical caveat — AIG→MIG conversion bug:** lime's e-graph rewriter produces wrong programs when given AIGER input for XOR-heavy circuits (subtractors, absolute value). The AIGER→MIG conversion drops complemented edge semantics. Always use `lime_key` (native named key) instead of AIGER. All operations in catalog.py have `lime_key` set for this reason.

## Hardware Model

- Memory type: DRAM
- Array organization: rows × cols; vertical layout (rows = bit positions, cols = SIMD lanes)
- Primitive operation: MAJ3 (majority of three bits) — computes (a∧b) ∨ (a∧c) ∨ (b∧c)
- Layout: **vertical** — row I0 holds bit 0 of operand A across all columns; row I4 holds bit 0 of operand B
- SIMD: all columns of the array compute in parallel per instruction; verification uses only column 0

## Tool Invocation

Compiler binary: `lime/build/lime_ambit_benchmark`
Build: `cd lime && mkdir build && cd build && cmake .. && make`

### Example

```python
import subprocess
result = subprocess.run(
    [str(lime_bin), str(lime_key_or_aig_path)],
    capture_output=True, text=True, timeout=120,
)
# result.stdout contains the program text (== Runner Report + == Program + == Timings)
```

Using a native key (preferred):
```python
result = subprocess.run([str(lime_bin), "add4"], ...)
```

Using an AIG file (only for programs without a native key):
```python
result = subprocess.run([str(lime_bin), "add4.aag"], ...)
```

## Output File Format

Extension: `.txt`

### Concrete Example (sub4.txt excerpt)

```
== Runner Report
Runner report
=============
  Stop reason: NodeLimit(11370)
  Iterations: 24
  Egraph size: 8828 nodes, 798 classes, 11383 memo
  Rebuilds: 428
  Total time: 0.027485174000000005

== Program
AAP C0 T0
AAP I6 T1
AAP I7 T2
AAP [T0, T1, T2] S1
AAP I4 ~DCC0
AAP I4 DCC1
...
AAP C1 T2
AAP [T0, T1, T2] O0

== Timings
t_runner: 28ms
t_extractor: 478ms
t_compiler: 0ms
1	28	478	0	58	32	8	4	95	798	8828	11383
```

### Format Description

The file has three sections separated by `== ` headers:

1. **== Runner Report**: lime optimizer statistics (ignored by simulator)
2. **== Program**: the actual microprogram — one instruction per line
3. **== Timings**: performance counters (ignored by simulator)

The JavaScript `parseProgram()` reads only the `== Program` section.

Instruction lines:
- `AAP <args>` — Activate-Activate-Precharge: copy or MAJ3
- `AP <args>` — Activate-Precharge: in-place MAJ3

Register types:
- `I0`, `I1`, ... — input registers (read-only): bit positions of input operands
- `O0`, `O1`, ... — output registers: bit positions of result
- `T0`, `T1`, ... — temporary registers (single-use scratch)
- `S1`, `S2`, ... — shared/saved registers (multi-use scratch)
- `DCC0`, `DCC1` — dual-contact cells (pre-charged to 0 and 1)
- `C0`, `C1` — constant rows (0 and 1)
- `~X` prefix — logical negation of register X

Bracketed notation `[A, B, C]` denotes a MAJ3 triple.

## Execution Semantics

### AAP — Activate-Activate-Precharge

Three forms:

**Form 1: MAJ3 + write to all** — `AAP [A, B, C] dest`
- Effect: result = MAJ3(A, B, C) = (A∧B) ∨ (A∧C) ∨ (B∧C)
- Written to: A, B, C (all bracketed args) AND dest
- Executed for each column 0..bitwidth-1 in parallel

**Form 2: Multi-row copy** — `AAP src [A, B]`
- Effect: copy src to all destinations in brackets
- Written to: all bracketed args

**Form 3: Simple copy** — `AAP src dest`
- Effect: copy src to dest (one column at a time)

Example (add4 first instruction):
```
AAP I0 [~DCC0, T0]
# Copies bit 0 of operand A (I0) to both ~DCC0 (writes ~I0 to DCC0) and T0
# State after: DCC0[0] = ~I0[0], T0[0] = I0[0]
```

### AP — Activate-Precharge (in-place MAJ3)

**Form: In-place MAJ3** — `AP [A, B, C]`
- Effect: result = MAJ3(A, B, C); write result to ALL three args (A, B, C all get overwritten)
- There is no separate dest — all three source registers are overwritten

Example:
```
AP [DCC1, T0, T3]
# result = MAJ3(DCC1, T0, T3)
# DCC1 = T0 = T3 = result after this instruction
```

## Input Encoding

Vertical layout: each bit of each operand is a separate row. The column index selects the SIMD lane (for single-value simulation, only column 0 is used).

```
# For add4(a=5=0b0101, b=3=0b0011) with bitwidth=4:
# Input register layout in the emulator's flat bit array:
# Index = col * bitwidth + reg_idx
# At col=0: I0=a[0]=1, I1=a[1]=0, I2=a[2]=1, I3=a[3]=0
#            I4=b[0]=1, I5=b[1]=1, I6=b[2]=0, I7=b[3]=0
# flat_bits = [1, 0, 1, 0,  1, 1, 0, 0]
#              a0 a1 a2 a3  b0 b1 b2 b3
```

Bit ordering: LSB-first (I0 = bit 0, the least significant bit)
Input register naming: I0, I1, I2, ... (sequential, across all operands)

For ifelse4 with 3 operands (mask, src1, src2), each 4 bits: I0..I3=mask, I4..I7=src1, I8..I11=src2

## Output Decoding

```
# For add4 (5-bit result — note: add4 in the catalog has Port("result", 5)):
# O0 = result bit 0 (LSB)
# O1 = result bit 1
# O2 = result bit 2
# O3 = result bit 3
# O4 = result bit 4 (MSB, carry-out)
# Reading: packed = 0; for bit_pos in range(num_outputs): packed |= O{bit_pos}[col0] << bit_pos
```

The emulator reads `O{i}[0]` (column 0) for output bit i, assembles into a packed integer, then the BackendResult.simulate_one() unpacks per output port.

## Configuration Parameters

| Parameter | cfg key | Default | Description |
|-----------|---------|---------|-------------|
| `lime_bin` | `"lime_bin"` | `lime/build/lime_ambit_benchmark` | Path to lime compiler |
| `timeout` | `"timeout"` | `120` | Per-program timeout in seconds |

## Reference Repository

URL: https://github.com/meelgroup/lime (check paper for current URL)
Key files:
- `src/utils.h` — native key implementations (add4, sub4, abs4, etc.)
- `src/ambit_benchmark.cpp` — CLI entry point, output format
- `programs_generated/*.txt` — example output files

## As-Built Notes

Verified passing (2026-06): all programs in catalog.py that don't time out, except ge32:
- fa, add4-32, sub4-32, abs4-32, bitcount4-32, eq4-32, ge4-16, gt4-32, min4-16, max4-16, ifelse4-64
- mul4, mul8 pass; mul16, mul32, min32, max32 timeout at 120s

**Known lime bugs:**
- `ge32`: lime native key `ge32` produces a program that always returns 0 (wrong for a >= b cases).
  ge4/ge8/ge16 are correct. The bug is in lime's ge32 MIG construction, not the emulator.
- `mul16`, `mul32`, `min32`, `max32`: lime times out at 120s (programs too large for e-graph optimizer).

Output format is exactly as shown in the Concrete Example above.
The `== Runner Report` and `== Timings` sections are present but ignored by the simulator.
`parseProgram()` in `js/ambit.js` skips everything before/after the `== Program` section.
