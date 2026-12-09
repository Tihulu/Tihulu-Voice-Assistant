# SPDX-License-Identifier: AGPL-3.0-only
"""Observatory visualize stage: the measured chart, pinned to its data.

The plan's `visualize` stage is the temperature engine's own standalone static
chart, called once for the reduced series. The stage adds nothing but the
digest: the chart is recorded against the exact series digest it was drawn
from, so a figure can never outlive the data it claims to show. Color choice
stays the engine's bounded set.
"""
import hashlib

from .temperature_engine import COLORS, render_svg
from .voice.m1 import Hold


def chart(series, color="blue"):
    """The standalone chart bytes for one reduced series, with both digests."""
    if not hasattr(series, "input_sha256") or not hasattr(series, "points"):
        raise Hold("visualize_series_required")
    if color not in COLORS:
        raise Hold("visualize_unknown_color")
    data = render_svg(series, color=color)
    if not isinstance(data, bytes) or b"<svg" not in data:
        raise Hold("visualize_no_chart")
    return {"series_sha256": series.input_sha256,
            "chart_sha256": hashlib.sha256(data).hexdigest(),
            "bytes": data, "color": color}