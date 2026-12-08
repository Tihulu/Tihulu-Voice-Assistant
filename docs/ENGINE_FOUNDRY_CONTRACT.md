# Engine Foundry contract (layer 8) — catalog and pin, never run

Status: **first contract unit landed** (`engine_contract` + 10 tests). The
registry catalogs the packaged engines and pins their descriptors. It exposes
no run, execute, apply or invoke entry point — asserted by test — because
execution stays inside each engine module and no second execution authority
may grow in the product.

## What the registry says

| Engine id | Version pin | Layers | Inputs | Evidence a run must return |
|---|---|---|---|---|
| `orbit-test-particles` | `orbit_engine@packaged` | 4 (simulation) | normalized model JSON | coarse-vs-fine position difference, RHS evaluation counts, scipy and numpy versions, fine samples |
| `temperature-series` | `temperature_engine@packaged` | 3 (measurement) | selected CSV | verified series, parity rows, row count |

## Rules the registry enforces (all tested)

1. An engine is added by an explicit pinned entry, never by discovery or import
   scanning.
2. A descriptor must state `host_io` as a real boolean; `True` is refused —
   a packaged engine performs no host or network I/O.
3. Empty identity fields, empty layer/input/evidence lists, or non-string
   entries are refused with named reasons.
4. An unknown engine id is refused as `engine_not_registered`.
5. Each record's pin is the SHA-256 of the descriptor's canonical JSON; any
   descriptor change moves the pin.
6. The public surface contains no execution verb (run/execute/apply/invoke/
   call) — checked by name, so a future execution path in this module fails
   the suite.

## What this buys the next units

- The Market (layer 9) can render truthful engine cards from the registry:
  pin, evidence expectations, and the honest "measured in CI" state — instead
  of marketing text.
- New engines (Appendix B candidates: REBOUND, WarpX, Smilei, Phantom, MESA,
  …) enter as pinned descriptors plus their own module tests; the registry
  never runs them, so a broken candidate cannot masquerade as a working one.
- Gate G5 (engines and market) consumes the pins as its acceptance evidence.

## Deliberately not in this unit

- No executor, scheduler or subprocess wrapper (the roadmap puts those in the
  engine modules and HPC layer 11, each with their own contract).
- No catalog network discovery (`catalog_fetch` owns that boundary already).
- No engine code was touched: `orbit_engine` and `temperature_engine` keep
  their own measured contracts (703 root tests still pass unchanged).