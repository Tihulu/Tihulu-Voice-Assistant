# SPDX-License-Identifier: AGPL-3.0-only
"""Pure remote-compute contract, no SSH, subprocess, filesystem or grants.

A request is a proposal, never a live scheduler command. Production needs
the existing single policy broker plus independently reviewed remote
disclosure, transfer, submit, poll and cancel scopes. No login-node compute.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from gateway import Refused, token

_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_JOB = re.compile(r"[1-9][0-9]{0,19}\Z")


def identity(v):
    if type(v) is not str:
        raise Refused("invalid_remote_identity")
    return token(v)


def digest(v):
    if type(v) is not str or not _DIGEST.fullmatch(v):
        raise Refused("invalid_remote_digest")
    return v


def integer(v, low, high):
    if type(v) is not int or not low <= v <= high:
        raise Refused("invalid_remote_budget")
    return v


@dataclass(frozen=True)
class ComputeProfile:
    host_id: str
    host_key_digest: str
    account: str
    partition: str
    scheduler: str = "slurm"

    def checked(self):
        for v in (self.host_id, self.account, self.partition):
            identity(v)
        digest(self.host_key_digest)
        if type(self.scheduler) is not str or self.scheduler != "slurm":
            raise Refused("unsupported_scheduler")
        return self


@dataclass(frozen=True)
class Limits:
    nodes: int
    tasks_per_node: int
    cpus_per_task: int
    memory_mib_per_node: int
    gpus_per_node: int
    wall_seconds: int
    output_bytes: int

    def checked(self):
        # Fixture limits only, NOT a grant or cluster availability claim.
        for v, low, high in (
            (self.nodes, 1, 64), (self.tasks_per_node, 1, 256),
            (self.cpus_per_task, 1, 256), (self.memory_mib_per_node, 1, 2**22),
            (self.gpus_per_node, 0, 16), (self.wall_seconds, 1, 604800),
            (self.output_bytes, 1, 2**50),
        ):
            integer(v, low, high)
        if self.tasks_per_node * self.cpus_per_task > 256:
            raise Refused("invalid_remote_cpu_product")
        return self


@dataclass(frozen=True)
class ComputeProposal:
    profile: ComputeProfile
    project: str
    session: str
    attempt: str
    engine: str
    engine_digest: str
    input_bundle_digest: str
    storage_id: str
    limits: Limits
    language: str
    precision: str
    objective: str

    def canonical(self):
        if type(self.profile) is not ComputeProfile or type(self.limits) is not Limits:
            raise Refused("invalid_remote_proposal")
        self.profile.checked()
        self.limits.checked()
        for v in (self.project, self.session, self.attempt, self.engine, self.storage_id):
            identity(v)
        for v in (self.engine_digest, self.input_bundle_digest):
            digest(v)
        if type(self.language) is not str or self.language not in (
                "fortran", "python", "c", "cpp", "rust", "julia"):
            raise Refused("unsupported_compute_language")
        if type(self.precision) is not str or self.precision not in ("fp64", "fp32", "mixed_reviewed"):
            raise Refused("unsupported_compute_precision")
        if type(self.objective) is not str or self.objective not in (
                "balanced", "energy", "latency", "accuracy"):
            raise Refused("unsupported_compute_objective")
        return json.dumps({"schema": "remote-compute-v1",
                           "profile": vars(self.profile), "project": self.project,
                           "session": self.session, "attempt": self.attempt,
                           "engine": self.engine, "engine_digest": self.engine_digest,
                           "input_bundle_digest": self.input_bundle_digest,
                           "storage_id": self.storage_id, "limits": vars(self.limits),
                           "language": self.language, "precision": self.precision,
                           "objective": self.objective}, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode("ascii")

    def target(self):
        return sha256(self.canonical()).hexdigest()


@dataclass(frozen=True)
class JobReceipt:
    target: str
    host_id: str
    host_key_digest: str
    job_id: str

    def checked(self, proposal):
        if (type(proposal) is not ComputeProposal or self.target != proposal.target()
                or self.host_id != proposal.profile.host_id
                or self.host_key_digest != proposal.profile.host_key_digest
                or type(self.job_id) is not str or not _JOB.fullmatch(self.job_id)):
            raise Refused("remote_job_identity_mismatch")
        return self


class JobTracker:
    """Single in-memory reference owner; no durable job or process proof.

    Lost submission response is ambiguous, never auto-retry. Scheduler
    terminal observation is not independently verified descendant drain.
    """
    def __init__(self, proposal):
        if type(proposal) is not ComputeProposal:
            raise Refused("invalid_remote_proposal")
        proposal.canonical()
        self.proposal = proposal
        self.state = "planned"
        self.receipt = None
        self.last_sequence = 0
        self._cancel_pending = False
        self._has_run = False

    def begin(self):
        if self.state != "planned":
            raise Refused("remote_submit_not_retryable")
        self.state = "submitting"

    def disconnected(self):
        if self.state == "submitting":
            self.state = "submission_unknown"
        elif self.state in ("queued", "running", "cancel_requested"):
            self.state = "reconcile_required"

    def attach(self, receipt):
        if self.state not in ("submitting", "submission_unknown") or type(receipt) is not JobReceipt:
            raise Refused("remote_attach_refused")
        self.receipt = receipt.checked(self.proposal)
        self.state = "queued"

    def cancel_requested(self):
        if self.state not in ("queued", "running", "reconcile_required") or self.receipt is None:
            raise Refused("remote_cancel_refused")
        self._cancel_pending = True
        self.state = "cancel_requested"

    def observe(self, receipt, sequence, status):
        if (self.state not in ("queued", "running", "cancel_requested", "reconcile_required")
                or type(receipt) is not JobReceipt or receipt != self.receipt):
            raise Refused("remote_observation_refused")
        receipt.checked(self.proposal)
        integer(sequence, 1, 2**63 - 1)
        if sequence <= self.last_sequence:
            raise Refused("stale_remote_observation")
        if type(status) is not str or status not in (
                "queued", "running", "completed", "failed", "cancelled", "timeout"):
            raise Refused("invalid_remote_status")
        if status == "queued" and self._has_run:
            raise Refused("remote_requeue_requires_review")
        self.last_sequence = sequence
        if status in ("completed", "failed", "cancelled", "timeout"):
            self.state = "terminal_reported_" + status
        else:
            self._has_run = self._has_run or status == "running"
            self.state = "cancel_requested" if self._cancel_pending else status
        return self.state
