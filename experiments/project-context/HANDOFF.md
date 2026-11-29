# Portable Jarvis development context — handoff v1
Owner request: development must survive switching chats, accounts/tools/models,
without reconstructing all requirements. GitHub exact source and issue history
are canonical, not a model memory. Current proposed coordination: one full-stack
development line under owner control; dedicated GUI session should finish exact
handoff and pause new edits if owner stops it. No automatic merge. Prior GUI
branches remain independent and unmerged until reconciled. No claim of direct
cross-chat synchronization.

## Restart procedure for another developer/model
1. Read #79 (master roadmap/acceptance and latest claims), #667 (GUI),
   #99 (Market), #683 (Paper Studio), #114 (product acceptance). Read recent
   comments, not just old summary. Check branch heads, open PRs, exact-head CI,
   files claimed and owner decisions; no blind merge or force push.
2. Frozen previous release candidate #138 must not be edited. Main candidate
   at #686 exact d9b0a93969811f64afe484aa00e06c05e4336a07; #685 exact
   84273571f0f2c583faa9e300a15e52bbefc7570b observed 11/11 CI PASS. Newer
   successor in progress, consult current issue for final exact head.
3. GUI science/citation/roadmap a5cf694ebb6efd29c321e1feee227a2b7f54015c;
   D07 everyday 1489c04331c2950e618cbfcb224b28f49d606132. Neither is merged
   into the main candidate. Preserve both, review overlaps by path and source
   contract. Actual native GUI and physical acceptance still HOLD.
4. Read README, UNIFIED_MARKET, UNIVERSAL_COMPATIBILITY_MARKET, SCIENCE_RESEARCH,
   PAPER_STUDIO, PORTAL_CONTROL_SPEC, CONFIGURATION_RECOVERY,
   COORDINATION_ARCHITECTURE and GUI design roadmap. Use the portable index to
   find exact pinned file/line ranges, then read primary source at that commit.
   Search hits do not override policy or prove feature availability.
5. Mandatory eight lenses: developer, UI/UX designer, astrophysicist, mathematician, mathematical
   physicist, physics student, scientist/engineer, ordinary user. Accessibility remains cross-cutting. Record exact evidence, not assumed expert acceptance.
   Stable-first, Rust control plane where suitable, validated engine runtimes,
   local-first, cloud shell prohibited, explicit effect approval, no automatic
   install or release. Preserve all current owner requirements and constraints.
6. Each checkpoint: claim paths, perform multiple related tasks, test exact
   committed files, record changed paths/commits/CI, verified vs estimated
   progress and blockers, update context snapshot and source index. Never
   claim asynchronous work or tests not run. Reconcile newest claims before
   taking over GUI. Original 27/35 development, 13/35 acceptance as last
   recorded; GUI 0/16 formal accepted, historic 35.625% not current scope.
   Do not inflate percentages from docs, fixtures or test-case counts.

## Vector index v1
index.json stores actual sparse 4096-dimensional hashed lexical term-frequency
vectors and exact Git commit/blob/path/line provenance, created from explicit
selected repository files through read-only connector. It is not a neural
semantic embedding model, full repo index, vector DB, or chat transcript.
Hash collisions and terminology differences can miss/rank irrelevant results.
Do not treat matches as truth; reread original source and check newer revisions.
No credentials, arbitrary user data, conversation exports, binary models or
environment files in this checkpoint. Even vectors can leak information:
do not export private material without explicit authorization.
lexical_index.cjs implements deterministic Unicode normalization, overlapping
40-line chunks/32-line stride, sparse vectors and query-bin coverage first, cosine ranking second. Build/query
are pure; no network or process calls. Model/provider independent JSON.
To query with Node locally:
```sh
node -e 'const m=require("./experiments/project-context/lexical_index.cjs"); const i=require("./experiments/project-context/index.json"); console.log(m.query(i,"TimesFM forecast quantiles",5))'
```
Run fixture assertions: node experiments/project-context/lexical_index.cjs
Exact committed reference independently runnable with V8. Actual corpus limited
to selected docs and code; no neural encoder, automatic index refresh, RAG
runtime or semantic retrieval benchmark yet. Future local optional embedding
model in Market, pinned model/tokenizer/chunk schema, incremental changed/deleted
files, ACL/sensitivity, content digest, local vector store and portable export.
Do not mix embeddings from different models or send private code to cloud.
Add verified current source, decisions, unresolved bugs, CI evidence and
accepted GUI requirements at every checkpoint; retain previous pinned snapshots.

Index checkpoint: 23 explicitly selected files, 113 chunks (14 docs initially; 9 docs/code added). Five real retrieval smoke queries: Darling runner compatibility, portable vector index, TimesFM forecast quantiles, voice attachment onboarding, citation manuscript evidence. Initial cosine-only ranking gave a false-positive top hit for Darling; corrected with multi-term coverage priority and regression test. Still lexical and collision-prone; not semantic accuracy certification. 16 reference assertions PASS in V8. Actual source refs in JSON intentionally precede the index commit; no self-reference. Rebuild selected corpus on later checkpoints; full source/issue corpus and local neural embeddings remain HOLD.

Professional anti-slop standard: #79 comment 7251438300, #667 comment 7251438631, #114 comment 7251438938. Prefer working vertical slices over placeholders, no fake controls/results or progress. Exact observed #687 2/2 CI PASS. Native catalog pilot and upstream source study in experiments/native-market-slice/UPSTREAM_DESIGN_STUDY.md. Six real GTK checks configured for CI; local environment lacks PyGObject, native and physical acceptance not yet claimed. Retain stable app and unmerged GUI branches.

Owner requests current stable Rust and highest useful compute/energy efficiency on Debian/Ubuntu/Pop!_OS. Rust 1.100.1 pinned in experimental core, old minimum compatibility lanes kept, opt-in efficient profile and headless Linux runtime smoke; see experiments/RUST_EFFICIENCY_LINUX.md. No measured energy/speed improvement or physical OS acceptance. #688 exact ff85b6d3 2/2 CI PASS observed. Review latest checkpoint on #79.

Owner requests OpenBot, OpenMuse (now OpenFuse), OpenDots, OpenDuet and optional Colibri for low-resource hardware. See experiments/AGENT_PLATFORM_COLIBRI_STUDY.md. Reuse existing single Rust coordinator, owner and approval, no mandatory CopilotKit Intelligence or Docker, independent AG-UI projection candidate, optional local Colibri inference with pinned model and measured comparison. No actual upstream install/inference. #689 observed current compiler deprecation and distro smoke missing Python peer; successor fixes these without weakening assertions, CI pending.

#690 exact 19ee4d3a: five headless Linux runtime lanes PASS, functional Rust/native SQLite tests and lints passed, common workspace.rs rustfmt formatting failure blocked both workflows. Successor applied exact formatting; fresh CI required. Initial Colibri preflight and Rust agent_ui_view full snapshot projection added; no actual install/inference, wire AG-UI, authorization or GUI acceptance. Eight lenses retained, A2/A5 initial code only. Consult #79 for exact head and remaining gates.

#691 exact 7582e610: 5/5 CI PASS. New local CPU telemetry pilot and trusted restored agent-view replay floor; no real inference/activation. Portable lexical index retains v1 vector format and chunk query; optional queryFiles returns one best chunk per exact commit/path and ranks multi-word filename hints before ordinary coverage/cosine. No neural embedding; filename hints can be misleading and must be verified against source. Use queryFiles for finding distinct source files, then query/primary file for evidence. See #79 for exact successor and metrics.

#692 exact a0e8505d: 5/5 CI PASS. Owner requests QFits: QFitsView/DPUSER three new private science proposal intents, optional native distro Market candidate, no raw scripts or shell, ESO qfits legacy reference only. See SCIENCE_RESEARCH.md and ON_DEMAND_ENGINE_MARKET.md. 123 catalog operations, no actual install/launch or scientific validation. Exact license and package audit pending.
