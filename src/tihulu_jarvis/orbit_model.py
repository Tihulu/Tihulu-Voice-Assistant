# SPDX-License-Identifier: AGPL-3.0-only
"""Review two planar test particles about a fixed mass. No file I/O or solver."""
import hashlib
import json
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from .files import MAX_REVIEWED_BYTES
from .voice.m1 import Hold


_CONVENTION = {"model": "fixed-central-mass", "frame": "central-inertial-xy", "units": "normalized"}
_FIELDS = _CONVENTION.keys() | {"mu", "epoch", "end_time", "states"}
_MIN_NORMAL = Decimal.from_float(sys.float_info.min)
_MAX_NORMAL = Decimal.from_float(sys.float_info.max)


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError
        obj[key] = value
    return obj


def _number(token):
    if len(token) > 64:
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

    def summary(self):
        lines = [f"{key}: {value}" for key, value in _CONVENTION.items()]
        lines += [f"mu: {self.mu}", f"epoch: {self.epoch}", f"end_time: {self.end_time}"]
        for i, state in enumerate(self.states, 1):
            lines.append(f"{i} (x, y, vx, vy): " + ", ".join(map(str, state)))
        return "\n".join([*lines, f"SHA-256: {self.source_sha256}"])


def parse_model(data):
    """Keep the supplied decimal values; require a forward interval usable in binary64."""
    if type(data) is not bytes or not 0 < len(data) <= MAX_REVIEWED_BYTES:
        raise Hold("orbit_invalid_model")
    try:
        obj = json.loads(data.decode("utf-8"), object_pairs_hook=_unique,
                         parse_float=_number, parse_int=_number, parse_constant=_number)
    except (ValueError, InvalidOperation, OverflowError, RecursionError):
        raise Hold("orbit_invalid_model") from None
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
    return OrbitModel(hashlib.sha256(data).hexdigest(), mu, epoch, end, tuple(map(tuple, states)))
