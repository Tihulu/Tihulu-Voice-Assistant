# SPDX-License-Identifier: AGPL-3.0-only
"""Capture actual GTK windows on a private Xvfb display with a synthetic CSV."""
import csv
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch


def capture(directory):
    from test_desktop import DesktopFixture, Gio, GLib, Gtk
    import gi
    gi.require_version("GdkX11", "4.0")
    from gi.repository import GdkX11

    class WorkspacePreview(DesktopFixture):
        fresh_settings = True

        def screenshot(self, name):
            window = self.ui.win
            frames = []
            def painted(_widget, _clock):
                frames.append(True)
                return len(frames) < 3
            window.add_tick_callback(painted)
            self.until(lambda: len(frames) >= 3)
            # Finish compositing the last frame before reading actual X11 pixels.
            self.until(lambda: window.get_mapped() and window.get_width() > 0)
            GLib.MainContext.default().iteration(False)
            xid = GdkX11.X11Surface.get_xid(window.get_surface())
            subprocess.run(["import", "-silent", "-window", str(xid),
                            str(directory / name)], check=True, timeout=15)

        def runTest(self):
            ui = self.ui
            ui.win.set_default_size(1100, 800)
            self.until(lambda: ui.win.get_width() >= 1100)
            button = ui.analysis.choose_button
            self.assertTrue(button.get_mapped() and button.get_sensitive())
            self.screenshot("01-conversation.png")

            source = Path(self.profile_home) / "synthetic-trajectory.csv"
            with source.open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(("step", "time", "x", "y"))
                for i in range(64):
                    t = 2 * math.pi * i / 63
                    writer.writerow((i, f"{t:.8f}", f"{math.cos(t):.8f}", f"{0.65 * math.sin(t):.8f}"))
            self.click(button)
            chooser = ui.analysis.dialog
            self.assertIsInstance(chooser, Gtk.FileChooserNative)
            # Supply only the chooser's selected path. Review, authorization,
            # read, parsing, rendering and publication use production callbacks.
            with patch.object(chooser, "get_file", return_value=Gio.File.new_for_path(str(source))):
                chooser.emit("response", Gtk.ResponseType.ACCEPT)
            self.until(lambda: not ui.busy and ui.analysis.dialog is not None)
            dialog = ui.analysis.dialog
            self.assertEqual(dialog.get_widget_for_response(Gtk.ResponseType.ACCEPT).get_label(),
                             "View as normalized orbit")
            dialog.response(Gtk.ResponseType.ACCEPT)
            self.until(lambda: not ui.busy and ui.analysis.orbit_card is not None)
            self.assert_no_failed_turn()
            card = ui.analysis.orbit_card
            self.assertEqual(card.sample_view.get_model().get_n_items(), 64)
            self.assertIs(card.get_parent(), ui.log)
            self.jan.assert_not_called()
            self.screenshot("02-trajectory.png")

    import unittest
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(WorkspacePreview))
    return result.wasSuccessful()


if __name__ == "__main__":
    output = Path(sys.argv[1]).resolve()
    output.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests" / "gtk"))
    with tempfile.TemporaryDirectory() as profile:
        for key in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
            os.environ[key] = str(Path(profile) / key.lower())
        os.environ["HOME"] = profile
        raise SystemExit(0 if capture(output) else 1)
