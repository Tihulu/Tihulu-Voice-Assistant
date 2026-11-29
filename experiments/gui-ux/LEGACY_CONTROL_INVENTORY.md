# GUI-UX source-anchored control inventory — G1 initial sweep

Status: partial static inventory, not parity acceptance. Exact frozen #138 source 40dc8f73ad6d5f4daf7cf1afbb3f8b79b687ec12; do not edit frozen code. GUI branch #667 separate from main. 112 construction sites matched in three GUI modules, excluding the shared button factory. A construction site may create multiple controls (STT + three Piper pickers and three previews) or dynamic controls; this is NOT a unique feature or widget count. Source excerpts are internal project code under AGPL-3.0-only, not new upstream material. Destination families are provisional; verify runtime-generated rows, dialogs, menus, keyboard actions, sensitivity and full callback graph next. No tests run.

## desktop.py — 101 construction sites
Source: [desktop.py](https://github.com/Tihulu/Tihulu-Voice-Assistant/blob/40dc8f73ad6d5f4daf7cf1afbb3f8b79b687ec12/src/tihulu_jarvis/desktop.py) (blob 3cee01973d777aacf02e583fce6ab244665c2ac3, 4433 split lines).

| Source line | Proposed destination family | Source excerpt (up to 3 lines, truncated) |
|---:|---|---|
| 222 | Chat / Voice / Connections | self.quick_stop = Gtk.Button(label=tr("Hard stop","Tümünü durdur","Alles stoppen")) self.quick_stop.add_css_class("badge") self.quick_stop.connect("clicked", lambda *_: self.hard_stop()) |
| 256 | Chat / Voice / Connections | self.setup_connect = self.button(self.setup, tr( "Connect local model", "Yerel model bağla", "Lokales Modell verbinden"), lambda: self.stack.set_visible_child_name("models")) |
| 266 | Chat / Voice / Connections | self.search_panel = Gtk.Expander(label=tr( "Find in conversation", "Sohbette bul", "Im Gespräch suchen")) searchbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6) |
| 273 | Chat / Voice / Connections | self.search_entry = Gtk.Entry(hexpand=True,placeholder_text=tr("Search this conversation…","Bu sohbette ara…","In diesem Gespräch suchen…")) searchrow.append(self.search_entry) self.search_submit = self.button(searchrow, tr("Searc |
| 275 | Chat / Voice / Connections | self.search_submit = self.button(searchrow, tr("Search", "Ara", "Suchen"), lambda: self.run_search(remember=True)) self.search_clear = self.button(searchrow,tr("Clear","Temizle","Leeren"),self.clear_search) |
| 277 | Chat / Voice / Connections | self.search_clear = self.button(searchrow,tr("Clear","Temizle","Leeren"),self.clear_search) self.export_chat = self.button(searchrow, tr("Export conversation", "Sohbeti dışa aktar", |
| 278 | Chat / Voice / Connections | self.export_chat = self.button(searchrow, tr("Export conversation", "Sohbeti dışa aktar", "Gespräch exportieren"), |
| 283 | Chat / Voice / Connections | self.search_results = Gtk.ListBox() searchbox.append(self.search_results) self.search_note = Gtk.Label(xalign=0, wrap=True) |
| 290 | Chat / Voice / Connections | self.search_history = Gtk.ListBox() searchbox.append(self.search_history) historyrow = Gtk.Box(spacing=8) |
| 299 | Chat / Voice / Connections | self.search_forget = self.button(historyrow, tr("Forget searches", "Aramaları unut", "Suchen vergessen"), |
| 305 | Chat / Voice / Connections | self.entry = Gtk.Entry(hexpand=True,placeholder_text=tr("Write a message…","Bir mesaj yaz…","Nachricht schreiben…")) entryrow.append(self.entry) self.disclosure_note = Gtk.Label(xalign=0, wrap=True) |
| 309 | Chat / Voice / Connections | self.send = self.button(entryrow,tr("Send","Gönder","Senden"),self.send_text) self.attach = self.button(entryrow,tr("Attach a file","Dosya ekle","Datei anhängen"),self.attach_file) self.entry.connect("activate",lambda *_:self.send |
| 310 | Chat / Voice / Connections | self.attach = self.button(entryrow,tr("Attach a file","Dosya ekle","Datei anhängen"),self.attach_file) self.entry.connect("activate",lambda *_:self.send_text()) self.entry.connect("changed", lambda *_: self.refresh_send()) |
| 314 | Chat / Voice / Connections | self.talk = self.button(entryrow, tr("Talk", "Konuş", "Sprechen"), self.voice) chat.append(entryrow) chat.append(self.attachment_note) |
| 319 | Chat / Voice / Connections | self.remove_attachment_button = self.button(chat, tr("Remove attachment", "Eki kaldır", "Anhang entfernen"), self.remove_attachment) self.remove_attachment_button.set_visible(False) controls = Gtk.FlowBox(selection_mode=Gtk.Select |
| 323 | Chat / Voice / Connections | self.finish_btn = self.button(controls,tr("Finish recording","Kaydı bitir","Aufnahme beenden"),lambda:self.finish.set() if self.finish else None) self.stop = self.button(controls,tr("Stop speaking","Sesi durdur","Wiedergabe stoppe |
| 324 | Chat / Voice / Connections | self.stop = self.button(controls,tr("Stop speaking","Sesi durdur","Wiedergabe stoppen"),self.stop_speaking) # Muting suppresses audio output, never the answer: the reply is # still shown, and the microphone still works. |
| 327 | Chat / Voice / Connections | self.mute = Gtk.ToggleButton(label=tr("Mute","Sessiz","Stumm")) self.mute.connect("toggled", self.toggle_mute) controls.append(self.mute) |
| 332 | Chat / Voice / Connections | self.cancel = self.button(controls,tr("Cancel turn","Turu iptal et","Antwort abbrechen"),lambda:self.interrupt(False)) self.end = self.button(controls,tr("End conversation","Sohbeti bitir","Gespräch beenden"),lambda:self.interrupt |
| 333 | Chat / Voice / Connections | self.end = self.button(controls,tr("End conversation","Sohbeti bitir","Gespräch beenden"),lambda:self.interrupt(True)) self.hard = self.button(controls,tr("Hard stop","Tümünü durdur","Alles stoppen"),self.hard_stop) for widget, ca |
| 334 | Chat / Voice / Connections | self.hard = self.button(controls,tr("Hard stop","Tümünü durdur","Alles stoppen"),self.hard_stop) for widget, caption in ((self.talk, tr("Start listening on the microphone", "Mikrofonda dinlemeyi başlat", |
| 359 | Chat / Voice / Connections | self.url = Gtk.Entry(text=self.cfg["endpoint"],placeholder_text="Jan · HTTP loopback URL") models.append(self.url) self.reload = self.button(models,tr("Discover Jan models","Jan modellerini bul","Jan-Modelle suchen"),self.discover |
| 361 | Chat / Voice / Connections | self.reload = self.button(models,tr("Discover Jan models","Jan modellerini bul","Jan-Modelle suchen"),self.discover) self.model_discovery_note = Gtk.Label(xalign=0, wrap=True) models.append(self.model_discovery_note) |
| 364 | Chat / Voice / Connections | self.models = Gtk.ComboBoxText() models.append(self.models) self.models.connect("changed", self.select_model) |
| 367 | Chat / Voice / Connections | self.return_to_chat = self.button(models, tr( "Return to chat", "Sohbete dön", "Zum Chat zurück"), lambda: self.stack.set_visible_child_name("conversation")) |
| 379 | Chat / Voice / Connections | self.model_scan = self.button(models, tr( "Find existing audio models in a folder", "Klasörde mevcut ses modellerini bul", "Vorhandene Audiomodelle im Ordner suchen"), self.choose_model_folder) |
| 384 | Chat / Voice / Connections | self.model_candidates = Gtk.ComboBoxText() models.append(self.model_candidates) self.model_kind = Gtk.ComboBoxText() |
| 386 | Chat / Voice / Connections | self.model_kind = Gtk.ComboBoxText() for key, caption in (("stt", "Whisper STT"), ("tr", "Piper TR"), ("en", "Piper EN"), ("de", "Piper DE")): |
| 392 | Chat / Voice / Connections | self.model_candidate_choose = self.button(models, tr( "Review selected file", "Seçilen dosyayı incele", "Ausgewählte Datei prüfen"), self.review_model_candidate) |
| 400 | Chat / Voice / Connections | btn = self.button(row, caption, lambda k=key:self.choose(k)) self.pickers.append(btn) self.labels[key] = Gtk.Label(xalign=0, wrap=True) |
| 406 | Chat / Voice / Connections | hear = self.button(row, tr("Preview","Dinle","Anhören"), lambda k=key:self.preview(k)) self.previews[hear] = key self.route_note = Gtk.Label(xalign=0, wrap=True) |
| 424 | Chat / Voice / Connections | self.test_chat_button = self.button(models, tr("Test selected model","Seçilen modeli dene","Ausgewähltes Modell testen"), self.test_chat) self.transcribe_button = self.button(models, tr("Transcribe a recording","Kayıttan yazıya çe |
| 425 | Chat / Voice / Connections | self.transcribe_button = self.button(models, tr("Transcribe a recording","Kayıttan yazıya çevir","Aufnahme transkribieren"), self.transcribe_recording) self.test_note = Gtk.Label(xalign=0, wrap=True) self.test_probe_route = None |
| 466 | Chat / Voice / Connections | self.tool_panel = Gtk.Expander(label=tr("Local tools", "Yerel araçlar", "Lokale Werkzeuge")) toolbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6) self.tool_panel.set_child(toolbox) |
| 470 | Chat / Voice / Connections | self.chat_transcribe = self.button(toolbox, tr( "Transcribe a recording", "Kayıttan yazıya çevir", "Aufnahme transkribieren"), self.transcribe_recording) |
| 584 | Privacy / Profiles | self.profile_list = Gtk.ListBox() self.profile_list.connect("row-selected", lambda *_: self.refresh_profile_buttons()) page.append(self.profile_list) |
| 589 | Privacy / Profiles | self.profile_activate = self.button(controls,tr("Activate","Etkinleştir","Aktivieren"),self.activate_selected) self.profile_switch = self.button(controls,tr("Switch mode","Mod değiştir","Modus wechseln"),self.switch_selected) self |
| 590 | Privacy / Profiles | self.profile_switch = self.button(controls,tr("Switch mode","Mod değiştir","Modus wechseln"),self.switch_selected) self.profile_clone = self.button(controls,tr("Clone to CUSTOM","CUSTOM kopyala","Als CUSTOM klonen"),self.clone_sel |
| 591 | Privacy / Profiles | self.profile_clone = self.button(controls,tr("Clone to CUSTOM","CUSTOM kopyala","Als CUSTOM klonen"),self.clone_selected) self.profile_delete = self.button(controls,tr("Delete","Sil","Löschen"),self.delete_selected) self.audit_lis |
| 592 | Privacy / Profiles | self.profile_delete = self.button(controls,tr("Delete","Sil","Löschen"),self.delete_selected) self.audit_list = Gtk.Label(xalign=0, wrap=True) page.append(self.audit_list) |
| 598 | Privacy / Profiles | self.audit_action = Gtk.ComboBoxText() self.audit_decision = Gtk.ComboBoxText() filters.append(self.audit_action) |
| 599 | Privacy / Profiles | self.audit_decision = Gtk.ComboBoxText() filters.append(self.audit_action) filters.append(self.audit_decision) |
| 606 | Privacy / Profiles | picker = Gtk.ComboBoxText() for key in profiles.TEMPLATES: picker.append_text(key) |
| 612 | Privacy / Profiles | self.profile_new = self.button(page,tr("Create from template","Şablondan oluştur","Aus Vorlage erstellen"),self.create_template) self.profile_import = self.button(page,tr("Import file","Dosyadan al","Datei importieren"),self.impor |
| 613 | Privacy / Profiles | self.profile_import = self.button(page,tr("Import file","Dosyadan al","Datei importieren"),self.import_profile) self.profile_export = self.button(page,tr("Export copy","Kopya ver","Kopie exportieren"),self.export_selected) self.re |
| 614 | Privacy / Profiles | self.profile_export = self.button(page,tr("Export copy","Kopya ver","Kopie exportieren"),self.export_selected) self.refresh_profiles() |
| 917 | Privacy / Profiles | self.button(row, tr("Cancel", "Vazgeç", "Abbrechen"), lambda: self.cancel_escalation(target, dialog)) self.button(row, tr("Confirm switch", "Geçişi onayla", "Wechsel bestätigen"), |
| 919 | Privacy / Profiles | self.button(row, tr("Confirm switch", "Geçişi onayla", "Wechsel bestätigen"), lambda: self.apply_escalation(target, dialog, lines, extra, stamp, context)) dialog.connect("close-request", lambda *_: self.forget_confirmation(dialog) |
| 1562 | Compute / Settings | self.resource_profile = Gtk.ComboBoxText() for value, caption in (("performance", tr("Performance", "Performans", "Leistung")), ("balance", tr("Balance", "Denge", "Ausgewogen")), |
| 1588 | Compute / Settings | self.resource_threads = Gtk.SpinButton.new_with_range(1, 256, 1) self.resource_threads.set_value(self.effective_resource().threads_for(resources.cores())) self.resource_threads.connect("value-changed", self.choose_resource_profile |
| 1595 | Compute / Settings | self.resource_gpu = Gtk.ComboBoxText() for value, caption in (("auto", tr("Automatic", "Otomatik", "Automatisch")), ("cuda", tr("CUDA (NVIDIA)", "CUDA (NVIDIA)", |
| 1612 | Compute / Settings | self.resource_warm = Gtk.CheckButton( label=tr("Keep models warm in the background (costs memory until released)", "Modelleri arka planda sıcak tut (bırakılana kadar bellek harcar)", |
| 1619 | Compute / Settings | self.resource_idle = Gtk.SpinButton.new_with_range(0, 86400, 5) self.resource_idle.set_value(self.effective_resource().idle_release) self.resource_idle.connect("value-changed", self.choose_resource_profile) |
| 1893 | Market / Catalog | self.market_filter = Gtk.ComboBoxText() for category in market.CATEGORIES: self.market_filter.append_text(category) |
| 1899 | Market / Catalog | self.market_list = Gtk.ListBox() self.market_list.connect("row-selected", lambda *_: self.refresh_market_buttons()) page.append(self.market_list) |
| 1904 | Market / Catalog | self.market_use = self.button(row, tr("Use selected","Seçileni kullan","Auswahl verwenden"), self.use_selected_card) self.market_forget = self.button(row, tr("Unregister","Kaydı sil","Registrierung entfernen"), self.forget_selecte |
| 1905 | Market / Catalog | self.market_forget = self.button(row, tr("Unregister","Kaydı sil","Registrierung entfernen"), self.forget_selected_card) self.market_fetch = self.button(row, tr("Download","İndir","Herunterladen"), self.download_selected_card) sel |
| 1906 | Market / Catalog | self.market_fetch = self.button(row, tr("Download","İndir","Herunterladen"), self.download_selected_card) self.market_find = self.button(row, tr("Discover installed Jan models","Kurulu Jan modellerini bul","Installierte Jan-Modell |
| 1907 | Market / Catalog | self.market_find = self.button(row, tr("Discover installed Jan models","Kurulu Jan modellerini bul","Installierte Jan-Modelle suchen"), self.discover_market) self.market_rollback = self.button(row, tr("Roll back","Geri al","Zurück |
| 1908 | Market / Catalog | self.market_rollback = self.button(row, tr("Roll back","Geri al","Zurücksetzen"), self.rollback_selected_card) self.market_update = self.button(row, tr("Update","Güncelle","Aktualisieren"), self.update_selected_card) |
| 1909 | Market / Catalog | self.market_update = self.button(row, tr("Update","Güncelle","Aktualisieren"), self.update_selected_card) wanted = self.market_filter.get_active_text() or "stt" |
| 1962 | Market / Catalog | self.catalog_search = Gtk.SearchEntry() self.catalog_search.connect("search-changed", lambda *_: self.refresh_catalog()) page.append(self.catalog_search) |
| 1965 | Market / Catalog | self.catalog_filter = Gtk.ComboBoxText() self.catalog_filter.append_text("") for category in market.CATEGORIES: |
| 1972 | Market / Catalog | self.catalog_list = Gtk.ListBox() self.catalog_list.connect("row-selected", lambda *_: self.refresh_catalog_buttons()) page.append(self.catalog_list) |
| 1977 | Market / Catalog | self.catalog_add = self.button(row, tr("Add to registry","Kayda ekle","Registrieren"), self.add_catalog_entry) self.catalog_approve = self.button(row, tr("Approve download","İndirmeyi onayla","Download genehmigen"), self.approve_d |
| 1978 | Market / Catalog | self.catalog_approve = self.button(row, tr("Approve download","İndirmeyi onayla","Download genehmigen"), self.approve_download) self.catalog_load = self.button(row, tr("Import catalog","Katalog al","Katalog importieren"), self.imp |
| 1979 | Market / Catalog | self.catalog_load = self.button(row, tr("Import catalog","Katalog al","Katalog importieren"), self.import_catalog) self.catalog_fetch_btn = self.button(page, tr("Fetch catalog","Katalog getir","Katalog abrufen"), self.fetch_catalo |
| 1980 | Market / Catalog | self.catalog_fetch_btn = self.button(page, tr("Fetch catalog","Katalog getir","Katalog abrufen"), self.fetch_catalog) self.catalog_url = Gtk.Entry(placeholder_text="https://catalog.example.test/list.json") self.catalog_url.connect |
| 1981 | Market / Catalog | self.catalog_url = Gtk.Entry(placeholder_text="https://catalog.example.test/list.json") self.catalog_url.connect("activate", lambda *_: self.fetch_catalog()) page.append(self.catalog_url) |
| 1984 | Market / Catalog | self.catalog_hosts = Gtk.Entry(text=" ".join(self.cfg.get("allowed_hosts", [])), placeholder_text="allowed hosts, separated by spaces") self.catalog_hosts.connect("changed", lambda *_: self.remember_hosts()) |
| 2107 | Connections / approved sites | self.web_target = Gtk.Entry(hexpand=True, placeholder_text="https://site.test/path") row.append(self.web_target) |
| 2110 | Connections / approved sites | self.web_submit = Gtk.CheckButton(label=tr("allow submitting", "göndermeye izin ver", "Senden erlauben")) row.append(self.web_submit) |
| 2113 | Connections / approved sites | self.web_add = self.button(row, tr("Register site", "Siteyi kaydet", "Seite registrieren"), self.register_target) self.web_targets = Gtk.ListBox() |
| 2115 | Connections / approved sites | self.web_targets = Gtk.ListBox() self.web_targets.connect("row-selected", lambda *_: self.refresh_web_buttons()) page.append(self.web_targets) |
| 2122 | Connections / approved sites | self.web_read = self.button(buttons, tr("Read page (GET)", "Sayfayı oku (GET)", "Seite lesen (GET)"), self.read_target) self.web_submit_btn = self.button(buttons, tr("Submit (POST)", "Gönder (POST)", |
| 2124 | Connections / approved sites | self.web_submit_btn = self.button(buttons, tr("Submit (POST)", "Gönder (POST)", "Senden (POST)"), self.submit_target) self.web_forget = self.button(buttons, tr("Forget site", "Siteyi unut", "Seite vergessen"), |
| 2126 | Connections / approved sites | self.web_forget = self.button(buttons, tr("Forget site", "Siteyi unut", "Seite vergessen"), self.forget_target) self.refresh_web_page() |
| 2223 | Tasks | self.activity_list = Gtk.ListBox() page.append(self.activity_list) controls = Gtk.Box(spacing=8) |
| 2227 | Tasks | self.activity_stop = self.button(controls, tr("Stop the selected task", "Seçili görevi durdur", "Ausgewählte Aufgabe stoppen"), |
| 2362 | Workspace / Files | self.folder_root = Gtk.Entry(hexpand=True, placeholder_text=tr("A folder on this computer", "Bu bilgisayardaki bir klasör", |
| 2368 | Workspace / Files | self.folder_choose = self.button(row, tr("Choose folder", "Klasör seç", "Ordner wählen"), self.choose_folder) self.folder_list = self.button(row, tr("List folder", "Klasörü listele", |
| 2370 | Workspace / Files | self.folder_list = self.button(row, tr("List folder", "Klasörü listele", "Ordner listen"), self.list_folder) self.folder_entries = Gtk.ListBox() |
| 2372 | Workspace / Files | self.folder_entries = Gtk.ListBox() self.folder_entries.connect("row-selected", lambda *_: self.refresh_files_buttons()) page.append(self.folder_entries) |
| 2379 | Workspace / Files | self.file_read = self.button(page, tr("Read the selected file", "Seçili dosyayı oku", "Ausgewählte Datei lesen"), self.read_selected_file) self.research_folder = self.research_context = None |
| 2640 | Settings | self.settings_scale = Gtk.ComboBoxText() for value, caption in (("normal", tr("Normal", "Normal", "Normal")), ("large", tr("Large", "Büyük", "Groß"))): |
| 2647 | Settings | self.settings_spoken = Gtk.CheckButton( label=tr("Show the text that will be spoken", "Okunacak metni göster", |
| 2665 | Settings | self.settings_forget = self.button(forget, tr("Forget local choices", "Yerel seçimleri unut", "Lokale Auswahl vergessen"), |
| 2717 | Agent Workshop (HOLD) | self.agents_list = Gtk.ListBox() page.append(self.agents_list) self.refresh_agents_page() |
| 2781 | Research / Catalog | self.source_host = Gtk.Entry(hexpand=True, placeholder_text="huggingface.co") row.append(self.source_host) |
| 2784 | Research / Catalog | self.source_kind = Gtk.ComboBoxText() for value, caption in (("hf", "Hugging Face Hub"), ("http", tr("other", "diğer", "andere"))): self.source_kind.append_text(caption) |
| 2789 | Research / Catalog | self.source_filter = Gtk.Entry(hexpand=True, placeholder_text=tr("filter, e.g. whisper ggml", "süzgeç, ör. whisper ggml", |
| 2794 | Research / Catalog | self.source_register = self.button(row, tr("Register source", "Kaynağı kaydet", "Quelle registrieren"), self.register_source) |
| 2797 | Research / Catalog | self.source_list = Gtk.ListBox() self.source_list.connect("row-selected", lambda *_: self.refresh_source_buttons()) page.append(self.source_list) |
| 2802 | Research / Catalog | self.source_search = self.button(controls, tr("Search the selected source", "Seçili kaynağı ara", "Ausgewählte Quelle suchen"), |
| 2806 | Research / Catalog | self.source_forget = self.button(controls, tr("Forget source", "Kaynağı unut", "Quelle vergessen"), self.forget_source) self.source_record = self.button(controls, tr("Record selected card", |
| 2808 | Research / Catalog | self.source_record = self.button(controls, tr("Record selected card", "Seçili kartı kaydet", "Ausgewählte Karte erfassen"), |
| 2814 | Research / Catalog | self.source_cards = Gtk.ListBox() self.source_cards.connect("row-selected", lambda *_: self.refresh_source_buttons()) page.append(self.source_cards) |
| 3168 | Market / Downloads (transport HOLD) | self.download_list = Gtk.ListBox() self.download_list.connect("row-selected", lambda *_: self.refresh_download_buttons()) page.append(self.download_list) |
| 3173 | Market / Downloads (transport HOLD) | self.download_cancel = self.button(row, tr("Cancel","İptal et","Abbrechen"), self.cancel_download) self.download_resume = self.button(row, tr("Resume","Sürdür","Fortsetzen"), self.resume_download) self.download_discard = self.butt |
| 3174 | Market / Downloads (transport HOLD) | self.download_resume = self.button(row, tr("Resume","Sürdür","Fortsetzen"), self.resume_download) self.download_discard = self.button(row, tr("Discard partial","Kısmını at","Teil verwerfen"), self.discard_download) for entry in li |
| 3175 | Market / Downloads (transport HOLD) | self.download_discard = self.button(row, tr("Discard partial","Kısmını at","Teil verwerfen"), self.discard_download) for entry in list(self.downloads): label = Gtk.Label(label=self.download_line(entry), xalign=0, wrap=True) |

## analysis_ui.py — 5 construction sites
Source: [analysis_ui.py](https://github.com/Tihulu/Tihulu-Voice-Assistant/blob/40dc8f73ad6d5f4daf7cf1afbb3f8b79b687ec12/src/tihulu_jarvis/analysis_ui.py) (blob 811c9a02b9dfb954c195ac9e580572819910838b, 548 split lines).

| Source line | Proposed destination family | Source excerpt (up to 3 lines, truncated) |
|---:|---|---|
| 35 | Chat / artifact inspector | self.choose_button = desktop.button(row, tr("Analyze local CSV", "Yerel CSV analiz et", "Lokale CSV analysieren"), self.choose) self.result_actions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4) |
| 43 | Chat / artifact inspector | self.color = Gtk.ComboBoxText() for token, caption in (("blue", tr("Blue", "Mavi", "Blau")), ("green", tr("Green", "Yeşil", "Grün")), |
| 50 | Chat / artifact inspector | self.recolor_button = desktop.button(result_row, tr("Recolor last chart", "Son grafiği renklendir", "Letztes Diagramm umfärben"), self.recolor) export_row = Gtk.Box(spacing=6) |
| 54 | Chat / artifact inspector | self.export_format = Gtk.ComboBoxText() for token, caption in ( ("svg", tr("Chart (SVG)", "Grafik (SVG)", "Diagramm (SVG)")), |
| 64 | Chat / artifact inspector | self.export_button = desktop.button(export_row, tr( "Export last result", "Son sonucu dışa aktar", "Letztes Ergebnis exportieren"), self.choose_export) |

## chat_files.py — 6 construction sites
Source: [chat_files.py](https://github.com/Tihulu/Tihulu-Voice-Assistant/blob/40dc8f73ad6d5f4daf7cf1afbb3f8b79b687ec12/src/tihulu_jarvis/chat_files.py) (blob dc04c3c9096e675b85af884445ce335b5ab3f40e, 283 split lines).

| Source line | Proposed destination family | Source excerpt (up to 3 lines, truncated) |
|---:|---|---|
| 16 | Chat / workspace files | self.choose_button = ui.button(tools, tr("Explore a local folder", "Yerel klasörü incele", "Lokalen Ordner untersuchen"), self.choose) self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6) |
| 30 | Chat / workspace files | self.entries = Gtk.ComboBoxText() self.panel.append(self.entries) self.read_button = ui.button(self.panel, tr("Preview selected text file", |
| 32 | Chat / workspace files | self.read_button = ui.button(self.panel, tr("Preview selected text file", "Seçilen metin dosyasını önizle", "Ausgewählte Textdatei ansehen"), self.read) self.preview = Gtk.Label(xalign=0, wrap=True, selectable=True) |
| 44 | Chat / workspace files | self.query = Gtk.Entry(hexpand=True, max_length=files.MAX_QUERY, placeholder_text=tr("Find in selected file", "Seçilen dosyada ara", "In gewählter Datei suchen")) |
| 48 | Chat / workspace files | self.search_button = ui.button(search_row, tr("Find", "Ara", "Suchen"), self.search) self.query.connect("activate", lambda *_: self.search()) self.search_result = Gtk.Label(xalign=0, wrap=True, selectable=True) |
| 58 | Chat / workspace files | self.close_button = ui.button(self.panel, tr("Clear local result", "Yerel sonucu temizle", "Lokales Ergebnis löschen"), self.clear) self.entries.connect("changed", lambda *_: self.selection_changed()) |

## Important non-widget actions and state obligations
- desktop.py 502–555: keyboard actions (send, focus search, cancel, hard stop, attach). Preserve explicit keyboard path and focus ownership.
- 724–828: owned picker identity, one active picker, invalidation and attachment context. Context change, expiry, close, late callback and repeated picker must fail closed.
- 829–1053: profile activation, escalation, clone/import/export/delete. Confirm exact revision/context; do not conflate requested/effective permission.
- 1122–1276: transient search and explicit submitted history; clear and end remove stale matches, bounded local history. Conversation export uses owned picker.
- 1277–1546: topbar, disclosure, send and state refresh; never claim connected just from static local badge; show readiness/probe separately.
- 1876–2090, 2971–3376: installed registry, catalog source, download, cancel/resume/discard, update/rollback. Production preview transport is None at startup (around 434); actual transfer authorization/integrity remains HOLD #99. Unregister is not deleting shared model bytes.
- 2090–2210: registered sites and separate GET vs POST consent; do not confuse with live Firefox support.
- 2211–2347: activity task stop, leases, task outcome; distinguish result/report from validated outcome.
- 2385–2594: scoped folder and local result lifetime. Stop watcher and expire retained results; read requires relevant file/folder permission.
- 2627–2703: text scaling, spoken text visibility, keyboard help; forget local choices preserves profiles/audit/market registry. Distinct from deleting chat history.
- 2704–2757: disabled agent capabilities, including OpenCode listing, provider login, agent spawn, remote calls and cost reporting. Do not replace with fake active controls.
- 3957–4022: mute is session state, Stop Speaking does not erase response; Cancel Turn preserves accepted history, End Conversation clears it, Hard Stop drops retained attachment/folder/analysis results plus interrupts. Maintain cancellation/drain and late reply protection; future global cross-session stop needs main-owned runtime contract, not legacy claims.
- analysis_ui.py 76–170 / 171–501: scoped selection/context, cancel/reset, recolor, execution and export; actual result identity binds actions and output. Preserve CSV deterministic analysis, optional speech, four export formats (verify exact enum), separate export approval, no stale file.
- chat_files.py 64–283: scoped folder selection, preview/search, expiry, clear, worker publication check; never render content after scope revoked.

## Known failure regressions to carry forward
From #114 and #79: initialization order on #118 (research widgets missing during early profile activation), idle attachment Hard Stop disabled, expired unsent attachment retained, empty search retaining matches, collapsed search after End retaining snippets; native picker crash cause UNKNOWN, actual COSMIC/Wayland/Jan/Whisper/Piper acceptance pending. These are historical findings, not newly reproduced defects. Design fixes: initialize state before subscriptions; derive sensitivity from trusted active job OR retained scoped result; revoke/expiry removes display and owned picker; separate transient search from submitted history; stale event and callback rejection. No frozen code changes.

## Next evidence required
Expand signal and runtime control inventory, inspect exact tests/gtk source and keyboard map; map every action to typed main-owned intent and fixture scenario. Owner approval #114 before production changes. G1 incomplete; static construction-site coverage only, no live GUI or benchmark. No new upstream dependency or source.
