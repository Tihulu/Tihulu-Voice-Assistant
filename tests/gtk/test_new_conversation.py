# SPDX-License-Identifier: AGPL-3.0-only
from test_desktop import DesktopFixture, Gtk


class NewConversation(DesktopFixture):
    def test_cancel_keeps_draft_and_selected_page_returns_to_chat(self):
        ui = self.ui
        ui.entry.set_text("draft")
        ui.stack.set_visible_child_name("settings")
        dialog = ui.new_conversation()
        self.assertEqual(ui.stack.get_visible_child_name(), "conversation")
        dialog.response(Gtk.ResponseType.CANCEL)
        self.assertEqual(ui.entry.get_text(), "draft")

    def test_confirm_clears_draft_result_and_old_search(self):
        ui = self.ui
        ui.entry.set_text("unfinished")
        ui.bubble("You", "earlier")
        ui.search_entry.set_text("earlier")
        ui.new_conversation().response(Gtk.ResponseType.ACCEPT)
        self.assertIsNone(ui.log.get_first_child())
        self.assertEqual(ui.entry.get_text(), "")
        self.assertEqual(ui.search_entry.get_text(), "")
        self.assertIsNone(ui.new_conversation())
