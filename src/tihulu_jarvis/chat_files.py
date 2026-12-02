# SPDX-License-Identifier: AGPL-3.0-only
"""Read-only chat file results, never model messages or conversation history."""
import asyncio
import hashlib
from threading import Event

from . import files, profiles
from .analysis_controller import FitsSelection
from .analysis_ui import FITS_READ_SCOPES
from .owned_wait import finish_owned
from .voice.m1 import Hold


class ChatFiles:
    def __init__(self, ui, tools, parent, Gtk, tr):
        self.ui, self.Gtk, self.tr = ui, Gtk, tr
        self.folder = self.live = self.profile_id = None
        self.previewed = False
        self._fits_invalidated = Event()
        self._pending_fits = self._active_fits = None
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
        self.read_button = ui.button(self.panel, tr("Preview selected text file",
            "Seçilen metin dosyasını önizle", "Ausgewählte Textdatei ansehen"), self.read)
        self.preview = Gtk.Label(xalign=0, wrap=True, selectable=True)
        preview_scroll = Gtk.ScrolledWindow()
        preview_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        preview_scroll.set_min_content_height(48)
        preview_scroll.set_max_content_height(180)
        preview_scroll.set_propagate_natural_height(True)
        preview_scroll.set_child(self.preview)
        self.panel.append(preview_scroll)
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
        self._invalidate_fits()
        self.folder = self.live = self.profile_id = None
        self.previewed = False
        self.note.set_text("")
        self.listing.set_text("")
        self.entries.remove_all()
        self.preview.set_text("")
        self.search_result.set_text("")
        self.query.set_text("")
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
        self._invalidate_fits()
        self.previewed = False
        self.preview.set_text("")
        self.search_result.set_text("")
        self.query.set_text("")
        self.refresh()

    def query_changed(self):
        self.search_result.set_text("")
        self.refresh()

    def _invalidate_fits(self):
        self._fits_invalidated.set()
        self._fits_invalidated = Event()
        self._pending_fits = None
        if self._active_fits is not None:
            analysis = self.ui.analysis
            with analysis.lock:
                analysis.grants.discard(("selected_fits_analysis", self._active_fits))
            self._active_fits = None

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
        self._invalidate_fits()
        invalidated = self._fits_invalidated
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

    def confirm_fits_review(self, selection, publish):
        """Consume a live confirmation before submit creates the next desktop epoch."""
        pending = self._pending_fits
        if self.ui.busy or pending is None or pending[0] is not selection:
            raise Hold("file_selection_changed")
        self._pending_fits = None
        _, review_epoch, stamp = pending
        folder, entry, live = self._fits_row(review_epoch)
        if stamp != live.stamp or selection.folder is not folder or selection.entry is not entry:
            raise Hold("file_selection_changed")
        invalidated = self._fits_invalidated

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
                    analysis.grants.add(read)
                try:
                    artifact = controller.get(ident)
                    controller.check_publication(job, artifact)
                    publish(artifact)
                finally:
                    with analysis.lock:
                        analysis.grants.discard(read)
        finally:
            with analysis.lock:
                analysis.grants.discard(grant)
            if self._active_fits is selection:
                self._active_fits = None

    def refresh(self):
        ui = self.ui
        idle = not ui.busy and not ui.closing and ui.owned_picker is None
        idle = idle and (not hasattr(ui, "analysis") or ui.analysis.dialog is None)
        local = getattr(ui, "policy", None) is not None and ui.policy.mode == "LOCAL_ONLY"
        self.choose_button.set_sensitive(idle and local)
        if self.folder is not None and not self.current("folder"):
            self.reset()
        elif self.folder is not None and not self.current("file"):
            self.previewed = False
            self.preview.set_text("")
            self.search_result.set_text("")
        self.entries.set_sensitive(idle)
        self.close_button.set_sensitive(not ui.busy)
        ready = idle and local and self.current("file") and self.entries.get_active_id() is not None
        self.read_button.set_sensitive(ready)
        self.query.set_sensitive(ready)
        self.search_button.set_sensitive(ready and bool(self.query.get_text().strip()))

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

    def read(self):
        ui = self.ui
        if ui.busy or ui.closing:
            return
        token = self.entries.get_active_id()
        self.previewed = False
        self.preview.set_text("")
        try:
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
            text = await self.run_worker(epoch, profile_id, live, ("folder", "file"),
                lambda checkpoint: files.preview(folder.root, entry.name,
                    expected_root=folder.identity, expected_entry=entry.identity,
                    checkpoint=checkpoint))
            if self.folder is not folder or self.entries.get_active_id() != token:
                raise Hold("file_selection_changed")
            self.preview.set_text(text)
            self.previewed = True
        ui.submit(run, kind="file_research", label=self.tr("Preview local text file",
            "Yerel metin dosyasını önizle", "Lokale Textdatei ansehen"))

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
