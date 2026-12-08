# SPDX-License-Identifier: AGPL-3.0-only
"""Engine Foundry contract: catalog and pin engines, never run them.

The registry states what an engine is, which inputs it accepts and which
evidence a run must return. Execution stays inside each engine module: this
contract deliberately exposes no run, execute or apply entry point, so no
second execution authority can grow here.
"""
import hashlib
import json
from dataclasses import dataclass

from .voice.m1 import Hold


@dataclass(frozen=True, slots=True, repr=False)
class EngineDescriptor:
    """What one engine is; a card, not a capability claim by itself."""
    engine_id: str
    version: str
    layers: tuple[str, ...]
    inputs: tuple[str, ...]
    evidence: tuple[str, ...]
    host_io: bool

    def digest(self):
        fields = {
            "engine_id": self.engine_id,
            "version": self.version,
            "layers": list(self.layers),
            "inputs": list(self.inputs),
            "evidence": list(self.evidence),
            "host_io": self.host_io,
        }
        body = json.dumps(fields, sort_keys=True, ensure_ascii=True).encode("utf-8")
        return hashlib.sha256(body).hexdigest()


@dataclass(frozen=True, slots=True, repr=False)
class EngineRecord:
    descriptor: EngineDescriptor
    pinned_digest: str


ORBIT_LAYERS = ("4",)          # simulation layer of the delivery roadmap
TEMPERATURE_LAYERS = ("3",)    # measurement layer of the delivery roadmap
_PINNED = {
    "orbit-test-particles": EngineDescriptor(
        engine_id="orbit-test-particles",
        version="orbit_engine@packaged",
        layers=ORBIT_LAYERS,
        inputs=("normalized_model_json",),
        evidence=("coarse_vs_fine_positions", "rhs_evaluation_counts",
                  "scipy_version", "numpy_version", "fine_samples"),
        host_io=False,
    ),
    "temperature-series": EngineDescriptor(
        engine_id="temperature-series",
        version="temperature_engine@packaged",
        layers=TEMPERATURE_LAYERS,
        inputs=("selected_csv",),
        evidence=("verified_series", "parity_rows", "row_count"),
        host_io=False,
    ),
}


def _checked(descriptor):
    if not isinstance(descriptor, EngineDescriptor):
        raise Hold("engine_descriptor_required")
    if type(descriptor.host_io) is not bool:
        raise Hold("engine_host_io_must_be_stated")
    if descriptor.host_io:
        raise Hold("engine_host_io_refused")
    for field in ("engine_id", "version"):
        value = getattr(descriptor, field)
        if not isinstance(value, str) or not value.strip():
            raise Hold("engine_%s_required" % field)
    for field in ("layers", "inputs", "evidence"):
        values = getattr(descriptor, field)
        if not isinstance(values, tuple) or not values:
            raise Hold("engine_%s_required" % field)
        if any(not isinstance(v, str) or not v.strip() for v in values):
            raise Hold("engine_%s_entries" % field)
    return descriptor


def registry():
    """Every pinned engine, keyed by id; no engine is added by discovery."""
    return {engine_id: EngineRecord(descriptor, descriptor.digest())
            for engine_id, descriptor in sorted(_PINNED.items())}


def descriptor(engine_id):
    """One pinned descriptor, or this contract's own refusal."""
    if not isinstance(engine_id, str) or engine_id not in _PINNED:
        raise Hold("engine_not_registered")
    return _PINNED[engine_id]


def pinned_digest(engine_id):
    return descriptor(engine_id).digest()