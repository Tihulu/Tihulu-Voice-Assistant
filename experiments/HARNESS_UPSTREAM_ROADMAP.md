# General harness and orchestration integration roadmap

Owner follow-up 2026-11-29. General chat and projects, including voice.
Extends #539, #660, #504/#507, #657 and #652. Rust core remains sole
coordinator, budget owner and approval broker; no mandatory third-party
harness, alternate authority, automatic install or upstream execution.

## Rechecked owner references and upstream evidence

| Source | Observed evidence | Planned use |
|---|---|---|
| [Agent Orchestration Setup](https://github.com/OrcunSamiTandogan/agent-orchestration-setup) | master README blob 6021752f99e8b9d0cf703480c993c4a842180912; earlier #539 source and MIT license review | Workshop, independent Pi/DSH/Codex/Claude/terminal sessions, setup/readiness, selected/actual cwd identity; launcher not sandbox |
| [CLI-Anything](https://github.com/HKUDS/CLI-Anything) | main README blob 8a78b5420911eff5e7cc219bf1ecb2a12b562874, advertises Apache-2.0 and CLI-Hub | optional per-app adapter discovery, typed CLI output and real app tests; never blindly install or run generated scripts |
| [ACP Rust SDK](https://github.com/agentclientprotocol/rust-sdk) | main README blob 7b2ee7c55f38f513d6bc47302cf9950f6b2e3513; stable v1, preview v2, proxy/conductor/test tools | compare with existing ACP fixtures; pinned SDK after MSRV/license/security review |
| [OpenHands SDK](https://github.com/OpenHands/software-agent-sdk) | main README blob 386dc8945133cb51969192b0b29c8396719cbff6, advertises MIT | optional isolated coding worker and remote workspace patterns; no inherited credentials or host shell |

Blob IDs identify README content, not release pins. Exact source/release,
license, SBOM, dependency advisories, compatibility and tests required.

## Candidate order

P0: ACP stable v1 and official Rust SDK, native Jan/Qwen and OpenCode typed
routes, MCP Rust SDK (https://github.com/modelcontextprotocol/rust-sdk)
as separate tool transport, not grants. ACP v2 remains separately gated.
P1: Pi RPC (https://pi.dev/), Codex app-server and Claude Agent SDK,
DeepSeek Harness (https://github.com/deepseek-ai/deepseek-harness);
use structured session/event/permission APIs, not terminal scraping.
OpenHands optional isolated coding adapter.
P2: TinyAgents (https://github.com/tinyhumansai/tinyagents), Basis
(https://github.com/oops-rs/basis), ai-harness
(https://github.com/MarkNygaard/ai-harness), Awaken
(https://github.com/AwakenWorks/awaken): README-level architecture
candidates for typed state graphs, middleware, workflow DAGs, protocol
serving and isolated worktrees. No adoption decision until source audit.
LangGraph (https://github.com/langchain-ai/langgraph) checkpoint/interrupt
patterns, A2A remote task protocol and local redacted OpenTelemetry
observability remain previously tracked references. No parallel scheduler.
P3: Kubernetes Agent Sandbox (https://github.com/kubernetes-sigs/agent-sandbox)
and gVisor (https://github.com/google/gvisor) for optional server-side
isolation only when supported. Local desktop stays lightweight; no
mandatory containers/Kubernetes. Cluster rules and exact SSH/HPC allocation
remain authoritative. Investigate Bubblewrap/Landlock first for desktop.

Acceptance sequence: pin and audit -> isolated synthetic protocol tests ->
exact session/cancel/drain and budget tests -> adversarial malformed events,
credential/egress and policy drift tests -> actual disposable adapter pilot ->
independent physical acceptance -> optional Market availability. Never
treat adapter capability as a grant; Auto 1 only affects its own preset.
Reject auto-approval, unbounded replay, raw terminal egress, arbitrary
extensions and inherited shell. Existing #99 transport and stable gates hold.

## Team routing follow-up
See [Hybrid Team Builder](HYBRID_TEAM_BUILDER.md) for CrewAI, OpenAI Agents
SDK, AutoGen and Temporal Rust research references and team UX/acceptance.
No new mandatory runtime.

## Compact chat and definition portals (owner clarification)

Chat is conversation-first and voice-first, not a settings dashboard.
Persistent controls: compact preset and coordinator selectors, small
execution/team indicator, attachment, microphone/PTT, send/stop.
Advanced popover or side drawer shows team selection, local/SSH/HPC/hybrid,
budgets, scope, language/voice, active tasks and pending approvals.
No scientific project required; ordinary single-model chat remains easy.
Use progressive disclosure, keyboard navigation and narrow-window layout.
Agent Workshop defines reusable role, model/connection, harness, tools,
permissions, root, execution profile, replica count, limits and acceptance.
Connections > Remote Hosts defines SSH host alias, port/user, pinned key,
auth method via trusted OS, jump host and connection test; Compute > Profiles
defines scheduler/account/partition/resource limits and data locations.
Preset Builder links definitions by revision, chooses coordinator/team,
fallbacks and privacy policy; per-chat overrides reviewed and saved as
new custom preset if requested. Never store secrets in exported definitions.
Model location, voice processing location, compute location, storage and
approval remain independent. Default to existing single chat profile.
Voice Settings defines STT/TTS engine, mic/speaker, language auto/TR/EN/DE,
push-to-talk, optional explicitly enabled wake word, voice activity,
interrupt/barge-in, text preview, voice output and offline fallback.
Voice Agent is the conversational front end to the same coordinator,
session, preset, task and permission broker; not an extra agent with
special privileges. Voice-only, text-only and mixed mode. Do not count
audio transport as a task worker. Optional speech/voice model selection
independent of reasoning model. Explicit mic permission and visible
listening state; stop/cancel, no always-listening by default. No audio to
cloud without separate informed consent, no passwords via speech, no
approval bypass. Distinguish interrupt speech from cancel/drain task.
Physical audio, GTK, SSH and live harness integration remain pending.

#659 Rust tests and Clippy passed per failed job logs; rustfmt failed on
one agent_team assertion. Successor fixes the reported line; fresh CI
required. Previous candidate and evidence retained.
