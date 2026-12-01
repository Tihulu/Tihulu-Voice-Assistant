# SPDX-License-Identifier: AGPL-3.0-only
"""Read and draw supplied normalized positions. No file I/O or integration."""
import csv
import io
from decimal import Context, Decimal, InvalidOperation

from .temperature_engine import MAX_BYTES, MAX_ROWS, NUMBER
from .voice.m1 import Hold

HEADER = b"step,time,x,y"
MAX_CELL = 64
# Decimal orders of magnitude accepted for each finite measurement.
MAX_ORDER = 512


def has_orbit_header(data):
    start = 3 if data.startswith(b"\xef\xbb\xbf") else 0
    end = start + len(HEADER)
    return data[start:end] == HEADER and data[end:end + 1] in (b"", b"\r", b"\n")


def _number(cell):
    value = cell.strip()
    if len(value) > MAX_CELL or not NUMBER.fullmatch(value):
        raise Hold("csv_invalid_number")
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise Hold("csv_trajectory_range") from None
    if not number.is_finite() or abs(number.adjusted()) > MAX_ORDER:
        raise Hold("csv_trajectory_range")
    return number


def parse_trajectory(data, *, cancelled=lambda: False):
    """Keep the supplied row order; step and time need not be evenly spaced."""
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_BYTES:
        raise Hold("csv_invalid_size")
    if not has_orbit_header(data):
        raise Hold("csv_invalid_header")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Hold("csv_invalid_encoding") from None
    rows = csv.reader(io.StringIO(text, newline=""), strict=True)
    next(rows)
    samples = []
    try:
        for row in rows:
            if cancelled():
                raise Hold("analysis_cancelled")
            if len(samples) >= MAX_ROWS:
                raise Hold("csv_too_many_rows")
            if len(row) != 4:
                raise Hold("csv_invalid_row")
            step = row[0].strip()
            if len(step) > MAX_CELL or not step.isascii() or not step.isdecimal():
                raise Hold("csv_invalid_number")
            step = int(step)
            time, x, y = map(_number, row[1:])
            if samples and (step <= samples[-1][0] or time <= samples[-1][1]):
                raise Hold("csv_trajectory_order")
            samples.append((step, time, x, y))
    except csv.Error:
        raise Hold("csv_malformed") from None
    if not samples:
        raise Hold("csv_empty")
    return tuple(samples)


def trajectory_svg(samples, *, cancelled=lambda: False):
    """Center both axes in a square, with one common position unit per pixel."""
    xs = [x for _, _, x, _ in samples]
    ys = [y for _, _, _, y in samples]
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    # Even the difference between opposite extrema, or between two nearby
    # 64-digit measurements, is exact over the admitted decimal range.
    exact = Context(prec=2 * MAX_ORDER + MAX_CELL + 2)
    display = Context(prec=24)
    width, height = exact.subtract(xmax, xmin), exact.subtract(ymax, ymin)
    span = max(width, height) or Decimal(1)
    x_start = 50 + 110 * (1 - float(display.divide(width, span)))
    y_start = 242 - 110 * (1 - float(display.divide(height, span)))
    coordinates = []
    for _, _, x, y in samples:
        if cancelled():
            raise Hold("analysis_cancelled")
        px = x_start + 220 * float(display.divide(exact.subtract(x, xmin), span))
        py = y_start - 220 * float(display.divide(exact.subtract(y, ymin), span))
        coordinates.append(f"{px:.3f},{py:.3f}")
    marks = []
    for position in (coordinates[0], coordinates[-1]):
        x, y = position.split(",")
        marks.append(f'<circle cx="{x}" cy="{y}" r="2.5" fill="#2563eb"/>')
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="280" viewBox="0 0 300 280">'
        '<rect width="300" height="280" fill="white"/>'
        '<path d="M136 256h40l-7-4m7 4-7 4 M32 152v-40l-4 7m4-7 4 7" fill="none" stroke="#374151"/>'
        '<g font-family="sans-serif" font-size="14" fill="#111827">'
        '<text x="183" y="260">x</text><text x="28" y="104">y</text></g>'
        f'<polyline points="{" ".join(coordinates)}" fill="none" stroke="#2563eb" stroke-width="2"/>'
        + "".join(marks) + "</svg>"
    ).encode("ascii")
