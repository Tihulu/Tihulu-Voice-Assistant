# Tihulu-Jarvis licensing and upstream attribution

Owner confirms GNU Affero General Public License version 3 only
(SPDX: AGPL-3.0-only), 2026-11-29. Existing root LICENSE, pyproject.toml
and experimental Rust workspace Cargo.toml already use AGPLv3 / AGPL-3.0-only.
Preserve them unchanged. This is confirmation, not relicensing of third
party contributions or dependencies.

## Policy
- Newly authored Tihulu-Jarvis code: AGPL-3.0-only; maintain matching
  SPDX notices and package metadata.
- Preserve third-party copyright, notices, licenses and scientific
  citations. Do not relabel upstream work as Tihulu-owned.
- Before adopting or distributing dependencies, engines, models, data,
  generated adapters or optional harnesses, review exact versions,
  license compatibility, redistribution rights, use conditions and
  required source/notices. Independent installation and IPC boundaries
  are architecture choices, not automatic legal exemptions.
- Market metadata does not imply a license to redistribute. Do not
  bundle proprietary or incompatible packages without applicable rights.
- Release checklist: audit copyright/rights, generate SBOM and notices,
  provide corresponding source as applicable, include the license and
  source offer for modified AGPL-covered network services where section
  13 applies. About shows license, source link, third-party notices and
  actual upstream acknowledgements. Protect user secrets and project
  data; they are not automatically part of corresponding source.
- Obtain specific legal review if compatibility or redistribution terms
  are unclear. No dual licensing or change to existing license without
  explicit owner decision and rights verification.

References: https://www.gnu.org/licenses/agpl-3.0.html and
https://www.gnu.org/licenses/gpl-faq.html . Official FSF license text
is retained verbatim. See UPSTREAM_ACKNOWLEDGEMENTS.md for ongoing
credit records. No new upstream code or dependency installed.
