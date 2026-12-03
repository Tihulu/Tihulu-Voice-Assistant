# SPDX-License-Identifier: AGPL-3.0-only
"""Verify an exported v1 orbit record. No file I/O, integration or job registration."""
import hashlib
import json
import math
import re
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation

from .files import MAX_REVIEWED_BYTES
from .orbit_engine import OrbitSample, OrbitSolution
from .orbit_model import SolverSettings, _unique, restored_model
from .voice.m1 import Hold


SCHEMA = "tihulu-jarvis.orbit-result/1"
_PAYLOAD_KEYS = {"schema", "artifact_id", "job_id", "source_sha256", "inputs", "solver", "runtime",
                 "rhs_evaluations", "max_position_difference", "grid", "columns", "state_columns", "samples"}


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


@dataclass(frozen=True, repr=False)
class SavedOrbit:
    file_sha256: str
    job_id: str
    artifact_id: str
    solution: OrbitSolution


class PayloadChecksumMismatch(Hold):
    """A well-formed stored checksum disagrees with the canonical orbit data."""


def _require(condition):
    if not condition:
        raise ValueError


def _finite(value):
    _require(type(value) in (int, float) and math.isfinite(value))
    number = float(value)
    _require(number == value)  # Do not silently round an imported integer state.
    return number


def _json_float(token):
    value = float(token)
    _require(math.isfinite(value) and (value != 0 or Decimal(token).is_zero()))
    return value


def _samples(rows, model, count):
    _require(type(rows) is list and len(rows) == count)
    first, last = float(model.epoch), float(model.end_time)
    step = (last - first) / (count - 1)
    samples = []
    for index, row in enumerate(rows):
        _require(type(row) is list and len(row) == 3)
        time = _finite(row[0])
        expected = last if index == count - 1 else first + index * step
        _require(time == expected and (not samples or time > samples[-1].time))
        states = []
        for state in row[1:]:
            _require(type(state) is list and len(state) == 4)
            states.append(tuple(map(_finite, state)))
        samples.append(OrbitSample(time, tuple(states)))
    _require(samples[0].states == tuple(tuple(map(float, s)) for s in model.states))
    return tuple(samples)


def read_saved_orbit(data, expected_sha256=None):
    if type(data) is not bytes or not 0 < len(data) <= MAX_REVIEWED_BYTES:
        raise Hold("orbit_invalid_record")
    digest = hashlib.sha256(data).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise Hold("orbit_file_digest_mismatch")
    try:
        envelope = json.loads(data.decode("utf-8"), object_pairs_hook=_unique, parse_float=_json_float)
        _require(type(envelope) is dict and envelope.keys() == {"payload", "payload_sha256"})
        p = envelope["payload"]
        _require(type(p) is dict and p.keys() == _PAYLOAD_KEYS and p["schema"] == SCHEMA)
        checksum = envelope["payload_sha256"]
        _require(type(checksum) is str and re.fullmatch(r"[a-f0-9]{64}", checksum))
        if hashlib.sha256(canonical_json(p)).hexdigest() != checksum:
            raise PayloadChecksumMismatch("orbit_invalid_record")
        for key in ("job_id", "artifact_id"):
            _require(re.fullmatch(r"[a-f0-9]{32}", p[key]))
        _require(re.fullmatch(r"[a-f0-9]{64}", p["source_sha256"]))
        _require(p["grid"] == "fine" and p["columns"] == ["time", "body_1", "body_2"]
                 and p["state_columns"] == ["x", "y", "vx", "vy"])
        settings = SolverSettings()
        _require(canonical_json(p["solver"]) == canonical_json(asdict(settings)))
        runtime = p["runtime"]
        _require(type(runtime) is dict and runtime.keys() == {"producer", "dtype", "numpy", "scipy"}
                 and runtime["producer"] == "tihulu_jarvis.orbit_engine.integrate_orbits" and runtime["dtype"] == "float64")
        for key in ("scipy", "numpy"):
            _require(re.fullmatch(r"[0-9][0-9a-zA-Z.+_-]{0,63}", runtime[key]))
        evaluations = p["rhs_evaluations"]
        _require(type(evaluations) is dict and evaluations.keys() == {"coarse", "fine"})
        counts = (evaluations["coarse"], evaluations["fine"])
        _require(all(type(n) is int and n > 0 for n in counts) and sum(counts) <= settings.max_rhs_total)
        discrepancy = _finite(p["max_position_difference"])
        _require(0 <= discrepancy <= settings.position_tolerance)
        _require(type(p["inputs"]) is dict)
        model = restored_model(p["inputs"], p["source_sha256"])
        samples = _samples(p["samples"], model, settings.samples_per_grid)
    except PayloadChecksumMismatch:
        raise
    except (ValueError, TypeError, KeyError, OverflowError, InvalidOperation, RecursionError, Hold):
        raise Hold("orbit_invalid_record") from None
    solution = OrbitSolution(model, settings, runtime["scipy"], runtime["numpy"], counts, discrepancy, samples)
    return SavedOrbit(digest, p["job_id"], p["artifact_id"], solution)
