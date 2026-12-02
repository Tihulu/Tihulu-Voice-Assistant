# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import importlib.util
import json
import tempfile
from pathlib import Path
from threading import Event
import unittest
from unittest.mock import patch

from test_desktop import DesktopFixture
from tihulu_jarvis import analysis_controller as ac, files, profiles
from tihulu_jarvis.voice.m1 import Hold


class FolderFitsReviewTests(DesktopFixture):
    def setUp(self):
        super().setUp()
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        for name in ("a.fits", "b.fits"):
            (self.root / name).write_bytes(b"synthetic row for permission checks")
        self.view = self.ui.chat_files

    def select(self, *rules):
        profile = profiles.Profile(id="fits-test", name="FITS tests", based_on_mode="LOCAL_ONLY",
                                   filesystem_rules=rules)
        self.ui.store.save(profile)
        self.ui.activate_profile(profile.id)
        self.view.start(str(self.root))
        self.until(lambda: not self.ui.busy)
        self.view.entries.set_active_id("0")

    def prepare(self):
        result = []

        async def run(epoch):
            result.append(await self.view.prepare_fits_review(epoch, ("SCI", 2)))

        self.ui.submit(run, kind="file_research", label="Review synthetic FITS row")
        self.until(lambda: not self.ui.busy)
        return result

    @unittest.skipUnless(importlib.util.find_spec("astropy") and importlib.util.find_spec("numpy"),
                         "optional FITS runtime unavailable")
    def test_confirmed_fits_uses_its_own_scope_and_observed_receipt(self):
        import numpy as np
        from astropy.io import fits

        data = np.array([[100, 110, -32768], [120, 125, 105]], dtype=np.int16)
        image = fits.ImageHDU(data=data, name="SCI", ver=2)
        image.header["BUNIT"], image.header["BLANK"] = "Jy", -32768
        path = self.root / "a.fits"
        fits.HDUList([fits.PrimaryHDU(), image]).writeto(path, overwrite=True)
        self.select(profiles.Rule("filesystem_read", ("csv_analysis",), profiles.DENY))
        selection, = self.prepare()
        self.assertEqual(selection.expected_sha256, hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertFalse(self.ui.analysis.grants)
        received = []
        self.view.confirm_fits_review(selection, received.append)
        self.until(lambda: not self.ui.busy)
        self.assert_no_failed_turn()
        artifact, = received
        receipt = json.loads(artifact.receipt_json)
        self.assertEqual((receipt["source_sha256"], receipt["extname"], receipt["extver"],
                          receipt["median"], receipt["unit"], receipt["finite_pixels"],
                          receipt["missing_pixels"]), (selection.expected_sha256, "SCI", 2, 110, "Jy", 5, 1))
        self.assertFalse(self.ui.analysis.grants)
        with self.assertRaisesRegex(Hold, "file_selection_changed"):
            self.view.confirm_fits_review(selection, received.append)
        self.assertEqual(self.ui.session.history, ())
        self.jan.assert_not_called()

    def test_cancel_reselection_stop_and_profile_change_invalidate_old_accept(self):
        self.select()
        reserve = self.ui.analysis.controller.selected_fits_job
        with patch.object(self.ui.analysis.controller, "selected_fits_job", wraps=reserve) as reserve:
            for change in ("dismiss", "reselect", "stop", "profile"):
                selection, = self.prepare()
                if change == "dismiss":
                    self.view.dismiss_fits_review(selection)
                elif change == "reselect":
                    self.view.entries.set_active_id("1")
                    self.view.entries.set_active_id("0")
                elif change == "stop":
                    self.ui.interrupt(False)
                else:
                    old = self.ui.active_profile()
                    self.ui.store._write(self.ui.store._path(old.id), profiles.Store._dump(old))
                with self.subTest(change=change), patch.object(self.ui, "submit") as submit:
                    with self.assertRaises(Hold):
                        self.view.confirm_fits_review(selection, self.fail)
                    submit.assert_not_called()
            reserve.assert_not_called()
        self.assertFalse(self.ui.analysis.grants)

    def test_profile_veto_refuses_before_read(self):
        self.select(profiles.Rule("filesystem_read", ("fits_analysis",), profiles.DENY))
        with patch.object(files, "read_reviewed_bytes") as read:
            self.assertEqual(self.prepare(), [])
            read.assert_not_called()
        self.assertEqual(self.ui.status.get_text(), "analysis_not_authorized")

    def test_scoped_ask_cannot_be_overridden_by_a_file_grant(self):
        self.select(profiles.Rule("filesystem_read", ("file",), profiles.ALLOW),
                    profiles.Rule("filesystem_read", ("file", "fits_analysis"), profiles.ASK))
        with patch.object(files, "read_reviewed_bytes") as read:
            self.assertEqual(self.prepare(), [])
            read.assert_not_called()
        self.assertEqual(self.ui.status.get_text(), "analysis_not_authorized")

    def test_row_change_during_measurement_prevents_publication(self):
        self.select()
        selection, = self.prepare()
        started, release = Event(), Event()
        results = []

        def delayed(data, digest, extension):
            started.set()
            if not release.wait(5):
                raise AssertionError("synthetic measurement timeout")
            return {"source_sha256": digest, "extname": extension[0], "extver": extension[1]}

        with patch.object(ac, "inspect_image", side_effect=delayed):
            self.view.confirm_fits_review(selection, results.append)
            try:
                self.until(started.is_set)
                self.view.entries.set_active_id("1")
            finally:
                release.set()
            self.until(lambda: not self.ui.busy)
        self.assertEqual(results, [])
        self.assertFalse(self.ui.analysis.grants)
        self.assertFalse(self.ui.analysis.controller._artifacts)
