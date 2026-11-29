# SPDX-License-Identifier: AGPL-3.0-only
"""Bounded TimesFM 2.5 forecast contract; no model, installation or IO.

Inputs are a reviewed regular series and fixed model/config identities.
Quantile shape/ordering checks are not calibration or scientific validation.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import math

from gateway import Refused
from remote_compute import digest, identity, integer
from science_research import propose

MAX_CONTEXT = 16384
MAX_HORIZON = 1000
QUANTILES = tuple(range(10, 100, 10))


def finite(value):
    if type(value) not in (int, float) or abs(value) > 1e100 or not math.isfinite(value):
        raise Refused("nonfinite_or_unbounded_value")


def pin(value):
    digest(value)
    if value == "0" * 64:
        raise Refused("missing_digest")


@dataclass(frozen=True)
class Forecast:
    artifact: str
    source_digest: str
    model_digest: str
    config_digest: str
    engine_version: str
    ticks: tuple
    values: tuple
    cadence: int
    cutoff: int
    horizon: int
    units: str
    time_scale: str
    output: str

    def checked(self):
        for v in (self.artifact, self.engine_version, self.output):
            identity(v)
        if self.artifact == self.output:
            raise Refused("source_overwrite_denied")
        for v in (self.source_digest, self.model_digest, self.config_digest):
            pin(v)
        for v in (self.units, self.time_scale):
            if type(v) is not str or not v.strip() or len(v) > 128:
                raise Refused("missing_series_metadata")
        integer(self.cadence, 1, 2**50)
        integer(self.horizon, 1, MAX_HORIZON)
        if (type(self.ticks) is not tuple or type(self.values) is not tuple
                or not 2 <= len(self.ticks) <= MAX_CONTEXT
                or len(self.ticks) != len(self.values)):
            raise Refused("invalid_context_shape")
        integer(self.cutoff, -(2**62), 2**62)
        for t, v in zip(self.ticks, self.values):
            integer(t, -(2**62), 2**62)
            finite(v)
        if (self.ticks[-1] != self.cutoff
                or any(b - a != self.cadence for a, b in zip(self.ticks, self.ticks[1:]))
                or self.cutoff + self.cadence * self.horizon > 2**62):
            raise Refused("irregular_or_future_context")
        return self

    def target(self):
        self.checked()
        return sha256(json.dumps(
            {"schema": "timesfm-forecast-v1", **vars(self)},
            sort_keys=True, ensure_ascii=True, allow_nan=False,
            separators=(",", ":")).encode("ascii")).hexdigest()

    def capability(self):
        # Bind the checked recipe, not merely the input artifact hash.
        return propose("time_series_forecast", self.engine_version, (
            ("artifact", self.artifact), ("digest", self.target()),
            ("model_digest", self.model_digest), ("config_digest", self.config_digest),
            ("output", self.output)))


@dataclass(frozen=True)
class ForecastReport:
    target: str
    attempt: str
    success: bool
    drained: bool
    ticks: tuple
    point: tuple
    quantiles: tuple  # horizon rows, q10 through q90 (not confidence levels)


def review_report(request, report, expected_attempt):
    if type(request) is not Forecast or type(report) is not ForecastReport:
        raise Refused("invalid_forecast_report")
    identity(expected_attempt)
    if (report.target != request.target() or report.attempt != expected_attempt
            or report.success is not True or report.drained is not True):
        raise Refused("forecast_report_held")
    ticks = tuple(request.cutoff + request.cadence * i
                  for i in range(1, request.horizon + 1))
    if (type(report.ticks) is not tuple or any(type(t) is not int for t in report.ticks)
            or report.ticks != ticks
            or type(report.point) is not tuple or len(report.point) != request.horizon
            or type(report.quantiles) is not tuple or len(report.quantiles) != request.horizon):
        raise Refused("forecast_output_shape")
    for point, row in zip(report.point, report.quantiles):
        finite(point)
        if type(row) is not tuple or len(row) != len(QUANTILES):
            raise Refused("forecast_quantile_shape")
        for q in row:
            finite(q)
        if any(a > b for a, b in zip(row, row[1:])):
            raise Refused("forecast_quantile_crossing")
    return "SHAPE_CHECKED_CALIBRATION_UNVERIFIED"
