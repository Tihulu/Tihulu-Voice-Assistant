# SPDX-License-Identifier: AGPL-3.0-only
"""Read-only, session-local GTK presentation of one selected trajectory."""
from contextlib import contextmanager

from gi.repository import Gtk, Pango

from .temperature_table import sample_table


def orbit_card(tr, name, selection_id, digest, samples, texture, *, replacing):
    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    card.add_css_class("message")
    card.selection_id = selection_id
    card.orbit_transition = False

    def label(text):
        item = Gtk.Label(label=text, xalign=0, wrap=True, selectable=True,
                         wrap_mode=Pango.WrapMode.WORD_CHAR)
        card.append(item)
        return item

    label(tr("Selected CSV · origin unverified", "Seçilen CSV · kaynak doğrulanmadı",
             "Gewählte CSV · Herkunft nicht verifiziert"))
    caption = label(tr("Normalized trajectory: %s", "Normalize yörünge: %s",
                       "Normierte Bahn: %s") % name)
    if replacing:
        label(tr("Replaces the previous trajectory card.", "Önceki yörünge kartının yerini alır.",
                 "Ersetzt die vorherige Bahnkarte."))
    axes = tr("Normalized x position (right) · normalized y position (up) · equal scale. Arrows show directions only; no zero is marked.",
              "Normalize x konumu (sağa) · normalize y konumu (yukarı) · eşit ölçek. Oklar yalnızca yönü gösterir; sıfır işaretli değildir.",
              "Normierte x-Position (rechts) · normierte y-Position (oben) · gleicher Maßstab. Pfeile zeigen nur Richtungen; kein Nullpunkt ist markiert.")
    picture = Gtk.Picture.new_for_paintable(texture)
    picture.set_content_fit(Gtk.ContentFit.CONTAIN)
    picture.set_size_request(-1, 180)
    picture.set_alternative_text(axes)
    card.append(picture)
    label(axes)
    label(tr("Lines connect consecutive supplied samples.", "Çizgiler verilen ardışık örnekleri birleştirir.",
             "Linien verbinden aufeinanderfolgende gelieferte Punkte."))
    methods = Gtk.Expander(label=tr("Methods and samples", "Yöntem ve örnekler", "Methoden und Stichproben"))
    details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    source = tr("Selection ID: %s\nSource CSV · SHA-256: %s", "Seçim kimliği: %s\nKaynak CSV · SHA-256: %s",
                "Auswahl-ID: %s\nQuell-CSV · SHA-256: %s") % (selection_id, digest)
    source_label = Gtk.Label(label=source, xalign=0, selectable=True, wrap=True,
                             wrap_mode=Pango.WrapMode.WORD_CHAR)
    details.append(source_label)
    card.selection_labels = (caption, source_label)
    table = sample_table(samples, methods.get_label(), (
        tr("Step", "Adım", "Schritt"), tr("Time (normalized)", "Zaman (normalize)", "Zeit (normiert)"),
        "x", "y"))
    details.append(table)
    card.sample_view = table.get_child()
    card.picture = picture
    methods.set_child(details)
    card.append(methods)
    return card


def release_focus(window, card):
    focus = window.get_focus()
    if focus is card or (focus is not None and focus.is_ancestor(card)):
        window.set_focus(None)


@contextmanager
def changing_card(card):
    # GtkBox can notify about a parent while still updating the child list.
    # Deliver property notifications after that native operation returns.
    # Other synchronous signals (e.g. map) may invalidate the projection
    # immediately, but the outer owner must finish the structural change.
    with card.freeze_notify():
        card.orbit_transition = True
        try:
            yield
        finally:
            card.orbit_transition = False


def discard_card(window, log, card):
    """Disconnect this projection, including the window's focused descendant."""
    release_focus(window, card)
    if card.sample_view.get_model() is not None:
        card.sample_view.set_model(None)
    if card.picture.get_paintable() is not None:
        card.picture.set_paintable(None)
    for label in card.selection_labels:
        if label.get_text():
            label.set_text("")
    if not card.orbit_transition and card.get_parent() is log:
        with changing_card(card):
            log.remove(card)
    release_focus(window, card)
