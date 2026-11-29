# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from dataclasses import replace
from compute_efficiency import Measurement, select
from gateway import Refused


class EfficiencyTests(unittest.TestCase):
    def setUp(self):
        self.m = Measurement("one", "a" * 64, "energy_error", 2, 10, 64, 100, 500)

    def choose(self, rows, objective="energy"):
        return select(rows, "a" * 64, "energy_error", max_error_ppb=5,
                      max_memory_mib=128, max_output_bytes=200,
                      max_elapsed_ms=30, objective=objective)

    def test_energy_requires_measurement_and_scientific_accuracy(self):
        other = replace(self.m, candidate="two", energy_millijoules=100)
        inaccurate = replace(self.m, candidate="bad", error_ppb=6, energy_millijoules=1)
        unknown = replace(self.m, candidate="unknown", energy_millijoules=None)
        chosen, excluded = self.choose((self.m, other, inaccurate, unknown))
        self.assertEqual(chosen, other)
        self.assertEqual(excluded, (("bad", "constraint_exceeded"), ("unknown", "energy_unknown")))
        self.assertIsNone(self.choose((unknown,))[0])

    def test_no_comparison_of_other_workloads_or_duplicate_evidence(self):
        for bad in (replace(self.m, workload_digest="b" * 64),
                    replace(self.m, error_metric="other"),
                    replace(self.m, elapsed_ms=True)):
            with self.assertRaises(Refused):
                self.choose((bad,))
        with self.assertRaises(Refused):
            self.choose((self.m, self.m))

    def test_latency_and_memory_respect_wall_and_output_caps(self):
        fast = replace(self.m, candidate="fast", elapsed_ms=1, output_bytes=201)
        small = replace(self.m, candidate="small", peak_memory_mib=8, elapsed_ms=31)
        for objective in ("latency", "memory"):
            self.assertEqual(self.choose((self.m, fast, small), objective)[0], self.m)
