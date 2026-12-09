# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Manuscript draft assembly: completed owner work, collected with provenance."""
import json
import unittest
from dataclasses import replace

from tihulu_jarvis.manuscript_preview import SourcePreview
from tihulu_jarvis.paper_draft import (
    KINDS, MAX_DRAFT_ITEMS, DraftItem, assemble,
)
from tihulu_jarvis.voice.m1 import Hold


def preview(after="a" * 64, body=b"\\paragraph{Orbit simulation} test body"):
    return SourcePreview(revision=1, offset=0, base_sha256="0" * 64,
                         after_sha256=after, replacement_bytes=body, diff="+ body")


def item(kind="orbit-methods", title="Run one", after="a" * 64, body=b"\\paragraph{x}"):
    return DraftItem(kind=kind, title=title, preview=preview(after, body))


class AssembleTests(unittest.TestCase):
    def test_completed_work_collects_in_the_given_order(self):
        first = item("orbit-methods", "Run one", "a" * 64)
        second = item("temperature-table", "Series two", "b" * 64)
        draft = assemble([first, second])
        self.assertEqual([entry["title"] for entry in draft.manifest()],
                         ["Run one", "Series two"])

    def test_every_kind_is_accepted(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                draft = assemble([item(kind, "Titled", "c" * 64)])
                self.assertEqual(draft.manifest()[0]["kind"], kind)

    def test_a_duplicate_section_is_refused(self):
        with self.assertRaisesRegex(Hold, "paper_draft_duplicate_section"):
            assemble([item("orbit-methods", "Run one", "a" * 64),
                      item("orbit-methods", "Run one again", "a" * 64)])

    def test_foreign_items_are_refused(self):
        for foreign in ("section", 42, None, {"kind": "orbit-methods"},
                        SourcePreview(1, 0, "", "", b"", "")):
            with self.subTest(foreign=type(foreign).__name__):
                with self.assertRaisesRegex(Hold, "paper_draft_item_required"):
                    assemble([foreign])

    def test_an_empty_or_oversized_assembly_is_refused(self):
        with self.assertRaisesRegex(Hold, "paper_draft_items_required"):
            assemble("one item")
        with self.assertRaisesRegex(Hold, "paper_draft_empty"):
            assemble([])
        with self.assertRaisesRegex(Hold, "paper_draft_too_many_items"):
            assemble([item("orbit-methods", "T%d" % n, "%064d" % n)
                      for n in range(MAX_DRAFT_ITEMS + 1)])

    def test_an_unverified_or_mislabelled_section_is_refused(self):
        bad = [
            item("orbit-methods", "Run one", "a" * 64),  # control
        ]
        with self.assertRaisesRegex(Hold, "paper_draft_unknown_kind"):
            assemble([replace(bad[0], kind="model-written")])
        with self.assertRaisesRegex(Hold, "paper_draft_title_required"):
            assemble([replace(bad[0], title="  ")])
        with self.assertRaisesRegex(Hold, "paper_draft_empty_section"):
            assemble([item("orbit-methods", "Run one", "a" * 64, b"")])
        with self.assertRaisesRegex(Hold, "paper_draft_preview_required"):
            assemble([replace(bad[0], preview="not a preview")])


class DraftDataTests(unittest.TestCase):
    def draft(self):
        return assemble([item("orbit-methods", "Run one", "a" * 64,
                              b"\\paragraph{Orbit simulation} test body"),
                         item("temperature-table", "Series two", "b" * 64)])

    def test_the_manifest_keeps_each_section_provenance(self):
        entries = self.draft().manifest()
        self.assertEqual([e["kind"] for e in entries],
                         ["orbit-methods", "temperature-table"])
        for entry in entries:
            self.assertEqual(len(entry["base_sha256"]), 64)
            self.assertEqual(len(entry["after_sha256"]), 64)
            self.assertGreater(entry["bytes"], 0)

    def test_the_source_carries_the_exact_bytes_and_boundary_digests(self):
        text = self.draft().source()
        self.assertIn("% TIHULU Jarvis assembled draft", text)
        self.assertIn("%% orbit-methods :: " + "a" * 64, text)
        self.assertIn("\\paragraph{Orbit simulation} test body", text)
        self.assertTrue(text.endswith("\n"))

    def test_the_manifest_is_bounded_plain_data(self):
        text = json.dumps(self.draft().manifest(), sort_keys=True)
        self.assertEqual(json.loads(text), self.draft().manifest())

    def test_the_digest_moves_with_the_sections(self):
        draft = self.draft()
        moved = assemble([item("orbit-methods", "Run one", "f" * 64)])
        self.assertEqual(len(draft.digest()), 64)
        self.assertNotEqual(moved.digest(), draft.digest())

    def test_the_module_writes_no_file_and_offers_no_writer_bridge(self):
        from tihulu_jarvis import paper_draft
        public = {name.lower() for name in dir(paper_draft) if not name.startswith("_")}
        for forbidden in ("save", "write", "apply", "grant", "publish", "attach"):
            self.assertNotIn(forbidden, public,
                             "assembly collects; it does not write: %s" % forbidden)