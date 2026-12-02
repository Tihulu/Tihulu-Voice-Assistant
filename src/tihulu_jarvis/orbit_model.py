# SPDX-License-Identifier: AGPL-3.0-only
"""Review two planar test particles about a fixed mass. No file I/O or solver."""
import hashlib
import json
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from threading import Event

from .files import Entry, Folder, MAX_REVIEWED_BYTES
from .voice.m1 import Hold


_CONVENTION = {"model": "fixed-central-mass", "frame": "central-inertial-xy", "units": "normalized"}
_FIELDS = _CONVENTION.keys() | {"mu", "epoch", "end_time", "states"}
_MIN_NORMAL = Decimal.from_float(sys.float_info.min)
_MAX_NORMAL = Decimal.from_float(sys.float_info.max)
ORBIT_READ_SCOPES = (("folder",), ("file",), ("orbit_model",), ("folder", "file", "orbit_model"))


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError
        obj[key] = value
    return obj


def _number(token, max_length=64):
    if len(token) > max_length:
        raise ValueError
    value = Decimal(token)
    if not value.is_finite() or (value and not _MIN_NORMAL <= value.copy_abs() <= _MAX_NORMAL):
        raise ValueError
    return value


@dataclass(frozen=True)
class OrbitModel:
    source_sha256: str
    mu: Decimal
    epoch: Decimal
    end_time: Decimal
    states: tuple[tuple[Decimal, ...], ...]

    def declared_inputs(self):
        """Preserve the reviewed decimal values independently of binary64 samples."""
        return {**_CONVENTION, "mu": str(self.mu), "epoch": str(self.epoch), "end_time": str(self.end_time),
                "states": [[str(component) for component in state] for state in self.states]}

    def summary(self):
        lines = [f"{key}: {value}" for key, value in _CONVENTION.items()]
        lines += [f"mu: {self.mu}", f"epoch: {self.epoch}", f"end_time: {self.end_time}"]
        for i, state in enumerate(self.states, 1):
            lines.append(f"{i} (x, y, vx, vy): " + ", ".join(map(str, state)))
        return "\n".join([*lines, f"SHA-256: {self.source_sha256}"])


@dataclass(frozen=True)
class SolverSettings:
    method: str = "SciPy DOP853"
    max_steps: tuple = (0.25, 0.125)
    rtol: float = 1e-10
    atol: float = 1e-12
    samples_per_grid: int = 257
    max_rhs_total: int = 20_000
    position_tolerance: float = 1e-7

    def summary(self):
        coarse, fine = self.max_steps
        return (f"{self.method} · CPU · float64\nmax_step: {coarse} / {fine} · "
                f"rtol: {self.rtol:g} · atol: {self.atol:g}\n"
                f"N(t), Δt = const: {self.samples_per_grid} × 2 · Σ RHS ≤ {self.max_rhs_total}\n"
                f"max(t, body) ‖r(coarse) − r(fine)‖₂ ≤ {self.position_tolerance:g}")


@dataclass(frozen=True, eq=False, repr=False)
class OrbitReview:
    """Grant target for this particular review, including the displayed settings."""
    folder: Folder
    entry: Entry
    model: OrbitModel
    row_changed: Event
    settings: SolverSettings = SolverSettings()


def parse_model(data):
    """Keep the supplied decimal values; require a forward interval usable in binary64."""
    if type(data) is not bytes or not 0 < len(data) <= MAX_REVIEWED_BYTES:
        raise Hold("orbit_invalid_model")
    try:
        obj = json.loads(data.decode("utf-8"), object_pairs_hook=_unique,
                         parse_float=_number, parse_int=_number, parse_constant=_number)
    except (ValueError, InvalidOperation, OverflowError, RecursionError):
        raise Hold("orbit_invalid_model") from None
    return _model_fields(obj, hashlib.sha256(data).hexdigest())


def restored_model(inputs, source_sha256):
    """Decode the decimal strings in a v1 result; the original bytes are not present."""
    def decimal_text(value):
        if type(value) is not str:
            raise ValueError
        number = _number(value, 80)
        if str(number) != value:
            raise ValueError
        return number

    fields = dict(inputs)
    for key in ("mu", "epoch", "end_time"):
        fields[key] = decimal_text(inputs[key])
    states = inputs["states"]
    if type(states) is not list or any(type(state) is not list for state in states):
        raise ValueError
    fields["states"] = [[decimal_text(value) for value in state] for state in states]
    return _model_fields(fields, source_sha256)


def _model_fields(obj, source_sha256):
    if type(obj) is not dict or obj.keys() != _FIELDS or any(
            obj[key] != value for key, value in _CONVENTION.items()):
        raise Hold("orbit_invalid_model")
    mu, epoch, end = obj["mu"], obj["epoch"], obj["end_time"]
    if not all(type(v) is Decimal for v in (mu, epoch, end)) or mu <= 0:
        raise Hold("orbit_invalid_model")
    duration = float(end) - float(epoch)
    if not sys.float_info.min <= duration <= sys.float_info.max:
        raise Hold("orbit_invalid_model")
    states = obj["states"]
    if type(states) is not list or len(states) != 2:
        raise Hold("orbit_invalid_model")
    for state in states:
        if (type(state) is not list or len(state) != 4 or
                not all(type(v) is Decimal for v in state) or state[:2] == [0, 0]):
            raise Hold("orbit_invalid_model")
    return OrbitModel(source_sha256, mu, epoch, end, tuple(map(tuple, states)))
