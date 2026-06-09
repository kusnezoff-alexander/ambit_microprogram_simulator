# Backend Spec: PRADA

## One-Line Summary

Bulk-bitwise DRAM PIM using Sequential Row Activation (SRA) with NOT via BLSA states — no DCC rows required; bit-serial arithmetic via command sequences.

## Paper Summary

**PRADA** (Shin, Park, Lee — ICCAD 2024, Seoul National University) is a Processing-using-Memory architecture for commodity DRAM that addresses three major challenges in PIM: compatibility, reliability, and coverage of operations.

**Key innovation — NOT without DCCs:** Unlike Ambit and other PUM architectures that require dual-contact cells (DCCs) for NOT operations, PRADA implements NOT using two new states in the Bitline Sense Amplifier (BLSA):
1. Separate BL precharge (BL only, not BL̅)
2. BL-BL̅ charge share (both lines share charges)

This eliminates the need for designated computation rows or custom row decoders, making all DRAM rows available for computation and improving compatibility with commodity DRAM.

**Sequential Row Activation (SRA):** PRADA activates rows sequentially rather than simultaneously (as in Ambit's TRA). This allows using standard row decoders and eliminates the need for designated rows. The command format uses:
- `A` — ACT that enables only wordline (WL)
- `As` or `A*` — ACT with sensing (includes offset cancellation for first activation)
- `P` — Precharge
- `N` — NOT operation (special BLSA sequence)

**Row-copy operation:** Following RowClone semantics — `As(X)-A(Y)-P` copies row X to row Y.

**Triple Row Activation via SRA:** For AND/OR operations, PRADA sequences three ACT commands: `As(X)-A(Y)-A(Z)-P` produces MAJ3 of rows X, Y, Z.

**Relevant quotes from the paper:**
- "PRADA does not introduce any changes to the highly optimized cell area by not utilizing either designated rows for computation or dual-contact cells (DCCs) to implement NOT operation."
- "Using SRA, TRA can be performed by sequentially applying the commands in the form of AAAₛP."
- "ISA format is as follows: `bbop_op dst, src_1, src_2, size, n`" (Section 5.7)
- "PRADA can be integrated into a system using the same framework configuration [as SIMDRAM]."

**N-RA → MAJ mapping (verified from paper):**

| Activation | Rows | Independent inputs | Computes | Purpose |
|------------|------|-------------------|----------|---------|
| 3RA (TRA)  | 3    | 3 (X, Y, Z)       | MAJ3     | AND / OR |
| 5RA        | 5    | 5 (X,Y,Z,C̄,C̄) | MAJ5     | XOR / sum bit (paper §5.2) |
| 6RA        | 6    | 3 pairs (X,X,Y,Y,Z,Z) | MAJ3 (NOT MAJ6) | Sensing compensation; could theoretically compute MAJ6 with 6 independent inputs but tie case (3-vs-3) is undefined |
| 10RA       | 10   | 5 pairs           | MAJ5 (NOT MAJ10) | Sensing compensation for 5RA |

**Implementation caveats:**
1. **No public compiler exists** — PRADA is described at the architecture/ISA level; the paper mentions SIMDRAM integration but no standalone tool is published
2. **Bit-serial arithmetic** — ADD, MUL are implemented through command sequences operating one bit position at a time (see Tables 1, 2, 3 in paper)
3. **6RA for sensing compensation** — When TRA patterns like '110' or '001' occur, 6-row activation compensates sensing voltage
4. **Vertical data layout** — Like Ambit, operand data is stored vertically (one row per bit position)

## Hardware Model

- Memory type: DRAM (commodity, no cell modifications)
- Array organization: rows × cols; vertical layout (rows = bit positions, cols = SIMD lanes)
- Primitive operations: NOT (via BLSA states), MAJ3 (via SRA/TRA), COPY (row-clone)
- Layout: **vertical** — each row holds one bit position across all SIMD lanes
- SIMD: all columns compute in parallel per instruction
- Special rows: **none required** (no DCC, no designated compute rows)

## Tool Invocation

Compiler binary: `lime/build/lime_ambit_benchmark` (same as Ambit)
Install / build: `cd lime && mkdir build && cd build && cmake .. && make`

PRADA has no published compiler. We use lime to generate an optimized AAP/AP program and
then translate it to PRADA's native format in Python.

### Example

```python
import subprocess
result = subprocess.run(
    [str(lime_bin), spec.lime_key],   # same lime_key as Ambit
    capture_output=True, text=True, timeout=120,
)
# result.stdout = Ambit AAP/AP program text
# compile() then translates this to PRADA format and writes <name>.prada
```

## Output File Format

Extension: `.prada`

### Concrete Example (fa.prada — produced by translating lime's fa.txt)

```
COPY C0 T0
TRA I0 I1 T0 T1
NOT T1 T2
TRA T0 T2 T2 O0
TRA I0 I1 T0 O1
```

### Format Description

One instruction per line. No header sections (unlike Ambit's lime output).

Instruction mnemonics (all row names case-sensitive):
- `COPY src dst`           — copy src to dst
- `COPY src dst1 dst2`     — copy src to both dst1 and dst2
- `NOT src dst`            — dst ← ~src (BLSA NOT)
- `TRA a b c`              — MAJ3(a,b,c), result written to a, b, c
- `TRA a b c dst`          — MAJ3(a,b,c), result written to a, b, c AND dst

Row name conventions (same as Ambit):
- `I0`, `I1`, ... — input rows (read-only)
- `O0`, `O1`, ... — output rows
- `T0`, `T1`, ... — temporary rows
- `S1`, `S2`, ... — shared/saved rows
- `C0`, `C1`      — constant rows (0 and 1), initialized before execution
- No `DCC0`/`DCC1` rows — PRADA doesn't need them

## Execution Semantics

### COPY (Row-Clone)

Syntax: `A*s(src)-A(dst)-P` or `As(src)-A(dst1)-A(dst2)-P`
Effect: Copies data from source row to one or more destination rows
Example:
```
A*s(A0)-A(V)-A(Y)-P    # state before: A0=0b1010, V=?, Y=?
                       # state after:  A0=0b1010, V=0b1010, Y=0b1010
```

### NOT

Syntax: `As(src)-N-A(dst)-P`
Effect: Computes bitwise NOT of source row, stores in destination
Implementation: Uses BLSA's separate BL precharge + BL-BL̅ charge share states
Example:
```
As(W)-N-A(X)-P         # state before: W=0b1010
                       # state after:  X=0b0101 (NOT W)
```

### TRA (Triple Row Activation → MAJ3)

Syntax: `A*(R)-A(X)-A(Y)-A(Z)-P` or via SRA as `As(X)-A(Y)-A(Z)-P`
Effect: Computes MAJ3(X, Y, Z) = (X∧Y) ∨ (X∧Z) ∨ (Y∧Z), result written to all activated rows
Note: First activation uses `A*` (with offset cancellation) for reliable sensing
Example:
```
A*(R0)-A(V)-A(W)-A(R0)-P   # V=1, W=1, R0=0
                           # result = MAJ3(1,1,0) = 1
                           # V=W=R0=1 after (all overwritten)
```

### 5RA (Five-Row Activation → MAJ5)

Syntax: `A*(R1)-A(R2)-A(X)-A(Y)-A(Z)-As(W)-P` (5 data rows)
Effect: Computes MAJ5(a,b,c,d,e) = 1 iff at least 3 of the 5 inputs are 1.
Used for: XOR/sum-bit in ADD. Section 5.2: "S = MAJ(x, y, z, C̄, C̄)" computes x XOR y XOR z.
Logical formula: MAJ5(a,b,c,d,e) = (a∧b∧c) ∨ (a∧b∧d) ∨ (a∧b∧e) ∨ (a∧c∧d) ∨ (a∧c∧e)
                                    ∨ (a∧d∧e) ∨ (b∧c∧d) ∨ (b∧c∧e) ∨ (b∧d∧e) ∨ (c∧d∧e)
                                    (equivalently: count 1-bits; result = 1 if count ≥ 3)
**This is a new primitive beyond Ambit's MAJ3.**
Example:
```
# Compute sum bit S = MAJ5(x, y, z, ~carry, ~carry) = x XOR y XOR z
# Inputs: x=row V, y=row W, z=row Z, ~carry=row X (two copies)
A*(R1)-A(R2)-A(V)-A(W)-A(X)-A(X)-As(Z)-P
# state before:  V=1, W=0, Z=0, X=1 (~carry), R1=R2=scratch
# carry = MAJ3(1,0,0)=0 → ~carry=1
# result = MAJ5(1,0,0,1,1) = 3 ones out of 5 → 1
# XOR(1,0,0)=1 ✓
```

### 6RA (Six-Row Activation)

PRADA uses 6RA exclusively as a sensing-voltage-compensated TRA: the 6 rows are three
pairs (X,X,Y,Y,Z,Z) — each data row duplicated once. Since rows are pairwise identical,
the effective computation is still **MAJ3(X,Y,Z)**, not MAJ6.
`6RA → MAJ3 (N=6 rows, each row duplicated once, for sensing voltage compensation)`

**Could 6RA compute MAJ6?** Yes, in principle. Activating 6 rows with 6 *independent*
values gives 1 iff ≥4 of 6 hold 1 (strict majority of 6). However, a 3-vs-3 tie leaves
the bitline at exactly Vdd/2 — the sense amplifier output is undefined for this pattern.
PRADA avoids this by using duplicated pairs (no true tie possible). A future architecture
could use 6RA for MAJ6 as long as it either avoids the tie case or adds a tie-breaking row.

**For digital simulation of PRADA programs:** 6RA = TRA (MAJ3). No difference in result.

### AND / OR (derived from MAJ3)

AND: `MAJ3(X, Y, row_with_0)` — preset a row to 0, use it as third input
OR: `MAJ3(X, Y, row_with_1)` — preset a row to 1, use it as third input

## Input Encoding

Vertical layout: each bit of each operand occupies a separate row. Columns represent SIMD lanes.

```
# For add4(a=5=0b0101, b=3=0b0011) with bitwidth=4:
# Row A0: bit 0 of operand A (a[0]=1) across all columns
# Row A1: bit 1 of operand A (a[1]=0) across all columns
# Row A2: bit 2 of operand A (a[2]=1) across all columns
# Row A3: bit 3 of operand A (a[3]=0) across all columns
# Row B0: bit 0 of operand B (b[0]=1) across all columns
# Row B1: bit 1 of operand B (b[1]=1) across all columns
# Row B2: bit 2 of operand B (b[2]=0) across all columns
# Row B3: bit 3 of operand B (b[3]=0) across all columns
```

Bit ordering: LSB-first (row X0 = bit 0, least significant)
Input register naming: A0, A1, ..., B0, B1, ... (operand-prefixed)

## Output Decoding

Output bits are stored in designated output rows after execution:

```
# For add4 (5-bit result = sum with carry-out):
# Row S0: result bit 0 (LSB)
# Row S1: result bit 1
# Row S2: result bit 2
# Row S3: result bit 3
# Row S4: result bit 4 (carry-out / MSB)
# Reading: packed = 0; for i in range(5): packed |= S{i}[col] << i
```

## Configuration Parameters

| Parameter | cfg key | Default | Description |
|-----------|---------|---------|-------------|
| `lime_bin` | `"lime_bin"` | `lime/build/lime_ambit_benchmark` | Path to lime compiler |
| `timeout`  | `"timeout"` | `120` | Per-program timeout in seconds |

## Reference Repository

URL: N/A — no public repository; PRADA uses lime (same as Ambit)

**Searched:** GitHub for "PRADA PIM DRAM compiler", "PRADA processing-using-memory", "Seoul National University PIM compiler"

**Related frameworks mentioned in paper:**
- SIMDRAM [10]: Framework for bit-serial SIMD in DRAM — PRADA uses "same framework configuration"
- PIM-DRAM [29]: Bit-serial INT MUL implementation reference
- RowClone [31]: Row-copy operation that PRADA follows

Suggested search terms for future discovery:
- `PRADA ICCAD 2024 code`
- `prada pum simulator`
- `Seoul National University DRAM PIM github`
- Check author pages: Hoon Shin, Rihae Park, Jae W. Lee (SNU)

Key files to read (if repository found):
- Core compiler / command sequence generator
- Example output files for understanding format
- Test cases showing ADD, MUL implementations

## As-Built Notes

> Agent 2 fills this section after passing tests.

- Actual output format: PENDING — requires compiler implementation or manual sequence generation
- Deviations from spec: PENDING
- Test result: PENDING
- Known limitations: PENDING

---

## Implementation Strategy (for Agent 2)

**Chosen approach: Adapt lime output (option 2).**

Since no PRADA compiler exists, use lime_ambit_benchmark to generate optimized AAP/AP programs,
then translate to a PRADA-native format during compile(). This reuses lime's e-graph optimizer
and requires no new solver.

### Translation: Ambit AAP/AP → PRADA format

Define a simple PRADA instruction set with these mnemonics:

```
COPY src dst          # row-clone: dst ← src
COPY src dst1 dst2    # multi-row copy: dst1 ← src, dst2 ← src
NOT src dst           # BLSA NOT: dst ← ~src
TRA a b c             # MAJ3(a,b,c) → a,b,c all overwritten
TRA a b c dst         # MAJ3(a,b,c) → a,b,c AND dst overwritten
```

Map each Ambit instruction:
- `AAP src dest`         → `COPY src dest`
- `AAP src [A, B]`       → `COPY src A B`
- `AP [A, B, C]`         → `TRA A B C`
- `AAP [A, B, C] dest`   → `TRA A B C dest`
- `~X` args: expand using NOT before/after as needed
- DCC0 (constant 0) / DCC1 (constant 1): keep as C0/C1 rows, initialized to 0/1

**5RA note:** lime only generates MAJ3 chains; it does not produce 5RA. PRADA's 5RA (MAJ5)
is an optional optimization for arithmetic programs. The lime-based approach skips 5RA and
produces longer but correct programs using MAJ3 chains. This is acceptable for the simulator.

**Output file format:** `.prada` text file with one instruction per line, no header sections.

### Concrete output format example (fa.prada)

```
COPY C0 T0
TRA I0 I1 T0
COPY T0 T1
NOT I0 T2
NOT I1 T3
TRA T1 T2 T3 O0
TRA T0 T1 T2
COPY T2 O1
```

### Configuration Parameters (updated)

| Parameter | cfg key | Default | Description |
|-----------|---------|---------|-------------|
| `lime_bin` | `"lime_bin"` | `lime/build/lime_ambit_benchmark` | Path to lime compiler |
| `timeout`  | `"timeout"` | `120` | Per-program timeout in seconds |
