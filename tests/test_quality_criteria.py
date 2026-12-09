# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Criteria-linter tests: a criterion states what is proven, or it fails."""
import unittest

from tihulu_jarvis.quality_criteria import lint

GOOD = ("A 1:1 crop of the hero prop under the key light shows contact shadows.",
        "The test log for the two window input case shows zero cross-window events.",
        "A still of the chat page at 360px shows the page menu, measured in the GTK suite.")


class LintTests(unittest.TestCase):
    def test_a_stated_criterion_passes(self):
        for criterion in GOOD:
            with self.subTest(criterion=criterion[:40]):
                self.assertEqual(lint([criterion])["status"], "PASS")

    def test_a_list_of_good_criteria_passes(self):
        self.assertEqual(lint(GOOD)["status"], "PASS")
        self.assertEqual(lint(GOOD)["errors"], [])

    def test_an_adjective_only_criterion_fails_with_its_reason(self):
        for criterion in ("Cinematic.", "Premium feel.", "AAA quality.",
                          "It should look professional and stunning."):
            with self.subTest(criterion=criterion):
                report = lint([criterion])
                self.assertEqual(report["status"], "FAIL")
                self.assertIn("criterion_0_adjective_only", report["errors"])

    def test_an_adjective_next_to_evidence_is_not_adjective_only(self):
        # "Cinematic" may ride along as a mood word when evidence is stated.
        self.assertEqual(lint(["A cinematic 1:1 crop of the hero prop under the key "
                               "light shows contact shadows."])["status"], "PASS")

    def test_a_criterion_without_evidence_fails(self):
        report = lint(["The chat page at 360px shows the page menu."])
        self.assertEqual(report["status"], "FAIL")
        self.assertIn("criterion_0_no_evidence", report["errors"])

    def test_a_criterion_without_a_place_fails(self):
        report = lint(["The test log shows zero unexpected failures."])
        self.assertEqual(report["status"], "FAIL")
        self.assertIn("criterion_0_no_place", report["errors"])

    def test_a_mixed_list_reports_each_bad_index(self):
        report = lint([GOOD[0], "Cinematic.", GOOD[1], ""])
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["errors"], ["criterion_1_adjective_only",
                                            "criterion_3_empty"])

    def test_a_bad_container_is_refused(self):
        for criteria in ("criterion", 7, None, (), [GOOD[0]] * 25):
            with self.subTest(criteria=type(criteria).__name__):
                report = lint(criteria)
                self.assertEqual(report["status"], "FAIL")
                self.assertTrue(report["errors"])

    def test_an_oversized_criterion_is_refused(self):
        report = lint(["x" * 600])
        self.assertEqual(report["status"], "FAIL")
        self.assertIn("criterion_0_too_large", report["errors"])