# SPDX-License-Identifier: AGPL-3.0-only
"""From completed work to a draft item: the bridge the collect button needs.

The draft button asks the app which completed work a draft may collect. This
module is the answer for the two measured producers: a temperature
measurement's reviewed evidence and a saved orbit record. It builds the
producer's own preview and wraps it as one draft item with its kind and a
stable title. A foreign object is refused by name; nothing else is guessed.
The FITS-statistics item needs its own verified artifact chain and is not
offered here yet — recorded, not faked.
"""
from .analysis_controller import FitsArtifact, PaperEvidence
from .orbit_record import SavedOrbit
from .paper_draft import DraftItem
from .voice.m1 import Hold


def from_temperature(evidence, source, offset, revision):
    """One draft item from a temperature measurement's reviewed evidence."""
    from .manuscript_preview import make_table_preview

    if not isinstance(evidence, PaperEvidence):
        raise Hold("draft_item_evidence_required")
    preview = make_table_preview(evidence, source, offset, revision)
    return DraftItem(kind="temperature-table",
                     title="Temperature series %s" % evidence.selected.id[:8],
                     preview=preview)


def from_orbit(record, source, offset, revision):
    """One draft item from a saved, verified orbit record."""
    from .manuscript_preview import make_orbit_methods_preview

    if not isinstance(record, SavedOrbit):
        raise Hold("draft_item_record_required")
    preview = make_orbit_methods_preview(record, source, offset, revision)
    return DraftItem(kind="orbit-methods",
                     title="Orbit simulation %s" % record.artifact_id[:8],
                     preview=preview)


def from_fits(artifact, source, offset, revision):
    """One draft item from an approved FITS measurement's immutable receipt."""
    from .manuscript_preview import make_fits_preview

    if not isinstance(artifact, FitsArtifact):
        raise Hold("draft_item_fits_artifact_required")
    preview = make_fits_preview(artifact, source, offset, revision)
    return DraftItem(kind="fits-statistics",
                     title="FITS pixel statistics %s" % artifact.id[:8],
                     preview=preview)