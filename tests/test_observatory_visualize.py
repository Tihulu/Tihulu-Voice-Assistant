# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Visualize-stage tests: the chart stays pinned to the data it came from."""
import unittest

from tihulu_jarvis.observatory_reduce import bridge
from tihulu_jarvis.observatory_visualize import chart
from tihulu_jarvis.observatory_parse import parse
from tihulu_jarvis.temperature_engine import analyze_temperature
from tihulu_jarvis.voice.m1 import Hold

FETCHED = b"time_s,temperature_c\n0,20.5\n1,21.0\n2,20.75\n"


def series_of():
    table = parse(FETCHED, "csv-2col")
    lines = [row for row in FETCHED.decode("utf-8").split("\n") if row]
    built = bridge(table, [row.split(",") for row in lines[1:]])
    return analyze_temperature(built["bytes"])


class ChartTests(unittest.TestCase):
    def test_the_chart_pins_both_digests(self):
        series = series_of()
        drawn = chart(series)
        self.assertEqual(len(drawn["chart_sha256"]), 64)
        self.assertEqual(drawn["series_sha256"], series.input_sha256)
        self.assertIn(b"<svg", drawn["bytes"])

    def test_recoloring_keeps_the_series_digest(self):
        series = series_of()
        blue = chart(series, "blue")
        red = chart(series, "green")
        self.assertEqual(blue["series_sha256"], red["series_sha256"])
        self.assertNotEqual(blue["chart_sha256"], red["chart_sha256"])

    def test_a_foreign_series_or_color_is_refused(self):
        with self.assertRaisesRegex(Hold, "visualize_series_required"):
            chart({"input_sha256": "a" * 64})
        with self.assertRaisesRegex(Hold, "visualize_unknown_color"):
            chart(series_of(), "chartreuse")
