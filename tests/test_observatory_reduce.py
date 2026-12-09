# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Observatory reduce-stage tests: the parsed table reaches a measured engine."""
import unittest

from tihulu_jarvis.observatory_parse import parse
from tihulu_jarvis.observatory_reduce import bridge
from tihulu_jarvis.temperature_engine import analyze_temperature, temperature_points
from tihulu_jarvis.voice.m1 import Hold

FETCHED = b"time_s,temperature_c\n0,20.5\n1,21.0\n2,20.75\n"


class BridgeTests(unittest.TestCase):
    def rows(self, payload=FETCHED):
        text = payload.decode("utf-8")
        lines = [line for line in text.split("\n") if line != ""]
        return [line.split(",") for line in lines[1:]]

    def test_a_parsed_table_becomes_the_engine_normalized_bytes(self):
        table = parse(FETCHED, "csv-2col")
        built = bridge(table, self.rows())
        self.assertEqual(built["rows"], 3)
        self.assertEqual(len(built["data_sha256"]), 64)
        self.assertTrue(built["bytes"].startswith(b"time_s,temperature_c\n"))
        self.assertIn(b"20.75", built["bytes"])

    def test_the_measured_engine_consumes_the_bridged_bytes(self):
        table = parse(FETCHED, "csv-2col")
        built = bridge(table, self.rows())
        points = tuple(temperature_points(built["bytes"]))
        self.assertEqual(len(points), 3)
        self.assertEqual(points[0], (0.0, 20.5))
        series = analyze_temperature(built["bytes"])
        self.assertEqual(series.input_sha256, built["data_sha256"])
        self.assertAlmostEqual(series.mean_c, (20.5 + 21.0 + 20.75) / 3, places=9)

    def test_the_stage_chain_is_measured_end_to_end(self):
        # fetch bytes → parse → bridge → engine, with digests at every handoff.
        table = parse(FETCHED, "csv-2col")
        built = bridge(table, self.rows())
        series = analyze_temperature(built["bytes"])
        self.assertEqual(series.input_sha256,
                         built["data_sha256"])
        self.assertEqual(series.points[0][0], 0.0)
        self.assertEqual(len(series.points), table.rows)

    def test_a_non_monotone_time_column_is_refused_by_the_reduce_stage(self):
        payload = b"time_s,temperature_c\n1,20.5\n0,21.0\n2,20.75\n"
        table = parse(payload, "csv-2col")
        with self.assertRaisesRegex(Hold, "reduce_time_not_increasing"):
            bridge(table, self.rows(payload))

    def test_a_shape_or_count_change_is_refused(self):
        table = parse(FETCHED, "csv-2col")
        with self.assertRaisesRegex(Hold, "reduce_row_count_changed"):
            bridge(table, self.rows()[:-1])
        with self.assertRaisesRegex(Hold, "reduce_row_shape"):
            bridge(table, [["0", "1", "2"], ["1", "2", "3"], ["2", "3", "4"]])
        with self.assertRaisesRegex(Hold, "reduce_empty_table"):
            bridge(table, [])

    def test_a_foreign_table_or_row_is_refused(self):
        for foreign in ("table", 7, None, {"schema": "csv-2col"}):
            with self.subTest(foreign=type(foreign).__name__):
                with self.assertRaisesRegex(Hold, "reduce_table_required"):
                    bridge(foreign, [["0", "1"]])


class SchemaTests(unittest.TestCase):
    def test_a_schema_with_the_wrong_columns_is_refused(self):
        table = parse(b"other,label\n0,1\n", "csv-ncol")
        with self.assertRaisesRegex(Hold, "reduce_schema_not_engine_columns"):
            bridge(table, [["0", "1"]])