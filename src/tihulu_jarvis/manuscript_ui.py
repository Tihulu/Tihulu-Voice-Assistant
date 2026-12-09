# SPDX-License-Identifier: AGPL-3.0-only
"""Session-only manuscript editor and read-only evidence proposals for GTK 4."""
from typing import Callable, NamedTuple

from gi.repository import Gtk, Pango

from .chat_files import FOLDER_RELIST_NOTICE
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


def _new_preview_buffer():
    buffer = Gtk.TextBuffer()
    buffer.set_enable_undo(False)
    return buffer


class _Evidence(NamedTuple):
    number: int | None  # Only temperature views have a view number.
    sample_number: int | None  # Only sample tables follow the orbit slider.
    fits_image: bool
    read: Callable
    check_scope: Callable
    read_allowed: Callable
    owner: object
    file_check: str | None

    @property
    def methods(self):
        return self.number is None and self.sample_number is None and not self.fits_image

    def review_note(self, message):
        return f"{message}\n{self.file_check}" if self.file_check else message


class ManuscriptPage:
    def __init__(self, tr):
        self.tr = tr
        self.revision = 0
        self._selection = None
        self._request = None
        self._preview_offset = None
        self._displayed = False

        self.widget = Gtk.ScrolledWindow(hexpand=True, vexpand=True)
        self.widget.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.widget.set_child(box)
        self.source = _text_panel(box, tr(
            "Manuscript source · unsaved, this session only",
            "Makale kaynağı · kaydedilmez, yalnızca bu oturumda",
            "Manuskriptquelltext · ungespeichert, nur für diese Sitzung"), editable=True)
        self.table_action = tr("Preview table at cursor", "Tabloyu imleç konumunda önizle",
                               "Tabellenvorschau an der Cursorposition")
        self.methods_action = tr("Preview Methods at cursor", "Yöntemleri imleç konumunda önizle",
                                 "Methodenvorschau an der Cursorposition")
        self.preview_button = Gtk.Button(halign=Gtk.Align.START)
        self._set_action(self.table_action)
        self.preview_button.connect("clicked", self._preview)
        box.append(self.preview_button)
        self.draft_button = Gtk.Button(halign=Gtk.Align.START)
        self._set_draft_action(tr("Collect completed work into a draft",
                                  "Tamamlanan işi taslağa topla",
                                  "Erledigte Arbeit zu einem Entwurf zusammenführen"))
        self.draft_button.set_sensitive(False)
        self.draft_button.connect("clicked", self._assemble_draft)
        box.append(self.draft_button)
        self._draft_collector = None
        self.diff = _text_panel(box, tr(
            "Proposed changes · read only", "Önerilen değişiklikler · salt okunur",
            "Vorgeschlagene Änderungen · schreibgeschützt"), editable=False)
        self.note = Gtk.Label(xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR,
                              accessible_role=Gtk.AccessibleRole.STATUS)
        box.append(self.note)

        source = self.source.get_buffer()
        source.connect("changed", self._source_changed)
        source.connect("mark-set", self._source_mark_set)
        self.widget.connect("map", self.check_saved_result)
        self.clear_evidence()

    def _set_action(self, action):
        self.preview_button.set_label(action)
        self.preview_button.get_child().set_wrap(True)
        self.preview_button.update_property([Gtk.AccessibleProperty.LABEL], [action])

    def _set_draft_action(self, action):
        self.draft_button.set_label(action)
        self.draft_button.get_child().set_wrap(True)
        self.draft_button.update_property([Gtk.AccessibleProperty.LABEL], [action])

    def set_draft_collector(self, collector):
        """The app states which completed work a draft may collect.

        The button stays insensitive until the app offers at least one verified
        section, so nothing is assembled from an empty or unknown set.
        """
        self._draft_collector = collector
        self.draft_button.set_sensitive(callable(collector))

    def check_saved_result(self, _page=None):
        selection = self._selection
        if selection is not None and selection.number is None:
            try:
                selection.check_scope()
            except Hold as exc:
                if self._selection is selection:
                    self.clear_evidence(owner=selection.owner, read_access_lost=True, reason=str(exc))

    def _retire_diff(self):
        old = self.diff.get_buffer()
        # A pre-default delete handler can stop deletion or select another view.
        # Remove the old buffer from the accessible TextView before cleanup.
        if old.get_char_count():
            self.diff.set_buffer(_new_preview_buffer())
        if self.diff.get_buffer() is not old and old.get_char_count():
            old.set_text("")

    def _clear_preview(self, message):
        request = self._request = object()
        self._preview_offset = None
        self._displayed = False
        self._retire_diff()
        if self._request is request and self.note.get_text() != message:
            self.note.set_text(message)
        return self._request is request

    def select_evidence(self, read_evidence, check_scope, view_number=None, *, owner=None,
                         read_allowed=lambda: True, sample_number=None, fits_image=False, file_check=None,
                         preview_at_cursor=False):
        """Pin the live reader; a composer draft request also asks for the read-only preview."""
        selection = self._selection = _Evidence(view_number, sample_number, fits_image, read_evidence,
                                                check_scope, read_allowed, owner, file_check)
        if fits_image:
            message = self.tr("FITS measurement selected. Place the cursor in the source to preview its table.",
                "FITS ölçümü seçildi. Tablo için imleci kaynak metne yerleştirin.",
                "FITS-Messung gewählt. Für die Tabellenvorschau den Cursor in den Quelltext setzen.")
        elif sample_number is not None:
            message = self.tr("Orbit sample %d selected. Place the cursor in the source to preview its table.",
                "%d. yörünge örneği seçildi. Tablo için imleci kaynak metne yerleştirin.",
                "Bahnstützstelle %d gewählt. Für die Tabellenvorschau den Cursor in den Quelltext setzen.") % sample_number
        elif selection.methods:
            message = self.tr("Saved simulation selected. Place the cursor in the source to preview Methods.",
                              "Kaydedilmiş simülasyon seçildi. Yöntemleri önizlemek için imleci kaynak metne yerleştirin.",
                              "Gespeicherte Simulation ausgewählt. Für die Methodenvorschau den Cursor im Quelltext platzieren.")
        else:
            message = self.tr(
                "View %d selected. Place the cursor in the source to preview the table.",
                "%d. görünüm seçildi. Tabloyu önizlemek için imleci kaynak metne yerleştirin.",
                "Ansicht %d ausgewählt. Für die Tabellenvorschau den Cursor im Quelltext platzieren."
            ) % view_number
        if self._clear_preview(selection.review_note(message)):
            self._set_action(self.methods_action if selection.methods else self.table_action)
        if self._selection is selection:
            self.preview_button.set_sensitive(True)
        if preview_at_cursor and self._selection is selection:
            self._preview()

    def _announce(self, message):
        if self.widget.get_mapped() and hasattr(Gtk.Accessible, "announce"):
            self.note.announce(message, Gtk.AccessibleAnnouncementPriority.MEDIUM)

    def saved_sample_changed(self, owner, number):
        selection = self._selection
        if selection is not None and selection.owner is owner and selection.sample_number not in (None, number):
            self.clear_evidence(owner=owner)

    def clear_evidence(self, *, owner=None, read_access_lost=False, message=None, reason=None):
        selection = self._selection
        if owner is not None and (selection is None or selection.owner is not owner):
            return
        methods = selection is not None and selection.methods
        changed_methods_file = methods and reason == "file_changed"
        was_displayed = self._displayed
        self._selection = None
        if changed_methods_file:
            message = self.tr(*FOLDER_RELIST_NOTICE) + " " + self.tr(
                "In Chat & Voice, reopen the saved result using the file’s SHA-256, then review Methods again.",
                "Sohbet ve ses sayfasında kaydedilmiş sonucu dosyanın SHA-256 değeriyle yeniden açıp Yöntemleri tekrar inceleyin.",
                "Öffnen Sie in Chat & Sprache das gespeicherte Ergebnis mit dem SHA-256-Wert der Datei erneut "
                "und rufen Sie die Methodenvorschau wieder auf.")
        elif read_access_lost and was_displayed and selection is not None and selection.fits_image:
            message = self.tr(
                "Read access to this FITS measurement ended. "
                "In Chat & Voice, review another result or approve a new measurement.",
                "Bu FITS ölçümüne okuma erişimi sona erdi. "
                "Sohbet ve ses sayfasında başka bir sonucu inceleyin veya yeni bir ölçümü onaylayın.",
                "Der Lesezugriff auf diese FITS-Messung ist beendet. "
                "Prüfen Sie in Chat & Sprache ein anderes Ergebnis oder bestätigen Sie eine neue Messung.")
        elif message is None:
            if methods:
                message = self.tr("To preview Methods again, reopen the saved simulation in Chat & Voice.",
                    "Yöntemleri yeniden önizlemek için kaydedilmiş simülasyonu Sohbet ve ses sayfasında yeniden açın.",
                    "Für eine neue Methodenvorschau die gespeicherte Simulation in Chat & Sprache erneut öffnen.")
            elif selection is not None and selection.fits_image:
                message = self.tr("To preview the observation, review a FITS measurement in Chat & Voice.",
                    "Gözlemi önizlemek için Sohbet ve ses sayfasında bir FITS ölçümünü inceleyin.",
                    "Für die Beobachtungsvorschau in Chat & Sprache eine FITS-Messung prüfen.")
            elif selection is not None and selection.sample_number is not None:
                message = self.tr("Choose a saved orbit sample in Chat & Voice to review its table.",
                    "Tabloyu incelemek için Sohbet ve ses sayfasında kaydedilmiş bir yörünge örneği seçin.",
                    "Für die Tabelle in Chat & Sprache eine gespeicherte Bahnstützstelle wählen.")
            else:
                message = self.tr(
                    "To preview a table, select a result in Chat & Voice and choose “Review for paper”.",
                    "Tabloyu önizlemek için Sohbet ve ses sayfasında bir sonuç seçip “Makale için incele”ye basın.",
                    "Für eine Tabellenvorschau in Chat & Sprache ein Ergebnis wählen und „Für Manuskript prüfen“ öffnen.")
        if not self._clear_preview(message):
            return
        request = self._request
        self.preview_button.set_sensitive(False)
        if ((read_access_lost or changed_methods_file) and was_displayed and self._request is request
                and self.diff.get_buffer().get_char_count() == 0 and self.note.get_text() == message):
            if changed_methods_file:
                self._announce(message)
            else:
                self._announce(self.tr("Methods preview cleared. Access to the result ended.",
                    "Yöntem önizlemesi temizlendi. Sonuca erişim sona erdi.",
                    "Methodenvorschau entfernt. Der Zugriff auf das Ergebnis ist beendet.") if methods else self.tr(
                    "Table preview cleared. Access to the result ended.",
                    "Tablo önizlemesi temizlendi. Sonuca erişim sona erdi.",
                    "Tabellenvorschau entfernt. Der Zugriff auf das Ergebnis ist beendet."))

    def _source_mark_set(self, buffer, _location, mark):
        if self._preview_offset is None or mark is not buffer.get_insert():
            return
        if buffer.get_iter_at_mark(mark).get_offset() != self._preview_offset:
            self._clear_preview(self.tr("Cursor moved. Preview again at the current cursor.",
                "İmleç taşındı. Güncel imleç konumunda yeniden önizleyin.",
                "Cursor verschoben. Vorschau an der aktuellen Cursorposition erneut öffnen."))

    def _source_changed(self, _buffer):
        # Undo changes the revision too, even when it restores identical bytes.
        self.revision += 1
        if self._selection is not None:
            self._source_changed_note(self._selection)

    def _source_changed_note(self, selection):
        if selection.fits_image:
            self._clear_preview(self.tr("Source changed. Preview the FITS table again at the current cursor.",
                "Kaynak değişti. FITS tablosunu güncel imleç konumunda yeniden önizleyin.",
                "Quelltext geändert. FITS-Tabelle an der aktuellen Cursorposition erneut ansehen."))
            return
        if selection.sample_number is not None:
            self._clear_preview(self.tr("Source changed. Preview the sample table again at the current cursor.",
                "Kaynak değişti. Örnek tablosunu güncel imleç konumunda yeniden önizleyin.",
                "Quelltext geändert. Stützstellentabelle an der aktuellen Cursorposition erneut ansehen."))
            return
        if selection.methods:
            self._clear_preview(self.tr("Source changed. Preview Methods again at the current cursor.",
                "Kaynak değişti. Yöntemleri güncel imleç konumunda yeniden önizleyin.",
                "Quelltext geändert. Methodenvorschau an der aktuellen Cursorposition erneut öffnen."))
            return
        self._clear_preview(self.tr(
            "Source changed. Preview the table for view %d at the current cursor.",
            "Kaynak değişti. %d. görünümün tablosunu güncel imleç konumunda önizleyin.",
            "Quelltext geändert. Tabelle für Ansicht %d an der aktuellen Cursorposition erneut ansehen."
        ) % selection.number)

    def _assemble_draft(self, _button=None):
        """Collect the app's stated completed work into one draft, read only.

        Assembly proposes: the assembled bytes are shown in the proposals panel
        and the section manifest in the note. Nothing is written into the
        manuscript source, and a refusal names its reason like any other.
        """
        collector = self._draft_collector
        if not callable(collector):
            return
        from .paper_draft import assemble

        items = collector()
        self.draft_button.set_sensitive(False)
        try:
            draft = assemble(items)
        except Hold as exc:
            self._announce(self.tr("Draft unavailable: %s", "Taslak kullanılamıyor: %s",
                                   "Entwurf nicht verfügbar: %s") % exc)
            self.note.set_text(self.tr("Draft unavailable: %s", "Taslak kullanılamıyor: %s",
                                       "Entwurf nicht verfügbar: %s") % exc)
            return
        finally:
            self.draft_button.set_sensitive(True)
        staged = _new_preview_buffer()
        staged.set_text(draft.source())
        self.diff.set_buffer(staged)
        sections = "; ".join("%s · %s :: %s" % (entry["kind"], entry["title"],
                                               entry["after_sha256"][:12])
                             for entry in draft.manifest())
        message = self.tr("Draft assembled: %d sections — %s",
                          "Taslak toplandı: %d bölüm — %s",
                          "Entwurf erstellt: %d Abschnitte — %s") % (len(draft.items), sections)
        self.note.set_text(message)
        self._announce(self.tr("Draft assembled with %d sections.",
                               "%d bölümlü taslak toplandı.",
                               "Entwurf mit %d Abschnitten erstellt.") % len(draft.items))

    def _preview(self, _button=None):
        selection = self._selection
        if selection is None:
            return
        from .manuscript_preview import (
            MAX_SOURCE_BYTES, make_fits_preview, make_orbit_methods_preview, make_orbit_sample_preview, make_table_preview,
        )

        number = selection.number
        # A GTK signal can edit, clear, reselect, or request another preview
        # synchronously, including while the diff or its note is being set.
        request = self._request = object()
        revision = self.revision

        def current():
            return self._request is request and self._selection is selection and self.revision == revision

        def unavailable(reason):
            if current():
                lost = self._displayed and not selection.read_allowed()
                message = self.tr(
                    "Selected result unavailable. Choose a result again in Chat & Voice.",
                    "Seçilen sonuç kullanılamıyor. Sohbet ve ses sayfasında yeniden bir sonuç seçin.",
                    "Gewähltes Ergebnis nicht verfügbar. In Chat & Sprache erneut ein Ergebnis wählen.")
                if current():
                    self.clear_evidence(owner=selection.owner, read_access_lost=lost, message=message, reason=reason)

        def authorized():
            if not current():
                return False
            try:
                selection.check_scope()
            except Hold as exc:
                unavailable(str(exc))
                return False
            return current()

        buffer = self.source.get_buffer()
        # Pin before reading: cursor movement can also cancel an in-flight preview.
        offset = self._preview_offset = buffer.get_iter_at_mark(buffer.get_insert()).get_offset()
        try:
            evidence = selection.read()
        except Hold as exc:
            unavailable(str(exc))
            return
        if self._request is not request:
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
            if selection.fits_image:
                proposal = make_fits_preview(evidence, source, offset, revision)
            elif selection.sample_number is not None:
                proposal = make_orbit_sample_preview(evidence, selection.sample_number, source, offset, revision)
            elif selection.methods:
                proposal = make_orbit_methods_preview(evidence, source, offset, revision)
            else:
                proposal = make_table_preview(evidence, source, offset, revision)
        except Hold as exc:
            if self._request is request:
                self._clear_preview(self.tr("Preview unavailable: %s",
                    "Önizleme kullanılamıyor: %s", "Vorschau nicht verfügbar: %s") % exc)
            return
        if self._request is not request:
            return
        if self.revision != revision or proposal.revision != revision:
            self._source_changed_note(selection)
            return
        if not authorized():
            return
        # GTK inserts *after* user insert-text handlers. Stage off-view so a
        # resumed default handler cannot republish under a newer selection.
        staged = _new_preview_buffer()
        staged.set_text(proposal.diff)

        def intact():
            return staged.get_slice(*staged.get_bounds(), True) == proposal.diff

        def reject_display():
            if current():
                self._clear_preview(self.tr("Preview unavailable.", "Önizleme kullanılamıyor.",
                                            "Vorschau nicht verfügbar."))

        if not authorized():
            return
        if not intact():
            reject_display()
            return
        self._retire_diff()
        if not authorized():
            return
        self.diff.set_buffer(staged)
        if not authorized():
            return
        if self.diff.get_buffer() is not staged or not intact():
            reject_display()
            return
        if selection.fits_image:
            caption = self.tr("Observed · FITS image", "Gözlem · FITS görüntüsü", "Beobachtung · FITS-Bild")
        elif selection.sample_number is not None:
            caption = self.tr("Simulated · sample %d", "Simülasyon · örnek %d",
                              "Simulation · Stützstelle %d") % selection.sample_number
        elif selection.methods:
            caption = self.tr("Simulated · Methods", "Simülasyon · Yöntemler", "Simulation · Methoden")
        else:
            caption = self.tr("View %d", "%d. görünüm", "Ansicht %d") % number
        message = self.tr(
            "%s · source revision %d · proposal only\nSource SHA-256: %s\nProposed SHA-256: %s",
            "%s · kaynak sürümü %d · yalnızca öneri\nKaynak SHA-256: %s\nÖnerilen SHA-256: %s",
            "%s · Quelltextrevision %d · nur Vorschlag\nQuelltext-SHA-256: %s\nVorschlags-SHA-256: %s"
        ) % (caption, revision, proposal.base_sha256, proposal.after_sha256)
        if "<U+" in proposal.diff:
            message += "\n" + self.tr(
                "The diff shows unusual line breaks as <U+…>. The source keeps the original characters.",
                "Fark görünümü özel satır sonlarını <U+…> ile gösterir. Kaynaktaki karakterler korunur.",
                "Die Vorschau zeigt besondere Zeilenumbrüche als <U+…>. Die Zeichen im Quelltext bleiben erhalten.")
        message = selection.review_note(message)
        self.note.set_text(message)
        if not authorized():
            return
        if self.diff.get_buffer() is not staged or not intact() or self.note.get_text() != message:
            reject_display()
            return
        self._displayed = True
        self._announce(self.tr("Methods preview ready. Manuscript unchanged.",
            "Yöntem önizlemesi hazır. Makale metni değişmedi.",
            "Methodenvorschau bereit. Das Manuskript ist unverändert.") if selection.methods else self.tr(
            "Table preview ready. Manuscript unchanged.",
            "Tablo önizlemesi hazır. Makale metni değişmedi.",
            "Tabellenvorschau bereit. Das Manuskript ist unverändert."))
