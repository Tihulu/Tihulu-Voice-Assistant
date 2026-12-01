# SPDX-License-Identifier: AGPL-3.0-only
"""Session-only manuscript editor and read-only table proposal for GTK 4."""
from gi.repository import Gtk, Pango

from .voice.m1 import Hold


def _text_panel(box, name, *, editable):
    box.append(Gtk.Label(label=name, xalign=0, wrap=True))
    view = Gtk.TextView(editable=editable, monospace=True, accepts_tab=False,
                        wrap_mode=Gtk.WrapMode.WORD_CHAR)
    view.update_property([Gtk.AccessibleProperty.LABEL], [name])
    # Keep manual undo, but never retain a cleared proposal in an undo stack.
    view.get_buffer().set_enable_undo(editable)
    scroll = Gtk.ScrolledWindow(vexpand=True, hexpand=True, has_frame=True,
                                min_content_height=80)
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_child(view)
    box.append(scroll)
    return view


def _fits_utf8(buffer, limit):
    """Check GTK's byte counts without making a Python copy of a large draft."""
    chars = buffer.get_char_count()
    if chars > limit:
        return False
    if chars <= limit // 4:
        return True
    line = buffer.get_start_iter()
    remaining = limit
    while True:
        remaining -= line.get_bytes_in_line()  # Includes the line terminator.
        if remaining < 0:
            return False
        if not line.forward_line():
            return True


class ManuscriptPage:
    def __init__(self, tr):
        self.tr = tr
        self.revision = 0
        self._selection = None

        self.widget = Gtk.ScrolledWindow(hexpand=True, vexpand=True)
        self.widget.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.widget.set_child(box)
        self.source = _text_panel(box, tr(
            "Manuscript source · unsaved, this session only",
            "Makale kaynağı · kaydedilmez, yalnızca bu oturumda",
            "Manuskriptquelltext · ungespeichert, nur für diese Sitzung"), editable=True)
        action = tr("Preview table at cursor", "Tabloyu imleç konumunda önizle",
                    "Tabellenvorschau an der Cursorposition")
        self.preview_button = Gtk.Button(label=action, halign=Gtk.Align.START)
        self.preview_button.get_child().set_wrap(True)
        self.preview_button.update_property([Gtk.AccessibleProperty.LABEL], [action])
        self.preview_button.connect("clicked", self._preview)
        box.append(self.preview_button)
        self.diff = _text_panel(box, tr(
            "Proposed changes · read only", "Önerilen değişiklikler · salt okunur",
            "Vorgeschlagene Änderungen · schreibgeschützt"), editable=False)
        self.note = Gtk.Label(xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR,
                              accessible_role=Gtk.AccessibleRole.STATUS)
        box.append(self.note)

        self.source.get_buffer().connect("changed", self._source_changed)
        self.clear_evidence()

    def _clear_preview(self, message):
        buffer = self.diff.get_buffer()
        if buffer.get_char_count():
            buffer.set_text("")
        if self.note.get_text() != message:
            self.note.set_text(message)

    def select_evidence(self, read_evidence, check_scope, view_number):
        """Pin the live reader; only an explicit preview reads the result."""
        self._selection = (view_number, read_evidence, check_scope)
        self._clear_preview(self.tr(
            "View %d selected. Place the cursor in the source to preview the table.",
            "%d. görünüm seçildi. Tabloyu önizlemek için imleci kaynak metne yerleştirin.",
            "Ansicht %d ausgewählt. Für die Tabellenvorschau den Cursor im Quelltext platzieren."
        ) % view_number)
        self.preview_button.set_sensitive(True)

    def clear_evidence(self):
        self._selection = None
        self.preview_button.set_sensitive(False)
        self._clear_preview(self.tr(
            "To preview a table, select a result in Chat & Voice and choose “Review for paper”.",
            "Tabloyu önizlemek için Sohbet ve ses sayfasında bir sonuç seçip “Makale için incele”ye basın.",
            "Für eine Tabellenvorschau in Chat & Sprache ein Ergebnis wählen und „Für Manuskript prüfen“ öffnen."))

    def _source_changed(self, _buffer):
        # Undo changes the revision too, even when it restores identical bytes.
        self.revision += 1
        if self._selection is not None:
            self._source_changed_note(self._selection[0])

    def _source_changed_note(self, number):
        self._clear_preview(self.tr(
            "Source changed. Preview the table for view %d at the current cursor.",
            "Kaynak değişti. %d. görünümün tablosunu güncel imleç konumunda önizleyin.",
            "Quelltext geändert. Tabelle für Ansicht %d an der aktuellen Cursorposition erneut ansehen."
        ) % number)

    def _selection_unavailable(self, selection):
        if self._selection is selection:
            self.clear_evidence()
            self.note.set_text(self.tr(
                "Selected result unavailable. Choose a result again in Chat & Voice.",
                "Seçilen sonuç kullanılamıyor. Sohbet ve ses sayfasında yeniden bir sonuç seçin.",
                "Gewähltes Ergebnis nicht verfügbar. In Chat & Sprache erneut ein Ergebnis wählen."))

    def _preview(self, _button):
        selection = self._selection
        if selection is None:
            return
        from .manuscript_preview import MAX_SOURCE_BYTES, make_table_preview

        number, read_evidence, check_scope = selection
        buffer = self.source.get_buffer()
        revision = self.revision
        offset = buffer.get_iter_at_mark(buffer.get_insert()).get_offset()
        try:
            evidence = read_evidence()
        except Hold:
            self._selection_unavailable(selection)
            return
        if self._selection is not selection or self.revision != revision:
            return
        if not _fits_utf8(buffer, MAX_SOURCE_BYTES):
            self._clear_preview(self.tr(
                "Source exceeds the preview limit of %d UTF-8 bytes.",
                "Kaynak, %d UTF-8 baytlık önizleme sınırını aşıyor.",
                "Der Quelltext überschreitet die Vorschaugrenze von %d UTF-8-Bytes."
            ) % MAX_SOURCE_BYTES)
            return
        source = buffer.get_text(*buffer.get_bounds(), True)
        try:
            # Embedded objects have GTK offsets but are absent from get_text().
            if len(source) != buffer.get_char_count():
                raise Hold("manuscript_plain_text_required")
            proposal = make_table_preview(evidence, source, offset, revision)
        except Hold as exc:
            if self._selection is selection and self.revision == revision:
                self._clear_preview(self.tr("Table preview unavailable: %s",
                    "Tablo önizlemesi kullanılamıyor: %s", "Tabellenvorschau nicht verfügbar: %s") % exc)
            return
        if self._selection is not selection:
            return
        if self.revision != revision or proposal.revision != revision:
            self._source_changed_note(number)
            return
        try:
            # A timed grant can expire while a long table is being staged.
            check_scope()
        except Hold:
            self._selection_unavailable(selection)
            return
        self.diff.get_buffer().set_text(proposal.diff)
        if self._selection is selection and self.revision == revision:
            message = self.tr(
                "View %d · source revision %d · proposal only\nSource SHA-256: %s\nProposed SHA-256: %s",
                "%d. görünüm · kaynak sürümü %d · yalnızca öneri\nKaynak SHA-256: %s\nÖnerilen SHA-256: %s",
                "Ansicht %d · Quelltextrevision %d · nur Vorschlag\nQuelltext-SHA-256: %s\nVorschlags-SHA-256: %s"
            ) % (number, revision, proposal.base_sha256, proposal.after_sha256)
            if "<U+" in proposal.diff:
                message += "\n" + self.tr(
                    "The diff shows unusual line breaks as <U+…>. The source keeps the original characters.",
                    "Fark görünümü özel satır sonlarını <U+…> ile gösterir. Kaynaktaki karakterler korunur.",
                    "Die Vorschau zeigt besondere Zeilenumbrüche als <U+…>. Die Zeichen im Quelltext bleiben erhalten.")
            self.note.set_text(message)
