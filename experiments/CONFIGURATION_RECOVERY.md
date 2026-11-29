# Local AI Customization & Lightweight Configuration Recovery

Owner request 2026-11-29. Small internet-enabled core; use existing local
assets before downloading; offline use of installed components remains
possible. Settings > Configuration Studio / Snapshots; Storage > Assets;
Connections > Git Providers; Market > Installed / Community; Engine Foundry.
No new authority, package ledger, vault or scheduler.

## Talk to your own model
The user's selected eligible local LLM can inspect a redacted typed view
of current configuration and available capabilities, and propose changes
to agents, team routing, workflows, model/voice preferences, theme/layout
and permitted engine references. A model returns typed changes only,
never direct arbitrary writes to live settings. Existing policy broker
validates schema, dependencies, current config revision, resource scope,
privilege and cost. Present understandable diff, preserve unrelated
settings, explicit review; create durable pre-change snapshot and verify
it before atomic activation by the existing owner. No implicit download,
shell, cloud transfer, credential or privilege escalation. On validation
failure preserve old configuration; on uncertain write outcome reconcile.
Separate editable configuration from application source development.
For source modifications use approved isolated worktree, tests, reviewed
build artifact, signed/pinned installation plan, separate owner approval
and rollback to prior app artifact; no live self-modification or generated
plugin execution. Recovery mode must work without the LLM, e.g. native
settings UI or minimal offline CLI.

## Mandatory conversational setup and final approval — owner requirement
For every first-run setup, configuration change, private/public import,
restore and AI-assisted customization, ask the user before effects.
Detailed is the default: discuss each relevant setting, present a
recommended default, alternatives, why, dependencies and tradeoffs.
Guided groups related choices; Quick is explicit delegation of routine
decisions, not authorization. Offer these modes at the start and allow
switching while drafting. Ask about goals, models, agents, tools/engines,
voice, appearance, privacy, connections, compute, storage, budget and
recovery. Preserve unrelated settings: compactly show unchanged or
not-applicable with a clear keep/default answer; do not repeatedly ask
answered questions. Follow-up questions are adaptive to unknown choices.
No implicit default from silence, timeout or closing the window.
The user may explicitly accept recommended defaults as a group in Quick;
privacy and sensitive decisions remain separately reviewed. Present an
offline/manual route if the local model cannot run.

Conversation creates an inactive draft only. Read-only discovery uses
existing scopes; any additional read access (including private repos)
requires its own authorization before the read. Never download/install,
change active config, start a service, write Git, delete files, request
privilege or publish during the conversation. A proposal to link a
resource is not an active link. When the user finishes the discussion,
compile the complete typed candidate and exact diff from the trusted
settings owner, not a model-written narrative. Final review enumerates
all added/changed/removed settings, old/new values, decision provenance,
existing resources reused, downloads with versions/source/size, storage
and compute targets, costs or unknown estimates, dependencies, requested
permissions (not grants), privacy/egress, external apps/entitlement,
service restarts and affected sessions, unavailable resources, backup
location and rollback limits. Show all material actions individually,
not a hidden collapsed list of effects; expandable technical details
may supplement this. Clearly distinguish no changes from missing data.
Offer Edit / Save inactive draft / Cancel / explicit Approve & apply.
No automatic apply, even Quick or a model claiming user approval.
Editing, new dependency resolution, changed policy, stale inventory or
changed plan after review invalidates consent and requires a new review.
Final approval binds exact canonical plan, scope, target revision,
effect arguments, limits and expiry using existing approval owner.
Separate download/package/OS authentication, disclosure, paid purchase,
Git publication, destructive or source deployment grants still apply;
a single configuration approval cannot override them. After approval,
verify exact pre-change backup before any configuration mutation; stage,
validate and atomically commit; stop/reconcile on unknown outcome.
External effects are not all reversible; disclose limits before consent.
Never restore permissions or silently modify the running application's code.

The config_review.rs reference checks 12 topic coverage, explicit or
recommended choices, explicit permitted delegation, per-target typed
change rows and exact whole-review drift. Resolved choices retain their
provenance. Privacy may not be delegated; permission requests, removal,
publication and source build changes cannot use delegated choices.
A verified backup observation must refer to the original config.
Seven pure tests include a composition with the existing approval
Registry showing a review leaves the request pending and separate
synthetic approval is consumed once. No new approval authority.
Trusted opaque digests and typed labels are not proof that a real diff,
choice, manifest, backup, owner decision or permission is authentic.
The fixture conservatively requires one row per target; actual compiler
must enumerate complete effects and bind canonical content, verify
backup bytes and integrate existing durable owner. No actual setup
dialog, file write, installation, activation or real approval in this PR.

## Exact setting-only approval composition
ReviewedSetup joins the existing one-use approval Registry with the
complete typed review and before/after setting maps. The restricted
pilot accepts only replacements of existing nonzero setting values,
with identical key sets and at most 512 entries. Every changed value
must appear in the itemized review and match the resolved answer;
hidden changes, mismatched values and external effect rows are refused.
Registration leaves the existing registry pending; explicit owner
approval is separate. Recheck the full typed plan, both maps, policy
and binding before approval and consumption. A changed plan or invalid
backup observation revokes the request. Cancellation, expiry, replay
and foreign receipts are covered by the existing registry. Four new
tests exercise these cases. This is a cooperating-owner synthetic
composition: settings are opaque digests, not actual bytes; canonical
action hash, complete trusted settings inventory, classification of
safe settings (no permission/grant changes), backup identity and
verification, durable transaction and OS effects remain the owner's
responsibility. It is not a new approval authority, real backup or
settings mutation. No package or external effect may use this pilot.

## Lightweight text snapshot format
Human-readable UTF-8 versioned JSON (with optional Markdown summary).
Proposed extension .jarvis-config.json. Save actual complete declarative
configuration, not just a hash or description: schema, app version/build
reference, snapshot ID/parent/date, settings, role definitions, team
assignments, theme and voice preferences, workflow graph, required
dependency IDs, immutable versions/digests and source identities,
license requirements and logical local aliases. Exact canonical manifest
and content hash verified by trusted parser. Local backup may contain
private configuration metadata; store under private permissions/encrypted
where appropriate, preview before exporting. Public Community export is
a distinct stricter allowlist and excludes local metadata and secrets.
No credentials, active grants, raw project data, chats, model weights,
installed engines or app binaries in default configuration backup.
No plaintext token copies or vault export. Resource grants are never
restored; requests must be reauthorized. Private links/aliases can refer
to separate approved resources; do not store bearer URLs. Optional
separate full backup/portable offline bundle can include explicitly chosen
assets with licensing and size review; never automatic.

Auto snapshot before every committed settings transaction, before update,
import and restore; also named manual snapshots and portable export.
Versioned immutable snapshots with atomic temp write/fsync/rename and
parent linkage; no destructive cleanup of sole restore point. Retention
user-configurable with protected pins and size estimates. Keep a
configuration snapshot local even without internet. Old snapshot is
not proof that referenced downloads still exist or licenses still work.
Application binary rollback is separate from settings restore; old app
release may be unavailable/incompatible. Show missing before attempting,
never promise exact restore of deleted nonrecoverable assets.

### B1 native text snapshot pilot (presentation settings only)
The native fixture config_text.rs uses the existing bundled SQLite JSON
parser, without a new dependency. Schema 1 supports only theme
(system/light/dark), density (comfortable/compact) and language (en/tr/de).
Input is bounded to 4096 bytes, valid UTF-8 JSON object, exactly four
known keys with closed types and values; duplicates, unknown keys,
missing fields, nested values and non-integer schema are refused.
Canonical output is readable JSON with actual values. The typed diff
reports changed presentation values only, and reports no rows for a no-op.
The Linux backup helper accepts a trusted exclusively held descriptor
to a new empty regular mode-0600 single-link file. It writes canonical
text, syncs file data, rereads bounded bytes and checks exact equality
and parsing. Existing nonempty, public and hardlinked files are refused.
Five tests cover 18 combinations, invalid inputs, exact diff, real
temporary file readback and refusal without writing. Fresh CI required.
This is NOT a complete configuration backup, file chooser, secure path
opener, directory durability guarantee, atomic activation, restore
transaction or approval binding. Owner must create the file exclusively
in its private root, sync the directory, and reconcile any partial write.
No hostile same-UID race guarantee. No active settings are changed.
Actual snapshot IDs, canonical hashes, full schema, dependency mappings,
backup-to-approval linkage and crash-safe apply/rollback remain pending.
GUI may use the three typed values/diff as a pinned experimental contract,
not claim full settings support or live restore.

## Restore from selected text file
File chooser or chat attachment -> strict bounded parser (unknown or
duplicate fields, paths, URLs, executable content and unexpected schemas
rejected; migration preview for known versions) -> preview exact changes
and asset resolution -> explicit owner review -> verified pre-restore
backup -> quiesce affected jobs -> stage configuration -> atomic apply
and health checks -> commit or rollback/reconcile. Maintain separate
compatibility check for application build and configuration schema.
The user can save an inactive draft even when dependencies are missing;
no active restore claimed until all required checks pass. Restore does
not reinstall/delete unrelated assets or undo external side effects.
Allow selective settings restore by making a new complete candidate and
showing diff; full restore is the default for exact historical state.
Recheck current revision, policy generation, exact dependency identity,
license availability and storage location just before effect. In-flight
jobs retain their prior revision until safely drained. Never regrant
old permissions. Re-downloading exact versions needs explicit plan,
network and storage budgets; unavailable old version remains HOLD;
substitution is a new reviewed configuration, not exact restore.

## Local asset discovery and reuse
Market > Installed > Discover existing. Query known local Jan server
and Ollama model catalog APIs, approved Jan data roots, user-selected
GGUF/safetensors/MLX directories where compatible, supported package
manager metadata, XDG desktop entries and exact known application paths.
Do not scan whole disk, private directories, credentials or symlink
targets outside approved roots. Read metadata only, no model load,
unsafe deserialization or arbitrary model code execution. List identity,
revision/digest, format, quantization, size, path/owner (local only),
engine/runtime compatibility, RAM/VRAM estimates, license evidence,
capability and last check. Name alone is insufficient; hash lazily
with consent and bounded IO; verify model manifests and shard coverage.
Official API metadata is a discovery observation, not proof a model
is safe or usable. No duplicate downloads if an exact compatible asset
is linked; externally owned data never auto-moved/deleted. Different
versions/locations or missing metadata require mapping/review.
Models already in Jan/Ollama can be linked by provider identity and
exact revision, not copied. Add manually via approved file picker.
Search local first; use approved online catalog sources for missing
dependencies only. No Hugging Face remote-code execution by default.

## Licensed external apps and engines
Link existing Mathematica/Wolfram via user-selected installation and
official WolframScript/kernel interface; local capability/entitlement
probe only through reviewed adapter. No license keys in config, no
copying paid program binaries, no activation bypass or automatic paid
purchase. Local vs Wolfram Cloud separate scope and consent. Existing
owner license and vendor terms determine use; detection does not prove
entitlement. Use Engine Foundry existing API/CLI/SDK precedence; validate
exact version, executable identity, safe input/output, bounded resources
and permissions. Wolfram Language is powerful code execution, not safe
by default; no model-generated arbitrary script outside existing broker.
Same pattern for MATLAB, COMSOL, ANSYS, commercial CAD/DAW and other
applications only where official documented integration and licensing
permit. If unavailable offer setup guidance or independently approved
alternative; never silently substitute SymPy for Mathematica.

## Private repository customization
User supplies exact GitHub/GitLab config link; separate explicitly
authorized private read flow, not public fork discovery. Resolve provider
instance/account/repository/file/immutable commit with existing scoped
vault and owner consent. No credentials embedded in URLs, SSRF redirects,
private repo bulk indexing, arbitrary clone/hooks, or automatic execution.
Fetch only selected declarative config and declared permitted files,
strict parser and size caps, record private provenance locally. Model sees
only necessary sanitized configuration; no cloud egress by default.
Discuss desired changes with local LLM, map existing local models/apps,
produce a new local editable configuration with diff and dependency
preview. Keep original untouched, no upstream commit/publish/fork unless
separately approved and authorized by rights owner. Private-derived content
never auto-enters public Community catalog; sharing requires rights,
new export review and explicit publication consent. Auth failure or
unavailable link: HOLD, allow manual file import.

## Lightweight distribution
Core native executable/UI/runtime and required minimal components only.
No mandatory AI weights, CUDA toolkit, giant science bundle, proprietary
apps, optional STT/TTS voices or all harnesses. Offer minimal/base installer
with explicit first-run dependency choices and local discovery. Existing
compatible libraries/runtimes reused; optional on-demand signed/pinned
downloads with estimated disk/staging size, resume, verification,
cache dedup, uninstall and rollback. Internet available assumption is
a product preference, not guaranteed availability; offline core settings
and local assets work without network. Measure actual compressed package,
installed core size, runtime dependencies and first-run optional bytes on
Debian/Ubuntu/Pop!_OS before declaring a size target met. No invented MB
limit; release report must separate core and optional downloads.

## Evidence and build order
B0 design and typed restore inventory preflight (config_recovery.rs):
exact resource revision/kind/location, ambiguous or unusable matches,
online missing downloadable versus external-only assets, current
configuration/policy drift. Pure trusted observations, no actual scan,
hash, parser, backups, grants or effects. B1 actual strict snapshot
schema/parser and durable atomic config owner with backup/rollback tests.
B2 bounded existing asset discovery and local mapping, licensed app
adapter pilot. B3 local LLM typed changes and independent policy/backup
review. B4 private GitHub/GitLab exact file import and local draft.
B5 lightweight package and measured Debian/Ubuntu/COSMIC acceptance.
B6 native UI/CLI recovery, failure injection (disk full/unplug, corrupt
snapshot, missing app/model, changed license/version, revocation, crash,
offline, private source unavailable), independent release acceptance.
No new main activation or original #79 gate completion implied.

Official sources reviewed:
- https://docs.jan.ai/desktop/manage-models
- https://docs.jan.ai/desktop/data-folder
- https://docs.ollama.com/api/tags
- https://reference.wolfram.com/language/ref/program/wolframscript.html
- https://reference.wolfram.com/language/workflow/InstallWolframScript.html
