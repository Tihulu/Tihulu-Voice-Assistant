# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from dataclasses import replace
from gateway import Refused
from stellar_candidates import Features, StellarRow, rank_analogs


class StellarCandidateTests(unittest.TestCase):
    def setUp(self):
        self.features = Features(0.8, 4.8, 5700, 0.02, 0.1, 80)
        self.ref = StellarRow("ref1", "gaia-dr3", "synthetic-corrected",
                              self.features, True, "known")

    def row(self, name, **changes):
        return replace(self.ref, source_id=name, **changes)

    def test_analogue_rank_never_claims_discovery(self):
        close = self.row("close", crossmatch="no_match_in_checked_catalogue")
        far = self.row("far", features=replace(self.features, teff_k=6500))
        unknown = self.row("unknown", crossmatch="not_checked")
        ranked, excluded = rank_analogs(self.ref, (far, unknown, close, self.ref,
                                                   self.row("poor", quality_ok=False)))
        self.assertEqual([r.source_id for r in ranked], ["close", "unknown", "far"])
        self.assertEqual(ranked[0].score, 0)
        self.assertTrue(all(r.status == "CATALOGUE_ANALOG_CANDIDATE" for r in ranked))
        self.assertEqual(ranked[0].crossmatch, "no_match_in_checked_catalogue")
        self.assertEqual(excluded, (("ref1", "reference_itself"), ("poor", "quality")))

    def test_quality_release_convention_and_duplicate_fence(self):
        row = self.row("a")
        for bad in (replace(row, release="other"), replace(row, convention="observed"),
                    replace(row, crossmatch="discovered"), replace(row, quality_ok=1)):
            with self.assertRaises(Refused):
                rank_analogs(self.ref, (bad,))
        with self.assertRaises(Refused):
            rank_analogs(self.ref, (row, row))
        with self.assertRaises(Refused):
            rank_analogs(replace(self.ref, quality_ok=False), (row,))

    def test_invalid_missing_and_nonfinite_features_refused(self):
        for bad in (float("nan"), float("inf"), None, True, -1):
            row = self.row("a", features=replace(self.features, teff_error_k=bad))
            with self.assertRaises(Refused):
                rank_analogs(self.ref, (row,))
        for floors in ((0, 1, 1), (1, 1), (True, 1, 1)):
            with self.assertRaises(Refused):
                rank_analogs(self.ref, (), floors=floors)

    def test_uncertainty_scaling_and_output_limit(self):
        a = self.row("a", features=replace(self.features, teff_k=6000))
        b = self.row("b", features=replace(self.features, teff_k=6000, teff_error_k=200))
        ranked, _ = rank_analogs(self.ref, (a, b), limit=1)
        self.assertEqual(ranked[0].source_id, "b")
        with self.assertRaises(Refused):
            rank_analogs(self.ref, (a, b), limit=True)
