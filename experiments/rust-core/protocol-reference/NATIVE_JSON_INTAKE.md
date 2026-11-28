# Native JSON decoder intake — HOLD, metadata review only (2026-11-28)

Goal: implement an isolated ACP v1 decoder over the existing bounded line guard
and typed adapter. Keep the existing core and native-store offline dependency
contracts unchanged. No Cargo manifest/lock changes in this slice.

## Candidate and evidence

- serde_json 1.0.145: published manifest reports MIT OR Apache-2.0, Rust 1.61,
  std default and direct runtime dependencies itoa, memchr, ryu, serde_core.
  https://docs.rs/crate/serde_json/1.0.145/source/Cargo.toml
- serde_core 1.0.228: published manifest reports MIT OR Apache-2.0, Rust 1.56.
  https://docs.rs/crate/serde_core/1.0.228/source/Cargo.toml
- Newer serde_json 1.0.154 was listed on docs.rs; its exact manifest was not
  retrieved in this review. 1.0.145 is an evidence-backed comparison candidate,
  not an approved final choice or assertion that older is safer.
- Candidate version closure from an independently published lock (not a
  generated or approved Jarvis lock):
  https://sources.debian.org/src/rustc/1.94.1%2Bdfsg1-1~bpo13%2B3/vendor/mdbook-summary-0.5.2/Cargo.lock

| Package | Comparison version | Registry SHA-256 from published lock |
|---|---|---|
| serde_json | 1.0.145 | 402a6f66d8c709116cf22f558eab210f5a50187f702eb4d7e5ef38d9a7f1c79c |
| serde_core | 1.0.228 | 41d385c7d4ca58e59fc732af25c3983b67ac852c1a25000afe1175de458b67ad |
| itoa | 1.0.15 | 4a5f13b858c8d314ee3e8f639011f7ccefe71f97f96e50151fb991f267928e2c |
| memchr | 2.7.6 | f52b00d39961fc5b2736ea853c9cc86238e165017a493d1d5c8eac6bdc4cc273 |
| ryu | 1.0.20 | 28d3b2b1366ec20994f1fd18c3c594f05c5dd4bc44d8bb0c1c632c8d6829481f |
| serde | 1.0.228 | 9a8e94ea7f378bd32cbbd37198a4a91436180c5bb472411e48b5ec2e2124ae9e |
| serde_derive | 1.0.228 | d540f220d3187173da220f885ab66608367b6574e925011a9353e4badda91d79 |
| proc-macro2 | 1.0.103 | 5ee95bc4ef87b8d5ba32e8b7714ccc834865276eab0aed5c9958d00ec45f49e8 |
| quote | 1.0.42 | a338cc41d27e6cc6dce6cefc13a0729dfbb81c262b1f519331575dd80ef3067f |
| syn | 2.0.111 | 390cc9a294ab71bdb1aa2e99d13be9c753cd2d7bd6560c77118597410c4d2e87 |
| unicode-ident | 1.0.22 | 9312f7c4f6ff9069b165498234ce8be658059c6728633667c526e27dc2cf1df5 |

The published lock includes conditional/derive entries. A lock entry does
not prove the package is compiled. Determine exact target/features with
Cargo metadata and cargo tree; do not copy the comparison lock verbatim.
The checksums above were read from the published lock, not recomputed from
crate archives. Preliminary RustSec package/advisory search:
https://rustsec.org/packages/ ; https://rustsec.org/advisories/ .
No complete version-specific audit, archive verification, SBOM or license
closure has been performed; do not represent this as a clean security scan.

## Required before dependency build

1. Compare maintained releases, exact target/MSRV, registry status and
   upstream source pins. Choose a reviewed release, not a floating range.
2. Verify registry/archive checksums for the exact selected closure,
   full licenses/notices, build scripts and compiled versus lock-only
   dependencies; retain an SBOM and version-specific RustSec/advisory report.
3. Isolate the decoder workspace; no changes to existing core/native store
   dependency or workflow permissions. Prepare only locked dependencies
   in a separate read-only CI stage, then compile/test locked offline on
   both 1.85.1 and 1.90.0. No live providers or secret-bearing runner.
4. Use mature syntax parsing, explicit duplicate-key rejection after
   escape decoding (including nested keys), guard 64KiB/24 depth, cap
   total nodes, reject floats, malformed Unicode and batch/error/unknown
   shapes; return bounded metadata only. Never use a permissive last-key-wins
   Value parse as authority. No unbounded_depth, derive or optional features
   without separate review.
5. Compare against Python cases, fuzz malformed input and verify exact
   adapter identity, no raw-frame bypass, cancellation-only replies and
   durable cleanup. Independent review before runtime wiring.

No third-party code is added or executed here. Native decoder remains HOLD.
