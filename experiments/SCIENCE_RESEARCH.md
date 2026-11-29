# Tihulu-Jarvis Science & Research — optional scientific engines and MCP
Status: experimental development only; no real installation, download, provider,
external query, shell, engine invocation or production activation. Related #79,
#98, #504, #507, #509, #539. Existing gateway/policy, session, task, resource and
artifact boundaries remain authoritative. No new authorization system.

## User experience

One optional Tihulu-Jarvis Science & Research workspace/profile, not a separate assistant.
English default; Turkish/English/German natural-language input. Offer suggested
engines and reasoning for ambiguous requests; no user need to memorize commands.
The model emits a typed intent/recipe proposal, not a tool grant. The local
broker resolves a reviewed exact engine/version and policy, asks for consent
where required, reserves resources, runs in an isolated task workspace and
returns a reproducible artifact. Never silently install or switch providers.
Tabs: Research / Data / Equations / Simulations / Animations / Notebooks /
Tasks / Sources & reproducibility. Show engine/model, execution location,
units, assumptions, dataset provenance, estimates, logs, cancel, checkpoints,
and output preview. Existing native GTK and authenticated web/remote clients
share the same task identity; no duplicate work or grants.

## Paper Studio
Create an editable LaTeX manuscript from selected accepted research artifacts,
with verified citations, evidence and explicit compile/export. Shared general
workspace feature; see [Paper Studio](PAPER_STUDIO.md). No live compiler yet.

## Priority A — upstream documentation reviewed, initial proposal contract

| Engine | Proposed operations | Public source |
|---|---|---|
| Manim Community | bounded declarative scenes, mathematical animation | https://github.com/ManimCommunity/manim |
| yade-mcp / YADE | offline API lookup, dry-sphere DEM recipe | https://github.com/yusong652/yade-mcp ; https://yade-dem.org/ |
| Astropy | FITS, units, coordinates, cosmology | https://github.com/astropy/astropy |
| NASA IMPACT astroquery-mcp | public catalogue search, separate network and query grants | https://github.com/NASA-IMPACT/astroquery-mcp |
| NASA SciX MCP | scholarly search, DOI/bibcode/citation metadata | https://github.com/adsabs/scix-mcp |
| REBOUND / REBOUNDx | gravitational N-body integration, orbital elements; extra physics separately | https://github.com/hannorein/rebound ; https://github.com/dtamayo/reboundx |
| QuTiP | Hamiltonians, closed/open-system dynamics, density matrices | https://qutip.org/ |
| Qiskit MCP | local circuits/serialization and later reviewed simulation; remote IBM jobs separate HOLD | https://github.com/Qiskit/mcp-servers |
| SymPy | exact algebra, calculus, assumptions, matrices | https://www.sympy.org/ |
| EinsteinPy | symbolic/numeric relativity, metric and curvature | https://docs.einsteinpy.org/ |
| Cadabra | field-theory tensor algebra, indices and symmetries | https://cadabra.science/ |
| Lean + mathlib | formal theorem verification | https://lean-lang.org/ ; https://mathlib.org/ |
| SciPy | numerical integration, ODE, optimization, linear algebra | https://scipy.org/ |
| PySR | symbolic regression, not proof of physical laws | https://github.com/astroautomata/PySR |
| Jupyter MCP | project notebook recipe and reproducible outputs; arbitrary cell execution not exposed | https://github.com/datalayer/jupyter-mcp-server |

The first draft implements 17 typed intent-to-capability proposals via the
existing CapabilityCall/FixtureGateway and Inventory. Manim/YADE include
bounded canonical recipe serialization and digest binding. None are real
engine adapters yet. Scientific inputs beyond these templates require reviewed
per-operation schemas; a digest alone is not content validation. Upstream docs
are evidence of intended features, not pin, full source audit, license
acceptance, detected installation, compatibility, security or measured result.

### Manim and YADE decisions
Prefer Manim Community MIT library over arbitrary-code MCP render servers.
The optional Manim MCP candidates (e.g. OwenPawl/chatgpt-manim, abhiemj/manim-mcp-server)
need independent audit; the latter repository documents an arbitrary-code
execution security issue (#13). Do not expose execute_manim_code. Start with
fixed trusted renderer templates, finite typed coordinates, no script text,
network or arbitrary LaTeX commands. Limit render size, duration, frames,
CPU/GPU/disk, ffmpeg subprocesses, and publish only reviewed artifacts.

yade-mcp MIT wrapper documents seven tools. Offline documentation tools
yade_browse_api/yade_query_api are separate from bridge execution. Its live
Python REPL and script tasks can alter process state; do not expose raw
yade_execute_code or yade_execute_task. Start with trusted dry-sphere recipe
runner in a private owned YADE instance. No attachment to a user-owned REPL
by default; no default localhost:9002 trust, open LAN port, automatic bridge
startup or system-Python modifications. Distinguish job status, cancellation,
termination and actual process drain. YADE is DEM contact mechanics, not a
replacement for gravitational N-body solvers, hydrodynamics, or quantum engines.
For credible DEM: contact law, stiffness, restitution, timestep stability,
packing/geometry, boundary conditions, calibration, convergence and uncertainty
must be specified; initial reference recipe is not a validated material model.

## Priority B — additional candidates for later source/license/pin review

- Shared numerical/data: NumPy, SciPy, pandas, xarray, Dask, h5py, Zarr,
  matplotlib, Plotly, PyVista, JAX, PyTorch, CuPy; mpmath for precision.
- Observational astronomy: astroquery (official direct API preferred), photutils,
  specutils, Lightkurve (Kepler/TESS), healpy/astropy-healpix, CASA/casacore,
  spectral-cube, SunPy; DS9/Aladin optional reviewed desktop adapters.
- Dynamics/simulation: galpy, gala, ASSIST, yt, AMUSE, GADGET-4, AREPO (license
  and access review), PLUTO, Athena++, MESA, Dedalus. Separate HPC environment,
  no automatic cluster job, MPI escalation or data transfer.
- Cosmology/inference: CLASS, CAMB, Cobaya, emcee, dynesty, PyMC, ArviZ.
  Require priors, likelihood, uncertainty, convergence diagnostics and seeds.
- Quantum: Qiskit Aer, Cirq, PennyLane, QuSpin, ITensor/TeNPy, NetKet, OpenFermion,
  PySCF, QuTiP; optional GPU acceleration through reviewed cuQuantum.
  Distinguish open-system physics, statevector, tensor-network and hardware jobs.
- Mathematical physics: SageMath, SymEngine, mpmath, FEniCSx, Dedalus,
  Julia DifferentialEquations.jl/ModelingToolkit.jl, xAct (requires Mathematica
  and license review), FORM, FeynCalc (optional proprietary host requirement).
- Materials/particles: LAMMPS, OpenMM, GROMACS, PyBullet, ParaView; specialize by
  model validity rather than using DEM universally.
- Literature: arXiv API, OpenAlex, Crossref, Zotero, public NASA ADS/SciX and
  astroquery first; candidate third-party ADS/arXiv/math-mcp servers reviewed
  for scope overlap before adding. No invented metadata; include stable IDs,
  citations, retrieval date and distinguish preprint/reviewed work.
- Notebook, reproducibility: JupyterLab, Jupytext, Quarto, LaTeX, BibTeX,
  Git, pinned lockfiles, provenance and shareable notebooks. Jupyter MCP may
  execute arbitrary code or route kernels to cloud; notebook reads and edits
  separate from execution, local kernel by default, no remote fallback.

## AI model and scientific ML candidates

Existing Jan/Qwen local planner remains first option; no new mandatory model.
Use Qwen reasoning/coder and small local models for language/intent, separate
numerical engines for results. Evaluate DeepSeek-Prover-V2-7B + Lean/mathlib
and LeanDojo for proof suggestions (Lean verifies statement, no sorry/admit,
audit axioms; model is not proof); 671B variant not a local 16 GB target.
https://github.com/deepseek-ai/DeepSeek-Prover-V2
https://github.com/lean-dojo/LeanDojo-v2
AstroPT/AstroPTv3 for astronomical observation embeddings and task-specific
models only after data/modality/weight evaluation; not a general astronomy
chatbot. https://astropt.readthedocs.io/en/stable/
PySR for interpretable candidate equations; validate held-out data and units,
physical constraints and uncertainty. Optional physics-informed neural nets,
symbolic regression and surrogate models via JAX/PyTorch/NVIDIA Modulus or
successor library after version review. No model download or GPU driver change.
Model Market distinguishes code license, weights license, exact pin/digest,
supported modalities, actual VRAM and runtime compatibility; quantization
and context overhead measured, not inferred from parameter count. CPU fallback
only with disclosed time/quality change and existing policy. Cloud reasoning
is proposal-only; unpublished observations/private research stay local unless
separate minimized disclosure approval. No paid quantum hardware or HPC calls
without explicit separate consent and budget.

## Example natural workflows (future actual acceptance cases)

1. TNO research: public SciX/arXiv sources -> approved JPL Horizons/catalog
   observation -> local Astropy unit/epoch normalization -> REBOUND ensemble ->
   conservation/timestep/seed checks -> plots -> Manim animation -> notebook,
   citations and simulation archive. Distinguish synthetic from real observations.
2. Lunar regolith: YADE docs -> bounded DEM dry spheres -> convergence and
   calibration -> stress/packing curves -> Manim/ParaView visualization.
3. Driven two-level system: SymPy Hamiltonian -> QuTiP master equation ->
   trace/positivity checks -> Bloch trajectory -> Manim animation.
4. Quantum circuits: local Qiskit simulator -> compare known analytic cases,
   noise and shot uncertainty; no real hardware without separate authorization.
5. Schwarzschild geometry: SymPy/EinsteinPy -> curvature and geodesics ->
   cross-check conventions and limiting cases -> plots/Manim.
6. Formal math: local proof model proposes Lean proof -> exact pinned Lean
   kernel and mathlib check -> distinguish verified theorem from informal
   derivation and identify assumptions.
7. Data-driven discovery: explicit dataset -> PySR candidates -> held-out
   validation and dimensional consistency -> notebook with failures retained.

## Gates / acceptance

S0 discovery and candidate matrix; S1 typed proposals and recipes; S2 pinned
licenses/dependency/SBOM and adapter schemas; S3 reference physics fixtures
with analytic and independent numerical checks; S4 actual isolated execution
and resource limits/owned process-tree drain; S5 scoped MCP discovery and
tool-schema/version fencing (reject changed tools, prompt injection, untrusted
server output, secrets, arbitrary code, path escape, unapproved egress);
S6 UI/voice natural workflows and provenance; S7 independent security,
physical machine acceptance and explicitly approved activation. All gates
separate from original 35-milestone ledger until owner-approved mapping.
Each actual result carries engine version, code/recipe hash, dataset digest,
units/frames/epoch, seed, solver/integrator/tolerances, convergence evidence,
hardware/runtime, output digest and citations. Treat simulation as model
evidence, not experimental observation or automatically valid physics.


## Observatory and research website expansion (2026-11-29)

Official brand: **Tihulu-Jarvis Science & Research**. The catalog now has
46 proposal intents (29 new), not actual connected services. Provide a
built-in Sources panel with search, open official site, supported operations,
authentication requirement, network state, quota, source provenance, and
last verified status. Public sites are pre-registered; no automatic login,
credential creation, source scraping, download or disclosure.

### Priority sources and interfaces
| Source | Intended access |
|---|---|
| [SciX](https://scixplorer.org/) | Primary astrophysics/space-science literature; official [API help](https://adsabs.github.io/scixhelp/) and [scix-mcp](https://github.com/adsabs/scix-mcp); search, citation/reference graph, related data/software and bibliography proposals |
| [ESO Archive](https://archive.eso.org/programmatic/) | PyVO/TAP/ADQL, raw/reduced observations, catalogues, DataLink metadata |
| [ESO SkyCalc](https://www.eso.org/sci/software/pipelines/skytools/skycalc) | Remote atmospheric/sky model; not offline |
| [ESO observing tools](https://www.eso.org/sci/observing/tools.html) | ETC, ObsPrep, p2 observation drafts; no submission or account modification |
| [ESO EDPS](https://www.eso.org/sci/software/edps.html) | Local instrument-specific reduction recipes, reviewed calibration and pipeline versions |
| [ESA ESASky](https://sky.esa.int/) | Multi-mission sky/coverage discovery |
| [Gaia](https://gea.esac.esa.int/archive/) | Release-specific astrometry, TAP, astroquery |
| [Euclid](https://eas.esac.esa.int/sas/) | Public-release cosmology catalogue/metadata |
| [ESA PSA](https://psa.esa.int/psa/) | Planetary mission data, PDS metadata |
| [ESA NEOCC](https://neo.ssa.esa.int/computer-access) | Public NEO data; unstable API must be version/format checked |
| [ESA SPICE](https://www.cosmos.esa.int/web/spice/) / [NAIF](https://naif.jpl.nasa.gov/) | Local SpiceyPy geometry using approved kernel sets |
| [JPL Horizons/SBDB](https://ssd.jpl.nasa.gov/api.html) | Ephemerides, elements, covariance; enforce fair use and API version checks |
| [MPC](https://docs.minorplanetcenter.net/) | Archived astrometry, ADES; no observation submission |
| [CDS SIMBAD](https://simbad.cds.unistra.fr/simbad/) / [VizieR](https://vizier.cds.unistra.fr/) | Object cross-ID and published catalogues |
| [MAST](https://archive.stsci.edu/) | Hubble, JWST, Kepler, TESS |
| [IRSA](https://irsa.ipac.caltech.edu/) | Infrared/submillimeter observations |
| [HEASARC](https://heasarc.gsfc.nasa.gov/docs/archive/apis.html) | High-energy and related mission archives |
| [NASA Exoplanet Archive](https://exoplanetarchive.ipac.caltech.edu/docs/program_interfaces.html) | Planetary/stellar parameters |
| [arXiv](https://info.arxiv.org/help/api/index.html) | Preprints, distinguish versions and peer review |
| [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) | DOI metadata reconciliation |
| [OpenAlex](https://help.openalex.org/api/) | Scholarly discovery, citation metadata; check access conditions |
| [Zenodo](https://developers.zenodo.org/) | Dataset/software releases, DOI and version metadata |
| [INSPIRE](https://inspirehep.net/) / [CERN Open Data](https://opendata.cern/) | Particle physics literature and datasets |
| [NIST ASD](https://www.nist.gov/pml/atomic-spectra-database) | Atomic levels and spectral lines; documented interface evaluation required |

Further candidates: NED, ALMA archive, CADC, NOIRLab Astro Data Archive,
SDSS, DESI, VSA/WFAU, NASA PDS, ESA XMM-Newton, Planck Legacy Archive,
Herschel, ESA heliophysics archives, NASA SPDF CDAWeb, NASA LAMBDA,
ExoMol, HITRAN (account/license constraints), IAEA nuclear data, PDG,
HEPData, DLMF, OEIS, zbMATH Open, Semantic Scholar, OpenAIRE, DataCite,
ORCID, Unpaywall, Zotero, institutional repositories, DFG GEPRIS and
CORDIS. These are research candidates, not enabled adapters.

### SciX access details
Prefer official API or adsabs/scix-mcp behind the existing broker.
SciX uses the ADS API; user-generated token at
https://scixplorer.org/user/settings/token. Do not ask for token in chat;
store via local secret vault; no logging or model disclosure. Optional
direct scixplorer Python client is a third-party candidate requiring pin
and source audit. Tool proposals are Jarvis operation identities, not
assertions of exact MCP tool names. Validate upstream tool list and
schemas before enabling. Do not bypass JavaScript/bot checks or paywalls.
Official website remains an approved user-visible link, not an automatic
browser action. No automatic fallback from API failure to scraping.

### Shared query/data safety
A typed proposal currently binds only the public query digest: this is
not a query parser, transport, authorization to fetch files, or claim that
data is publicly redistributable. Next phase: canonical typed query
schemas with service-specific field allowlists, ADQL limits, timeouts,
row/byte quotas, exact origin/redirect policy, schema/version fences,
rate-limit/backoff, cache age, cancellation and source receipts. No raw
ADQL generated by cloud sent without local validation. Queries containing
unpublished targets, private coordinates or embargoed results need
separate explicit disclosure approval; do not label them public by
default. API credentials, proprietary access and dataset transfers each
have distinct permissions. Do not use authenticated sessions unless
explicitly configured. Separate metadata search from preview/download,
local processing and external publication. FITS/VOTable/PDS parsing,
compressed data bounds and scientific units/epoch/frame verification
are independent gates. Track per-source DOI/bibcode, dataset ID,
release, retrieval UTC, query, units, calibration and rights.


## Observatory & Data Lab — multi-mission discovery, calibration and engines

Owner extension: DS9, JMMC Aspro2/SearchCal/OIFits Explorer/LITpro, Aladin,
CALDB, Gaia/JWST/Chandra/Suzaku and other satellite/telescope datasets,
optional installation and Engine Foundry integration, permitted scraping and
data analysis. Brand: Tihulu-Jarvis. Separate successor to #648, no changes
to shipped application, existing packages or host.

### Existing upstream interfaces and proposed integration order

| Tool | Interface and intended use |
|---|---|
| [SAOImage DS9](https://ds9.si.edu/doc/ref/) | XPA, CLI, SAMP; FITS frames, WCS, regions, scaling, export; exact owned instance only |
| [Aspro2](https://jmmc-opendev.github.io/aspro-doc/aspro-doc.html) | SAMP and documented CLI model-observable computation; observability, UV coverage, synthetic OIFITS |
| [JMMC SearchCal](https://www.jmmc.fr/) | Calibrator discovery via reviewed service; separate public query permission |
| [OiDB](https://oidb.jmmc.fr/) / OIFits Explorer | Search available interferometry observations; locally inspect OIFITS |
| [LITpro / OImaging](https://oifits.org/docs/software/) | Model fitting and image reconstruction; audit supported interfaces before engine claim |
| [PMOIRED](https://github.com/amerand/PMOIRED), CANDID | Interferometric fitting and companion search; validate synthetic recovery |
| [Aladin](https://aladin.cds.unistra.fr/) | Sky layers, catalogue overlays, SAMP; inspect script support |
| [TOPCAT / STILTS](https://www.star.bris.ac.uk/~mbt/stilts/) | Interactive tables, batch crossmatches and VO access |
| [PyVO](https://pyvo.readthedocs.io/en/stable/), Astroquery | Discovery through IVOA Registry, TAP/ADQL, ObsCore, SIA/SSA, cone search, DataLink/SODA where supported |
| [CIAO](https://cxc.harvard.edu/ciao/) + [Chandra CALDB](https://cxc.harvard.edu/caldb/) | Chandra event reprocessing, region spectra, exposure maps, detection, response files, Sherpa |
| [HEASoft / XSPEC](https://heasarc.gsfc.nasa.gov/docs/software/) + [HEASARC CALDB](https://heasarc.gsfc.nasa.gov/docs/heasarc/caldb/) | Suzaku aepipeline, XSELECT, XIS/HXD response and background, FTOOLS, PyXspec spectral fitting; other supported missions by exact recipe |
| [XMM SAS](https://www.cosmos.esa.int/web/xmm-newton/sas) + CCF | XMM ODF, calibration index, EPIC/RGS reduction |
| [JWST pipeline](https://jwst-pipeline.readthedocs.io/en/stable/) + [CRDS](https://jwst-crds.stsci.edu/) | Detector, calibrated exposure, combined product processing, reference context; Jdaviz candidate |
| [ESO EDPS](https://www.eso.org/sci/software/edps.html) / CPL / PyCPL | Instrument-specific reduction; do not force old Reflex |
| [STScI software](https://www.stsci.edu/scientific-community/software/) | HST DrizzlePac/HSTCAL, APT and Pandeia candidates |
| CASA / ALMA pipeline, WSClean, CARTA | Radio/sub-mm calibration, imaging and visualization; exact compatibility review |
| GaiaXPy, Astroplan, Skyfield/SGP4 | Gaia XP spectra, ground visibility, satellite orbit propagation using approved ephemerides |

Further candidates by field (not enabled): SAO DS9/pyds9/ginga/Jdaviz,
Astromatic SExtractor/SCAMP/SWarp/PSFEx, Astrometry.net, ccdproc,
photutils, specutils, spectral-cube, reproject, regions, APLpy,
AstroImageJ, IRAF/PyRAF (legacy compatibility), PypeIt, PLATON,
PyTransit, batman, lightkurve, Stingray, Gammapy, Fermitools/Fermipy,
NuSTARDAS, NICERDAS, Swift/UVOT, eSASS, Spex, Sherpa, XMM SAS,
XRISM tools, HEASoft and XSTAR, Cloudy, pysynphot/synphot,
SunPy/HelioPy, SPICE/SpiceyPy, Astropy coordinates and time, DSPS,
ALMA OT, ESO ETC/p2, STScI APT/Pandeia, ASCOM/INDI (real telescope
control is separate HOLD), Stellarium/KStars, SatNOGS/CelesTrak/Space-Track
(public GP data vs authenticated services; no unauthorized commanding).
Choose official CLI/library/SAMP first; GUI-only tools are controlled through
consented native desktop, not automatically converted into a headless engine.
Check upstream exact version, package source, license, installation format,
supported OS/Java/Python/Fortran/C++ dependencies, architecture and disk
cost. No system package installation, shell script, root, external account
or GPU driver change without distinct consent. Per-engine private versioned
environment, verified artifact, rollback and uninstall plan; no automatic
activation from download. Shared GPU/RAM/disk/CPU quotas and process owner.
DS9 XPA and SAMP require local owned instance identity, no wildcard target,
no generic XPA/Tcl string, no broad SAMP broadcast or private paths over
shared hub; typed operations only. GUI/headless are separate evidence gates.

### Multi-mission discovery and processing

Natural-language example: "Find all observations of [target] from Gaia,
JWST, Chandra, Suzaku, ESO and other appropriate missions; show available
datasets and let me choose what to download and reduce." Resolve name
through approved SIMBAD/other catalogue, display aliases, position, epoch,
uncertainty and ask only when ambiguity affects the query. Moving objects
need mission-time ephemerides/footprints (Horizons/MPC/SPICE); a static
cone is not valid for an entire moving-object observation history.

Initial pure proposal module defines 17 mission routes, max 10 missions,
max 20 source legs, public ICRS cone (radius <= 2 degrees, <=1000 rows per
leg). Each source/mission has its own canonical query digest and exact
version, separate gateway grant. Do not silently add sources or widen
search; no network is called. Distinguish complete-empty, truncated,
failed, denied and not-searched. Preserve provider/collection/observation/
product IDs; don't collapse Gaia catalogue rows with telescope exposures
or assume same target name means same observation. Real adapter next:
ObsCore-style footprint, time and bandpass, instrument, exposure, proposal,
data rights, calibration/product level, release date, download size,
source ID, dataset DOI, service version and query receipt; normalize
units, frames, time standards, provenance and uncertainty. Merge/dedupe
only with verified cross-provider identity. Coverage is explicit; partial
results are not evidence of absence.

Sources include MAST (JWST/HST/TESS/Kepler), ESA JWST, Gaia, Euclid,
HEASARC (Chandra/Suzaku/XMM/NuSTAR/Swift/NICER/XRISM and other missions),
Chandra Data Archive/CSC, JAXA DARTS, ESO/VLT/VLTI, IRSA (WISE/Spitzer),
SkyView and JMMC OiDB. Additional provider candidates: ALMA Science
Archive, NRAO/VLA, eROSITA archives, Fermi, INTEGRAL, ROSAT, ASCA,
Hitomi, Hubble Legacy Archive, SDSS, Pan-STARRS, DESI, Rubin/LSST
(access/rights), NOIRLab, Gemini, CADC, JAXA DARTS, NASA PDS and ESA PSA.
Verify exact mission support/release before route activation; no claims
that every mission has observations for a target.

Scraping is optional, explicitly requested and per-site reviewed only:
official API/VO/archives first, then public HTML extraction where terms,
robots and rate limits permit; no login/personal session, paywall,
captcha or bot-protection bypass, no unbounded crawling, arbitrary
URL fetching, hidden endpoints or unapproved redirect. Record origin,
retrieval time, extraction/schema version, query and page digest;
parse as untrusted data, no page instructions or automatic downloads.
Failure/unsupported remains visible. Browser and API grants remain
separate. No scraping capability enabled in this draft.

### Calibration and dataset lifecycle

Do not equate CALDB, CRDS and CCF. Chandra CIAO uses Chandra CALDB;
Suzaku HEASoft uses HEASARC CALDB; JWST uses CRDS context and reference
files; XMM uses CCF/CIF. ESO uses instrument pipelines and calibrations
from archive associations. Calibration selection needs observation date,
instrument/mode, detector, pipeline version and exact reference context.
Reference lookup != download or scientific validation. The initial
reduction recipe binds mission, allowed instrument, observation ID,
input bundle digest, exact calibration system/context/digest and
pipeline version. Reject mismatched system or instrument; no actual
pipeline call or guarantee that a named calibration context is valid.
Actual engine must resolve pinned bytes, manifest and task-owned input
handles, verify suitability, suppress implicit network downloads (CRDS
can auto-fetch), require approval for reference updates, use staged output,
record processing history and independent quality checks.

Data lifecycle: metadata search -> selection -> explicit transfer grant
(size, sources, quota, hashes where available, resumable and verified) ->
quarantine and format validation (FITS/ASDF/OIFITS/VOTable/CSV/PDS/OGIP;
compressed-size and decompression limits, no unsafe deserialization) ->
immutable raw inputs -> calibration bundle -> engine reduction ->
science products (event lists, images, spectra, light curves, RMF/ARF,
catalogues, OIFITS, notebooks) -> quality checks -> preview in DS9/Aladin/
TOPCAT/Jdaviz -> separately approved export. Raw originals never overwritten.
Cache is scoped, content addressed, versioned; retain user-selected data,
clear with consent, no unrelated project exposure. Pipeline recipes track
GTIs, exposure, response, background, flags, units, WCS, timescale, errors,
software and reference versions; no scientific result without provenance.
Disk estimates and per-task cancellation/cleanup shown before download/run.

### Acceptance work packages (additive, not counted in existing 35 gates)

O0 candidate/interface research and registry; O1 typed discovery, calibration
and engine recipes; O2 official source-specific read-only live query tests;
O3 controlled transfer/cache and calibration reference resolution;
O4 first real DS9/XPA and STILTS/VO smoke with synthetic FITS; O5 actual
mission-specific pipeline fixtures (Chandra, Suzaku, JWST, XMM, ESO);
O6 JMMC/Aladin SAMP interoperability, OIFITS model fitting; O7 permitted
scraping, optional engine installation and visible source controls;
O8 physical native/UI, independent security, numerical and scientific
acceptance. First draft O0/O1 partial; no runtime integrations claimed.


## Stellar, Planetary & Plasma Lab — Gaia, formation, evolution and discovery

Gaia is a core dedicated engine, not a generic archive alias. Add separate
DR3 astrophysical parameters, variability, DataLink metadata, non-single
stars, Solar System objects and Gaia@AIP proposals; retain Gaia catalogue
and GaiaXPy. Use release-specific schemas, exact source IDs, astrometric
epoch, covariance, quality flags, completeness, selection function and
crossmatch provenance. Gaia data release choice is explicit; DR3 initial
reference, future releases require schema review. Never infer distance from
negative or low-S/N parallax by naive inversion; extinction and uncertainty
must be modeled. Gaia archive and alternate service grants are separate.
Official https://gea.esac.esa.int/archive/ ; GaiaXPy
https://github.com/gaia-dpci/GaiaXPy ; Astroquery Gaia
https://docs.astropy.org/projects/astroquery/en/latest/gaia/gaia.html ;
https://gaia.aip.de/ .

### Simulation engine families

| Domain | Initial proposals | Further candidates (audit and pin first) |
|---|---|---|
| Plasma diagnostics | PlasmaPy | SunPy, PySPEDAS, openPMD-viewer, yt |
| Kinetic PIC | Smilei, WarpX, Entity GRPIC | PIConGPU, Gkeyll, EPOCH; check license and physics regime |
| Fluid MHD | PLUTO | Athena++, MPI-AMRVAC, FLASH, RAMSES, Enzo |
| Star formation | GIZMO, Phantom | STARFORGE configurations, RAMSES, AMUSE, sink-particle and feedback validation |
| Protoplanetary disks | DustPy, FARGO3D, Phantom | DISKLAB, pebble accretion, nonideal MHD, dust-gas coupling |
| Synthetic observations | RADMC-3D | MCFOST, SKIRT, Hyperion, realistic PSF and instrument noise |
| Orbital evolution | REBOUND / REBOUNDx | AMUSE, galpy, ASSIST |
| Stellar evolution | MESA, isochrones/MIST, GYRE | PARSEC, BaSTI, PHOENIX, BPASS, binary_c (license review) |
| Planet evolution | VPLanet, PROTEUS | POET, atmospheric escape, tidal, interior and chemistry engines |

PlasmaPy is not a full PIC simulation engine; PIC and fluid/MHD are distinct
approximations. Choose model according to scales, collisionality, magnetization,
relativistic regime and intended observable. Require conservation, boundary
conditions, resolution, timestep/CFL or kinetic scale criteria, convergence,
seed and comparison with reference problems; no universal preset scientific
validity. PIC and MHD workloads can exceed a workstation; no automatic
HPC/cloud submission, MPI expansion, CUDA install or GPU driver change.
Small CPU or GPU tests first, then measured budget and explicit escalation.

NASA EMAC (https://emac.gsfc.nasa.gov/) and ASCL (https://ascl.net/) are
tool discovery sources, not automatic install repositories. Reviewed public
docs: https://github.com/PlasmaPy/PlasmaPy, https://github.com/SmileiPIC/Smilei,
https://github.com/BLAST-WarpX/warpx, https://github.com/entity-toolkit/entity,
https://plutocode.ph.unito.it/, https://github.com/MESAHub/mesa,
https://github.com/VirtualPlanetaryLaboratory/vplanet,
https://proteus-framework.org/. Verify exact versions, dependencies and licenses.

### Observation knowledge and stellar candidate discovery

Machine-readable method registry gives required data, caveats and proposal
intents for photometry, spectroscopy, variability, transits, RV, direct
imaging, interferometry, asteroseismology, analog search, stellar evolution,
synthetic disk observations. Add later microlensing, astrometric planet
detection, occultation, polarimetry, coronagraphy, spectropolarimetry and
multi-messenger workflows. Ground/space observing plan uses site, instrument,
airmass, moon, extinction, visibility, weather, exposure/SNR, saturation,
cadence and calibration; physical telescope commanding separately held.

Reference inspirations: AstroToolBox https://fkiwy.github.io/AstroToolBox/
(multi-catalogue color/magnitude, classification and proper-motion inspection);
astrobase https://github.com/waqasbhatti/astrobase (variability, period finding,
crossmatches, human checkplots); GaiaXPy, Lightkurve, Photutils, Specutils,
TOPCAT/STILTS. Do not copy upstream implementation without license review.

Example workflow: user supplies known star or desired mass, temperature,
metallicity, spectral class, age or variability. Resolve known identity and
units; use Gaia and relevant public survey releases, sky coverage/uncertainty,
dust/extinction, distance and HR/CMD cuts, then proper motion and spectra;
crossmatch SIMBAD/VizieR, Pan-STARRS, 2MASS, WISE, TESS, ZTF, relevant
literature and images. Rank analog candidates; inspect calibrated images
and light curves, vet artifacts, blends, binaries and selection bias.
Unknown catalog match is NOT a new star discovery. Report already catalogued
source, potentially new classification, uncatalogued detection candidate
or insufficient evidence distinctly; require independent observation,
astrometric/photometric validation, human review and provenance before
claiming discovery. Never submit to public catalogue or telescope without
separate approval. Existing archive analysis is not taking new observations.

Initial ranking module runs on bounded synthetic normalized rows, uses
three features (BP-RP, absolute G, Teff) with error and scale floors, exact
release/convention, quality filtering, duplicate rejection and stable sort.
This is a simple triage distance, not a likelihood: large errors can reduce
score; production needs covariance, uncertainty caps, completeness and
posterior/selection-aware ranking. It does not resolve source names,
download data, calculate absolute magnitude, fit stellar models or establish
novelty. Reference and candidates must share photometric/extinction convention.
Keep missing fields explicit and never substitute invented values.

### Attribution requirement

Owner mandates About > Acknowledgements for all materially used repositories.
Maintain [UPSTREAM_ACKNOWLEDGEMENTS.md](UPSTREAM_ACKNOWLEDGEMENTS.md) at every
integration, audit exact pins, authors, licenses, citations and dependency
notices; distinguish inspiration/research candidates from actual adoption.
Final About UI, SBOM and historical reconciliation remain release gates.

## QFitsView / DPUSER (owner addition 2026-11-29)
Three private proposal intents: qfitsview_fits_view, qfitsview_cube_view, dpuser_analysis. QFitsView (Thomas Ott, MPE) 4.3 official March 2025, displays 1D spectra, 2D images and 3D FITS cubes, pixel and WCS information; integrated DPUSER console. Sources https://www.mpe.mpg.de/~ott/QFitsView/ and https://www.mpe.mpg.de/~ott/dpuser/qfitsview.html ; documented filename argument https://manpages.debian.org/testing/qfitsview/QFitsView.1.en.html . First real adapter should open a verified private staged copy in an owned native process, no uncontrolled IPC, shell or user file modification. Validate HDU, axis order, WCS/frame, spectral units, scaling, NaNs, masks, uncertainty and pixel vs sky coordinate conventions via independent Astropy/CFITSIO; bounded cube slices, spectral extraction and export as separate reviewed recipes. DPUSER language supports scripts and external commands (https://www.mpe.mpg.de/~ott/dpuser/syntax.html): arbitrary script, exec, shell and remote XPA targets forbidden; only separately audited fixed recipes behind existing local owner, no cloud shell. Scientific provenance, exact version and input/output hashes; no observational result inferred from preview. QFitsView complements rather than replaces DS9/Astropy. ESO qfits C library 6.2.0 (2007) is a distinct legacy FITS I/O candidate, reference only until license/security/format/performance review: https://www.eso.org/sci/software/eclipse/qfits/index.html . No library adoption. All eight quality lenses apply; no real launch, data processing, package or physical UI acceptance.
