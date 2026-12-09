# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Draft items: the completed work the collect button can gather."""
import hashlib
import tempfile
import unittest
from pathlib import Path

from tihulu_jarvis.analysis_controller import AnalysisController, Context
from tihulu_jarvis.orbit_engine import integrate_orbits
from tihulu_jarvis.orbit_model import SolverSettings
from tihulu_jarvis.orbit_record import SavedOrbit
from tihulu_jarvis.paper_draft import assemble
from tihulu_jarvis.paper_draft_items import from_orbit, from_temperature
from tihulu_jarvis.voice.m1 import Hold

DATA = b"time_s,temperature_c\r\n0,-0.0\r\n1,21.000000000000004\r\n2.5,-4.75\r\n"
MODEL = (b'{"model":"fixed-central-mass","frame":"central-inertial-xy","units":"normalized",'
         b'"mu":1,"epoch":0,"end_time":51,"states":[[1,0,0,1],[4,0,0,0.5]]}')


def temperature_evidence():
    tmp = tempfile.TemporaryDirectory()
    path = Path(tmp.name).resolve() / "measurement.csv"
    path.write_bytes(DATA)
    grants = {("selected_csv_analysis", str(path))}
    controller = AnalysisController(lambda ctx, action, target: (action, target) in grants)
    controller.activate(Context("session", "private", 1, "LOCAL_ONLY"))
    root = controller.analyze_selected(str(path))
    grants.add(("artifact_read", root))
    return controller.paper_evidence(root), tmp


def orbit_record():
    solution = integrate_orbits(MODEL, hashlib.sha256(MODEL).hexdigest(), SolverSettings(),
                                checkpoint=lambda: None)
    return SavedOrbit(file_sha256=hashlib.sha256(MODEL).hexdigest(), job_id="job-1",
                      artifact_id="orbit-artifact-1", solution=solution)


class ItemTests(unittest.TestCase):
    def test_a_temperature_measurement_becomes_one_item(self):
        evidence, tmp = temperature_evidence()
        self.addCleanup(tmp.cleanup)
        item = from_temperature(evidence, "Giriş\r\n", 0, 1)
        self.assertEqual(item.kind, "temperature-table")
        self.assertTrue(item.title.startswith("Temperature series "))
        self.assertTrue(item.preview.replacement_bytes)

    def test_an_orbit_record_becomes_one_item(self):
        item = from_orbit(orbit_record(), "Giriş\r\n", 0, 1)
        self.assertEqual(item.kind, "orbit-methods")
        self.assertTrue(item.title.startswith("Orbit simulation "))
        self.assertIn(r"\paragraph{Orbit simulation}",
                      item.preview.replacement_bytes.decode("utf-8", "replace"))

    def test_the_two_kinds_assemble_into_one_draft(self):
        evidence, tmp = temperature_evidence()
        self.addCleanup(tmp.cleanup)
        draft = assemble([from_temperature(evidence, "Giriş\r\n", 0, 1),
                          from_orbit(orbit_record(), "Giriş\r\n", 0, 2)])
        self.assertEqual([entry["kind"] for entry in draft.manifest()],
                         ["temperature-table", "orbit-methods"])

    def test_a_foreign_object_is_refused_by_name(self):
        for foreign in ("evidence", 7, None, {"selected": {}}):
            with self.subTest(foreign=type(foreign).__name__):
                with self.assertRaisesRegex(Hold, "draft_item_evidence_required"):
                    from_temperature(foreign, "", 0, 1)
        for foreign in ("record", 7, None, {"solution": {}}):
            with self.subTest(foreign=type(foreign).__name__):
                with self.assertRaisesRegex(Hold, "draft_item_record_required"):
                    from_orbit(foreign, "", 0, 1)

    def test_the_producers_own_refusals_pass_through(self):
        evidence, tmp = temperature_evidence()
        self.addCleanup(tmp.cleanup)
        with self.assertRaises(Hold):
            from_temperature(evidence, "x" * (256 * 1024 + 2), 0, 1)