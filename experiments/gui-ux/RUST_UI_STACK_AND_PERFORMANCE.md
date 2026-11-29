# Rust-first GUI toolkit research and performance design
2026-11-29 | #667, #114, #79 | proposed, not implemented.
GUI branch parent 022a2b6a41db4d7f6563f44e7c8178f37ba447d2, original base #666 c46dd312109bc950f30143d9359362cedfcff767. Main now reports #668 fe7741af32903e48b6e11c508fecad066645a23d, unverified CI by GUI; no rebase or shared file edits without coordination. Owner favors Rust for performance. Retain AGPL-3.0-only project license, existing accepted preview #138 and physical HOLD.

## Framework selection (research, not benchmark)
- Primary candidate gtk4-rs + libadwaita-rs: Rust app/controller, native GTK C toolkit underneath, accessible widgets, GIO actions, adaptive split views, existing GTK migration and test continuity, list recycling, tab transfer. System GTK/Adwaita ABI floor, Wayland focus/picker, NVIDIA render backend, variable height chat, tab group customization and high-DPI physical tests required.
- Relm4 optional architectural layer: Elm-style GTK components and message flow, only adopt if small prototype reduces complexity, no duplicate runtime or unnecessary dependency.
- Strong challenger libcosmic: COSMIC-native design and iced-based Rust stack, test actual target package support, keyboard/IME/a11y, complex editor/table/chat, detach/reattach and cross-desktop packaging. No assumption it is faster or more accessible than GTK. Iced standalone candidate if libcosmic integration or dependency burden fails.
- GPUI: Zed GPU UI reference, dense developer tooling and text rendering; inspect API stability, accessibility, IME, Linux rendering, packaging and exact crate license (not all Zed source is same license). Optional isolated comparison only.
- Slint: declarative toolkit with multiple license choices, exact obligations and AGPL/GPL combined distribution require review before use. Rich chat, native multiwindow, accessible editing and table behavior need proof.
- egui: immediate-mode technical instrument panels, useful standalone reference for scientific viewers; not default whole product, Linux screen-reader support needs actual probe. Do not mix toolkits in main window without verified integration.
- Tauri: system WebView + Rust core, no bundled Chromium required but still WebView; not primary native Linux route given owner preference. Optional cross-platform client only with owner decision and review.
- Leptos and Dioxus web mode: evaluate for browser/mobile shared typed protocol and semantic DOM. Do not force native desktop into browser or reuse entire UI widget tree. Browser microphone secure context, reconnect and pairing gates unchanged.
- Other research backlog: Floem, Xilem/Masonry, Freya, Makepad, Qt/QML bindings; investigate only if primary/challenger fail hard requirements. No claim about current stability, license or performance for these unreviewed candidates.

## Capability-specific libraries
Use existing core interfaces and versioned read projections/typed intent, not a parallel GUI core. Candidate list is optional, no dependencies added.
- Native shell: GTK4/GDK/GIO/GLib, libadwaita TabView/TabBar and adaptive splits, native text/selection/IME, theme and keyboard; Relm4 only if useful.
- Rich conversation: pulldown-cmark -> constrained typed blocks -> native widgets; raw HTML, remote images and arbitrary JS not executed; safe URL handling, copy code, table and citations. Incremental parser/cache only for changing tail; stable selection and scroll.
- Tables/history/market: GTK ListView/ColumnView recycled rows, server-side paging/query and bounded cache. Arrow/Polars only via existing data engine/interface if approved; lazy queries and bounded batches; no full dataset or duplicate model in GUI memory.
- Charts: Plotters/Cairo/SVG or native snapshot for static export and moderate plots; optional wgpu isolated renderer for massive scatter/orbits/FITS previews only if profiling warrants; tile/LOD/cancel, accessible summary/table, full fidelity original retained, CPU fallback. GPU memory reserved for inference via shared budget; no automatic heavy GPU initialization.
- Code, terminal, rich editing candidates: GtkSourceView 5 bindings, syntect or tree-sitter for safe highlighting, VTE4 bindings for authorized existing terminal, diff review. These remain unverified research backlog until exact binding/package/license checks; no direct shell from UI.
- Settings, i18n, file dialogs, media, icons: GLib/gettext or Fluent, XDG desktop portal via existing broker/ashpd, native picker, PipeWire/GStreamer through existing media adapter, symbolic icon set/optional Lucide only after license audit. No new grants, automatic capture or direct process launch from UI. Candidate backlog pending exact checks.
- Browser UI: Leptos fine-grained reactive DOM candidate; share protocol schema, typed blocks, translations, design tokens, fixture scenarios; accessibility/keyboard/touch, no local private cache by default. Dioxus alternative, not selected.
- No new scheduler, inference, storage, shell, credential or permission implementation. Rust view adapter submits only existing authorized intents; read-only fixture until contract agreed.

## Performance architecture
Main/UI thread owns widgets and dispatch only. Workers perform parsing, sorting, decoding and I/O under bounded queues; coalesce noncritical progress events by frame, never coalesce away approval/revoke/terminal events. Preserve monotonic event/attempt identities. On overflow request authoritative resync rather than silently dropping state; avoid duplicate jobs. Use immutable snapshots/deltas, page/viewport windowing, cancellation/generation checks, lazy portal mount, lazy thumbnails, LRU bounded cache, backpressure, explicit subscription cleanup. No polling every widget, no entire transcript reparse or UI rebuild per token, no blocking I/O on UI thread. Model/voice/task stop actions routed to authoritative owner; UI displays pending/confirmed/drained. Cross-window tabs reuse session and job references, not duplicate inference. Avoid GPU use when idle; animations opt-in/reduced motion and rendering only as needed. CPU fallback, actual GPU driver behavior and memory pressure verified. Maintain usable offline mode, no forced downloads. Render scientific figures and logs from trusted artifacts, not executable model output.

## Proposed benchmark protocol — no measured values
Compare existing Python/GTK baseline, Rust GTK shell and libcosmic challenger using same synthetic data, equivalent functionality and native release builds. Run separate fixture executables, no network or real effects. Record target OS, GPU/driver, renderer, display Hz/scaling, versions/lockfile, CPU governor, warm/cold, PSS/RSS, CPU, GPU/VRAM and input-to-paint latency percentiles, repeated runs (>=10 for startup; >=3 for long flows). Report medians/p95 and limitations, not vendor benchmarks. On owner COSMIC/Wayland RTX 5080 and a lower-end CPU-only Linux target (proposed), compare same features. Headless/CI functional results not physical latency evidence.
Targets to calibrate, not contractual guarantees:
P01 ready-to-interact warm startup <= 1s, cold <= 2s on owner target, excluding first configuration/model load; separately measure both.
P02 idle UI CPU <= 1% of one logical core average after stabilization, UI-only PSS <=150 MiB target excluding engines, explain shared libs and GPU memory.
P03 p95 input-to-present <= 50ms during synthetic stream, p95 frame <=16.7ms at 60Hz under representative scroll where supported, report missed frames; no latency promises for model output.
P04 synthetic 50,000 message history (paginated), 20 tabs, 500 events/s burst with event coalescing; selection/scroll preserved, no stale task/approval state, no duplicate commands, bounded memory after open/close loops.
P05 1 million row synthetic table (viewport, not all rows mounted), million-point scatter with explicit LOD and full-data export; query time separately from render; correct row count/filter/unit provenance.
P06 10 concurrent fixture jobs + voice transcript + stream, no UI deadlock; Hard Stop intent acknowledged by UI immediately (target <=100ms), actual runtime cancellation/drain separately measured and never optimistic.
P07 repeated open/close/detach/reconnect (100 cycles), no leaked subscriptions or active view jobs; report retained memory after idle and allocator behavior.
P08 software renderer, GPU pressure during local inference, network loss, large font / screen reader / keyboard / EN-TR-DE IME; correct behavior more important than frame metrics.
Hard gates: no feature loss, no regressions in picker/approval/cancel/session isolation, no false ready/accepted state, no cross-project disclosure, keyboard and accessibility path, actual package floor, no UI-induced effect. Benchmark target miss is recorded and profiled, not hidden or automatically waived. Decide based on feature parity and measurements, not language purity or one microbenchmark.

## Migration sequence
1. Inventory actual current GTK controls and tests (G1), pin exact base; ask main for typed interface owner and revision/availability/event semantics.
2. Define component inventory, screen/action/state map and common tokens; separate fixture model from actual runtime; build same vertical slice (chat, picker fixture, table, tab, inspector, stop) in primary and optional challenger, only after dependency review.
3. Compare benchmarks and accessibility, owner chooses visual design; no replacement of frozen production preview.
4. Incremental Rust GTK shell consuming existing Rust core/read projections and isolated validated Python scientific/audio engines; keep legacy path until parity demonstrated. Do not rewrite performant validated C/C++/Fortran/Python numerical kernels solely for language count.
5. Expand native portals in verified slices, then responsive web/mobile client on same authorized protocol, no native webview mandate. Shared docs, package and license changes coordinated with main.
6. Exact head CI, independent boundary review, physical Wayland/IME/GPU/voice, acceptance and release gates.

## Research-only upstream acknowledgement register (this branch)
All entries inspected through upstream docs/search excerpts on 2026-11-29; no code copied, no package installed, no dependency adopted. Exact release/commit and full SPDX/transitive review pending before use. Existing project acknowledgements remain authoritative; merge these entries only in coordinated successor.
- gtk-rs community / GTK & GNOME: https://gtk-rs.org/gtk4-rs/stable/latest/docs/gtk4/ ; https://docs.gtk.org/gtk4/section-list-widget.html ; https://gnome.pages.gitlab.gnome.org/libadwaita/doc/main/adaptive-layouts.html ; https://gnome.pages.gitlab.gnome.org/libadwaita/doc/main/class.TabView.html . Rust bindings MIT stated upstream; underlying libraries separately licensed, audit.
- Relm4 community: https://github.com/Relm4/Relm4 ; native GTK composition, license pending.
- System76/COSMIC community: https://pop-os.github.io/libcosmic-book/ ; https://github.com/pop-os/libcosmic ; Rust MVU and desktop integration, license exact tree pending.
- Héctor Ramón Jiménez and iced contributors: https://github.com/iced-rs/iced ; current upstream manifest lists MIT; exact release pending.
- Zed/GPUI contributors: https://github.com/zed-industries/gpui ; https://github.com/zed-industries/zed/blob/main/crates/gpui/Cargo.toml ; inspected crate manifest Apache-2.0, separate tree/release audit.
- Slint contributors: https://github.com/slint-ui/slint/blob/master/LICENSE.md ; GPLv3 and alternate terms, exact compatibility and distribution review pending.
- Emil Ernerfeldt and egui contributors: https://github.com/emilk/egui ; https://github.com/emilk/egui/blob/main/docs/accessibility.md ; license exact release pending.
- Tauri community: https://github.com/tauri-apps/tauri/blob/dev/ARCHITECTURE.md ; WebView architecture, license pending.
- Leptos community: https://github.com/leptos-rs/leptos ; fine-grained web UI, exact release/license pending.
- Plotters community: https://docs.rs/plotters/latest/plotters/ ; Cairo/SVG/bitmap plotting, license pending.
- Rust Graphics Mages / wgpu: https://github.com/gfx-rs/wgpu ; graphics API, exact release/license pending.
- Apache Arrow community: https://github.com/apache/arrow-rs ; typed columnar data, exact release/license review pending.
- Polars community: https://docs.pola.rs/user-guide/concepts/streaming/ ; bounded/lazy data pipelines, license pending.
- pulldown-cmark community: https://github.com/pulldown-cmark/pulldown-cmark ; CommonMark parsing, license pending.
- Rusty File Dialog community: https://github.com/PolyMeilex/rfd ; picker comparison only, license pending; existing portal contract preferred.
No benchmark or dependency acceptance, no native implementation. G2 research subtask completed as document only, G1/G4-G7 open. Do not inflate original #79 ledger.
