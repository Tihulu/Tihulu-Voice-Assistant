# Tihulu-Jarvis — upstream credits and acknowledgements register

Owner requirement (2026-11-29): at completion the product About section
must thank and link **every repository actually used or materially relied
upon**. Keep this register throughout development; do not reconstruct it
only at release. Include general Jarvis, Rust/harness, scientific engines,
MCP, datasets, UI/audio and other subsystems. This is an initial candidate
inventory, not an exhaustive dependency audit or a claim of copied code.

## Release obligations

- Every integration PR records upstream name, canonical repo, author/team,
  exact release/commit, license/SPDX and license text location, reuse type
  (research reference, inspiration, code reuse, dependency, engine, data),
  modifications, required notices, citation/DOI and evidence.
- About > Acknowledgements presents actual reused/influential projects,
  author/team, link, license and purpose; separate reviewed-only candidates.
- Generate third-party notices and SBOM from audited direct/transitive
  dependencies; preserve copyright and license obligations separately from
  thanks. For science output, cite data release, instrument, software and
  papers; honor Gaia/DPAC, ESO, ESA, NASA and other archive acknowledgements.
- Never imply endorsement or mark a reviewed candidate integrated.
  Check full historical PRs and dependency lockfiles before release;
  unresolved attribution is a release checklist item. Update the register
  as additional sources are considered or adopted.

## Initial repository inventory (research/candidate; adoption, pin, license pending)

- [adsabs/scix-mcp](https://github.com/adsabs/scix-mcp)
- [agentclientprotocol/agent-client-protocol](https://github.com/agentclientprotocol/agent-client-protocol)
- [amerand/PMOIRED](https://github.com/amerand/PMOIRED)
- [astroautomata/PySR](https://github.com/astroautomata/PySR)
- [astropy/astropy](https://github.com/astropy/astropy)
- [astropy/astroquery](https://github.com/astropy/astroquery)
- [astropy/photutils](https://github.com/astropy/photutils)
- [astropy/specutils](https://github.com/astropy/specutils)
- [BLAST-WarpX/warpx](https://github.com/BLAST-WarpX/warpx)
- [danieljprice/phantom](https://github.com/danieljprice/phantom)
- [datalayer/jupyter-mcp-server](https://github.com/datalayer/jupyter-mcp-server)
- [deepseek-ai/deepseek-harness](https://github.com/deepseek-ai/deepseek-harness)
- [deepseek-ai/DeepSeek-Prover-V2](https://github.com/deepseek-ai/DeepSeek-Prover-V2)
- [dtamayo/reboundx](https://github.com/dtamayo/reboundx)
- [entity-toolkit/entity](https://github.com/entity-toolkit/entity)
- [fkiwy/AstroToolBox](https://github.com/fkiwy/AstroToolBox)
- [gaia-dpci/GaiaXPy](https://github.com/gaia-dpci/GaiaXPy)
- [hannorein/rebound](https://github.com/hannorein/rebound)
- [HKUDS/CLI-Anything](https://github.com/HKUDS/CLI-Anything)
- [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph)
- [lean-dojo/LeanDojo-v2](https://github.com/lean-dojo/LeanDojo-v2)
- [lightkurve/lightkurve](https://github.com/lightkurve/lightkurve)
- [lkreidberg/batman](https://github.com/lkreidberg/batman)
- [ManimCommunity/manim](https://github.com/ManimCommunity/manim)
- [MESAHub/mesa](https://github.com/MESAHub/mesa)
- [modelcontextprotocol/modelcontextprotocol](https://github.com/modelcontextprotocol/modelcontextprotocol)
- [NASA-IMPACT/astroquery-mcp](https://github.com/NASA-IMPACT/astroquery-mcp)
- [OpenHands/software-agent-sdk](https://github.com/OpenHands/software-agent-sdk)
- [OrcunSamiTandogan/agent-orchestration-setup](https://github.com/OrcunSamiTandogan/agent-orchestration-setup)
- [PlasmaPy/PlasmaPy](https://github.com/PlasmaPy/PlasmaPy)
- [Qiskit/mcp-servers](https://github.com/Qiskit/mcp-servers)
- [qutip/qutip](https://github.com/qutip/qutip)
- [SmileiPIC/Smilei](https://github.com/SmileiPIC/Smilei)
- [stammler/dustpy](https://github.com/stammler/dustpy)
- [sympy/sympy](https://github.com/sympy/sympy)
- [VirtualPlanetaryLaboratory/vplanet](https://github.com/VirtualPlanetaryLaboratory/vplanet)
- [vortex-exoplanet/VIP](https://github.com/vortex-exoplanet/VIP)
- [waqasbhatti/astrobase](https://github.com/waqasbhatti/astrobase)
- [yusong652/yade-mcp](https://github.com/yusong652/yade-mcp)

## Data / reference organizations (separate from code repository credits)

- ESA Gaia / DPAC, ESO, ESA, NASA, STScI, HEASARC, Chandra X-ray Center,
  JAXA DARTS, CDS, JMMC, IVOA, NASA EMAC, ASCL, SciX/ADS.
- Track applicable dataset/software-specific acknowledgement and citations;
  source browsing is not the same as data usage or software integration.

## Status

This seed is partial and explicitly NOT the final About page.
No upstream code was copied in this proposal; no new dependency installed.

## Remote Compute, Fortran and storage candidates

- [fortran-lang/fpm](https://github.com/fortran-lang/fpm)
- [fortran-lang/stdlib](https://github.com/fortran-lang/stdlib)
- [fortran-lang/fftpack](https://github.com/fortran-lang/fftpack)
- [fortran-lang/minpack](https://github.com/fortran-lang/minpack)
- [fortran-lang/vscode-fortran-support](https://github.com/fortran-lang/vscode-fortran-support)
- [ramses-organisation/ramses](https://github.com/ramses-organisation/ramses)
- [pencil-code/pencil-code](https://github.com/pencil-code/pencil-code)
- [Parsl/parsl](https://github.com/Parsl/parsl)
- [facebookincubator/submitit](https://github.com/facebookincubator/submitit)
- [dask/dask-jobqueue](https://github.com/dask/dask-jobqueue)
- [joblib/joblib](https://github.com/joblib/joblib)
- [openssh/openssh-portable](https://github.com/openssh/openssh-portable)
- [SchedMD/slurm](https://github.com/SchedMD/slurm)
- [apptainer/apptainer](https://github.com/apptainer/apptainer)
- [spack/spack](https://github.com/spack/spack)
- [microsoft/vscode](https://github.com/microsoft/vscode)
- [dask/dask](https://github.com/dask/dask)

Research and architecture references only; exact usage, licenses and pins pending. GNU Fortran was used for the original local orbit fixture, not copied source; record toolchain version and compiler license separately. VS Code Remote-SSH is a product/interface reference, not permission to redistribute its extension.


## On-demand engine market and PLUTO references (2026-11-29)
Research and architecture references, not installed or copied:
- [plaNETic](https://github.com/joannegger/plaNETic) — Joanne Egger and collaborators; planetary interior inference.
- [NASA EUROPA](https://github.com/nasa/europa) — NASA Ames planning; owner name ambiguous, candidate only.
- [PlanetProfile](https://github.com/vancesteven/PlanetProfile) — planetary interiors.
- [MESPA](https://github.com/uzhplanets/mespa) — planet structure.
- [Planit](https://github.com/PhilJCarter/planit) — impact simulation analysis.
- [PLUTO official](https://plutocode.ph.unito.it/) — Andrea Mignone and PLUTO development team; public GPL source, exact version/license audit pending; official download page identifies 4.4-patch4 (June 2026). [Original paper](https://arxiv.org/abs/astro-ph/0701854).
- [gPLUTO](https://plutocode.ph.unito.it/pluto-gpu.html) — PLUTO team / SPACE CoE, C++ OpenACC GPU engine; separate release and license audit.
- [PyPLUTO](https://pypluto.readthedocs.io/en/stable/) — output analysis; [paper](https://arxiv.org/abs/2501.09748). Exact repository, authors, pin and license to be verified before use.
No new third-party source downloaded or executed. Official URLs and documentation are references; not a license or source audit. Retain required scientific citations separately from About thanks.


## Unified Market native authorization references (2026-11-29)
- [polkit-org/polkit](https://github.com/polkit-org/polkit) — freedesktop.org
  authorization framework; official reference manual informed the
  OS-owned authentication boundary.
- [PackageKit/PackageKit](https://github.com/PackageKit/PackageKit) —
  PackageKit community, freedesktop.org D-Bus transaction and security
  documentation informed the proposed system-package adapter.
Research/design references only; no code copied or dependency installed.
Exact version, license and integration evidence pending.

## Privacy and connections research references (2026-11-29)
- [XDG Desktop Portal](https://github.com/flatpak/xdg-desktop-portal) — freedesktop.org portal interfaces.
- [ashpd](https://github.com/bilelmoussaoui/ashpd) — Rust desktop portal bindings, documentation reviewed.
- [Linux Landlock](https://www.kernel.org/doc/html/latest/userspace-api/landlock.html) — Linux kernel community, filesystem confinement documentation.
- [RFC 8252](https://www.rfc-editor.org/info/rfc8252/) and [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.html) — IETF OAuth native app/security guidance.
Research/design references only, no upstream code copied, no new dependency installed. Exact pins, licenses, runtime evidence pending.

## Portal controls and documentation checkpoint (2026-11-29)
No new external community or third-party dependency was used in this checkpoint; original Rust projection changes and documentation extend existing references. Continue ongoing attribution and historical reconciliation before release.

## General agent orchestration and Auto 1 checkpoint (2026-11-29)
Original Rust fixtures and documentation extend existing in-repo harness, budget and privacy references; no new external community code or dependency used. Keep existing credits and release audit.

## Harness roadmap and compact voice-first chat (2026-11-29)
Rechecked Agent Orchestration Setup, CLI-Anything, ACP Rust SDK and OpenHands SDK README evidence is recorded in HARNESS_UPSTREAM_ROADMAP.md. New candidates and research references (no installation, source reuse or full audit):
- [agentclientprotocol/rust-sdk](https://github.com/agentclientprotocol/rust-sdk)
- [modelcontextprotocol/rust-sdk](https://github.com/modelcontextprotocol/rust-sdk)
- [tinyhumansai/tinyagents](https://github.com/tinyhumansai/tinyagents)
- [oops-rs/basis](https://github.com/oops-rs/basis)
- [MarkNygaard/ai-harness](https://github.com/MarkNygaard/ai-harness)
- [AwakenWorks/awaken](https://github.com/AwakenWorks/awaken)
- [kubernetes-sigs/agent-sandbox](https://github.com/kubernetes-sigs/agent-sandbox)
- [google/gvisor](https://github.com/google/gvisor)
Exact releases, licenses and actual adoption pending. No external code copied.

## Hybrid Team Builder (2026-11-29)
Documentation research references; no new code reuse or installation:
- [crewAIInc/crewAI](https://github.com/crewAIInc/crewAI)
- [openai/openai-agents-python](https://github.com/openai/openai-agents-python)
- [microsoft/autogen](https://github.com/microsoft/autogen)
- [temporalio/sdk-rust](https://github.com/temporalio/sdk-rust)
Role assignment, handoffs, termination and durable workflow design; pin, license and dependency audit pending. Prior owner references retained.

## License confirmation (2026-11-29)
Free Software Foundation — official GNU AGPLv3 license text and GNU license FAQ, https://www.gnu.org/licenses/agpl-3.0.html ; https://www.gnu.org/licenses/gpl-faq.html . Existing license retained; see LICENSING.md. No new upstream code or dependency adopted.

## Coordination architecture checkpoint (2026-11-29)
Existing harness research references retained. Original joined Rust preflight and coordination quality specification; no new third-party code, dependency or research source used in this checkpoint.

## Artifact contract checkpoint (2026-11-29)
Original Rust reference builds on existing in-repo DAG, assignment and evidence concepts. No new external code, dependency or research source used. Existing upstream references retained.

## Owner-state readiness checkpoint (2026-11-29)
Original Rust projection and design references extend in-repo contracts. No new external source or dependency adopted; existing attribution retained.

## Coordination first-wave admission checkpoint (2026-11-29)
Original Rust integration reuses the existing in-repo HarnessWave, Session and budget contracts. No new external source or dependency used; existing acknowledgements retained.

## Local sequential coordination checkpoint (2026-11-29)
Original Rust pilot reuses the in-repo task contracts and HarnessWave/Session ledger. No new external code, dependency or research source adopted; existing credits retained.

## Sequential heartbeat checkpoint (2026-11-29)
Original Rust changes reuse the existing in-repo deadline, HarnessWave and artifact contracts. No new external source, code or dependency adopted; existing credits retained.

## Durable recovery inspection checkpoint (2026-11-29)
Original changes extend the existing native SQLite budget owner and its existing rusqlite dependency. No new upstream code, version, research source or dependency added; existing credits retained.

## Durable attempt correlation checkpoint (2026-11-29)
Original changes reuse in-repo Rust coordination and native SQLite/rusqlite replay history. No new external source, code or dependency adopted; existing acknowledgements retained.

## Checked durable ACP root checkpoint (2026-11-29)
Original Rust bridge reuses existing in-repo checked contracts, ACP v1 fixtures and native SQLite owner. No new external code, source, version or dependency adopted. Existing acknowledgements retained.

## Sequential durable ACP pilot checkpoint (2026-11-29)
Original Rust composition reuses in-repo typed ACP v1 and SQLite/rusqlite owner contracts. No new external source, version, code or dependency adopted. Existing acknowledgements retained.

## Community Market checkpoint (2026-11-29)
GitHub Docs — REST forks and GitHub Apps permission model: https://docs.github.com/en/rest/repos/forks and https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/deciding-when-to-build-a-github-app . GitLab Docs — project forks, OAuth, token scopes and repository files: https://docs.gitlab.com/api/project_forks/ ; https://docs.gitlab.com/integration/oauth_provider/ ; https://docs.gitlab.com/security/tokens/access_token_scopes/ ; https://docs.gitlab.com/api/repository_files/ . Official documentation consulted for provider-specific integration design only; no code copied, SDK installed or provider token issued. Exact API compatibility, terms and license review required before implementation. Original Rust typed preflight under AGPL-3.0-only.

## Configuration recovery and local asset reuse (2026-11-29)
Jan community official model management and data folder documentation: https://docs.jan.ai/desktop/manage-models ; https://docs.jan.ai/desktop/data-folder . Ollama official list-models API: https://docs.ollama.com/api/tags . Wolfram Research official WolframScript and installation documentation: https://reference.wolfram.com/language/ref/program/wolframscript.html ; https://reference.wolfram.com/language/workflow/InstallWolframScript.html . Consulted for discovery/linking design only; no SDK, model, commercial binaries, code or new dependency adopted. External applications require rights, local entitlement and interface validation; existing credits retained.

## Guided configuration approval checkpoint (2026-11-29)
Original Rust review/preflight and setup UX specification reuse the existing in-repo approval Registry and configuration contracts. No new upstream source, code or dependency adopted; existing acknowledgements retained.

## Exact settings approval checkpoint (2026-11-29)
Original Rust composition extends the existing in-repo configuration review and approval Registry. No new upstream source, code or dependency adopted; existing acknowledgements retained.

## Native text snapshot checkpoint (2026-11-29)
Original Rust code uses the existing bundled SQLite JSON functions via the existing rusqlite 0.41.0 dependency, and standard-library file IO. No new external source, dependency or copied code adopted. Existing SQLite/rusqlite acknowledgements retained. GUI-UX internal coordination #667, exact design 9b709cb, informed presentation boundaries only.

## Paper Studio checkpoint (2026-11-29)
Overleaf official Git integration and source/PDF download documentation: https://docs.overleaf.com/integrations-and-add-ons/git-integration-and-github-synchronization/git-integration ; https://docs.overleaf.com/managing-projects-and-files/downloading-a-project . Tectonic community compiler CLI/security documentation: https://tectonic-typesetting.github.io/book/latest/v2cli/compile.html . CTAN latexmk package documentation: https://www.ctan.org/pkg/latexmk/ . Reviewed for optional interface design only; no upstream code, template, compiler or dependency adopted. Exact version, license and security review pending. Original Rust contract under AGPL-3.0-only.

## Citation Assistant checkpoint (2026-11-29)
Official Crossref REST API metadata documentation https://www.crossref.org/documentation/retrieve-metadata/rest-api ; SciX search documentation https://scixplorer.org/scixhelp/search-scix/ and API overview https://playground.scixplorer.org/scixhelp/api-scix/ ; Zotero CSL styles https://www.zotero.org/support/styles and https://www.zotero.org/styles ; CTAN CSL LaTeX package https://ctan.org/pkg/citation-style-language . Reviewed for optional discovery and formatting design only. No external code, style, metadata record, package or dependency adopted. Original Rust fixture under AGPL-3.0-only; exact style version/license, scientific evidence and toolchain validation pending.

## TimesFM forecast checkpoint (2026-11-29)
Google Research TimesFM official repository https://github.com/google-research/timesfm ; 2.5 model card https://huggingface.co/google/timesfm-2.5-200m-pytorch ; 3.0 license https://huggingface.co/google/timesfm-3.0-pytorch/blob/main/LICENSE . Consulted for interface, bounds and license design. No copied code, model weights, package or dependency adopted; 3.0 weights restricted to non-commercial/non-production use. Original AGPL-3.0-only fixture.

## Dynamic Market discovery checkpoint (2026-11-29)
Official PyPI JSON API https://docs.pypi.org/api/json/ ; PyPI yanking https://docs.pypi.org/project-management/yanking/ ; GitHub releases REST https://docs.github.com/en/rest/releases/releases ; Hugging Face Hub API https://huggingface.co/docs/huggingface_hub/en/package_reference/hf_api . Consulted for read-only source design. No upstream code or dependency adopted, no runtime fetch or package installation. Original AGPL-3.0-only metadata fixture.

## Universal compatibility and portable context checkpoint (2026-11-29)
WineHQ https://www.winehq.org/ ; Valve Proton https://github.com/ValveSoftware/Proton ; Bottles official runners https://docs.usebottles.com/components/runners ; Darling https://github.com/darlinghq/darling and known limitations https://docs.darlinghq.org/known-nonfunctional-software.html ; QEMU https://www.qemu.org/ ; libvirt https://libvirt.org/ . Upstream metadata consulted for integration planning; DXVK, VKD3D-Proton and UMU candidate sources identified separately. No upstream code, binary, proprietary image or dependency adopted. Original compatibility fixture and deterministic hashed lexical vector reference under AGPL-3.0-only.

## Professional native design study (2026-11-29)
COSMIC Store and libcosmic, GNOME Builder and libadwaita, JupyterLab and Lumino, LabPlot and KDE HIG reviewed for UI architecture and standard interaction patterns. Exact observed source blobs and links in native-market-slice/UPSTREAM_DESIGN_STUDY.md. No upstream code/assets copied, no additional library adopted. Original standalone PyGObject GTK4 catalog pilot under AGPL-3.0-only; existing GTK runtime only. License compatibility and pinned transitive audit required before any later reuse.

## Rust stable and efficiency checkpoint (2026-11-29)
Rust Release Team 1.100.1 https://blog.rust-lang.org/2026/11/27/Rust-1.100.1/ ; Cargo profiles https://doc.rust-lang.org/cargo/reference/profiles.html ; rustc platform support https://doc.rust-lang.org/rustc/platform-support.html and PGO https://doc.rust-lang.org/rustc/profile-guided-optimization.html . Official docs for toolchain/optimization design; no upstream code copied, no new crate. Existing locked dependencies and runtime boundaries retained.

## Agent platform and Colibri study (2026-11-29)
CopilotKit OpenBot https://github.com/CopilotKit/OpenBot ; OpenFuse (formerly OpenMuse) https://github.com/CopilotKit/openfuse ; OpenDots https://github.com/CopilotKit/OpenDots ; OpenDuet https://github.com/CopilotKit/OpenDuet ; AG-UI https://github.com/ag-ui-protocol/ag-ui ; Colibri https://github.com/JustVugg/colibri and MCP documentation. MIT application templates and Apache-2.0 inference engine; separate Intelligence and model licensing. Design/reference only, no imported code or new dependency. Full pinned revision and dependency review before adoption.

## Local resource telemetry and context retrieval checkpoint (2026-11-29)
No new upstream libraries, sources or copied implementation. Uses existing Python standard library OS interfaces and Rust standard library; original AGPL-3.0-only code. Prior Colibri, AG-UI and agent-platform research acknowledgements unchanged. Linux telemetry is local read-only; no real upstream runtime adoption.

## QFitsView/DPUSER and legacy qfits (2026-11-29)
Thomas Ott/MPE QFitsView and DPUSER https://www.mpe.mpg.de/~ott/QFitsView/ ; https://www.mpe.mpg.de/~ott/dpuser/index.html ; Debian Astro Team package source dpuser https://packages.debian.org/source/stable/dpuser ; Ubuntu package maintainers https://packages.ubuntu.com/noble/qfitsview ; ESO qfits https://www.eso.org/sci/software/eclipse/qfits/index.html . Official docs and package metadata used for private proposal catalog only; exact upstream and repackaged license/notice review pending, no code/binaries imported. Distinguish legacy ESO qfits from QFitsView. Cite scientific methods separately when used.
