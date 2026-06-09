# Backend Spec: <Name>

> This file is written by Agent 1 (research) and read by Agents 2 and 3.
> Fill every section completely before running `--phase implement`.
> Write `UNKNOWN — needs manual fill-in` + `Suggested: <inference>` for anything undetermined.

## One-Line Summary

<one sentence for retrieval: hardware technology, operation primitive, optimization tool>

## Paper Summary

<Agent 1 writes this section. Include:
- Hardware model: what the physical memory array looks like, what the primitive operations are
- Key design decisions from the paper: why this approach was chosen over alternatives
- Implementation caveats: anything tricky found in the reference code
- Relevant quotes from the paper
- Any gotchas (e.g. bit ordering, endianness, row indexing conventions)

This section is the shared knowledge base for all subsequent agents.>

## Hardware Model

- Memory type: <DRAM / ReRAM / SRAM / Flash / ...>
- Array organization: <rows × cols, vertical or horizontal data layout>
- Primitive operation: <NOR2 / MAJ3 / AND / ...>
- Layout: <vertical (rows = bit positions) or horizontal (columns = bit positions)>
- SIMD: <how many bits are computed in parallel per instruction>

## Tool Invocation

Compiler binary: `<tool_name>`
Install / build: `<build command or "included as submodule at <path>">`

### Example

```python
result = subprocess.run(
    ['tool_binary', '--flag', 'value', str(input_path)],
    capture_output=True, text=True, timeout=120,
)
# result.stdout contains the compiled program text
```

## Output File Format

> CRITICAL: This is the contract between Python compile() and JavaScript parseProgram().
> Paste an actual 5–20 line excerpt from a real output file. Do NOT describe it in prose only.

Extension: `.<ext>`

### Concrete Example

```
<PASTE A REAL OUTPUT FILE EXCERPT HERE — 5 to 20 lines>
```

### Format Description

<Describe the format precisely: what each line means, what the fields are,
how instruction types are encoded, how metadata is stored.>

## Execution Semantics

> One subsection per instruction type. Each must have: syntax, effect, concrete example.

### <InstructionType1>

Syntax: `<exact syntax>`
Effect: `<what it does to registers / memory rows>`
Example:
```
INSTR arg1 arg2    # state before: arg1=0b1010, arg2=0b1100
                   # state after:  result=0b0101
```

### <InstructionType2>

...

## Input Encoding

How input bits are loaded into the memory array before execution:

```
# Example for a 2-input 4-bit program (add4, a=5=0b0101, b=3=0b0011):
# Row 0: bit 0 of a = 1
# Row 1: bit 1 of a = 0
# Row 2: bit 2 of a = 1
# Row 3: bit 3 of a = 0
# Row 4: bit 0 of b = 1
# Row 5: bit 1 of b = 1
# Row 6: bit 2 of b = 0
# Row 7: bit 3 of b = 0
```

Bit ordering: <LSB-first (row 0 = bit 0) or MSB-first>
Input register naming: <I0, I1, ... or cell[0], cell[1], ... or other>

## Output Decoding

Where result bits live after execution:

```
# Example for add4 (5-bit result):
# O0 = result bit 0 (LSB) at row/register X
# O1 = result bit 1 at row/register Y
# ...
```

## Configuration Parameters

| Parameter | CLI flag | Default | Description |
|-----------|----------|---------|-------------|
| `tool_binary` | `--tool-bin` | `tool` | Path to compiler binary |
| | | | |

## Reference Repository

URL: UNKNOWN — needs manual fill-in
Suggested: search GitHub for `<backend name> PIM compiler`

Key files to read:
- `<path/to/main_compiler.py>` — core compilation logic
- `<path/to/example_output.txt>` — real output file to understand format

## As-Built Notes

> Agent 2 fills this section after passing tests.

- Actual output format: <paste a real 5-line excerpt from a verified program>
- Deviations from spec: <anything that differed from the paper>
- Test result: `PASS <program> <n>/<total>` for fa, add4, sub4 (minimum required)
- Known limitations: <any programs that fail or are unsupported>
