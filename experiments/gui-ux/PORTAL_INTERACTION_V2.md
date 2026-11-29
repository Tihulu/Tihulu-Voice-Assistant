# GUI-UX V2 portal interaction checkpoint
2026-11-29. Dedicated GUI workstream #667. Prior GUI checkpoint 032bb381be29da73e010d02345629b6553bc97df; main #669 f0487ab94061597b77b0f8fd4293fa63728c00b6 read from #79, CI not verified by GUI. Existing frozen #138 and original #79 ledger unchanged. AGPL-3.0-only project code; no shared paths changed.

## UX portal contract (proposed, not runtime capability)
All surfaces use the same session identity, policy stamp and authoritative job/attempt observations. UI draft state is distinct from effective configuration. Each read projection needs status (unconfigured, probing, available, unsupported, denied, held, disconnected, stale, error), revision, source/evidence, scope and safe retry hint. Unknown is never success. View/layout changes cannot change effective grants, route, model, storage, resources or job identity. An action requires exact session/project/target/revision/operation and explicit core receipt; no effect from rendering. The following matrix is a GUI design supplement, not a second API or a policy implementation.

| Portal | Read view | Draft/intent | Critical negative state / recovery |
|---|---|---|---|
| Chat & Voice | turn, speech/capture state, attachment and artifact lineage | send, separate stop speech/cancel/end/Hard Stop, contextual local tools | stale picker/attachment, invalidated turn; clear retained results and show actual drain |
| Workspaces | project, session, view identity and active jobs | open, pin, group, detach/rejoin, link scoped root | view close not job cancel; denied root, orphaned or stale view |
| Science | dataset/units, source verification, figure/provenance, notebook/checkpoint | propose analysis, inspect method, export with scope | missing units/DOI/engine, partial fit, no fabricated source or evidence |
| Agent Workshop | team preset, DAG/task/attempt, coordinator, model/host, budgets | preview/edit proposal, bounded approval | proposal not dispatch; dependency receipt missing, budget unavailable, stale revision |
| Engine Foundry | version, manifest, capability, review evidence | propose adapter/review, publish only when accepted | unsupported operation, missing license/digest/test; no fake activation |
| Market | catalog, installed vs discovered, transport, storage, dependencies | filter/search, review install/update/rollback proposal | missing source/integrity/space, no auto downloads; preserve existing #99 HOLD |
| Connections | endpoint/account readiness, route eligibility, scope/expiry | explicit probe/connect/test/revoke via core | expired/unconfigured/disconnected, no silent fallback, no secrets in chat |
| Privacy | requested/effective rule, blocking layer, active scope, expiry | propose changes, approve/reject/revoke exact scope | stale/consumed consent denied, clear retained results and drain; UI not OS authority |
| Compute | local/remote host, resource/queue/lease and measured/estimated budget | choose draft target/thread proposal, reserve via runtime | unavailable telemetry, host mismatch, denied transfer, actual checkpoint verification |
| Storage | root identity, shared references, capacity/cache | review staged move/backup/export/remove | unknown free space, mounted root changed, active reference, no irreversible surprise |
| Tasks | current attempt, pending dependency/approval/resource, outcome and drain | open exact session, cancel scoped attempt | no duplicate dispatch; no bare completion claim; separate reported/accepted |
| Settings | canonical preference values and policy links | local visual preferences; route to authoritative settings | no duplicate independent setting, no implicit grant or hidden reset |
| About | exact version, license, credits, fixture/experimental/verified status | inspect evidence and notices | no shipped claim from design, no silent missing credits |

GUI requests main owner confirm typed projection schemas and stable action/error enums (session/view IDs; task/attempt/receipt; approval nonce and revisions; capability readiness; artifact scope; model/host identity; resource/transfer and drain state; event sequence/resync; GTK ABI floor). These are requested information boundaries, not new core interfaces. Main owns semantics and enforcement.

## V2 user-delivered fixture
Single offline HTML expanded from V1: all 12 secondary portal destinations have bespoke content; representative interactive flows for Market filter/search/review, settings search, actual visual density/theme and spoken-text fixture preference, agent draft, compute draft, privacy matrix/revoke, science sample, tasks targeted cancel, workspace navigation, review checklists. Other controls are described as HOLD, not active. No real model/voice/file picker/network/device/SSH/installation/agent execution. EN only, no durable storage; reload resets state. Research/Development layouts still incomplete; full native/settings action inventory G1 pending. No native compiler/GTK dev package available in container.

Fixes to fixture: single-use approval nonce bound to open pending dialog + session/attempt/revision; reject replay/dismissal/revocation/cross-session token; close modal on session/portal change; portal-specific status messages and focus target; eliminate duplicate mobile inspector button and compact topbar; implement visible spoken-text preference. Targeted cancellation does not cancel other sessions; draft team/compute does not modify effective runtime. Not production bug fixes or security enforcement.

## Exact local evidence
Playwright 1.57.0; Chromium 144.0.7559.96 headless Debian 13; 1440x900 and 390x844. Test uses page.set_content exact HTML bytes. Legacy 21/21 and new portal sequence 42/42 PASS = 63 assertions over two synthetic sequences (not 63 independent end-to-end tests). No external requests or page errors in portal sequence. Mobile checks document width and visible heading/stop per portal, not exhaustive component overflow or screen-reader certification. Screenshots inspected during iterations; no physical target hardware.

HTML SHA256 eb5bbc7cc4f87fedbcafc1554592d7480eaa60ba1bb71722814c9b09325df396
Legacy script SHA256 53f5e0b6f2467aa29b01f670c41825e50831a5fd96f65856e4651abd13807224
Portal script SHA256 104553ede3d3759d78797aaa2f30997a7df6f0f710e92f15fe6d366559629a6e

42 portal assertions: market count/category/empty/review blocked (4); settings search/voice retained/visible/hide/density/theme (6); team proposal/no job/session isolation/retention (4); compute non-effective (1); privacy matrix/layers (2); foundry review, storage review, research sections, workspaces, About (5); approval replay/dismissed/stale revision/cross-session (4); targeted task cancellation/global stop (2); 12 mobile portal checks; no requests/no JS errors (2). Total 42. All earlier 21 assertions rerun successfully. The fixture, scripts, results and screenshots are separately delivered in user bundle, not committed to GitHub; this report alone cannot reproduce browser results from repo. No new runtime dependency. Playwright and Chromium remain local test-tool acknowledgements; exact version recorded here, full license review pending. No other external source introduced.

## Progress and open work
Estimated equal-weight GUI G0 100 (notification only, acknowledgement pending), G1 55, G2 60, G3 35, G4–G7 0 => 31.25% estimate vs 26.875% prior (+4.375 percentage points). Not formal acceptance. Original 27/35 development coverage and 13/35 acceptance unchanged, 8 development gates and 22 acceptance gates remaining; new scope not yet reconciled. G1 dynamic control/signal/test map, actual typed core contracts, full design and settings/workspace variants, native GTK/libcosmic prototype, package/license review, benchmark, localization/IME, accessibility, real Wayland/mobile/voice and independent security remain open. No merge, install, release or activation.
