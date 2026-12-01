# SPDX-License-Identifier: AGPL-3.0-only
"""Read-only, session-local GTK presentation of one selected trajectory."""
from gi.repository import Gtk, Pango

from .temperature_table import sample_table


def orbit_card(tr, name, selection_id, digest, samples, texture, *, replacing):
    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    card.add_css_class("message")
    card.selection_id = selection_id

    def label(text):
        card.append(Gtk.Label(label=text, xalign=0, wrap=True, selectable=True,
                              wrap_mode=Pango.WrapMode.WORD_CHAR))

    label(tr("Selected CSV · origin unverified", "Seçilen CSV · kaynak doğrulanmadı",
             "Gewählte CSV · Herkunft nicht verifiziert"))
    label(tr("Normalized trajectory: %s", "Normalize yörünge: %s",
             "Normierte Bahn: %s") % name)
    if replacing:
        label(tr("Replaces the previous trajectory card.", "Önceki yörünge kartının yerini alır.",
                 "Ersetzt die vorherige Bahnkarte."))
    axes = tr("Normalized x position (right) · normalized y position (up) · equal scale",
              "Normalize x konumu (sağa) · normalize y konumu (yukarı) · eşit ölçek",
              "Normierte x-Position (rechts) · normierte y-Position (oben) · gleicher Maßstab")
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
    details.append(Gtk.Label(label=source, xalign=0, selectable=True, wrap=True,
                             wrap_mode=Pango.WrapMode.WORD_CHAR))
    details.append(sample_table(samples, methods.get_label(), (
        tr("Step", "Adım", "Schritt"), tr("Time (normalized)", "Zaman (normalize)", "Zeit (normiert)"),
        "x", "y")))
    methods.set_child(details)
    card.append(methods)
    return card
