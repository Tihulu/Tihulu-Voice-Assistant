# SPDX-License-Identifier: AGPL-3.0-only
"""Optional Colibri preflight: pure, local, review-only. No new resource owner."""
from dataclasses import dataclass, asdict
from hashlib import sha256
import json

from gateway import Refused
from remote_compute import identity, integer
from market_discovery import Target, pin

MAX_BYTES = 2**50
MAX_AGE = 60


@dataclass(frozen=True)
class Scope:
    project: str
    session: str
    host: str
    platform: str
    storage: str
    policy: str
    model_digest: str
    engine_digest: str
    config_digest: str

    def checked(self):
        for v in (self.project, self.session, self.host, self.platform,
                  self.storage, self.policy):
            identity(v)
        for v in (self.model_digest, self.engine_digest, self.config_digest):
            pin(v)
        return self


@dataclass(frozen=True)
class Resources:
    ram: int
    vram: int
    disk: int
    threads: int

    def checked(self):
        for v in (self.ram, self.vram, self.disk):
            integer(v, 0, MAX_BYTES)
        integer(self.threads, 0, 1024)
        return self

    def fits(self, capacity):
        self.checked()
        capacity.checked()
        return all(a <= b for a, b in zip(
            (self.ram, self.vram, self.disk, self.threads),
            (capacity.ram, capacity.vram, capacity.disk, capacity.threads)))


@dataclass(frozen=True)
class Plan:
    scope: Scope
    backend: str
    workload: str
    placement: str
    context: int
    peak: Resources
    evidence_digest: str
    license_digest: str

    def target(self):
        if type(self.scope) is not Scope or type(self.peak) is not Resources:
            raise Refused("invalid_colibri_plan")
        self.scope.checked()
        self.peak.checked()
        pin(self.evidence_digest)
        pin(self.license_digest)
        if type(self.backend) is not str or self.backend not in ("cpu", "cuda", "vulkan"):
            raise Refused("unknown_colibri_backend")
        if type(self.workload) is not str or self.workload not in ("chat", "batch"):
            raise Refused("unknown_colibri_workload")
        if type(self.placement) is not str or self.placement not in ("resident", "streamed"):
            raise Refused("unknown_colibri_placement")
        integer(self.context, 1, 2**20)
        if not self.peak.ram or not self.peak.threads:
            raise Refused("incomplete_colibri_estimate")
        if (self.backend == "cpu") != (self.peak.vram == 0):
            raise Refused("backend_memory_mismatch")
        if self.placement == "streamed" and not self.peak.disk:
            raise Refused("streaming_disk_unbudgeted")
        return sha256(json.dumps(
            {"schema": "colibri-plan-v1", **asdict(self)},
            sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


@dataclass(frozen=True)
class Observation:
    scope: Scope
    plan_target: str
    generation: str
    checked_at: int
    available: Resources  # owner-supplied residual capacity, after existing holds/reserves
    backend_supported: bool
    model_supported: bool
    license_reviewed: bool
    storage_healthy: bool
    isolation_reviewed: bool


def preflight(plan, observed, *, current_scope, current_generation, now,
              opted_in, allow_streamed_chat=False):
    if (type(plan) is not Plan or type(observed) is not Observation
            or type(current_scope) is not Scope or type(observed.available) is not Resources):
        raise Refused("invalid_colibri_preflight")
    target = plan.target()
    current_scope.checked()
    identity(current_generation)
    if (type(observed.scope) is not Scope or observed.scope != current_scope
            or plan.scope != current_scope or observed.plan_target != target
            or observed.generation != current_generation):
        raise Refused("colibri_scope_drift")
    observed.available.checked()
    integer(now, 0, 2**53-1)
    integer(observed.checked_at, 0, 2**53-1)
    flags = (opted_in, allow_streamed_chat, observed.backend_supported,
             observed.model_supported, observed.license_reviewed,
             observed.storage_healthy, observed.isolation_reviewed)
    if any(type(v) is not bool for v in flags):
        raise Refused("invalid_colibri_flags")
    if observed.checked_at > now:
        raise Refused("future_colibri_observation")
    if not opted_in:
        return "DISABLED"
    if now - observed.checked_at > MAX_AGE:
        return "REFRESH_REQUIRED"
    if not observed.license_reviewed:
        return "LICENSE_HOLD"
    if not observed.backend_supported or not observed.model_supported:
        return "COMPATIBILITY_HOLD"
    if not observed.isolation_reviewed:
        return "ISOLATION_HOLD"
    if plan.placement == "streamed" and not observed.storage_healthy:
        return "STORAGE_HOLD"
    if not plan.peak.fits(observed.available):
        return "RESOURCE_HOLD"
    if plan.placement == "streamed" and plan.workload == "chat" and not allow_streamed_chat:
        return "INTERACTIVE_LATENCY_REVIEW"
    return "REVIEW_ONLY"


def market_target(scope, *, installed):
    if type(scope) is not Scope or type(installed) is not bool:
        raise Refused("invalid_colibri_market_target")
    scope.checked()
    return Target("github", "JustVugg/colibri", scope.platform, scope.project,
                  scope.policy, scope.engine_digest if installed else None).checked()
