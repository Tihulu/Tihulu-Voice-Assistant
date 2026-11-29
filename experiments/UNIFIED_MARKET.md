# Tihulu-Jarvis Unified Market & Package Manager

Owner extension, 2026-11-29. A single portal over existing AI Market,
Engine Foundry, on-demand science catalog and Remote Compute/Workspace.
Do not replace their registries or create an authorization bypass.
Existing #99 transport HOLD and #79 stable acceptance remain.

## Portal and chat use the same transaction

Discover, Installed, Updates, Downloads, Storage, Sources, Settings.
Categories: AI models, scientific libraries, frameworks, engines,
applications, MCP servers, reference data, developer tools. Search by name,
source, category, version, compatibility, location, installed status and
license; remote scientific services separately listed as connections, not
installable packages. Cards show version, verified release/source, size
(download/installed/staging), dependencies, supported operations, actual
readiness, used-by projects/jobs, storage and compute location. Unknown
metadata remains unknown. No catalog search downloads package contents.
Use existing registered AI model and science catalog data via reviewed
read-only projection; no new competing source of truth.

Actions: show plan, install, import/link existing, check update, update
side-by-side, select default version per project, rollback, disable, move,
unlink, remove, cancel/reconcile. Same exact transaction and consent UI
from chat or portal; no terminal required. Keep default install lightweight.
Use official signed repository/package metadata and approved sources;
do not install arbitrary source scripts, model code or unreviewed manifests.
Native package manager, isolated user-scope environment, model store and
remote executor are distinct adapters. System packages cannot be relocated
like model files. User-scope package install is preferred where possible.
System update/removal previews exact dependency closure and conflicts,
revalidate plan before execution. Do not remove externally owned assets,
active job dependencies, or shared project references. Allow separate
unlink without deletion and reviewed move with project pointer migration
after quiescence; initial fixture conservatively refuses referenced moves.
Use content-addressed reuse, quota, actual free space, volume identity,
staged verification, rollback and recovery per #652/#653. No auto-delete,
global cleanup or silent upgrades. SSH/HPC packages use approved remote
profile and site's policy; no local privilege authorization grants remote
authority. Web/mobile view may request local owner review; it never
collects native credentials.

## Discover existing resources and lightweight distribution
Reuse compatible existing model/engine/application assets, including
licensed external apps via reviewed interfaces. No mandatory weights,
scientific bundle or proprietary binaries. See [Configuration recovery](CONFIGURATION_RECOVERY.md)
for local discovery scope, version checks, text snapshots and restore.

## Setup discussion is not an installation
Chat-guided setup must offer defaults and wait for a final itemized
owner approval in every mode, including Quick. Discovery only within
existing read scope; no install, download, unlink or activation during
the conversation. The final configuration review does not replace the
existing package transaction and OS authentication. See
[Configuration recovery](CONFIGURATION_RECOVERY.md).

## Native administrative authentication

Linux Pop!_OS/COSMIC target: use the registered OS Polkit authentication
agent, normally a desktop dialog; use PackageKit D-Bus where a supported
backend and policy allow trusted system package transactions. Assess
actual Pop!_OS integration and capability on the physical host. Use
fixed, narrowly scoped audited privileged mechanism only where necessary;
no general pkexec shell, sudo -S, sudo -A custom password collector, root
LLM process, arbitrary command, privilege cache handed to model or sudoers
changes. If no trusted native agent is available, HOLD; no fallback to
chat/voice/terminal credential capture. For macOS/Windows evaluate native
OS authorization flows separately; remote SSH/MFA stays in trusted remote
auth mechanism, not local Polkit and not a password relayed by AI.

1. Local broker shows exact signed package transaction preview, origin,
   dependencies, impact, target host, owner session and requested scope.
2. Local human reviews; application policy still applies. AI proposal is
   not a grant. On accept, native mechanism initiates OS auth for this
   exact reviewed operation, with OS-native UI only. Password/biometrics
   go to OS, not the assistant, chat, application form or model provider.
3. Suppress computer-use capture, screenshots, accessibility reads, input
   injection, voice capture and remote streaming over auth UI; do not
   rely on redaction after capture. Actual compositor/portal boundary
   proof and negative tests needed; if isolation cannot be verified HOLD.
4. Bind transaction to exact owner session/generation, host, package
   resolution manifest and operation; verify trusted OS IPC transaction
   identity and authority; recheck existing runtime policy immediately
   before effect. OS approval is not permission for later arbitrary tasks.
   Never expose an auth cookie, password, token, credential field or raw
   sudo output to model; only authorized/denied/cancelled/unavailable and
   sanitized transaction progress. Avoid retained broad auth; OS policy
   may permit authorization without a password prompt.
5. Denial, dismissal, timeout, missing agent, changed dependency plan,
   revoked policy, restart or unknown result => stop/reconcile, no retry
   without review, no fallback to unsafe sudo. Actual PackageKit atomicity,
   cancellation phases, partial failure and durable recovery separately
   reviewed. System changes must not be undone by guessed shell commands.

Official references:
https://polkit.pages.freedesktop.org/polkit/polkit.8.html
https://polkit.pages.freedesktop.org/polkit/pkexec.1.html
https://packagekit.freedesktop.org/doc/security.html
https://packagekit.freedesktop.org/doc/dbus-org.freedesktop.packagekit1.Transaction.html

## Evidence
Initial pure reference: searchable typed catalog and inventory, package
maintenance target, active/reference/linked asset refusal, native
transaction state machine (synthetic owner consent and native observation,
no real authority), one-use receipt, revocation and malformed transaction
fail closed. Existing actual registry projection, GTK UI, auth agent,
D-Bus package operations, source refresh, download, install/update/remove,
move, persistent storage and physical tests are not implemented here.
No real password, privilege or installation attempted. No main change.

## Dynamic source discovery and update review (owner request)
Market must discover new tools, not just static catalog entries. Separate registered inventory, unreviewed search candidates, verified source metadata and executable package manifests. Approved public-source adapters: GitHub/GitLab releases, Hugging Face models/datasets, PyPI, Conda, crates.io, npm, APT, Flatpak, Homebrew, WinGet, MCP Registry, CTAN and official vendor/science endpoints; adapter availability and terms individually reviewed, not universal coverage. No raw web page instructions treated as commands. Use bounded search, pagination, timeouts, rate limits, source attribution, deduplication by registry/namespace/identity, anti-typosquatting and publisher checks. Private sources require separately scoped access; never send project content or private inventory by default. Online metadata lookup requires existing #99 transport consent; offline cache labeled last checked, partial coverage, failure or offline. Check on explicit search, on opening Market when allowed, and optional configurable background metadata-only refresh (proposed daily default, opt-in). No silent downloads or installation. Security advisories independently reviewed; unknown not safe. New candidate recommendations based on user task and compatibility, not popularity alone. Compare exact installed source/revision and native ecosystem version semantics (PEP 440, SemVer, distro-specific, immutable model revisions); no lexical sorting or comparing unrelated variants. Latest published, latest stable compatible, installed and pinned project versions distinct. New licenses, yanked/withdrawn artifacts, unknown compatibility, previews, missing evidence and source drift HOLD. Never change pinned workflows or running jobs; show dependency/disk/compute/license/rollback review and reuse existing transaction approval. Suggest compatible alternatives and security fixes even when latest release is unsuitable. Check all known installed items only within authorized coverage; cannot guarantee exhaustive worldwide inventory.

Initial market_discovery.py fixture implements bounded PyPI project JSON parsing (metadata only, no URL dereference), exact source/package/project/platform/policy/installed-revision binding, coverage/freshness (24-hour fixture threshold), trusted ecosystem comparison and review-only statuses. Unknown tool discovery does not register/install it. Actual network, search pagination, provider authenticity, signature/security/compatibility checks, installed scan, version resolver, periodic scheduler, GUI and transaction integration HOLD. Eight synthetic test methods. See source docs: https://docs.pypi.org/api/json/ ; https://docs.github.com/en/rest/releases/releases ; https://huggingface.co/docs/huggingface_hub/en/package_reference/hf_api .

## Universal applications and runners
Every known engine, scientific application, library, compatibility runtime and internal adapter uses this same discovery/update model. Track application, runner and environment independently, preserve version-pinned workspaces and require scientific validation before recommending an execution route. See [Universal compatibility](UNIVERSAL_COMPATIBILITY_MARKET.md). No new installer or real runtime effect.
