# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import importlib.util
import json
import math
import tempfile
from pathlib import Path
from threading import Event
import unittest
from unittest.mock import patch

from test_desktop import DesktopFixture, FOLDER_RELIST_NOTICES, Gio, Gtk
from tihulu_jarvis import analysis_controller as ac, analysis_export, desktop, files, profiles
from tihulu_jarvis.voice.m1 import Hold


ORBIT_INPUT = (b'{"model":"fixed-central-mass","frame":"central-inertial-xy","units":"normalized",'
               b'"mu":1,"epoch":0,"end_time":51,"states":[[1,0,0,1],[4,0,0,0.5]]}')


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

    def write_images(self):
        import numpy as np
        from astropy.io import fits

        data = np.array([[100, 110, -32768], [120, 125, 105]], dtype=np.int16)
        image = fits.ImageHDU(data=data, name="SCI", ver=2)
        image.header["BUNIT"], image.header["BLANK"] = "Jy", -32768
        first = fits.ImageHDU(data=np.full((2, 3), 2600, dtype=np.int16), name="SCI", ver=1)
        first.header["BUNIT"] = "Jy"
        path = self.root / "a.fits"
        fits.HDUList([fits.PrimaryHDU(), first, image]).writeto(path, overwrite=True)
        return path

    @unittest.skipUnless(importlib.util.find_spec("astropy") and importlib.util.find_spec("numpy"),
                         "optional FITS runtime unavailable")
    def test_missing_unit_notice_names_the_selected_image_keyword(self):
        from astropy.io import fits

        with fits.open(self.write_images(), mode="update") as images:
            del images["SCI", 2].header["BUNIT"]
        self._choose_fits_row()
        self.text("Measure SCI,2 in the selected file")
        review = self.view.fits_review_host.get_first_child().get_first_child()
        self.click(review.get_next_sibling())
        self.until(lambda: not self.ui.busy)
        row = self.ui.board.rows[-1]
        self.assertEqual((row.state, row.reason), ("failed", "fits_missing_unit"))
        notice = self.ui.status.get_text()
        self.assertIn("BUNIT", notice)
        self.assertIn(self.view.tr("No new measurement", "Yeni bir ölçüm", "kein neues Messergebnis"), notice)
        self.assertTrue(self.ui.activity_list.get_first_child().get_child().get_text().endswith(notice))
        self.assertIsNone(self.view.fits_output.get_first_child())
        self.assertFalse(self.ui.analysis.grants)

    @unittest.skipUnless(importlib.util.find_spec("astropy") and importlib.util.find_spec("numpy"),
                         "optional FITS runtime unavailable")
    def test_confirmed_fits_uses_its_own_scope_and_observed_receipt(self):
        path = self.write_images()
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

    def open_review(self, selector):
        self.view.fits_options.set_expanded(True)
        self.view.fits_selector.set_text(selector)
        self.assertTrue(self.view.fits_review_button.get_mapped())
        self.click(self.view.fits_review_button)
        self.until(lambda: not self.ui.busy)
        self.assert_no_failed_turn()
        note = self.view.fits_review_host.get_first_child().get_first_child()
        return note, note.get_next_sibling(), note.get_next_sibling().get_next_sibling()

    def test_collapsed_measurement_focus_preserves_pending_review(self):
        self.select()
        panel = self.view.fits_options
        self.assertFalse(panel.get_expanded())
        self.assertTrue(self.view.close_button.grab_focus())
        self.assertTrue(self.ui.win.child_focus(Gtk.DirectionType.TAB_BACKWARD))
        self.assertIs(self.ui.win.get_focus(), panel)
        self.assertTrue(self.ui.win.child_focus(Gtk.DirectionType.TAB_FORWARD))
        self.assertIs(self.ui.win.get_focus(), self.view.close_button)

        note, approve, _ = self.open_review("SCI,2")
        fields = panel.get_child()
        panel.set_expanded(False)
        self.assertFalse(approve.get_mapped())
        panel.set_expanded(True)
        self.assertIs(panel.get_child(), fields)
        self.assertIs(fields.get_first_child().get_mnemonic_widget(), self.view.fits_selector)
        self.assertEqual(self.view.fits_selector.get_text(), "SCI,2")
        self.assertIs(self.view.fits_review_host.get_first_child().get_first_child(), note)
        self.assertTrue(approve.get_mapped())

        panel.set_expanded(False)
        self.view.entries.set_active_id("1")
        self.view.entries.set_active_id("0")
        panel.set_expanded(True)
        self.assertIsNone(self.view.fits_review_host.get_first_child())
        approve.emit("clicked")
        self.assertFalse(self.ui.busy)
        self.assertFalse(self.ui.analysis.controller._artifacts)

    def test_dismissed_row_or_selector_review_cannot_accept_a_new_review(self):
        self.select()
        self.view.fits_selector.set_text("SCI,2.5")
        self.assertFalse(self.view.fits_review_button.get_sensitive())
        with patch.object(ac, "inspect_image") as engine:
            for change in ("cancel", "row", "selector"):
                _, stale, cancel = self.open_review("SCI,2")
                if change == "cancel":
                    self.click(cancel)
                elif change == "row":
                    self.view.entries.set_active_id("1")
                    self.view.entries.set_active_id("0")
                else:
                    self.assertTrue(self.view.fits_selector.grab_focus())
                    focus = self.ui.win.get_focus()
                    self.view.fits_selector.set_text("SCI,1")
                    self.assertIs(self.ui.win.get_focus(), focus)
                self.assertIsNone(self.view.fits_review_host.get_first_child())
                _, current, cancel = self.open_review("SCI,2")
                stale.emit("clicked")
                self.assertFalse(self.ui.busy)
                self.assertTrue(current.get_mapped())
                self.click(cancel)
            engine.assert_not_called()
        self.assertFalse(self.ui.analysis.controller._artifacts)

    @unittest.skipUnless(importlib.util.find_spec("astropy") and importlib.util.find_spec("numpy"),
                         "optional FITS runtime unavailable")
    def test_typed_question_opens_review_then_displays_only_the_approved_job(self):
        self._check_typed_question(initial_selector="OLD, 9")

    @unittest.skipUnless(importlib.util.find_spec("astropy") and importlib.util.find_spec("numpy"),
                         "optional FITS runtime unavailable")
    def test_first_typed_question_opens_review_with_an_untouched_selector(self):
        self._check_typed_question(initial_selector=None)

    @unittest.skipUnless(importlib.util.find_spec("astropy") and importlib.util.find_spec("numpy"),
                         "optional FITS runtime unavailable")
    def test_short_median_question_stays_local_with_or_without_a_chat_model(self):
        question = "What is the median pixel value of SCI,2?"
        digest = hashlib.sha256(self.write_images().read_bytes()).hexdigest()
        self.assertFalse(self.ui.inventory)
        self.text(question)
        self.assertEqual(self.ui.entry.get_text(), question)
        self.assertIsNone(self.view.fits_review_host.get_first_child())
        self._choose_fits_row()
        controller = self.ui.analysis.controller
        with (
            patch.object(controller, "selected_fits_job", wraps=controller.selected_fits_job) as reserve,
            patch.object(ac, "inspect_image", wraps=ac.inspect_image) as engine,
            patch.object(ac, "integrate_orbits") as solver,
        ):
            def open_review():
                self.text(question)
                note = self.view.fits_review_host.get_first_child().get_first_child()
                self.assertTrue(note.get_mapped())
                for token in ("a.fits", "EXTNAME=SCI", "EXTVER=2", digest):
                    self.assertIn(token, note.get_text())
                reserve.assert_not_called()
                engine.assert_not_called()
                self.assertFalse(self.ui.analysis.grants)
                return note.get_next_sibling()

            offline_approve = open_review()
            self.click(offline_approve.get_next_sibling())  # Cancel the offline review.
            self.connect_model()
            self.click(open_review())
            self.until(lambda: not self.ui.busy)
            self.assert_no_failed_turn()
            reserve.assert_called_once()
            engine.assert_called_once()
            solver.assert_not_called()
        ((action, ident),) = self.ui.analysis.grants
        self.assertEqual(action, "fits_artifact_read")
        artifact = controller.get(ident)
        label = self.view.fits_output.get_first_child().get_text()
        for token in ("110.0 Jy", digest, artifact.task_id, ident):
            self.assertIn(token, label)
        self.assertFalse(self.backend.requests)

    @unittest.skipUnless(importlib.util.find_spec("astropy") and importlib.util.find_spec("numpy"),
                         "optional FITS runtime unavailable")
    def test_second_image_clarifies_without_reading_or_reusing_a_review(self):
        from astropy.io import fits

        question = self.view.tr("Measure the second science image in this folder.",
            "Bu klasördeki ikinci bilim görüntüsünü ölç.",
            "Miss das zweite wissenschaftliche Bild in diesem Ordner.")
        self.text(question)  # No folder or chat model yet.
        self.assertIn("EXTNAME", self.ui.status.get_text())
        self.assertIsNone(self.ui.owned_picker)
        path = self.write_images()
        with fits.open(path, mode="update") as images:
            images[1].header["EXTVER"] = 2  # First science image: 2600 Jy.
            images[2].header["EXTVER"] = 7  # Second science image: 110 Jy.
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self._choose_fits_row()
        _, approve, _ = self.open_review("SCI,2")
        self.click(approve)
        self.until(lambda: not self.ui.busy)
        first = self.view.fits_output.get_first_child().get_text()
        self.assertIn("2600.0 Jy", first)
        grants = self.ui.analysis.grants.copy()
        _, old_approve, _ = self.open_review("SCI,2")
        self.connect_model()
        with (patch.object(files, "read_reviewed_bytes") as review_read,
              patch.object(ac, "read_reviewed_bytes") as job_read,
              patch.object(self.ui.analysis.controller, "_job_scope") as reserve,
              patch.object(ac, "inspect_image") as measure, patch.object(ac, "integrate_orbits") as solve):
            self.text(question)
            self.assertTrue(self.ui.status.get_mapped())
            for term in ("FITS", "EXTNAME", "EXTVER"):
                self.assertIn(term, self.ui.status.get_text())
            self.assertIsNone(self.view.fits_review_host.get_first_child())
            self.assertEqual(self.view.fits_selector.get_text(), "")
            self.assertFalse(self.view.fits_review_button.get_sensitive())
            old_approve.emit("clicked")
            self.assertFalse(self.ui.busy)
            self.assertEqual(self.ui.analysis.grants, grants)
            self.assertEqual(self.view.fits_output.get_first_child().get_text(), first)
            for observer in (review_read, job_read, reserve, measure, solve):
                observer.assert_not_called()
        _, approve, _ = self.open_review("SCI,7")
        self.assertEqual(self.view.fits_output.get_first_child().get_text(), first)
        self.click(approve)
        self.until(lambda: not self.ui.busy)
        self.assert_no_failed_turn()
        ((_, ident),) = self.ui.analysis.grants
        result = self.ui.analysis.controller.get(ident)
        label = self.view.fits_output.get_first_child().get_text()
        for token in ("EXTVER=7", "110.0 Jy", digest, result.task_id, ident):
            self.assertIn(token, label)
        self.assertFalse(self.backend.requests)

    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("astropy", "numpy")),
                         "optional FITS runtime unavailable")
    def test_compound_question_retires_confirmations_and_keeps_the_accepted_measurement(self):
        prompt = ("Measure the second science image in this folder. Using the separate orbit inputs, "
                  "simulate the two orbits, show me the difference, and draft Methods.")
        self.write_images()
        (self.root / "c.json").write_bytes(ORBIT_INPUT)
        self._choose_fits_row()
        _, approve, _ = self.open_review("SCI,1")
        self.click(approve)
        self.until(lambda: not self.ui.busy)
        result = self.view.fits_output.get_first_child().get_text()
        self.assertIn("2600.0 Jy", result)
        _, stale_fits, _ = self.open_review("SCI,2")
        ctrl = self.ui.analysis.controller

        def clarify(stale_buttons):
            with (patch.object(files, "read_reviewed_bytes") as review_read,
                  patch.object(ac, "read_reviewed_bytes") as job_read, patch.object(ctrl, "_job_scope") as reserve,
                  patch.object(ac, "inspect_image") as measure, patch.object(ac, "integrate_orbits") as solver):
                self.text(prompt)
                self.assert_no_failed_turn()
                user, reply = self.bubbles()[-2:]
                self.assertEqual(user, "You\n" + prompt)
                localized = self.view.tr(
                    ("gravity model", "position and velocity", "separate approval", "Methods"),
                    ("Kütleçekim", "konumunu ve hızını", "ayrı onay", "Yöntemler"),
                    ("Gravitationsmodell", "Geschwindigkeit", "eigene Genehmigung", "Methodenabschnitt"))
                for term in ("JARVIS\n", "EXTNAME, EXTVER", "GM", "JSON", *localized):
                    self.assertIn(term, reply)
                for button in stale_buttons:
                    button.emit("clicked")
                self.assertFalse(self.ui.busy)
                self.assertEqual(self.ui.entry.get_text(), "")
                for observer in (review_read, job_read, reserve, measure, solver):
                    observer.assert_not_called()
                self.assertFalse(self.backend.requests)

        self.assertFalse(self.ui.inventory)
        clarify([stale_fits])
        self.assertIsNone(self.view.fits_review_host.get_first_child())
        self.assertEqual(self.view.fits_selector.get_text(), "")
        self.assertEqual(self.view.fits_output.get_first_child().get_text(), result)
        self.connect_model()
        self.view.entries.set_active_id("2")
        self.text("Review the selected orbit model")
        reserve = self.view.orbit_controls.get_first_child()
        execute = reserve.get_next_sibling()
        self.assertTrue(execute.get_mapped())
        clarify([reserve, execute])
        self.assertIsNone(self.view.orbit_controls.get_first_child())
        self.view.entries.set_active_id("0")
        _, fresh, _ = self.open_review("SCI,2")
        self.click(fresh)
        self.until(lambda: not self.ui.busy)
        self.assert_no_failed_turn()
        self.assertIn("110.0 Jy", self.view.fits_output.get_first_child().get_text())

    def _choose_fits_row(self):
        self.ui.entry.set_text("Explore a local folder")
        self.click(self.ui.send)
        chooser = self.ui.owned_picker
        self.assertEqual(chooser.get_action(), Gtk.FileChooserAction.SELECT_FOLDER)
        chooser.set_file(Gio.File.new_for_path(str(self.root)))
        self.until(lambda: chooser.get_file() is not None and chooser.get_file().get_path() == str(self.root))
        chooser.emit("response", Gtk.ResponseType.ACCEPT)
        self.until(lambda: not self.ui.busy)
        self.assert_no_failed_turn()
        self.view.entries.set_active_id("0")

    def _check_typed_question(self, initial_selector):
        path = self.write_images()
        self._choose_fits_row()
        self.assertEqual(self.view.fits_selector.get_text(), "")
        self.assertFalse(self.view.fits_review_button.get_sensitive())
        if initial_selector is not None:
            self.view.fits_selector.set_text(initial_selector)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        controller = self.ui.analysis.controller
        with (
            patch.object(controller, "selected_fits_job", wraps=controller.selected_fits_job) as reserve,
            patch.object(ac, "inspect_image", wraps=ac.inspect_image) as engine,
        ):
            for number, (version, median) in enumerate(((2, 110.0), (1, 2600.0)), 1):
                question = f"What is the median pixel value of SCI,{version} in the selected file?"
                self.ui.entry.set_text(question)
                self.click(self.ui.send)
                self.until(lambda: not self.ui.busy)
                self.assert_no_failed_turn()
                self.assertEqual(self.ui.entry.get_text(), "")
                self.assertEqual(self.view.fits_selector.get_text(), f"SCI, {version}")
                note = self.view.fits_review_host.get_first_child().get_first_child()
                self.assertTrue(note.get_mapped())
                for token in ("a.fits", f"EXTVER={version}", digest):
                    self.assertIn(token, note.get_text())
                self.assertEqual((reserve.call_count, engine.call_count), (number - 1, number - 1))
                self.click(note.get_next_sibling())
                self.until(lambda: not self.ui.busy)
                self.assert_no_failed_turn()
                label = self.view.fits_output.get_first_child()
                action, ident = next(iter(self.ui.analysis.grants))
                self.assertEqual(action, "fits_artifact_read")
                artifact = self.ui.analysis.controller.get(ident)
                for token in (f"{median} Jy", digest, artifact.task_id, ident):
                    self.assertIn(token, label.get_text())
                self.assertTrue(label.get_mapped())
                self.ui.refresh()
                self.assertEqual((reserve.call_count, engine.call_count), (number, number))
        self.jan.assert_not_called()
        self.assertEqual(self.ui.session.history, ())

    @unittest.skipUnless(importlib.util.find_spec("astropy") and importlib.util.find_spec("numpy"),
                         "optional FITS runtime unavailable")
    def test_image_only_orbit_request_keeps_the_receipt_under_its_original_grant(self):
        path = self.write_images()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self._choose_fits_row()
        self.text("Measure SCI,2 in the selected file")
        note = self.view.fits_review_host.get_first_child().get_first_child()
        self.click(note.get_next_sibling())
        self.until(lambda: not self.ui.busy)
        self.assert_no_failed_turn()
        analysis = self.ui.analysis
        ((action, ident),) = analysis.grants
        self.assertEqual(action, "fits_artifact_read")
        artifact = analysis.controller.get(ident)
        label = self.view.fits_output.get_first_child()
        original = label.get_text()
        markers = (path.name, digest, artifact.task_id, ident, "110.0 Jy")
        for marker in markers:
            self.assertIn(marker, original)

        calls = []
        for owner, method in ((self.ui, "submit"), (analysis.controller, "_job_scope"),
                              (files, "read_reviewed_bytes"), (ac, "read_reviewed_bytes"),
                              (ac, "inspect_image"), (analysis, "_view_orbit")):
            calls.append(self.stack.enter_context(patch.object(owner, method, wraps=getattr(owner, method))))
        prompt = "Simulate two planetary orbits using only the selected FITS image."
        self.text(prompt)
        user, reply = self.bubbles()[-2:]
        self.assertEqual(user, "You\n" + prompt)
        self.assertTrue(reply.startswith("JARVIS\n"))
        terms = self.view.tr(
            ("pixel values", "gravity model", "position and velocity", "common epoch",
             "reference frame", "units", "time interval"),
            ("piksel değerleri", "Kütleçekim", "konumunu ve hızını", "başlangıç anı",
             "referans sistemi", "birimleri", "zaman aralığı"),
            ("Pixelwerte", "Gravitationsmodell", "Anfangsposition", "Geschwindigkeit",
             "Epoche", "Bezugssystem", "Einheiten", "Simulationszeitraum"))
        for term in terms:
            self.assertIn(term, reply)
        self.assertEqual(self.ui.entry.get_text(), "")
        self.assertIs(self.view.fits_output.get_first_child(), label)
        self.assertTrue(label.get_mapped())
        self.assertEqual(label.get_text(), original)

        self.view.entries.set_active_id("1")
        with analysis.lock:
            analysis.grants.discard(("fits_artifact_read", ident))
        before = self.bubbles()
        self.text(prompt)
        self.assertEqual(self.bubbles(), before + [user, reply])
        self.assertIsNone(self.view.fits_output.get_first_child())
        self.assertEqual(label.get_text(), "")
        transcript = "\n".join(self.bubbles())
        for marker in markers:
            self.assertNotIn(marker, transcript)
        for call in calls:
            call.assert_not_called()
        self.assertEqual(tuple(analysis.controller._artifacts), (ident,))
        self.assertIsNone(analysis.orbit_card)
        self.jan.assert_not_called()
        self.assertFalse(self.backend.requests)
        self.assertEqual(self.ui.session.history, ())

    def test_missing_row_or_reentrant_reselection_never_reviews_a_different_file(self):
        question = "Measure SCI,2 in the selected file"
        self.ui.entry.set_text(question)
        self.click(self.ui.send)
        self.assertEqual(self.ui.entry.get_text(), question)
        self.select()
        self.ui.entry.set_text(question)

        def reselect(*_):
            self.view.entries.set_active_id("1")
            self.view.entries.set_active_id("0")

        self.view.fits_options.connect("notify::expanded", reselect)
        with patch.object(files, "read_reviewed_bytes") as read:
            self.click(self.ui.send)
            self.assertFalse(self.ui.busy)
            read.assert_not_called()
        self.assertEqual(self.ui.entry.get_text(), question)
        self.assertIsNone(self.view.fits_review_host.get_first_child())
        self.assertFalse(self.ui.analysis.controller._artifacts)
        self.jan.assert_not_called()

    @unittest.skipUnless(importlib.util.find_spec("astropy") and importlib.util.find_spec("numpy"),
                         "optional FITS runtime unavailable")
    def test_selected_orbit_model_uses_its_own_bytes_and_preserves_the_fits_receipt(self):
        self.write_images()
        path = self.root / "c.json"
        path.write_bytes(ORBIT_INPUT)
        digest = hashlib.sha256(ORBIT_INPUT).hexdigest()
        self._choose_fits_row()
        self.text("Measure SCI,2 in the selected file")
        note = self.view.fits_review_host.get_first_child().get_first_child()
        self.click(note.get_next_sibling())
        self.until(lambda: not self.ui.busy)
        label = self.view.fits_output.get_first_child()
        receipt = label.get_text()
        self.assertIn("110.0 Jy", receipt)
        prompt = "Review the selected orbit model"
        controller = self.ui.analysis.controller
        with (patch.object(controller, "_job_scope", wraps=controller._job_scope) as reserve,
              patch.object(self.ui.analysis, "_view_orbit", wraps=self.ui.analysis._view_orbit) as replay):
            self.text(prompt)  # The selected row is still the measured FITS image.
            self.assertEqual(self.view.preview.get_text(), "")
            self.view.entries.set_active_id("2")
            self.text(prompt)
            report = self.view.preview.get_text()
            self.assertTrue(self.view.preview.get_mapped())
            for value in (path.name, digest, "model: fixed-central-mass", "frame: central-inertial-xy",
                          "units: normalized", "mu: 1", "epoch: 0", "end_time: 51",
                          "1 (x, y, vx, vy): 1, 0, 0, 1", "2 (x, y, vx, vy): 4, 0, 0, 0.5"):
                self.assertIn(value, report)
            started, release = Event(), Event()
            original = files.read_reviewed_bytes

            def delayed(*args, **kwargs):
                started.set()
                if not release.wait(5):
                    raise AssertionError("orbit review test timeout")
                return original(*args, **kwargs)

            with patch.object(files, "read_reviewed_bytes", side_effect=delayed):
                self.ui.entry.set_text(prompt)
                self.click(self.ui.send)
                try:
                    self.until(started.is_set)
                    self.view.entries.set_active_id("0")
                    self.view.entries.set_active_id("2")
                finally:
                    release.set()
                self.until(lambda: not self.ui.busy)
                self.assertEqual(self.ui.status.get_text(), "file_selection_changed")
                self.assertEqual(self.view.preview.get_text(), "")
            path.write_bytes(ORBIT_INPUT + b"\n")
            self.text(prompt)
            self.assertEqual(self.ui.status.get_text(), FOLDER_RELIST_NOTICES[self.ui.analysis.language])
            self.assertEqual(self.view.preview.get_text(), "")
            reserve.assert_not_called()
            replay.assert_not_called()
        self.assertIs(self.view.fits_output.get_first_child(), label)
        self.assertEqual(label.get_text(), receipt)
        self.assertNotIn(digest, "\n".join(self.bubbles()))
        self.jan.assert_not_called()
        self.assertEqual(self.ui.session.history, ())

    @unittest.skipUnless(importlib.util.find_spec("astropy") and importlib.util.find_spec("numpy"),
                         "optional FITS runtime unavailable")
    def test_visible_results_keep_their_own_job_and_clear_on_read_revocation(self):
        path = self.write_images()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self.select()
        analysis = self.ui.analysis
        with patch.object(ac, "inspect_image", wraps=ac.inspect_image) as engine:
            for number, (version, median) in enumerate(((2, 110.0), (1, 2600.0)), start=1):
                note, accept, _ = self.open_review(f"SCI, {version}")
                for token in ("a.fits", "EXTNAME=SCI", f"EXTVER={version}", digest):
                    self.assertIn(token, note.get_text())
                self.assertEqual(engine.call_count, number - 1)
                self.click(accept)
                self.until(lambda: not self.ui.busy)
                self.assert_no_failed_turn()
                label = self.view.fits_output.get_first_child()
                self.assertTrue(label.get_mapped())
                ((action, ident),) = analysis.grants
                self.assertEqual(action, "fits_artifact_read")
                artifact = analysis.controller.get(ident)
                for token in (f"{median} Jy", digest, ident, artifact.task_id, f"EXTVER={version}"):
                    self.assertIn(token, label.get_text())
                self.ui.refresh()
                self.assertEqual(engine.call_count, number)
            _, accept, _ = self.open_review("SCI,2")
            path.write_bytes(b"changed after review")
            self.click(accept)
            self.until(lambda: not self.ui.busy)
            self.assertIs(self.view.fits_output.get_first_child(), label)
            self.assertIn("2600.0 Jy", label.get_text())
            with analysis.lock:
                analysis.grants.discard(("fits_artifact_read", ident))
            self.until(lambda: self.view.fits_output.get_first_child() is None)
            self.assertEqual(label.get_text(), "")
            self.assertEqual(engine.call_count, 2)
        self.jan.assert_not_called()
        self.assertEqual(self.ui.session.history, ())

    @unittest.skipUnless(importlib.util.find_spec("astropy") and importlib.util.find_spec("numpy"),
                         "optional FITS runtime unavailable")
    def test_revocation_while_result_maps_clears_text_before_the_signal_returns(self):
        self.write_images()
        self.select()
        _, accept, _ = self.open_review("SCI,2")
        observed = []
        append = self.view.fits_output.append

        def append_with_revoke(label):
            def revoke(widget):
                analysis = self.ui.analysis
                with analysis.lock:
                    analysis.grants.clear()
                self.view.refresh()
                observed.append(widget.get_text())
            label.connect("map", revoke)
            append(label)

        with patch.object(self.view.fits_output, "append", side_effect=append_with_revoke):
            self.click(accept)
            self.until(lambda: not self.ui.busy)
        self.assertEqual(observed, [""])
        self.assertIsNone(self.view.fits_output.get_first_child())
        self.assertFalse(self.ui.analysis.grants)

    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("astropy", "numpy")),
                         "optional FITS runtime unavailable")
    def test_observed_fits_table_uses_the_authorized_receipt_at_the_manuscript_cursor(self):
        self._check_observed_fits_table(self.write_images(), "Jy", ((2, 5, 1, 110.0), (1, 6, 0, 2600.0)))

    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("astropy", "numpy")),
                         "optional FITS runtime unavailable")
    def test_queued_fits_preview_after_grant_loss_explains_the_empty_focused_table(self):
        self.ui.win.set_default_size(360, 850)
        self._check_observed_fits_table(self.write_images(), "Jy", ((2, 5, 1, 110.0),),
                                        retry_before_refresh=True)

    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("astropy", "numpy")),
                         "optional FITS runtime unavailable")
    def test_signed_fits_scale_and_stored_blanks_reach_the_observed_table(self):
        import numpy as np
        from astropy.io import fits

        # Stored 30 is missing; stored 0 is a valid physical value of 30 mJy.
        stored = np.array([[0, 2, 30], [8, 14, 30]], dtype=np.int16)
        image = fits.ImageHDU(data=stored, name="SCI", ver=2)
        image.header.update({"BSCALE": -2, "BZERO": 30, "BLANK": 30, "BUNIT": "mJy"})
        path = self.root / "a.fits"
        fits.HDUList([fits.PrimaryHDU(), image]).writeto(path, overwrite=True)
        self._check_observed_fits_table(path, "mJy", ((2, 4, 2, 20.0),))

    def _read_fits_table_proposal(self, draft, offset):
        paper = self.ui.manuscript
        self.assertTrue(paper.diff.get_mapped())
        buf = paper.diff.get_buffer()
        lines = buf.get_text(*buf.get_bounds(), True).splitlines()
        self.assertTrue(lines[2].startswith("@@ -1,0 +2,"))
        self.assertTrue(all(line.startswith("+") for line in lines[3:]))
        block = "\r\n".join(line[1:] for line in lines[3:]) + "\r\n"
        after = draft[:offset] + block + draft[offset:]
        digest = hashlib.sha256(after.encode()).hexdigest()
        self.assertIn(digest, paper.note.get_text())
        return buf, block, digest

    def _check_observed_fits_table(self, path, unit, expected, *, retry_before_refresh=False):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self._choose_fits_row()
        paper, analysis = self.ui.manuscript, self.ui.analysis
        source = paper.source.get_buffer()
        draft = "Étoiles\r\nResults follow.\r\n"
        offset = draft.index("Results")
        source.set_text(draft)
        source.place_cursor(source.get_iter_at_offset(offset))

        def editor_state():
            return (source.get_text(*source.get_bounds(), True), paper.revision,
                    source.get_iter_at_mark(source.get_insert()).get_offset(),
                    source.get_can_undo(), source.get_can_redo())

        original = editor_state()
        stale = None
        for version, finite, missing, median in expected:
            self.text(f"Measure SCI,{version} in the selected file")
            review = self.view.fits_review_host.get_first_child().get_first_child()
            self.click(review.get_next_sibling())
            self.until(lambda: not self.ui.busy)
            self.assert_no_failed_turn()
            label = self.view.fits_output.get_first_child()
            button = label.get_next_sibling()
            self.assertTrue(button.get_mapped())
            grant, = analysis.grants
            artifact = analysis.controller.get(grant[1])
            for value in (f"Median pixel value: {median} {unit}", f"Finite pixels: {finite} · Missing: {missing}",
                          digest, artifact.task_id, artifact.id):
                self.assertIn(value, label.get_text())
            with (patch.object(files, "read_reviewed_bytes") as reread,
                  patch.object(analysis.controller, "_job_scope") as jobs,
                  patch.object(analysis_export, "write_new") as write):
                self.click(button)
                self.assertEqual(self.ui.stack.get_visible_child_name(), "paper")
                self.assertEqual(paper.diff.get_buffer().get_char_count(), 0)
                self.click(paper.preview_button)
                buf, block, proposed = self._read_fits_table_proposal(draft, offset)
                for value in ("Observed FITS image", "Median pixel value",
                              f"SCI & {version} & 2 & 3 & {finite} & {missing} & {median} & {unit}",
                              digest, artifact.task_id, artifact.id):
                    self.assertIn(value, block)
                if stale is not None:
                    stale.emit("clicked")  # Cannot reopen the old receipt or clear its successor.
                self.assertIs(paper.diff.get_buffer(), buf)
                self.assertIn(proposed, paper.note.get_text())
                self.assertEqual(analysis.grants, {grant})
                reread.assert_not_called()
                jobs.assert_not_called()
                write.assert_not_called()
            if version == 2:
                self.assertTrue(paper.diff.grab_focus())
                buf.select_range(*buf.get_bounds())
                self.assertTrue(buf.get_has_selection())
                with analysis.lock:
                    analysis.grants.remove(grant)
                if retry_before_refresh:
                    paper.preview_button.emit("clicked")
                self.until(lambda: not paper.preview_button.get_sensitive() and label.get_parent() is None)
                self.assertEqual(label.get_text(), "")
                self.assertFalse(buf.get_has_selection())
                self.assertEqual(buf.get_char_count(), 0)
                self.assertEqual(paper.diff.get_buffer().get_char_count(), 0)
                self.assertEqual(paper.note.get_text(), paper.tr(
                    "Read access to this FITS measurement ended. "
                    "In Chat & Voice, review another result or approve a new measurement.",
                    "Bu FITS ölçümüne okuma erişimi sona erdi. "
                    "Sohbet ve ses sayfasında başka bir sonucu inceleyin veya yeni bir ölçümü onaylayın.",
                    "Der Lesezugriff auf diese FITS-Messung ist beendet. "
                    "Prüfen Sie in Chat & Sprache ein anderes Ergebnis oder bestätigen Sie eine neue Messung."))
                with self.assertRaisesRegex(Hold, "analysis_not_authorized"):
                    analysis.controller.get(grant[1])
                self.assertTrue(self.ui.win.child_focus(Gtk.DirectionType.TAB_BACKWARD))
                self.assertIs(self.ui.win.get_focus(), paper.source)
                self.ui.stack.set_visible_child_name("conversation")
            else:
                self.ui.stack.set_visible_child_name("conversation")
                self._choose_fits_row()  # A fresh snapshot withdraws the still-live receipt.
            self.assertEqual(buf.get_char_count(), 0)
            self.assertFalse(paper.preview_button.get_sensitive())
            button.emit("clicked")
            self.assertEqual(self.ui.stack.get_visible_child_name(), "conversation")
            self.assertEqual(editor_state(), original)
            stale = button
        self.jan.assert_not_called()

    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("astropy", "numpy")),
                         "optional FITS runtime unavailable")
    def test_repeated_fits_measurement_previews_only_the_selected_producer(self):
        from gi.repository import GLib

        digest = hashlib.sha256(self.write_images().read_bytes()).hexdigest()
        self._choose_fits_row()
        folder, session = self.view.folder, self.ui.session
        analysis, paper = self.ui.analysis, self.ui.manuscript
        ctrl = analysis.controller
        source = paper.source.get_buffer()
        draft = "Étoiles\r\nResults follow.\r\n"
        offset = draft.index("Results")
        source.set_text(draft)
        source.place_cursor(source.get_iter_at_offset(offset))

        def editor_state():
            return (source.get_text(*source.get_bounds(), True), paper.revision,
                    source.get_iter_at_mark(source.get_insert()).get_offset(),
                    source.get_can_undo(), source.get_can_redo())

        def approve(number):
            self.text("Measure SCI,2 in the selected file")
            review = self.view.fits_review_host.get_first_child().get_first_child()
            self.assertIn(digest, review.get_text())
            self.assertEqual((jobs.call_count, engine.call_count), (number - 1, number - 1))
            self.click(review.get_next_sibling())
            self.until(lambda: not self.ui.busy)
            self.assert_no_failed_turn()
            ((action, ident),) = analysis.grants
            self.assertEqual(action, "fits_artifact_read")
            label = self.view.fits_output.get_first_child()
            artifact = ctrl.get(ident)
            for value in (artifact.task_id, ident, digest, "Median pixel value: 110.0 Jy"):
                self.assertIn(value, label.get_text())
            return artifact, label.get_next_sibling()

        original = editor_state()
        with (patch.object(ctrl, "_job_scope", wraps=ctrl._job_scope) as jobs,
              patch.object(ac, "inspect_image", wraps=ac.inspect_image) as engine,
              patch.object(analysis_export, "write_new") as export):
            first, stale_button = approve(1)
            self.click(stale_button)
            self.click(paper.preview_button)
            retired, first_block, first_hash = self._read_fits_table_proposal(draft, offset)
            first_citation = f"Measurement job: {first.task_id}; artifact: {first.id}."
            self.assertEqual(first_block.count(first_citation), 1)
            self.assertIn("SCI & 2 & 2 & 3 & 5 & 1 & 110.0 & Jy", first_block)
            self.ui.win.lookup_action("page").activate(GLib.Variant("s", "conversation"))

            second, current_button = approve(2)
            self.assertEqual(first.receipt_json, second.receipt_json)
            self.assertNotEqual(first.task_id, second.task_id)
            self.assertNotEqual(first.id, second.id)
            self.assertEqual(retired.get_char_count(), 0)
            self.assertIsNone(stale_button.get_parent())
            with self.assertRaisesRegex(Hold, "analysis_not_authorized"):
                ctrl.get(first.id)
            self.click(current_button)
            self.assertEqual(paper.diff.get_buffer().get_char_count(), 0)

            published = []

            def click_stale_during_publication(view, _property):
                buf = view.get_buffer()
                if buf.get_char_count() and not published:
                    published.append(buf)
                    stale_button.emit("clicked")

            handler = paper.diff.connect("notify::buffer", click_stale_during_publication)
            try:
                self.click(paper.preview_button)
            finally:
                paper.diff.disconnect(handler)
            current, second_block, second_hash = self._read_fits_table_proposal(draft, offset)
            self.assertEqual(published, [current])
            second_citation = f"Measurement job: {second.task_id}; artifact: {second.id}."
            self.assertEqual(second_block, first_block.replace(first_citation, second_citation))
            self.assertNotEqual(first_hash, second_hash)
            self.assertIs(ctrl.get(second.id), second)
            self.assertEqual(analysis.grants, {("fits_artifact_read", second.id)})
            self.assertEqual(editor_state(), original)
            self.assertIs(self.view.folder, folder)
            self.assertIs(self.ui.session, session)
            self.assertEqual([call.args[0] for call in jobs.call_args_list], ["selected_fits_analysis"] * 2)
            self.assertEqual(engine.call_count, 2)
            export.assert_not_called()
        self.jan.assert_not_called()

    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("astropy", "numpy")),
                         "optional FITS runtime unavailable")
    def test_ambiguous_fits_selector_keeps_the_accepted_observation_and_proposal(self):
        import numpy as np
        from astropy.io import fits
        from gi.repository import GLib

        path = self.write_images()
        duplicate = fits.ImageHDU(data=np.full((2, 3), 900, dtype=np.int16), name="SCI", ver=2)
        duplicate.header["BUNIT"] = "Jy"
        with fits.open(path, mode="append") as hdus:
            hdus.append(duplicate)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self._choose_fits_row()
        folder = self.view.folder
        ctrl, paper = self.ui.analysis.controller, self.ui.manuscript
        page = self.ui.win.lookup_action("page")
        draft = "Étoiles\r\nResults follow.\r\n"
        offset = draft.index("Results")
        source = paper.source.get_buffer()
        source.set_text(draft)
        source.place_cursor(source.get_iter_at_offset(offset))

        def approve(version):
            previous_attempts = attempts.call_count
            self.text(f"Measure SCI,{version} in the selected file")
            review = self.view.fits_review_host.get_first_child().get_first_child()
            self.assertIn(f"EXTNAME=SCI · EXTVER={version}", review.get_text())
            self.assertIn(digest, review.get_text())
            self.assertEqual(attempts.call_count, previous_attempts)
            self.click(review.get_next_sibling())
            self.until(lambda: not self.ui.busy)

        with (patch.object(ctrl, "run_job", wraps=ctrl.run_job) as attempts,
              patch.object(ctrl, "_commit_result", wraps=ctrl._commit_result) as commits):
            approve(1)
            self.assert_no_failed_turn()
            job, artifact = commits.call_args.args
            grant = ("fits_artifact_read", artifact.id)
            label = self.view.fits_output.get_first_child()
            receipt = label.get_text()
            for value in (digest, job.id, artifact.id, "EXTVER=1", "2600.0 Jy"):
                self.assertIn(value, receipt)
            self.click(label.get_next_sibling())
            self.click(paper.preview_button)
            _, before, first_hash = self._read_fits_table_proposal(draft, offset)
            for value in (digest, job.id, artifact.id, "SCI & 1 & 2 & 3 & 6 & 0 & 2600.0 & Jy"):
                self.assertIn(value, before)
            page.activate(GLib.Variant("s", "conversation"))

            approve(2)
            row = self.ui.board.rows[-1]
            self.assertEqual((row.state, row.reason), ("failed", "fits_ambiguous_extension"))
            self.assertTrue(self.ui.status.get_mapped())
            notice = self.ui.status.get_text()
            activity = self.ui.activity_list.get_first_child()
            self.assertEqual(activity.task.id, row.id)
            self.assertTrue(activity.get_child().get_text().endswith(notice))
            self.assertIs(self.view.folder, folder)
            self.assertIs(self.view.fits_output.get_first_child(), label)
            self.assertEqual(label.get_text(), receipt)
            self.assertIs(ctrl.get(artifact.id), artifact)
            self.assertEqual(self.ui.analysis.grants, {grant})
            page.activate(GLib.Variant("s", "paper"))
            _, retained, retained_hash = self._read_fits_table_proposal(draft, offset)
            self.assertEqual((retained, retained_hash), (before, first_hash))
            self.assertEqual(source.get_text(*source.get_bounds(), True), draft)
            self.assertEqual(source.get_iter_at_mark(source.get_insert()).get_offset(), offset)
            self.assertEqual([call.args[0].target.extension for call in attempts.call_args_list],
                             [("SCI", 1), ("SCI", 2)])
            self.assertNotEqual(job.id, attempts.call_args.args[0].id)
            commits.assert_called_once()
            for term in self.view.tr(
                    ("ambiguous", "No new result", "unique EXTNAME, EXTVER pair"),
                    ("tek bir görüntüyü tanımlamıyor", "Yeni sonuç üretilmedi", "Benzersiz bir EXTNAME, EXTVER"),
                    ("nicht eindeutig", "kein neues Ergebnis", "eindeutige Kombination aus EXTNAME und EXTVER")):
                self.assertIn(term, notice)
        self.jan.assert_not_called()

    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("astropy", "numpy")),
                         "optional FITS runtime unavailable")
    def test_identical_fits_replacement_requires_a_fresh_listing_and_approval(self):
        path = self.write_images()
        original = path.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        self._choose_fits_row()
        folder = self.view.folder
        ctrl = self.ui.analysis.controller

        def review(version):
            self.text(f"Measure SCI,{version} in the selected file")
            self.assert_no_failed_turn()
            note = self.view.fits_review_host.get_first_child().get_first_child()
            self.assertIn(f"EXTNAME=SCI · EXTVER={version}", note.get_text())
            self.assertIn(digest, note.get_text())
            return note.get_next_sibling()

        def confirm(button):
            self.click(button)
            self.until(lambda: not self.ui.busy)

        def counts():
            return attempts.call_count, engine.call_count, commits.call_count

        with (patch.object(ctrl, "run_job", wraps=ctrl.run_job) as attempts,
              patch.object(ac, "inspect_image", wraps=ac.inspect_image) as engine,
              patch.object(ctrl, "_commit_result", wraps=ctrl._commit_result) as commits):
            confirm(review(1))
            self.assert_no_failed_turn()
            first_job, first = commits.call_args.args
            label = self.view.fits_output.get_first_child()
            receipt = label.get_text()
            for value in (digest, first_job.id, first.id, "2600.0 Jy"):
                self.assertIn(value, receipt)

            stale = review(2)
            self.assertEqual(counts(), (1, 1, 1))
            replacement = path.with_suffix(".tmp")
            replacement.write_bytes(original)
            replacement.replace(path)
            self.assertEqual(path.read_bytes(), original)
            confirm(stale)
            failed = self.ui.board.rows[-1]
            self.assertEqual((failed.state, failed.reason), ("failed", "file_changed"))
            notice = self.ui.status.get_text()
            self.assertTrue(self.ui.status.get_mapped())
            self.assertTrue(self.ui.activity_list.get_first_child().get_child().get_text().endswith(notice))
            self.assertEqual(counts(), (2, 1, 1))
            self.assertEqual(self.ui.analysis.grants, {("fits_artifact_read", first.id)})
            self.assertIs(ctrl.get(first.id), first)

            # Repeating the prompt does not refresh the folder or authorize the new entry.
            self.text("Measure SCI,2 in the selected file")
            self.assertIsNone(self.view.fits_review_host.get_first_child())
            self.assertIs(self.view.folder, folder)
            self.assertEqual(self.ui.status.get_text(), notice)
            self.assertEqual(label.get_text(), receipt)
            self._choose_fits_row()
            self.assertNotEqual(self.view.folder.entries[0].identity, folder.entries[0].identity)
            self.assertEqual(label.get_text(), "")
            self.assertFalse(self.ui.analysis.grants)
            with self.assertRaisesRegex(Hold, "analysis_not_authorized"):
                ctrl.get(first.id)

            fresh = review(2)
            stale.emit("clicked")
            self.assertTrue(fresh.get_mapped())
            self.assertFalse(self.ui.busy)
            self.assertEqual(counts(), (2, 1, 1))
            confirm(fresh)
            self.assert_no_failed_turn()
            last_job, last = commits.call_args.args
            self.assertEqual(len({call.args[0].id for call in attempts.call_args_list}), 3)
            self.assertNotEqual(first.id, last.id)
            self.assertEqual(counts(), (3, 2, 2))
            self.assertEqual(self.ui.analysis.grants, {("fits_artifact_read", last.id)})
            for value in (digest, last_job.id, last.id, "EXTVER=2", "110.0 Jy"):
                self.assertIn(value, self.view.fits_output.get_first_child().get_text())
            self.assertEqual(notice, FOLDER_RELIST_NOTICES[self.ui.analysis.language])
        self.jan.assert_not_called()

    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("astropy", "numpy")),
                         "optional FITS runtime unavailable")
    def test_compact_fits_receipt_ink_fits_when_reached_by_keyboard_focus(self):
        digest = hashlib.sha256(self.write_images().read_bytes()).hexdigest()
        self._choose_fits_row()
        win = self.ui.win
        win.set_default_size(360, 850)
        self.text("Measure SCI,2 in the selected file")
        self.assert_no_failed_turn()
        # The conversation page is a Box that holds the scrolled chat column, so
        # the scrollable viewport is reached through its first child.
        page = self.ui.stack.get_visible_child()
        viewport = page.get_child() if isinstance(page, Gtk.ScrolledWindow) else page.get_first_child()
        self.until(lambda: win.get_width() == 360 and self.ui.page_menu.get_visible()
                   and self.view.panel.get_width() == viewport.get_width())

        def tab_to(widget):
            for _ in range(32):
                if win.get_focus() is widget:
                    break
                self.assertTrue(win.child_focus(Gtk.DirectionType.TAB_FORWARD))
            self.assertIs(win.get_focus(), widget)
            self.until(lambda: widget.get_width() > 0 and widget.get_height() > 0)

        self.assertTrue(self.view.fits_selector.grab_focus())
        note = self.view.fits_review_host.get_first_child().get_first_child()
        tab_to(note)
        self.assertIn(digest, note.get_text())
        accept = note.get_next_sibling()
        tab_to(accept)
        focus_at_removal = []

        def check_focus(widget, _property):
            # The next Tab must not start inside the detached review.
            if widget.get_root() is None:
                focus_at_removal.append(win.get_focus() is widget)

        accept.connect("notify::root", check_focus)
        with patch.object(ac, "inspect_image", wraps=ac.inspect_image) as engine:
            self.assertTrue(accept.activate())
            self.until(lambda: self.view.fits_output.get_first_child() is not None and not self.ui.busy)
            self.assert_no_failed_turn()
            self.assertEqual(focus_at_removal, [False])
            label = self.view.fits_output.get_first_child()
            tab_to(label)
            ink, _ = label.get_layout().get_pixel_extents()
            x, _ = label.translate_coordinates(viewport, *label.get_layout_offsets())
            self.assertGreaterEqual(x + ink.x, 0)
            self.assertLessEqual(x + ink.x + ink.width, viewport.get_width())
            self.assertIn("110.0 Jy", label.get_text())
            tab_to(label.get_next_sibling())
            self.assertEqual(engine.call_count, 1)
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

    def test_expired_orbit_review_grant_clears_the_preview_and_refuses_a_second_read(self):
        (self.root / "c.json").write_bytes(ORBIT_INPUT)
        expires = self.ui.store._clock.now() + 300
        self.select(profiles.Rule("filesystem_read", ("file", "orbit_model"), profiles.ALLOW, "fixture", expires))
        self.view.entries.set_active_id("2")
        prompt = "Review the selected orbit model"
        self.text(prompt)
        self.assertIn(hashlib.sha256(ORBIT_INPUT).hexdigest(), self.view.preview.get_text())
        button = self.view.orbit_controls.get_first_child()
        controller = self.ui.analysis.controller
        with patch.object(self.ui.store._clock, "now", return_value=expires + 1):
            with (patch.object(ac, "read_reviewed_bytes") as accepted_read,
                  patch.object(controller, "_job_scope") as reserve):
                button.emit("clicked")
                self.until(lambda: not self.ui.busy)
                accepted_read.assert_not_called()
                reserve.assert_not_called()
            self.view.refresh()
            self.assertEqual(self.view.preview.get_text(), "")
            self.assertIsNone(self.view.orbit_controls.get_first_child())
            self.assertTrue(self.view.current("file"))
            with patch.object(files, "read_reviewed_bytes") as read:
                self.text(prompt)
                read.assert_not_called()
                self.assertEqual(self.ui.status.get_text(), "local_file_not_authorized")

    def test_scoped_ask_cannot_be_overridden_by_a_file_grant(self):
        self.select(profiles.Rule("filesystem_read", ("file",), profiles.ALLOW),
                    profiles.Rule("filesystem_read", ("file", "fits_analysis"), profiles.ASK))
        with patch.object(files, "read_reviewed_bytes") as read:
            self.assertEqual(self.prepare(), [])
            read.assert_not_called()
        self.assertEqual(self.ui.status.get_text(), "analysis_not_authorized")

    @unittest.skipUnless(importlib.util.find_spec("astropy") and importlib.util.find_spec("numpy"),
                         "optional FITS runtime unavailable")
    def test_solver_reservation_requires_the_current_button_row_bytes_and_grant(self):
        self.write_images()
        path = self.root / "c.json"
        path.write_bytes(ORBIT_INPUT)
        self._choose_fits_row()
        self.text("Measure SCI,2 in the selected file")
        note = self.view.fits_review_host.get_first_child().get_first_child()
        self.click(note.get_next_sibling())
        self.until(lambda: not self.ui.busy)
        label = self.view.fits_output.get_first_child()
        receipt = label.get_text()
        self.assertIn("110.0 Jy", receipt)
        analysis = self.ui.analysis
        artifacts = tuple(analysis.controller._artifacts)
        self.view.entries.set_active_id("2")

        def offer():
            self.text("Review the selected orbit model")
            button = self.view.orbit_controls.get_first_child()
            self.assertTrue(button.get_mapped())
            return button

        with (patch.object(analysis.controller, "_job_scope", wraps=analysis.controller._job_scope) as slots,
              patch.object(analysis.controller, "run_job", wraps=analysis.controller.run_job) as engine):
            stale = offer()
            self.view.entries.set_active_id("0")
            self.view.entries.set_active_id("2")
            current = offer()
            stale.emit("clicked")
            slots.assert_not_called()
            text = self.view.preview.get_text()
            for value in (hashlib.sha256(ORBIT_INPUT).hexdigest(), "epoch: 0", "end_time: 51", "SciPy DOP853",
                          "0.25 / 0.125", "rtol: 1e-10", "atol: 1e-12", "257", "20000", "1e-07"):
                self.assertIn(value, text)
            self.click(current)
            current.emit("clicked")
            self.until(lambda: not self.ui.busy)
            self.assert_no_failed_turn()
            self.assertRegex(self.view.preview.get_text()[len(text):], r": [a-f0-9]{32}$")
            self.assertEqual(slots.call_count, 1)
            self.assertFalse(analysis.controller.busy)
            current.emit("clicked")
            self.assertFalse(self.ui.busy)

            read = ac.read_reviewed_bytes

            for stop in ("switch row", "cancel turn"):
                current = offer()
                started, release = Event(), Event()

                def delayed(*args, **kwargs):
                    started.set()
                    if not release.wait(5):
                        raise AssertionError("orbit reservation test timeout")
                    return read(*args, **kwargs)

                with patch.object(ac, "read_reviewed_bytes", side_effect=delayed):
                    self.click(current)
                    try:
                        self.until(started.is_set)
                        if stop == "switch row":
                            self.view.entries.set_active_id("0")
                            self.view.entries.set_active_id("2")
                        else:
                            self.ui.interrupt(False)
                    finally:
                        release.set()
                    self.until(lambda: not self.ui.busy)
                self.assertNotIn("Released reservation", self.view.preview.get_text())
                current.emit("clicked")
                self.assertEqual(slots.call_count, 1)
                self.assertEqual(label.get_text(), receipt)
            current = offer()
            replacement = self.root / "replacement"
            replacement.write_bytes(ORBIT_INPUT)
            replacement.replace(path)
            self.click(current)
            self.until(lambda: not self.ui.busy)
            self.assertEqual(self.ui.status.get_text(), FOLDER_RELIST_NOTICES[self.ui.analysis.language])
            self.assertEqual(slots.call_count, 1)
            engine.assert_not_called()
        self.assertEqual(tuple(analysis.controller._artifacts), artifacts)
        self.assertEqual(label.get_text(), receipt)
        self.assertTrue(label.get_mapped())
        self.jan.assert_not_called()

    def orbit_buttons(self):
        self.text("Review the selected orbit model")
        verify = self.view.orbit_controls.get_first_child()
        run = verify.get_next_sibling()
        self.assertTrue(run.get_mapped())
        self.assertIn("run this simulation", run.get_label())
        return verify, run

    def test_unavailable_fits_reader_explains_the_failed_measurement_in_status_and_activity(self):
        self._choose_fits_row()
        self.text("Measure SCI,2 in the selected file")
        review = self.view.fits_review_host.get_first_child().get_first_child()
        with patch.object(ac, "inspect_image", side_effect=Hold("fits_engine_unavailable")) as inspect:
            self.click(review.get_next_sibling())
            self.until(lambda: not self.ui.busy)
            inspect.assert_called_once()

        row = self.ui.board.rows[-1]
        self.assertEqual((row.state, row.reason), ("failed", "fits_engine_unavailable"))
        notice = self.ui.status.get_text()
        self.assertNotIn(row.reason, notice)
        for term in ("Astropy", "NumPy", "SHA-256", self.view.tr(
                "No FITS measurement was produced", "FITS ölçümü yapılmadı", "kein FITS-Messergebnis")):
            self.assertIn(term, notice)
        activity = self.ui.activity_list.get_first_child()
        self.assertEqual(activity.task.id, row.id)
        self.assertTrue(activity.get_child().get_text().endswith(notice))
        self.assertFalse(self.ui.analysis.grants)
        self.assertIsNone(self.view.fits_output.get_first_child())

    def test_unavailable_orbit_solver_explains_how_to_reopen_a_saved_result(self):
        (self.root / "c.json").write_bytes(ORBIT_INPUT)
        self._choose_fits_row()
        self.view.entries.set_active_id("2")
        self.text("Review the selected orbit model")
        run = self.view.orbit_controls.get_first_child().get_next_sibling()
        with patch.dict("sys.modules", {"numpy": None, "scipy": None}):
            self.click(run)
            self.until(lambda: not self.ui.busy)

        row = self.ui.board.rows[-1]
        self.assertEqual((row.state, row.reason), ("failed", "orbit_engine_unavailable"))
        self.assertFalse(self.ui.analysis.controller._artifacts)
        notice = self.ui.status.get_text()
        self.assertNotIn(row.reason, notice)
        for term in ("NumPy", "SciPy", "SHA-256", *self.view.tr(
                ("No new orbit was calculated", "reopen command"),
                ("Yeni bir yörünge hesaplanmadı", "yeniden açma komutunu"),
                ("keine neue Bahn berechnet", "Befehl zum erneuten Öffnen"))):
            self.assertIn(term, notice)
        activity = self.ui.activity_list.get_first_child()
        self.assertEqual(activity.task.id, row.id)
        self.assertTrue(activity.get_child().get_text().endswith(notice))

    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("astropy", "numpy", "scipy")),
                         "optional scientific runtime unavailable")
    def test_run_once_publishes_the_approved_simulation_beside_the_observation(self):
        self.write_images()
        (self.root / "c.json").write_bytes(ORBIT_INPUT)
        self._choose_fits_row()
        self.text("Measure SCI,2 in the selected file")
        note = self.view.fits_review_host.get_first_child().get_first_child()
        self.click(note.get_next_sibling())
        self.until(lambda: not self.ui.busy)
        observed = self.view.fits_output.get_first_child()
        receipt = observed.get_text()
        self.assertIn("110.0 Jy", receipt)
        self.view.entries.set_active_id("2")
        analysis = self.ui.analysis
        ctrl = analysis.controller
        with (patch.object(ac, "integrate_orbits", wraps=ac.integrate_orbits) as engine,
              patch.object(ctrl, "selected_orbit_job", wraps=ctrl.selected_orbit_job) as jobs):
            verify, stale = self.orbit_buttons()
            self.click(verify)
            self.until(lambda: not self.ui.busy)
            released = self.view.preview.get_text().split("Released reservation: ")[1]
            _, run = self.orbit_buttons()
            stale.emit("clicked")
            jobs.assert_not_called()
            engine.assert_not_called()
            self.click(run)
            run.emit("clicked")
            self.until(lambda: not self.ui.busy)
            self.assert_no_failed_turn()
            ident, = [target for action, target in analysis.grants if action == "orbit_artifact_read"]
            artifact = ctrl.get(ident)
            result = artifact.solution
            text = self.view.preview.get_text()
            self.assertTrue(self.view.preview.get_mapped())
            self.assertEqual(len(result.samples), 257)
            self.assertEqual(result.samples[-1].time, 51)
            self.assertLessEqual(result.max_position_difference, result.settings.position_tolerance)
            for sample in result.samples:
                for (x, y, vx, vy), radius, omega in zip(sample.states, (1, 4), (1, 0.125)):
                    angle = sample.time * omega
                    self.assertLess(math.dist((x, y), (radius * math.cos(angle), radius * math.sin(angle))), 1e-7)
            self.assertNotEqual(artifact.task_id, released)
            for value in (ident, artifact.task_id, hashlib.sha256(ORBIT_INPUT).hexdigest(),
                          "Simulated", "DOP853", result.scipy_version, "N = 257",
                          f"{result.max_position_difference:.9g}", str(sum(result.rhs_evaluations)),
                          *(f"{v:.12g}" for state in result.samples[-1].states for v in state)):
                self.assertIn(value, text)
            self.ui.refresh()
            run.emit("clicked")
            self.assertEqual((jobs.call_count, engine.call_count), (1, 1))
            with analysis.lock:
                analysis.grants.remove(("orbit_artifact_read", ident))
            self.view.refresh()
            self.assertEqual(self.view.preview.get_text(), "")
            with self.assertRaisesRegex(Hold, "analysis_not_authorized"):
                ctrl.get(ident)
        self.assertEqual(observed.get_text(), receipt)
        self.assertNotIn(ident, "\n".join(self.bubbles()))
        self.assertEqual(self.ui.session.history, ())
        self.jan.assert_not_called()

    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("astropy", "numpy", "scipy")),
                         "optional scientific runtime unavailable")
    def test_fits_measurement_to_saved_orbit_methods_in_one_conversation(self):
        from gi.repository import GLib

        fits_file = self.write_images()
        fits_digest = hashlib.sha256(fits_file.read_bytes()).hexdigest()
        (self.root / "c.json").write_bytes(ORBIT_INPUT)
        model_digest = hashlib.sha256(ORBIT_INPUT).hexdigest()
        target = self.root / "saved-orbit.json"
        session, analysis = self.ui.session, self.ui.analysis
        ctrl, paper = analysis.controller, self.ui.manuscript
        self._choose_fits_row()
        with (patch.object(ctrl, "_job_scope", wraps=ctrl._job_scope) as jobs,
              patch.object(ctrl, "_commit_result", wraps=ctrl._commit_result) as commits):
            def assert_jobs(*actions):
                self.assertEqual([call.args[0] for call in jobs.call_args_list], list(actions))
                self.assertEqual(commits.call_count, len(actions))

            self.text("What is the median pixel value of SCI,2 in the selected file?")
            review = self.view.fits_review_host.get_first_child().get_first_child()
            self.assertIn(fits_digest, review.get_text())
            assert_jobs()
            self.click(review.get_next_sibling())
            self.until(lambda: not self.ui.busy)
            self.assert_no_failed_turn()
            assert_jobs("selected_fits_analysis")
            measured = commits.call_args.args[1]
            observed = self.view.fits_output.get_first_child()
            receipt = observed.get_text()
            for value in ("EXTNAME=SCI · EXTVER=2", "Median pixel value: 110.0 Jy", "Finite pixels: 5 · Missing: 1",
                          fits_digest, measured.task_id, measured.id):
                self.assertIn(value, receipt)

            self.view.entries.set_active_id("2")
            _, run = self.orbit_buttons()
            self.assertIn(model_digest, self.view.preview.get_text())
            assert_jobs("selected_fits_analysis")
            self.click(run)
            self.until(lambda: not self.ui.busy)
            self.assert_no_failed_turn()
            assert_jobs("selected_fits_analysis", "run_orbit")
            simulated = commits.call_args.args[1]
            self.assertNotEqual(simulated.task_id, measured.task_id)
            self.save_orbit_file(self.view._orbit_save, target)
            data = target.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            saved = json.loads(data)["payload"]
            self.assertEqual((saved["job_id"], saved["artifact_id"], saved["source_sha256"]),
                             (simulated.task_id, simulated.id, model_digest))
            hint = self.view.preview.get_text()
            command = hint.splitlines()[-1]
            self.assertEqual(command, f"Reopen the selected orbit result SHA-256: {digest}")
            self.assertIn(self.view.choose_button.get_label(), hint)
            self.assertIn("clears the current folder results from view", hint)
            self.assertNotIn(target.name, self.view.listing.get_text())
            self.assertTrue(observed.get_mapped())
            self.assertEqual(observed.get_text(), receipt)
            self.assertIs(ctrl.get(measured.id), measured)

            # Opening the chooser is reversible. Accepting a new snapshot retires the old read grant.
            self.text("Explore a local folder")
            self.ui.owned_picker.emit("response", Gtk.ResponseType.CANCEL)
            self.assertEqual(observed.get_text(), receipt)
            self._choose_fits_row()
            self.assertEqual(observed.get_text(), "")
            self.assertIsNone(self.view.fits_output.get_first_child())
            with self.assertRaisesRegex(Hold, "analysis_not_authorized"):
                ctrl.get(measured.id)
            self.view.entries.set_active_id("3")
            self.assertEqual(self.view.entries.get_active_text(), target.name)
            self.text(f"Reopen the selected orbit result SHA-256: {fits_digest}")
            self.assertIn("does not match", self.ui.status.get_text())
            self.assertIsNone(self.view._sample_control)
            methods = "Draft Methods for the selected saved simulation."
            self.text(methods)
            self.assertEqual(self.ui.stack.get_visible_child_name(), "conversation")
            self.assertIn("Reopen a saved simulation", self.ui.status.get_text())
            self.assertEqual(self.ui.entry.get_text(), methods)
            self.text(command)
            control = self.view._sample_control
            self.assertEqual(control.scale.get_value(), 257)
            time, *states = saved["samples"][-1]
            self.assertEqual((time, len(saved["samples"])), (51, 257))
            replay = self.view.preview.get_text()
            for value in (digest, simulated.task_id, simulated.id, "Sample 257/257"):
                self.assertIn(value, replay)
            for body, state in enumerate(states, 1):
                self.assertIn(f"t = {time} · Body {body} (x, y, vx, vy): " + ", ".join(map(str, state)), replay)

            self.click(self.view.methods_button)
            source = paper.source.get_buffer()
            draft = "Results.\r\nMethods follow.\r\n"
            source.set_text(draft)
            offset = draft.index("Methods")
            source.place_cursor(source.get_iter_at_offset(offset))
            revision = paper.revision
            self.click(paper.preview_button)
            buf = paper.diff.get_buffer()
            diff = buf.get_text(*buf.get_bounds(), True)
            for value in (simulated.task_id, simulated.id, digest, model_digest, "time 0 to 51", "257 shared output times"):
                self.assertIn(value, diff)
            self.assertNotIn(measured.task_id, diff)
            self.assertNotIn(fits_digest, diff)
            self.assertEqual((source.get_text(*source.get_bounds(), True), paper.revision), (draft, revision))
            self.ui.win.lookup_action("page").activate(GLib.Variant("s", "conversation"))
            self.assertTrue(self.view.preview.get_mapped())
            self.assertEqual(self.view.preview.get_text(), replay)
            self.assertIs(self.view._sample_control, control)
            self.assertIsNone(control.playback.tick_id)
            self.assertIsNone(self.view.fits_output.get_first_child())
            with patch.object(files, "read_reviewed_bytes") as reread:
                self.text(methods)
                reread.assert_not_called()
            self.assertTrue(paper.diff.get_mapped())
            preview = paper.diff.get_buffer()
            self.assertEqual(preview.get_text(*preview.get_bounds(), True), diff)
            self.assertEqual(self.ui.entry.get_text(), "")
            self.assertEqual((source.get_text(*source.get_bounds(), True), paper.revision), (draft, revision))
            self.assertEqual(source.get_iter_at_mark(source.get_insert()).get_offset(), offset)
            assert_jobs("selected_fits_analysis", "run_orbit")
            self.assertIs(self.ui.session, session)
            self.jan.assert_not_called()

    def test_expired_solver_scope_and_replaced_model_never_start_the_engine(self):
        path = self.root / "c.json"
        path.write_bytes(ORBIT_INPUT)
        expires = self.ui.store._clock.now() + 300
        self.select(profiles.Rule("filesystem_read", ("orbit_solver",), profiles.ALLOW, "fixture", expires))
        self.view.entries.set_active_id("2")
        with patch.object(ac, "integrate_orbits") as engine:
            _, run = self.orbit_buttons()
            with patch.object(self.ui.store._clock, "now", return_value=expires + 1):
                run.emit("clicked")
                self.until(lambda: not self.ui.busy)
                self.assertEqual(self.ui.status.get_text(), "analysis_not_authorized")
            _, run = self.orbit_buttons()
            replacement = self.root / "replacement"
            replacement.write_bytes(ORBIT_INPUT)
            replacement.replace(path)
            self.click(run)
            self.until(lambda: not self.ui.busy)
            self.assertEqual(self.ui.status.get_text(), FOLDER_RELIST_NOTICES[self.ui.analysis.language])
            engine.assert_not_called()
        self.assertFalse(self.ui.analysis.controller._artifacts)

    @unittest.skipUnless(importlib.util.find_spec("scipy"), "optional orbit runtime unavailable")
    def test_large_epoch_endpoint_matches_the_live_and_reopened_sample_time(self):
        start, end = 2451545.125, 2451545.25
        model = json.loads(ORBIT_INPUT)
        model.update(epoch=start, end_time=end)
        (self.root / "c.json").write_text(json.dumps(model))
        self._choose_fits_row()
        self.view.entries.set_active_id("2")

        def displayed_times():
            self.assertTrue(self.view.preview.get_mapped())
            self.assertTrue(self.view.preview.get_selectable())
            return [float(line[4:].split(" ·", 1)[0]) for line in self.view.preview.get_text().splitlines()
                    if line.startswith("t = ")]

        with patch.object(ac, "integrate_orbits", wraps=ac.integrate_orbits) as engine:
            _, run = self.orbit_buttons()
            self.click(run)
            self.until(lambda: not self.ui.busy)
            self.assert_no_failed_turn()
            artifact = self.ui.analysis.controller.get(self.view._orbit_result)
            live_times = displayed_times()
            data = analysis_export.encode(artifact, "orbit")
            rows = json.loads(data)["payload"]["samples"]
            self.assertEqual([row[0] for row in rows], [start + (end - start) * i / 256 for i in range(257)])

            self.root = Path(self.profile_home) / "saved"
            self.root.mkdir(mode=0o700)
            (self.root / "orbit.json").write_bytes(data)
            self._choose_fits_row()
            digest = hashlib.sha256(data).hexdigest()
            self.text(f"Reopen the selected orbit result SHA-256: {digest}")
            self.assertIn(artifact.task_id, self.view.preview.get_text())
            self.assertIn(digest, self.view.preview.get_text())
            self.assertEqual((live_times, displayed_times()), ([end], [end, end]))
            self.assertEqual(engine.call_count, 1)
            self.jan.assert_not_called()

    @unittest.skipUnless(importlib.util.find_spec("scipy"), "optional orbit runtime unavailable")
    def test_changed_methods_source_explains_relisting_on_the_first_notice(self):
        (self.root / "c.json").write_bytes(ORBIT_INPUT)
        self._choose_fits_row()
        self.view.entries.set_active_id("2")
        self.text("Review the selected orbit model")
        self.click(self.view.orbit_controls.get_first_child().get_next_sibling())
        self.until(lambda: not self.ui.busy)
        self.assert_no_failed_turn()
        artifact = self.ui.analysis.controller.get(self.view._orbit_result)
        data = analysis_export.encode(artifact, "orbit")
        digest = hashlib.sha256(data).hexdigest()
        self.root = Path(self.profile_home) / "saved"
        self.root.mkdir()
        path = self.root / "result.json"
        path.write_bytes(data)
        paper = self.ui.manuscript
        draft = "Étoiles Δ\r\nMethods follow.\r\n"
        source = paper.source.get_buffer()
        source.set_text(draft)
        source.place_cursor(source.get_iter_at_offset(draft.index("Methods")))
        revision = paper.revision
        for trigger in ("paper map", "preview click", "chat map"):
            with self.subTest(trigger=trigger):
                self.ui.stack.set_visible_child_name("conversation")
                self._choose_fits_row()
                self.text(f"Reopen the selected orbit result SHA-256: {digest}")
                self.click(self.view.methods_button)
                self.click(paper.preview_button)
                old = paper.diff.get_buffer()
                self.assertIn(artifact.task_id, old.get_text(*old.get_bounds(), True))
                if trigger != "preview click":
                    self.ui.stack.set_visible_child_name("activity")
                replacement = path.with_suffix(".tmp")
                replacement.write_bytes(data)
                replacement.replace(path)
                if trigger == "preview click":
                    self.click(paper.preview_button)
                else:
                    self.ui.stack.set_visible_child_name("paper" if trigger == "paper map" else "conversation")
                notice = paper.note.get_text()
                self.assertIn(FOLDER_RELIST_NOTICES[self.ui.analysis.language], notice)
                for term in self.view.tr(("reopen the saved result", "SHA-256", "review Methods"),
                                         ("kaydedilmiş sonucu", "SHA-256", "Yöntemleri"),
                                         ("gespeicherte Ergebnis", "SHA-256", "Methodenvorschau")):
                    self.assertIn(term, notice)
                self.assertFalse(paper.preview_button.get_sensitive())
                self.assertEqual((old.get_char_count(), paper.diff.get_buffer().get_char_count()), (0, 0))
                self.assertEqual((source.get_text(*source.get_bounds(), True), paper.revision), (draft, revision))

    def save_orbit_file(self, button, target):
        # Set the test user's initial folder before GTK populates the native dialog.
        show = Gtk.FileChooserNative.show
        def show_in_output(dialog):
            dialog.set_current_folder(Gio.File.new_for_path(str(target.parent)))
            return show(dialog)

        self.assertTrue(button.get_mapped())
        with patch.object(Gtk.FileChooserNative, "show", show_in_output):
            self.click(button)
        chooser = self.ui.analysis.dialog
        self.assertEqual(chooser.get_action(), Gtk.FileChooserAction.SAVE)
        self.until(lambda: chooser.get_current_folder() is not None and
                   chooser.get_current_folder().get_path() == str(target.parent))
        chooser.set_current_name(target.name)
        self.until(lambda: chooser.get_file() is not None and chooser.get_file().get_path() == str(target))
        self.assertFalse(target.exists())
        inner, = [w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.FileChooserDialog)
                  and w.get_visible() and w.get_action() == Gtk.FileChooserAction.SAVE]
        inner.response(Gtk.ResponseType.ACCEPT)
        self.until(lambda: self.ui.analysis.dialog is None)

    @unittest.skipUnless(importlib.util.find_spec("scipy"), "optional orbit runtime unavailable")
    def test_refused_save_explains_how_to_retry_the_same_orbit(self):
        (self.root / "c.json").write_bytes(ORBIT_INPUT)
        shared = Path(self.profile_home) / "shared"
        shared.mkdir()
        destination = Path(self.profile_home) / "readable"
        destination.mkdir()
        destination.chmod(0o755)  # Other users may read the directory but cannot write to it.
        self._choose_fits_row()
        self.view.entries.set_active_id("2")
        self.text("Review the selected orbit model")
        controller = self.ui.analysis.controller
        with (patch.object(ac, "integrate_orbits", wraps=ac.integrate_orbits) as solver,
              patch.object(controller, "_job_scope", wraps=controller._job_scope) as jobs):
            self.click(self.view.orbit_controls.get_first_child().get_next_sibling())
            self.until(lambda: not self.ui.busy)
            self.assert_no_failed_turn()
            artifact = controller.get(self.view._orbit_result)
            preview = self.view.preview.get_text()
            for mode in (0o775, 0o757):
                with self.subTest(mode=oct(mode)):
                    shared.chmod(mode)
                    self.save_orbit_file(self.view._orbit_save, shared / "result.json")
                    self.assertEqual(list(shared.iterdir()), [])
                    notice = self.ui.status.get_text()
                    for part in self.view.tr(
                            ("No file was saved", "folder you own", "only you can write", "save this result again"),
                            ("Dosya kaydedilmedi", "size ait", "yalnızca sizin yazma izniniz", "yeniden kaydetmek"),
                            ("keine Datei gespeichert", "Ihnen gehört", "nur Sie schreiben", "erneut zu speichern")):
                        self.assertIn(part, notice)
                    self.assertIs(controller.get(artifact.id), artifact)
                    self.assertEqual(self.view.preview.get_text(), preview)

            target = destination / "result.json"
            self.save_orbit_file(self.view._orbit_save, target)
            saved = target.read_bytes()
            digest = hashlib.sha256(saved).hexdigest()
            payload = json.loads(saved)["payload"]
            self.assertEqual((payload["job_id"], payload["artifact_id"]), (artifact.task_id, artifact.id))
            self.assertEqual(payload["source_sha256"], hashlib.sha256(ORBIT_INPUT).hexdigest())
            self.root = destination
            self._choose_fits_row()
            self.text(f"Reopen the selected orbit result SHA-256: {digest}")
            self.assert_no_failed_turn()
            for value in (digest, artifact.task_id, artifact.id):
                self.assertIn(value, self.view.preview.get_text())
            self.assertEqual(self.view._sample_control.scale.get_value(), 257)
            self.assertEqual((jobs.call_count, solver.call_count), (1, 1))
        self.jan.assert_not_called()

    @unittest.skipUnless(importlib.util.find_spec("scipy"), "optional orbit runtime unavailable")
    def test_changed_end_time_needs_one_new_approval_and_preserves_the_original_run(self):
        shortened = ORBIT_INPUT.replace(b'"end_time":51', b'"end_time":25.5')
        (self.root / "c.json").write_bytes(ORBIT_INPUT)
        (self.root / "d.json").write_bytes(shortened)
        destination = Path(self.profile_home) / "results"
        destination.mkdir(mode=0o700)
        saved = []
        stale = None
        ctrl = self.ui.analysis.controller
        with (patch.object(ctrl, "_job_scope", wraps=ctrl._job_scope) as jobs,
              patch.object(ac, "integrate_orbits", wraps=ac.integrate_orbits) as engine,
              patch.object(ctrl, "_commit_result", wraps=ctrl._commit_result) as commits):
            def assert_attempts(count):
                self.assertEqual((jobs.call_count, engine.call_count, commits.call_count), (count,) * 3)

            self._choose_fits_row()
            for index, (data, end, filename) in enumerate(((ORBIT_INPUT, 51, "full.json"),
                                                          (shortened, 25.5, "half.json"))):
                self.view.entries.set_active_id(str(2 + index))
                _, run = self.orbit_buttons()
                digest = hashlib.sha256(data).hexdigest()
                self.assertIn(f"end_time: {end}", self.view.preview.get_text().splitlines())
                self.assertIn(digest, self.view.preview.get_text())
                if stale is not None:
                    stale.emit("clicked")  # Still unused, but reviewed for the other model.
                    self.assertFalse(self.ui.busy)
                assert_attempts(index)
                self.click(run)
                run.emit("clicked")
                self.until(lambda: not self.ui.busy)
                self.assert_no_failed_turn()
                run.emit("clicked")  # A delayed repeat after publication cannot start another job.
                self.assertFalse(self.ui.busy)
                assert_attempts(index + 1)
                artifact = ctrl.get(self.view._orbit_result)
                target = destination / filename
                self.save_orbit_file(self.view._orbit_save, target)
                raw = target.read_bytes()
                record = json.loads(raw)["payload"]
                self.assertEqual((record["job_id"], record["artifact_id"], record["source_sha256"]),
                                 (artifact.task_id, artifact.id, digest))
                self.assertEqual(record["samples"][-1][0], end)
                saved.append((target, raw, record))
                if index == 0:
                    _, stale = self.orbit_buttons()

            original, changed = (record for _, _, record in saved)
            self.assertEqual(original["inputs"] | {"end_time": "25.5"}, changed["inputs"])
            self.assertEqual(original["solver"], changed["solver"])
            for identity in ("source_sha256", "job_id", "artifact_id"):
                self.assertNotEqual(original[identity], changed[identity])
            self.root = destination
            self._choose_fits_row()
            for index, ((path, raw, record), number) in enumerate(zip(saved, (129, 257))):
                self.assertEqual(path.read_bytes(), raw)
                self.view.entries.set_active_id(str(index))
                digest = hashlib.sha256(raw).hexdigest()
                self.text(f"Reopen the selected orbit result SHA-256: {digest}")
                self.view._sample_control.scale.set_value(number)
                text = self.view.preview.get_text()
                for value in (digest, record["job_id"], record["artifact_id"], f"Sample {number}/257"):
                    self.assertIn(value, text)
                time, *states = record["samples"][number - 1]
                self.assertEqual(time, 25.5)
                for body, (state, radius) in enumerate(zip(states, (1, 4)), 1):
                    self.assertIn(f"t = {time} · Body {body} (x, y, vx, vy): " + ", ".join(map(str, state)), text)
                    phase = time / radius**1.5
                    speed = 1 / math.sqrt(radius)
                    position = (radius * math.cos(phase), radius * math.sin(phase))
                    velocity = (-speed * math.sin(phase), speed * math.cos(phase))
                    self.assertLess(math.dist(state[:2], position), 1e-8)
                    self.assertLess(math.dist(state[2:], velocity), 1e-8)
                assert_attempts(2)
            self.jan.assert_not_called()

    @unittest.skipUnless(importlib.util.find_spec("scipy"), "optional orbit runtime unavailable")
    def test_native_save_persists_only_the_selected_run_and_all_accepted_samples(self):
        source = self.root / "c.json"
        source.write_bytes(ORBIT_INPUT)
        destination = Path(self.profile_home).resolve() / "output"
        destination.mkdir(mode=0o700)
        self._choose_fits_row()
        self.view.entries.set_active_id("2")
        previous = None
        receipts = []
        analysis = self.ui.analysis
        with patch.object(ac, "integrate_orbits", wraps=ac.integrate_orbits) as engine:
            for number in (1, 2):
                _, run = self.orbit_buttons()
                self.click(run)
                self.until(lambda: not self.ui.busy)
                self.assert_no_failed_turn()
                ident = self.view._orbit_result
                art = analysis.controller.get(ident)
                if previous is not None:
                    old_button.emit("clicked")
                    self.assertIsNone(analysis.dialog)
                button = self.view.orbit_controls.get_first_child()
                target = destination / f"result-{number}.json"
                self.save_orbit_file(button, target)

                raw = target.read_bytes()
                digest = hashlib.sha256(raw).hexdigest()
                self.assertIn(digest, self.view.preview.get_text())
                saved = json.loads(raw)
                record = saved["payload"]
                canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
                self.assertEqual(hashlib.sha256(canonical).hexdigest(), saved["payload_sha256"])
                self.assertEqual((record["job_id"], record["artifact_id"]), (art.task_id, art.id))
                self.assertEqual(record["source_sha256"], hashlib.sha256(ORBIT_INPUT).hexdigest())
                self.assertEqual(record["inputs"]["states"], [["1", "0", "0", "1"], ["4", "0", "0", "0.5"]])
                self.assertEqual(record["inputs"]["units"], "normalized")
                self.assertEqual(record["inputs"]["frame"], "central-inertial-xy")
                self.assertEqual(record["solver"]["max_steps"], [0.25, 0.125])
                self.assertEqual(record["runtime"]["scipy"], art.solution.scipy_version)
                self.assertEqual(record["runtime"]["numpy"], art.solution.numpy_version)
                self.assertEqual(record["rhs_evaluations"], dict(zip(("coarse", "fine"), art.solution.rhs_evaluations)))
                self.assertEqual(record["max_position_difference"], art.solution.max_position_difference)
                self.assertEqual(len(record["samples"]), 257)
                self.assertEqual(record["samples"], [[s.time, *map(list, s.states)] for s in art.solution.samples])
                self.assertEqual(target.stat().st_mode & 0o777, 0o600)
                if previous is not None:
                    self.assertEqual(record["samples"], previous["samples"])
                    self.assertNotEqual(record["job_id"], previous["job_id"])
                    self.assertNotEqual(record["artifact_id"], previous["artifact_id"])
                    self.assertNotEqual(digest, old_digest)
                previous, old_button, old_digest = record, button, digest
                receipts.append((digest, art.task_id, art.id, record["samples"][-1]))
                self.assertEqual(engine.call_count, number)
        self.assertEqual(source.read_bytes(), ORBIT_INPUT)
        self.assertEqual(len(list(destination.iterdir())), 2)
        self.assertNotIn(old_digest, "\n".join(self.bubbles()))
        self.jan.assert_not_called()
        self._reopen_after_close(destination, receipts)

    def _reopen_after_close(self, destination, receipts):
        self.ui.win.close()
        self.until(lambda: not self.app.get_windows())
        self.ui = desktop.create_window(self.app, self.loop, self.bridge)
        self.until(lambda: self.ui.win.get_mapped())
        self.view, self.root = self.ui.chat_files, destination
        changed = json.loads((destination / "result-1.json").read_bytes())
        changed["payload"]["samples"][128][1][0] += 0.125
        copy = json.dumps(changed, separators=(",", ":")).encode()
        (destination / "z-inconsistent.json").write_bytes(copy)
        expires = self.ui.store._clock.now() + 300
        profile = profiles.Profile(id="read-orbit", name="Read saved orbit", based_on_mode="LOCAL_ONLY",
            filesystem_rules=(profiles.Rule("filesystem_read", ("orbit_result",), profiles.ALLOW, "fixture", expires),))
        self.ui.store.save(profile)
        self.ui.activate_profile(profile.id)
        self._choose_fits_row()
        request = "Reopen the selected orbit result"
        explain = "Explain the selected orbit sample"
        heading = "Interpretation of this simulated sample"
        controller = self.ui.analysis.controller
        previous_scale = None
        with (patch.object(ac, "integrate_orbits") as engine, patch.object(controller, "_job_scope") as reserve,
              patch.object(analysis_export, "write_new") as write):
            self.text(explain)
            self.assertIn("Reopen a saved orbit result", self.ui.status.get_text())
            self.view.entries.set_active_id("2")
            self.assertEqual(self.view.entries.get_active_text(), "z-inconsistent.json")
            self.text(f"{request} SHA-256: {hashlib.sha256(copy).hexdigest()}")
            notice = self.ui.status.get_text()
            self.assertIn("checksum stored inside this file", notice)
            activity = self.ui.activity_list.get_first_child()
            self.assertEqual(activity.task.reason, "orbit_payload_checksum_mismatch")
            self.assertTrue(activity.get_child().get_text().endswith(notice))
            self.assertEqual(self.view.preview.get_text(), "")
            self.assertFalse(self.ui.manuscript.preview_button.get_sensitive())
            for index, (digest, job, artifact, last) in enumerate(receipts):
                self.view.entries.set_active_id(str(index))
                self.text(request)
                recorded = "Payload checksum verified. Producer and IDs as recorded; no reference digest supplied."
                self.assertIn(recorded, self.view.preview.get_text().splitlines())
                self.assertIsNone(getattr(self.view._sample_control, "first_button", None))
                self.view._sample_control.scale.set_value(129)
                paper = self.ui.manuscript
                self.click(self.view.sample_table_button)
                self.assertIn(recorded, paper.note.get_text().splitlines())
                self.click(paper.preview_button)
                self.assertIn(recorded, paper.note.get_text().splitlines())
                old_table = paper.diff.get_buffer()
                self.assertIn("Sample 129/257", old_table.get_text(*old_table.get_bounds(), True))
                self.ui.stack.set_visible_child_name("conversation")
                self.text(f"{request} SHA-256: {digest}")
                self.assertEqual(old_table.get_char_count(), 0)
                self.assertNotIn(recorded, paper.note.get_text())
                if index == 0:
                    first = self.view._sample_control.box.get_last_child()
                    self.assertIsInstance(first, Gtk.Button)
                    self.assertEqual(first.get_label(), "Use as first result")
                    hints = [label for label in self.ui.entry.list_mnemonic_labels()
                             if label.is_ancestor(self.view._sample_control.box)]
                    self.assertEqual([label.get_text() for label in hints], ["Focus the message field (Alt+M)"])
                    hint, = hints
                    with patch.object(files, "read_reviewed_bytes") as reread:
                        self.ui.entry.set_text("Unsent question")
                        self.assertTrue(hint.mnemonic_activate(False))
                        self.assertTrue(self.ui.win.get_focus().is_ancestor(self.ui.entry))
                        self.assertEqual(self.ui.entry.get_text(), "Unsent question")
                        self.assertEqual(self.view._sample_control.scale.get_value(), 257)
                        self.click(first)
                        self.view.entries.set_active_id("1")
                        self.assertIsNone(hint.get_mnemonic_widget())
                        self.assertEqual(self.view.first_result_note.get_text(), "First result: result-1.json")
                        reread.assert_not_called()
                    self.text(f"{request} SHA-256: {receipts[1][0]}")
                    self.click(self.view._sample_control.first_button)
                    first.emit("clicked")
                    self.assertEqual(self.view.first_result_note.get_text(), "First result: result-2.json")
                    self.view.entries.set_active_id("0")
                    self.text(f"{request} SHA-256: {digest}")
                    self.text("Compare the two saved orbit results at t=25.5.")
                    self.assertTrue(hasattr(self.view, "comparison_note"))
                    comparison = self.view.comparison_note.get_text()
                    self.assertIn("Second minus first", comparison)
                    self.assertIn("Δx, Δy = 0.0, 0.0", comparison)
                    self.assertIn(receipts[1][0], comparison)
                    self.assertIn(digest, comparison)
                    self.assertIsNone(self.view._first_result)
                text = self.view.preview.get_text()
                self.assertTrue(self.view.preview.get_mapped())
                for value in (digest, job, artifact, "File matches the supplied SHA-256.", "N = 257",
                              "SciPy", "NumPy", *(str(v) for state in last[1:] for v in state)):
                    self.assertIn(value, text)
                scale = self.view._sample_control.scale
                if previous_scale is not None:
                    previous_scale.set_value(3)
                    self.assertEqual(self.view.preview.get_text(), text)
                path = destination / f"result-{index + 1}.json"
                rows = json.loads(path.read_bytes())["payload"]["samples"]
                if previous_scale is None:
                    self._check_sample_widths(scale, rows, digest, job, artifact)
                self._inspect_saved_samples(scale, rows, digest, job, artifact)
                self._check_sample_playback(rows, digest, job, artifact, ("24", "60")[index])
                scale.set_value(129)
                with patch.object(files, "read_reviewed_bytes") as reread:
                    self._check_explanation_visibility(explain, rows[128], digest, job, artifact)
                    reread.assert_not_called()
                text = self.view.preview.get_text()
                for value in (heading + " · t = 25.5", "Sample 129/257", digest, job, artifact, "normalized length"):
                    self.assertIn(value, text)
                for body, (x, y, vx, vy) in enumerate(rows[128][1:], 1):
                    line, = [s for s in text.splitlines() if s.startswith(f"Body {body}: radius = ")]
                    radius, speed = line.split(" = ", 1)[1].split(" · speed = ")
                    self.assertAlmostEqual(float(radius), math.sqrt(x*x + y*y), places=14)
                    self.assertAlmostEqual(float(speed), math.sqrt(vx*vx + vy*vy), places=14)
                self.assertNotIn(heading, "\n".join(self.bubbles()))
                self.assertNotIn(job, "\n".join(self.bubbles()))
                scale.set_value(128)
                with patch.object(files, "read_reviewed_bytes") as reread:
                    self.text("How far apart are the two bodies at the selected sample?")
                    reread.assert_not_called()
                text = self.view.preview.get_text()
                prefix = "Distance between the bodies (normalized length): "
                distance, = [line[len(prefix):] for line in text.splitlines() if line.startswith(prefix)]
                time, first, second = rows[127]
                self.assertAlmostEqual(float(distance), math.dist(first[:2], second[:2]), places=14)
                for value in (f"t = {time}", "Sample 128/257", digest, job, artifact):
                    self.assertIn(value, text)
                scale.set_value(130)
                self.assertNotIn(heading, self.view.preview.get_text())
                # Change the selection during GTK publication, before Send returns.
                def move_on_explanation(label, _property):
                    if heading in label.get_text():
                        scale.set_value(131)
                handler = self.view.preview.connect("notify::label", move_on_explanation)
                try:
                    self.text(explain)
                finally:
                    self.view.preview.disconnect(handler)
                self.assertIn("Sample 131/257", self.view.preview.get_text())
                self.assertNotIn(heading, self.view.preview.get_text())
                old_picture = scale.get_parent().get_first_child()
                self.assertIn("131/257", old_picture.get_alternative_text())
                self._check_sample_table(path, expires)
                self._check_methods_proposal(path, expires)
                previous_scale = scale
                playback = self.view._sample_control.playback
                self.click(playback.button)
                self.view.entries.set_active_id(str(1 - index))
                self.assertIsNone(playback.tick_id)
                self.assertIsNone(old_picture.get_paintable())
                self.assertFalse(old_picture.get_alternative_text())
                self.assertFalse(self.ui.manuscript.preview_button.get_sensitive())
                self.assertEqual(self.ui.manuscript.diff.get_buffer().get_char_count(), 0)
                scale.set_value(4)
                self.assertEqual(self.view.preview.get_text(), "")
                self.view.entries.set_active_id(str(index))
                self.text(f"{request} SHA-256: {receipts[1-index][0]}")
                self.assertIn("does not match", self.ui.status.get_text())
                self.assertEqual(self.view.preview.get_text(), "")
                self.assertNotIn(digest, "\n".join(self.bubbles()))

            started, release = Event(), Event()
            read = files.read_reviewed_bytes
            def delayed(*args, **kwargs):
                data = read(*args, **kwargs)
                started.set()
                if not release.wait(5):
                    raise AssertionError("saved orbit read timeout")
                return data
            with patch.object(files, "read_reviewed_bytes", side_effect=delayed):
                self.ui.entry.set_text(request)
                self.click(self.ui.send)
                try:
                    self.until(started.is_set)
                    self.view.entries.set_active_id("0")
                    self.view.entries.set_active_id("1")
                finally:
                    release.set()
                self.until(lambda: not self.ui.busy)
            self.assertEqual(self.view.preview.get_text(), "")
            self.text(request)
            self.assertIn(receipts[1][1], self.view.preview.get_text())
            self._check_stale_explanation_reveals(request, explain, expires)
            now = [expires - 1]
            def revoke_on_explanation(label, _property):
                if heading in label.get_text():
                    now[0] = expires + 1
            handler = self.view.preview.connect("notify::label", revoke_on_explanation)
            try:
                with patch.object(self.ui.store._clock, "now", side_effect=lambda: now[0]):
                    self.text(explain)
                    self.assertEqual(self.view.preview.get_text(), "")
                    self.assertIsNone(self.view.orbit_controls.get_first_child())
            finally:
                self.view.preview.disconnect(handler)
            self.text(request)
            scale = self.view._sample_control.scale
            picture = scale.get_parent().get_first_child()
            playback = self.view._sample_control.playback
            self.click(playback.button)
            at_revocation = scale.get_value()
            with patch.object(self.ui.store._clock, "now", return_value=expires + 1):
                self.until(lambda: self.view._sample_control is None)
                self.assertEqual(scale.get_value(), at_revocation)
                self.assertIsNone(playback.tick_id)
                self.assertIsNone(picture.get_paintable())
                self.assertFalse(picture.get_alternative_text())
                self.assertIsNone(self.view.orbit_controls.get_first_child())
                self.assertEqual(self.view.preview.get_text(), "")
                self.assertEqual(self.view.preview_scroll.get_min_content_height(), 48)
                self.view.refresh()
                self.assertEqual(self.view.preview.get_text(), "")
                self.assertTrue(self.view.current("file"))
            self.view.entries.set_active_id("0")
            self.text(request)
            # Returning to the chat page must validate the whole result before
            # GTK can paint it, even between periodic permission checks.
            from gi.repository import GLib
            control = self.view._sample_control
            control.scale.set_value(129)
            self.ui.win.change_action_state("page", GLib.Variant("s", "models"))
            self.until(lambda: not control.picture.get_mapped())
            with patch.object(self.ui.store._clock, "now", return_value=expires + 1):
                self.ui.win.change_action_state("page", GLib.Variant("s", "conversation"))
                self.assertEqual(self.view.preview.get_text(), "")
                self.assertIsNone(self.view._sample_control)
                self.assertIsNone(control.picture.get_paintable())
                self.assertFalse(control.picture.get_alternative_text())
                self.assertEqual(control.legend.get_text(), "")
                self.assertFalse(self.view.methods_button.get_visible())
                self.until(lambda: control.box.get_parent() is None)
            self.text(request)
            scale = self.view._sample_control.scale
            first = destination / "result-1.json"
            replacement = first.with_suffix(".tmp")
            replacement.write_bytes(first.read_bytes())
            replacement.replace(first)
            scale.emit("move-slider", Gtk.ScrollType.START)
            self.assertEqual(self.ui.status.get_text(), FOLDER_RELIST_NOTICES[self.ui.analysis.language])
            self.assertIsNone(self.view.orbit_controls.get_first_child())
            self.assertEqual(self.view.preview.get_text(), "")
            self.view.entries.set_active_id("1")
            path = destination / "result-2.json"
            worker = self.view.run_worker
            async def replace_after_read(*args):
                result = await worker(*args)
                replacement = path.with_suffix(".tmp")
                replacement.write_bytes(path.read_bytes()[:-20])
                replacement.replace(path)
                return result
            with patch.object(self.view, "run_worker", side_effect=replace_after_read):
                self.text(request)
            self.assertEqual(self.ui.status.get_text(), FOLDER_RELIST_NOTICES[self.ui.analysis.language])
            self.assertEqual(self.view.preview.get_text(), "")
            self.assertFalse(controller._artifacts)
            reserve.assert_not_called()
            engine.assert_not_called()
            write.assert_not_called()
            self.jan.assert_not_called()

    def _check_sample_playback(self, rows, digest, job, artifact, rate):
        control = self.view._sample_control
        scale, playback = control.scale, control.playback
        button = playback.button
        settings = scale.get_settings()
        original_motion = settings.get_property("gtk-enable-animations")
        try:
            settings.set_property("gtk-enable-animations", True)
            self.assertIsNone(playback.tick_id)
            self.assertEqual(scale.get_value(), len(rows))
            playback.rate.set_active_id(rate)
            self.assertTrue(scale.grab_focus())
            self.assertIs(self.ui.win.get_focus(), scale)
            with patch.object(button, "add_tick_callback", wraps=button.add_tick_callback) as add:
                self.assertTrue(playback.keys.get_item(0).get_action().activate(
                    Gtk.ShortcutActionFlags.EXCLUSIVE, scale, None))
                old_frame, = add.call_args.args
            self.assertEqual(scale.get_value(), 1)
            self.until(lambda: scale.get_value() >= 3)
            self.click(button)
            index = int(scale.get_value()) - 1
            self.assertFalse(old_frame(button, button.get_frame_clock()))
            self.assertEqual(int(scale.get_value()), index + 1)
            for value in (digest, job, artifact, f"t = {rows[index][0]} · {index + 1}/{len(rows)}"):
                self.assertIn(value, control.picture.get_alternative_text())
            for body, state in enumerate(rows[index][1:], 1):
                self.assertIn(f"Body {body} (x, y, vx, vy): " + ", ".join(map(str, state)), self.view.preview.get_text())
            scale.set_value(len(rows) - 1)
            self.click(button)
            self.until(lambda: scale.get_value() == len(rows) and playback.tick_id is None)
            self.click(button)
            settings.set_property("gtk-enable-animations", False)
            self.assertIsNone(playback.tick_id)
            self.assertFalse(button.get_sensitive())
            self.assertTrue(scale.get_sensitive())
            scale.emit("move-slider", Gtk.ScrollType.STEP_FORWARD)
            self.assertEqual(scale.get_value(), 2)
            settings.set_property("gtk-enable-animations", True)
            self.assertIsNone(playback.tick_id)
            self.click(button)
            self.assertFalse(old_frame(button, button.get_frame_clock()))
            self.ui.stack.set_visible_child_name("models")
            self.assertIsNone(playback.tick_id)
            self.ui.stack.set_visible_child_name("conversation")
            self.assertEqual(scale.get_value(), 2)
            self.assertIsNone(playback.tick_id)
        finally:
            settings.set_property("gtk-enable-animations", original_motion)

    def _check_sample_table(self, path, expires):
        raw = path.read_bytes()
        payload = json.loads(raw)["payload"]
        time, *states = payload["samples"][128]
        paper, scale = self.ui.manuscript, self.view._sample_control.scale
        scale.set_value(129)
        draft = "Café Δ\r\nResults follow.\r\n"
        offset = draft.index("Results")
        source = paper.source.get_buffer()
        source.set_text(draft)
        source.place_cursor(source.get_iter_at_offset(offset))

        def editor_state():
            return (source.get_text(*source.get_bounds(), True), paper.revision,
                    source.get_iter_at_mark(source.get_insert()).get_offset(),
                    source.get_can_undo(), source.get_can_redo())

        original = editor_state()
        matched = "File matches the supplied SHA-256."
        self.assertTrue(self.view.sample_table_button.get_mapped())
        with patch.object(files, "read_reviewed_bytes") as reread:
            self.click(self.view.sample_table_button)
            self.assertEqual(self.ui.stack.get_visible_child_name(), "paper")
            self.assertEqual(paper.preview_button.get_label(), "Preview table at cursor")
            self.assertIn(matched, paper.note.get_text().splitlines())
            self.assertEqual(paper.diff.get_buffer().get_char_count(), 0)
            self.click(paper.preview_button)
            self.assertIn(matched, paper.note.get_text().splitlines())
            reread.assert_not_called()
        buf = paper.diff.get_buffer()
        diff = buf.get_text(*buf.get_bounds(), True)
        self.assertIn("@@ -1,0 +2,", diff)
        lines = [line[1:] for line in diff.splitlines()[3:]]
        first = lines.index(r"Body & $x$ & $y$ & $v_x$ & $v_y$ \\") + 1
        self.assertEqual(lines[first:lines.index(r"\end{tabular}")],
                         [" & ".join(map(str, (body, *state))) + r" \\" for body, state in enumerate(states, 1)])
        for value in (f"Sample 129/257 at normalized time $t={time}$", "central-inertial-xy", "normalized length",
                      payload["job_id"], payload["artifact_id"], payload["source_sha256"], hashlib.sha256(raw).hexdigest()):
            self.assertIn(value, diff)
        proposed = draft[:offset] + "\r\n".join(lines) + "\r\n" + draft[offset:]
        self.assertIn(hashlib.sha256(proposed.encode()).hexdigest(), paper.note.get_text())
        self.click(paper.preview_button)
        self.assertEqual(buf.get_char_count(), 0)
        current = paper.diff.get_buffer()
        self.assertEqual(current.get_text(*current.get_bounds(), True), diff)
        self.ui.stack.set_visible_child_name("conversation")
        previous = self.view.preview.get_text()
        with patch.object(files, "read_reviewed_bytes") as reread:
            self.text("Compare the two saved orbit results at t=25.5.")
            reread.assert_not_called()
        self.assertIn("one saved orbit result at a time", self.bubbles()[-1])
        self.assertEqual(self.view.preview.get_text(), previous)
        self.assertEqual(current.get_text(*current.get_bounds(), True), diff)
        self.assertEqual(editor_state(), original)
        with patch.object(files, "read_reviewed_bytes") as reread:
            self.text("Draft a table for the selected saved orbit sample.")
            reread.assert_not_called()
        self.assertEqual(self.ui.stack.get_visible_child_name(), "paper")
        self.assertEqual(self.ui.status.get_text(), "Opened Paper Studio for review. See the preview note.")
        self.assertEqual(self.ui.entry.get_text(), "")
        self.assertEqual(current.get_char_count(), 0)
        current = paper.diff.get_buffer()
        self.assertEqual(current.get_text(*current.get_bounds(), True), diff)
        self.assertEqual(editor_state(), original)
        current.place_cursor(current.get_start_iter())
        source.move_mark(source.get_selection_bound(), source.get_start_iter())
        source.place_cursor(source.get_iter_at_offset(offset))  # Collapse selection at the same insert mark.
        self.assertEqual(current.get_text(*current.get_bounds(), True), diff)

        other = draft.index("é") + 1
        source.place_cursor(source.get_iter_at_offset(other))
        self.assertEqual(current.get_char_count(), 0)
        self.assertNotIn("SHA-256", paper.note.get_text())
        self.assertTrue(paper.preview_button.get_sensitive())
        self.click(paper.preview_button)
        moved = paper.diff.get_buffer()
        self.assertEqual(moved.get_text(*moved.get_bounds(), True).splitlines()[3:],
                         ["-Café Δ", "+Café", *["+" + line for line in lines], "+ Δ"])
        inserted = "\r\n" + "\r\n".join(lines) + "\r\n"
        after = draft[:other] + inserted + draft[other:]
        self.assertIn(hashlib.sha256(after.encode()).hexdigest(), paper.note.get_text())
        source.place_cursor(source.get_iter_at_offset(offset))
        source.place_cursor(source.get_iter_at_offset(other))
        self.assertEqual(moved.get_char_count(), 0)
        self.assertEqual(paper.diff.get_buffer().get_char_count(), 0)
        source.place_cursor(source.get_iter_at_offset(offset))
        self.click(paper.preview_button)
        self.assertEqual(editor_state(), original)
        source.begin_user_action()
        source.insert_at_cursor("edit")
        source.end_user_action()
        self.assertEqual(paper.diff.get_buffer().get_char_count(), 0)
        source.undo()
        self.assertEqual(source.get_text(*source.get_bounds(), True), draft)
        self.assertEqual(paper.diff.get_buffer().get_char_count(), 0)

        # A→B→A while GTK publishes the diff cannot revive the old proposal.
        def reselect(view, _property):
            if view.get_buffer().get_char_count():
                scale.set_value(130)
                scale.set_value(129)
        handler = paper.diff.connect("notify::buffer", reselect)
        try:
            self.click(paper.preview_button)
        finally:
            paper.diff.disconnect(handler)
        self.assertFalse(paper.preview_button.get_sensitive())
        self.assertNotIn(matched, paper.note.get_text())
        self.assertEqual(paper.diff.get_buffer().get_char_count(), 0)
        self.ui.stack.set_visible_child_name("conversation")
        self.click(self.view.sample_table_button)
        self.click(paper.preview_button)
        self.ui.stack.set_visible_child_name("conversation")
        with patch.object(self.ui.store._clock, "now", return_value=expires + 1):
            self.ui.stack.set_visible_child_name("paper")
            self.assertFalse(paper.preview_button.get_sensitive())
            self.assertEqual(paper.diff.get_buffer().get_char_count(), 0)
        self.ui.stack.set_visible_child_name("conversation")
        self.assertEqual(path.read_bytes(), raw)
        scale.set_value(131)

    def _check_methods_proposal(self, path, expires):
        paper = self.ui.manuscript
        raw = path.read_bytes()
        payload = json.loads(raw)["payload"]
        draft = "Café Δ\n\\section{Methods}\r\nFollowing text.\r\n"
        offset = draft.index("Following")
        source = paper.source.get_buffer()
        source.set_text(draft)
        source.place_cursor(source.get_iter_at_offset(offset))
        revision = paper.revision
        with patch.object(files, "read_reviewed_bytes") as reread:
            self.click(self.view.methods_button)
            self.assertEqual(self.ui.stack.get_visible_child_name(), "paper")
            self.assertEqual(paper.diff.get_buffer().get_char_count(), 0)
            self.assertEqual(paper.preview_button.get_label(), "Preview Methods at cursor")
            self.click(paper.preview_button)
            reread.assert_not_called()
        buf = paper.diff.get_buffer()
        diff = buf.get_text(*buf.get_bounds(), True)
        # A late invalidation from the measurement-table owner cannot clear this run.
        paper.clear_evidence(owner=self.ui.analysis, read_access_lost=True)
        self.assertIs(paper.diff.get_buffer(), buf)
        self.assertIn("@@ -2,0 +3,", diff)
        self.assertFalse(paper.diff.get_editable())
        self.assertNotIn("Sample 131", diff)
        text = "\r\n".join(line[1:] for line in diff.splitlines()[3:]) + "\r\n"
        self.assertTrue(text.startswith(r"\paragraph{Orbit simulation}"))
        declared, solver = payload["inputs"], payload["solver"]
        counts = payload["rhs_evaluations"]
        for value in (payload["job_id"], payload["artifact_id"], payload["source_sha256"],
                      hashlib.sha256(raw).hexdigest(), declared["frame"], declared["units"],
                      f"time {declared['epoch']} to {declared['end_time']}",
                      f"maximum steps {solver['max_steps'][0]} and {solver['max_steps'][1]}",
                      f"relative tolerance {solver['rtol']} and absolute tolerance {solver['atol']}",
                      f"{counts['coarse']} and {counts['fine']} right-hand-side evaluations",
                      f"{len(payload['samples'])} shared output times", str(payload["max_position_difference"]),
                      f"SciPy {payload['runtime']['scipy']}", f"NumPy {payload['runtime']['numpy']}"):
            self.assertIn(value, text)
        after = draft[:offset] + text + draft[offset:]
        for value in (f"source revision {revision}", hashlib.sha256(draft.encode()).hexdigest(),
                      hashlib.sha256(after.encode()).hexdigest()):
            self.assertIn(value, paper.note.get_text())
        self.assertEqual(source.get_text(*source.get_bounds(), True), draft)
        self.assertEqual(paper.revision, revision)
        source.begin_user_action()
        source.insert_at_cursor("edit")
        source.end_user_action()
        self.assertEqual(paper.diff.get_buffer().get_char_count(), 0)
        source.undo()
        self.assertEqual(source.get_text(*source.get_bounds(), True), draft)
        self.assertGreater(paper.revision, revision)
        self.assertEqual(paper.diff.get_buffer().get_char_count(), 0)
        self.click(paper.preview_button)
        self.assertGreater(paper.diff.get_buffer().get_char_count(), 0)
        self.ui.stack.set_visible_child_name("conversation")
        with patch.object(self.ui.store._clock, "now", return_value=expires + 1):
            self.ui.stack.set_visible_child_name("paper")
            self.assertEqual(paper.diff.get_buffer().get_char_count(), 0)
            self.assertFalse(paper.preview_button.get_sensitive())
            self.assertNotIn(FOLDER_RELIST_NOTICES[self.ui.analysis.language], paper.note.get_text())
        self.assertEqual(path.read_bytes(), raw)
        self.ui.stack.set_visible_child_name("conversation")
        # A fresh reopen selects the same science, with its own file check.
        source.place_cursor(source.get_iter_at_offset(offset))
        for suffix, file_check in (
            ("", "Payload checksum verified. Producer and IDs as recorded; no reference digest supplied."),
            (" SHA-256: " + hashlib.sha256(raw).hexdigest(), "File matches the supplied SHA-256."),
        ):
            self.text("Reopen the selected orbit result" + suffix)
            self.assertIn(file_check, self.view.preview.get_text().splitlines())
            self.click(self.view.methods_button)
            self.assertIn(file_check, paper.note.get_text().splitlines())
            self.click(paper.preview_button)
            self.assertIn(file_check, paper.note.get_text().splitlines())
            current = paper.diff.get_buffer()
            self.assertEqual(current.get_text(*current.get_bounds(), True), diff)
            self.ui.stack.set_visible_child_name("conversation")

    def _check_explanation_visibility(self, command, sample, digest, job, artifact):
        from gi.repository import Pango

        label = self.view.preview
        inner = self.view.preview_scroll.get_child()
        outer = self.view.preview_scroll.get_ancestor(Gtk.Viewport)
        entry = self.ui.entry
        self.ui.win.set_default_size(920, 650)
        self.until(lambda: self.ui.win.get_height() == 650 and outer.get_height() > inner.get_height())
        self.assertTrue(entry.grab_focus())
        focus = self.ui.win.get_focus()
        self.assertTrue(focus.is_ancestor(entry))
        scroll = outer.get_vadjustment()
        scroll.set_value(scroll.get_upper())
        self.until(lambda: inner.translate_coordinates(outer, 0, inner.get_height())[1] <= 0)
        inner.get_vadjustment().set_value(inner.get_vadjustment().get_upper())
        entry.set_text(command)
        entry.emit("activate")  # Same entry action as Return. No more input before checking both lines.
        epoch, first, second = sample
        separation = math.hypot(first[0] - second[0], first[1] - second[1])
        paragraphs = (f"Interpretation of this simulated sample · t = {epoch}",
                      f"Distance between the bodies (normalized length): {separation}")

        def lines_visible():
            layout = label.get_layout()
            text = layout.get_text().encode()
            _, offset = label.get_layout_offsets()
            for paragraph in paragraphs:
                target = paragraph.encode()
                if target not in text:
                    return False
                first_byte = text.index(target)
                last_byte = first_byte + len(target)
                it = layout.get_iter()
                while True:
                    line = it.get_line_readonly()
                    start = line.get_start_index()
                    if start < last_byte and first_byte < start + line.get_length():
                        _, bounds = it.get_line_extents()
                        for viewport in (inner, outer):
                            x, y = label.translate_coordinates(viewport, 0, offset)
                            x += label.get_layout_offsets()[0] + bounds.x / Pango.SCALE
                            y += bounds.y / Pango.SCALE
                            if not (0 <= x and x + bounds.width / Pango.SCALE <= viewport.get_width()
                                    and 0 <= y and y + bounds.height / Pango.SCALE <= viewport.get_height()):
                                return False
                    if not it.next_line():
                        break
            return True

        self.until(lines_visible)
        self.assertIs(self.ui.win.get_focus(), focus)
        self.assertEqual(self.view._sample_control.scale.get_value(), 129)
        for value in (digest, job, artifact):
            self.assertIn(value, label.get_text())

    def _check_stale_explanation_reveals(self, reopen, explain, expires):
        from gi.repository import Gdk

        label = self.view.preview
        outer = self.view.preview_scroll.get_ancestor(Gtk.Viewport).get_vadjustment()
        inner = self.view.preview_scroll.get_vadjustment()
        for change in ("sample", "entry", "grant", "grant during inner scroll"):
            with self.subTest(change=change):
                scale = self.view._sample_control.scale
                clock = label.get_frame_clock()
                frame = clock.get_frame_counter()
                now = [expires - 1]
                def scroll_inner(*args):
                    if change == "grant during inner scroll":
                        now[0] = expires + 1
                with (patch.object(self.ui.store._clock, "now", side_effect=lambda: now[0]),
                      patch.object(inner, "clamp_page", side_effect=scroll_inner) as inner_write,
                      patch.object(outer, "clamp_page") as outer_write):
                    self.ui.entry.set_text(explain)
                    self.ui.entry.emit("activate")
                    self.assertIn("Interpretation of this simulated sample", label.get_text())
                    if change == "sample":
                        scale.set_value(1)
                    elif change == "entry":
                        self.view.entries.set_active_id("0")
                    elif change == "grant":
                        now[0] = expires + 1
                    clock.request_phase(Gdk.FrameClockPhase.AFTER_PAINT)
                    self.until(lambda: clock.get_frame_counter() > frame)
                    outer_write.assert_not_called()
                    self.assertEqual(inner_write.call_count, int(change == "grant during inner scroll"))
                self.view.entries.set_active_id("1")
                self.text(reopen)

    def _check_sample_widths(self, scale, rows, digest, job, artifact):
        win, panel, preview = self.ui.win, self.view.panel, self.view.preview
        page = self.ui.stack.get_visible_child()
        scroll = preview.get_ancestor(Gtk.ScrolledWindow)
        viewport = scroll.get_child()
        scale.set_value(129)
        self.assertTrue(scale.grab_focus())
        for width, seed in ((760, 1000), (360, 400), (760, 1000)):
            # Resolve the current sidebar and workspace margins before requesting
            # the result width. A window size alone does not measure the panel.
            win.set_default_size(seed, 850)
            self.until(lambda: win.get_width() == seed and self.ui.page_menu.get_visible() == (width == 360)
                       and panel.get_width() == page.get_width() == viewport.get_width())
            win.set_default_size(seed - panel.get_width() + width, 850)
            self.until(lambda: panel.get_width() == viewport.get_width() == width)
            picture = scale.get_parent().get_first_child()
            self.until(lambda: picture.get_width() == width and picture.get_height() >= 240)
            self.assertIs(win.get_focus(), scale)
            self.assertEqual(scale.get_value(), 129)
            for value in (digest, job, artifact, "normalized units", "central-inertial-xy", "Sample 129/257"):
                self.assertIn(value, preview.get_text())
            time, *states = rows[128]
            for body, state in enumerate(states, 1):
                self.assertIn(f"t = {time} · Body {body} (x, y, vx, vy): " + ", ".join(map(str, state)), preview.get_text())
            ink, _ = preview.get_layout().get_pixel_extents()
            x, _ = preview.translate_coordinates(viewport, *preview.get_layout_offsets())
            self.assertGreaterEqual(x + ink.x, 0)
            self.assertLessEqual(x + ink.x + ink.width, width)
            for h in (scroll.get_hadjustment(), page.get_hadjustment()):
                self.assertLessEqual(h.get_upper(), h.get_page_size() + 1)
            if width == 360:
                self.assertTrue(self.view.read_button.grab_focus())
                self.assertTrue(win.child_focus(Gtk.DirectionType.TAB_FORWARD))
                self.assertIs(win.get_focus(), preview)
                vertical = scroll.get_vadjustment()
                self.assertGreaterEqual(vertical.get_page_size(), 160)
                vertical.set_value(vertical.get_upper())
                self.assertAlmostEqual(vertical.get_value() + vertical.get_page_size(), vertical.get_upper(), delta=1)
                self.assertTrue(win.child_focus(Gtk.DirectionType.TAB_FORWARD))
                self.assertIs(win.get_focus(), scale)
                # The result can finish laying out after focus scrolls to the
                # slider. Reproduce the 21 px overhang from the compact view.
                visible = page.get_vadjustment()
                ok, bounds = scale.compute_bounds(page.get_child().get_child())
                self.assertTrue(ok)
                bottom = bounds.get_y() + bounds.get_height()
                visible.set_value(bottom - visible.get_page_size() - 21)
                self.assertAlmostEqual(bottom - visible.get_value() - visible.get_page_size(), 21, delta=1)
                scale.emit("move-slider", Gtk.ScrollType.STEP_FORWARD)
                self.assertIn("Sample 130/257", preview.get_text())
                self.until(lambda: bottom <= visible.get_value() + visible.get_page_size() + 1)
                scale.emit("move-slider", Gtk.ScrollType.STEP_BACKWARD)

    def _inspect_saved_samples(self, scale, rows, digest, job, artifact):
        self.assertIsInstance(scale, Gtk.Scale)
        self.assertIs(scale.get_prev_sibling().get_mnemonic_widget(), scale)
        self.assertTrue(scale.get_mapped() and scale.grab_focus())
        self.assertIs(self.ui.win.get_focus(), scale)
        with patch.object(files, "read_reviewed_bytes") as reread:
            for index, key_action in ((0, Gtk.ScrollType.START), (128, Gtk.ScrollType.STEP_FORWARD),
                                      (256, Gtk.ScrollType.END)):
                if index == 128:
                    scale.set_value(128)  # One arrow step to the 129th stored sample.
                scale.emit("move-slider", key_action)
                self.assertEqual(scale.get_value(), index + 1)
                time, *states = rows[index]
                text = self.view.preview.get_text()
                picture = scale.get_parent().get_first_child()
                self.assertTrue(picture.get_mapped())
                self.assertEqual(picture.get_content_fit(), Gtk.ContentFit.CONTAIN)
                self.assertEqual((picture.get_paintable().get_width(), picture.get_paintable().get_height()), (300, 280))
                for value in (digest, job, artifact, f"t = {time} · {index + 1}/257", "equal scale"):
                    self.assertIn(value, picture.get_alternative_text())
                for value in (digest, job, artifact, f"Sample {index + 1}/257", "central-inertial-xy", "normalized units"):
                    self.assertIn(value, text)
                for i, state in enumerate(states, 1):
                    self.assertIn(f"t = {time} · Body {i} (x, y, vx, vy): " + ", ".join(map(str, state)), text)
            reread.assert_not_called()

    @unittest.skipUnless(importlib.util.find_spec("scipy"), "optional orbit runtime unavailable")
    def test_orbit_save_rechecks_write_and_result_read_after_chooser_open(self):
        (self.root / "c.json").write_bytes(ORBIT_INPUT)
        expires = self.ui.store._clock.now() + 300
        self.select(profiles.Rule("filesystem_write", ("orbit_analysis_export",), profiles.ALLOW, "fixture", expires))
        self.view.entries.set_active_id("2")
        _, run = self.orbit_buttons()
        self.click(run)
        self.until(lambda: not self.ui.busy)
        self.assert_no_failed_turn()
        analysis = self.ui.analysis
        target = self.root / "denied.json"
        button = self.view.orbit_controls.get_first_child()
        for lost in ("write", "read"):
            self.click(button)
            chooser = analysis.dialog
            with patch.object(chooser, "get_file", return_value=Gio.File.new_for_path(str(target))):
                if lost == "write":
                    with patch.object(self.ui.store._clock, "now", return_value=expires + 1):
                        chooser.emit("response", Gtk.ResponseType.ACCEPT)
                else:
                    with analysis.lock:
                        analysis.grants.remove(("orbit_artifact_read", self.view._orbit_result))
                    chooser.emit("response", Gtk.ResponseType.ACCEPT)
            self.assertIsNone(analysis.dialog)
            self.assertFalse(target.exists())
        self.assertEqual(self.view.preview.get_text(), "")

    @unittest.skipUnless(importlib.util.find_spec("scipy"), "optional orbit runtime unavailable")
    def test_lost_authority_or_changed_input_at_solver_commit_refuses_the_completed_result(self):
        path = self.root / "c.json"
        path.write_bytes(ORBIT_INPUT)
        self.select()
        self.view.entries.set_active_id("2")
        ctrl = self.ui.analysis.controller
        commit = ctrl._commit_result
        for change in ("reselect", "revoke", "replace"):
            _, run = self.orbit_buttons()
            ready, release = Event(), Event()

            def delayed(job, artifact):
                ready.set()
                if not release.wait(5):
                    raise AssertionError("orbit publication test timeout")
                return commit(job, artifact)

            with self.subTest(change=change), patch.object(ctrl, "_commit_result", side_effect=delayed):
                self.click(run)
                try:
                    self.until(ready.is_set)
                    if change == "reselect":
                        self.view.entries.set_active_id("0")
                        self.view.entries.set_active_id("2")
                    elif change == "revoke":
                        with self.ui.analysis.lock:
                            grant, = self.ui.analysis.grants
                            self.assertEqual(grant[0], "run_orbit")
                            self.ui.analysis.grants.remove(grant)
                    else:
                        replacement = self.root / "replacement"
                        replacement.write_bytes(ORBIT_INPUT)
                        replacement.replace(path)
                finally:
                    release.set()
                self.until(lambda: not self.ui.busy)
                self.assertFalse(ctrl._artifacts)
                self.assertFalse(self.ui.analysis.grants)
                self.assertNotIn("Simulated", self.view.preview.get_text())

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
