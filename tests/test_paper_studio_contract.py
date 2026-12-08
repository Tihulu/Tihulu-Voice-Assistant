# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Paper Studio closed-scenario contract: preview confers no write authority.

These tests read the manuscript modules as text fixtures, so they run without
the GTK 4 runtime the editor adapter needs. They assert the boundary the
writer-side attachment feature must respect: today the manuscript surface is a
read-only, session-local preview, and the attachment layer is not wired yet.
"""
import dataclasses
import unittest
from pathlib import Path

from tihulu_jarvis import manuscript_preview

ROOT = Path(__file__).resolve().parents[1]
PREVIEW = ROOT / "src/tihulu_jarvis/manuscript_preview.py"
EDITOR = ROOT / "src/tihulu_jarvis/manuscript_ui.py"

WRITE_OR_AUTHORITY_NAMES = {
    "apply", "save", "write", "commit", "grant", "mount", "attach",
    "writer_attachment", "writable_draft", "publish",
}
FILE_OR_NETWORK_MARKERS = (
    "open(", "write_text", "Gtk.FileDialog", "urllib", "requests",
    "subprocess", "socket", "os.replace", "shutil.move",
)
WRITER_MARKERS = (
    "writer_attachment", "grant_writer", "writable_draft",
    "attachment_id", "writer_receipt",
)


class ClosedScenarioTests(unittest.TestCase):
    def test_preview_public_surface_has_no_write_authority(self):
        public = {name for name in dir(manuscript_preview) if not name.startswith("_")}
        offered = {name.lower() for name in public}
        leaked = offered & WRITE_OR_AUTHORITY_NAMES
        self.assertEqual(leaked, set(),
                         "the preview surface must not offer write authority: %s" % sorted(leaked))

    def test_proposals_are_frozen_and_confer_no_authority(self):
        preview = dataclasses.fields(manuscript_preview.SourcePreview)
        self.assertTrue(preview)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            manuscript_preview.SourcePreview(revision=1, offset=0, base_sha256="", after_sha256="",
                                             replacement_bytes=b"", diff="").revision = 2

    def test_manuscript_modules_have_no_file_or_network_path(self):
        for module in (PREVIEW, EDITOR):
            text = module.read_text(encoding="utf-8")
            for marker in FILE_OR_NETWORK_MARKERS:
                self.assertNotIn(marker, text,
                                 "%s must not reach %s" % (module.name, marker))

    def test_writer_attachment_is_not_wired_yet(self):
        for module in (PREVIEW, EDITOR):
            text = module.read_text(encoding="utf-8")
            for marker in WRITER_MARKERS:
                self.assertNotIn(marker, text.lower(),
                                 "%s must not carry %s before the owner opens the layer"
                                 % (module.name, marker))