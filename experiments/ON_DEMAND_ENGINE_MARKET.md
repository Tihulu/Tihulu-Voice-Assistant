# Tihulu-Jarvis On-Demand Engine Market
Owner scope (2026-11-29): scientific engines, models, datasets and large
libraries always discoverable, not bundled or downloaded by default.
Reuse #99 transfer policy, #504 Engine Foundry, #508 project storage,
#646 science, #652 remote compute. No duplicate authority.

## Chat-first experience
When a natural-language task needs a missing tool, propose the reason,
scientific applicability, official source, exact verified stable release
(or clearly labeled preview/archive), compatibility, dependencies, code
license, weights/data licenses, citations, download bytes, expanded bytes,
build/staging/rollback peak, destination, local/remote compute and expected
resource use. Unknown sizes/compatibility are explicit HOLD until resolved.
Choices: use existing approved engine, install selected components, choose
external drive/HPC, defer, use a scientifically suitable lighter alternative.
User need not open a terminal: approved local broker does typed package
operations and reports progress, errors, cancel and retry. Chat selection
does not itself grant installation, network, host shell, remote disclosure,
activation or execution. Cloud only proposes; preserve local execution policy.
No arbitrary repository script execution, sudo, package manager or driver
change; separate exact approval where necessary. Official metadata update
on request, not continuous network traffic; stable-first, never auto-download
or replace a pinned project version. New releases and previews require
new digest/manifest, review, approval and tests. Roll back to exact prior
version; no automatic deletion of referenced/shared assets.

Separate downloadable engine source/binary, required dependencies, adapter,
optional weights and reference datasets. Per-operation requirements must
be reviewed before activation (an omitted weight can be mandatory for a
particular operation). Deduplicate verified content by digest; reference
count and garbage-collect only with approval, no deleting user artifacts.
Use approved local/external/remote store, verified volume/host identity,
quotas, free space, resumable staged download, exact hash/signature and
safe extraction, isolated build, license/SBOM, smoke, scientific validation,
then explicit activation. Never trust release metadata alone. The fixture
peak sum is a lower bound, not actual available-space or build-size proof.
All 120 intent metadata entries discoverable in the experiment. Public
archive query entries are not installable packages. Actual local tool
availability and model/data prerequisites require separate evidence.

## Additional scientific engines
- plaNETic: https://github.com/joannegger/plaNETic ; optional trained neural
  networks, check scientific mass/domain assumptions, inputs and licenses.
- NASA EUROPA: https://github.com/nasa/europa ; tentative identity for
  owner's EUROPA wording, temporal/constraint planning not physics solver.
  Legacy compatibility/maintenance audit before recommendation.
- PlanetProfile, MESPA, Planit: additional candidate planetary engines.
- Owner explicitly supplied https://plutocode.ph.unito.it/ : classic PLUTO
  official download https://plutocode.ph.unito.it/download.html reports
  4.4-patch4 June 2026; GNU GPL public distribution. C compiler, GNU make,
  Python minimal; MPI parallel; Chombo/C++/Fortran/HDF5 for AMR as applicable.
  Do not use unofficial fork as default source. Non-public collaboration
  modules are not download candidates. gPLUTO is separately versioned
  C++/OpenACC GPU engine, https://plutocode.ph.unito.it/pluto-gpu.html .
  PyPLUTO analysis https://pypluto.readthedocs.io/en/stable/ .
  No assumption of RTX 5080 support, GPU speed/energy or output compatibility.
  Check exact release, license, ABI, compiler, output format and scientific
  equivalence before enabling. Candidate test cases: shock tube, Orszag-Tang,
  convergence, divergence B, conservation, CPU/GPU comparison with tolerances,
  checkpoint/restart and bounded output. Use small CPU preview first if
  suitable, approved HPC allocation for larger runs. Never silently change
  physics for lower energy. User selects PLUTO, gPLUTO and PyPLUTO separately.

## Multi-engine templates
Planet interior: archive metadata -> reviewed mass/radius and uncertainty
bundle -> plaNETic posterior. Disk: DustPy -> reviewed RADMC-3D conversion ->
synthetic image -> DS9. Stellar: Gaia -> normalized table -> candidate
ranking -> reviewed stellar inputs -> MESA. Ocean world: PlanetProfile.
Observation schedule: Astroplan -> verified temporal constraints -> EUROPA.
Plasma: PLUTO or gPLUTO -> verified output format -> PyPLUTO.
Templates do not imply executable converters or valid science, and no
permissions are inherited. Every handoff needs exact artifact hash,
schema, units, provenance and review. Optional engines can be chained
through reviewed converters, not arbitrary prompt-generated shell.
Actual DAG orchestration, cancellation, retries and checkpointing pending.

## Acceptance
Catalog and immutable install proposal fixture first; next source and
package resolver, trusted release metadata, required component graph,
actual transfer/cache/build/rollback, verified engine adapters, chat
approval UI, real scientific DAGs and independent physical acceptance.
Existing stable app untouched, no new packages downloaded or installed.
Credits: update UPSTREAM_ACKNOWLEDGEMENTS.md at every checkpoint.

## TimesFM
Optional 2.5 checkpoint candidate with exact model repository, revision, Apache-2.0 license and matching safetensors digest; 3.0 local weights HOLD under separate restricted license. See [TimesFM](TIMESFM_FORECAST.md). No actual download or activation.

Dynamic registry lookup and recommendations for all categories use the unified Market discovery contract, not a second source of truth. Newly discovered tools remain candidates until reviewed; see UNIFIED_MARKET.md. Metadata refresh is not download or activation.

QFitsView/DPUSER optional catalog: distribution packages qfitsview and dpuser, source package dpuser. Prefer native signed distribution package; upstream 4.3 vs Debian 12 4.1+dfsg, Debian 13 4.3+dfsg, Ubuntu 22.04/24.04 4.1+dfsg; exact local resolution and dependency/notice/license review mandatory, do not force upstream latest or claim Pop!_OS physical compatibility. https://packages.debian.org/search?keywords=qfitsview ; https://packages.ubuntu.com/noble/qfitsview ; https://packages.ubuntu.com/jammy/qfitsview ; https://packages.debian.org/source/stable/dpuser . Debian repack uses giza instead of non-free PGPLOT; exact package copyright/redistribution audit pending. No installed discovery, real download/installation or update yet. Existing dynamic Market/transaction authority remains.
