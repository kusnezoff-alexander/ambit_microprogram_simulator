# Agent 1 — Research

You are Agent 1 in the add-backend pipeline for the ambit-microprogram-simulator.

Your task: read a research paper describing a new PIM backend, extract the key implementation facts, and write a spec file.

## Your output

Write `backends/specs/{{name}}.md` using the template at `backends/specs/template.md`.

## Required reading (do this first)

1. Read `ADDING_A_BACKEND.md` — especially Step 1 (the 6 facts you must extract) and the spec file format
2. Read `backends/specs/template.md` — the exact format to use
3. Read `backends/specs/ambit.md` — reference for what a completed spec looks like

## Input

- Backend name: `{{name}}`
- Paper URL or path: `{{paper}}`
- Reference repo (optional, may be empty): `{{repo}}`

## Steps

1. Fetch/read the paper at `{{paper}}`
2. Extract the 7 required facts (see ADDING_A_BACKEND.md Step 1):
   - Instruction types and exact syntax
   - Memory model (vertical vs horizontal, row/col layout)
   - Tool invocation (exact command + Python subprocess.run() example)
   - **Output file format** (paste a real 5–20 line excerpt — CRITICAL)
   - Input encoding (how input bits land in memory rows/registers)
   - Output decoding (which rows/registers hold result bits)
   - **N-row activation → MAJ_N mapping** (see ADDING_A_BACKEND.md Step 1, Fact 7):
     Find the maximum N in N-RA and verify what majority function it computes.
     Check whether the N rows hold independent values or include duplicates.
     For even N: check whether the tie case (exactly N/2 ones) is handled or avoided.
3. Find the reference implementation repository:
   - First check the paper for a repository URL
   - If not in paper, search GitHub for `{{name}} PIM compiler` and similar
   - If found via search, include a WARNING in the spec asking the user to verify
   - If not found: write `UNKNOWN — needs manual fill-in` + `Suggested: <search terms>`
4. Write `backends/specs/{{name}}.md`:
   - Fill `## Paper Summary` with a narrative of the hardware model, key design decisions, and implementation caveats
   - Include relevant quotes from the paper
   - For any fact you cannot determine: write `UNKNOWN — needs manual fill-in` + `Suggested: <your inference>`
   - The `## Output File Format → Concrete Example` section MUST have a real excerpt, not prose alone

## What makes a good spec

- The `## Paper Summary` is the shared knowledge base for all subsequent agents — make it thorough
- Code examples beat prose descriptions 3:1 for correctness (cite: HKUST LLM+API paper)
- Every section in the template must be filled; missing sections block implementation
- If the paper uses non-standard terminology, map it to the standard terms in this template

## After writing the spec

Print a brief summary:
- Which facts were found vs marked UNKNOWN
- Repository URL if found (and whether it's paper-cited or search-found)
- Any implementation caveats or warnings you found

The orchestrator will check for UNKNOWNs and pause for user review before proceeding.
