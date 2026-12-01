# Tihulu-Jarvis

A local-first, conversation-driven desktop assistant, with native Linux
GTK UI and an incremental Rust-first core. Repository name:
Tihulu-Voice-Assistant.

## Project status

**Development preview; not a production release.** The existing Python/GTK
application is retained while Rust components are developed and verified in
isolated experimental branches. New scientific engines, HPC, portals and
privacy controls described below are experimental or planned, not a claim
of installed or operational features.

The [roadmap and acceptance ledger](https://github.com/Tihulu/Tihulu-Voice-Assistant/issues/79)
is authoritative. The previously frozen production-preview candidate #138
has scoped independent test evidence; physical owner acceptance and
release gates remain separate. Do not use an experimental branch as a
stable installer.

## Conversation workspace design preview

The desktop draft opens in Chat & Voice. Choose **Open CSV** to review a local analysis
file, or connect a model for a conversation. An orbit card shows its source file and
sample count and offers a larger plot and a numerical table. **Tools and settings**
groups model, agent, activity and permission pages. **New conversation** asks before
clearing work from the current window.

The [workspace design](docs/CONVERSATION_WORKSPACE_DESIGN.md) covers the intended
project and conversation navigation, scientific workflows, voice, compute and Paper
Studio. Persistent chat selection and the complete research-to-paper workflow have
separate implementation and acceptance records in [the UX tracker](https://github.com/Tihulu/Tihulu-Voice-Assistant/issues/667).

## Development areas

| Area | Design / tracking |
|---|---|
| Rust core, policy, runtime and native UI | [Architecture #509](https://github.com/Tihulu/Tihulu-Voice-Assistant/issues/509), [Agent Workshop #539](https://github.com/Tihulu/Tihulu-Voice-Assistant/issues/539) |
| Chat, project sessions and directory scopes | [Workspaces #508](https://github.com/Tihulu/Tihulu-Voice-Assistant/issues/508) |
| Application adapters and generated engines | [Engine Foundry #504](https://github.com/Tihulu/Tihulu-Voice-Assistant/issues/504), [Computer Use #505](https://github.com/Tihulu/Tihulu-Voice-Assistant/issues/505) |
| Scientific tools, archives and workflows | [Science & Research](experiments/SCIENCE_RESEARCH.md), [On-demand engines](experiments/ON_DEMAND_ENGINE_MARKET.md) |
| Optional TimesFM time-series forecasting | [TimesFM](experiments/TIMESFM_FORECAST.md) |
| SSH/HPC, Fortran and portable projects | [Remote Compute & Workspace](experiments/REMOTE_COMPUTE_WORKSPACE.md) |
| Universal scientific/application compatibility and runner updates | [Universal Market](experiments/UNIVERSAL_COMPATIBILITY_MARKET.md) |
| Agent platform, optional Colibri local CPU telemetry and read-only agent UI | [Integration study](experiments/AGENT_PLATFORM_COLIBRI_STUDY.md) |
| Current stable Rust, efficiency and Linux compatibility | [Rust/Linux](experiments/RUST_EFFICIENCY_LINUX.md) |
| Professional native UI and upstream design study | [Native catalog pilot](experiments/native-market-slice/UPSTREAM_DESIGN_STUDY.md) |
| Portable development context and vector index | [Handoff](experiments/project-context/HANDOFF.md) |
| Models, libraries, packages, dynamic discovery and updates | [Unified Market](experiments/UNIFIED_MARKET.md) |
| Model permissions, OAuth and token storage | [Privacy & Connections](experiments/PRIVACY_CONNECTIONS.md) |
| General-purpose agent teams and chat presets | [Agent Orchestration & Auto 1](experiments/AGENT_ORCHESTRATION.md) |
| Harness integration and voice-first chat | [Harness roadmap](experiments/HARNESS_UPSTREAM_ROADMAP.md) |
| Hybrid team assignments and role editor | [Hybrid Team Builder](experiments/HYBRID_TEAM_BUILDER.md) |
| Coordination quality, sequential pilot and typed durable ACP dependency admission | [Coordination architecture](experiments/COORDINATION_ARCHITECTURE.md) |
| Paper Studio — LaTeX, citation review, research-to-paper, optional Overleaf | [Paper Studio](experiments/PAPER_STUDIO.md) |
| Local AI customization, exact review, native text snapshot pilot and asset reuse | [Configuration recovery](experiments/CONFIGURATION_RECOVERY.md) |
| Community configurations and themes | [Community Market](experiments/COMMUNITY_MARKET.md) |
| Unified portal controls and user workflows | [Portal control specification](experiments/PORTAL_CONTROL_SPEC.md) |
| Community credits and third-party references | [Acknowledgements register](experiments/UPSTREAM_ACKNOWLEDGEMENTS.md) |

## Design principles

- Rust-first control plane; existing Python, Fortran, C/C++ and Julia
  scientific engines remain in their validated runtimes.
- Optional packages and scientific models: discover first, install only
  with explicit consent; manage local, external or authorized remote storage.
- Explicit local owner approval and least privilege. Cloud models do not
  directly execute host shell operations. Model-, session- and project-level
  scopes cannot override the hard policy or operating-system restrictions.
- OS-owned administrative authentication; API credentials separate from chat.
- Reproducible scientific provenance, pinned dependencies, cancellation,
  staged artifacts and independently verified acceptance.

## License

Tihulu-Jarvis's own project code is licensed under **GNU Affero General
Public License v3.0 only (AGPL-3.0-only)**; see [LICENSE](LICENSE).
Python and Rust package metadata use the same SPDX identifier.
Third-party libraries, independent engines, models, data and tools
retain their respective licenses and required notices; availability
in the Market is not a grant to redistribute them. See the
[licensing and attribution policy](experiments/LICENSING.md).

## Documentation and contributions

Update affected README/Markdown documentation with every relevant change.
Distinguish fixture evidence from real runtime support, record unresolved
gates, and keep upstream community attribution current throughout development.
See the [portal specification](experiments/PORTAL_CONTROL_SPEC.md) for the
documentation rule and [acknowledgements](experiments/UPSTREAM_ACKNOWLEDGEMENTS.md)
for credit obligations.

Installation and release instructions must correspond to an accepted release
or explicitly identified candidate. No new production installation command
is asserted by this experimental README.

Experimental Science catalog: QFitsView and DPUSER optional private FITS/image/cube/analysis proposals; see [Science & Research](experiments/SCIENCE_RESEARCH.md). Catalog only, no automatic installation or execution; ESO qfits legacy reference separate.
