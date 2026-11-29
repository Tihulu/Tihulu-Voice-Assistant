# Legacy dynamic GUI observation inventory

Frozen production preview #138, exact 40dc8f73ad6d5f4daf7cf1afbb3f8b79b687ec12. Generated from literal one-line member-call occurrences; not AST, not complete callbacks, not runtime instance count, not proof of parity. Provisional destination bands by source line, need individual confirmation. Preserves source line anchors; helper button and repeated loop sites each count once. No code changes.

- desktop.py blob 3cee01973d777aacf02e583fce6ab244665c2ac3; 4433 split lines
- analysis_ui.py blob 811c9a02b9dfb954c195ac9e580572819910838b; 548 split lines
- chat_files.py blob dc04c3c9096e675b85af884445ce335b5ab3f40e; 283 split lines

{"connect":49,"set_sensitive":69,"set_visible":15,"add_controller":1,"set_active":16}; 150 rows. Adjacent multiline arguments, indirect callbacks, generated rows, keyboard binding table, external modules, dynamic state and runtime tests require follow-up.

| Module | Line | Call | Proposed destination | Source |
|---|---:|---|---|---|
| desktop.py | 224 | connect | Chat / session / model setup | self.quick_stop.connect("clicked", lambda *_: self.hard_stop()) |
| desktop.py | 225 | set_sensitive | Chat / session / model setup | self.quick_stop.set_sensitive(False) |
| desktop.py | 270 | connect | Chat / session / model setup | self.search_panel.connect("notify::expanded", lambda *_: self.run_search()) |
| desktop.py | 287 | connect | Chat / session / model setup | self.search_entry.connect("changed", lambda *_: self.run_search()) |
| desktop.py | 288 | connect | Chat / session / model setup | self.search_entry.connect("activate", lambda *_: self.run_search(remember=True)) |
| desktop.py | 289 | connect | Chat / session / model setup | self.search_results.connect("row-selected", lambda *_: self.show_match()) |
| desktop.py | 311 | connect | Chat / session / model setup | self.entry.connect("activate",lambda *_:self.send_text()) |
| desktop.py | 312 | connect | Chat / session / model setup | self.entry.connect("changed", lambda *_: self.refresh_send()) |
| desktop.py | 320 | set_visible | Chat / session / model setup | self.remove_attachment_button.set_visible(False) |
| desktop.py | 328 | connect | Chat / session / model setup | self.mute.connect("toggled", self.toggle_mute) |
| desktop.py | 366 | connect | Chat / session / model setup | self.models.connect("changed", self.select_model) |
| desktop.py | 373 | connect | Chat / session / model setup | self.url.connect("changed", lambda *_:self.forget_inventory()) |
| desktop.py | 395 | connect | Chat / session / model setup | self.model_candidates.connect("changed", lambda *_: self.refresh_model_scan()) |
| desktop.py | 396 | connect | Chat / session / model setup | self.model_kind.connect("changed", lambda *_: self.refresh_model_scan()) |
| desktop.py | 453 | connect | Chat / session / model setup | self.win.connect("close-request",self.close) |
| desktop.py | 521 | add_controller | Chat / session / model setup | widget.add_controller(controller) |
| desktop.py | 559 | connect | Privacy / picker / profiles | b.connect("clicked",lambda *_: callback()) |
| desktop.py | 585 | connect | Privacy / picker / profiles | self.profile_list.connect("row-selected", lambda *_: self.refresh_profile_buttons()) |
| desktop.py | 603 | connect | Privacy / picker / profiles | self.audit_action.connect("changed", lambda *_: self.refresh_audit()) |
| desktop.py | 604 | connect | Privacy / picker / profiles | self.audit_decision.connect("changed", lambda *_: self.refresh_audit()) |
| desktop.py | 609 | set_active | Privacy / picker / profiles | picker.set_active(0) |
| desktop.py | 662 | set_active | Privacy / picker / profiles | box.set_active(max(0, values.index(keep) if keep in values else 0)) |
| desktop.py | 693 | set_sensitive | Privacy / picker / profiles | w.set_sensitive(not self.busy and chosen is not None) |
| desktop.py | 694 | set_sensitive | Privacy / picker / profiles | self.profile_list.set_sensitive(not self.busy) |
| desktop.py | 776 | connect | Privacy / picker / profiles | self.owned_picker_handler = dialog.connect("response", dispatch) |
| desktop.py | 785 | set_visible | Privacy / picker / profiles | self.remove_attachment_button.set_visible(False) |
| desktop.py | 801 | set_visible | Privacy / picker / profiles | self.remove_attachment_button.set_visible(True) |
| desktop.py | 820 | set_sensitive | Privacy / picker / profiles | self.remove_attachment_button.set_sensitive(not self.busy) |
| desktop.py | 921 | connect | Privacy / picker / profiles | dialog.connect("close-request", lambda *_: self.forget_confirmation(dialog) or False) |
| desktop.py | 1156 | connect | Chat / search / readiness / policy | row.connect("activate", lambda *_: self.show_match()) |
| desktop.py | 1188 | connect | Chat / search / readiness / policy | row.connect("activate", self.activate_search_history) |
| desktop.py | 1190 | set_visible | Chat / search / readiness / policy | self.search_history_label.set_visible(bool(self.cfg.get("search_history"))) |
| desktop.py | 1191 | set_sensitive | Chat / search / readiness / policy | self.search_forget.set_sensitive(bool(self.cfg.get("search_history"))) |
| desktop.py | 1398 | set_sensitive | Chat / search / readiness / policy | self.send.set_sensitive(not self.busy and (connected or (local and direct))) |
| desktop.py | 1402 | set_visible | Chat / search / readiness / policy | self.setup.set_visible(not connected) |
| desktop.py | 1403 | set_sensitive | Chat / search / readiness / policy | self.return_to_chat.set_sensitive(not self.busy and connected) |
| desktop.py | 1421 | set_sensitive | Chat / search / readiness / policy | self.setup_connect.set_sensitive(not self.busy) |
| desktop.py | 1447 | set_sensitive | Chat / search / readiness / policy | self.search_entry.set_sensitive(not self.busy) |
| desktop.py | 1448 | set_sensitive | Chat / search / readiness / policy | self.search_clear.set_sensitive(not self.busy) |
| desktop.py | 1449 | set_sensitive | Chat / search / readiness / policy | self.search_submit.set_sensitive(not self.busy) |
| desktop.py | 1450 | set_sensitive | Chat / search / readiness / policy | self.search_history.set_sensitive(not self.busy) |
| desktop.py | 1452 | set_sensitive | Chat / search / readiness / policy | self.export_chat.set_sensitive(not self.busy and bool(self.session.history)) |
| desktop.py | 1453 | set_sensitive | Chat / search / readiness / policy | self.attach.set_sensitive(not self.busy and self.cfg["llm"] in self.inventory) |
| desktop.py | 1454 | set_sensitive | Chat / search / readiness / policy | self.entry.set_sensitive(not self.busy) |
| desktop.py | 1495 | set_sensitive | Chat / search / readiness / policy | self.talk.set_sensitive(not self.busy and connected and voice_ready) |
| desktop.py | 1496 | set_sensitive | Chat / search / readiness / policy | self.stop.set_sensitive(self.stage in ("synthesizing","speaking") and self.playback is not None) |
| desktop.py | 1498 | set_sensitive | Chat / search / readiness / policy | self.mute.set_sensitive(not self.busy or self.playback is not None) |
| desktop.py | 1499 | set_sensitive | Chat / search / readiness / policy | self.finish_btn.set_sensitive(self.stage=="listening" and self.finish is not None) |
| desktop.py | 1500 | set_sensitive | Chat / search / readiness / policy | self.cancel.set_sensitive(self.busy) |
| desktop.py | 1501 | set_sensitive | Chat / search / readiness / policy | self.hard.set_sensitive(self.busy) |
| desktop.py | 1503 | set_sensitive | Chat / search / readiness / policy | self.quick_stop.set_sensitive(self.busy or self.owned_picker is not None) |
| desktop.py | 1507 | set_sensitive | Chat / search / readiness / policy | self.hard.set_sensitive(self.busy or analysis_live) |
| desktop.py | 1508 | set_sensitive | Chat / search / readiness / policy | self.quick_stop.set_sensitive(self.busy or analysis_live) |
| desktop.py | 1512 | set_sensitive | Chat / search / readiness / policy | self.hard.set_sensitive(True) |
| desktop.py | 1513 | set_sensitive | Chat / search / readiness / policy | self.quick_stop.set_sensitive(True) |
| desktop.py | 1518 | set_visible | Chat / search / readiness / policy | self.finish_btn.set_visible(self.finish_btn.get_sensitive()) |
| desktop.py | 1519 | set_visible | Chat / search / readiness / policy | self.stop.set_visible(self.stop.get_sensitive()) |
| desktop.py | 1520 | set_visible | Chat / search / readiness / policy | self.cancel.set_visible(self.cancel.get_sensitive()) |
| desktop.py | 1521 | set_visible | Chat / search / readiness / policy | self.hard.set_visible(self.hard.get_sensitive()) |
| desktop.py | 1524 | set_sensitive | Chat / search / readiness / policy | w.set_sensitive(not self.busy) |
| desktop.py | 1526 | set_sensitive | Chat / search / readiness / policy | self.transcribe_button.set_sensitive(not self.busy and transcribe_ready) |
| desktop.py | 1528 | set_sensitive | Chat / search / readiness / policy | self.chat_transcribe.set_sensitive(not self.busy and transcribe_ready) |
| desktop.py | 1541 | set_sensitive | Chat / search / readiness / policy | self.test_chat_button.set_sensitive(connected) |
| desktop.py | 1544 | set_sensitive | Chat / search / readiness / policy | widget.set_sensitive(lang in voices_present and allowed |
| desktop.py | 1573 | set_active | Compute | self.resource_profile.set_active(resources.PROFILE_IDS.index(chosen)) |
| desktop.py | 1574 | connect | Compute | self.resource_profile.connect("changed", self.choose_resource_profile) |
| desktop.py | 1590 | connect | Compute | self.resource_threads.connect("value-changed", self.choose_resource_profile) |
| desktop.py | 1606 | set_active | Compute | self.resource_gpu.set_active(resources.GPUS.index(stored_gpu)) |
| desktop.py | 1607 | connect | Compute | self.resource_gpu.connect("changed", self.choose_resource_profile) |
| desktop.py | 1616 | set_active | Compute | self.resource_warm.set_active(self.effective_resource().keep_warm) |
| desktop.py | 1617 | connect | Compute | self.resource_warm.connect("toggled", self.choose_resource_profile) |
| desktop.py | 1621 | connect | Compute | self.resource_idle.connect("value-changed", self.choose_resource_profile) |
| desktop.py | 1847 | set_active | Models | self.models.set_active(self.inventory.index(model_id)) |
| desktop.py | 1896 | set_active | Market | self.market_filter.set_active(0) |
| desktop.py | 1897 | connect | Market | self.market_filter.connect("changed", lambda *_: self.build_market_page()) |
| desktop.py | 1900 | connect | Market | self.market_list.connect("row-selected", lambda *_: self.refresh_market_buttons()) |
| desktop.py | 1927 | connect | Market | item.connect("activate", lambda *_: self.use_selected_card()) |
| desktop.py | 1963 | connect | Market | self.catalog_search.connect("search-changed", lambda *_: self.refresh_catalog()) |
| desktop.py | 1969 | set_active | Market | self.catalog_filter.set_active(0) |
| desktop.py | 1970 | connect | Market | self.catalog_filter.connect("changed", lambda *_: self.refresh_catalog()) |
| desktop.py | 1973 | connect | Market | self.catalog_list.connect("row-selected", lambda *_: self.refresh_catalog_buttons()) |
| desktop.py | 1982 | connect | Market | self.catalog_url.connect("activate", lambda *_: self.fetch_catalog()) |
| desktop.py | 1986 | connect | Market | self.catalog_hosts.connect("changed", lambda *_: self.remember_hosts()) |
| desktop.py | 2048 | set_sensitive | Market | w.set_sensitive(not self.busy and chosen and self.catalog.verified) |
| desktop.py | 2049 | set_sensitive | Market | self.catalog_list.set_sensitive(not self.busy) |
| desktop.py | 2050 | set_sensitive | Market | self.catalog_load.set_sensitive(not self.busy) |
| desktop.py | 2116 | connect | Sources / web targets | self.web_targets.connect("row-selected", lambda *_: self.refresh_web_buttons()) |
| desktop.py | 2150 | set_active | Sources / web targets | self.web_submit.set_active(False) |
| desktop.py | 2179 | set_sensitive | Sources / web targets | self.web_read.set_sensitive(not self.busy and chosen is not None) |
| desktop.py | 2180 | set_sensitive | Sources / web targets | self.web_submit_btn.set_sensitive(not self.busy and chosen is not None) |
| desktop.py | 2181 | set_sensitive | Sources / web targets | self.web_forget.set_sensitive(chosen is not None) |
| desktop.py | 2325 | set_sensitive | Activity | self.activity_stop.set_sensitive(bool(self.board.busy())) |
| desktop.py | 2373 | connect | Research / scoped files | self.folder_entries.connect("row-selected", lambda *_: self.refresh_files_buttons()) |
| desktop.py | 2382 | connect | Research / scoped files | self.folder_root.connect("changed", lambda *_: self.clear_folder_view()) |
| desktop.py | 2412 | set_sensitive | Research / scoped files | self.file_read.set_sensitive(readable) |
| desktop.py | 2421 | set_sensitive | Research / scoped files | self.hard.set_sensitive(bool(active)) |
| desktop.py | 2422 | set_sensitive | Research / scoped files | self.quick_stop.set_sensitive(bool(active)) |
| desktop.py | 2423 | set_visible | Research / scoped files | self.hard.set_visible(bool(active)) |
| desktop.py | 2548 | connect | Research / scoped files | row.connect("activate", lambda *_: self.read_selected_file()) |
| desktop.py | 2554 | set_sensitive | Research / scoped files | self.file_read.set_sensitive(not self.busy and row is not None and not row.entry.directory |
| desktop.py | 2645 | set_active | Settings | self.settings_scale.set_active(0 if self.cfg.get("text_scale") != "large" else 1) |
| desktop.py | 2646 | connect | Settings | self.settings_scale.connect("changed", self.choose_text_scale) |
| desktop.py | 2652 | set_active | Settings | self.settings_spoken.set_active(bool(self.cfg.get("show_spoken_text"))) |
| desktop.py | 2653 | connect | Settings | self.settings_spoken.connect("toggled", self.choose_spoken_text) |
| desktop.py | 2688 | set_active | Settings | self.settings_scale.set_active(0) |
| desktop.py | 2689 | set_active | Settings | self.settings_spoken.set_active(False) |
| desktop.py | 2751 | set_sensitive | Agent features HOLD | row.set_sensitive(False) |
| desktop.py | 2787 | set_active | Sources / catalog | self.source_kind.set_active(0) |
| desktop.py | 2798 | connect | Sources / catalog | self.source_list.connect("row-selected", lambda *_: self.refresh_source_buttons()) |
| desktop.py | 2815 | connect | Sources / catalog | self.source_cards.connect("row-selected", lambda *_: self.refresh_source_buttons()) |
| desktop.py | 2879 | set_sensitive | Sources / catalog | self.source_search.set_sensitive(not self.busy and chosen is not None) |
| desktop.py | 2880 | set_sensitive | Sources / catalog | self.source_forget.set_sensitive(chosen is not None) |
| desktop.py | 2881 | set_sensitive | Sources / catalog | self.source_record.set_sensitive(not self.busy and card is not None) |
| desktop.py | 3025 | set_sensitive | Market / downloads | w.set_sensitive(not self.busy and chosen is not None) |
| desktop.py | 3026 | set_sensitive | Market / downloads | self.market_list.set_sensitive(not self.busy) |
| desktop.py | 3037 | set_sensitive | Market / downloads | self.market_fetch.set_sensitive(ready) |
| desktop.py | 3044 | set_sensitive | Market / downloads | self.market_rollback.set_sensitive(not self.busy and bool(revisions)) |
| desktop.py | 3053 | set_sensitive | Market / downloads | self.market_update.set_sensitive(not self.busy and updatable) |
| desktop.py | 3089 | set_active | Market / downloads | self.models.set_active(self.inventory.index(self.cfg["llm"])) |
| desktop.py | 3169 | connect | Market / downloads | self.download_list.connect("row-selected", lambda *_: self.refresh_download_buttons()) |
| desktop.py | 3207 | set_sensitive | Market / downloads | self.download_cancel.set_sensitive(self.in_flight()) |
| desktop.py | 3208 | set_sensitive | Market / downloads | self.download_resume.set_sensitive(self.resumable()) |
| desktop.py | 3209 | set_sensitive | Market / downloads | self.download_discard.set_sensitive(self.resumable()) |
| desktop.py | 3406 | set_sensitive | Voice / model readiness | self.model_scan.set_sensitive(idle and local) |
| desktop.py | 3408 | set_visible | Voice / model readiness | widget.set_visible(current and bool(result.candidates)) |
| desktop.py | 3409 | set_sensitive | Voice / model readiness | widget.set_sensitive(idle and current and (matches if widget is self.model_candidate_choose else True)) |
| desktop.py | 3883 | set_active | Runtime / session lifecycle | self.models.set_active(models.index(previous)) |
| desktop.py | 4120 | set_visible | Runtime / session lifecycle | self.remove_attachment_button.set_visible(True) |
| desktop.py | 4121 | set_sensitive | Runtime / session lifecycle | self.remove_attachment_button.set_sensitive(True) |
| desktop.py | 4406 | connect | Runtime / session lifecycle | app.connect("activate",activate) |
| analysis_ui.py | 132 | set_sensitive | Research / analysis and export | self.choose_button.set_sensitive(enabled) |
| analysis_ui.py | 133 | set_visible | Research / analysis and export | self.result_actions.set_visible(self.last is not None) |
| analysis_ui.py | 134 | set_sensitive | Research / analysis and export | self.color.set_sensitive(enabled and self.last is not None) |
| analysis_ui.py | 135 | set_sensitive | Research / analysis and export | self.recolor_button.set_sensitive(enabled and self.last is not None) |
| analysis_ui.py | 136 | set_sensitive | Research / analysis and export | self.export_button.set_sensitive(enabled and self.last is not None) |
| analysis_ui.py | 137 | set_sensitive | Research / analysis and export | self.export_format.set_sensitive(enabled and self.last is not None) |
| analysis_ui.py | 216 | connect | Research / analysis and export | self.handler = dialog.connect("response", response) |
| analysis_ui.py | 457 | connect | Research / analysis and export | self.handler = dialog.connect("response", response) |
| chat_files.py | 49 | connect | Chat / scoped files | self.query.connect("activate", lambda *_: self.search()) |
| chat_files.py | 57 | connect | Chat / scoped files | self.query.connect("changed", lambda *_: self.query_changed()) |
| chat_files.py | 60 | connect | Chat / scoped files | self.entries.connect("changed", lambda *_: self.selection_changed()) |
| chat_files.py | 79 | set_visible | Chat / scoped files | self.panel.set_visible(False) |
| chat_files.py | 80 | set_sensitive | Chat / scoped files | self.read_button.set_sensitive(False) |
| chat_files.py | 107 | set_sensitive | Chat / scoped files | self.choose_button.set_sensitive(idle and local) |
| chat_files.py | 114 | set_sensitive | Chat / scoped files | self.entries.set_sensitive(idle) |
| chat_files.py | 115 | set_sensitive | Chat / scoped files | self.close_button.set_sensitive(not ui.busy) |
| chat_files.py | 117 | set_sensitive | Chat / scoped files | self.read_button.set_sensitive(ready) |
| chat_files.py | 118 | set_sensitive | Chat / scoped files | self.query.set_sensitive(ready) |
| chat_files.py | 119 | set_sensitive | Chat / scoped files | self.search_button.set_sensitive(ready and bool(self.query.get_text().strip())) |
| chat_files.py | 212 | set_visible | Chat / scoped files | self.panel.set_visible(True) |
