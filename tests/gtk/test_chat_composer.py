# SPDX-License-Identifier: AGPL-3.0-only
"""The same composer offers reviewed local files before any model is configured."""
from test_desktop import DesktopFixture, Gtk
from tihulu_jarvis.profiles import Profile, Rule


class ChatComposerTests(DesktopFixture):
    fresh_settings = True

    def test_primary_csv_action_works_without_a_model_or_expanding_tools(self):
        ui = self.ui
        self.assertFalse(ui.tool_panel.get_expanded())
        self.until(ui.analysis.choose_button.get_mapped)
        self.assertTrue(ui.analysis.choose_button.get_sensitive())
        self.assertFalse(ui.attach.get_mapped())
        self.assertFalse(ui.turn_controls.get_visible())
        ui.entry.set_text("Unsent draft")
        self.click(ui.analysis.choose_button)
        chooser = ui.analysis.dialog
        self.assertIsInstance(chooser, Gtk.FileChooserNative)
        chooser.emit("response", Gtk.ResponseType.CANCEL)
        self.assertIsNone(ui.analysis.dialog)
        self.assertEqual(ui.entry.get_text(), "Unsent draft")
        self.jan.assert_not_called()

    def test_turkish_plot_request_opens_only_the_review_picker_without_a_model(self):
        ui = self.ui
        ui.entry.set_text("Bu CSV’yi çiz")
        self.click(ui.send)
        self.until(lambda: ui.analysis.dialog is not None and not ui.busy)
        self.assertIsInstance(ui.analysis.dialog, Gtk.FileChooserNative)
        self.assertFalse(ui.analysis.has_results)
        ui.analysis.dialog.emit("response", Gtk.ResponseType.CANCEL)
        self.assertFalse(ui.analysis.has_results)
        self.jan.assert_not_called()

    def test_offline_file_shortcut_rechecks_profile_authority_before_showing_picker(self):
        ui = self.ui
        profile = Profile(id="composer-no-csv", name="Read denied",
                          filesystem_rules=(Rule("filesystem_read", (), "deny"),))
        ui.store.save(profile)
        ui.activate_profile(profile.id)
        ui.run_attach()
        self.assertIsNone(ui.analysis.dialog)
        self.assertIsNone(ui.owned_picker)
        self.assertEqual(ui.status.get_text(), "analysis_not_authorized")
        self.jan.assert_not_called()

    def test_conversation_options_expose_mute_and_end_from_the_keyboard(self):
        ui = self.ui
        ui.chat_options.grab_focus()
        ui.chat_options.popup()
        self.until(ui.end.get_mapped)
        self.assertTrue(ui.mute.get_mapped())
        self.assertTrue(ui.quick_stop.get_visible())
        ui.chat_options.popdown()
        self.until(lambda: not ui.end.get_mapped())
