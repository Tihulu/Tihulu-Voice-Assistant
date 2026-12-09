# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Observatory parse-stage tests: fetched bytes validate or refuse, by name."""
import unittest

from tihulu_jarvis.observatory_parse import parse, reach
from tihulu_jarvis.voice.m1 import Hold

TWO = b"time,temperature\n0,20.5\n1,21.0\n2,20.75\n"
THREE = b"a,b,c\n1,2,3\n4,5,6\n"
RAGGED = b"time,temperature\n0,20.5\n1\n"
TEXTLIKE = b"time,label\n0,warm\n"
NO_UTF8 = b"time,temp\n0,\xff\xfe\n"


class ParseTests(unittest.TestCase):
    def test_a_two_column_numeric_payload_is_stated(self):
        table = parse(TWO, "csv-2col")
        self.assertEqual((table.schema, table.columns, table.rows, table.utf8),
                         ("csv-2col", ("time", "temperature"), 3, True))

    def test_an_n_column_payload_keeps_its_header(self):
        table = parse(THREE, "csv-ncol")
        self.assertEqual(table.columns, ("a", "b", "c"))
        self.assertEqual(table.rows, 2)

    def test_the_table_digest_moves_with_the_shape(self):
        first = parse(TWO, "csv-2col").digest()
        moved = parse(THREE, "csv-ncol").digest()
        self.assertEqual(len(first), 64)
        self.assertNotEqual(first, moved)
        self.assertEqual(parse(TWO, "csv-2col").digest(), first)

    def test_a_schema_mismatch_is_refused_by_name(self):
        for payload, schema, reason in (
            (THREE, "csv-2col", "observatory_schema_not_two_columns"),
            (RAGGED, "csv-ncol", "observatory_schema_ragged_row"),
            (TEXTLIKE, "csv-ncol", "observatory_schema_non_numeric"),
            (b"time,\n0,1\n", "csv-ncol", "observatory_schema_header_unnamed"),
            (b"", "csv-2col", "observatory_payload_empty"),
            (b"time,temperature\n0,20.5\n1,2\x00\n", "csv-2col", "observatory_schema_non_numeric"),
            (b"t,x\n0,1", "other-schema", "observatory_unknown_schema"),
        ):
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(Hold, reason):
                    parse(payload, schema)

    def test_a_non_bytes_payload_is_refused_rather_than_guessed(self):
        for payload in ("time,temperature\n0,1\n", 42, None, ["a", "b"]):
            with self.subTest(payload=type(payload).__name__):
                with self.assertRaisesRegex(Hold, "observatory_payload_must_be_bytes"):
                    parse(payload, "csv-2col")

    def test_a_non_utf8_payload_is_refused(self):
        with self.assertRaisesRegex(Hold, "observatory_payload_not_utf8"):
            parse(NO_UTF8, "csv-ncol")

    def test_an_oversized_payload_is_refused(self):
        with self.assertRaisesRegex(Hold, "observatory_payload_too_large"):
            parse(b"a,b\n" + b"1,2\n" * ((8 * 1024 * 1024 // 4) + 1), "csv-ncol")

    def test_a_header_only_payload_states_zero_rows(self):
        table = parse(b"a,b\n", "csv-ncol")
        self.assertEqual(table.rows, 0)
        self.assertEqual(table.columns, ("a", "b"))

    def test_scientific_notation_cells_are_numbers(self):
        table = parse(b"time,value\n0,1.5e-3\n1,-2E+4\n", "csv-2col")
        self.assertEqual(table.rows, 2)


class ReachTests(unittest.TestCase):
    def test_a_fetched_entry_states_its_digest_and_schema(self):
        entry = {"stage": "fetch", "after_sha256": "a" * 64, "schema": "csv-2col"}
        self.assertEqual(reach(entry), {"fetch": "a" * 64, "schema": "csv-2col"})

    def test_an_entry_that_is_not_a_fetch_is_refused(self):
        for entry in ("fetch", 7, None, ("stage", "fetch")):
            with self.subTest(entry=type(entry).__name__):
                with self.assertRaisesRegex(Hold, "observatory_stage_entry_required"):
                    reach(entry)
        with self.assertRaisesRegex(Hold, "observatory_stage_not_fetched"):
            reach({"stage": "query", "schema": "csv-2col"})