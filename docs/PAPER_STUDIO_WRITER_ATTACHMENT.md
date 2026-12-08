# Paper Studio — writer-side attachment contract

Status: **contract only, not implemented.** The closed scenario is asserted by
`tests/test_paper_studio_contract.py` (4 tests): the manuscript surface today
is a read-only, session-local preview with no write authority and no
writer-attachment wiring. This document is the specification the attachment
layer must satisfy before any of it is built; it grants nothing by itself.

## What exists and stays (measured)

- `manuscript_preview` produces exact proposed bytes with digests, a diff and a
  lineage, and raises `Hold` for any evidence that does not re-verify. Its
  public surface contains only the preview dataclasses and the `make_*_preview`
  producers; no apply, save, write or grant entry point exists.
- `manuscript_ui` is a session-only GTK editor; read-only evidence proposals
  are displayed, never merged. Manual undo stays available and never retains a
  cleared proposal.
- `paper_evidence_ui` renders one selected measurement series and its chart,
  read-only.

## The attachment layer (layer 7), when the owner opens it

### Identity
1. An attachment binds ONE writer identity to ONE proposal — the proposal's
   revision number **and** its base/after digests. It never binds a task, a
   model, a profile or a project.
2. The attachment is created only from an explicit owner action, recorded as a
   receipt (`receipts`), never as a conversation message.
3. The writer sees the exact proposed bytes. Nothing else is shared: no task
   list, no history, no model identity.

### Version pinning
4. A writer edit is always a NEW revision whose parent digest is recorded.
   The proposal buffer itself is never written into; the writer's buffer is a
   separate, local, revocable object.
5. A writer buffer older than the current proposal revision is shown as stale
   and offers only refresh or discard — never silent merge.
6. Import into the manuscript requires the owner's explicit accept action with
   a receipt, the source digest, and the importer identity. No silent merge
   path may exist.

### Revocation and cancellation
7. The owner may revoke an attachment at any time. On revocation the writer's
   buffer empties, its button is disabled, and manual undo must not restore it
   (the same rule the editor already applies to cleared proposals).
8. Revocation is a receipt. A revoked attachment confers no read authority on
   any file or series afterwards.

### Never
9. No network transport, no shared link, no file-system write, no subprocess,
   no background process. The attachment lives in one local session.
10. No model-side edit. Language models may propose text; a writer or the owner
    applies it.
11. No authority over the underlying measurement or simulation: the attachment
    carries proposed manuscript bytes, never solver access or export rights.

### Gates
12. Ships only behind gate G6 (Paper Studio) with the owner's explicit
    decision recorded in the delivery roadmap; the four closed-scenario tests
    must keep passing unchanged after the feature lands.
13. The first implementation unit adds: an `attachment` record type with
    revision pinning, a revocation path with the emptied-buffer/disabled-button
    proof, and tests named after each numbered rule above (identity 1–3,
    version 4–6, revocation 7–8, never 9–11).

## Why it stays closed for now

The owner has not yet decided that a writer-side attachment belongs in the
product. Building it before that decision is exactly the "slop" the project
rules reject: features appear complete without being usable. The contract is
written so the decision can be made cheaply, and so the boundary is testable
the day the decision is yes.