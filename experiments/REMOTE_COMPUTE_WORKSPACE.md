# Tihulu-Jarvis Remote Compute & Portable Workspace
Owner-approved scope, 2026-11-29. Experimental contracts only. Cross-links
#79, #503, #508, #509, #539, #646. Local application/UI, remote computation,
and storage location are three independent choices. Reuse the existing
policy/runtime/Engine Foundry; no alternate authority.

## Compute-only SSH, optional VS Code bridge

Keep conversation, UI, permissions, voice, local LLM and orchestration
local. Remote profiles: manually enrolled SSH host/port/user, host key
fingerprint verified out of band, jump host and MFA via native OpenSSH;
no automatic host acceptance, agent forwarding, tunnelling, key copying,
credential logging, root, or generic remote shell supplied by model.
User's authorized cluster and allocation only. No installation on login
node or automatic background remote agent. SSH transport uses pinned
configuration and reviewed commands; cluster policy may forbid helpers,
containers or forwarding. Use login node only for approved lightweight
scheduler/status/transfer operations. Execute scientific workloads within
scheduler allocations, not login node.

Slurm first: exact profile/cluster/account/partition, job identity, source
bundle and engine digests, nodes/tasks/threads, memory per node, GPU
count, wall time and output quota. Reviewed batch templates, no model
shell or untrusted scheduler flags. Explicit separate approval to disclose
input, stage/upload, compile, submit, query, cancel and fetch output.
Existing private egress refusal must not be bypassed by calling SSH local
shell; future broker must add narrowly scoped owner-approved remote
disclosure and transfer, not reuse public-research grants.
Use sbatch --parsable, squeue, sacct, scancel under exact owner and cluster
identity; validate output and account. No broad cancel, no auto-resubmit
after lost reply, reconcile attempt token against trusted scheduler records;
job IDs can be reused, so include cluster, job creation time and attempt
proof in production. Unknown status stays UNKNOWN. Cancel request is not
terminal proof; terminal scheduler report is not independent process-tree
drain. Reconcile after restart; retain reservation until verified. Batch
runs can continue independently of local GUI and SSH disconnect under
cluster policy. Requeue/restart only explicit and exact checkpoint.
Future PBS Pro / Torque / LSF / SGE adapters separate versioned contracts.
Optional VS Code extension/remote-explorer handoff: user may open the same
authorized project in VS Code Remote-SSH; only local UI plugin by default.
Do not bundle proprietary VS Code binaries, install server, forward ports
or launch language server without consent and cluster allowance.

References: https://code.visualstudio.com/docs/remote/ssh ;
https://slurm.schedmd.com/man_index.html ;
https://slurm.schedmd.com/sacct.html ;
https://docs.nersc.gov/jobs/workflow/parsl/ .
Parsl, Dask-jobqueue, submitit and Snakemake are candidates after review.
Submitit may unpickle functions; never deserialize arbitrary remote pickle.
Spack, environment modules/Lmod, Apptainer/SingularityCE optional with
cluster-admin-supported configuration, exact dependency/ABI/driver and
license pins. No forced package manager or remote daemon.

## Fortran and scientific compute

Maintain Rust-first core and native Python/C/C++/Fortran scientific tools.
No rewrite of scientifically validated Fortran engines. Fortran development
profile: gfortran, optional Intel ifx, flang, nvfortran where supported;
fpm, CMake/Make, OpenMP, MPI (matching site compiler wrappers), BLAS/LAPACK
(OpenBLAS or site vendor), FFTW/FFTPACK, MINPACK, Fortran stdlib, HDF5,
NetCDF-Fortran, CFITSIO interfaces and ISO_C_BINDING, f2py for reviewed
interoperability. No arbitrary compilation/run on host without approval.
Build on exact target architecture using pinned compiler/options and
reference tests; avoid fast-math or precision downgrade absent validation.
RAMSES (Fortran90/MPI/AMR), MESA (stellar evolution), Phantom (SPH/MHD),
Pencil Code (MHD), GYRE, RADMC-3D, FARGO3D and existing science catalog;
also C/C++/Python engines where appropriate. Fortran support is optional,
not a mandatory new language/runtime.

Reference links:
https://github.com/fortran-lang/fpm
https://github.com/fortran-lang/stdlib
https://github.com/fortran-lang/fftpack
https://github.com/fortran-lang/minpack
https://github.com/fortran-lang/vscode-fortran-support
https://github.com/ramses-organisation/ramses
https://github.com/danieljprice/phantom
https://github.com/MESAHub/mesa
https://github.com/pencil-code/pencil-code

Actual local fixture evidence: original orbit_reference.f90 (fixed unit
central mass, circular orbit, velocity Verlet, 6283 steps, dt=0.001, FP64).
GNU Fortran Debian 14.2.0-19 14.2.0; strict f2008 warnings-as-errors,
pedantic, runtime checks, -O0. Source SHA256
c26d6e509e8942e414b15d96aa8d4dc233862087dd8309f1d4bd0222ba54f04a.
Exit 0, maximum absolute dimensionless energy error 1.2279067E-13,
return position error 1.8740160E-04. Tolerances 1e-8 and 0.001.
No MPI/GPU/HPC, actual astrophysical data or energy benchmark claim.

## Low-resource and energy-efficient selection

Choose the simplest physically adequate method, never silently reduce
accuracy. Start with analytic approximations, 1D radial model, reduced
order, sparse operators and small ensembles; promote to 3D MHD/PIC only
when science requires. REBOUND WHFast for suitable near-Keplerian long
term problems (IAS15 or appropriate integrator for close encounters);
DustPy radial disk model; batman transit light curves; VPLanet secular
evolution models; galpy, SciPy/NumPy, precomputed validated isochrones,
PlasmaPy diagnostics before PIC. AMR / adaptive timestep where appropriate,
MPI and GPU only after measured benefit. Astropy FITS memory mapping,
chunked HDF5/Zarr, xarray/Dask, Arrow/Parquet, bounded streaming,
joblib memory mapping, data locality, selective field/time output.
Do not equate fewer FLOPs with less energy. Compare equivalent workload
and uncertainty/convergence, measure wall, peak RAM/VRAM, bytes, job
accounting and joules (RAPL/NVML or sacct ConsumedEnergyRaw if supported,
document scope and coverage). Unknown energy is UNKNOWN, not zero.
Synthetic efficiency selector enforces exact workload/metric, scientific
error, memory, output and elapsed ceilings before selecting measured
energy/latency/memory. No real hardware measurement yet.
References https://rebound.hanno-rein.de/ipython_examples/WHFast/ ;
https://github.com/stammler/dustpy ;
https://github.com/lkreidberg/batman ;
https://github.com/VirtualPlanetaryLaboratory/vplanet ;
https://docs.astropy.org/en/stable/io/fits/index.html .

## Storage and portable sessions

Independent selectors: workspace/session owner, raw inputs, calibration,
scratch, checkpoint, final output, cache, logs/notebooks, selected
user-visible notes/transcripts, model weights (optional separately).
Local disk, external SSD/HDD, remote SSH/SFTP server, cluster project
storage, approved object storage/Globus optional. Use stable volume/root
identity and filesystem capability probe; not path or drive name alone.
No auto-create on unplug, mount substitution, silent fallback or deleting
originals. Disk quotas, preflight available space, fsync, immutable raw data,
content hashes, staged copy, verify, atomic publication, backup, retention,
checksum and resume. No credentials or effective grants on removable media.
Private model chain-of-thought is not stored/exported; user-visible plans,
summaries, tool outputs, logs, intermediate data and checkpoints can be
stored by consent, with secret redaction and retention. Encrypt sensitive
portable storage with reviewed OS or app method; SQLite is not encrypted
by default.

Portable session move: quiesce writers and streaming, checkpoint exact
session/event cursor, create verified SQLite backup/export and manifest
of selected artifacts; copy to destination staging, verify hashes and
size, commit durable ownership generation and release old writer before
new writer starts. Preserve project/session IDs and visible history, not
automatic regrant or replay. Source stays read-only or backup until explicit
cleanup. Missing disk freezes affected writes; do not silently save to
same-named path. Reconnect validates same volume and latest manifest;
ambiguous handoff stays reconcile-required. On another computer reauthorize
host permissions, re-resolve engines and secret vault, check schema and
versions. Open source backup as read-only or import deliberate fork.
Remote artifact store only: local session DB remains local, large data stay
remote, preview/select small subset. Remote session owner: dedicated
server-side DB + authenticated API with one writer; NEVER open live SQLite
over SSHFS/NFS (WAL does not work on network FS). Remote filesystem
may be used for immutable artifacts under separate review. Do not copy
active .sqlite alone or raw WAL. Use SQLite backup API or quiesced snapshot.
HPC scratch may be purged; not authoritative project archive, track retention.
SFTP/rsync/Globus with exact endpoints, bounded path and transfer consent;
no credentials in workspace. Data transfer node per facility rules.
Remote checkpoint/output: fetch metadata and thumbnails by default, selected
large outputs only explicitly. Engine-specific checkpoint/restart validated
against exact input, engine, binary ABI and allocation. Remote execution
continues only under existing job allocation; no autonomous retry.

References:
https://www.sqlite.org/wal.html
https://www.sqlite.org/useovernet.html
https://www2.sqlite.org/matrix/backup.html
https://docs.nersc.gov/development/checkpoint-restart/
https://docs.nersc.gov/policies/data-policy/policy/
https://docs.nersc.gov/services/globus/

## Gates (separate from old 35 milestones)
HPC0 source/interface design; HPC1 pure typed contracts and Fortran
reference; HPC2 durable owned job/recovery and explicit remote policy
review; HPC3 actual SSH/Slurm test using authorized isolated account,
MFA/host identity and lost submit/cancel; HPC4 staged transfer,
checkpoint/restart and resource measurement; HPC5 portable workspace
durable owner transfer, disconnect/crash/disk-full/identity tests and
server-backed owner; HPC6 UI, VS Code integration, full real science
workloads and independent physical/security acceptance. No owner host
or cluster accessed, no real transfer, installation, paid usage or activation.
