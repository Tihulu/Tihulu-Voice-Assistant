# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import importlib.util
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from tihulu_jarvis import analysis_controller as ac, analysis_export, files
from tihulu_jarvis.voice.m1 import Hold
from test_fits_image import exposure


class FitsJobTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "a.fits"
        data = exposure()
        self.path.write_bytes(data)
        self.path.with_name("b.fits").write_bytes(data)
        self.folder = files.list_dir(tmp.name)
        self.selection = ac.FitsSelection(self.folder, self.folder.entries[0],
                                         hashlib.sha256(data).hexdigest(), ("SCI", 2))
        self.context = ac.Context("test", "p", 1, "LOCAL_ONLY")
        self.grants = {("selected_fits_analysis", self.selection)}
        self.controller = ac.AnalysisController(
            lambda context, action, target: context == self.context and (action, target) in self.grants)
        self.controller.activate(self.context)

    def test_sibling_selector_and_recreated_review_have_no_inherited_grant(self):
        for other in (replace(self.selection, entry=self.folder.entries[1]),
                      replace(self.selection, extension=("SCI", 1)), replace(self.selection)):
            with self.assertRaisesRegex(Hold, "analysis_not_authorized"):
                with self.controller.selected_fits_job(other):
                    self.fail("reserved without the exact grant")
        with self.assertRaisesRegex(Hold, "fits_invalid_extension"):
            replace(self.selection, extension=("SCI", True))

    def test_revoke_or_cancel_before_claim_never_opens_the_file(self):
        with patch.object(ac, "read_reviewed_bytes") as reader:
            for cancel in (False, True):
                selection = replace(self.selection)
                grant = ("selected_fits_analysis", selection)
                self.grants.add(grant)
                with self.controller.selected_fits_job(selection) as job:
                    if cancel:
                        self.controller.cancel()
                    else:
                        self.grants.remove(grant)
                    with self.assertRaisesRegex(Hold, "analysis_cancelled|analysis_not_authorized"):
                        self.controller.run_job(job)
            reader.assert_not_called()

    @unittest.skipUnless(importlib.util.find_spec("astropy") and importlib.util.find_spec("numpy"),
                         "optional FITS runtime unavailable")
    def test_one_observed_publication_per_review_and_prior_result_survives_change(self):
        c = self.controller
        for version, median in ((1, 2600), (2, 110)):
            selection = replace(self.selection, extension=("SCI", version))
            self.grants.add(("selected_fits_analysis", selection))
            with c.selected_fits_job(selection) as job, c.observe_reserved_job(job) as obs:
                ident = c.run_job(job)
                obs.check_id(ident)
                with self.assertRaisesRegex(Hold, "analysis_cancelled"):
                    c.run_job(job)
                with self.assertRaisesRegex(Hold, "analysis_not_authorized"):
                    c.get(ident)
                self.grants.add(("artifact_read", ident))
                result = c.get(ident)
                c.check_publication(job, result)
                self.assertEqual(result.task_id, job.id)
                receipt = json.loads(result.receipt_json)
                self.assertEqual((receipt["source_sha256"], receipt["extver"], receipt["median"],
                                  receipt["unit"]), (selection.expected_sha256, version, median, "Jy"))
                with self.assertRaisesRegex(Hold, "analysis_invalid_lineage"):
                    c.check_publication(job, replace(result))
            with self.assertRaisesRegex(Hold, "fits_selection_already_reserved"):
                with c.selected_fits_job(selection):
                    self.fail("review dispatched twice")
        self.grants.add(("artifact_recolor", ident))
        with self.assertRaisesRegex(Hold, "analysis_unsupported_artifact"):
            c.recolor(ident, color="green")
        with self.assertRaisesRegex(Hold, "export_invalid_artifact"):
            analysis_export.encode(result, "data")
        with self.assertRaisesRegex(Hold, "analysis_invalid_lineage"):
            c.paper_evidence(ident)
        with c.selected_fits_job(self.selection) as job, c.observe_reserved_job(job) as obs:
            self.path.write_bytes(exposure(pixels=(10,) * 6))
            with self.assertRaisesRegex(Hold, "file_changed"):
                c.run_job(job)
            with self.assertRaisesRegex(Hold, "analysis_invalid_lineage"):
                obs.check_id(ident)
        self.assertIs(c.get(ident), result)
        self.assertEqual(len(c._artifacts), 2)

    def test_permission_lost_during_measurement_or_wrong_receipt_cannot_publish(self):
        for outcome in ("revoke", "wrong selector", "wrong digest"):
            selection = replace(self.selection)
            grant = ("selected_fits_analysis", selection)
            self.grants.add(grant)

            def finish(data, digest, extension):
                if outcome == "revoke":
                    self.grants.remove(grant)
                return {"source_sha256": "0" * 64 if outcome == "wrong digest" else digest,
                        "extname": extension[0], "extver": 1 if outcome == "wrong selector" else extension[1]}

            with self.subTest(outcome=outcome), self.controller.selected_fits_job(selection) as job:
                with patch.object(ac, "inspect_image", side_effect=finish):
                    with self.assertRaisesRegex(Hold, "analysis_not_authorized|analysis_invalid_lineage"):
                        self.controller.run_job(job)
            self.assertFalse(self.controller.busy)
            self.assertFalse(self.controller._artifacts)

    def test_file_replaced_after_read_cannot_publish_even_when_bytes_match(self):
        def finish(data, digest, extension):
            replacement = self.path.with_name("replacement")
            replacement.write_bytes(data)
            replacement.replace(self.path)
            return {"source_sha256": digest, "extname": extension[0], "extver": extension[1]}

        with self.controller.selected_fits_job(self.selection) as job:
            with patch.object(ac, "inspect_image", side_effect=finish):
                with self.assertRaisesRegex(Hold, "file_changed"):
                    self.controller.run_job(job)
        self.assertFalse(self.controller._artifacts)
