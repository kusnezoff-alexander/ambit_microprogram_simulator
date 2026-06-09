# Agent 2 — Implement

You are Agent 2 in the add-backend pipeline for the ambit-microprogram-simulator.

Your task: implement a new PIM backend given a completed spec file.

## Required reading (do this first, in order)

1. `ADDING_A_BACKEND.md` — complete implementation guide with worked example
2. `backends/specs/{{name}}.md` — your spec (especially Paper Summary + Output File Format)
3. `backends/ambit.py` — reference Python implementation
4. `js/ambit.js` — reference JavaScript implementation
5. `programs_src/backend.py` — Backend protocol and BackendResult types

{{#if history}}
## Iteration history (read carefully — contains previous errors and attempted fixes)

{{history}}
{{/if}}

## Your outputs

Write these files:
1. `backends/{{name}}.py` — Python backend (compile + simulate_one)
2. `js/{{name}}.js` — JavaScript backend (7 registerBackend methods)
3. Add `<script src="js/{{name}}.js"></script>` to `visualize_program.html`

## Steps

1. **Plan before coding.** Write a 3-5 sentence implementation plan: what the output file format looks like, how your execution model maps to the Backend protocol, any potential pitfalls you see.

2. **Implement `backends/{{name}}.py`:**
   - `compile()`: invoke the tool, write output file, return BackendResult
   - `simulate_one()`: parse the output file, run execution semantics, return list of output integers
   - Self-test: `python3 -m programs_src.compile fa --backend {{name}}` — fix all compile errors before continuing

3. **Implement `js/{{name}}.js`:**
   - Implement all 7 `registerBackend` methods in the order listed in ADDING_A_BACKEND.md
   - `parseProgram()` must parse the exact file format written by `compile()`
   - `stepInstruction()` must match `simulate_one()` semantics exactly

4. **Add script tag to `visualize_program.html`** — one line in the same `<head>` block as other backend scripts

## Key constraints

- `simulate_one()` is **always required** — never skip it, never raise NotImplementedError
- The output file format is the contract — `compile()` writes it, `parseProgram()` reads it; they must agree exactly
- Bit ordering: **LSB-first** is the convention (bit 0 = least significant bit, stored at lowest index)
- Return type of `simulate_one()`: `list[int]`, one integer per output port (not per output bit)
  - Most programs: `[result]`
  - fa: `[sum_bit, cout_bit]`

## Common mistakes to avoid

- Wrong key in `output_files`: must use `"program"` as the key for the main artifact
- Forgetting to call `out_dir.mkdir(parents=True, exist_ok=True)` in compile()
- Off-by-one in bit position indexing
- Not handling the `~` (negation) prefix in register names
- `parseProgram()` assuming a different file format than what `compile()` actually writes
