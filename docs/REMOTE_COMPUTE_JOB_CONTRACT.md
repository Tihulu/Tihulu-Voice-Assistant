# Remote compute job contract (layer 11) — submission is not acceptance

Status: **first contract unit landed** (`hpc_job` + 15 tests). The module
models a submitted job's identity, lifecycle and reconciliation. It performs
no SSH, no scheduler call and no network access; the host adapters own that,
each behind its own approval.

## The hard rule

A submission counts as work **only** when a complete, timely acceptance
receipt has arrived. Until then it is `UNCERTAIN`: not accepted, not failed,
not retried. An uncertain job is reconciled separately and is never counted as
completed work — the same acceptance discipline the download transport applies
to a fetch that was requested but never confirmed.

## The lifecycle

```
submit ──► UNCERTAIN ──accept(id)──► ACCEPTED ──► RUNNING ──► COMPLETED
                │                                     │
                └──reject()──► REJECTED                ├──► CANCELLED
                                                      └──► FAILED
```

- `UNCERTAIN` → `ACCEPTED` requires the scheduler's acceptance id.
- `UNCERTAIN` → `REJECTED` is also an answer and settles the record.
- `COMPLETED` requires a 64-hex result digest.
- `UNCERTAIN` never advances: an unresolved submission cannot become running
  work by assumption.
- Terminal states move no further.

## Rules the contract enforces (all tested)

1. Submission identity (job id, host pin, payload digest) must be stated; the
   host pin and payload digest must be full SHA-256 values.
2. Acceptance requires an acceptance id; settling twice is refused.
3. The state table in `ALLOWED_NEXT` is the only path; unknown states and
   illegal transitions are refused by name.
4. `uncertain(records)` lists the unresolved submissions separately, so a
   reconciliation step can see exactly what is still owed an answer.
5. Every record carries a SHA-256 digest over its plain-data fields.
6. The public surface contains no transport verb (connect/ssh/run/execute/
   fetch) — the round trip belongs to the host adapters, not the contract.

## What attaches here next

- `openssh` adapter: enrolled host, verified key pin, explicit site policy.
  The host pin in a `JobRecord` is the digest of that verified key.
- `SchedMD/slurm` and `facebookincubator/submitit` adapters: submission,
  acceptance polling, cancellation and drain, reconciled through
  `uncertain(...)`.
- `apptainer`/`spack`: image and environment digests ride in the payload
  digest, so a job runs the exact reviewed stack.
- Gate G8 (compute) consumes the acceptance and result digests as evidence.