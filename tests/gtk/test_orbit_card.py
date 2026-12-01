# SPDX-License-Identifier: AGPL-3.0-only
"""Use the production picker and GTK event loop; no solver or external data."""
import gc
import hashlib
import time
import weakref
from pathlib import Path
from unittest.mock import patch

from test_desktop import DesktopFixture, Gio, Gtk
from tihulu_jarvis import analysis_ui, orbit_card, profiles
from tihulu_jarvis.profiles import Profile, Rule
from tihulu_jarvis.selected_csv import SelectedCSV


FIRST = b"step,time,x,y\n0,0,1,0\n6200,6.2,-2,7\n6283,6.283,0.25,-3\n"
SECOND = b"step,time,x,y\n0,0,8,2\n100,0.1,4,0\n"


class OrbitCardTests(DesktopFixture):
    def review(self, path):
        view = self.ui.analysis
        self.click(view.choose_button)
        chooser = view.dialog
        with patch.object(chooser, "get_file", return_value=Gio.File.new_for_path(str(path))):
            chooser.emit("response", Gtk.ResponseType.ACCEPT)
        self.until(lambda: not self.ui.busy)
        self.assert_no_failed_turn()
        return view.dialog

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
        self.assertEqual(a.get_first_child().get_text(), "Selected CSV · origin unverified")
        source, rows = self.details(a)
        self.assertIn(a.selection_id, source)
        self.assertIn(hashlib.sha256(FIRST).hexdigest(), source)
        self.assertEqual(rows, [(0, 0, 1, 0), (6200, 6.2, -2, 7), (6283, 6.283, .25, -3)])
        picture, = [child for child in a if isinstance(child, Gtk.Picture)]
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
        self.assertEqual(self.details(a)[1], rows)
        self.assertEqual(self.details(b)[1], [(0, 0, 8, 2), (100, .1, 4, 0)])
        self.assertEqual((view.target, [row.artifact_id for row in view.rows]), (ident, [ident]))
        self.assertFalse(self.backend.speeches)
        self.assertFalse(ui.session.history)
        self.jan.assert_not_called()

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
