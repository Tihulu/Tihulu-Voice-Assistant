# Community Market — portable configurations and themes

Owner request 2026-11-29. Market > Community > Configurations / Themes /
My Publications / Installed / Updates. Settings > Appearance provides
local theme picker, preview and reset; Agent Workshop / Team Builder /
Preset Builder can save a portable configuration. Community publishing
is optional; offline local use and import from file do not require login.
No live fork, OAuth, scanning, install or GTK implementation in this draft.

## Publication and accounts
Connections > Git Providers: GitHub and GitLab, separate account and
instance identity, official external-browser authorization, test identity,
scope, expiry, revoke and disconnect; no secrets in models, logs, Git
files or exports. Repository management: selected repo, branches, commits,
diffs, issues, PR/MR and CI/pipelines; read-only by default. Writes,
fork creation, merge, deletion, publication and workflow actions require
separate exact owner approval. No automatic main writes or organization
admin. Prefer GitHub App fine-grained tokens where supported; fork
permissions/install restrictions can require a provider UI handoff.
GitLab OAuth identity/read scopes first; API write scope can be broad.
Show its real scope, ask separately or offer manual provider workflow.
Use the existing vault, approval broker and policy; no parallel token store.

GitHub canonical upstream is Tihulu/Tihulu-Voice-Assistant. GitLab fork
discovery requires an actual canonical project on the same GitLab
instance, e.g. an owner-authorized maintained mirror; GitHub repositories
cannot directly be GitLab forks. Mirror creation is not authorized by
this design. Instance allowlist and exact immutable upstream project
identity; self-managed instances opt-in with TLS/SSRF review.
A new publication proposes the user-selected account, namespace, public
visibility, fork name (e.g. jarvis-astrophysics-research), package slug,
license, upstream identity, exact export digest and expected destination
head. Show exact diff and data preview BEFORE public exposure. Use
existing verified eligible fork when available; provider fork constraints
may prohibit multiple forks in a namespace. Never rename or overwrite
an unrelated repo. Fork async status: requested, pending, ready, failed,
unknown; reconcile identity/ancestry/namespace before retry. GitLab
import_status and GitHub readiness checked. Disable inherited CI where
possible, never edit workflow files or trigger builds for publication;
if provider cannot guarantee safe target use a manual review flow.
Commit only the reviewed declarative package and index on an explicit
publication branch, e.g. jarvis-community, using compare-and-swap head.
No force push, merge, release or private repo read for discovery. Do not
publish user's local changes or entire workspace. Review each update;
public Git history cannot guarantee secret erasure after publication.

## Package format and discovery
Fixed publication branch and bounded index at .jarvis/community/index.json;
package files under .jarvis/community/packages/<slug>/<version>/.
Index contains kind, slug, display name, version, schema version,
compatibility range, author attribution, license, domain tags, exact
manifest/content digests, requirements and release notes. Use immutable
provider instance/repository ID + package slug + commit + manifest digest,
not username/display name or stars as trust. Stable slugs lowercase ASCII.
Theme/configuration separate, can be composed locally. Catalog scans
official fork listing endpoints with pagination, quotas, cache, backoff,
manual refresh, incremental indexing; not clone full repositories or run
their code. Verify parent/root upstream lineage and public visibility
with official API, fetch fixed index and exact commit files only.
Direct import by verified URL also supported. Forks without index are
not packages. No claim complete scan when truncated or rate limited.
Cache can work offline; mark stale/deleted/unavailable, local install
remains pinned. Optional community index service later, not mandatory.
GitLab and GitHub identities not interchangeable. Duplicate display names
allowed with clear author/provider identity. Search fields: domain,
tags, languages, engine/model requirements, hardware/OS, cost/offline,
version, license, compatibility and evidence. No invented reputation
or guaranteed safety badge. User may report/hide a source; distinguish
verified origin, schema validity, actual test evidence and trust.

## Export is allowlist-only
Configuration may include portable role definitions, model identifiers,
workflow graphs, tool references, resource preferences, voice preferences,
theme palette/layout and requested permissions (never grants).
Professional fields unrestricted: engineering, astronomy, chemistry,
mathematics, education, writing, audio, accessibility and general use.
Portable requirements identify models/engines by reviewed catalog IDs and
version, hardware class or generic SSH/HPC requirement; map to local
connections and paths after import. No tokens, API keys, passwords,
SSH keys/config, real IPs/hostnames, personal paths, account details,
project files, chats, memory, recordings, raw logs, system commands,
custom executable code, embedded URLs/hooks, hidden prompts or grants.
Free text may contain secrets; typed field validation plus explicit export
preview, local secret scan and owner review necessary; do not claim
perfect detection. For v1 use structured role text as untrusted
instructions, not authority; bound and review every text field.
Themes only validated palette/layout/typography tokens in a constrained
renderer, no CSS/JS/HTML, external assets, scripts or permission sections.
Keep readable contrast and accessibility; reset/rollback to safe theme.

## Import and updates
Read manifest and files at exact immutable commit. Strict schema parser
with unknown/duplicate fields rejected, type/size/depth limits, exact
hashes, no symlinks/path traversal/archive extraction, executable files,
submodules, Git hooks or arbitrary network loads. Show diff, dependencies,
license, local model/engine availability, cost and requested access.
Install inactive local copy, no activation, grants, downloads, shell,
MCP server, SSH, cloud disclosure or network calls just by import.
Map local resources manually or through reviewed aliases; missing
requirements remain HOLD. Dependency installations and permission
requests use existing Market/Privacy and independent approval. User
can edit own copy, pin or roll back; updates are reviewable diffs, never
silent replacements of running presets. Keep provenance and credits.
No imported permission can widen effective owner/OS policy. Theme
preview temporary, settings independent of permissions. Publication
does not publish applied user's local secrets or modifications elsewhere.

## Private customization and local backups
Private repository links use a separate explicitly authorized read path,
not public discovery. Local LLM can propose a customized inactive copy;
full text settings snapshots and local asset mapping are defined in
[Configuration recovery](CONFIGURATION_RECOVERY.md). Public exports remain
strictly separate; never auto-publish private-derived content.

## Licensing
Jarvis fork code remains AGPL-3.0-only; individual data-only theme or
configuration license needs explicit rights/compatibility review and
notices, not blanket relicensing of upstream. Initial fixture accepts
only AGPL-3.0-only, CC0-1.0, MIT labels as provisional supported metadata;
this is not a determination of redistribution rights. Default recommend
AGPL-3.0-only for project-derived configurations, separately review
assets. Preserve attribution and scientific citations.

## Implementation sequence and acceptance
M0 typed metadata/preview/review drift fixture (community_market.rs);
M1 strict versioned manifest parser, content hashes, bounded export
allowlist/secret checks and local import staging with no effects;
M2 GitHub/GitLab account adapters and repository inspection using scoped
vault; M3 explicit fork/publication workflow with exact consent and
unknown-outcome reconciliation; M4 fork discovery/catalog/cache with
actual public test forks and rate-limit/pagination tests; M5 GTK
Community/Theme/Connections flows, local dependency mapping, updates
and rollback; M6 adversarial review, two real consenting test accounts,
cross-provider and Debian/Ubuntu/COSMIC physical acceptance.
Separate from original 35 gates; no release or automatic activation.
Fixture validates typed metadata, section/size/slug constraints,
theme isolation, exact preview/source and publish-plan drift only.
It does not parse bytes, compute hashes, verify fork lineage/credentials,
authenticate author, grant permissions or perform effects. Tested
observations must not be confused with real provider evidence.

Official sources, consulted 2026-11-29:
- https://docs.github.com/en/rest/repos/forks
- https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/deciding-when-to-build-a-github-app
- https://docs.gitlab.com/api/project_forks/
- https://docs.gitlab.com/integration/oauth_provider/
- https://docs.gitlab.com/security/tokens/access_token_scopes/
- https://docs.gitlab.com/api/repository_files/
