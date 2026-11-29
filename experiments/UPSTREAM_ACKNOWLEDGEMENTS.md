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
