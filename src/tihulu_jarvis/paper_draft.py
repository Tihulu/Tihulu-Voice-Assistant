# SPDX-License-Identifier: AGPL-3.0-only
"""Collect the owner's completed work into one manuscript draft.

Assembling a draft is an owner action over work this client already produced
and verified: a temperature table, an orbit Methods paragraph, FITS statistics.
Each section is the producer's exact proposed bytes with its own digests, so
the draft can claim nothing the underlying evidence did not already verify.
This module writes no file, offers no writer attachment and touches no model:
it assembles local, reviewed material the owner chose to collect.
"""
import hashlib
import json
from dataclasses import dataclass

from .manuscript_preview import SourcePreview
from .voice.m1 import Hold

MAX_DRAFT_ITEMS = 16
MAX_DRAFT_BYTES = 256 * 1024
# The kinds this draft can assemble, one section each, in the owner's order.
KINDS = ("orbit-methods", "temperature-table", "fits-statistics")
SECTION_TITLES = {
    "orbit-methods": r"\paragraph{Orbit simulation}",
    "temperature-table": r"\paragraph{Temperature series}",
    "fits-statistics": r"\paragraph{FITS pixel statistics}",
}


@dataclass(frozen=True, slots=True, repr=False)
class DraftItem:
    """One collected piece of completed work, already verified by its producer."""
    kind: str
    title: str
    preview: SourcePreview

    def checked(self):
        if not isinstance(self.preview, SourcePreview):
            raise Hold("paper_draft_preview_required")
        if self.kind not in KINDS:
            raise Hold("paper_draft_unknown_kind")
        if not isinstance(self.title, str) or not self.title.strip():
            raise Hold("paper_draft_title_required")
        if not self.preview.replacement_bytes:
            raise Hold("paper_draft_empty_section")


@dataclass(frozen=True, slots=True, repr=False)
class Draft:
    """The assembled sections and their manifest, as bounded local bytes."""
    items: tuple[DraftItem, ...]

    def manifest(self):
        """One plain-data entry per section: kind, title, digests, byte count."""
        return [{
            "kind": item.kind,
            "title": item.title,
            "base_sha256": item.preview.base_sha256,
            "after_sha256": item.preview.after_sha256,
            "bytes": len(item.preview.replacement_bytes),
        } for item in self.items]

    def source(self):
        """The collapsible LaTeX skeleton holding the exact proposed bytes.

        Section boundaries carry each item's digests so the owner can see which
        section a diff belongs to before inserting anything.
        """
        blocks = ["% TIHULU Jarvis assembled draft — local, reviewed material only"]
        for item in self.items:
            blocks.append("%% " + item.kind + " :: " + item.preview.after_sha256)
            blocks.append(item.preview.replacement_bytes.decode("utf-8", "replace"))
        return "\n".join(blocks) + "\n"

    def digest(self):
        body = json.dumps(self.manifest(), sort_keys=True, ensure_ascii=True).encode("utf-8")
        return hashlib.sha256(body).hexdigest()


def assemble(items):
    """Collect verified work into one draft, in the owner's given order.

    Nothing is fetched, generated or inferred here: a foreign item, an
    unverified preview or a duplicate section is refused rather than filled
    in, and the assembly stays bounded.
    """
    if not isinstance(items, (list, tuple)):
        raise Hold("paper_draft_items_required")
    if not items:
        raise Hold("paper_draft_empty")
    if len(items) > MAX_DRAFT_ITEMS:
        raise Hold("paper_draft_too_many_items")
    collected = []
    seen = set()
    total = 0
    for item in items:
        if not isinstance(item, DraftItem):
            raise Hold("paper_draft_item_required")
        item.checked()
        identity = (item.kind, item.preview.after_sha256)
        if identity in seen:
            raise Hold("paper_draft_duplicate_section")
        seen.add(identity)
        total += len(item.preview.replacement_bytes)
        if total > MAX_DRAFT_BYTES:
            raise Hold("paper_draft_too_large")
        collected.append(item)
    return Draft(tuple(collected))