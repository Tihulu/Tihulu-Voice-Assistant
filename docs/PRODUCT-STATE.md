# Product state — 9 December 2026, `feat/review-folder-fits-input`

One answer for the next reader (or model): what this product is, what is
measured, what is still gated. Nothing here is a claim without the evidence
named next to it.

## What the product is

Tihulu-Jarvis: a local-first, chat-centred workspace — conversation and voice,
project records, a measurement engine, simulation, analysis, Paper Studio, a
local Market, accessibility and a GTK desktop adapter. FITS image statistics
are one measurement path inside layer 3, not the product.

## The twelve layers, as measured

| Layer | State | Evidence / note |
|---|---|---|
| 1 — Conversation and voice | VAR | root suite; physical mic/keyboard open (owner gate) |
| 2 — Project and session | VAR | root suite |
| 3 — Measurement engine | VAR | temperature (39/39 heritage), FITS, selected CSV |
| 4 — Simulation | VAR | orbit engine: two independent oracles, convergence holds |
| 5 — Repetition and explanation | VAR | analysis controller/export/intent |
| 6 — Paper Studio | PARTIAL → working | draft assembly + citation assistant (bib load, scan, match, 5 formats, insertion proposals); GTK wiring CI-measured |
| 7 — Writer-side attachment | deliberately CLOSED | contract specified; owner decision pending (4 closed-scenario tests hold) |
| 8 — Engine Foundry | CONTRACT LANDED | `engine_contract`: pins, no execution verb; market cards render the pins |
| 9 — Market | PARTIAL | lifecycle state machine; truthful engine cards from pins |
| 10 — Observatory and Data Lab | CHAIN CLOSED | six-stage plan; parse/reduce/visualize/evidence with digest-linked handoffs; `query` needs the owner's network gate |
| 11 — Compute SSH/HPC | CONTRACT + ADAPTER | job contract (submission is not acceptance) + adapter vocabulary; host adapters need the owner's enrollment gate |
| 12 — Agent Workshop | CONTRACT + 2 BRIDGES | tool registry (discovery grants nothing), yardmaster registry+bridge, Blender registry+bridge; workshop UX open |

## Measured now, on this host

- Root suite: all green (Python 3.13); skips are the optional-runtime cases.
- Rust increment (preserved experiment branch, own worktree): 90 + 7 + 6 + 10
  green under cargo 1.96.0.
- `tools/release_record.py`: 67 shipped modules with digests; tree digest
  `476cead79bb0b8d7…` at this commit's parent state.
- GTK 4 is not importable on this host: GTK tests are CI-measured and skip
  here; the coverage map says so per module.

## Still gated by the owner (stated, not implied)

1. Installed first use (install permission).
2. Physical microphone and keyboard sessions; OS-backed isolated seats for
   independent cursor/keyboard claims.
3. COSMIC/Wayland physical acceptance.
4. Archive (observatory) and HPC network/enrollment access.
5. Writer-side attachment: the owner's yes/no.
6. Landing the preserved Rust increment on this line.
7. Running the yardmaster / Blender bridges (both prepared, neither executed).

## Where the next work is

1. Owner-gated units above, in the roadmap's order (G1 desktop/voice, G6
   writer, G10 install, G5 market, G7/G8 observatory/HPC).
2. The Workshop UX and the multi-agent coordination on top of the tool
   contract.
3. Upstream adoptions prepared and pinned, awaiting their bridges: Trail-Code
   (workshop agent context), the Blender skill family (animation layer),
   yardmaster (mission control view).