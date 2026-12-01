# SPDX-License-Identifier: AGPL-3.0-only
"""Use the production picker and GTK event loop; no solver or external data."""
import gc
import hashlib
import json
import time
import weakref
from decimal import Decimal
from pathlib import Path
from threading import get_ident
from unittest.mock import patch

from test_desktop import DesktopFixture, Gio, Gtk
from tihulu_jarvis import analysis_ui, orbit_card, profiles
from tihulu_jarvis.profiles import Profile, Rule
from tihulu_jarvis.selected_csv import SelectedCSV
from tihulu_jarvis.voice.m1 import Hold


FIRST = b"step,time,x,y\n0,0,1,0\n6200,6.2,-2,7\n6283,6.283,0.25,-3\n"
SECOND = b"step,time,x,y\n0,0,8,2\n100,0.1,4,0\n"


class OrbitCardTests(DesktopFixture):
    def pick(self, path):
        view = self.ui.analysis
        self.click(view.choose_button)
        chooser = view.dialog
        with patch.object(chooser, "get_file", return_value=Gio.File.new_for_path(str(path))):
            chooser.emit("response", Gtk.ResponseType.ACCEPT)
        self.until(lambda: not self.ui.busy)

    def review(self, path):
        self.pick(path)
        self.assert_no_failed_turn()
        return self.ui.analysis.dialog

    def confirm(self, dialog):
        self.assertEqual(dialog.get_widget_for_response(Gtk.ResponseType.ACCEPT).get_label(),
                         "View as normalized orbit")
        dialog.response(Gtk.ResponseType.ACCEPT)
        self.until(lambda: not self.ui.busy)

    def file(self, name, data):
        path = Path(self.profile_home) / name
        path.write_bytes(data)
        return path

    def details(self, card):
        methods, = [child for child in card if isinstance(child, Gtk.Expander)]
        methods.set_expanded(True)
        source, scroller = methods.get_child()
        columns = scroller.get_child()
        self.assertEqual([c.get_title() for c in columns.get_columns()], ["Step", "Time (normalized)", "x", "y"])
        return source.get_text(), [row.point for row in columns.get_model()]

    def test_normal_confirmation_and_atomic_reselection_preserve_temperature_controls(self):
        ui, view = self.ui, self.ui.analysis
        first = self.file("temperature.csv", FIRST)
        review = self.review(first)
        self.assertIsNone(view.orbit_card)
        self.assertIsNone(view.last)
        review.response(Gtk.ResponseType.CANCEL)
        self.assertIsNone(view.orbit_card)
        self.assertFalse(view.grants)
        self.confirm(self.review(first))
        self.assert_no_failed_turn()
        a = view.orbit_card
        self.assertIs(a.get_parent(), ui.log)
        self.assertEqual(a.get_first_child().get_text(), "Normalized trajectory")
        self.assertIn("Selected CSV · origin unverified", [w.get_text() for w in a if isinstance(w, Gtk.Label)])
        source, rows = self.details(a)
        self.assertIn(a.selection_id, source)
        self.assertIn(hashlib.sha256(FIRST).hexdigest(), source)
        self.assertEqual(rows, [(0, 0, 1, 0), (6200, Decimal("6.2"), -2, 7),
                                (6283, Decimal("6.283"), .25, -3)])
        picture = a.picture
        self.assertIsNotNone(picture.get_paintable())
        self.assertIn("normalized y position (up)", picture.get_alternative_text())
        self.assertFalse(view.result_actions.get_visible())
        self.assertTrue(ui.quick_stop.get_sensitive())
        self.assertFalse(view.rows)
        # A normal temperature result still occupies view 1.
        temperature = self.review(self.file("orbit.csv", b"time_s,temperature_c\n0,20\n"))
        temperature.response(Gtk.ResponseType.ACCEPT)
        self.until(lambda: not ui.busy)
        self.assert_no_failed_turn()
        ident = view.last
        second = self.file("second.csv", SECOND)
        review = self.review(second)
        self.assertIs(view.orbit_card, a)
        self.confirm(review)
        self.assert_no_failed_turn()
        b = view.orbit_card
        self.assertIsNone(a.get_parent())
        self.assertNotEqual(a.selection_id, b.selection_id)
        self.assertNotIn(("artifact_read", a.selection_id), view.grants)
        self.assertIn("Replaces the previous trajectory card.", [item.get_text() for item in b if isinstance(item, Gtk.Label)])
        self.assertIsNone(a.sample_view.get_model())
        self.assertIsNone(a.picture.get_paintable())
        self.assertFalse(any(label.get_text() for label in a.selection_labels))
        self.assertEqual(self.details(b)[1], [(0, 0, 8, 2), (100, Decimal(".1"), 4, 0)])
        self.assertEqual((view.target, [row.artifact_id for row in view.rows]), (ident, [ident]))
        self.assertFalse(self.backend.speeches)
        self.assertFalse(ui.session.history)
        self.jan.assert_not_called()

    def test_chart_enlarges_in_place_and_revocation_clears_the_open_detail(self):
        view = self.ui.analysis
        self.confirm(self.review(self.file("trajectory.csv", FIRST)))
        card = view.orbit_card
        zoom, = [child for child in card if isinstance(child, Gtk.ToggleButton)]
        chart, = [child for child in card if isinstance(child, Gtk.ScrolledWindow)]
        regular_height = chart.get_min_content_height()
        texture = card.picture.get_paintable()
        self.assertIn("Samples: 3", card.get_first_child().get_next_sibling().get_text())
        self.click(zoom)
        self.assertTrue(zoom.get_active())
        self.assertEqual(zoom.get_label(), "Reduce chart")
        self.assertGreater(chart.get_min_content_height(), regular_height)
        self.assertIs(card.picture.get_paintable(), texture)
        self.click(zoom)
        self.assertEqual(chart.get_min_content_height(), regular_height)
        self.click(zoom)
        self.details(card)
        with view.lock:
            view.grants.remove(("artifact_read", card.selection_id))
        view.refresh_result_scope()
        self.assertIsNone(card.get_parent())
        self.assertIsNone(card.picture.get_paintable())
        self.assertIsNone(card.sample_view.get_model())
        self.assertFalse(any(label.get_text() for label in card.selection_labels))

    def test_only_the_picker_and_confirmed_input_workers_read_payload_bytes(self):
        threads = []
        main_thread = get_ident()
        read = analysis_ui.read_selected_csv

        def observed_read(*args, **kwargs):
            threads.append(get_ident())
            return read(*args, **kwargs)

        with patch.object(analysis_ui, "read_selected_csv", new=observed_read):
            self.confirm(self.review(self.file("selected.csv", FIRST)))
        self.assert_no_failed_turn()
        self.assertNotIn(main_thread, threads)
        self.assertEqual(len(threads), 2)

    def test_changed_selection_or_bytes_do_not_replace_a_displayed_card(self):
        view = self.ui.analysis
        path = self.file("a.csv", FIRST)
        self.confirm(self.review(path))
        first = view.orbit_card
        review = self.review(path)
        path.rename(path.with_suffix(".old"))
        path.write_bytes(SECOND)
        review.response(Gtk.ResponseType.ACCEPT)
        self.assertEqual(self.ui.status.get_text(), "csv_selection_changed")
        self.assertIs(view.orbit_card, first)
        review = self.review(path)
        with patch.object(analysis_ui, "read_selected_csv", return_value=SelectedCSV(FIRST)):
            self.confirm(review)
        self.assertEqual(self.ui.status.get_text(), "csv_selection_changed")
        self.assertIs(view.orbit_card, first)
        build = orbit_card.orbit_card
        def change_during_build(*args, **kwargs):
            card = build(*args, **kwargs)
            path.write_bytes(FIRST)
            return card
        review = self.review(path)
        with patch.object(orbit_card, "orbit_card", side_effect=change_during_build):
            self.confirm(review)
        self.assertEqual(self.ui.status.get_text(), "csv_selection_changed")
        self.assertIs(view.orbit_card, first)

    def test_expiry_during_build_never_appends_the_card(self):
        ui, view = self.ui, self.ui.analysis
        clock = [time.time()]
        profile = Profile(id="orbit-read", name="Orbit read", filesystem_rules=(
            Rule("filesystem_read", ("csv_analysis",), "allow", "fixture", clock[0] + 60),))
        ui.store.save(profile)
        ui.activate_profile(profile.id)
        build = orbit_card.orbit_card
        refs = []
        def expire(*args, **kwargs):
            card = build(*args, **kwargs)
            refs.append(weakref.ref(card))
            clock[0] += 120
            return card
        with patch.object(profiles.time, "time", side_effect=lambda: clock[0]):
            review = self.review(self.file("a.csv", FIRST))
            with patch.object(orbit_card, "orbit_card", new=expire):
                self.confirm(review)
        self.assertIsNone(view.orbit_card)
        self.assertFalse(view.grants)
        gc.collect()
        self.assertEqual([r() for r in refs], [None])
        self.assertFalse(view.has_results)

    def test_revocation_hard_stop_and_profile_reset_for_orbit_only(self):
        ui, view = self.ui, self.ui.analysis
        path = self.file("a.csv", FIRST)
        for action in ("revoke", "stop", "profile", "end session"):
            with self.subTest(action=action):
                self.confirm(self.review(path))
                self.assert_no_failed_turn()
                ident = view.orbit_card.selection_id
                disposed = weakref.ref(view.orbit_card)
                self.assertTrue(ui.quick_stop.get_sensitive())
                if action == "revoke":
                    with view.lock:
                        view.grants.remove(("artifact_read", ident))
                    self.until(lambda: view.orbit_card is None and ui.result_watch is None)
                elif action == "stop":
                    self.click(ui.quick_stop)
                elif action == "profile":
                    ui.activate_profile(ui.active_profile().id)
                else:
                    ui.interrupt(True)
                self.assertIsNone(view.orbit_card)
                self.assertFalse(view.grants)
                self.assertFalse(view.rows)
                gc.collect()
                self.assertIsNone(disposed())

    def test_removing_previous_card_can_rewrite_the_reviewed_file(self):
        ui, view = self.ui, self.ui.analysis
        self.confirm(self.review(self.file("first.csv", FIRST)))
        previous = view.orbit_card
        second = self.file("second.csv", SECOND)
        rewrites = []

        def rewrite(card, _property):
            if card.get_parent() is None and not rewrites:
                second.write_bytes(SECOND.replace(b"8,2", b"9,3"))
                rewrites.append(True)

        previous.connect("notify::parent", rewrite)
        self.confirm(self.review(second))
        self.assertEqual(rewrites, [True])
        self.assertEqual(ui.status.get_text(), "csv_selection_changed")
        self.assertIs(view.orbit_card, previous)
        self.assertIs(previous.get_parent(), ui.log)
        self.assertEqual([w for w in ui.log if hasattr(w, "selection_id")], [previous])
        self.assertEqual(view.grants, {("artifact_read", previous.selection_id)})
        self.assertIsNone(view._orbit_candidate)
        self.assertIn(hashlib.sha256(FIRST).hexdigest(), self.details(previous)[0])

    def test_parenting_candidate_can_interrupt_before_commit(self):
        ui, view = self.ui, self.ui.analysis
        self.confirm(self.review(self.file("first.csv", FIRST)))
        previous = view.orbit_card
        observations = []
        build = orbit_card.orbit_card

        def interrupt(card, _property):
            if card.get_parent() is ui.log:
                ui.interrupt(False)
                observations.append((card.get_parent(), card.picture.get_paintable(),
                                     card.sample_view.get_model(), view._orbit_candidate))

        def connect(*args, **kwargs):
            card = build(*args, **kwargs)
            card.connect("notify::parent", interrupt)
            return card

        with patch.object(orbit_card, "orbit_card", new=connect):
            self.confirm(self.review(self.file("second.csv", SECOND)))
        self.assertEqual(observations, [(None, None, None, None)])
        self.assertEqual(ui.status.get_text(), "Stopped")
        self.assertIs(view.orbit_card, previous)
        self.assertIs(previous.get_parent(), ui.log)
        self.assertEqual(view.grants, {("artifact_read", previous.selection_id)})

    def assert_private_failure(self, expected):
        problem = self.ui.session.active.exception()
        self.assertIsInstance(problem, Hold)
        self.assertEqual(problem.args, (expected,))
        self.assertIsNone(problem.__context__)
        self.assertIsNone(problem.__cause__)
        tb = problem.__traceback__
        while tb.tb_next:
            tb = tb.tb_next
        self.assertIs(tb.tb_frame.f_code, analysis_ui._private_csv_turn.__code__)
        self.assertEqual(set(tb.tb_frame.f_locals), {"epoch", "fallback", "reason"})

    def test_private_preview_and_construction_errors_end_at_bounded_reasons(self):
        profile = Profile(id="accepted-orbit", name="Accepted orbit", filesystem_rules=(
            Rule("filesystem_read", ("csv_analysis",), "allow", "fixture", time.time() + 120),))
        self.ui.store.save(profile)
        self.ui.activate_profile(profile.id)
        self.pick(self.file("bad.csv", b'"private first header,secret\nprivate row\n'))
        self.assert_private_failure("csv_malformed")
        self.assertIsNone(self.ui.analysis.dialog)
        refs = []

        def fail(tr, name, ident, digest, samples, texture, *, replacing):
            refs.append(weakref.ref(texture))
            raise RuntimeError(f"private GTK failure: {name} {samples}")

        with patch.object(orbit_card, "orbit_card", new=fail):
            self.confirm(self.review(self.file("private.csv", FIRST)))
        self.assert_private_failure("chart_render_failed")
        gc.collect()
        self.assertEqual([r() for r in refs], [None])
        self.assertFalse(self.ui.analysis.grants)

    def test_dispose_detaches_model_texture_and_only_the_cards_focus(self):
        ui, view = self.ui, self.ui.analysis
        path = self.file("focus.csv", FIRST)
        for action in ("hard stop", "revoke with focus inside", "revoke with focus outside"):
            with self.subTest(action=action):
                self.confirm(self.review(path))
                card = view.orbit_card
                inside = action != "revoke with focus outside"
                widget = card.get_first_child() if inside else ui.entry
                self.assertTrue(widget.grab_focus())
                focus = ui.win.get_focus()
                self.assertEqual(focus is card or focus.is_ancestor(card), inside)
                if action == "hard stop":
                    ui.hard_stop()
                else:
                    with view.lock:
                        view.grants.remove(("artifact_read", card.selection_id))
                    view.refresh_result_scope()
                self.assertIsNone(card.get_parent())
                self.assertIsNone(card.picture.get_paintable())
                self.assertIsNone(card.sample_view.get_model())
                current = ui.win.get_focus()
                if inside:
                    self.assertTrue(current is None or (current is not card and not current.is_ancestor(card)))
                else:
                    self.assertIs(current, focus)

    def test_source_names_and_exact_measurements_in_the_methods_table(self):
        data = b"step,time,x,y\n0,0,9007199254740993,1e-400\n1,1,9007199254740992,0"
        captions = []
        for basename in ("x\t.csv", "x�.csv", "x\\t.csv"):
            path = self.file(basename, data)
            review = self.review(path)
            escaped = json.dumps(basename, ensure_ascii=True)
            self.assertIn(escaped, [w.get_text() for w in review.get_content_area() if isinstance(w, Gtk.Label)])
            self.confirm(review)
            card = self.ui.analysis.orbit_card
            caption = card.get_first_child().get_next_sibling().get_text()
            self.assertIn(escaped, caption)
            self.assertNotIn(str(path.parent), caption)
            captions.append(caption)
        self.assertEqual(len(set(captions)), 3)
        self.details(card)

        def cell_text(widget):
            if isinstance(widget, Gtk.Label):
                yield widget.get_text()
            for child in widget:
                yield from cell_text(child)

        expected = {"9007199254740993", "9007199254740992", "1E-400", "0"}
        self.until(lambda: expected.issubset(cell_text(card.sample_view)))
