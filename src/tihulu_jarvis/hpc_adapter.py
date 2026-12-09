# SPDX-License-Identifier: AGPL-3.0-only
"""Remote compute adapters: the operation vocabulary and the evidence each needs.

This describes what an SSH/Slurm/container adapter must produce at every step
and builds request envelopes for a future, separately authorized transport. It
performs no network call, reads no key material and stores no enrollment: the
round trip and the host store belong to adapters the owner approves, each
behind its own gate. The envelope's evidence fields are what the acceptance
rule needs — a job counts as work only with its acceptance receipt.
"""
import hashlib
import json
import shutil
from dataclasses import dataclass

from .hpc_job import JobRecord, submit
from .voice.m1 import Hold

# The operation families a remote-compute adapter offers, in order, with the
# evidence each step must return. Names are fixed; an adapter that cannot
# produce the evidence does not offer the operation.
OPERATIONS = {
    "verify_host": {"grant": "owner_target", "evidence": ("host_pin",)},
    "submit_job": {"grant": "owner_target", "evidence": ("payload_sha256",)},
    "poll_job": {"grant": "none", "evidence": ("job_id",)},
    "cancel_job": {"grant": "owner_target", "evidence": ("job_id",)},
    "fetch_result": {"grant": "owner_target", "evidence": ("result_sha256",)},
}
MAX_PENDING = 16


@dataclass(frozen=True, slots=True, repr=False)
class Request:
    """One planned adapter request: the operation, its target, its evidence."""
    operation: str
    host_pin: str
    evidence: dict

    def envelope(self):
        body = json.dumps({
            "operation": self.operation,
            "host_pin": self.host_pin,
            "evidence": self.evidence,
        }, sort_keys=True, ensure_ascii=True).encode("utf-8")
        return {"body": body.decode("utf-8"), "sha256": _sha256(body)}


def _sha256(body):
    return hashlib.sha256(body).hexdigest()


def describe():
    """The operation table as bounded plain data."""
    return tuple({"operation": name, "grant": spec["grant"],
                  "evidence": list(spec["evidence"])}
                 for name, spec in sorted(OPERATIONS.items()))


def verify_host(host_pin):
    """Build a host-verification request. Nothing is connected."""
    if not isinstance(host_pin, str) or len(host_pin) != 64:
        raise Hold("hpc_host_pin_must_be_a_digest")
    return Request("verify_host", host_pin, {"host_pin": host_pin})


def submit_job(record):
    """Build a submission envelope for an UNCERTAIN record.

    Only an uncertain record can be submitted: a settled one would be a second
    submission of the same identity, which the job contract refuses.
    """
    if not isinstance(record, JobRecord):
        raise Hold("hpc_record_required")
    if record.state != "UNCERTAIN":
        raise Hold("hpc_submission_unresolved")
    return Request("submit_job", record.host_pin,
                   {"job_id": record.job_id, "payload_sha256": record.payload_sha256})


def poll_job(record):
    if not isinstance(record, JobRecord):
        raise Hold("hpc_record_required")
    if record.state != "UNCERTAIN":
        raise Hold("hpc_submission_unresolved")
    return Request("poll_job", record.host_pin, {"job_id": record.job_id})


def cancel_job(record):
    if not isinstance(record, JobRecord):
        raise Hold("hpc_record_required")
    if record.state not in ("UNCERTAIN", "ACCEPTED", "RUNNING"):
        raise Hold("hpc_nothing_to_cancel")
    return Request("cancel_job", record.host_pin, {"job_id": record.job_id})


def fetch_result(record):
    if not isinstance(record, JobRecord):
        raise Hold("hpc_record_required")
    if record.state != "COMPLETED":
        raise Hold("hpc_result_not_verified")
    return Request("fetch_result", record.host_pin,
                   {"job_id": record.job_id, "result_sha256": record.result_sha256})


def clients_present():
    """What remote-compute clients are on PATH, measured. Nothing is run."""
    found = {}
    for name in ("ssh", "sbatch", "squeue", "scancel", "apptainer", "sinfo"):
        path = shutil.which(name)
        if path:
            found[name] = path
    return found