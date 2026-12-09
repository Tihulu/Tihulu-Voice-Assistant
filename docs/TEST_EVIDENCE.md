# Core and voice candidate: executed tests

Isolated CPython 3.12.7, Pyodide 0.27.7 (Emscripten). The four unmodified baseline files were loaded first; migrated modules and new tests were run separately from the source archive. Ordinary cases used unittest TestResult; async assertions and lifecycle ran on the existing browser event loop. No native program, device or model was invoked.

| Group | Passed | Failed/errors | Not run |
| --- | ---: | ---: | ---: |
| Original M1 and contracts | 21 + 8 | 0 | 0 |
| Migrated M1 and contracts | 21 + 8 | 0 | 0 |
| Jan adapter | 4 | 0 | 1 |
| Session, synthetic audio and local choices | 5 | 0 | 0 |

Candidate total: 38 passed of 39; JanTests.test_fixture_chat_over_loopback requires a native TCP socket and was not run in WASM. All 13 Python source/test files compiled. Do not sum the original and migrated baseline groups. The source archive SHA-256 is 7c958c2e4263dc9d535591ce488b6197a9a9bc1c04f269808e21fbcabe3c8da3. Its 21 file payloads matched the add-only patch exactly. This branch adds the evidence document and updates the status. Standard unittest discovery on the Ubuntu CI runner, real Jan, mic, output, COSMIC and clean-system install/rollback remain unverified.

## Stack evidence (engineering record)

- Core suite growth: 29 original → 39 core → 64 (native controls + cancellation) → 85
  (policy core) → 97 (market core and settings) tests per interpreter, all green on
  Python 3.10 and 3.12 in GitHub CI.
- Native GTK suite: 11 (desktop controls) → 17 (profiles) → 22 (market) → 31 (discovery,
  preview, storage) → 38 (download flow) cases, all green under Xvfb/D-Bus.
- Package job: wheel content verified (19 entries; every shipped module, LICENSE, entry
  point and desktop metadata), installed into a clean venv, suite 97/97 against the
  installed artefact, imports and console script verified.
- Repository hygiene: 30 tracked `__pycache__/*.pyc` files were removed and a `.gitignore`
  now keeps build artefacts out.

These are fixture-level results. Physical acceptance, real transport and clean-machine
installation remain open; see `docs/NATIVE_ACCEPTANCE.md` and `docs/RELEASE.md`.

## Current stack (main at 29cc369, the PR #19 merge commit)

| Group | Passed | Failed/errors | Not run |
| --- | ---: | ---: | ---: |
| Core suite on `main` | 122 | 0 | 0 |
| Native GTK suite on `main` | 59 | 0 | 0 |
| PR #19 CI `test (3.10)` | green | 0 | 0 |
| PR #19 CI `test (3.12)` | green | 0 | 0 |
| PR #19 CI `gtk` | green | 0 | 0 |

Local recipe: `xvfb-run -a /usr/bin/python3` with `PYTHONPATH=src` (the system interpreter
carries PyGObject and GTK 4; the anaconda interpreter does not), default and `C` locales;
the `tr_TR` locale was unavailable on the verification machine. Real Jan, microphone,
output, COSMIC/Wayland integration and a clean-system install or rollback remain
unverified HOLD gates.

This section supersedes the historical candidate matrix below for the current stack; the
original evidence is kept unchanged.

## Current stack (after the full landing, main at 939a567)

| Group | Passed | Failed/errors | Not run |
| --- | ---: | ---: | ---: |
| Core suite on `main` | 356 | 0 | 0 |
| Native GTK suite on `main` | 602 | 0 | 0 |
| CI: test (3.10), test (3.12), gtk, triggers, package | green | 0 | 0 |

Local recipe: `xvfb-run -a /usr/bin/python3` with `PYTHONPATH=src` (the system
interpreter carries PyGObject and GTK 4; the anaconda interpreter does not), default
and `C` locales. Real Jan, microphone, output, COSMIC/Wayland integration and a
clean-system install or rollback remain unverified HOLD gates.

This section supersedes the earlier matrices for the current stack; the historical
evidence is kept unchanged.

## Release record, 9 December 2026 (feat/review-folder-fits-input)

`tools/release_record.py` prints what this state ships as checkable JSON; the
evidence is stated by the caller, never claimed by the tool. Measured now:

- 67 shipped modules under `src/tihulu_jarvis`, each with its SHA-256; tree
  digest `476cead79bb0b8d7…` (the full manifest prints in full).
- Root suite: all green on this host (Python 3.13); skips are the existing
  optional-runtime cases. Native GTK suite remains CI-measured under
  Xvfb — this host cannot import GTK 4.
- New since the previous entry, all host-measured in the root suite: the orbit
  reduction hardening and its two regressions, the usage quiet-claim measured
  in a fresh interpreter, the Paper Studio draft assembly and citation
  assistant (including AAS/ApJ formats), the Engine Foundry, Observatory
  six-stage chain (parse, reduce, visualize, evidence with digest-linked
  handoffs), the workshop tool contract with the yardmaster entry, the
  remote-compute job contract and adapter vocabulary, the yardmaster and
  Blender bridges, the criteria linter, and this record tool.
- Still open, stated rather than implied: installed first use, physical
  keyboard/microphone, OS-backed input seats, archive and HPC network access,
  writer-side attachment (deliberately closed scenario).

## Preserved experimental Rust increment, 9 December 2026

The owner's `experiment/bind-selected-measurement-job` branch (its own
worktree, untouched) carries two increments — binding selected measurement
dispatch to the reserved job and reviewed digest, and cancelling one fixed
paper attempt without stopping its Session — all Rust. Measured in that
worktree with the local toolchain (cargo 1.96.0):

- `jarvis_core` unit tests: 90 passed; `acp_framing` 7, `acp_json_guard` 6,
  `acp_stdio` 10 — all green.

This successor line is the Python-packaged review line and does not carry the
Rust core; the increment stays preserved and verified on its own branch. The
decision to land it here is the owner's — recorded, not assumed.
