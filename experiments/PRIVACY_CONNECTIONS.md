# Tihulu-Jarvis — Privacy, Connections and Engine Foundry portal

Owner scope 2026-11-29. Reuse #504/#505/#508/#509/#539/#655. Rust-first
incremental core, native GTK target; Python and scientific engines remain
isolated workers. Preserve stable Python application until parity, security
and physical acceptance. No alternate authorization authority.

## Applications to engines
Any selected application can be proposed for Engine Foundry inspection, not
promised convertible. Inspect installed identity, official API/SDK/CLI,
reviewed optional CLI-Anything adapter, documented IPC, then original
headless library only if rights and source permit; GUI-only adapter
explicitly labeled and scoped, never claimed headless. No unauthorized
reverse engineering, license bypass or arbitrary command generation.
Owner reviews exact supported operations, source/version/license, dependency
plan, platform, data types, scopes, resource cost and rollback. Build/test
isolated, verify result and manifest, separately approve activation. Publish
reviewed engine entry under Market > Engines > My Engines, with parent app,
adapter type, executable digest, installed location, per-operation
permissions, version/history, source credits, compatibility, dependencies,
test evidence, enable/disable, update/remove and projects using it. Share
typed artifact contracts with other engines; each step independent grant.
Discovery/proposal is not activation. Never install or convert automatically.

## Privacy Portal
Global kill switches, permission profile, project, session, model, task
scope and currently active OS grants. Show effective access and reason
for denial/ask, scope/expiry, origin and recent redacted events. Separate
microphone, camera, screenshot, live screen sharing, mouse, keyboard,
clipboard read/write, file read/write/delete, network, cloud disclosure,
shell, install and remote compute. Default deny absent reviewed rule;
ask/one-time/time-limited/session/persistent owner choice within ceiling.
Policy edits require trusted owner, monotonic generation, revoke old
approval/capture handles, cancel affected owned tasks and verify drain;
no model or project instructions can grant access. Model changes never
inherit another model's grants. Hard Stop and revoke all always visible.
Cloud model proposes only, no direct host control; approved local broker
and explicit minimized disclosure required. App permissions do not override
OS portal refusal. User-visible current capture indicator and device/surface
selection, independent scopes for input vs viewing. Disable capture around
native auth. Do not promise secure screenshot exclusion until verified.

Directory scopes: explicit approved root identity, per-project and
per-session narrower root sets, separate read/write/delete and sandbox
working directory. Default general chat no filesystem. Directory selector
is not confinement; deny path traversal, symlink/mount replacement,
inherited descriptors, process escape, unrestricted network and unintended
read of host secrets. Enforce actual per-worker OS isolation before effect,
not just lexical paths. On Linux evaluate bubblewrap, Landlock (kernel ABI
and limitations), namespaces and exact descriptor-relative path handling;
no permissive fallback if unavailable. OS device/desktop controls via
XDG Desktop Portal ScreenCast, RemoteDesktop, FileChooser, PipeWire and
ashpd/zbus as compatible; verify COSMIC Wayland support and real revoke.
Separate microphone device broker, do not assume portal covers all capture.
Rust read-only projection fixture intersects five exact identity layers
(profile/project/session/model/task), existing PolicyStamp, root digests,
deny and ask; WithinCeilings is NOT permission, not an OS sandbox, and
does not replace existing approval registry/hard admin/OS policy. Root
digests are trusted already-resolved values, not paths. General chat
scope and root containment need live implementation.

## Model Connections portal
Provider accounts and per-model routes, API keys/tokens, OAuth where
officially supported (OpenAI, Anthropic, Google, NVIDIA, OpenRouter,
GLM and others only after provider-specific interface review); local
Jan/Ollama and custom approved endpoints, remote host profiles.
Do not promise OAuth on providers/models that do not expose it; API
credentials and subscription authentication are distinct. Separate API
credential screen from chat and model. Password/API key masked in
trusted local UI; never pass to model, logs, prompt, terminal command,
portable workspace, cloud or other provider. Store in OS Secret Service
or supported platform keychain; no plaintext fallback. Show redacted
connection ID, provider, account, scopes, expiry, model availability,
budget/usage, last verified, test/reconnect/rotate/revoke/remove.
Native OAuth uses external browser authorization code + PKCE S256,
state, exact redirect/issuer, short lifetime, one-use callback, scopes
and explicit authorization; OIDC nonce if applicable. Never scrape
tokens from browser cookies, embed passwords, bypass provider terms or
treat all OAuth tokens as API keys. Broker obtains/refreshes scoped token
without exposing it to model. Model-level tool permissions, remote/cloud
data permissions and provider auth are independent. Revoke connection
stops new requests and reconciles in-flight tasks; remote revocation
provider-dependent. Test endpoint identity, TLS, private network policy,
redirect and SSRF; no arbitrary endpoint forwarding of credentials.
User can set per-model permissions independently of provider account.
Never reuse system admin password as API credential. No real secrets
or OAuth request in this draft.

References:
- https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.RemoteDesktop.html
- https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html
- https://docs.rs/ashpd/latest/ashpd/desktop/index.html
- https://www.kernel.org/doc/html/latest/userspace-api/landlock.html
- https://www.rfc-editor.org/info/rfc8252/
- https://www.rfc-editor.org/rfc/rfc9700.html

## GitHub and GitLab Connections
Separate provider account linking, selected repository read/inspection and
explicit effect approval for write/fork/publish. Use existing vault and
policy broker, not model credentials. See [Community Market](COMMUNITY_MARKET.md)
for provider scope constraints, public export review and fork discovery.

## Auto 1 preset scope
See [Agent Orchestration & Auto 1](AGENT_ORCHESTRATION.md) for the exact
six-path shell matrix and local-context minimization. These rules are
specific to Auto 1, not global defaults. Custom presets cannot broaden
existing hard ceilings. No raw terminal disclosure or automatic shell grant.

## Acceptance
Rust typed projection first; integrate with existing single policy/runtime,
durable owner edits/audit, exact root and OS enforcement, real portal and
credentials broker, GTK portal, model connection/engine conversion
workflows, adversarial and independent physical acceptance. Keep prior
35-gate ledger unchanged. No actual application conversion, install,
token collection, OAuth, screen/device access or production activation.

## Expanded portal controls (owner follow-up)
See [Portal control specification](PORTAL_CONTROL_SPEC.md) for explicit
per-model shell, interactive/background shell, process launch, directory
scopes, transfers, memory and recording, and cross-portal management.
The read-only Rust fixture now covers 30 access kinds. No changes to
host executor eligibility or actual OS authority.
