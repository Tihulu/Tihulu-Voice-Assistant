# Tihulu-Jarvis — Portal interaction and control specification

Owner extension 2026-11-29. Extend existing portals, not independent
permission or storage systems. Rust-first typed core and native GTK
target; all UI below is planned, not shipped. See #504/#505/#508/#509/
#539/#646/#652/#655/#657. Existing policies, physical acceptance and
production HOLD remain authoritative.

## Privacy & Security Center

Provide simple presets and advanced matrix, searchable by permission,
model/provider, project, session, task, engine, device and host. Show
requested versus effective rule, scope, expiry, blocking layer, active
usage and OS availability. Global deny/admin ceiling remains absolute;
default deny, ask, allow within scope; never equate allow with a grant.
Owner-only edits, diff preview, affected jobs, revocation and verified
drain, no automatic migration of grants on model/session change.
Privacy presets: offline, chat-only, read-only research, coding sandbox,
science compute, supervised computer use; custom editable profiles.
Presets are proposals and never silently broaden scopes.

| Group | Separate settings |
|---|---|
| Shell / processes | Model-specific shell allow/ask/deny; typed command proposals; interactive terminal; background tasks; process launch; executable/argument and environment policy; working directory; time/CPU/RAM/output caps |
| Files | Read, write, delete; explicit approved root and file handles; upload/download; removable volume and remote transfer; hidden files, secrets, symlink and mount boundaries |
| Computer Use | Screenshot, live stream, camera, microphone, recording, mouse, keyboard, clipboard read/write, app/window/site allowlists; user takeover; visible capture |
| Network | Offline, permitted domains/endpoints, local LAN/SSH, cloud disclosure, upload and external publication; no silent fallback or new credential origin |
| Knowledge | Memory read/write, session history, cross-project search, indexes, attachments, retention/export/delete and telemetry opt-in |
| Tools | MCP server and operation, engine operation, browser control, Git write/push, package install, remote compute, hardware/device access |
| Audit | Active jobs, granted scope and expiry, access history, revoke one/all, emergency stop, privacy report and redacted export |

The initial Rust projection adds 14 typed access kinds to the existing 16;
shell/interactive/background/process/Git/transfer/file actions require a
trusted approved root identity across all five layers. Interactive and
background shell also require parent Shell; recording requires Microphone;
upload/remote transfer require FileRead and download/Git write FileWrite.
These are only necessary projection checks, NOT authorization or OS
enforcement. Remote transfer direction and destination, external publication,
network, subprocess, shell arguments, stdin, secret/environment filtering,
MCP and memory need independent runtime scopes. ProcessLaunch is not a
generic shell escape. Preserve existing local Jan/Qwen-only host executor
boundary; model may be locally eligible only if separately approved.
Cloud models propose only; no direct shell, arbitrary root, privilege
inheritance or SSH-as-shell bypass. Owner-selected eligible local models
need exact model/route identity and review. No generic sudo; privileged
package transaction uses the independent OS-native auth flow.

## Shared portal UX

Native left navigation: Chat, Workspaces, Science & Research, Market,
Engine Foundry, Connections, Privacy, Compute, Storage, Tasks, Settings,
About. Search across portal metadata (never secrets or unrelated projects),
breadcrumbs, context-aware actions, per-project defaults, accessibility,
keyboard operation, TR/EN/DE and consistent status labels. Progressive
disclosure: basic controls and Advanced tabs; preview/diff and reversible
actions where possible. No decorative controls that imply live support.
All destructive, privilege, transfer and disclosure effects require the
existing exact approval, not UI toggles. Unknown is explicit, not green.

| Portal | Additional requirements |
|---|---|
| Market | Discover/Installed/Updates/Downloads/Storage/Sources; package type, official source, version, architecture, license, disk and peak build budget, dependencies, used-by graph, pin per project, update/rollback, import/link, move, remove, pause/resume, failed transfer inspection, offline cached metadata |
| Engine Foundry | Select any app; capability matrix, API/CLI/MCP/GUI classification, adapter manifest, version, permissions, input/output schema, dry-run, test evidence, missing operations, dependency review, activate/disable, My Engines publication, reusable workflow templates |
| Connections | Accounts and model endpoints, official OAuth/token vault, scopes/expiry, rotate/revoke, test connection, route and fallback preferences, capability probe, costs/budgets, local/cloud filter, TLS/endpoint checks; no secrets in logs or exports |
| Compute | CPU/GPU/HPC profiles, queue, resource reservation, budgets, limits, energy/accuracy evidence, cancel/reconcile, checkpoint resume, job logs and exact execution host |
| Storage | Roots and volume identity, quotas, cache/reference counts, data location, staged moves, backup/restore, external drive and SSH server availability, project/session handoff, no unsafe live DB network mount |
| Science | Sources, calibration, observations, simulation, notebooks, candidate vetting, reproducible provenance, installed vs available tools, recommended workflow and missing engines |
| Workspaces | Per-session directory, profiles/models, tabs, search, history and attachment retention, explicit import/export, fork, archive and task ownership |
| Tasks | Pending approvals, active grants, jobs, cancellation and drain status, partial failures, logs and recovery; task history is not hidden model reasoning |
| About | Actual upstream credits, citations, license notices, versions, build and acceptance status, distinguish research-only candidates |

Cross-portal example: missing simulation engine in Chat -> Market reviewed
install proposal -> Connections/Compute/Storage selects approved target ->
Privacy displays requested scope -> OS auth only if necessary -> Engine
Foundry validates adapter -> explicit activation -> task-specific approval.
No implicit authority passed between portals.

## Chat orchestration and preset builder
General-purpose [Agent Orchestration & Auto 1](AGENT_ORCHESTRATION.md)
adds preset/coordinator/team/compute selectors to ordinary chat, custom
role definitions, per-session revision and scope, and queue/replica controls.
Science roles are optional. Auto 1 is opt-in and does not alter other profiles.

## Voice-first compact chat
Use compact preset/coordinator controls and an advanced drawer rather
than permanent full settings. Define agent/host/compute/voice profiles
in their respective portals. See [Harness roadmap](HARNESS_UPSTREAM_ROADMAP.md).
Voice and text use the same policy and session.

## Hybrid teams
Agent Workshop > Agents and Team Builder manage roles, exact definitions,
primary and reviewer routing, resource targets and replicas. See
[Hybrid Team Builder](HYBRID_TEAM_BUILDER.md).

## Task monitor and recovery
Keep the chat selector compact; place detailed assignment editing in Team
Builder and runtime inspection in Tasks. Distinguish candidate, prepared,
running, draining, awaiting receipt, accepted, stopped and needs
reconciliation. A measured ACP report plus durable drain alone does not
mean a task is accepted. The sequential native ACP pilot keeps accepted
receipts only in memory and refuses a fresh pilot if that session and
plan revision already have durable coordination history. Display HOLD
rather than a misleading resume button. Durable reserved token ceilings
and measured in-memory token usage are different quantities. Do not
display sample workers as actual live jobs or bind demo controls to
effects. See [Coordination architecture](COORDINATION_ARCHITECTURE.md).
The production GTK, voice and recovery integration remains pending.

## Community Market and Git providers
Market > Community provides portable configurations, themes, publishing,
installation and updates. Connections > Git Providers manages GitHub and
GitLab accounts and selected repository inspection. Appearance previews
and resets declarative themes. See [Community Market](COMMUNITY_MARKET.md).
No public export, permission change or engine activation without review.

## Configuration Studio and Snapshots
Local LLM proposes typed changes; preview, verified backup and existing
owner apply. Settings > Snapshots supports selecting a text backup,
previewing missing dependencies and restore without an LLM. Market >
Installed discovers existing assets; private Git links create local drafts.
See [Configuration recovery](CONFIGURATION_RECOVERY.md). No active grants
or licensed binaries in lightweight snapshots.

## Setup conversation and final review
Configuration Studio offers Detailed (default), Guided and Quick. Ask
adaptive questions with recommended defaults, keep/not-applicable options,
and let users delegate routine choices explicitly. All modes end at the
same exact itemized final approval screen; no effects during conversation.
Show decision provenance, old/new values, resources reused, downloads,
cost/storage, permissions, affected jobs, backup and rollback limits.
Edit, save inactive draft, cancel and explicit approve/apply are distinct.
Approval drift invalidates review. Existing per-effect consent and
verified pre-change snapshot still required. See
[Configuration recovery](CONFIGURATION_RECOVERY.md).
Native UI and durable transaction integration remain pending.

## Exact review for settings changes
For the restricted setting-only pilot, the final review must account
for every changed key and resolved user choice; hidden changes are
refused. Editing or failed backup verification closes the existing
approval request. Expired or foreign receipts cannot apply settings.
No live GTK or durable transaction yet. See
[Configuration recovery](CONFIGURATION_RECOVERY.md).

## Main / GUI configuration contract checkpoint
Main owns trusted read projections and action intents; GUI owns
presentation and fixture tests (#667). The experimental native
config_text module supports only schema-1 theme, density and language
with a typed old/new diff and a verified file-write helper. This is
not the full configuration schema or a live restore action. Distinguish
draft, review, approval, verified backup, apply and reconcile; no
automatic approval or mock success. GUI must request missing contracts
instead of duplicating core policy. Pin exact revision in handoffs.

## Paper Studio
Workspaces and Science share an optional native LaTeX source editor,
file tree, PDF preview, recompile/cancel, diagnostics, history and
selection-aware side/detachable chat. Explicit diff review, stale PDF
labels, PDF/TeX/project ZIP export and optional Overleaf Git/manual ZIP.
See [Paper Studio](PAPER_STUDIO.md). Main owns trusted state/intents;
GUI owns presentation. No real editor or compiler in P0.

## Paper Studio citations panel
Expose automatic missing-citation candidate scan, source evidence,
style selector and individual tick/cross/later review. Show actual
selected sentence, provenance and evidence limitations, pending versus
accepted, exact TeX/BibTeX diff and undo; no silent insertion. No live
search or rendering in the initial fixture. See [Paper Studio](PAPER_STUDIO.md).

## Documentation maintenance (owner requirement)
Each development PR/checkpoint updates root README and/or relevant
linked Markdown where user-visible scope, behavior, command, setup,
architecture, permissions or evidence changes. For code-only changes
without documentation impact explicitly say why. Keep root README a
current navigation/status entry, detailed docs separate. Record exact
candidate and evidence in coordination ledger, distinguish shipped,
fixture-tested, proposed and blocked; never label experiments as released.
Review links, terminology Tihulu-Jarvis, install prerequisites, security
warnings, usage, changelog and upstream acknowledgements; avoid exposing
secrets or private paths. Do not edit frozen predecessors/main to update
documentation; update successor and later review a docs-only release
promotion where authorized. Do not count documentation as physical
acceptance. No ongoing monitoring or autonomous external edits implied.

## Current evidence
Predecessor #656 Rust tests and Clippy completed, strict rustfmt failed
in two core matrix jobs and native SQLite workflow. Successor applies
reported formatting fixes plus granular projection and four additional
regression methods. Fresh CI required. Actual GTK portals, live policy
edits, OS sandbox, auth and engine operations remain pending.
