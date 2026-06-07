#!/usr/bin/env bash
# Build all submodule dependencies and compile every program for every backend.
#
# Usage:
#   ./build_microprograms.sh              # build everything
#   ./build_microprograms.sh --skip-ambit # skip Ambit/DRAM backend
#   ./build_microprograms.sh --skip-reram # skip ReRAM/MAGIC backend
#   ./build_microprograms.sh --force      # rebuild even if binaries exist
#
# Requirements: cmake ≥ 3.19, cargo/rustc, gcc, python3, make

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

SKIP_AMBIT=0
SKIP_RERAM=0
FORCE=0
AMBIT_OUT="$SCRIPT_DIR/programs"
RERAM_OUT="$SCRIPT_DIR/programs_reram"
TIMEOUT=120
while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-ambit)  SKIP_AMBIT=1 ;;
    --skip-reram)  SKIP_RERAM=1 ;;
    --force)       FORCE=1 ;;
    --ambit-out)   AMBIT_OUT="$2"; shift ;;
    --reram-out)   RERAM_OUT="$2"; shift ;;
    --timeout)     TIMEOUT="$2"; shift ;;
  esac
  shift
done

JOBS=$(nproc 2>/dev/null || echo 4)

# ── colour helpers ─────────────────────────────────────────────────────────────
info()  { printf '\033[1;34m==> %s\033[0m\n' "$*"; }
ok()    { printf '\033[1;32m    ✓ %s\033[0m\n' "$*"; }
warn()  { printf '\033[1;33m    ! %s\033[0m\n' "$*"; }
die()   { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

# ── 0. check required tools ───────────────────────────────────────────────────
info "Checking required tools"
for tool in cmake cargo make python3 gcc; do
  command -v "$tool" &>/dev/null || die "$tool not found — please install it"
  ok "$tool $(${tool} --version 2>&1 | head -1)"
done

# ── 1. initialise submodules ───────────────────────────────────────────────────
info "Initialising submodules"
git submodule update --init --recursive
ok "submodules ready"

# ── 2. build ABC ──────────────────────────────────────────────────────────────
ABC_BIN="$SCRIPT_DIR/abc/abc"

if [[ "$SKIP_RERAM" -eq 0 ]]; then
  info "Building ABC"
  if [[ -f "$ABC_BIN" && "$FORCE" -eq 0 ]]; then
    ok "abc binary already exists — skipping (use --force to rebuild)"
  else
    make -C "$SCRIPT_DIR/abc" -j"$JOBS" ABC_USE_NO_READLINE=1 \
      2>&1 | grep -v '^make\[' || die "ABC build failed"
    [[ -f "$ABC_BIN" ]] || die "ABC build finished but binary not found"
    ok "abc built → $ABC_BIN"
  fi
fi

# ── 3. build lime (lime_ambit_benchmark) ──────────────────────────────────────
LIME_BIN="$SCRIPT_DIR/lime/build/lime_ambit_benchmark"

if [[ "$SKIP_AMBIT" -eq 0 ]]; then
  info "Building lime"
  if [[ -f "$LIME_BIN" && "$FORCE" -eq 0 ]]; then
    ok "lime_ambit_benchmark already exists — skipping (use --force to rebuild)"
  else
    mkdir -p "$SCRIPT_DIR/lime/build"
    cmake -S "$SCRIPT_DIR/lime" -B "$SCRIPT_DIR/lime/build" \
          -DCMAKE_BUILD_TYPE=Release \
          -DCMAKE_EXPORT_COMPILE_COMMANDS=OFF \
          2>&1 | tail -5
    cmake --build "$SCRIPT_DIR/lime/build" \
          --target lime_ambit_benchmark \
          --parallel "$JOBS" \
          2>&1 | tail -10
    [[ -f "$LIME_BIN" ]] || die "lime build finished but binary not found"
    ok "lime_ambit_benchmark built → $LIME_BIN"
  fi
fi

# ── 4. compile programs ───────────────────────────────────────────────────────
compile() {
  python3 -m programs_src.compile all \
    --backend "$1" \
    --lime-bin   "$LIME_BIN" \
    --abc-bin    "$ABC_BIN" \
    --simpler-dir "$SCRIPT_DIR/simpler_magic" \
    --ambit-out  "$AMBIT_OUT" \
    --reram-out  "$RERAM_OUT" \
    --timeout    "$TIMEOUT" \
    "${@:2}"
}

if [[ "$SKIP_AMBIT" -eq 0 ]]; then
  info "Compiling programs → Ambit (DRAM)"
  compile ambit
  ok "Ambit programs written to programs/"
fi

if [[ "$SKIP_RERAM" -eq 0 ]]; then
  info "Compiling programs → ReRAM/MAGIC"
  compile reram --row-size 32 64 128 256
  ok "ReRAM programs written to programs_reram/"
fi

info "Done"
