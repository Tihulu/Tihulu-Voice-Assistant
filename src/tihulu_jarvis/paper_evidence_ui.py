# SPDX-License-Identifier: AGPL-3.0-only
"""Read-only native review of a selected measurement series and chart."""
from gi.repository import Gtk, Pango

from .temperature_table import sample_table


def evidence_dialog(parent, tr, evidence, selected_number, original_number, texture, *, parent_number):
    title = tr("Review result for paper", "Makale için sonucu incele",
               "Ergebnis für das Manuskript prüfen")
    dialog = Gtk.Dialog(title=title, transient_for=parent, modal=True)
    dialog.add_button(tr("Close", "Kapat", "Schließen"), Gtk.ResponseType.CLOSE)
    dialog.add_button(tr("Open in Paper Studio", "Makale Stüdyosu’nda aç",
                         "Im Manuskriptstudio öffnen"), Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.CLOSE)
    dialog.set_default_size(540, 540)
    scroll = Gtk.ScrolledWindow(vexpand=True)
    dialog.get_content_area().append(scroll)
    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                      margin_start=12, margin_end=12, margin_top=12, margin_bottom=12)
    scroll.set_child(content)
    selected, original = evidence.selected, evidence.original
    heading = tr("Chart view %d · measurements from view %d",
                 "Grafik görünümü %d · ölçümlerin kaynağı: görünüm %d",
                 "Diagrammansicht %d · Messwerte aus Ansicht %d") % (selected_number, original_number)
    content.append(Gtk.Label(label=heading, xalign=0, wrap=True))
    if parent_number is not None:
        parent_info = tr("Recolored from view %d.", "%d. görünümden yeniden renklendirildi.",
                         "Aus Ansicht %d umgefärbt.") % parent_number
        content.append(Gtk.Label(label=parent_info, xalign=0, wrap=True))
    content.append(Gtk.Label(label=selected.summary, xalign=0, wrap=True, selectable=True))
    picture = Gtk.Picture.new_for_paintable(texture)
    picture.set_size_request(-1, 150)
    picture.set_alternative_text(tr("Selected temperature chart", "Seçilen sıcaklık grafiği",
                                    "Ausgewähltes Temperaturdiagramm"))
    content.append(picture)
    content.append(sample_table(selected.series.points, heading, (
        tr("Time (s)", "Zaman (s)", "Zeit (s)"),
        tr("Temperature (°C)", "Sıcaklık (°C)", "Temperatur (°C)"))))
    details = Gtk.Expander(label=tr("Source and result details", "Kaynak ve sonuç ayrıntıları",
                                    "Angaben zu Quelle und Ergebnis"))
    records = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    for name, value in (
        (tr("Original analysis run", "İlk analiz çalıştırması", "Ursprünglicher Analyselauf"), original.task_id),
        (tr("Original result ID", "İlk sonuç kimliği", "Ursprüngliche Ergebnis-ID"), original.id),
        (tr("Selected view run", "Seçilen görünümün çalıştırması", "Lauf der gewählten Ansicht"), selected.task_id),
        (tr("Selected view ID", "Seçilen görünümün kimliği", "ID der gewählten Ansicht"), selected.id),
        (tr("Source CSV · SHA-256", "Kaynak CSV · SHA-256", "Quell-CSV · SHA-256"), original.series.input_sha256),
        (tr("Exportable data CSV · SHA-256", "Dışa aktarılabilir veri CSV’si · SHA-256",
            "Exportierbare CSV-Daten · SHA-256"), evidence.data_sha256),
        (tr("Selected chart SVG · SHA-256", "Seçilen grafik SVG’si · SHA-256",
            "SVG der gewählten Ansicht · SHA-256"), selected.svg_sha256),
    ):
        records.append(Gtk.Label(label=f"{name}: {value}", xalign=0, selectable=True,
                                 wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR))
    details.set_child(records)
    content.append(details)
    content.append(Gtk.Label(label=tr(
        "Review only. Opening Paper Studio leaves your manuscript unchanged.",
        "Yalnızca inceleme. Makale Stüdyosu’nu açmak metninizi değiştirmez.",
        "Nur zur Prüfung. Beim Öffnen des Manuskriptstudios bleibt Ihr Text unverändert."),
        xalign=0, wrap=True))
    return dialog
