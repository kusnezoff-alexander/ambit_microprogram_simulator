#!/usr/bin/env python3
"""
Orchestrator for adding a new PIM backend to the ambit-microprogram-simulator.

Usage:
    python agents/add_backend.py --paper <url-or-path> --name <name>
    python agents/add_backend.py --name <name> --phase implement
    python agents/add_backend.py --name <name> --phase verify
    python agents/add_backend.py --name <name> --phase verify --model opus

Phases:
    research   — Agent 1: paper → backends/specs/<name>.md
    implement  — Agent 2: spec  → backends/<name>.py + js/<name>.js
    verify     — Agent 3 + Agent 2 loop (max 8 iterations)
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS_DIR = ROOT / "agents"
PROMPTS_DIR = AGENTS_DIR / "prompts"
RUNS_DIR = AGENTS_DIR / "run"

MAX_ITERATIONS = 8


# ── LLM runner ───────────────────────────────────────────────────────────────

def _find_llm_cmd() -> str:
    """Resolve LLM command from env var → config.yml → error."""
    import os
    env = os.environ.get("BACKEND_LLM_CMD")
    if env:
        return env

    config_path = AGENTS_DIR / "config.yml"
    if config_path.exists():
        for line in config_path.read_text().splitlines():
            m = re.match(r"\s*llm_cmd\s*:\s*['\"]?(.+?)['\"]?\s*$", line)
            if m:
                cmd = m.group(1).strip()
                if cmd:
                    return cmd

    return "claude --print"


def _check_llm(cmd: str) -> None:
    binary = cmd.split()[0]
    if not shutil.which(binary):
        print(
            f"\nERROR: LLM command not found: {binary!r}\n"
            f"  Set BACKEND_LLM_CMD environment variable to your LLM command, or\n"
            f"  edit agents/config.yml → llm_cmd\n"
            f"  Example: BACKEND_LLM_CMD='claude --print' python agents/add_backend.py ...",
            file=sys.stderr,
        )
        sys.exit(1)


def _run_agent(prompt_text: str, llm_cmd: str, model: str | None = None,
               allowed_tools: str | None = None) -> str:
    """Run the LLM with a rendered prompt, return its output."""
    cmd_parts = llm_cmd.split()
    if model:
        if "--model" not in cmd_parts and "-m" not in cmd_parts:
            cmd_parts += ["--model", model]
    if allowed_tools and "--allowedTools" not in cmd_parts and "--allowed-tools" not in cmd_parts:
        cmd_parts += ["--allowedTools", allowed_tools]

    result = subprocess.run(
        cmd_parts,
        input=prompt_text,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"LLM exited with code {result.returncode}")
    return ""  # output was printed to stdout by the LLM


def _render_prompt(template_path: Path, vars: dict) -> str:
    text = template_path.read_text()
    for key, val in vars.items():
        text = text.replace(f"{{{{{key}}}}}", str(val) if val is not None else "")
    # Remove {{#if ...}} ... {{/if}} blocks where var is empty
    text = re.sub(r"\{\{#if \w+\}\}.*?\{\{/if\}\}", "", text, flags=re.DOTALL)
    return text


# ── Phase: research ──────────────────────────────────────────────────────────

def phase_research(name: str, paper: str, repo: str | None, llm_cmd: str, model: str | None) -> None:
    spec_path = ROOT / "backends" / "specs" / f"{name}.md"
    if spec_path.exists():
        print(f"[research] Found existing spec at {spec_path}")
        print(f"  Delete it and re-run to regenerate, or use --phase implement to skip research.")
        return

    print(f"\n[research] Running Agent 1 for backend: {name}")
    print(f"  Paper: {paper}")
    print(f"  Repo: {repo or '(auto-discover)'}")
    print()

    prompt = _render_prompt(PROMPTS_DIR / "01_research.md", {
        "name": name,
        "paper": paper,
        "repo": repo or "",
    })

    _run_agent(prompt, llm_cmd, model=model or "claude-opus-4-5",
               allowed_tools="Read,Write,WebFetch,WebSearch")

    if not spec_path.exists():
        print(f"\n[research] ERROR: Agent 1 did not create {spec_path}", file=sys.stderr)
        sys.exit(1)

    spec_text = spec_path.read_text()

    # Always show spec for human review
    print(f"\n{'='*70}")
    print(f"[research] HUMAN REVIEW REQUIRED")
    print(f"{'='*70}")
    print(f"\nSpec written to: {spec_path}\n")
    print(spec_text)
    print(f"{'='*70}")

    # Highlight any UNKNOWNs
    unknowns = [line.strip() for line in spec_text.splitlines() if "UNKNOWN" in line]
    if unknowns:
        print(f"\n⚠  {len(unknowns)} UNKNOWN section(s) need manual fill-in:")
        for u in unknowns[:10]:
            print(f"  • {u}")
        print(f"\nEdit {spec_path} to resolve the UNKNOWNs, then re-run:")
    else:
        print(f"\nSpec looks complete (no UNKNOWNs found).")
        print(f"Review the spec above. If it looks correct, run:")

    print(f"  python agents/add_backend.py --name {name} --phase implement")


# ── Phase: implement ─────────────────────────────────────────────────────────

def phase_implement(name: str, llm_cmd: str, model: str | None, iteration: int = 0) -> None:
    spec_path = ROOT / "backends" / "specs" / f"{name}.md"
    if not spec_path.exists():
        print(f"[implement] ERROR: Spec not found at {spec_path}", file=sys.stderr)
        print(f"  Run --phase research first.", file=sys.stderr)
        sys.exit(1)

    run_dir = RUNS_DIR / name
    run_dir.mkdir(parents=True, exist_ok=True)
    history_path = run_dir / "history.md"

    history = history_path.read_text() if history_path.exists() and iteration > 0 else ""

    print(f"\n[implement] Running Agent 2 (iteration {iteration + 1}) for backend: {name}")

    prompt_vars: dict = {"name": name, "history": history}
    prompt = _render_prompt(PROMPTS_DIR / "02_implement.md", prompt_vars)

    _run_agent(prompt, llm_cmd, model=model or "claude-sonnet-4-5")


# ── Phase: verify ─────────────────────────────────────────────────────────────

def _run_verify(name: str) -> str:
    """Run programs_src.verify for the backend, return structured output."""
    result = subprocess.run(
        [sys.executable, "-m", "programs_src.verify", "all", "--backend", name],
        capture_output=True, text=True, cwd=ROOT,
    )
    return result.stdout + result.stderr


def phase_verify(name: str, llm_cmd: str, model: str | None) -> None:
    run_dir = RUNS_DIR / name
    run_dir.mkdir(parents=True, exist_ok=True)
    history_path = run_dir / "history.md"

    for iteration in range(MAX_ITERATIONS):
        print(f"\n[verify] Iteration {iteration + 1}/{MAX_ITERATIONS}")

        # Run verification
        print("[verify] Running programs_src.verify...")
        verify_out = _run_verify(name)
        print(verify_out)

        # Check if all passing
        lines = [l for l in verify_out.splitlines() if l.startswith(("PASS ", "FAIL ", "ERROR "))]
        failures = [l for l in lines if not l.startswith("PASS ")]

        if not failures:
            print(f"\n[verify] ALL TESTS PASSED after {iteration + 1} iteration(s)!")
            _phase_wrap(name)
            return

        # Run Agent 3 to diagnose
        fail_programs = list({l.split()[1] for l in failures if len(l.split()) > 1})
        fail_inputs = ""
        for l in failures:
            m = re.search(r"input=([0-9a-fx,]+)", l)
            if m:
                fail_inputs = m.group(1).replace("0x", "").replace(",", ", 0x")
                break

        print(f"\n[verify] Running Agent 3 to diagnose {len(failures)} failure(s)...")
        prompt = _render_prompt(PROMPTS_DIR / "03_verify.md", {
            "name": name,
            "verify_output": verify_out,
            "fail_program": fail_programs[0] if fail_programs else "",
            "fail_inputs": fail_inputs,
        })

        # Capture Agent 3 diagnosis (redirect output to capture it)
        with tempfile.TemporaryDirectory() as td:
            diag_path = Path(td) / "diagnosis.md"
            # Write prompt to file and run agent, capturing output
            import subprocess as sp
            cmd_parts = llm_cmd.split()
            with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as f:
                f.write(prompt)
                prompt_file = f.name
            try:
                diag_result = sp.run(
                    cmd_parts + [prompt_file],
                    capture_output=True, text=True,
                )
                diagnosis = diag_result.stdout
            finally:
                Path(prompt_file).unlink(missing_ok=True)

        print("\n[Agent 3 Diagnosis]:")
        print(diagnosis)

        # Append to history
        history_entry = textwrap.dedent(f"""
            ## Iteration {iteration + 1}

            ### Verify Output
            ```
            {verify_out.strip()}
            ```

            ### Agent 3 Diagnosis
            {diagnosis.strip()}

            ---
        """)
        with open(history_path, "a") as f:
            f.write(history_entry)

        # Run Agent 2 to fix
        print(f"\n[verify] Running Agent 2 (fix iteration {iteration + 1})...")
        phase_implement(name, llm_cmd, model, iteration=iteration + 1)

    # Budget exhausted
    print(f"\n[verify] Budget exhausted ({MAX_ITERATIONS} iterations).")
    print(f"Last verify output:")
    last_out = _run_verify(name)
    print(last_out)
    print(f"\nOptions:")
    print(f"  Rewrite implementation:  python agents/add_backend.py --name {name} --phase implement")
    print(f"  After manual edit + fresh budget:  python agents/add_backend.py --name {name} --phase verify")
    sys.exit(1)


# ── Phase: wrap (update spec as-built notes) ──────────────────────────────────

def _phase_wrap(name: str) -> None:
    print(f"\n[wrap] Tests passed. Printing commit instructions:")
    print()
    print("  git add \\")
    print(f"    backends/{name}.py \\")
    print(f"    backends/specs/{name}.md \\")
    print(f"    js/{name}.js \\")
    print("    visualize_program.html")
    print(f'  git commit -m "Add {name} PIM backend"')
    print("  git push")
    print()
    print("Note: review the staged changes before pushing.")


# ── CLI ────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Orchestrator for adding a new PIM backend",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""
            Examples:
              python agents/add_backend.py --paper https://arxiv.org/abs/... --name prada
              python agents/add_backend.py --name prada --phase implement
              python agents/add_backend.py --name prada --phase verify
        """),
    )
    parser.add_argument("--name", required=True, help="Backend name (lowercase, e.g. prada)")
    parser.add_argument("--paper", help="Paper URL or local PDF path (required for research phase)")
    parser.add_argument("--repo", help="Reference repo URL (optional; Agent 1 will try to find it)")
    parser.add_argument("--phase", choices=["research", "implement", "verify"],
                        default=None, help="Start from this phase (default: auto)")
    parser.add_argument("--model", default=None,
                        help="Override model for this run (e.g. claude-opus-4-5)")

    args = parser.parse_args()

    llm_cmd = _find_llm_cmd()
    _check_llm(llm_cmd)

    # Determine phase
    phase = args.phase
    if phase is None:
        spec_path = ROOT / "backends" / "specs" / f"{args.name}.md"
        py_path = ROOT / "backends" / f"{args.name}.py"
        if not spec_path.exists():
            phase = "research"
        elif not py_path.exists():
            phase = "implement"
        else:
            phase = "verify"

    if phase == "research":
        if not args.paper:
            print("ERROR: --paper is required for the research phase", file=sys.stderr)
            sys.exit(1)
        phase_research(args.name, args.paper, args.repo, llm_cmd, args.model)

    elif phase == "implement":
        phase_implement(args.name, llm_cmd, args.model)

    elif phase == "verify":
        phase_verify(args.name, llm_cmd, args.model)


if __name__ == "__main__":
    main()
