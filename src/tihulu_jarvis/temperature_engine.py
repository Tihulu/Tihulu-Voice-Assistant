# SPDX-License-Identifier: AGPL-3.0-only
"""Deterministic R1 temperature-series engine, with no host or network I/O.

The caller must already hold an authorized, bounded snapshot of the selected
file. This module does not grant permissions, open paths or interpret prompts.
"""
import csv
import hashlib
import io
import math
import re
from dataclasses import dataclass

from .voice.m1 import Hold

MAX_BYTES = 262144
MAX_ROWS = 10000
MAX_MAGNITUDE = 1e12
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
COLORS = {"blue": "#2563eb", "green": "#15803d", "orange": "#c2410c", "purple": "#7e22ce"}


@dataclass(frozen=True)
class TemperatureSeries:
    input_sha256: str
    points: tuple[tuple[float, float], ...]
    mean_c: float
    minimum_c: float
    maximum_c: float
    delta_c: float
    duration_s: float

    @property
    def count(self):
        return len(self.points)


def _checkpoint(cancelled):
    if cancelled():
        raise Hold("analysis_cancelled")


def _number(value):
    value = value.strip()
    if len(value) > 64 or not NUMBER.fullmatch(value):
        raise Hold("csv_invalid_number")
    number = float(value)
    if not math.isfinite(number) or abs(number) > MAX_MAGNITUDE:
        raise Hold("csv_invalid_number")
    return number


def temperature_points(data: bytes, *, cancelled=lambda: False):
    """Yield the verified time_s,temperature_c pairs in increasing time order."""
    _checkpoint(cancelled)
    if not isinstance(data, bytes) or not data or len(data) > MAX_BYTES:
        raise Hold("csv_invalid_size")
    if b"\x00" in data:
        raise Hold("csv_invalid_encoding")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Hold("csv_invalid_encoding") from None
    rows = csv.reader(io.StringIO(text, newline=""), strict=True)
    previous = None
    try:
        if next(rows, None) != ["time_s", "temperature_c"]:
            raise Hold("csv_invalid_header")
        for index, row in enumerate(rows):
            _checkpoint(cancelled)
            if index >= MAX_ROWS:
                raise Hold("csv_too_many_rows")
            if len(row) != 2:
                raise Hold("csv_invalid_row")
            t, c = map(_number, row)
            if previous is not None and t <= previous:
                raise Hold("csv_time_not_increasing")
            previous = t
            yield t, c
    except csv.Error:
        raise Hold("csv_malformed") from None
    if previous is None:
        raise Hold("csv_empty")


def analyze_temperature(data: bytes, *, cancelled=lambda: False):
    """Compute statistics from the complete validated series."""
    points = tuple(temperature_points(data, cancelled=cancelled))
    values = [c for _, c in points]
    result = TemperatureSeries(
        hashlib.sha256(data).hexdigest(), points,
        math.fsum(values) / len(values), min(values), max(values),
        values[-1] - values[0], points[-1][0] - points[0][0],
    )
    _checkpoint(cancelled)
    return result


def _tick_label(value):
    """Keep familiar short labels when they identify the stored float."""
    short = format(value, ".6g")
    return short if float(short) == value else repr(value)


def render_svg(series: TemperatureSeries, *, color="blue",
               cancelled=lambda: False):
    """Produce a standalone static chart from trusted engine output.

    No embedded scripts, external references, user-controlled markup or
    filesystem output. Recoloring does not change the underlying data.
    """
    _checkpoint(cancelled)
    if not isinstance(color, str) or color not in COLORS:
        raise Hold("chart_invalid_color")
    if not isinstance(series, TemperatureSeries) or not series.points:
        raise Hold("chart_invalid_series")
    x0, x1 = series.points[0][0], series.points[-1][0]
    y0, y1 = series.minimum_c, series.maximum_c
    x_labels = [_tick_label(value) for value in (x0, x1)]
    y_labels = [_tick_label(value) for value in (y0, y1)]
    # Reserve eight pixels per 12 px monospace character, including sign
    # and exponent. Leave the ordinary reference chart at its original size.
    left = max(64, 32 + 8 * max(map(len, y_labels)))
    right = 604
    if x0 != x1:
        right = max(right, left + 8 * sum(map(len, x_labels)) + 8)
    middle = (left + right) / 2
    x_ticks = ([(middle, "middle", x_labels[0])] if x0 == x1 else
               [(left, "start", x_labels[0]), (right, "end", x_labels[1])])
    y_ticks = ([(149, y_labels[0])] if y0 == y1 else
               [(254, y_labels[0]), (44, y_labels[1])])
    x_text = "".join(f'<text x="{x:g}" y="272" text-anchor="{anchor}">{label}</text>'
                     for x, anchor, label in x_ticks)
    y_text = "".join(f'<text x="{left - 6}" y="{y}" dy=".35em" text-anchor="end">{label}</text>'
                     for y, label in y_ticks)
    tick_marks = "".join(f" M{x:g} 254 v4" for x, _, _ in x_ticks)
    tick_marks += "".join(f" M{left} {y} h-4" for y, _ in y_ticks)

    def project(t, c):
        x = left + (right - left) * ((t - x0) / (x1 - x0) if x1 != x0 else .5)
        y = 254 - 210 * ((c - y0) / (y1 - y0) if y1 != y0 else .5)
        return f"{x:.3f}", f"{y:.3f}"

    coords = []
    markers = []
    stroke = COLORS[color]
    for t, c in series.points:
        _checkpoint(cancelled)
        x, y = project(t, c)
        coords.append(f"{x},{y}")
        markers.append(f'<circle cx="{x}" cy="{y}" r="4" fill="{stroke}"/>')
    line = " ".join(coords)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="320" '
        'viewBox="0 0 640 320" role="img" aria-label="Temperature versus time">'
        '<desc>Markers show supplied samples. The line connects successive samples in time order.</desc>'
        '<rect width="640" height="320" fill="white"/>'
        '<g fill="#111827" font-family="sans-serif" font-size="12">'
        '<text x="320" y="22" text-anchor="middle">Temperature versus time</text>'
        f'<text x="{middle:g}" y="302" text-anchor="middle">Time (s)</text>'
        '<text x="14" y="150" transform="rotate(-90 14 150)" '
        'text-anchor="middle">Temperature (°C)</text>'
        f'<g font-family="monospace">{x_text}{y_text}</g></g>'
        f'<path d="M{left} 44 V254 H{right}{tick_marks}" stroke="#374151" fill="none"/>'
        f'<polyline points="{line}" stroke="{stroke}" stroke-width="2" fill="none"/>'
        f'{"".join(markers)}</svg>'
    )
    _checkpoint(cancelled)
    return svg.encode("utf-8")
