# SPDX-License-Identifier: AGPL-3.0-only
"""Read-only chat file results, never model messages or conversation history."""
import asyncio
import hashlib
import json
import math
import re
from decimal import Decimal
from threading import Event
from typing import Callable, NamedTuple
from weakref import ref

from . import files, local_actions, profiles
from .analysis_controller import FitsSelection
from .analysis_ui import FITS_READ_SCOPES, ORBIT_RUN_SCOPES
from .orbit_model import ORBIT_READ_SCOPES, OrbitReview, parse_model
from .orbit_record import PayloadChecksumMismatch, SavedOrbit, read_saved_orbit
from .orbit_trajectory import SavedOrbitPlot
from .owned_wait import finish_owned
from .voice.m1 import Hold


_FILE_READ = ("folder", "file")
_SAVED_ORBIT_READ = (*ORBIT_READ_SCOPES, ("orbit_result",), ("folder", "file", "orbit_model", "orbit_result"))
_INTERPRETATION = ("Interpretation of this simulated sample", "Bu simülasyon örneğinin yorumu",
                   "Interpretation dieser simulierten Stützstelle")
_SEPARATION = ("Distance between the bodies (normalized length)", "Cisimler arası uzaklık (normalize uzunluk)",
               "Abstand zwischen den Körpern (normierte Länge)")

FOLDER_RELIST_NOTICE = (
    "The selected file changed. Reopen its folder and select the file from the new listing. "
    "In chat, accepting a new listing clears the current folder results.",
    "Seçilen dosya değişti. Klasörü yeniden açıp dosyayı yeni listeden seçin. "
    "Sohbette yeni listeyi kabul etmek mevcut klasör sonuçlarını temizler.",
    "Die gewählte Datei hat sich geändert. Öffnen Sie den Ordner erneut und wählen Sie die Datei aus der neuen Liste. "
    "Wenn Sie im Chat eine neue Liste bestätigen, werden die bisherigen Ordnerergebnisse ausgeblendet.",
)


class _SamplePlayback:
    """Advance the existing authorized slider at most once per display frame."""

    def __init__(self, view, scale):
        Gtk, tr = view.Gtk, view.tr
        self.view, self.scale = view, scale
        self.tick_id = None
        self.settings = scale.get_settings()
        self.stack = view.ui.stack
        self.row = Gtk.Box(spacing=6)
        self.play = tr("Play samples", "Örnekleri oynat", "Stützstellen abspielen")
        self.pause_label = tr("Pause", "Duraklat", "Pause")
        self.motion_off = tr("Motion off", "Hareket kapalı", "Bewegung aus")
        self.button = Gtk.Button(label=self.play)
        self.button.set_tooltip_text(tr("At the last sample, Play starts from the beginning. "
            "When animations are off, use the sample slider.",
            "Son örnekte oynatma baştan başlar. Animasyon kapalıyken örnek kaydırıcısını kullanın.",
            "An der letzten Stützstelle beginnt die Wiedergabe von vorn. Ohne Animation den Regler verwenden."))
        self.row.append(self.button)
        self.rate = Gtk.ComboBoxText()
        for fps in (24, 60):
            self.rate.append(str(fps), tr("%d samples/s", "%d örnek/sn", "%d Stützstellen/s") % fps)
        self.rate.set_active_id("24")
        self.rate.update_property([Gtk.AccessibleProperty.LABEL],
                                  [tr("Target playback rate", "Hedef oynatma hızı", "Zielrate der Wiedergabe")])
        self.row.append(self.rate)
        self.click_handler = self.button.connect("clicked", self._toggle)
        self.unmap_handler = self.row.connect("unmap", self.pause)
        self.keys = Gtk.ShortcutController()
        self.keys.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("space"),
                                               Gtk.CallbackAction.new(self._space)))
        scale.add_controller(self.keys)
        self.seek_handler = scale.connect("change-value", self.pause)
        self.motion_handler = self.settings.connect("notify::gtk-enable-animations", self.refresh)
        self.page_handler = self.stack.connect("notify::visible-child", self.pause)
        self.refresh()

    def refresh(self, *_):
        motion = self.settings.get_property("gtk-enable-animations")
        enabled = self.scale.get_sensitive() and motion
        if not enabled:
            self.pause()
        self.button.set_sensitive(enabled)
        self.rate.set_sensitive(enabled and self.tick_id is None)
        if self.tick_id is None:
            label = self.play if motion else self.motion_off
            if self.button.get_label() != label:
                self.button.set_label(label)

    def pause(self, *_):
        tick, self.tick_id = self.tick_id, None
        if tick is not None:
            self.button.remove_tick_callback(tick)
            self.button.set_label(self.play)
            self.rate.set_sensitive(self.button.get_sensitive())
        return False  # A manual range change must still reach GTK's default handler.

    def close(self):
        self.pause()
        self.scale.remove_controller(self.keys)
        self.button.disconnect(self.click_handler)
        self.row.disconnect(self.unmap_handler)
        self.settings.disconnect(self.motion_handler)
        self.stack.disconnect(self.page_handler)
        self.scale.disconnect(self.seek_handler)

    def _space(self, *_):
        if not self.button.is_sensitive():
            return False
        self._toggle(self.button)
        return True

    def _move(self, value):
        current = self.view._sample_control
        if current is None or current.scale is not self.scale:
            return False
        try:
            current.read_record()  # Refuse even a slider change after the file/grant is lost.
        except Hold as exc:
            if self.view._sample_control is current:
                self.view._drop_saved_samples(read_access_lost=True, reason=str(exc))
                self.view.ui.set_state("ready", str(exc))
            return False
        self.scale.set_value(value)
        return self.view._sample_control is current

    def _toggle(self, button):
        if self.tick_id is not None:
            self.pause()
            return
        if not button.get_mapped() or not button.is_sensitive() or self.stack.get_visible_child_name() != "conversation":
            return
        end = int(self.scale.get_adjustment().get_upper())
        period = 1_000_000 / int(self.rate.get_active_id())
        due = button.get_frame_clock().get_frame_time() + period

        def advance(_button, clock):
            nonlocal due
            if self.tick_id != tick:
                return False
            now = clock.get_frame_time()
            if now >= due:
                # Never skip stored samples or catch up in a burst after a stall.
                due += period
                if due <= now:
                    due = now + period
                moved = self._move(min(end, int(self.scale.get_value()) + 1))
                if self.tick_id == tick and (not moved or self.scale.get_value() >= end):
                    self.pause()
            return self.tick_id == tick

        tick = self.tick_id = button.add_tick_callback(advance)
        self.rate.set_sensitive(False)
        button.set_label(self.pause_label)
        if self.tick_id == tick:
            start = int(self.scale.get_value())
            if not self._move(1 if start == end else start):
                self.pause()


class _OrbitPin(NamedTuple):
    folder: files.Folder
    entry: files.Entry
    digest: str
    live: profiles.LivePolicy


class _SampleControl(NamedTuple):
    scale: object
    box: object
    picture: object
    legend: object
    message_label: object
    handler: int
    map_handler: int
    playback: _SamplePlayback
    explain: Callable[[], bool]
    read_record: Callable[[], SavedOrbit]
    file_check: str
    first_button: object | None
    pin: _OrbitPin | None


class _Comparison(NamedTuple):
    first: _OrbitPin
    second: _OrbitPin
    text: str


class ChatFiles:
    def __init__(self, ui, tools, parent, Gtk, tr):
        from gi.repository import Pango

        self.ui, self.Gtk, self.tr = ui, Gtk, tr
        self.folder = self.live = self.profile_id = None
        self._preview_scopes = ()
        self._row_changed = Event()
        self._orbit_approval = None
        self._orbit_result = None
        self._orbit_save = None
        self._sample_control = None
        self._explanation_reveal = None
        self._first_result = None
        self._comparison = None
        self._fits_invalidated = Event()
        self._typed_selector = None
        self._pending_fits = self._active_fits = None
        self._fits_review_box = None
        self._fits_results = {}
        self.choose_button = ui.button(tools, tr("Explore a local folder",
            "Yerel klasörü incele", "Lokalen Ordner untersuchen"), self.choose)
        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        parent.append(self.panel)
        self.note = Gtk.Label(xalign=0, wrap=True)
        self.panel.append(self.note)
        self.listing = Gtk.Label(xalign=0, wrap=True, selectable=True)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(80)
        scroll.set_max_content_height(160)
        scroll.set_propagate_natural_height(True)
        scroll.set_child(self.listing)
        self.panel.append(scroll)
        self.entries = Gtk.ComboBoxText()
        self.panel.append(self.entries)
        self.first_result_note = Gtk.Label(xalign=0, wrap=True, visible=False)
        self.first_result_note.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.first_result_note.connect("map", lambda *_: self._check_first_result())
        self.panel.append(self.first_result_note)
        self.comparison_note = Gtk.Label(xalign=0, wrap=True, visible=False)
        self.comparison_note.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.comparison_note.connect("map", lambda *_: self._check_comparison(show=True))
        self.comparison_note.connect("unmap", lambda label: label.set_text(""))
        self.panel.append(self.comparison_note)
        self.read_button = ui.button(self.panel, tr("Preview selected text file",
            "Seçilen metin dosyasını önizle", "Ausgewählte Textdatei ansehen"), self.read)
        # Leave room for glyphs whose ink extends beyond their logical width.
        self.preview = Gtk.Label(xalign=0, wrap=True, selectable=True, margin_start=6, margin_end=6)
        self.preview.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.preview.connect("unmap", lambda *_: self._cancel_explanation_reveal())
        preview_scroll = self.preview_scroll = Gtk.ScrolledWindow()
        preview_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        preview_scroll.set_min_content_height(48)
        preview_scroll.set_max_content_height(180)
        preview_scroll.set_propagate_natural_height(True)
        preview_scroll.set_child(self.preview)
        self.panel.append(preview_scroll)
        self.orbit_controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.panel.append(self.orbit_controls)
        self.sample_table_button = ui.button(self.panel, tr("Review sample table in Paper Studio",
            "Örnek tablosunu Makale Stüdyosu’nda incele", "Stützstellentabelle im Manuskriptstudio prüfen"),
            lambda: self.review_saved_for_paper(sample_table=True))
        self.sample_table_button.set_visible(False)
        self.methods_button = ui.button(self.panel, tr("Review simulation Methods in Paper Studio",
            "Simülasyon yöntemlerini Makale Stüdyosu’nda incele",
            "Simulationsmethoden im Manuskriptstudio prüfen"), self.review_saved_methods)
        self.methods_button.set_visible(False)
        search_row = Gtk.Box(spacing=6)
        self.panel.append(search_row)
        self.query = Gtk.Entry(hexpand=True, max_length=files.MAX_QUERY,
            placeholder_text=tr("Find in selected file", "Seçilen dosyada ara",
                                "In gewählter Datei suchen"))
        search_row.append(self.query)
        self.search_button = ui.button(search_row, tr("Find", "Ara", "Suchen"), self.search)
        self.query.connect("activate", lambda *_: self.search())
        self.search_result = Gtk.Label(xalign=0, wrap=True, selectable=True)
        search_scroll = Gtk.ScrolledWindow()
        search_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        search_scroll.set_max_content_height(180)
        search_scroll.set_propagate_natural_height(True)
        search_scroll.set_child(self.search_result)
        self.panel.append(search_scroll)
        self.query.connect("changed", lambda *_: self.query_changed())
        self.fits_options = Gtk.Expander(label=tr("Measure a FITS image",
            "Bir FITS görüntüsünü ölç", "Ein FITS-Bild messen"))
        self.panel.append(self.fits_options)
        fits_fields = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        # GTK 4.14 traverses an unrooted child when tabbing past a collapsed expander.
        # Retain the selector and pending review, attaching them only while expanded.
        self.fits_options.connect(
            "notify::expanded",
            lambda panel, _: panel.set_child(fits_fields if panel.get_expanded() else None),
        )
        prompt = Gtk.Label(xalign=0, wrap=True, use_underline=True, label=tr(
            "_Image extension (EXTNAME, EXTVER)", "_Görüntü uzantısı (EXTNAME, EXTVER)",
            "_Bilderweiterung (EXTNAME, EXTVER)"))
        fits_fields.append(prompt)
        self.fits_selector = Gtk.Entry(max_length=150, placeholder_text="EXTNAME, EXTVER")
        prompt.set_mnemonic_widget(self.fits_selector)
        fits_fields.append(self.fits_selector)
        self.fits_review_button = ui.button(fits_fields, tr("Review measurement",
            "Ölçümü gözden geçir", "Messung prüfen"), self.request_fits_review)
        self.fits_selector.connect("activate", lambda *_: self.request_fits_review())
        self.fits_selector.connect("changed", self._selector_changed)
        self.fits_review_host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        fits_fields.append(self.fits_review_host)
        self.fits_output = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.panel.append(self.fits_output)
        self.close_button = ui.button(self.panel, tr("Clear local result",
            "Yerel sonucu temizle", "Lokales Ergebnis löschen"), self.clear)
        self.entries.connect("changed", lambda *_: self.selection_changed())
        self.reset()

    @staticmethod
    def allowed(live, scope):
        if live is None:
            return False
        decision, reason = live.evaluate("filesystem_read", (scope,) if isinstance(scope, str) else scope)
        return decision == profiles.ALLOW or reason == "no_rule_matches"

    def reset(self):
        self._clear_first_result()
        self._row_changed.set()
        self._row_changed = Event()
        self._dismiss_orbit()
        self._drop_orbit_result()
        self._invalidate_fits()
        for ident in tuple(self._fits_results):
            self._drop_fits_result(ident)
        self.folder = self.live = self.profile_id = None
        self._preview_scopes = ()
        self.note.set_text("")
        self.listing.set_text("")
        self.entries.remove_all()
        self.preview.set_text("")
        self.search_result.set_text("")
        self.query.set_text("")
        self.fits_selector.set_text("")
        self.panel.set_visible(False)
        self.read_button.set_sensitive(False)

    def clear(self):
        if not self.ui.busy:
            self.reset()
            self.ui.refresh()

    def current(self, scope):
        return (self.folder is not None and self.ui.cfg.get("profile") == self.profile_id
                and self.allowed(self.live, "folder") and self.allowed(self.live, scope))

    def selection_changed(self):
        self._row_changed.set()
        self._row_changed = Event()
        self._dismiss_orbit()
        self._drop_orbit_result()
        self._invalidate_fits()
        self._preview_scopes = ()
        self.preview.set_text("")
        self.search_result.set_text("")
        self.query.set_text("")
        self.refresh()

    def query_changed(self):
        self.search_result.set_text("")
        self.refresh()

    def _selector_changed(self, *_):
        if self.fits_selector.get_text() != self._typed_selector:
            self._invalidate_fits()
        self.refresh()

    def _extension(self):
        name, _, version = self.fits_selector.get_text().rpartition(",")
        if name.strip() and re.fullmatch(r"[+-]?[0-9]+", version.strip()):
            return name.strip(), int(version)
        return None

    def _remove_fits_review(self):
        from .orbit_card import release_focus

        box, self._fits_review_box = self._fits_review_box, None
        if box is None:
            return
        release_focus(self.ui.win, box)
        if box.get_parent() is self.fits_review_host:
            self.fits_review_host.remove(box)

    def _invalidate_fits(self):
        self._fits_invalidated.set()
        invalidated = self._fits_invalidated = Event()
        self._pending_fits = None
        self._remove_fits_review()
        if self._active_fits is not None:
            analysis = self.ui.analysis
            with analysis.lock:
                analysis.grants.discard(("selected_fits_analysis", self._active_fits))
            self._active_fits = None
        return invalidated

    def _fits_row(self, epoch):
        ui = self.ui
        ui.session.check(epoch)
        token = self.entries.get_active_id()
        if (ui.closing or ui.policy.mode != "LOCAL_ONLY" or not self.current("file")
                or token is None or not token.isdecimal() or int(token) >= len(self.folder.entries)):
            raise Hold("file_selection_changed")
        entry = self.folder.entries[int(token)]
        if entry.directory:
            raise Hold("file_not_found")
        profile_id, live = self.bind("file")
        if profile_id != self.profile_id or live.stamp != self.live.stamp:
            raise Hold("profile_changed")
        if not ui.analysis._read_allowed(live, FITS_READ_SCOPES):
            raise Hold("analysis_not_authorized")
        return self.folder, entry, live

    async def prepare_fits_review(self, epoch, extension):
        """Hash the chosen row for the local confirmation; do not grant or run a job."""
        invalidated = self._invalidate_fits()
        folder, entry, live = self._fits_row(epoch)

        def digest(checkpoint):
            def check_row():
                if invalidated.is_set():
                    raise Hold("file_selection_changed")
                checkpoint()
            data = files.read_reviewed_bytes(folder, entry, checkpoint=check_row)
            return hashlib.sha256(data).hexdigest()

        sha256 = await self.run_worker(epoch, self.profile_id, live, FITS_READ_SCOPES, digest)
        if invalidated.is_set():
            raise Hold("file_selection_changed")
        selection = FitsSelection(folder, entry, sha256, extension)
        self._pending_fits = (selection, epoch, live.stamp)
        return selection

    def dismiss_fits_review(self, selection):
        if self._pending_fits is not None and self._pending_fits[0] is selection:
            self._pending_fits = None
            self._remove_fits_review()

    @staticmethod
    def _fits_source(selection):
        name, version = selection.extension
        return f"{selection.entry.name}\nEXTNAME={name} · EXTVER={version}\nSHA-256: {selection.expected_sha256}"

    def clarify_fits_target(self, *, dismiss_orbit_review=False):
        if dismiss_orbit_review:
            self._dismiss_orbit()
        self._invalidate_fits()
        self.fits_selector.set_text("")
        if self.fits_selector.get_sensitive():
            self.fits_options.set_expanded(True)
        return self.tr(
            "Which FITS file and image extension? Select the file in the local folder list, then enter "
            "EXTNAME, EXTVER under “Measure a FITS image”. Image order does not determine EXTVER.",
            "Hangi FITS dosyası ve hangi görüntü uzantısı? Yerel klasör listesinden dosyayı seçip "
            "“Bir FITS görüntüsünü ölç” alanına EXTNAME, EXTVER değerlerini gir. Görüntünün sırası EXTVER değerini belirlemez.",
            "Welche FITS-Datei und welche Bilderweiterung sind gemeint? Wähle die Datei in der lokalen Ordnerliste "
            "und gib unter „Ein FITS-Bild messen“ EXTNAME, EXTVER ein. Die Bildreihenfolge bestimmt EXTVER nicht.")

    def review_from_chat(self, extension, draft):
        """Return whether the composer can consume the request, including a clarification."""
        ui = self.ui
        if extension is None:
            ui.set_state("ready", self.clarify_fits_target())
            return True
        if self.folder is None or self.entries.get_active_id() is None:
            ui.set_state("ready", self.tr("Select a file in the chat's local folder first.",
                "Önce sohbetin yerel klasöründen bir dosya seç.", "Zuerst eine Datei im lokalen Chat-Ordner auswählen."))
            return False
        epoch = ui.session.epoch
        invalidated = self._invalidate_fits()
        self._fits_row(epoch)
        name, version = extension
        value = f"{name}, {version}"
        if self.fits_selector.get_text() != value:
            # Swap a prefilled buffer so GTK never presents an intermediate empty
            # selector. Only our intended selector is exempt from invalidation.
            buffer = self.Gtk.EntryBuffer.new(value, -1)
            buffer.set_max_length(self.fits_selector.get_max_length())
            self._typed_selector = value
            try:
                self.fits_selector.set_buffer(buffer)
            finally:
                self._typed_selector = None
            # Replacing the buffer need not emit "changed". Recheck eligibility
            # against the installed selector even on the first typed request.
            self.refresh()
        self.fits_options.set_expanded(True)
        ui.session.check(epoch)
        if ui.attachment_invalidated or ui.attachment is not None:
            raise Hold("attachment_context_changed")
        if (invalidated.is_set() or self._extension() != extension
                or ui.entry.get_text().strip() != draft):
            raise Hold("file_selection_changed")
        return self.request_fits_review()

    def request_fits_review(self):
        from gi.repository import Pango

        extension = self._extension()
        if extension is None or not self.fits_review_button.get_sensitive() or self.ui.busy:
            return False
        invalidated = self._fits_invalidated

        async def run(epoch):
            if invalidated.is_set():
                raise Hold("file_selection_changed")
            selection = await self.prepare_fits_review(epoch, extension)
            box = self.Gtk.Box(orientation=self.Gtk.Orientation.VERTICAL, spacing=4)
            note = self.tr("One local Astropy measurement. The unit comes from BUNIT; the result stays in this chat.",
                "Tek yerel Astropy ölçümü. Birim BUNIT alanından alınır; sonuç bu sohbette kalır.",
                "Eine lokale Astropy-Messung. Die Einheit stammt aus BUNIT; das Ergebnis bleibt in diesem Chat.")
            box.append(self.Gtk.Label(label=self._fits_source(selection) + "\n" + note,
                                      xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, selectable=True))

            def accept():
                try:
                    self.confirm_fits_review(selection, lambda result: self._show_fits_result(selection, result))
                except Hold as exc:
                    self.ui.set_state("ready", str(exc))

            self.ui.button(box, self.tr("Authorize and measure once", "Onayla ve bir kez ölç",
                                        "Genehmigen und einmal messen"), accept)
            self.ui.button(box, self.tr("Cancel", "İptal", "Abbrechen"),
                           lambda: self.dismiss_fits_review(selection))
            if self._pending_fits is None or self._pending_fits[0] is not selection:
                raise Hold("file_selection_changed")
            self._fits_review_box = box
            with box.freeze_notify():
                self.fits_review_host.append(box)

        self.ui.submit(run, kind="file_research", label=self.fits_review_button.get_label())
        return True

    def confirm_fits_review(self, selection, publish):
        """Consume a live confirmation before submit creates the next desktop epoch."""
        pending = self._pending_fits
        if self.ui.busy or pending is None or pending[0] is not selection:
            raise Hold("file_selection_changed")
        invalidated = self._fits_invalidated
        self.dismiss_fits_review(selection)
        _, review_epoch, stamp = pending
        folder, entry, live = self._fits_row(review_epoch)
        if (invalidated.is_set() or stamp != live.stamp
                or selection.folder is not folder or selection.entry is not entry):
            raise Hold("file_selection_changed")

        async def run(epoch):
            if epoch != review_epoch + 1 or invalidated.is_set() or self.ui.closing:
                raise Hold("file_selection_changed")
            await self._measure_fits(epoch, selection, stamp, publish)

        self.ui.submit(run, kind="file_research", label=self.tr(
            "Measure selected FITS image", "Seçilen FITS görüntüsünü ölç", "Gewähltes FITS-Bild messen"))

    async def _measure_fits(self, epoch, selection, stamp, publish):
        self.ui.session.check(epoch)
        analysis = self.ui.analysis
        context = analysis._activate(FITS_READ_SCOPES)
        if context.profile_id != self.profile_id or analysis.live_policy.stamp != stamp:
            raise Hold("profile_changed")
        grant = ("selected_fits_analysis", selection)
        self._active_fits = selection
        with analysis.lock:
            analysis.grants.add(grant)
        try:
            controller = analysis.controller
            with controller.selected_fits_job(selection) as job, controller.observe_reserved_job(job) as obs:
                ident = await analysis._dispatch_job(job, obs)
                self.ui.session.check(epoch)
                if self.ui.closing or self._active_fits is not selection:
                    raise Hold("file_selection_changed")
                analysis._matches(context, FITS_READ_SCOPES)
                obs.check_id(ident)
                read = ("fits_artifact_read", ident)
                with analysis.lock:
                    analysis._pending_result_read = read
                    analysis.grants.add(read)
                try:
                    artifact = controller.get(ident)
                    controller.check_publication(job, artifact)
                    publish(artifact)
                finally:
                    with analysis.lock:
                        if analysis._pending_result_read == read:
                            analysis._pending_result_read = None
                        if ident not in self._fits_results:
                            analysis.grants.discard(read)
        finally:
            with analysis.lock:
                analysis.grants.discard(grant)
            if self._active_fits is selection:
                self._active_fits = None

    def _drop_fits_result(self, ident):
        from .orbit_card import changing_card, release_focus

        result = self._fits_results.get(ident)
        if result is not None:
            label, button = result
            analysis = self.ui.analysis
            with analysis.lock:
                analysis.grants.discard(("fits_artifact_read", ident))
            self.ui.manuscript.clear_evidence(owner=label, read_access_lost=True)
            if label.get_text():
                label.set_text("")
            # A nested Stop can clear the text during map. The publishing
            # call will finish unlinking the widget after GTK returns.
            if getattr(label, "orbit_transition", False):
                return
            self._fits_results.pop(ident, None)
            for widget in (button, label):
                release_focus(self.ui.win, widget)
                if widget.get_parent() is self.fits_output:
                    with changing_card(widget):
                        self.fits_output.remove(widget)

    def _show_fits_result(self, selection, artifact):
        """Only the verified publication callback can supply an artifact for display."""
        from gi.repository import Pango
        from .orbit_card import changing_card

        analysis = self.ui.analysis
        ident, context = artifact.id, analysis.context
        receipt = json.loads(artifact.receipt_json)
        median = self.tr("Median pixel value", "Ortanca piksel değeri", "Median der Pixelwerte")
        counts = self.tr("Finite pixels: %d · Missing: %d", "Sonlu piksel: %d · Eksik: %d",
                         "Endliche Pixel: %d · Fehlend: %d") % (receipt["finite_pixels"], receipt["missing_pixels"])
        text = "\n".join((
            self.tr("Observed · FITS image", "Gözlem · FITS görüntüsü", "Beobachtung · FITS-Bild"),
            self._fits_source(selection), f"{median}: {receipt['median']} {receipt['unit']}", counts,
            f"Astropy {receipt['astropy_version']} · NumPy {receipt['numpy_version']}",
            self.tr("Job", "İş", "Auftrag") + ": " + artifact.task_id,
            self.tr("Artifact", "Çıktı", "Ergebnis-ID") + ": " + ident))
        label = self.Gtk.Label(xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR,
                               selectable=True, visible=False, margin_start=6, margin_end=6)
        button = self.Gtk.Button(label=self.tr("Review FITS measurement in Paper Studio",
            "FITS ölçümünü Makale Stüdyosu’nda incele", "FITS-Messung im Manuskriptstudio prüfen"))
        button.get_child().set_wrap(True)
        pinned = ref(artifact)
        previous = tuple(self._fits_results)
        self._fits_results[ident] = (label, button)

        def readable():
            displayed = self._fits_results.get(ident)
            return (displayed is not None and displayed[0] is label and self.ui.policy.mode == "LOCAL_ONLY"
                    and self.current("file") and analysis.authorized(context, "artifact_read", ident))

        def read_selected():
            if not readable():
                raise Hold("analysis_not_authorized")
            current = analysis.controller.get(ident)
            if current is not pinned():
                raise Hold("analysis_invalid_lineage")
            return current

        def review(_button):
            ui = self.ui
            if ui.busy or ui.closing or ui.owned_picker is not None or analysis.dialog is not None:
                return
            try:
                read_selected()
            except Hold:
                self._drop_fits_result(ident)
                return
            ui.manuscript.select_evidence(read_selected, read_selected, owner=label, read_allowed=readable,
                                          fits_image=True)
            ui.stack.set_visible_child_name("paper")
            ui.manuscript.source.grab_focus()

        button.connect("clicked", review)

        def check():
            if self._active_fits is not selection or not readable():
                raise Hold("analysis_not_authorized")

        def recheck_map(widget):
            if not analysis.authorized(context, "artifact_read", ident):
                widget.set_text("")

        label.connect("map", recheck_map)
        try:
            check()
            label.set_text(text)
            check()
            with changing_card(label):
                self.fits_output.append(label)
            check()
            with changing_card(label):
                label.set_visible(True)
            check()
            with changing_card(label):
                self.fits_output.append(button)
            check()
            for old in previous:
                self._drop_fits_result(old)
            check()
        except BaseException:
            self._drop_fits_result(ident)
            raise

    def _clear_first_result(self):
        self._first_result = None
        self.first_result_note.set_text("")
        self.first_result_note.set_visible(False)

    def _validate_pin(self, mark):
        def check():
            if (self.ui.closing or self.ui.policy.mode != "LOCAL_ONLY"
                    or self.folder is not mark.folder or self.live is not mark.live
                    or self.ui.cfg.get("profile") != self.profile_id
                    or not all(self.allowed(mark.live, scope) for scope in _SAVED_ORBIT_READ)):
                raise Hold("local_file_not_authorized")
        files.check_reviewed_entry(mark.folder, mark.entry, checkpoint=check)

    def _check_first_result(self):
        if self._first_result is None:
            return
        try:
            self._validate_pin(self._first_result)
        except Hold:
            self._clear_first_result()

    def _clear_comparison(self):
        self._comparison = None
        self.comparison_note.set_text("")
        self.comparison_note.set_visible(False)

    def _validate_pair(self, first, second):
        if self._sample_control is None or self._sample_control.pin is not second:
            raise Hold("file_selection_changed")
        self._validate_pin(first)
        self._validate_pin(second)

    def _check_comparison(self, *, show):
        pair = self._comparison
        if pair is None:
            return
        try:
            self._validate_pair(pair.first, pair.second)
            if show and self.comparison_note.get_text() != pair.text:
                self.comparison_note.set_text(pair.text)
                if self._comparison is pair:
                    self._validate_pair(pair.first, pair.second)
        except Hold:
            if self._comparison is pair:
                self._clear_comparison()

    def compare_saved_orbits(self, time):
        self._clear_comparison()
        self._check_first_result()
        first, control = self._first_result, self._sample_control
        if first is None or control is None or control.pin is None:
            return False
        second = control.pin
        if first.digest == second.digest or first.entry.identity[:2] == second.entry.identity[:2]:
            return False
        try:
            control.read_record()
        except Hold as exc:
            self._drop_saved_samples(read_access_lost=True, reason=str(exc))
            return False
        changed, profile = self._row_changed, self.profile_id
        self._clear_first_result()

        def read_pair(checkpoint):
            def check():
                if changed.is_set():
                    raise Hold("file_selection_changed")
                checkpoint()
            return tuple(read_saved_orbit(files.read_reviewed_bytes(pin.folder, pin.entry, checkpoint=check), pin.digest)
                         for pin in (first, second))

        async def run(epoch):
            records = await self.run_worker(epoch, profile, second.live, _SAVED_ORBIT_READ, read_pair)
            self.ui.session.check(epoch)
            self._validate_pair(first, second)
            text = self._comparison_text(time, (first, second), records)
            self._comparison = _Comparison(first, second, text)
            self.comparison_note.set_visible(True)
            self._check_comparison(show=self.comparison_note.get_mapped())

        self.ui.submit(run, kind="file_research", label=self.tr("Compare saved orbit results",
            "Kaydedilmiş yörünge sonuçlarını karşılaştır", "Gespeicherte Bahnergebnisse vergleichen"))
        return True

    def _comparison_text(self, time, pins, records):
        if (records[0].job_id, records[0].artifact_id) == (records[1].job_id, records[1].artifact_id):
            raise Hold(self.tr("Select two different saved runs.", "İki farklı kayıtlı çalıştırma seç.",
                               "Wähle zwei verschiedene gespeicherte Läufe."))
        lines = [self.tr("Second minus first", "İkinci eksi birinci", "Zweites minus erstes")
                 + f" · t = {time} · central-inertial-xy"]
        states = []
        for number, (pin, record) in enumerate(zip(pins, records), 1):
            samples = record.solution.samples
            for index, sample in enumerate(samples, 1):
                if Decimal(str(sample.time)) == time:
                    break
            else:
                raise Hold(self.tr("The requested time is not recorded in both files.",
                                   "İstenen zaman her iki dosyada da kayıtlı değil.",
                                   "Der angefragte Zeitpunkt ist nicht in beiden Dateien gespeichert."))
            states.append(sample.states)
            lines += [f"{number}. {pin.entry.name} · {index}/{len(samples)}",
                      self.tr("Recorded job / artifact", "Kayıtlı iş / çıktı", "Aufgezeichneter Auftrag / Ergebnis")
                      + f": {record.job_id} / {record.artifact_id}",
                      f"Model SHA-256: {record.solution.model.source_sha256}",
                      self.tr("File SHA-256", "Dosya SHA-256", "Datei-SHA-256") + ": " + pin.digest]
        lines.append(self.tr("Position: normalized length; velocity: normalized length/time.",
                             "Konum: normalize uzunluk; hız: normalize uzunluk/zaman.",
                             "Position: normierte Länge; Geschwindigkeit: normierte Länge/Zeit."))
        for body, (left, right) in enumerate(zip(*states), 1):
            dx, dy, dvx, dvy = (b - a for a, b in zip(left, right))
            dr, dv = math.hypot(dx, dy), math.hypot(dvx, dvy)
            if not math.isfinite(dr) or not math.isfinite(dv):
                raise Hold(self.tr("Difference outside float64 range.", "Fark float64 aralığı dışında.",
                                   "Differenz außerhalb des float64-Bereichs."))
            lines.append(self.tr("Body", "Cisim", "Körper") + f" {body}: Δx, Δy = {dx}, {dy}; ‖Δr‖ = {dr}"
                         + f"; Δvx, Δvy = {dvx}, {dvy}; ‖Δv‖ = {dv}")
        return "\n".join(lines)

    def refresh(self):
        ui = self.ui
        idle = not ui.busy and not ui.closing and ui.owned_picker is None
        idle = idle and (not hasattr(ui, "analysis") or ui.analysis.dialog is None)
        local = getattr(ui, "policy", None) is not None and ui.policy.mode == "LOCAL_ONLY"
        self.choose_button.set_sensitive(idle and local)
        self._check_first_result()
        self._check_comparison(show=self.comparison_note.get_mapped())
        if self.folder is not None and not self.current("folder"):
            self.reset()
        elif self.folder is not None and not self.current("file"):
            self._preview_scopes = ()
            self.preview.set_text("")
            self.search_result.set_text("")
        elif self._preview_scopes and (not local or not all(
                self.allowed(self.live, scope) for scope in self._preview_scopes)):
            self._preview_scopes = ()
            self.preview.set_text("")
        self.entries.set_sensitive(idle)
        self.close_button.set_sensitive(not ui.busy)
        ready = idle and local and self.current("file") and self.entries.get_active_id() is not None
        self.read_button.set_sensitive(ready)
        self.query.set_sensitive(ready)
        self.search_button.set_sensitive(ready and bool(self.query.get_text().strip()))
        readable = local and self.current("file") and ui.analysis._read_allowed(self.live, FITS_READ_SCOPES)
        self.fits_selector.set_sensitive(ready and readable)
        self.fits_review_button.set_sensitive(ready and readable and self._extension() is not None)
        if self._orbit_result is not None and (not local or not ui.analysis.authorized(
                ui.analysis.context, "artifact_read", self._orbit_result)):
            self._drop_orbit_result()
        if self._orbit_save is not None:
            self._orbit_save.set_sensitive(idle)
        if self._sample_control is not None:
            if self._preview_scopes != _SAVED_ORBIT_READ or ui.closing:
                self._drop_saved_samples(read_access_lost=not ui.closing)
            else:
                self._sample_control.scale.set_sensitive(idle)
                self._sample_control.playback.refresh()
                if self._sample_control.first_button is not None:
                    self._sample_control.first_button.set_sensitive(idle)
                self.sample_table_button.set_sensitive(idle)
                self.methods_button.set_sensitive(idle)
                if ui.manuscript.widget.get_mapped():
                    ui.manuscript.check_saved_result()
        if self._orbit_approval is not None:
            reserve, execute, review, epoch, _ = self._orbit_approval
            if (self._preview_scopes != ORBIT_READ_SCOPES or epoch != ui.session.epoch
                    or review.row_changed.is_set() or ui.closing):
                self._dismiss_orbit()
            else:
                reserve.set_sensitive(ready)
                execute.set_sensitive(ready and ui.analysis._read_allowed(self.live, ORBIT_RUN_SCOPES))
        pending = self._pending_fits
        if pending is not None and (not readable or ui.closing or pending[1] != ui.session.epoch):
            self.dismiss_fits_review(pending[0])
        for ident, (_, button) in tuple(self._fits_results.items()):
            if not readable or not ui.analysis.authorized(ui.analysis.context, "artifact_read", ident):
                self._drop_fits_result(ident)
            else:
                button.set_sensitive(idle)

    def bind(self, scope):
        ui = self.ui
        profile, stamp = ui.store.snapshot(ui.cfg["profile"])
        if profile.state != "active" or profile.based_on_mode != "LOCAL_ONLY":
            raise Hold("local_task_mode_denied")
        ui.require_tools(("filesystem_read", (scope,)), selected=True)
        live = ui.store.bind_live(profile.id)
        if live.stamp != stamp or not self.allowed(live, scope):
            raise Hold("profile_changed")
        return profile.id, live

    def choose(self):
        ui, Gtk = self.ui, self.Gtk
        if ui.busy or ui.closing:
            return
        try:
            self.bind("folder")
        except Hold as exc:
            ui.set_state("ready", str(exc))
            return
        dialog = Gtk.FileChooserNative.new(self.tr("Choose a local folder",
            "Yerel klasör seç", "Lokalen Ordner wählen"), ui.win,
            Gtk.FileChooserAction.SELECT_FOLDER, self.tr("Choose", "Seç", "Wählen"),
            self.tr("Cancel", "İptal", "Abbrechen"))
        def response(d, res):
            try:
                if res == Gtk.ResponseType.ACCEPT:
                    file = d.get_file()
                    self.start(file.get_path() if file else None)
            finally:
                d.destroy()
        return ui.show_owned_picker(dialog, response)

    async def run_worker(self, epoch, profile_id, live, scopes, work):
        # The worker never reads GTK or mutable UI state.
        stop = Event()
        def checkpoint():
            if stop.is_set():
                raise Hold("turn_cancelled")
            if not all(self.allowed(live, scope) for scope in scopes):
                raise Hold("local_file_not_authorized")
        def publish_check():
            self.ui.session.check(epoch)
            checkpoint()
            if (self.ui.closing or self.ui.cfg.get("profile") != profile_id
                    or not self.ui.store.is_current(profile_id, live.stamp)):
                raise Hold("profile_changed")
        publish_check()
        worker = asyncio.create_task(asyncio.to_thread(work, checkpoint))
        try:
            result = await asyncio.shield(worker)
        except asyncio.CancelledError:
            stop.set()
            await finish_owned(asyncio.gather(worker, return_exceptions=True))
            raise
        publish_check()
        return result

    def start(self, root):
        ui = self.ui
        if ui.busy or ui.closing:
            return
        self.reset()
        try:
            root = files.checked_root(root)
            profile_id, live = self.bind("folder")
        except Hold as exc:
            ui.set_state("ready", str(exc))
            return
        async def run(epoch):
            folder = await self.run_worker(epoch, profile_id, live, ("folder",),
                lambda checkpoint: files.list_dir(root, checkpoint=checkpoint))
            self.folder, self.profile_id, self.live = folder, profile_id, live
            rows = []
            for index, entry in enumerate(folder.entries):
                rows.append(entry.name + ("/" if entry.directory else " · %d bytes" % entry.size))
                if not entry.directory:
                    self.entries.append(str(index), entry.name)
            self.listing.set_text("\n".join(rows))
            note = self.tr("Local folder · %d entries · not sent to a model",
                "Yerel klasör · %d girdi · modele gönderilmedi",
                "Lokaler Ordner · %d Einträge · nicht an ein Modell gesendet") % len(rows)
            if folder.limited:
                note += " · " + self.tr("Listing limit reached", "Listeleme sınırı", "Listengrenze erreicht")
            self.note.set_text(note)
            self.panel.set_visible(True)
        ui.submit(run, kind="file_research", label=self.tr("List local folder",
            "Yerel klasörü listele", "Lokalen Ordner auflisten"))

    def read(self, *, kind="text", expected_sha256=None):
        ui = self.ui
        if ui.busy or ui.closing:
            return False
        folder, changed = self.folder, self._row_changed
        token = self.entries.get_active_id()
        scopes = {"text": _FILE_READ, "orbit_model": ORBIT_READ_SCOPES, "saved_orbit": _SAVED_ORBIT_READ}[kind]
        self._dismiss_orbit()
        self._drop_orbit_result()
        self._preview_scopes = ()
        self.preview.set_text("")
        try:
            if expected_sha256 is not None and not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
                raise Hold(self.tr("Enter a 64-digit hexadecimal SHA-256.", "64 onaltılık basamaklı SHA-256 girin.",
                                   "Einen SHA-256-Wert mit 64 Hexadezimalstellen eingeben."))
            if changed.is_set() or self.folder is not folder:
                raise Hold("file_selection_changed")
            if token is None or not self.current("file"):
                raise Hold("local_file_not_authorized")
            entry = folder.entries[int(token)]
            if entry.directory:
                raise Hold("file_not_found")
            profile_id, live = self.bind("file")
            if profile_id != self.profile_id or live.stamp != self.live.stamp:
                raise Hold("profile_changed")
            if not all(self.allowed(live, scope) for scope in scopes):
                raise Hold("local_file_not_authorized")
        except (Hold, ValueError, IndexError) as exc:
            ui.set_state("ready", str(exc) if isinstance(exc, Hold) else "file_not_found")
            return False

        def read_selected(checkpoint):
            def check_row():
                if changed.is_set():
                    raise Hold("file_selection_changed")
                checkpoint()
            if kind == "text":
                return files.preview(folder.root, entry.name, expected_root=folder.identity,
                                     expected_entry=entry.identity, checkpoint=check_row)
            data = files.read_reviewed_bytes(folder, entry, checkpoint=check_row)
            if kind == "saved_orbit":
                return read_saved_orbit(data, expected_sha256)
            result = OrbitReview(folder, entry, parse_model(data), changed)
            files.check_reviewed_entry(folder, entry, checkpoint=check_row)
            return result

        async def run(epoch):
            try:
                result = await self.run_worker(epoch, profile_id, live, scopes, read_selected)
            except PayloadChecksumMismatch:
                raise Hold("orbit_payload_checksum_mismatch") from None
            except Hold as exc:
                if str(exc) == "orbit_file_digest_mismatch":
                    raise Hold(self.tr("File does not match the supplied SHA-256.",
                                       "Dosya, verilen SHA-256 ile eşleşmiyor.",
                                       "Die Datei stimmt nicht mit dem angegebenen SHA-256 überein.")) from None
                if str(exc) == "orbit_invalid_record":
                    raise Hold(self.tr("Invalid or inconsistent saved orbit result.",
                                       "Kaydedilmiş yörünge sonucu geçersiz veya tutarsız.",
                                       "Ungültiges oder inkonsistentes gespeichertes Bahnergebnis.")) from None
                if str(exc) != "orbit_invalid_model":
                    raise
                raise Hold(self.tr("Invalid orbit model. Required JSON fields",
                                   "Geçersiz yörünge modeli. Gerekli JSON alanları",
                                   "Ungültiges Bahnmodell. Erforderliche JSON-Felder")
                           + ": model=fixed-central-mass, frame=central-inertial-xy, units=normalized, "
                           "mu, epoch, end_time, states=[[x,y,vx,vy],[x,y,vx,vy]].") from None
            if changed.is_set() or self.folder is not folder or self.entries.get_active_id() != token:
                raise Hold("file_selection_changed")
            if kind == "saved_orbit":
                # The name can be replaced while the parsed result awaits UI delivery.
                def check_reopen():
                    if changed.is_set() or self.folder is not folder or self.entries.get_active_id() != token:
                        raise Hold("file_selection_changed")
                    if (ui.closing or ui.policy.mode != "LOCAL_ONLY" or ui.cfg.get("profile") != profile_id
                            or not all(self.allowed(live, scope) for scope in scopes)):
                        raise Hold("local_file_not_authorized")
                ui.session.check(epoch)
                files.check_reviewed_entry(folder, entry, checkpoint=check_reopen)
            self._preview_scopes = scopes
            if kind == "saved_orbit":
                self._show_saved_samples(folder, entry, result, expected_sha256 is not None, check_reopen)
            elif kind == "orbit_model":
                heading = self.tr("Reviewed: two noninteracting test particles. Proposed local solver settings:",
                                  "Gözden geçirildi: etkileşmeyen iki test parçacığı. Önerilen yerel çözücü ayarları:",
                                  "Geprüft: zwei nicht wechselwirkende Testteilchen. Vorgesehene lokale Solver-Einstellungen:")
                self.preview.set_text("\n".join((heading, entry.name, result.model.summary(), result.settings.summary())))
                if not changed.is_set() and self._preview_scopes == scopes and ui.session.epoch == epoch:
                    self._offer_orbit_actions(result, epoch, live.stamp)
            else:
                self.preview.set_text(result)
            self.refresh()
        if kind == "saved_orbit":
            label = self.tr("Reopen saved simulation", "Kaydedilmiş simülasyonu yeniden aç", "Gespeicherte Simulation öffnen")
        elif kind == "orbit_model":
            label = self.tr("Review orbit inputs", "Yörünge girdilerini gözden geçir", "Bahndaten prüfen")
        else:
            label = self.tr("Preview local text file", "Yerel metin dosyasını önizle", "Lokale Textdatei ansehen")
        ui.submit(run, kind="file_research", label=label)
        return True

    def _drop_saved_samples(self, *, read_access_lost=False, during_map=False, reason=None):
        self._cancel_explanation_reveal()
        if self._comparison is not None:
            self._clear_comparison()
        control, self._sample_control = self._sample_control, None
        if control is not None:
            control.message_label.set_mnemonic_widget(None)
            control.playback.close()
            control.scale.disconnect(control.handler)
            control.picture.disconnect(control.map_handler)
            control.picture.set_paintable(None)
            control.picture.set_alternative_text("")
            control.legend.set_text("")
            self.sample_table_button.set_visible(False)
            self.methods_button.set_visible(False)
            self.ui.manuscript.clear_evidence(owner=control.scale, read_access_lost=read_access_lost, reason=reason)
            self.preview_scroll.set_min_content_height(48)
            self._preview_scopes = ()
            self.preview.set_text("")

            def remove_box():
                if control.box.get_parent() is self.orbit_controls:
                    self.orbit_controls.remove(control.box)
                return False

            if during_map:
                # GTK is mapping this descendant. Retire the data immediately;
                # unlink only this old box after the native traversal returns.
                from gi.repository import GLib
                control.box.set_sensitive(False)
                GLib.idle_add(remove_box, priority=GLib.PRIORITY_HIGH)
            else:
                remove_box()

    def explain_saved_sample(self):
        control = self._sample_control
        if control is None:
            raise Hold(self.tr("Reopen a saved orbit result and select a sample first.",
                               "Önce kaydedilmiş bir yörünge sonucunu yeniden açıp bir örnek seçin.",
                               "Zuerst ein gespeichertes Bahnergebnis öffnen und eine Stützstelle auswählen."))
        control.playback.pause()
        return control.explain()

    def _cancel_explanation_reveal(self):
        pending, self._explanation_reveal = self._explanation_reveal, None
        if pending is not None:
            clock, handler = pending
            clock.disconnect(handler)

    def _reveal_explanation(self, control, index, text):
        from gi.repository import Gdk, Pango

        label = self.preview
        # A reentrant label notification may already have queued a newer publication.
        if not label.get_mapped() or self._explanation_reveal is not None:
            return
        inner = self.preview_scroll.get_child()
        outer = self.preview_scroll.get_ancestor(self.Gtk.Viewport)
        if outer is None:
            return

        def current():
            if (self._explanation_reveal != pending or self._sample_control is not control
                    or int(control.scale.get_value()) != index + 1 or label.get_text() != text):
                return False
            # The original reopen checks the directory entry and its live grant without reading the payload.
            control.read_record()
            return True

        def after_paint(_clock):
            try:
                if not current():
                    return
                layout = label.get_layout()
                if layout.get_text() != text:
                    return
                # The name precedes the summary and can itself contain newlines. Use the published paragraphs.
                distance = text.rindex("\n" + self.tr(*_SEPARATION) + ": ")
                first = text.rindex("\n" + self.tr(*_INTERPRETATION) + " ·", 0, distance) + 1
                last = text.index("\n", distance + 1) - 1
                start = layout.index_to_pos(len(text[:first].encode()))
                end = layout.index_to_pos(len(text[:last].encode()))
                _, offset = label.get_layout_offsets()
                top = offset + start.y / Pango.SCALE
                bottom = offset + (end.y + end.height) / Pango.SCALE
                inner_scroll = inner.get_vadjustment()
                inner_scroll.clamp_page(top, min(bottom, top + inner_scroll.get_page_size()))
                if current():  # An adjustment listener can select a different row or revoke access.
                    _, origin = inner.translate_coordinates(outer.get_child(), 0, 0)
                    offset = origin - inner_scroll.get_value()
                    outer_scroll = outer.get_vadjustment()
                    height = min(bottom - top, inner_scroll.get_page_size(), outer_scroll.get_page_size())
                    page_top = offset + top
                    outer_scroll.clamp_page(page_top, page_top + height)
                    if current():  # Keep the focused composer inside the same page when it fits.
                        composer = self.ui.entry
                        focus = self.ui.win.get_focus()
                        if focus is composer or focus is composer.get_delegate():
                            placed = composer.translate_coordinates(outer.get_child(), 0, 0)
                            if placed is not None:
                                page = outer_scroll.get_page_size()
                                # The answer's first line may never leave the visible page.
                                limit = min(page_top, max(outer_scroll.get_upper() - page, 0.0))
                                needed = placed[1] + composer.get_height() - page + 4
                                if outer_scroll.get_value() < needed <= limit:
                                    outer_scroll.clamp_page(needed, needed + page)
            except Hold as exc:
                if self._sample_control is control:
                    self._drop_saved_samples(read_access_lost=True, reason=str(exc))
                    self.ui.set_state("ready", str(exc))
            finally:
                if self._explanation_reveal == pending:
                    self._cancel_explanation_reveal()

        # Text wrapping and both scroll ranges are allocated by the next paint.
        clock = label.get_frame_clock()
        pending = self._explanation_reveal = (clock, clock.connect_after("after-paint", after_paint))
        clock.request_phase(Gdk.FrameClockPhase.AFTER_PAINT)

    def review_saved_methods(self, *, preview_at_cursor=False):
        return self.review_saved_for_paper(sample_table=False, preview_at_cursor=preview_at_cursor)

    def review_saved_for_paper(self, *, sample_table, preview_at_cursor=False):
        ui, control = self.ui, self._sample_control
        if preview_at_cursor and control is None:
            if sample_table:
                raise Hold(self.tr("Reopen a saved orbit result and select a sample to preview its table.",
                                   "Tablosunu önizlemek için kaydedilmiş bir yörünge sonucunu yeniden açıp bir örnek seçin.",
                                   "Für die Tabellenvorschau ein gespeichertes Bahnergebnis öffnen und eine Stützstelle auswählen."))
            raise Hold(self.tr("Reopen a saved simulation to preview its Methods.",
                               "Yöntemleri önizlemek için kaydedilmiş bir simülasyonu yeniden açın.",
                               "Für die Methodenvorschau eine gespeicherte Simulation erneut öffnen."))
        if control is None or ui.busy or ui.closing or ui.owned_picker is not None or ui.analysis.dialog is not None:
            return
        number = int(control.scale.get_value()) if sample_table else None
        control.playback.pause()

        def read_selected():
            record = control.read_record()
            if number is not None and number != int(control.scale.get_value()):
                raise Hold("file_selection_changed")
            return record

        try:
            read_selected()
        except Hold as exc:
            if self._sample_control is control:
                self._drop_saved_samples(read_access_lost=True, reason=str(exc))
            ui.set_state("ready", str(exc))
            return
        # The same reader checks the row, the file identity and the live grant
        # before and after the editor publishes a proposal. It never rereads bytes.
        ui.manuscript.select_evidence(read_selected, read_selected, owner=control.scale, sample_number=number,
            file_check=control.file_check, preview_at_cursor=preview_at_cursor,
            read_allowed=lambda: self.current("file") and all(self.allowed(self.live, scope) for scope in _SAVED_ORBIT_READ))
        ui.stack.set_visible_child_name("paper")
        ui.manuscript.source.grab_focus()
        return True

    def _show_saved_samples(self, folder, entry, record, matched, check):
        Gtk = self.Gtk
        if matched:
            file_check = self.tr("File matches the supplied SHA-256.", "Dosya, verilen SHA-256 ile eşleşiyor.",
                                 "Datei stimmt mit dem angegebenen SHA-256 überein.")
        else:
            file_check = self.tr("Payload checksum verified. Producer and IDs as recorded; no reference digest supplied.",
                                 "İçerik sağlama toplamı doğrulandı. Üretici ve kimlikler dosyadan; referans özeti verilmedi.",
                                 "Inhaltsprüfsumme verifiziert. Erzeuger und IDs laut Datei; kein Vergleichswert angegeben.")
        count = len(record.solution.samples)
        plot = SavedOrbitPlot(record.solution.samples)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        picture = Gtk.Picture(hexpand=True)
        # A shrinkable picture in the scrolled chat otherwise accepts zero height.
        picture.set_size_request(-1, 240)
        picture.set_content_fit(Gtk.ContentFit.CONTAIN)
        legend = Gtk.Label(xalign=0, wrap=True)
        axes = self.tr("Normalized position: x right, y up, equal scale. Body 1: solid line and circle. "
                       "Body 2: dashed line and square.",
                       "Normalize konum: x sağa, y yukarı; ölçekler eşit. Cisim 1: düz çizgi ve daire. "
                       "Cisim 2: kesikli çizgi ve kare.",
                       "Normierte Position: x nach rechts, y nach oben, gleicher Maßstab. Körper 1: durchgezogene "
                       "Linie und Kreis. Körper 2: gestrichelte Linie und Quadrat.")
        box.append(picture)
        box.append(legend)
        message_label = Gtk.Label(xalign=0, wrap=True, use_underline=True, label=self.tr(
            "Focus the _message field (Alt+M)", "_Mesaj alanına git (Alt+M)", "Zum _Nachrichtenfeld (Alt+N)"))
        message_label.set_mnemonic_widget(self.ui.entry)
        box.append(message_label)
        caption = self.tr("_Sample", "_Örnek", "_Stützstelle")
        shortcut = self.tr("Space: play/pause", "Boşluk: oynat/duraklat", "Leertaste: Wiedergabe/Pause")
        label = Gtk.Label(xalign=0, wrap=True, use_underline=True, label=f"{caption} (1–{count}) · {shortcut}")
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, count, 1)
        scale.set_digits(0)
        scale.set_round_digits(0)
        scale.set_draw_value(True)
        scale.set_value(count)  # Keep the endpoint selected when first reopening.
        label.set_mnemonic_widget(scale)
        box.append(label)
        box.append(scale)

        def reveal_on_key_step(widget, _direction):
            # A newly reopened result may finish laying out after GTK scrolled
            # to the mnemonic. Keep the entire focused range visible on a step.
            viewport = widget.get_ancestor(Gtk.Viewport)
            if viewport is not None and widget.is_focus():
                ok, bounds = widget.compute_bounds(viewport.get_child())
                if ok:
                    viewport.get_vadjustment().clamp_page(bounds.get_y(), bounds.get_y() + bounds.get_height())

        scale.connect_after("move-slider", reveal_on_key_step)
        playback = _SamplePlayback(self, scale)
        box.append(playback.row)

        def read_record():
            if self._sample_control is None or self._sample_control.scale is not scale:
                raise Hold("file_selection_changed")
            files.check_reviewed_entry(folder, entry, checkpoint=check)
            return record

        def mark_first():
            ui, current = self.ui, self._sample_control
            if (current is None or current.scale is not scale or ui.busy or ui.closing
                    or ui.owned_picker is not None or ui.analysis.dialog is not None):
                return
            try:
                read_record()
            except Hold as exc:
                self._drop_saved_samples(read_access_lost=True, reason=str(exc))
                self._check_first_result()
                ui.set_state("ready", str(exc))
                return
            # The mark survives a row switch. It owns neither the playback control nor its samples.
            self._clear_comparison()
            mark = self._first_result = current.pin
            self.first_result_note.set_text(self.tr("First result: %s", "İlk sonuç: %s", "Erstes Ergebnis: %s") % entry.name)
            if self._first_result is mark:
                self.first_result_note.set_visible(True)
                self._check_first_result()

        first_button = None
        if matched:
            first_button = self.ui.button(box, self.tr("Use as first result", "İlk sonuç olarak seç",
                                                      "Als erstes Ergebnis auswählen"), mark_first)

        def recheck_map(widget):
            try:
                read_record()
            except Hold as exc:
                current = self._sample_control
                if current is not None and current.picture is widget:
                    self._drop_saved_samples(read_access_lost=True, during_map=True, reason=str(exc))

        map_handler = picture.connect("map", recheck_map)

        def select(widget, *, explain=False):
            current = self._sample_control
            if current is None or current.scale is not widget:
                return False
            self._cancel_explanation_reveal()
            index = int(widget.get_value()) - 1
            try:
                read_record()
                self.ui.manuscript.saved_sample_changed(widget, index + 1)
                text = self._saved_orbit_text(entry.name, record, file_check, index, explain=explain)
                if not explain:
                    try:
                        texture = self.ui.analysis._texture(plot.svg(index))
                    except Hold:  # Keep the numerical readback usable without the SVG loader.
                        texture = None
                    description = axes + f"\nt = {record.solution.samples[index].time} · {index + 1}/{count}"
                    alternative = f"{description}\n{record.job_id} · {record.artifact_id} · SHA-256: {record.file_sha256}"
                    read_record()
                if self._sample_control is not current or index != int(widget.get_value()) - 1:
                    return False
                # Publish one sample before GTK notifications can select another.
                with picture.freeze_notify(), legend.freeze_notify(), self.preview.freeze_notify():
                    if not explain:
                        picture.set_paintable(texture)
                        picture.set_alternative_text(alternative if texture is not None else "")
                        legend.set_text(description if texture is not None else self.tr(
                            "Plot unavailable. Positions are listed above.", "Grafik kullanılamıyor. Konumlar yukarıda.",
                            "Grafik nicht verfügbar. Die Positionen stehen oben."))
                    self.preview.set_text(text)
                if self._sample_control is not current or index != int(widget.get_value()) - 1:
                    return False
                read_record()
                if explain:
                    if self.preview.get_text() != text:
                        return False
                    self._reveal_explanation(current, index, text)
            except Hold as exc:
                if self._sample_control is current:
                    self._drop_saved_samples(read_access_lost=True, reason=str(exc))
                    self.ui.set_state("ready", str(exc))
                return False
            return True

        control = self._sample_control = _SampleControl(
            scale, box, picture, legend, message_label, scale.connect("value-changed", select), map_handler, playback,
            lambda: select(scale, explain=True), read_record, file_check, first_button,
            _OrbitPin(folder, entry, record.file_sha256, self.live) if matched else None)
        self.preview_scroll.set_min_content_height(self.preview_scroll.get_max_content_height())
        self.orbit_controls.append(box)
        if self._sample_control is control and select(scale):
            self.sample_table_button.set_visible(True)
            self.methods_button.set_visible(True)

    def _saved_orbit_text(self, name, record, file_check, index, *, explain=False):
        solution = record.solution
        lines = [self.tr("Saved simulation · read from file", "Kaydedilmiş simülasyon · dosyadan okundu",
                         "Gespeicherte Simulation · aus Datei gelesen"), name, file_check,
                 self.tr("Sample", "Örnek", "Stützstelle") + f" {index + 1}/{len(solution.samples)} · central-inertial-xy · "
                 + self.tr("normalized units", "normalize birimler", "normierte Einheiten")]
        sample = solution.samples[index]
        body = self.tr("Body", "Cisim", "Körper")
        if explain:
            lines += [self.tr(*_INTERPRETATION) + f" · t = {sample.time}",
                      self.tr("Radius is distance from the fixed center in normalized length units. "
                              "Speed is the magnitude of velocity in normalized length per normalized time.",
                              "Yarıçap, sabit merkeze normalize uzunluk birimiyle uzaklıktır. "
                              "Sürat, normalize uzunluk/zaman birimiyle hız vektörünün büyüklüğüdür.",
                              "Der Radius ist der Abstand zum festen Zentrum in normierten Längeneinheiten. "
                              "Das Tempo ist der Betrag der Geschwindigkeit in normierter Länge pro normierter Zeit.")]

            def magnitude(a, b):
                value = math.hypot(a, b)
                return str(value) if math.isfinite(value) else self.tr(
                    "outside float64 range", "float64 aralığı dışında", "außerhalb des float64-Bereichs")

            first, second = sample.states
            distance = magnitude(first[0] - second[0], first[1] - second[1])
            label = self.tr(*_SEPARATION)
            lines.append(f"{label}: {distance}")
            radius = self.tr("radius", "yarıçap", "Radius")
            speed = self.tr("speed", "sürat", "Tempo")
            for i, (x, y, vx, vy) in enumerate(sample.states, 1):
                lines.append(f"{body} {i}: {radius} = {magnitude(x, y)} · {speed} = {magnitude(vx, vy)}")
        for i, state in enumerate(sample.states, 1):
            lines.append(f"t = {sample.time} · {body} {i} (x, y, vx, vy): " + ", ".join(map(str, state)))
        lines += [self.tr("File SHA-256", "Dosya SHA-256", "Datei-SHA-256") + ": " + record.file_sha256,
                 self.tr("Job", "İş", "Auftrag") + ": " + record.job_id,
                 self.tr("Artifact", "Çıktı", "Ergebnis-ID") + ": " + record.artifact_id,
                 self.tr("Recorded inputs", "Kaydedilmiş girdiler", "Aufgezeichnete Eingaben"),
                 solution.model.summary(), solution.settings.summary(),
                 f"SciPy {solution.scipy_version} · NumPy {solution.numpy_version} · N = {len(solution.samples)}",
                  f"RHS = {sum(solution.rhs_evaluations)} · max ‖Δr‖₂ = {solution.max_position_difference:.9g}"]
        if not explain:
            command = self.tr(*local_actions.COMMANDS["explain_orbit_sample"])
            lines.append(self.tr("For radius, speed and the distance between the bodies, type:",
                                 "Yarıçap, sürat ve cisimler arası uzaklık için şunu yazın:",
                                 "Für Radius, Tempo und den Abstand zwischen den Körpern eingeben:") + " " + command)
        return "\n".join(lines)

    def _dismiss_orbit(self):
        pending, self._orbit_approval = self._orbit_approval, None
        if pending is not None:
            for button in pending[:2]:
                if button.get_parent() is self.orbit_controls:
                    self.orbit_controls.remove(button)

    def _offer_orbit_actions(self, review, epoch, stamp):
        reserve = self.Gtk.Button(label=self.tr(
            "Verify and reserve once · no simulation", "Doğrula ve bir kez ayır · simülasyon yok",
            "Einmal prüfen und reservieren · keine Simulation"))
        execute = self.Gtk.Button(label=self.tr("Approve and run this simulation once",
            "Bu simülasyonu onayla ve bir kez çalıştır", "Diese Simulation genehmigen und einmal ausführen"))
        pending = self._orbit_approval = (reserve, execute, review, epoch, stamp)
        for button in (reserve, execute):
            if self._orbit_approval is pending:
                button.connect("clicked", self._accept_orbit)
                self.orbit_controls.append(button)

    def _accept_orbit(self, button):
        ui, pending = self.ui, self._orbit_approval
        if (pending is None or button not in pending[:2] or ui.busy or ui.closing
                or ui.owned_picker is not None or ui.analysis.dialog is not None):
            return
        _, execute, review, reviewed_epoch, stamp = pending
        run_solver = button is execute
        scopes = ORBIT_RUN_SCOPES if run_solver else ORBIT_READ_SCOPES
        self._dismiss_orbit()  # Consume before removing the widget can reenter GTK.
        if review.row_changed.is_set() or reviewed_epoch != ui.session.epoch:
            return

        async def run(epoch):
            if epoch != reviewed_epoch + 1 or review.row_changed.is_set() or self.folder is not review.folder:
                raise Hold("file_selection_changed")
            profile_id, live = self.bind("file")
            analysis = ui.analysis
            context = analysis._activate(scopes)
            if profile_id != context.profile_id or live.stamp != stamp or analysis.live_policy.stamp != stamp:
                raise Hold("profile_changed")
            grant = ("run_orbit" if run_solver else "reserve_orbit", review)
            with analysis.lock:
                analysis.grants.add(grant)
            try:
                if run_solver:
                    await self._execute_orbit(epoch, context, review)
                    return
                ident = await self.run_worker(epoch, profile_id, live, ORBIT_READ_SCOPES,
                    lambda check: analysis.controller.reserve_orbit(review, checkpoint=check))
                if review.row_changed.is_set() or self._preview_scopes != ORBIT_READ_SCOPES:
                    raise Hold("file_selection_changed")
                analysis._matches(context, ORBIT_READ_SCOPES)
                released = self.tr("Released reservation", "Serbest bırakılan rezervasyon", "Freigegebene Reservierung")
                self.preview.set_text(f"{self.preview.get_text()}\n{released}: {ident}")
                ui.turn_outcome = self.tr("Reservation released. No simulation ran.", "Rezervasyon serbest bırakıldı. Simülasyon çalıştırılmadı.",
                                          "Reservierung freigegeben. Keine Simulation ausgeführt.")
            finally:
                with analysis.lock:
                    analysis.grants.discard(grant)
        ui.submit(run, kind="file_research", label=button.get_label())

    def _drop_orbit_result(self):
        self._drop_saved_samples()
        ident, self._orbit_result = self._orbit_result, None
        button, self._orbit_save = self._orbit_save, None
        if button is not None and button.get_parent() is self.orbit_controls:
            self.orbit_controls.remove(button)
        if ident is not None:
            analysis = self.ui.analysis
            with analysis.lock:
                analysis.grants.discard(("orbit_artifact_read", ident))
            self._preview_scopes = ()
            self.preview.set_text("")

    def orbit_saved(self, ident, digest):
        if self._orbit_result == ident:
            line = self.tr("Saved file SHA-256", "Kaydedilen dosyanın SHA-256 değeri", "SHA-256 der gespeicherten Datei")
            hint = self.tr(
                "Copy the command below. Use “%s” to open the folder where you saved the file. "
                "This clears the current folder results from view. Select the saved file, then enter the command:",
                "Aşağıdaki komutu kopyalayın. “%s” ile dosyayı kaydettiğiniz klasörü açın. "
                "Mevcut klasörün sonuçları ekrandan kaldırılır. Kaydedilen dosyayı seçip komutu girin:",
                "Den folgenden Befehl kopieren. Über „%s“ den Ordner öffnen, in dem die Datei gespeichert wurde. "
                "Dabei werden die bisherigen Ordnerergebnisse ausgeblendet. Die gespeicherte Datei wählen "
                "und den Befehl eingeben:") % self.choose_button.get_label()
            command = self.tr(*local_actions.COMMANDS["reopen_orbit_result"])
            line = f"\n{line}: {digest}\n{hint}\n{command} SHA-256: {digest}"
            text = self.preview.get_text()
            if not text.endswith(line):
                self.preview.set_text(text + line)

    async def _execute_orbit(self, epoch, context, review):
        ui, analysis = self.ui, self.ui.analysis
        controller = analysis.controller
        with controller.selected_orbit_job(review) as job, controller.observe_reserved_job(job) as obs:
            ident = await analysis._dispatch_job(job, obs)
            ui.session.check(epoch)
            analysis._matches(context, ORBIT_RUN_SCOPES)
            if ui.closing or review.row_changed.is_set() or self.folder is not review.folder:
                raise Hold("file_selection_changed")
            obs.check_id(ident)
            read = ("orbit_artifact_read", ident)
            with analysis.lock:
                analysis._pending_result_read = read
                analysis.grants.add(read)
            try:
                artifact = controller.get(ident)
                controller.check_publication(job, artifact)
                solution = artifact.solution
                last = solution.samples[-1]
                lines = [self.preview.get_text(), self.tr("Simulated · normalized orbits",
                    "Simülasyon · normalize yörüngeler", "Simuliert · normierte Bahnen"),
                    f"{solution.settings.method} · SciPy {solution.scipy_version} · NumPy {solution.numpy_version}",
                    f"t = {last.time} · N = {len(solution.samples)} · RHS = {sum(solution.rhs_evaluations)}",
                    f"max ‖Δr‖₂ = {solution.max_position_difference:.9g}"]
                for i, state in enumerate(last.states, 1):
                    lines.append(f"{i} (x, y, vx, vy): " + ", ".join(f"{v:.12g}" for v in state))
                lines.append(self.tr("Job", "İş", "Auftrag") + ": " + artifact.task_id)
                lines.append(self.tr("Artifact", "Çıktı", "Ergebnis-ID") + ": " + ident)
                self._orbit_result, self._preview_scopes = ident, ORBIT_RUN_SCOPES
                self.preview.set_text("\n".join(lines))
                ui.session.check(epoch)
                controller.check_publication(job, artifact)
                button = self.Gtk.Button(label=self.tr("Save this simulation…", "Bu simülasyonu kaydet…",
                                                       "Diese Simulation speichern…"))
                def save(clicked):
                    if clicked is self._orbit_save and ident == self._orbit_result:
                        analysis.choose_export(orbit_id=ident)
                button.connect("clicked", save)
                self._orbit_save = button
                self.orbit_controls.append(button)
                ui.session.check(epoch)
                controller.check_publication(job, artifact)
            except BaseException:
                if self._orbit_result == ident:
                    self._drop_orbit_result()
                raise
            finally:
                with analysis.lock:
                    if analysis._pending_result_read == read:
                        analysis._pending_result_read = None
                    if self._orbit_result != ident:
                        analysis.grants.discard(read)

    def search(self):
        ui = self.ui
        if ui.busy or ui.closing or ui.owned_picker is not None or ui.analysis.dialog is not None:
            return
        token = self.entries.get_active_id()
        self.search_result.set_text("")
        try:
            query = files.checked_query(self.query.get_text())
            if token is None or not self.current("file"):
                raise Hold("local_file_not_authorized")
            folder = self.folder
            entry = folder.entries[int(token)]
            if entry.directory:
                raise Hold("file_not_found")
            profile_id, live = self.bind("file")
            if profile_id != self.profile_id or live.stamp != self.live.stamp:
                raise Hold("profile_changed")
        except (Hold, ValueError, IndexError) as exc:
            ui.set_state("ready", str(exc) if isinstance(exc, Hold) else "file_not_found")
            return
        async def run(epoch):
            result = await self.run_worker(epoch, profile_id, live, ("folder", "file"),
                lambda checkpoint: files.search_text(folder.root, entry.name, query,
                    expected_root=folder.identity, expected_entry=entry.identity,
                    checkpoint=checkpoint))
            if (self.folder is not folder or self.entries.get_active_id() != token
                    or self.query.get_text().strip() != query):
                raise Hold("file_selection_changed")
            header = self.tr("%d matching lines · %d shown",
                "%d eşleşen satır · %d gösteriliyor",
                "%d passende Zeilen · %d angezeigt") % (result.matching_lines, len(result.matches))
            self.search_result.set_text("\n".join([header] + [
                "%d: %s" % (m.line, m.snippet) for m in result.matches]))
        ui.submit(run, kind="file_research", label=self.tr("Search selected text file",
            "Seçilen metin dosyasında ara", "Gewählte Textdatei durchsuchen"))
