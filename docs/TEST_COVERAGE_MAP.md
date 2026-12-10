# Test coverage map — the whole product, not only FITS

This package is the full **Tihulu-Jarvis** client: voice and conversation,
project and session records, the measurement engine, simulation, analysis,
Paper Studio, the local Market, accessibility and the desktop adapter. FITS
image statistics are **one** measurement path inside layer 3. This map states,
for every packaged module, which tests cover it and what was actually measured
on this host — nothing else.

## Measured baseline (this host, 9 December 2026)

| Suite | Result |
|---|---|
| Root suite (`PYTHONPATH=src python3 -m unittest discover -s tests`) | **703 tests, OK** (6 skipped: optional scientific runtime) |
| GTK suite (`tests/gtk/`, 3 modules) | **Not collectable on this host**: `Namespace Gtk not available` — GTK 4 PyGObject typelib missing. These tests are CI-measured, not host-measured. |
| Orbit engine reduction after numeric-backend re-initialization | Fixed in `85f28e7` (explicit reduction initial; clean refusal; usage claim measured in a fresh interpreter) |

Nothing on this host was installed or run as the installed application
(`test_installed_walkthrough` is the packaged path only). Physical acceptance
(real microphone, physical keyboard, COSMIC/Wayland session) remains open.

## The twelve layers and where the modules stand

| Layer | State | Modules |
|---|---|---|
| 1 — Conversation and voice | VAR | voice/m1, voice/jan, voice/audio, voice/session, transcript, a11y, states, keys, profiles, routing, settings, model_discovery, readiness, web, search, queries |
| 2 — Project and session | VAR (core) | tasks, locks, files, attachments, chat_files, receipts, disclosure, owned_wait, contracts, resources, agents |
| 3 — Measurement engine | VAR | temperature_engine, temperature_table, selected_csv, fits_image |
| 4 — Simulation | VAR | orbit_engine, orbit_model, orbit_record, orbit_trajectory |
| 5 — Repetition and explanation | VAR | analysis_controller, analysis_export, analysis_intent, analysis_ui |
| 6 — Paper Studio | PARTIAL | manuscript_preview, manuscript_ui, paper_evidence_ui, paper_draft |
| 7 — Writer-side attachment | NOT BUILT | (no module; owner decision open) |
| 8 — Engine Foundry | CONTRACT LANDED | engine_contract (catalog + pins; never runs) |
| 9 — Market | PARTIAL | market, catalog_sources, catalog_fetch, transfer_http |
| 10 — Observatory and Data Lab | CONTRACT LANDED | observatory (six-stage plan; executes nothing) |
| 11 — Compute: SSH/HPC + storage | CONTRACT LANDED | hpc_job (submission is not acceptance) |
| 12 — Agent Workshop | PARTIAL | agents, tasks, mcp_registry (discovery ≠ authorization) |
| Desktop adapter (GTK) | PARTIAL | desktop, analysis_ui, chat_files, manuscript_ui, orbit_card, paper_evidence_ui, temperature_table |

## Per-module test coverage

`tests` column lists the test modules that import or exercise the module.
`GTK-only` means the module is reached through the GTK adapter suite, which
cannot be collected on this host.

| Module | Tests | Status |
|---|---|---|
| a11y | test_a11y, test_desktop | measured (root); GTK part unmeasurable here |
| agents | test_agents, test_desktop | measured (root); GTK part unmeasurable here |
| analysis_controller | test_analysis_controller, test_analysis_export, test_fits_job, test_manuscript_preview, test_orbit_record, test_desktop, test_fits_review | measured (root); GTK part unmeasurable here |
| analysis_export | test_analysis_controller, test_analysis_export, test_fits_job, test_manuscript_preview, test_orbit_record, test_packaged_parity, test_desktop, test_fits_review | measured (root) |
| analysis_intent | test_analysis_intent | measured (root) |
| analysis_ui | test_desktop, test_orbit_card | GTK-only; unmeasurable on this host |
| attachments | test_attachment_turn, test_attachments, test_desktop | measured (root) |
| catalog_fetch | test_catalog_fetch, test_tasks, test_desktop | measured (root) |
| catalog_sources | test_catalog_sources | measured (root) |
| chat_files | test_installed_walkthrough, test_desktop, test_fits_review | measured (root packaged path) |
| contracts | test_contracts | measured (root) |
| desktop | test_installed_walkthrough, test_desktop, test_fits_review | measured (root packaged path) |
| disclosure | test_disclosure, test_profiles, test_states, test_desktop | measured (root) |
| files | test_attachments, test_catalog_sources, test_files, test_fits_image, test_fits_job, test_market, test_temperature_engine, test_transcript, test_desktop, test_fits_review | measured (root) |
| fits_image | test_fits_image, test_packaged_parity | measured (root) |
| keys | test_keys, test_profiles, test_desktop, test_fits_review | measured (root) |
| local_actions | test_local_actions, test_orbit_record | measured (root) |
| locks | test_locks, test_tasks, test_desktop | measured (root) |
| manuscript_preview | test_manuscript_preview, test_desktop | measured (root) |
| manuscript_ui | test_desktop | GTK-only; unmeasurable on this host |
| market | test_catalog_sources, test_ci_triggers, test_conflict_check, test_market, test_transfer_http, test_desktop | measured (root) |
| model_discovery | test_model_discovery, test_desktop | measured (root) |
| orbit_card | test_fits_review, test_orbit_card | GTK-only; unmeasurable on this host |
| orbit_engine | test_orbit_engine, test_orbit_record, test_orbit_trajectory | measured (root) |
| orbit_model | test_orbit_engine, test_orbit_model, test_orbit_record, test_fits_review | measured (root) |
| orbit_record | test_orbit_record | measured (root) |
| orbit_trajectory | test_orbit_trajectory | measured (root) |
| owned_wait | test_owned_wait_deadline, test_r1_consolidated_security | measured (root) |
| paper_evidence_ui | test_desktop | GTK-only; unmeasurable on this host |
| profiles | test_conflict_check, test_disclosure, test_profile_native_text, test_profiles, test_r1_consolidated_security, test_routing, test_routing_table, test_states, test_desktop, test_fits_review, test_orbit_card | measured (root) |
| queries | test_queries, test_desktop | measured (root) |
| readiness | test_readiness, test_desktop | measured (root) |
| receipts | test_receipts, test_desktop, test_fits_review | measured (root) |
| resources | test_audio_resources, test_resources, test_desktop | measured (root) |
| routing | test_routing, test_routing_table | measured (root) |
| search | test_catalog_sources, test_market, test_search, test_desktop | measured (root) |
| selected_csv | test_attachments, test_selected_csv, test_desktop, test_orbit_card | measured (root) |
| settings | test_market, test_orbit_engine, test_preflight, test_readiness, test_session_audio, test_settings, test_desktop, test_fits_review | measured (root) |
| states | test_orbit_engine, test_orbit_model, test_orbit_record, test_preflight, test_states, test_desktop, test_fits_review | measured (root) |
| tasks | test_tasks, test_desktop | measured (root) |
| temperature_engine | test_analysis_export, test_manuscript_preview, test_packaged_parity, test_selected_csv, test_temperature_engine | measured (root) |
| temperature_table | test_temperature_table | measured (root; GTK runtime stubbed by a recording stand-in) |
| manuscript_ui draft button | test_manuscript_draft (tests/gtk) | GTK-only; CI-measured (skipped here) |
| transcript | test_audio_capture_deadline, test_audio_grants, test_audio_stage_deadline, test_session_audio, test_transcript, test_desktop, test_fits_review | measured (root) |
| transfer_http | test_market, test_transfer_http | measured (root) |
| usage | test_conflict_check, test_market, test_usage, test_desktop | measured (root) |
| paper_draft | test_paper_draft | measured (root) |
| paper_draft_items | test_paper_draft_items | measured (root) |
| paper_citations | test_paper_citations | measured (root) |
| paper_bibliography | test_paper_bibliography | measured (root) |
| yardmaster_bridge | test_yardmaster_bridge | measured (root) |
| engine_contract | test_engine_contract | measured (root) |
| observatory | test_observatory | measured (root) |
| observatory_parse | test_observatory_parse | measured (root) |
| observatory_reduce | test_observatory_reduce | measured (root) |
| observatory_visualize | test_observatory_visualize | measured (root) |
| observatory_evidence | test_observatory_evidence, test_chain | measured (root) |
| hpc_job | test_hpc_job | measured (root) |
| hpc_adapter | test_hpc_adapter | measured (root) |
| blender_bridge | test_blender_bridge | measured (root) |
| quality_criteria | test_quality_criteria | measured (root) |
| project_memory | test_project_memory | measured (root) |
| (tools) memory_seed | test_memory_seed, incl. the real 472-record archive seed | measured (root) |
| mcp_registry | test_mcp_registry | measured (root) |
| voice/audio | test_audio_capture_deadline, test_audio_grants, test_audio_resources, test_audio_stage_deadline, test_cancellation, test_local_actions, test_preflight, test_r1_consolidated_security, test_session_audio, test_desktop | measured (root); physical microphone open |
| voice/jan | test_analysis_intent, test_attachment_turn, test_contracts, test_disclosure, test_jan, test_jan_effect_deadline, test_market, test_profiles, test_routing, test_routing_table, test_desktop, test_fits_review, test_orbit_card | measured (root) |
| voice/m1 | 50 test modules (conversation core) | measured (root) |
| voice/session | test_agents, test_analysis_controller, test_attachment_turn, test_cancellation, test_history_route, test_manuscript_preview, test_session_audio, test_desktop, test_fits_review, test_orbit_card | measured (root) |
| web | test_web | measured (root) |

## Open items this map deliberately does not claim

- GTK adapter modules (`desktop`, `analysis_ui`, `chat_files`, `manuscript_ui`,
  `orbit_card`, `paper_evidence_ui`, `temperature_table`) are CI-measured; this
  host cannot import GTK 4.
- `temperature_table` is now covered by `tests/test_temperature_table.py`
  (host-measured against a recording Gtk stand-in; the real GTK adapter
  remains CI-measured).
- Layers 8, 10, 11 and the tool half of 12 now have first contract units
  (engine_contract, observatory, hpc_job, mcp_registry) that plan or pin but
  never execute; their adapters and gates follow in the roadmap's order.
- Layer 7 (writer-side attachment) remains deliberate closed-scenario only.
Repository tools: `tools/release_record.py` (measured; 6 tests).
