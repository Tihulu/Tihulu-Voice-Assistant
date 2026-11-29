# SPDX-License-Identifier: AGPL-3.0-only
"""On-demand engine metadata and immutable install proposals, fixture only.

No registry fetch, download, install, process launch, grant issuance or active
engine registration. A trusted future resolver must verify source, license,
release and artifact evidence. An owner selection is not an effect grant.
Reuse the existing market/transfer and Engine Foundry authority (#99/#504).
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from types import MappingProxyType

from gateway import Refused
from remote_compute import identity, digest, integer
from science_research import SCIENCE_TOOLS, route_info

MAX_BYTES = 2**50
SOURCES = MappingProxyType({intent: (tool.adapter, tool.source)
                            for intent, tool in SCIENCE_TOOLS.items()})


def discover(intent):
    if type(intent) is not str or intent not in SOURCES:
        raise Refused("unknown_engine_intent")
    adapter, source = SOURCES[intent]
    return (intent, adapter, source, "catalog_only", "activation_hold")


@dataclass(frozen=True)
class Component:
    name: str
    kind: str
    sha256: str
    download_bytes: int
    expanded_bytes: int

    def checked(self):
        identity(self.name)
        digest(self.sha256)
        if type(self.kind) is not str or self.kind not in (
                "engine", "dependency", "weights", "reference_data", "adapter"):
            raise Refused("unknown_component_kind")
        integer(self.download_bytes, 1, MAX_BYTES)
        integer(self.expanded_bytes, 1, MAX_BYTES)
        return self


@dataclass(frozen=True)
class ModelCheckpoint:
    source: str
    revision: str
    license: str
    weights_sha256: str

    def checked(self):
        if (self.source != "https://huggingface.co/google/timesfm-2.5-200m-pytorch"
                or type(self.revision) is not str
                or not re.fullmatch(r"[0-9a-f]{40}", self.revision)
                or self.revision == "0" * 40
                or self.license != "Apache-2.0"):
            raise Refused("timesfm_checkpoint_not_reviewed_candidate")
        digest(self.weights_sha256)
        if self.weights_sha256 == "0" * 64:
            raise Refused("invalid_weights_digest")
        return self


@dataclass(frozen=True)
class Release:
    intent: str
    source: str
    version: str
    revision_digest: str
    channel: str
    platform: str
    license_review_digest: str
    components: tuple
    model: ModelCheckpoint | None = None

    def checked(self):
        _, _, official_source, _, _ = discover(self.intent)
        if route_info(self.intent)[1] == "research":
            raise Refused("remote_service_not_installable_package")
        if type(self.source) is not str or self.source != official_source:
            raise Refused("unexpected_release_source")
        identity(self.version)
        identity(self.platform)
        digest(self.revision_digest)
        digest(self.license_review_digest)
        if type(self.channel) is not str or self.channel not in ("stable", "preview"):
            raise Refused("unknown_release_channel")
        if type(self.components) is not tuple or not 1 <= len(self.components) <= 64:
            raise Refused("invalid_component_manifest")
        seen = set()
        for c in self.components:
            if type(c) is not Component:
                raise Refused("invalid_component")
            c.checked()
            if c.name in seen:
                raise Refused("duplicate_component")
            seen.add(c.name)
        if not any(c.kind == "engine" for c in self.components):
            raise Refused("engine_component_missing")
        if self.intent == "time_series_forecast":
            if type(self.model) is not ModelCheckpoint:
                raise Refused("timesfm_checkpoint_required")
            self.model.checked()
            weights = tuple(c for c in self.components if c.kind == "weights")
            if (len(weights) != 1 or weights[0].name != "model.safetensors"
                    or weights[0].sha256 != self.model.weights_sha256):
                raise Refused("timesfm_weights_manifest_mismatch")
        elif self.model is not None:
            raise Refused("unexpected_model_checkpoint")
        return self


@dataclass(frozen=True)
class InstallPlan:
    release: Release
    project: str
    storage_id: str
    storage_identity_digest: str
    compute_profile: str
    previous_release_digest: str | None
    selected_components: tuple
    transfer_bytes: int
    peak_staging_bytes: int

    def canonical(self):
        if type(self.release) is not Release:
            raise Refused("invalid_release")
        self.release.checked()
        for v in (self.project, self.storage_id, self.compute_profile):
            identity(v)
        digest(self.storage_identity_digest)
        if self.previous_release_digest is not None:
            digest(self.previous_release_digest)
        if (type(self.selected_components) is not tuple
                or any(type(n) is not str for n in self.selected_components)):
            raise Refused("invalid_component_selection")
        components = tuple(c for c in self.release.components
                           if c.name in self.selected_components)
        if (tuple(c.name for c in components) != self.selected_components
                or any(c.kind in ("engine", "dependency", "adapter")
                       and c.name not in self.selected_components
                       for c in self.release.components)):
            raise Refused("invalid_component_selection")
        download = sum(c.download_bytes for c in components)
        peak = download + sum(c.expanded_bytes for c in components)
        integer(self.transfer_bytes, 1, MAX_BYTES)
        integer(self.peak_staging_bytes, 1, MAX_BYTES)
        if self.transfer_bytes != download or self.peak_staging_bytes != peak:
            raise Refused("install_budget_mismatch")
        release_fields = {k: v for k, v in vars(self.release).items() if k != "model"}
        release_fields["components"] = [vars(c) for c in self.release.components]
        if self.release.model is not None:
            release_fields["model"] = vars(self.release.model)
        fields = {"schema": "engine-install-plan-v1",
                  "release": release_fields,
                  "project": self.project, "storage_id": self.storage_id,
                  "storage_identity_digest": self.storage_identity_digest,
                  "compute_profile": self.compute_profile,
                  "previous_release_digest": self.previous_release_digest,
                  "selected_components": self.selected_components,
                  "transfer_bytes": self.transfer_bytes,
                  "peak_staging_bytes": self.peak_staging_bytes}
        return json.dumps(fields, sort_keys=True, separators=(",", ":")).encode("ascii")

    def target(self):
        return sha256(self.canonical()).hexdigest()


def plan_install(release, *, project, storage_id, storage_identity_digest,
                 compute_profile, selected, max_transfer_bytes, free_bytes,
                 previous_release_digest=None, allow_preview=False):
    """Return exact proposal. Never execute or approve even if checks pass.

    Selected weights/data are optional. Their absence may leave operations
    unavailable. Extra real installation overhead must be measured later;
    the staging sum is a fixture lower-bound, not a disk-space guarantee.
    """
    if type(release) is not Release:
        raise Refused("invalid_release")
    release.checked()
    if type(allow_preview) is not bool or (release.channel == "preview" and not allow_preview):
        raise Refused("preview_not_selected")
    integer(max_transfer_bytes, 1, MAX_BYTES)
    integer(free_bytes, 1, MAX_BYTES)
    if (type(selected) is not tuple or any(type(n) is not str for n in selected)
            or len(set(selected)) != len(selected)):
        raise Refused("invalid_component_selection")
    by_name = {c.name: c for c in release.components}
    if any(n not in by_name for n in selected):
        raise Refused("unknown_component_selection")
    chosen = tuple(c for c in release.components if c.name in selected)
    transfer = sum(c.download_bytes for c in chosen)
    peak = transfer + sum(c.expanded_bytes for c in chosen)
    if transfer > max_transfer_bytes or peak > free_bytes:
        raise Refused("install_budget_exceeded")
    plan = InstallPlan(release, project, storage_id, storage_identity_digest,
                       compute_profile, previous_release_digest,
                       tuple(c.name for c in chosen), transfer, peak)
    plan.canonical()
    return plan
