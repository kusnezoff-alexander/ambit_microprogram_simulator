/**
 * JavaScript backend cross-validator.
 * Uses Python simulate_one() as oracle; compares against JS reconstructOutput().
 *
 * Usage:
 *   node agents/test_js_backend.mjs --backend ambit
 *   node agents/test_js_backend.mjs --backend prada --program add4
 *   node agents/test_js_backend.mjs --backend prada --trace --program add4
 *
 * Requires: node ≥ 18 (for --input-type module or .mjs), python3 in PATH
 */

import { execSync, spawnSync } from 'child_process';
import { readFileSync, existsSync } from 'fs';
import { resolve, dirname } from 'path';
import { fileURLToPath } from 'url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(__dirname, '..');

// ── CLI parsing ───────────────────────────────────────────────────────────────

const args = process.argv.slice(2);
const getFlag = (flag, defaultVal = null) => {
    const i = args.indexOf(flag);
    return i !== -1 && i + 1 < args.length ? args[i + 1] : defaultVal;
};
const hasFlag = (flag) => args.includes(flag);

const backendName = getFlag('--backend');
const programFilter = getFlag('--program');
const traceMode = hasFlag('--trace');
const programsDir = getFlag('--programs-dir', `${ROOT}/programs_${backendName}`);

if (!backendName) {
    console.error('Usage: node test_js_backend.mjs --backend <name> [--program <name>] [--trace]');
    process.exit(1);
}

// ── Load backend JS ───────────────────────────────────────────────────────────

// We need to load core.js (for registerBackend) and the backend JS
// Since these are not ES modules, we eval them in a controlled environment

let backends = {};
function registerBackend(b) { backends[b.name] = b; }
global.registerBackend = registerBackend;

const coreJs = readFileSync(`${ROOT}/js/core.js`, 'utf8');
const backendJs = readFileSync(`${ROOT}/js/${backendName}.js`, 'utf8');

try {
    // core.js may define registerBackend differently; use our stub
    eval(backendJs);
} catch (e) {
    console.error(`Failed to load js/${backendName}.js:`, e.message);
    process.exit(1);
}

const backend = backends[backendName];
if (!backend) {
    const found = Object.keys(backends).join(', ') || '(none)';
    console.error(`Backend ${backendName} not found in js/${backendName}.js. Found: ${found}`);
    process.exit(1);
}

// ── Python oracle ─────────────────────────────────────────────────────────────

function pythonSimulate(programName, inputValues) {
    const inputStr = JSON.stringify(inputValues);
    const script = `
import json, sys, tempfile, pathlib
sys.path.insert(0, '${ROOT}')
from backends import get_backend
from programs_src.catalog import PROGRAMS
spec = PROGRAMS[${JSON.stringify(programName)}]
b = get_backend(${JSON.stringify(backendName)})
with tempfile.TemporaryDirectory() as td:
    r = b.compile(spec, pathlib.Path(td), {})
    out = b.simulate_one(r, ${inputStr})
    print(json.dumps(out))
`;
    const result = spawnSync('python3', ['-c', script], { cwd: ROOT, encoding: 'utf8' });
    if (result.status !== 0) {
        throw new Error(`Python oracle failed:\n${result.stderr}`);
    }
    return JSON.parse(result.stdout.trim());
}

function getCompiledPath(programName) {
    // Try common file extensions
    for (const ext of ['.txt', '.json', '.out']) {
        const p = `${programsDir}/${programName}${ext}`;
        if (existsSync(p)) return p;
    }
    // Also try JSON with row size prefix (ReRAM convention)
    const files = (() => {
        try { return require('fs').readdirSync(programsDir); } catch { return []; }
    })();
    for (const f of files) {
        if (f.includes(programName)) return `${programsDir}/${f}`;
    }
    return null;
}

// ── Test cases ────────────────────────────────────────────────────────────────

function getPrograms() {
    const script = `
import sys, json
sys.path.insert(0, '${ROOT}')
from programs_src.catalog import PROGRAMS
print(json.dumps([
    {"name": name, "input_ports": [{"name": p.name, "bits": p.bits} for p in spec.input_ports],
     "output_ports": [{"name": p.name, "bits": p.bits} for p in spec.output_ports]}
    for name, spec in PROGRAMS.items()
]))
`;
    const r = spawnSync('python3', ['-c', script], { cwd: ROOT, encoding: 'utf8' });
    return JSON.parse(r.stdout.trim());
}

function cornerInputs(inputPorts) {
    const maxv = inputPorts.map(p => (1 << p.bits) - 1);
    return [
        maxv.map(() => 0),
        maxv.slice(),
        maxv.map(() => 1),
        maxv.map(m => Math.max(0, m - 1)),
        maxv.map(m => 0x55555555 & m),
        maxv.map(m => 0xAAAAAAAA & m),
        maxv.map(m => Math.floor(m / 2)),
        maxv.map((m, i) => i === 0 ? m : 0),
    ];
}

function randomInputs(inputPorts, count, seed = 42) {
    // Simple LCG for reproducibility
    let s = seed;
    const rand = (max) => { s = (s * 1664525 + 1013904223) & 0x7fffffff; return s % (max + 1); };
    return Array.from({ length: count }, () => inputPorts.map(p => rand((1 << p.bits) - 1)));
}

// ── Main test loop ────────────────────────────────────────────────────────────

const programs = getPrograms().filter(p => !programFilter || p.name === programFilter);
let totalPass = 0, totalFail = 0;

for (const prog of programs) {
    // Find compiled program file
    const compiledPath = getCompiledPath(prog.name);
    if (!compiledPath) {
        // Try to compile on the fly
        const compResult = spawnSync('python3', ['-m', 'programs_src.compile', prog.name,
                                                  '--backend', backendName,
                                                  '--out-dir', programsDir],
                                     { cwd: ROOT, encoding: 'utf8' });
        const path2 = getCompiledPath(prog.name);
        if (!path2) {
            console.log(`SKIP ${prog.name} (no compiled program found)`);
            continue;
        }
    }

    const programText = readFileSync(getCompiledPath(prog.name) || compiledPath, 'utf8');
    let parsedProgram;
    try {
        parsedProgram = backend.parseProgram(programText);
    } catch (e) {
        console.log(`ERROR ${prog.name} parse_error: ${e.message}`);
        totalFail++;
        continue;
    }

    const cfg = { bitwidth: prog.input_ports[0]?.bits ?? 1 };
    const tests = [...cornerInputs(prog.input_ports), ...randomInputs(prog.input_ports, 8)];

    let pass = 0, fail = 0;
    for (const inputs of tests) {
        // Python oracle
        let expected;
        try {
            expected = pythonSimulate(prog.name, inputs);
        } catch (e) {
            console.log(`ERROR ${prog.name} oracle_error: ${e.message}`);
            break;
        }

        // JS simulation
        const inputBitArrays = inputs.map((val, i) => {
            const bits = prog.input_ports[i].bits;
            return Array.from({ length: bits }, (_, b) => (val >> b) & 1);
        });

        let registers;
        try {
            registers = backend.initRegisters(parsedProgram, inputBitArrays, cfg);
        } catch (e) {
            console.log(`ERROR ${prog.name} init_error: ${e.message}`);
            fail++;
            break;
        }

        const instrList = parsedProgram.instructions ?? parsedProgram;
        let stepIdx = 0;
        try {
            for (const instr of instrList) {
                if (traceMode) {
                    console.log(`  TRACE step=${stepIdx} instr=${JSON.stringify(instr)}`);
                    console.log(`    before: ${JSON.stringify(registers)}`);
                }
                backend.stepInstruction(instr, registers, cfg);
                if (traceMode) {
                    console.log(`    after:  ${JSON.stringify(registers)}`);
                }
                stepIdx++;
            }
        } catch (e) {
            console.log(`ERROR ${prog.name} step_error at step ${stepIdx}: ${e.message}`);
            fail++;
            continue;
        }

        let got;
        try {
            got = backend.reconstructOutput(registers, parsedProgram, cfg);
        } catch (e) {
            console.log(`ERROR ${prog.name} reconstruct_error: ${e.message}`);
            fail++;
            continue;
        }

        if (JSON.stringify(got) === JSON.stringify(expected)) {
            pass++;
        } else {
            fail++;
            const fmtHex = (arr) => arr.map(v => '0x' + v.toString(16)).join(',');
            console.log(`FAIL ${prog.name} input=${fmtHex(inputs)} expected=${fmtHex(expected)} got=${fmtHex(got)}`);
            if (fail >= 3) break;
        }
    }

    if (fail === 0) {
        console.log(`PASS ${prog.name} ${pass}/${tests.length}`);
        totalPass++;
    } else {
        totalFail++;
    }
}

console.log(`\nTotal: ${totalPass} pass, ${totalFail} fail`);
if (totalFail > 0) process.exit(1);
