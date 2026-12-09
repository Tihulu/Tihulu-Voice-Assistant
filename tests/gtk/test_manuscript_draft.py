# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Manuscript draft button: CI-measured GTK increment for the assembled draft.

The assembled draft's core is measured in the root suite (paper_draft); this
test measures the page wiring — the button's sensitivity, the read-only
proposals panel and the manifest note — and runs where GTK 4 exists.
"""
import importlib.util
import unittest

from tihulu_jarvis.manuscript_preview import SourcePreview
from tihulu_jarvis.paper_draft import DraftItem
from tihulu_jarvis.voice.m1 import Hold

if importlib.util.find_spec("gi") is None:
    raise unittest.SkipTest("PyGObject is unavailable")

try:
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk
except (ImportError, ValueError):
    raise unittest.SkipTest("GTK 4 is unavailable")


def _tr(english, turkish, german):
    return english


def _item(kind="orbit-methods", title="Run one", after="a" * 64,
          body=b"\\paragraph{Orbit simulation} test body"):
    return DraftItem(kind=kind, title=title,
                     preview=SourcePreview(revision=1, offset=0, base_sha256="0" * 64,
                                          after_sha256=after, replacement_bytes=body,
                                          diff="+ body"))


class ManuscriptDraftButtonTests(unittest.TestCase):
    def page(self):
        from tihulu_jarvis.manuscript_ui import ManuscriptPage
        return ManuscriptPage(_tr)

    def test_the_button_stays_insensitive_until_work_is_offered(self):
        page = self.page()
        self.assertFalse(page.draft_button.get_sensitive())
        page.set_draft_collector(lambda: [_item()])
        self.assertTrue(page.draft_button.get_sensitive())

    def test_collecting_shows_the_manifest_and_the_read_only_proposal(self):
        page = self.page()
        page.set_draft_collector(lambda: [_item(), _item("temperature-table",
                                                         "Series two", "b" * 64)])
        page.draft_button.emit("clicked")
        note = page.note.get_text()
        self.assertIn("Draft assembled: 2 sections", note)
        self.assertIn("orbit-methods · Run one", note)
        self.assertIn("temperature-table · Series two", note)
        buffer = page.diff.get_buffer()
        text = buffer.get_slice(*buffer.get_bounds(), True)
        self.assertIn("% TIHULU Jarvis assembled draft", text)
        self.assertIn("\\paragraph{Orbit simulation} test body", text)
        # The manuscript source itself is never written by assembly.
        source = page.source.get_buffer()
        self.assertEqual(source.get_slice(*source.get_bounds(), True), "")
        self.assertTrue(page.draft_button.get_sensitive())

    def test_a_refusal_names_its_reason_and_restores_the_button(self):
        page = self.page()
        page.set_draft_collector(lambda: [_item(), _item("fits-statistics", "Dup", "a" * 64)])
        page.draft_button.emit("clicked")
        self.assertIn("Draft unavailable", page.note.get_text())
        self.assertTrue(page.draft_button.get_sensitive())

    def test_an_empty_collector_set_is_refused(self):
        page = self.page()
        page.set_draft_collector(lambda: [])
        page.draft_button.emit("clicked")
        self.assertIn("Draft unavailable", page.note.get_text())