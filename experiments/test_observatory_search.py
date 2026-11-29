# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from dataclasses import replace
from hashlib import sha256
from json import loads

from gateway import Refused
from observatory_search import Cone, MISSION_ROUTES, Observation, SearchReceipt, plan_search, summarize


class ObservatorySearchTests(unittest.TestCase):
    def setUp(self):
        self.cone = Cone(83.633, 22.0145, 0.1, 3)
        self.missions = ("gaia", "jwst", "chandra", "suzaku")
        self.versions = {i: "fixture-v1" for m in self.missions for i in MISSION_ROUTES[m]}
        self.legs = plan_search(self.cone, self.missions, self.versions, public_opt_in=True)

    def test_mission_and_source_bind_exact_separate_query(self):
        self.assertEqual(len(self.legs), 7)
        targets = set()
        for leg in self.legs:
            q = loads(leg.query)
            self.assertEqual((q["mission"], q["source_intent"]), (leg.mission, leg.intent))
            self.assertEqual(dict(leg.call.args)["query_digest"], sha256(leg.query).hexdigest())
            targets.add(leg.query)
        self.assertEqual(len(targets), 7)
        self.assertEqual(sum(leg.intent == "heasarc_observations" for leg in self.legs), 2)

    def test_bounds_and_explicit_public_scope(self):
        with self.assertRaises(Refused):
            plan_search(self.cone, self.missions, self.versions)
        for cone in (Cone(360, 0, 1), Cone(0, 91, 1), Cone(0, 0, 3),
                     Cone(float("nan"), 0, 1), Cone(True, 0, 1),
                     Cone(0, 0, 1, 1001), Cone(0, 0, 1, True)):
            with self.assertRaises(Refused):
                plan_search(cone, self.missions, self.versions, public_opt_in=True)
        for missions, versions in ((("unknown",), {}), (("gaia", "gaia"), self.versions),
                                   (self.missions, {}), (self.missions, dict(self.versions, extra="v"))):
            with self.assertRaises(Refused):
                plan_search(self.cone, missions, versions, public_opt_in=True)

    def receipt(self, leg, status="complete", rows=()):
        return SearchReceipt(leg.mission, leg.intent, sha256(leg.query).hexdigest(), status, rows)

    def test_distinguishes_empty_complete_failed_truncated_and_not_searched(self):
        row = Observation("collection1", "obs1", "prod1")
        result = summarize(self.legs, (self.receipt(self.legs[0]),
                                       self.receipt(self.legs[1], "failed"),
                                       self.receipt(self.legs[2], "truncated", (row,))))
        self.assertEqual([r[1] for r in result],
                         ["complete", "failed", "truncated"] + ["not_searched"] * 4)
        self.assertEqual(result[2][2], (row,))

    def test_receipt_mission_source_digest_and_count_must_match(self):
        r = self.receipt(self.legs[0])
        row = Observation("collection1", "obs1", "prod1")
        for bad in (replace(r, mission="jwst"), replace(r, intent="vo_registry"),
                    replace(r, query_digest="0" * 64), replace(r, status="unknown"),
                    replace(r, status="failed", rows=(row,)),
                    replace(r, rows=(row, row)), replace(r, rows=(row,) * 4),
                    replace(r, rows=(Observation("c", "obs", "https://bad.example/"),))):
            with self.assertRaises(Refused):
                summarize(self.legs, (bad,))
        with self.assertRaises(Refused):
            summarize(self.legs, (r, r))

    def test_rejects_tampered_plan_and_preserves_source_identity(self):
        leg = self.legs[0]
        for bad in (replace(leg, mission="jwst"), replace(leg, query=b"{}"),
                    replace(leg, call=self.legs[1].call)):
            with self.assertRaises(Refused):
                summarize((bad,), ())
        row = Observation("c", "obs", "prod")
        result = summarize(self.legs, tuple(self.receipt(l, rows=(row,)) for l in self.legs))
        self.assertEqual(len(result), 7)
        self.assertTrue(all(r[2] == (row,) for r in result))
