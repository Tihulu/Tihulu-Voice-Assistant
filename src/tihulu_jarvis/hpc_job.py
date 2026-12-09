# SPDX-License-Identifier: AGPL-3.0-only
"""Remote compute jobs: identity, acceptance and reconciliation — no transport.

This module models a submitted job's lifecycle on an enrolled compute host. It
performs no SSH, no scheduler call and no network access; the host adapters
own that, each behind its own approval. The contract's one hard rule is the
project's acceptance rule: a submission counts as work only when a complete,
timely acceptance receipt arrived in time. Anything else stays UNCERTAIN and
is reconciled separately — never counted as accepted, never silently retried.
"""
import hashlib
import json
from dataclasses import dataclass, replace

from .voice.m1 import Hold

# UNCERTAIN is the state a submission sits in until its acceptance receipt
# arrives. It is not a failure and not an acceptance; it is unresolved work.
STATES = ("UNCERTAIN", "ACCEPTED", "RUNNING", "COMPLETED", "CANCELLED",
          "REJECTED", "FAILED")
TERMINAL = ("COMPLETED", "CANCELLED", "REJECTED", "FAILED")
ALLOWED_NEXT = {
    "UNCERTAIN": ("ACCEPTED", "REJECTED", "UNCERTAIN"),
    "ACCEPTED": ("RUNNING", "CANCELLED", "FAILED"),
    "RUNNING": ("COMPLETED", "CANCELLED", "FAILED"),
    "COMPLETED": (), "CANCELLED": (), "REJECTED": (), "FAILED": (),
}


@dataclass(frozen=True, slots=True, repr=False)
class JobRecord:
    """One submitted job: its identity, its acceptance state, its evidence."""
    job_id: str
    host_pin: str          # SHA-256 of the enrolled host's verified key
    payload_sha256: str    # SHA-256 of the exact submitted payload
    state: str
    acceptance_id: str = ""   # the scheduler's acceptance receipt, when it came
    result_sha256: str = ""   # the verified result digest, when it completed

    def digest(self):
        body = json.dumps({
            "job_id": self.job_id,
            "host_pin": self.host_pin,
            "payload_sha256": self.payload_sha256,
            "state": self.state,
            "acceptance_id": self.acceptance_id,
            "result_sha256": self.result_sha256,
        }, sort_keys=True, ensure_ascii=True).encode("utf-8")
        return hashlib.sha256(body).hexdigest()


def submit(job_id, host_pin, payload_sha256):
    """Record a submission as UNCERTAIN work. This is not an acceptance."""
    for name, value in (("job_id", job_id), ("host_pin", host_pin),
                        ("payload_sha256", payload_sha256)):
        if not isinstance(value, str) or not value.strip():
            raise Hold("hpc_%s_required" % name)
    if len(host_pin) != 64 or len(payload_sha256) != 64:
        raise Hold("hpc_pin_must_be_a_digest")
    return JobRecord(job_id, host_pin, payload_sha256, "UNCERTAIN")


def accept(record, acceptance_id):
    """Mark a UNCERTAIN job accepted, only with its acceptance receipt."""
    if not isinstance(record, JobRecord):
        raise Hold("hpc_record_required")
    if record.state != "UNCERTAIN":
        raise Hold("hpc_submission_already_settled")
    if not isinstance(acceptance_id, str) or not acceptance_id.strip():
        raise Hold("hpc_acceptance_id_required")
    return replace(record, state="ACCEPTED", acceptance_id=acceptance_id.strip())


def reject(record):
    """Mark a UNCERTAIN submission rejected. An answer is an answer."""
    if not isinstance(record, JobRecord):
        raise Hold("hpc_record_required")
    if record.state != "UNCERTAIN":
        raise Hold("hpc_submission_already_settled")
    return replace(record, state="REJECTED")


def advance(record, state, result_sha256=""):
    """Move an accepted job one allowed step; UNCERTAIN never advances."""
    if not isinstance(record, JobRecord):
        raise Hold("hpc_record_required")
    if state not in STATES:
        raise Hold("hpc_unknown_state")
    if record.state == "UNCERTAIN":
        raise Hold("hpc_submission_unresolved")
    if state not in ALLOWED_NEXT[record.state]:
        raise Hold("hpc_illegal_transition")
    if state == "COMPLETED":
        if not isinstance(result_sha256, str) or len(result_sha256) != 64:
            raise Hold("hpc_result_digest_required")
        return replace(record, state=state, result_sha256=result_sha256)
    return replace(record, state=state)


def uncertain(records):
    """The submissions that are still unresolved: reconciled, never assumed."""
    if not all(isinstance(record, JobRecord) for record in records):
        raise Hold("hpc_record_required")
    return tuple(record for record in records if record.state == "UNCERTAIN")


def _replace(record, **changes):
    from dataclasses import replace
    return replace(record, **changes)