# Tihulu-Jarvis — General Multi-Agent Orchestration & Auto 1

Owner scope, 2026-11-29: general-purpose chat and projects, not a Science &
Research prerequisite. Extend existing Agent Workshop #539, Privacy #657,
Remote Compute #652, Market #655, Workspaces #508 and Rust-first #509.
Do not create a second authority, scheduler or resource ledger.

## Chat controls and user-defined presets

In any ordinary chat (project optional), select a preset, general
coordinator model/connection, team mode (single, automatic or custom)
and compute placement. Show active choices in chat header/composer,
effective permissions, privacy policy, estimated costs and resource caps.
User can save, duplicate, edit, import/export secret-free preset manifests,
reset to defaults, pin per-session or set default for new chats. Do not
alter existing profiles. Auto 1 is opt-in, not the global default. Built-in
preset revision immutable; editing creates custom preset. Selection binds
exact session, optional project, model and connection identities, team
revision and policy generation. Changes with active tasks require review,
cancel/drain or explicit new session, no automatic permission inheritance.
Custom presets can narrow and defer to the existing policy, not override
hard host restrictions or issue grants. Existing profiles use existing
policy, not Auto 1's rules. Keep current local Jan/Qwen host executor
eligibility until separately verified and approved.

## Compact chat and voice entry
Use compact preset/coordinator selectors and an optional advanced drawer.
Reusable agents, SSH hosts, HPC profiles and voice settings are defined in
separate portals. Voice and text share the same session and coordinator;
see [Harness roadmap](HARNESS_UPSTREAM_ROADMAP.md). No extra authority.

## Team Builder
[Hybrid Team Builder](HYBRID_TEAM_BUILDER.md) defines reusable members,
per-task routing, reviewers, targets and bounded replicas; chat stays compact.

## Tihulu-Jarvis-Auto 1 (owner-specified)

| Chain | Shell |
|---|---|
| Local | Ask |
| Cloud | Deny |
| Local -> Local Agent | Ask |
| Cloud -> Local Agent | Ask |
| Local -> Cloud Agent | Deny |
| Cloud -> Cloud Agent | Deny |

Arrows mean a coordinator spawns a subagent. The executor is the final
agent. Ask means an exact local owner approval is needed, not an effect
grant. Existing hard deny, local-only, directory scopes, model eligibility,
OS confinement, budget and task-specific broker remain authoritative.
Direct cloud shell never allowed. Deeper or unknown Auto 1 chains denied
until explicitly reviewed. Custom presets may restrict the six paths;
no unrestricted direct cloud host execution. A cloud coordinator can
propose work to an eligible local agent; it cannot acquire that agent's
shell access or bypass the owner. All local and SSH shell effects need
their separate exact authorizations; remote target and egress policies
are additional. No shell-as-SSH escape.

## General role-based orchestration

Coordinator interprets user task, proposes decomposition, role assignment,
dependency DAG, acceptance criteria, resources, risk and budget. Roles
include general researcher, coding, testing, document specialist, system
operator, security reviewer, translator, creative specialist, data analyst,
and optional science roles (astrophysicist, mathematician, simulation
engineer, numerical/reproducibility reviewer). User can define profession
or custom role, choose model, tools, directories, execution target and
replica count. Role is a task prompt/configuration, not a verified human
professional or permission. No agents required for ordinary conversation.
Independent tasks can run in parallel; dependent tasks wait for verified
artifacts. Reviewers independently check results, failures and uncertainties;
coordinator synthesizes only grounded outputs. User sees team, tasks,
approval queue, logs, status, cost, retry/cancel and hard stop.

Model route (local/approved cloud) is independent of execution location
(none/local/approved SSH host/HPC allocation). Any eligible local agent
can propose a remote task or be configured as a dedicated SSH worker.
Multiple replicas can target the same or different approved hosts.
Cloud agents plan/research only, never directly run host or remote shell.
Local broker resolves approved tasks, actual host identity, account,
scheduler, immutable input, exact command/engine and directory, separate
remote disclosure/transfer approvals, no login-node heavy compute.
Existing host_pool, budget, approval, session and remote_compute remain
authoritative. Current local live worker cap is 10; initial DAG allows
up to 1024 proposed replica items, 256 task definitions, at most 64
approved hosts. These are fixture bounds, not guaranteed concurrency
or cluster capacity. User chooses count subject to approved resources,
site limits, concurrent agent cap, per-host reservation, token/cost,
deadline and output limits. Larger teams queue in bounded waves, no
unbounded recursion, automatic cost escalation or double submit.
Actual agent pool and SSH runtime remain pending.

## Auto 1 local-context minimization

Auto 1 local agent retains original context in scoped local workspace.
Before any outbound cloud message, use typed allowlisted observations,
data classification and local minimization, not raw terminal transcript.
Examples: IP address, hostname, USB serial/tag, MAC, path, user name,
private dataset IDs and unpublished research are omitted unless needed.
Use safe local-only mapping of session-scoped opaque references to exact
values (e.g. HOST_A, DEVICE_A); actual cloud payload contains only approved
aliases and task facts. Cloud returns proposals referencing aliases.
Local agent resolves them under same session/owner/target scope, validates
command and asks for shell permission. Never blindly substitute into
shell strings. Aliases are not authentication or authorization and cannot
cross sessions/providers by default. Unknown classification HOLD; necessary
sensitive disclosure shows exact minimized payload, recipient, purpose and
retention warning; separate consent and existing classification policy
must both allow it. Credentials and system passwords never disclosed.
No hidden reasoning export, no raw attachments/logs/metadata sent as
fallback. Redact or block prompt injection in tool outputs; arbitrary
summaries not proof of safety. Real alias vault, typed egress, exact
consent, cloud response binding and leakage tests pending.
Initial diagnostic fixture exposes only finite enum status, no private
raw data; no generic text sanitizer or actual alias-resolution engine.

## Coordination execution quality
The [coordination architecture](COORDINATION_ARCHITECTURE.md) defines
single-owner runtime, task/evidence contracts, failure recovery and
single-agent comparative benchmarks. Keep ordinary chat lightweight.

## Evidence and documentation

Rust pure fixtures: Auto 1 six-path matrix, typed minimization, general
role/DAG placement and chat selection. No real agent dispatch, remote
connection, shell, provider egress or authorization. Update README and
portal docs in each successor, record credits; #658 four workflows PASS.
Production and physical acceptance unchanged.
