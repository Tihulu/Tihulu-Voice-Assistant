# Learnings

Format: **symptom → possible cause → diagnostic method → validation criterion.**
Short summaries, never transcripts. Project-specific, not universal
prescriptions. A learning is added with the change it came from, and stays
only while its criterion holds.

--------------------------------------------------------------------------------

## L-01 An internal TypeError from a numeric reduction, only in the full suite

- **Symptom:** the orbit engine's `max()` reduction raised
  `TypeError: float() argument must be... '_NoValueType'` in the full test
  suite; the same tests passed when their module ran alone.
- **Possible cause:** a numeric backend re-initialized in the same process
  (a second numpy instance) leaves arrays and sentinels from the other
  initialization, and the reduction's no-value conversion fails.
- **Diagnostic:** warnings hook on the "NumPy module was reloaded" message,
  plus a passthrough spy on the reduce call, showed the failing array was a
  normal float64 (257, 2) — the defect was the sentinel conversion, not the
  data.
- **Validation criterion:** the full root suite passes on this host with
  `PYTHONPATH=src python3 -m unittest discover -s tests`, and two regressions
  (unreviewable grid, refused reduction) hold; the reduction now carries an
  explicit `initial` so no sentinel conversion is attempted.

## L-02 A quiet-usage test failed on a busy host

- **Symptom:** `test_this_process_is_quiet` asserted ≤ 4 threads; the suite
  reported 8.
- **Possible cause:** the shared test process had loaded a numeric backend
  whose worker threads were measured instead of the module under test.
- **Diagnostic:** the claim is about a process that imports only the usage
  module; the measurement belongs in a fresh interpreter.
- **Validation criterion:** the claim is measured in a subprocess that imports
  only `tihulu_jarvis.usage`, and the assertion still holds there.

## L-03 GTK tests cannot be collected on this host

- **Symptom:** `unittest discover -s tests/gtk` fails with
  `Namespace Gtk not available`.
- **Possible cause:** this host lacks the GTK 4 PyGObject typelib.
- **Diagnostic:** `python3 -c "from gi.repository import Gtk"` raises before
  any test runs.
- **Validation criterion:** the coverage map records GTK modules as
  CI-measured, and GTK-side tests skip (never fail) here
  (`tests/gtk/test_manuscript_draft.py`, `tests/gtk/test_fits_review.py`).

## L-04 A module reached only through a GTK adapter had no direct test

- **Symptom:** `temperature_table` was covered only by GTK tests, so nothing
  measured it on this host.
- **Possible cause:** the module imports Gtk at import time, so a root-suite
  import fails.
- **Diagnostic:** importing the module under a recording Gtk stand-in in
  `sys.modules` succeeds and its own logic (row stability, column wiring,
  scroll policy) is measurable.
- **Validation criterion:** `tests/test_temperature_table.py` passes in the
  root suite against the documented stub, while the real adapter stays
  CI-measured.

## L-05 Optional-dependency tests must not re-initialize a backend

- **Symptom:** tests that patch `sys.modules` with `None` to simulate a
  missing dependency must not trigger a second import of the backend.
- **Possible cause:** `patch.dict(sys.modules, {name: None})` raises
  ImportError for the patched name and leaves the None entry in place, so a
  later import of the same name re-initializes the module.
- **Diagnostic:** measured in-process: a None entry survives a failed import;
  the entry is never removed by the attempt.
- **Validation criterion:** optional-runtime tests keep using the None-entry
  pattern (which does not reload), and any test that needs a real import runs
  in its own process.

## L-06 A submission is not an acceptance

- **Symptom:** remote work could be counted as done because it was sent.
- **Possible cause:** conflating "requested" with "accepted".
- **Diagnostic:** the job contract distinguishes `UNCERTAIN` from `ACCEPTED`;
  only an acceptance receipt settles a submission.
- **Validation criterion:** `hpc_job` tests assert an uncertain record never
  advances, and `uncertain(...)` lists the unresolved submissions separately.

## L-07 Autonomy-by-default is a boundary violation, not a feature

- **Symptom:** an evaluated upstream product approves app writes and merges
  without waiting, and treats inter-Bot requests as the owner's permission.
- **Possible cause:** a consumer-product default that assumes one person and
  one machine.
- **Diagnostic:** read from the repository's own architecture and sandbox
  documents, not the marketing page.
- **Validation criterion:** the upstream ledger in `mcp_registry` keeps the
  rejected record with its reason; our tool contract still requires a live
  per-operation grant for every call, including reads and local tools.

## L-08 A criterion made of adjectives is not a criterion

- **Symptom:** acceptance lines like "cinematic", "premium", "AAA" cannot be
  checked.
- **Possible cause:** a mood word used where an observation belongs.
- **Diagnostic:** the borrowed linter (`quality_criteria`) requires what is
  observable, a place or size, and the evidence that proves it.
- **Validation criterion:** `tests/test_quality_criteria.py` fails
  adjective-only criteria and passes evidence-bearing ones, including a mood
  word that rides along with evidence.