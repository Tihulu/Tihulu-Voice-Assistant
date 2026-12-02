# SPDX-License-Identifier: AGPL-3.0-only
"""Native GTK adapter for the explicitly selected, local-only R1 task.

No model receives Jarvis-discovered paths, artifacts, or computed private summaries. The UI owns
all grants; a model cannot call these entry points.
"""
import asyncio
import hashlib
import json
import time
from contextlib import contextmanager
from contextvars import copy_context
from functools import partial
from itertools import islice
from pathlib import Path
from threading import Event, Lock
from uuid import uuid4
from weakref import ref

from . import analysis_controller as ac, analysis_export, analysis_intent, orbit_trajectory, profiles
from .owned_wait import finish_owned
from .orbit_model import ORBIT_READ_SCOPES, OrbitReview
from .selected_csv import read_selected_csv, selection_identity
from .temperature_engine import temperature_points
from .voice import audio
from .voice.m1 import Hold, SpeechRequest, speech_text


CSV_READ_SCOPES = (("csv_analysis",),)
# The reviewed row needs both existing read permissions. A profile can also
# veto this use specifically, including rules qualified by both file and task.
FITS_READ_SCOPES = (("folder",), ("file",), ("fits_analysis",), ("folder", "file", "fits_analysis"))
ORBIT_RUN_SCOPES = (*ORBIT_READ_SCOPES, ("orbit_solver",), ("folder", "file", "orbit_model", "orbit_solver"))


_CSV_REASONS = frozenset("""
    turn_cancelled analysis_cancelled analysis_context_changed analysis_mode_denied
    no_active_profile analysis_not_authorized csv_selection_not_authorized
    csv_invalid_selection csv_secure_reader_unavailable csv_not_regular_file
    csv_invalid_size csv_selection_unreadable csv_selection_changed csv_changed_during_read
    csv_invalid_number csv_invalid_header csv_invalid_encoding csv_too_many_rows
    csv_invalid_row csv_trajectory_order csv_trajectory_range csv_time_not_increasing
    csv_malformed csv_empty chart_render_failed
""".split())


async def _private_csv_turn(operation, fallback, epoch):
    """Session.active may retain the exception. Keep only a public reason there."""
    reason = fallback
    try:
        await operation(epoch)
        return
    except asyncio.CancelledError:
        reason = None
    except Hold as exc:
        if len(exc.args) == 1 and type(exc.args[0]) is str and exc.args[0] in _CSV_REASONS:
            reason = exc.args[0]
    except Exception:
        pass
    finally:
        del operation  # Its closure can own the selection and its GTK builder.
    # Outside the handlers: neither the original traceback nor its context
    # can reach the bytes, parsed rows, SVG, or an unpublished widget.
    if reason is None:
        raise asyncio.CancelledError
    raise Hold(reason)


class AnalysisView:
    def __init__(self, desktop, parent, Gtk, GLib, tr, language, *, result_parent=None):
        self.ui, self.Gtk, self.GLib = desktop, Gtk, GLib
        self.tr = tr
        self.language = language if language in ac.LANGUAGES else "en"
        self.context = None
        self.live_policy = None
        self.dialog = None
        self.handler = None
        self.review_watch = None
        self.paper_lineage = ()
        self.manuscript_lineage = ()
        self.grants = set()
        self._pending_result_read = None
        self.lock = Lock()
        self.controller = ac.AnalysisController(self.authorized)
        self.last = None
        self.orbit_card = None
        self._orbit_candidate = None
        self.pending = None
        self.rows = []
        row = Gtk.Box(spacing=6)
        parent.append(row)
        self.choose_button = desktop.button(row, tr("Analyze local CSV",
            "Yerel CSV analiz et", "Lokale CSV analysieren"), self.choose)
        self.result_actions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        (result_parent if result_parent is not None else parent).append(self.result_actions)
        self.view_selector = Gtk.ComboBoxText()
        view_label = Gtk.Label.new_with_mnemonic(tr("Result _view", "Sonuç _görünümü", "Ergebnis_ansicht"))
        view_label.set_xalign(0)
        view_label.set_mnemonic_widget(self.view_selector)
        self.view_selector.set_tooltip_text(tr(
            "Choose a chart for recoloring or export. You can also type or say “Select view two”.",
            "Renklendirmek veya dışa aktarmak için bir grafik seç. “İki numaralı görünümü seç” de diyebilir veya yazabilirsin.",
            "Diagramm zum Umfärben oder Exportieren wählen. Du kannst auch „Ansicht zwei auswählen“ sagen oder eingeben."))
        self.result_actions.append(view_label)
        self.result_actions.append(self.view_selector)
        result_row = Gtk.Box(spacing=6)
        self.color = Gtk.ComboBoxText()
        color_label = Gtk.Label.new_with_mnemonic(tr("Line _color", "Çizgi _rengi", "Linien_farbe"))
        color_label.set_xalign(0)
        color_label.set_mnemonic_widget(self.color)
        self.result_actions.append(color_label)
        self.result_actions.append(result_row)
        for token, caption in (("blue", tr("Blue", "Mavi", "Blau")),
                               ("green", tr("Green", "Yeşil", "Grün")),
                               ("orange", tr("Orange", "Turuncu", "Orange")),
                               ("purple", tr("Purple", "Mor", "Lila"))):
            self.color.append(token, caption)
        self.color.set_active_id("blue")
        result_row.append(self.color)
        self.recolor_button = desktop.button(result_row, tr("Recolor last chart",
            "Son grafiği renklendir", "Letztes Diagramm umfärben"), self.recolor)
        self.recolor_button.set_halign(Gtk.Align.START)
        export_row = Gtk.Box(spacing=6)
        self.action_rows = (result_row, export_row)
        self.export_format = Gtk.ComboBoxText()
        format_label = Gtk.Label.new_with_mnemonic(tr("Export _format", "Dışa aktarma _biçimi", "Exportf_ormat"))
        format_label.set_xalign(0)
        format_label.set_mnemonic_widget(self.export_format)
        self.result_actions.append(format_label)
        self.result_actions.append(export_row)
        for token, caption in (
            ("svg", tr("Chart (SVG)", "Grafik (SVG)", "Diagramm (SVG)")),
            ("png", tr("Chart (PNG)", "Grafik (PNG)", "Diagramm (PNG)")),
            ("data", tr("Data (CSV)", "Veri (CSV)", "Daten (CSV)")),
            ("summary", tr("Statistics (CSV)", "İstatistik (CSV)", "Statistik (CSV)")),
        ):
            self.export_format.append(token, caption)
        self.export_format.set_active_id("svg")
        export_row.append(self.export_format)
        self.export_button = desktop.button(export_row, tr(
            "Export last result", "Son sonucu dışa aktar", "Letztes Ergebnis exportieren"),
            self.choose_export)
        self.export_button.set_halign(Gtk.Align.START)
        self.paper_button = desktop.button(self.result_actions, tr("Review for paper",
            "Makale için incele", "Für Manuskript prüfen"), self.review_for_paper)
        self.paper_button.set_halign(Gtk.Align.START)
        self.latest_labels = self.recolor_button.get_label(), self.export_button.get_label()
        self._changing_choices = False
        self.view_selector.connect("changed", self._target_changed)
        self._clear_choices()
        self.note = Gtk.Label(xalign=0, wrap=True)
        parent.append(self.note)
        self.note.set_text(tr(
            "Local CSV · time_s,temperature_c or step,time,x,y · no model required",
            "Yerel CSV · time_s,temperature_c veya step,time,x,y · model gerekmez",
            "Lokale CSV · time_s,temperature_c oder step,time,x,y · kein Modell erforderlich"))
        self.refresh()

    @contextmanager
    def _change_choices(self):
        """Finish a native model mutation before applying a reentrant reset."""
        context = self.context
        self._changing_choices = True
        try:
            yield
        finally:
            self._changing_choices = False
            if self.context is not context:
                self._clear_choices()

    def _clear_choices(self):
        # A reset can arrive from the model's row-inserted signal, before
        # GtkComboBoxText has finished populating that row with its ID.
        if self._changing_choices:
            return
        with self._change_choices():
            self.view_selector.remove_all()
            self.view_selector.append("latest", self.tr("Latest result", "Son sonuç", "Letztes Ergebnis"))
            self.view_selector.set_active_id("latest")

    def _choice_index(self, ident):
        column = self.view_selector.get_id_column()
        for index, option in enumerate(self.view_selector.get_model()):
            if option[column] == ident:
                return index
        return None

    def _target_changed(self, selector):
        number = selector.get_active()  # Index zero follows the latest result.
        recolor, export = self.latest_labels
        if number > 0:
            recolor = self.tr("Recolor view %d", "%d. görünümü renklendir",
                              "Ansicht %d umfärben") % number
            export = self.tr("Export view %d", "%d. görünümü dışa aktar",
                             "Ansicht %d exportieren") % number
        self.recolor_button.set_label(recolor)
        self.export_button.set_label(export)

    @property
    def target(self):
        choice = self.view_selector.get_active_id()
        if self.last is None or choice == "latest":
            return self.last
        # A model signal can select an option before its row is committed.
        return choice if any(row.artifact_id == choice for row in self.rows) else None

    @property
    def has_results(self):
        return self.last is not None or self.orbit_card is not None

    @staticmethod
    def _read_allowed(live, scopes=CSV_READ_SCOPES):
        if live is None:
            return False
        for scope in scopes:
            decision, reason = live.evaluate("filesystem_read", scope)
            if decision != profiles.ALLOW and reason != "no_rule_matches":
                return False
        return True

    def authorized(self, context, action, target):
        # Worker-safe: immutable policy plus bounded metadata and clock check.
        # No GTK, mutable UI state or model callback on a worker.
        with self.lock:
            if context is None or context != self.context:
                return False
            if action == "artifact_read" and ("fits_artifact_read", target) in self.grants:
                return self._read_allowed(self.live_policy, FITS_READ_SCOPES)
            if action == "artifact_read" and ("orbit_artifact_read", target) in self.grants:
                return self._read_allowed(self.live_policy, ORBIT_RUN_SCOPES)
            if (action, target) not in self.grants:
                return False
            if action == "selected_fits_analysis":
                return type(target) is ac.FitsSelection and self._read_allowed(self.live_policy, FITS_READ_SCOPES)
            if action in ("reserve_orbit", "run_orbit"):
                scopes = ORBIT_RUN_SCOPES if action == "run_orbit" else ORBIT_READ_SCOPES
                return (type(target) is OrbitReview and not target.row_changed.is_set()
                        and self._read_allowed(self.live_policy, scopes))
            return self._read_allowed(self.live_policy)

    def _profile(self, scopes=CSV_READ_SCOPES):
        profile = self.ui.active_profile()
        if profile.state != "active" or profile.based_on_mode != "LOCAL_ONLY":
            raise Hold("analysis_mode_denied")
        policy = profiles.effective(profile)
        now = self.ui.store.policy_now()
        for scope in scopes:
            decision, reason = policy.evaluate("filesystem_read", scope, now)
            if decision != profiles.ALLOW and reason != "no_rule_matches":
                raise Hold("analysis_not_authorized")
        return profile

    def _matches(self, context, scopes=CSV_READ_SCOPES):
        profile = self._profile(scopes)
        with self.lock:
            if (context is None or context != self.context
                    or profile.id != context.profile_id
                    or profile.version != context.profile_version
                    or not self._read_allowed(self.live_policy, scopes)):
                raise Hold("analysis_context_changed")

    def _activate(self, scopes=CSV_READ_SCOPES):
        profile = self._profile(scopes)
        if self.context is not None:
            self._matches(self.context, scopes)
            return self.context
        live = self.ui.store.bind_live(profile.id)
        if (live.policy != profiles.effective(profile) or not self._read_allowed(live, scopes)):
            raise Hold("analysis_context_changed")
        context = ac.Context(uuid4().hex, profile.id, profile.version, "LOCAL_ONLY")
        self.controller.activate(context)
        with self.lock:
            self.context = context
            self.live_policy = live
        return context

    def _selection_allowed(self, context):
        self._matches(context)
        return True

    def refresh(self):
        policy = getattr(self.ui, "policy", None)
        enabled = (not self.ui.busy and not self.controller.busy
                   and self.dialog is None and self.ui.owned_picker is None and policy is not None
                   and policy.mode == "LOCAL_ONLY")
        self.choose_button.set_sensitive(enabled)
        if self.review_watch is not None:
            self.dialog.set_response_sensitive(self.Gtk.ResponseType.ACCEPT, not self.ui.busy)
        self.result_actions.set_visible(self.last is not None)
        self.view_selector.set_sensitive(enabled and self.last is not None)
        self.color.set_sensitive(enabled and self.last is not None)
        self.recolor_button.set_sensitive(enabled and self.last is not None)
        self.export_button.set_sensitive(enabled and self.last is not None)
        self.export_format.set_sensitive(enabled and self.last is not None)
        self.paper_button.set_sensitive(enabled and self.last is not None)

    def _drop_dialog(self):
        self.paper_lineage = ()
        if self.review_watch is not None:
            self.GLib.source_remove(self.review_watch)
            self.review_watch = None
        dialog = self.dialog
        if dialog is not None:
            self.dialog = None
            if self.handler is not None:
                dialog.disconnect(self.handler)
                self.handler = None
            dialog.destroy()

    def cancel(self):
        self.pending = None
        self._drop_dialog()
        with self.lock:
            self.grants = {g for g in self.grants
                           if g[0] in ("artifact_read", "fits_artifact_read", "orbit_artifact_read")
                           and g != self._pending_result_read}
            self._pending_result_read = None
        self._discard_orbit_candidate()
        self.controller.cancel()
        self.refresh()

    def reset(self, *, read_access_lost=False):
        self.pending = None
        self.last = None
        candidate, self._orbit_candidate = self._orbit_candidate, None
        previous, self.orbit_card = self.orbit_card, None
        with self.lock:
            self.context = None
            self.live_policy = None
            self.grants.clear()
            self._pending_result_read = None
        self.controller.hard_stop()
        self._discard_orbit(candidate)
        self._discard_orbit(previous)
        self._drop_dialog()
        self._clear_manuscript_evidence(read_access_lost=read_access_lost)
        while self.rows:
            self._remove_result_row(self.rows.pop())
        self._clear_choices()
        self.refresh()

    def _clear_manuscript_evidence(self, *, read_access_lost=False):
        if self.manuscript_lineage:
            self.manuscript_lineage = ()
            self.ui.manuscript.clear_evidence(owner=self, read_access_lost=read_access_lost)

    def _lineage_readable(self, lineage):
        return all(self.authorized(self.context, "artifact_read", ident) for ident in lineage)

    def _discard_orbit(self, card):
        if card is not None:
            from .orbit_card import discard_card
            with self.lock:
                self.grants.discard(("artifact_read", card.selection_id))
            discard_card(self.ui.win, self.ui.log, card)

    def _discard_orbit_candidate(self):
        card, self._orbit_candidate = self._orbit_candidate, None
        self._discard_orbit(card)

    def _clear_orbit(self):
        card, self.orbit_card = self.orbit_card, None
        self._discard_orbit(card)

    def refresh_result_scope(self):
        if (self.has_results or self._orbit_candidate is not None) and not self._read_allowed(self.live_policy):
            self.reset(read_access_lost=True)
            self.ui.refresh()
            return
        if self._orbit_candidate is not None and not self.authorized(
                self.context, "artifact_read", self._orbit_candidate.selection_id):
            self._discard_orbit_candidate()
        if self.orbit_card is not None and not self.authorized(
                self.context, "artifact_read", self.orbit_card.selection_id):
            self._clear_orbit()
        if self.manuscript_lineage and not self._lineage_readable(self.manuscript_lineage):
            self._clear_manuscript_evidence(read_access_lost=True)
        if self.paper_lineage and not self._lineage_readable(self.paper_lineage):
            self._drop_dialog()
            self.ui.set_state("ready", "analysis_not_authorized")

    def choose(self, *, language=None, speak=False):
        if self.ui.busy or self.dialog is not None or self.ui.owned_picker is not None or self.controller.busy:
            return
        try:
            context = self._activate()
        except Hold as exc:
            self.ui.set_state("ready", str(exc))
            return
        Gtk = self.Gtk
        dialog = Gtk.FileChooserNative.new(
            self.tr("Select CSV for local analysis", "Yerel analiz için CSV seç",
                    "CSV für lokale Analyse auswählen"), self.ui.win,
            Gtk.FileChooserAction.OPEN, self.tr("Review file", "Dosyayı incele", "Datei prüfen"),
            self.tr("Cancel", "İptal", "Abbrechen"))
        dialog.set_modal(True)
        file_filter = Gtk.FileFilter()
        file_filter.set_name("CSV")
        file_filter.add_pattern("*.csv")
        file_filter.add_pattern("*.CSV")
        dialog.add_filter(file_filter)
        self.dialog = dialog

        def response(d, result):
            if d is not self.dialog:
                return
            path = None
            identity = None
            try:
                if result == Gtk.ResponseType.ACCEPT:
                    self._matches(context)
                    file = d.get_file()
                    path = file.get_path() if file is not None else None
                    if not path:
                        raise Hold("csv_invalid_selection")
                    identity = selection_identity(path, authorized=lambda: self._selection_allowed(context))
            except Hold as exc:
                self.ui.set_state("ready", str(exc))
            except Exception:
                self.ui.set_state("ready", "csv_selection_unreadable")
            finally:
                self._drop_dialog()
                self.ui.refresh()
            if identity is not None:
                self._preview_selected(context, path, identity, language, speak)

        self.handler = dialog.connect("response", response)
        dialog.show()
        self.refresh()
        self.ui.refresh()

    async def _read_snapshot(self, path, identity, allowed, prepare):
        """One selected-file read, whose worker checks live scope and drains on Stop."""
        stop = Event()
        started = Event()

        def read():
            started.set()
            data = read_selected_csv(path, authorized=allowed, cancelled=stop.is_set,
                                     expected_identity=identity).data
            def cancelled():
                if not allowed():
                    raise Hold("analysis_not_authorized")
                return stop.is_set()
            return prepare(data, cancelled)

        def cancel():
            stop.set()
            return started.is_set()

        return await self._dispatch_work(read, cancel)

    def _preview_selected(self, context, path, identity, language, speak):
        live = self.live_policy

        def allowed():
            with self.lock:
                return self.context == context and self._read_allowed(live)

        def preview_file(data, cancelled):
            # The header offers an interpretation, never a claim about origin.
            if orbit_trajectory.has_orbit_header(data):
                return None, hashlib.sha256(data).hexdigest()
            preview = tuple(islice(temperature_points(data, cancelled=cancelled), 5))
            return preview, hashlib.sha256(data).hexdigest()

        async def run(epoch):
            self.ui.session.check(epoch)
            self._matches(context)
            points, digest = await self._read_snapshot(path, identity, allowed, preview_file)
            self.ui.session.check(epoch)
            self._matches(context)
            self._review_file(context, epoch, path, identity, digest, points, language, speak)

        self.ui.submit(partial(_private_csv_turn, run, "csv_selection_unreadable"),
                       label=self.tr("Review CSV columns", "CSV sütunlarını incele", "CSV-Spalten prüfen"))

    def _review_file(self, context, epoch, path, identity, digest, points, language, speak):
        from .temperature_table import sample_table

        Gtk = self.Gtk
        title = self.tr("Review file", "Dosyayı incele", "Datei prüfen")
        dialog = Gtk.Dialog(title=title, transient_for=self.ui.win, modal=True)
        dialog.add_button(self.tr("Cancel", "İptal", "Abbrechen"), Gtk.ResponseType.CANCEL)
        orbit = points is None
        action = (self.tr("View as normalized orbit", "Normalize yörünge olarak göster",
                          "Als normierte Bahn anzeigen") if orbit else
                  self.tr("Analyze file", "Dosyayı analiz et", "Datei analysieren"))
        dialog.add_button(action, Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        area = dialog.get_content_area()
        basename = Path(path).name
        # A filesystem component is bounded. Escape controls and backslashes
        # injectively for the source label, without displaying a directory.
        name = json.dumps(basename, ensure_ascii=True) if orbit else "".join(
            c if c.isprintable() else "�" for c in basename)
        area.append(Gtk.Label(label=name, wrap=True, xalign=0))
        if orbit:
            area.append(Gtk.Label(label=self.tr(
                "Interpret step,time,x,y as normalized trajectory samples? The file does not verify units or origin.",
                "step,time,x,y normalize yörünge örnekleri olarak yorumlansın mı? Dosya birimleri veya kaynağı doğrulamaz.",
                "step,time,x,y als normierte Bahnpunkte interpretieren? Die Datei belegt weder Einheiten noch Herkunft."),
                wrap=True, xalign=0))
        else:
            area.append(Gtk.Label(label=self.tr("First samples (up to 5). No analysis has started.",
                "İlk ölçümler (en fazla 5). Analiz başlamadı.",
                "Erste Messwerte (bis zu 5). Die Analyse wurde noch nicht gestartet."), wrap=True, xalign=0))
            area.append(sample_table(points, title, ("time_s (s)", "temperature_c (°C)")))
        self.dialog = dialog

        def validate():
            self.ui.session.check(epoch)
            self._matches(context)

        def check_live():
            try:
                validate()
                return True
            except Hold as exc:
                self.review_watch = None
                self._drop_dialog()
                self.ui.set_state("ready", str(exc))
                return False

        def response(d, result):
            if d is not self.dialog:
                return
            self._drop_dialog()
            self.ui.refresh()
            if result != Gtk.ResponseType.ACCEPT or self.ui.busy or self.ui.closing:
                return
            try:
                validate()
                if selection_identity(path, authorized=lambda: self._selection_allowed(context)) != identity:
                    raise Hold("csv_selection_changed")
            except Hold as exc:
                self.ui.set_state("ready", str(exc))
                return
            if orbit:
                self._view_orbit(context, path, name, identity, digest)
            else:
                self.start_selected(path, language=language, speak=speak, identity=identity,
                                    expected_sha256=digest)

        self.handler = dialog.connect("response", response)
        self.review_watch = self.GLib.timeout_add(500, check_live)
        self.refresh()
        try:
            validate()
        except Hold as exc:
            self._drop_dialog()
            self.ui.set_state("ready", str(exc))
            return
        dialog.present()

    def _view_orbit(self, context, path, name, identity, digest):
        from .orbit_card import orbit_card

        ident = uuid4().hex
        grant = ("selected_csv_analysis", (path, ident))
        def allowed():
            return self.authorized(context, *grant)

        def prepare(data, cancelled):
            if hashlib.sha256(data).hexdigest() != digest:
                raise Hold("csv_selection_changed")
            samples = orbit_trajectory.parse_trajectory(data, cancelled=cancelled)
            return samples, orbit_trajectory.trajectory_svg(samples, cancelled=cancelled)

        async def publish(epoch):
            self.ui.session.check(epoch)
            self._matches(context)
            previous = self.orbit_card
            with self.lock:
                self.grants.add(grant)
            try:
                samples, svg = await self._read_snapshot(path, identity, allowed, prepare)
                card = orbit_card(self.tr, name, ident, digest, samples, self._texture(svg),
                                  replacing=previous is not None)
                self._replace_orbit(card, previous, epoch, context, path, identity, allowed)
                self.ui.watch_local_results()
                self.GLib.idle_add(self.ui.bottom)
            finally:
                with self.lock:
                    self.grants.discard(grant)

        self.ui.submit(partial(_private_csv_turn, publish, "chart_render_failed"),
                       label=self.tr("View normalized orbit", "Normalize yörüngeyi göster",
                                     "Normierte Bahn anzeigen"))

    def _replace_orbit(self, card, previous, epoch, context, path, identity, allowed):
        """Parent notifications, focus and mapping can all reenter the desktop."""
        from .orbit_card import changing_card, release_focus

        log = self.ui.log
        display_grant = ("artifact_read", card.selection_id)
        detached = False

        def check(*, check_selection=False):
            self.ui.session.check(epoch)
            self._matches(context)
            if self.orbit_card is not previous or self._orbit_candidate is not card:
                raise Hold("analysis_context_changed")
            if not self.authorized(context, *display_grant) or not allowed():
                raise Hold("analysis_not_authorized")
            if check_selection and selection_identity(path, authorized=allowed) != identity:
                raise Hold("csv_selection_changed")

        try:
            if self._orbit_candidate is not None or not allowed():
                raise Hold("analysis_not_authorized")
            self._orbit_candidate = card
            with self.lock:
                self.grants.add(display_grant)
            with changing_card(card):
                card.set_visible(False)
            check()
            with changing_card(card):
                log.append(card)
            check()
            if previous is not None:
                release_focus(self.ui.win, previous)
                check()
                if previous.get_parent() is not log:
                    raise Hold("analysis_context_changed")
                sibling = previous.get_prev_sibling()
                detached = True
                with changing_card(previous):
                    log.remove(previous)
            check(check_selection=True)
            if card.get_parent() is not log:
                raise Hold("analysis_context_changed")
            with changing_card(card):
                card.set_visible(True)
            # The worker verified the exact snapshot shown by both views.
            # Recheck the selected object's metadata after GTK notifications;
            # reopening its contents here could block Stop on a slow volume.
            check(check_selection=True)
            if (card.get_parent() is not log or not card.get_visible()
                    or (previous is not None and previous.get_parent() is log)):
                raise Hold("analysis_context_changed")
            self._orbit_candidate = None
            self.orbit_card = card
            self._discard_orbit(previous)
        finally:
            if self.orbit_card is not card:
                if self._orbit_candidate is card:
                    self._orbit_candidate = None
                self._discard_orbit(card)
                # The previous snapshot keeps its own read grant until commit.
                # A nested reset/reselection wins over this rollback.
                if detached and self.orbit_card is previous and self._orbit_candidate is None:
                    prior_grant = ("artifact_read", previous.selection_id)
                    if previous.get_parent() is None and self.authorized(context, *prior_grant):
                        if sibling is not None and sibling.get_parent() is not log:
                            sibling = None
                        with changing_card(previous):
                            log.insert_child_after(previous, sibling)
                    if self.orbit_card is previous and not self.authorized(context, *prior_grant):
                        self._clear_orbit()
                    elif self.orbit_card is not previous and previous.get_parent() is log:
                        self._discard_orbit(previous)

    def start_selected(self, path, *, language=None, speak=False, identity=None, expected_sha256=None):
        """Start an explicitly authorized local analysis of the selected input."""
        if self.ui.busy or self.controller.busy or self.dialog is not None:
            return
        try:
            context = self._activate()
            if not isinstance(path, str) or not path:
                raise Hold("csv_invalid_selection")
            if identity is None:
                identity = selection_identity(path, authorized=lambda: self._selection_allowed(context))
            self._start(context, "selected_csv_analysis", path,
                        lambda color: self.controller.selected_job(
                            path, color=color, language=language or self.language,
                            expected_identity=identity, expected_sha256=expected_sha256),
                        speak=speak)
        except Hold as exc:
            self.ui.set_state("ready", str(exc))

    def recolor(self):
        if self.ui.busy or self.controller.busy or self.dialog is not None or self.last is None:
            return
        try:
            context = self._activate()
            parent = self.target
            self._start(context, "artifact_recolor", parent,
                        lambda color: self.controller.recolor_job(
                            parent, color=color, language=self.language))
        except Hold as exc:
            self.ui.set_state("ready", str(exc))

    def _start(self, context, action, target, prepare, *, speak=False):
        color = self.color.get_active_id()
        if color not in ac.COLORS:
            raise Hold("chart_invalid_color")

        async def run(epoch):
            await self._execute(epoch, context, action, target, prepare, color, speak)

        self.ui.turn_note = self.tr("Local CSV analysis", "Yerel CSV analizi",
                                    "Lokale CSV-Analyse")
        focus = self.ui.win.get_focus()
        entry = self.ui.entry
        editing = focus is entry or (focus is not None and focus.is_ancestor(entry))
        self.ui.submit(run)
        if editing and self.ui.busy:
            # submit temporarily disables the entry. Restore its focus only
            # if the user hasn't moved elsewhere during the computation.
            displaced = self.ui.win.get_focus()
            def restore_focus(_task):
                if (context == self.context and not self.ui.closing and entry.get_mapped()
                        and entry.get_sensitive() and displaced is not focus
                        and self.ui.win.get_focus() is displaced):
                    entry.grab_focus_without_selecting()
            self.ui.session.active.add_done_callback(restore_focus)

    def _dispatch_job(self, job, observation):
        def discard():
            self.controller.discard_job(job)
            # Disarming the job orders this read after its last possible claim.
            # run_job can already have finished while its future is still pending.
            return observation.claimed

        return self._dispatch_work(partial(self.controller.run_job, job), discard)

    @staticmethod
    async def _dispatch_work(work, discard):
        # A pool can queue the callable, then fail to start another thread.
        # An existing thread must not open the CSV until submission succeeds.
        submitted = Event()
        invoke = partial(copy_context().run, work)

        def run_if_submitted():
            submitted.wait()
            run = invoke
            if run is not None:
                return run()

        loop = asyncio.get_running_loop()
        try:
            worker = loop.run_in_executor(None, run_if_submitted)
        except BaseException:
            # An abandoned queue entry must not retain this view, its input
            # or the caller's context while the pool has no working thread.
            invoke = None
            discard()
            raise
        finally:
            submitted.set()
        try:
            return await asyncio.shield(worker)
        except asyncio.CancelledError:
            if not discard():
                invoke = None
                worker.cancel()  # Never claimed; it cannot start or affect a successor.
            await finish_owned(asyncio.gather(worker, return_exceptions=True))
            raise

    async def _execute(self, epoch, context, action, target, prepare, color, speak):
        grant = (action, target)
        self.ui.session.check(epoch)
        self._matches(context)
        with self.lock:
            added_grant = grant not in self.grants
            self.grants.add(grant)
        try:
            self.ui.set_state("thinking")
            with prepare(color) as job, self.controller.observe_reserved_job(job) as observation:
                ident = await self._dispatch_job(job, observation)
                self.ui.session.check(epoch)
                self._matches(context)
                observation.check_id(ident)
                read_grant = ("artifact_read", ident)
                with self.lock:
                    if read_grant not in self.grants:
                        self._pending_result_read = read_grant
                        self.grants.add(read_grant)
                try:
                    artifact = self.controller.get(ident)

                    def check_display():
                        self.ui.session.check(epoch)
                        self._matches(context)
                        self.controller.check_publication(job, artifact)

                    check_display()
                    self.display(artifact, check_display)
                except BaseException as exc:
                    self._revoke_pending_read(read_grant)
                    if isinstance(exc, Hold) and epoch != self.ui.session.epoch:
                        # End/Stop already cancelled the task. Do not retain
                        # the detached row through the failed display traceback.
                        return
                    raise
                else:
                    self._pending_result_read = None
            self.ui.watch_local_results()
            self.GLib.idle_add(self.ui.bottom)
        finally:
            if added_grant:
                with self.lock:
                    self.grants.discard(grant)
        if speak:
            await self.speak(artifact, epoch, context)

    def _revoke_pending_read(self, grant):
        with self.lock:
            if self._pending_result_read == grant:
                self.grants.discard(grant)
                self._pending_result_read = None

    async def speak(self, artifact, epoch, context):
        self.ui.session.check(epoch)
        self._matches(context)
        if self.ui.mute.get_active():
            self.ui.turn_outcome = self.tr("Result muted; shown in chat.",
                "Sonuç sessiz; sohbette gösterildi.", "Ergebnis stumm; im Chat angezeigt.")
            return
        try:
            profile = self._profile()
            if profiles.effective(profile).evaluate(
                    "local_audio_device", ("push_to_talk",), self.ui.store.policy_now())[0] != profiles.ALLOW:
                raise Hold("analysis_audio_denied")
            voice = audio.SelectedVoices(self.ui.cfg["voices"])[artifact.language]
            if not audio.tools_ready("piper", "aplay"):
                raise Hold("analysis_audio_unavailable")
            speech = SpeechRequest(speech_text(artifact.summary), artifact.language, voice.id)
        except (Hold, KeyError):
            self.ui.turn_outcome = self.tr("Result shown; local speech unavailable or denied.",
                "Sonuç gösterildi; yerel ses kullanılamıyor veya izin yok.",
                "Ergebnis angezeigt; lokale Sprachausgabe fehlt oder ist nicht erlaubt.")
            return
        try:
            async with self.ui.leases.hold("audio_playback", "analysis-%d" % epoch):
                self.ui.session.check(epoch)
                self._matches(context)
                if self.live_policy.evaluate("local_audio_device", ("push_to_talk",))[0] != profiles.ALLOW:
                    raise Hold("analysis_audio_denied")
                self.ui.note_leases()
                if self.ui.cfg.get("show_spoken_text") and self.rows:
                    label = self.Gtk.Label(label=self.tr("Spoken: ", "Okunan: ", "Gesprochen: ") + speech.text,
                                           xalign=0, selectable=True, wrap=True)
                    self.rows[-1].append(label)
                def progress(stage):
                    if epoch == self.ui.session.epoch and not self.ui.playback_stopping:
                        self.ui.set_state(stage)
                def checkpoint():
                    self.ui.session.check(epoch)
                    self._matches(context)
                    if (self.live_policy.evaluate("local_audio_device", ("push_to_talk",))[0] != profiles.ALLOW
                            or self.ui.cfg["voices"].get(artifact.language) != speech.voice_id):
                        raise Hold("analysis_audio_denied")
                playback = asyncio.create_task(audio.speak(speech, progress, checkpoint=checkpoint))
                self.ui.playback = playback
                try:
                    await asyncio.shield(playback)
                except asyncio.CancelledError:
                    self.ui.stop_speaking()
                    try:
                        await playback
                    except asyncio.CancelledError:
                        pass
                    self.ui.session.check(epoch)
                finally:
                    self.ui.playback = None
                    self.ui.playback_stopping = False
        except Hold:
            self.ui.session.check(epoch)
            self.ui.turn_outcome = "analysis_speech_failed"
        finally:
            self.ui.note_leases()

    async def command(self, text, epoch, *, extra=lambda: None):
        """Only explicit recognized user commands, never ordinary chat replies."""
        extra()
        context = self._activate()
        self.ui.session.check(epoch)
        def authorized():
            extra()
            self._matches(context)
            return True
        intent = analysis_intent.direct(text)
        if intent is None:
            if self.ui.cfg["llm"] not in self.ui.inventory:
                raise Hold("select_installed_model")
            self.ui.set_state("thinking")
            backend, checkpoint, _ = self.ui.bound_jan(epoch, extra=authorized)
            intent = await analysis_intent.propose(text, backend)
            checkpoint()
        self.ui.session.check(epoch)
        authorized()
        if intent.action == "select":
            number = intent.view_number
            if not 1 <= number <= len(self.rows):
                self.ui.turn_outcome = self.tr("View %d is not displayed.",
                    "%d. görünüm gösterilmiyor.", "Ansicht %d wird nicht angezeigt.") % number
                return
            self.view_selector.set_active_id(self.rows[number - 1].artifact_id)
            self.ui.turn_outcome = self.tr("View %d selected.", "%d. görünüm seçildi.",
                                           "Ansicht %d ausgewählt.") % number
            return
        if intent.action == "analyze":
            # Open the picker only after the existing turn is drained.
            self.pending = (epoch, context, intent.language)
            self.ui.turn_outcome = self.tr("Select a CSV file to analyze.",
                "Analiz etmek için bir CSV dosyası seç.", "CSV-Datei zur Analyse auswählen.")
            return
        if intent.action != "recolor" or self.last is None:
            raise Hold("analysis_artifact_not_found")
        self.color.set_active_id(intent.color)
        if self.view_selector.get_active() == 0 and sum(row.is_original_chart for row in self.rows) > 1:
            choices = ", ".join(str(n) for n in range(1, len(self.rows) + 1))
            self.ui.turn_outcome = self.tr(
                "Which chart? Choose a result view (%s), then press Recolor.",
                "Hangi grafik? Bir sonuç görünümü seç (%s), ardından renklendirme düğmesine bas.",
                "Welches Diagramm? Ergebnisansicht wählen (%s), dann auf Umfärben drücken.") % choices
            return
        parent = self.target
        await self._execute(epoch, context, "artifact_recolor", parent,
            lambda color: self.controller.recolor_job(
                parent, color=color, language=intent.language), intent.color, True)

    def open_pending(self, epoch):
        pending, self.pending = self.pending, None
        if pending is None or pending[0] != epoch or epoch != self.ui.session.epoch:
            return
        if self.ui.closing or self.ui.busy:
            return
        try:
            self._matches(pending[1])
            self.choose(language=pending[2], speak=True)
        except Hold as exc:
            self.ui.set_state("ready", str(exc))

    def _export_policy(self, context, ident, kind):
        if kind == "orbit":
            if ident is None or self.ui.chat_files._orbit_result != ident:
                raise Hold("export_not_authorized")
            self._matches(context, ORBIT_RUN_SCOPES)
            write_scopes = (("orbit_analysis_export",), ("file",), ("folder",), ("folder", "file", "orbit_analysis_export"))
        else:
            self._matches(context)
            write_scopes = (("csv_analysis_export",),)
        for scope in write_scopes:
            decision, reason = self.live_policy.evaluate("filesystem_write", scope)
            if decision != profiles.ALLOW and reason != "no_rule_matches":
                raise Hold("export_not_authorized")
        return self.controller.get(ident)

    def review_for_paper(self):
        from .paper_evidence_ui import evidence_dialog

        if self.ui.busy or self.dialog is not None or self.ui.owned_picker is not None or self.target is None:
            return
        context, ident = self.context, self.target

        def read_selected():
            self._matches(context)
            evidence = self.controller.paper_evidence(ident)
            if evidence.selected is not pinned():
                raise Hold("analysis_invalid_lineage")
            return evidence

        try:
            self._matches(context)
            # Remember the publication itself without keeping its data alive
            # when the controller drops the result.
            pinned = ref(self.controller.get(ident))
            evidence = read_selected()
            numbers = {row.artifact_id: i for i, row in enumerate(self.rows, 1)}
            if any(view_id not in numbers for view_id in evidence.lineage):
                raise Hold("analysis_invalid_lineage")
            number = numbers[ident]
            parent = evidence.direct_parent
            dialog = evidence_dialog(self.ui.win, self.tr, evidence, number,
                                     numbers[evidence.original.id], self._texture(evidence.selected.svg),
                                     parent_number=numbers[parent.id] if parent is not None else None)
        except Hold as exc:
            self.ui.set_state("ready", str(exc))
            return
        self.dialog = dialog
        lineage = evidence.lineage
        self.paper_lineage = lineage

        def check_scope():
            self._matches(context)
            if not self._lineage_readable(lineage):
                raise Hold("analysis_not_authorized")
            if self.controller.get(ident) is not pinned():
                raise Hold("analysis_invalid_lineage")

        def closed(d, result):
            if d is not self.dialog:
                return
            self._drop_dialog()
            self.ui.refresh()
            if result != self.Gtk.ResponseType.OK or self.ui.closing or self.ui.busy:
                return
            try:
                check_scope()
            except Hold as exc:
                self.ui.set_state("ready", str(exc))
                return
            self.manuscript_lineage = lineage
            self.ui.manuscript.select_evidence(read_selected, check_scope, number, owner=self,
                                               read_allowed=lambda: self._lineage_readable(lineage))
            self.ui.stack.set_visible_child_name("paper")
            self.ui.manuscript.source.grab_focus()

        self.handler = dialog.connect("response", closed)
        self.ui.refresh()
        if self.dialog is not dialog:
            return
        try:
            # Preparing the chart and table may outlast a display grant.
            check_scope()
        except Hold as exc:
            self._drop_dialog()
            self.ui.set_state("ready", str(exc))
            return
        dialog.present()

    def choose_export(self, *, orbit_id=None):
        """A local save dialog grants one destination, never an overwrite."""
        if self.ui.busy or self.ui.closing or self.dialog is not None or self.ui.owned_picker is not None:
            return
        context = self.context
        ident = self.target if orbit_id is None else orbit_id
        kind = self.export_format.get_active_id() if orbit_id is None else "orbit"
        if ident is None:
            return
        try:
            pinned = ref(self._export_policy(context, ident, kind))
            if kind not in analysis_export.FORMATS:
                raise Hold("export_invalid_format")
        except Hold as exc:
            self.ui.set_state("ready", str(exc))
            return
        Gtk = self.Gtk
        dialog = Gtk.FileChooserNative.new(
            self.tr("Save a new local result file", "Yeni yerel sonuç dosyası kaydet",
                    "Neue lokale Ergebnisdatei speichern"), self.ui.win,
            Gtk.FileChooserAction.SAVE, self.tr("Save", "Kaydet", "Speichern"),
            self.tr("Cancel", "İptal", "Abbrechen"))
        dialog.set_modal(True)
        dialog.set_current_name("jarvis-" + kind + analysis_export.FORMATS[kind])
        self.dialog = dialog
        consumed = False

        def response(d, result):
            nonlocal consumed
            if d is not self.dialog or consumed:
                return
            consumed = True
            path = parent = None
            try:
                if result == Gtk.ResponseType.ACCEPT:
                    file = d.get_file()
                    selected = file.get_path() if file is not None else None
                    if not selected:
                        raise Hold("export_invalid_destination")
                    if self._export_policy(context, ident, kind) is not pinned():
                        raise Hold("analysis_invalid_lineage")
                    if kind == "orbit":
                        parent = analysis_export.destination_parent(selected)
                    path = selected
            except Hold as exc:
                self.ui.set_state("ready", str(exc))
            except Exception:
                self.ui.set_state("ready", "export_invalid_destination")
            finally:
                if self.dialog is d:
                    self._drop_dialog()
                else:
                    path = None
                self.ui.refresh()
            if path is not None:
                if kind == "orbit":
                    self.save_selected(path, kind, context, ident, expected_parent=parent, expected_artifact=pinned())
                else:
                    self.save_selected(path, kind, context, ident)

        self.handler = dialog.connect("response", response)
        dialog.show()
        self.ui.refresh()

    def save_selected(self, path, kind, context, ident, *, expected_parent=None, expected_artifact=None):
        """Trusted save acceptance only. No agent or prompt may supply a path."""
        if self.ui.busy or self.dialog is not None or self.ui.closing:
            return False
        try:
            artifact = self._export_policy(context, ident, kind)
            if kind == "orbit" and expected_parent is None:
                raise Hold("export_invalid_destination")
            if kind == "orbit" and artifact is not expected_artifact:
                raise Hold("analysis_invalid_lineage")
            def png(svg):
                return bytes(self._texture(svg).save_to_png_bytes().get_data())
            data = analysis_export.encode(artifact, kind, png=png)
            # Keep this bounded commit on the GTK thread so UI revocation,
            # mode changes and close cannot interleave with final publication.
            # No model or arbitrary executable runs during this operation.
            def authorized():
                return (not self.ui.busy and not self.ui.closing
                        and self._export_policy(context, ident, kind) is artifact)
            analysis_export.write_new(path, kind, data, authorized=authorized, expected_parent=expected_parent)
        except Hold as exc:
            detail = str(exc)
            if detail == "export_destination_not_private":
                detail = self.tr(
                    "No file was saved. Choose a folder you own that only you can write to, then save this result again.",
                    "Dosya kaydedilmedi. Bu sonucu yeniden kaydetmek için size ait, "
                    "yalnızca sizin yazma izniniz olan bir klasör seçin.",
                    "Es wurde keine Datei gespeichert. Um das Ergebnis erneut zu speichern, wählen Sie einen Ordner, "
                    "der Ihnen gehört und in den nur Sie schreiben dürfen.")
            self.ui.set_state("ready", detail)
            return False
        except Exception:
            self.ui.set_state("ready", "export_write_failed")
            return False
        if kind == "orbit" and self.authorized(context, "artifact_read", ident):
            self.ui.chat_files.orbit_saved(ident, hashlib.sha256(data).hexdigest())
        self.ui.set_state("ready", self.tr(
            "New local result file saved.", "Yeni yerel sonuç dosyası kaydedildi.",
            "Neue lokale Ergebnisdatei gespeichert."))
        return True

    @staticmethod
    def _texture(svg):
        from gi.repository import Gdk, GdkPixbuf
        try:
            loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
            loader.write(svg)
            loader.close()
            pixbuf = loader.get_pixbuf()
            if pixbuf is None:
                raise Hold("chart_render_failed")
            return Gdk.Texture.new_for_pixbuf(pixbuf)
        except Exception:
            raise Hold("chart_render_failed") from None

    def display(self, artifact, check):
        """Main-thread only; decode the trusted engine's static SVG."""
        from .temperature_table import sample_table

        Gtk = self.Gtk
        texture = self._texture(artifact.svg)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.add_css_class("message")
        box.add_css_class("assistant")
        box.artifact_id = artifact.id
        box.is_original_chart = artifact.parent_id is None
        view_name = self.tr("View %d", "%d. görünüm", "Ansicht %d") % (len(self.rows) + 1)
        heading = view_name
        if artifact.parent_id is not None:
            for number, row in enumerate(self.rows, 1):
                if row.artifact_id == artifact.parent_id:
                    heading += self.tr(" · Recolored from view %d", " · %d. görünümden renklendirildi",
                                       " · Umgefärbt aus Ansicht %d") % number
                    break
        label = Gtk.Label(label="JARVIS · " + artifact.summary, xalign=0,
                          selectable=True, wrap=True)
        box.append(label)
        picture = Gtk.Picture.new_for_paintable(texture)
        picture.set_can_shrink(True)
        picture.set_size_request(320, 160)
        picture.set_halign(Gtk.Align.START)
        picture.set_alternative_text(self.tr("Temperature versus time",
            "Sıcaklık-zaman grafiği", "Temperatur über Zeit"))
        box.append(picture)
        caption = self.tr(
            "Markers show the supplied samples. The line connects successive samples in time order.",
            "Noktalar verilen ölçümleri gösterir. Çizgi ardışık ölçümleri zaman sırasıyla birleştirir.",
            "Die Punkte zeigen die Messwerte. Die Linie verbindet aufeinanderfolgende Messwerte in zeitlicher Reihenfolge.")
        box.append(Gtk.Label(label=caption, xalign=0, wrap=True))
        series = artifact.series
        detail = self.tr("Samples: %d · Duration: %.6g s · Change: %.6g °C",
                         "Ölçüm: %d · Süre: %.6g s · Değişim: %.6g °C",
                         "Messwerte: %d · Dauer: %.6g s · Änderung: %.6g °C")
        box.append(Gtk.Label(label=detail % (series.count, series.duration_s,
                             series.delta_c), xalign=0, selectable=True, wrap=True))
        table = Gtk.Grid(column_spacing=18, row_spacing=3)
        table.set_halign(Gtk.Align.START)
        captions = {
            "count": self.tr("Samples", "Ölçümler", "Messwerte"),
            "mean": self.tr("Mean", "Ortalama", "Mittelwert"),
            "minimum": self.tr("Minimum", "En düşük", "Minimum"),
            "maximum": self.tr("Maximum", "En yüksek", "Maximum"),
            "change": self.tr("Change", "Değişim", "Änderung"),
            "duration": self.tr("Duration", "Süre", "Dauer"),
        }
        for index, (metric, value, unit) in enumerate(analysis_export.summary_rows(series)):
            table.attach(Gtk.Label(label=captions[metric], xalign=0), 0, index, 1, 1)
            label = Gtk.Label(label=format(value, ".12g") + (
                " °C" if unit == "degC" else " s" if unit == "s" else ""),
                xalign=1, selectable=True)
            table.attach(label, 1, index, 1, 1)
        box.append(table)
        name = self.tr("Temperature samples · view %d", "Sıcaklık ölçümleri · görünüm %d",
                       "Temperaturmesswerte · Ansicht %d") % (len(self.rows) + 1)
        box.append(Gtk.Label(label=heading + " · " + self.tr("Temperature samples",
            "Sıcaklık ölçümleri", "Temperaturmesswerte"), xalign=0, wrap=True))
        box.append(sample_table(series.points, name, (
            self.tr("Time (s)", "Zaman (s)", "Zeit (s)"),
            self.tr("Temperature (°C)", "Sıcaklık (°C)", "Temperatur (°C)"),
        )))
        # Deliberately separate from Session.history, which may be sent to a
        # model on a later text turn. No implicit disclosure or export.
        self._publish_result_row(box, view_name, check)

    def _publish_result_row(self, row, name, check):
        from .orbit_card import changing_card

        log, selector = self.ui.log, self.view_selector
        context = self.context
        previous_choice = None
        ident = row.artifact_id

        def check_attached(*, visible=False):
            check()
            if row.get_parent() is not log or (visible and not row.get_visible()):
                raise Hold("analysis_context_changed")

        row.set_visible(False)
        check()
        try:
            with changing_card(row):
                log.append(row)
            check_attached()
            with changing_card(row):
                row.set_visible(True)
            check_attached(visible=True)
            previous_choice = selector.get_active_id()
            with self._change_choices():
                selector.append(ident, name)
            if self._choice_index(ident) is None:
                raise Hold("analysis_context_changed")
            check_attached(visible=True)
        except BaseException:
            # Unparenting and restoring the selector can themselves emit signals.
            self._revoke_pending_read(("artifact_read", ident))
            self._remove_result_row(row)
            # Undo only our option. A nested reset or another valid selection wins.
            if self.context is not context:
                raise
            with self._change_choices():
                prior_id = self.last if previous_choice == "latest" else previous_choice
                if (previous_choice is not None and selector.get_active_id() == ident
                        and (prior_id is None or self.authorized(context, "artifact_read", prior_id))):
                    selector.set_active_id(previous_choice)
                index = self._choice_index(ident)
                if index is not None:
                    selector.remove(index)
            raise
        # No GTK signal between these updates. End sees either the whole
        # result or a candidate whose publisher still owns its cleanup.
        self.rows.append(row)
        self.last = ident

    def _remove_result_row(self, row):
        from .orbit_card import changing_card, release_focus

        release_focus(self.ui.win, row)
        if row.get_parent() is self.ui.log:
            with changing_card(row):
                self.ui.log.remove(row)
