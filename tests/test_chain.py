# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""The full Observatory chain: an agency name to a reviewed evidence record.

Six stages, every handoff digest-linked, the last two stages measured against
the engine that already exists. This is the journey the roadmap asked for,
executed on local material with no network and no second engine.
"""
import unittest

from tihulu_jarvis.observatory import owed_grant, plan
from tihulu_jarvis.observatory_evidence import assemble
from tihulu_jarvis.observatory_parse import parse
from tihulu_jarvis.observatory_reduce import bridge
from tihulu_jarvis.observatory_visualize import chart
from tihulu_jarvis.temperature_engine import analyze_temperature

FETCHED = b"time_s,temperature_c\n0,20.5\n1,21.0\n2,20.75\n"


class ChainTests(unittest.TestCase):
    def test_the_six_stages_close_with_digest_linked_handoffs(self):
        operation = plan("nasa", "a stated objective")
        rows = [row.split(",") for row in
                [line for line in FETCHED.decode("utf-8").split("\n") if line][1:]]
        table = parse(FETCHED, "csv-2col")
        reduced = bridge(table, rows)
        series = analyze_temperature(reduced["bytes"])
        drawn = chart(series)
        record = assemble(operation.agency, operation.objective, (
            ("query", "f" * 64),
            ("fetch", "e" * 64),
            ("parse", table.digest()),
            ("reduce", reduced["data_sha256"]),
            ("visualize", drawn["chart_sha256"]),
            ("evidence", "0" * 64),
        ))
        self.assertEqual([entry["stage"] for entry in record.manifest()],
                         ["query", "fetch", "parse", "reduce", "visualize", "evidence"])
        self.assertEqual(series.input_sha256, reduced["data_sha256"])
        self.assertEqual(drawn["series_sha256"], series.input_sha256)
        self.assertEqual(owed_grant(operation, ("query",)), "owner_target")

    def test_every_handoff_agrees_on_the_same_fetched_bytes(self):
        rows = [row.split(",") for row in
                [line for line in FETCHED.decode("utf-8").split("\n") if line][1:]]
        table = parse(FETCHED, "csv-2col")
        reduced = bridge(table, rows)
        series = analyze_temperature(reduced["bytes"])
        # The engine digests exactly the bytes the reduce stage handed over.
        self.assertEqual(series.input_sha256, reduced["data_sha256"])
        # The chart pins the series digest it was drawn from.
        self.assertEqual(chart(series)["series_sha256"], series.input_sha256)
