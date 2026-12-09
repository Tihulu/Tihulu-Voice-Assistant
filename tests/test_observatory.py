# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Observatory contract tests: an agency name plans an operation, runs none."""
import json
import unittest

from tihulu_jarvis.observatory import (
    AGENCIES, STAGES, Operation, owed_grant, plan,
)
from tihulu_jarvis.voice.m1 import Hold


class PlanTests(unittest.TestCase):
    def test_a_named_agency_plans_the_ordered_stages(self):
        operation = plan("ESA", " Ultraviolet survey of M31 ")
        self.assertEqual(operation.agency, "esa")
        self.assertEqual(operation.objective, "Ultraviolet survey of M31")
        self.assertEqual([stage.name for stage in operation.stages], list(STAGES))

    def test_every_listed_agency_plans_the_same_contract(self):
        for agency in AGENCIES:
            with self.subTest(agency=agency):
                operation = plan(agency, "a stated objective")
                self.assertEqual([s.name for s in operation.stages], list(STAGES))

    def test_an_unlisted_agency_is_refused_not_guessed(self):
        for agency in ("", "unknown-archive", "esa-archive", 7, None):
            with self.subTest(agency=agency):
                with self.assertRaisesRegex(Hold, "observatory_unknown_agency"):
                    plan(agency, "an objective")

    def test_an_unstated_objective_is_refused(self):
        for objective in ("", "   ", None, 42):
            with self.subTest(objective=objective):
                with self.assertRaisesRegex(Hold, "observatory_objective_required"):
                    plan("nasa", objective)

    def test_the_grants_match_the_public_stage_contract(self):
        operation = plan("scix", "a stated objective")
        grants = {stage.name: stage.grant for stage in operation.stages}
        self.assertEqual(grants, {
            "query": "none",
            "fetch": "owner_target",
            "parse": "none",
            "reduce": "none",
            "visualize": "none",
            "evidence": "owner_review",
        })


class OwedGrantTests(unittest.TestCase):
    def operation(self, completed=()):
        return plan("nasa", "a stated objective"), completed

    def test_a_fresh_plan_owes_the_target_grant_first(self):
        operation, _ = self.operation()
        self.assertEqual(owed_grant(operation), "owner_target")

    def test_the_review_grant_surfaces_at_the_evidence_stage(self):
        operation, done = self.operation(("query", "fetch", "parse", "reduce", "visualize"))
        self.assertEqual(owed_grant(operation, done), "owner_review")

    def test_a_complete_plan_owes_nothing(self):
        operation, done = self.operation(STAGES)
        self.assertIsNone(owed_grant(operation, done))

    def test_an_unknown_completed_stage_is_ignored(self):
        operation, done = self.operation(("query", "not-a-stage", 3))
        self.assertEqual(owed_grant(operation, done), "owner_target")

    def test_a_foreign_object_is_refused(self):
        with self.assertRaisesRegex(Hold, "observatory_operation_required"):
            owed_grant({"agency": "nasa"})


class OperationDataTests(unittest.TestCase):
    def test_the_plan_is_bounded_plain_data(self):
        operation = plan("eso", "a stated objective")
        payload = {
            "agency": operation.agency,
            "objective": operation.objective,
            "stages": [[stage.name, stage.grant] for stage in operation.stages],
        }
        self.assertEqual(json.loads(json.dumps(payload, sort_keys=True)), payload)

    def test_the_digest_moves_with_the_objective(self):
        first = plan("esa", "first objective").digest()
        second = plan("esa", "second objective").digest()
        self.assertEqual(len(first), 64)
        self.assertNotEqual(first, second)
        self.assertEqual(plan("esa", "first objective").digest(), first)

    def test_the_module_exposes_no_execution_entry_point(self):
        from tihulu_jarvis import observatory
        public = {name.lower() for name in dir(observatory) if not name.startswith("_")}
        for forbidden in ("run", "execute", "fetch", "search", "query", "apply"):
            self.assertNotIn(forbidden, public,
                             "the planner must not execute: %s" % forbidden)