# Universal Market — all tools and cross-platform compatibility
Owner request 2026-11-29. Track every known local/external/remote tool, model,
scientific engine, language runtime, library, application and Jarvis adapter,
not just AI models. Use existing Market discovery (#686), Engine Foundry,
storage and approval owner, not a parallel installer. Search additional
official tools on demand, metadata freshness, stable/preview distinctions,
compatibility, exact ecosystem/version, license, security, dependency closure,
download/staging bytes, user-owned and system-owned installations. No guarantee
of exhaustive world coverage. Keep current and pinned project versions separate,
including internal adapter ABI/schema/test versions; never silently migrate
scientific workflows or running jobs. Real discovery and installs remain HOLD.

## Compatibility runners
Wine official https://www.winehq.org/ and AppDB; Windows desktop app candidate.
Valve Proton https://github.com/ValveSoftware/Proton primarily Steam games;
Steam/runtime ownership and per-app version, no universal desktop guarantee.
Bottles https://usebottles.com/ and UMU https://github.com/Open-Wine-Components/umu-launcher
for candidate managed prefixes/runners. DXVK https://github.com/doitsujin/dxvk
and VKD3D-Proton https://github.com/HansKristian-Work/vkd3d-proton separately
pinned graphics components. Darling https://github.com/darlinghq/darling and
https://docs.darlinghq.org/known-nonfunctional-software.html experimental macOS
compatibility; many GUI apps do not work, initial x64 Linux only candidate.
QEMU https://www.qemu.org/ and libvirt https://libvirt.org/ for reviewed VM
routes, Windows/Linux or appropriately licensed guest/host. No proprietary
images, SDK, DRM bypass or entitlement assumptions. Remote Mac is an
authorized existing host, not an installable runner. Native platform app
preferred where available; user may choose an approved compatibility route.
Do not infer Logic Pro/Xcode/Mathematica support. Separate vendor application,
runner, environment/prefix, graphics dependencies, license/host entitlement
and exact adapter revisions. Report compatibility evidence per application
and version, not global readiness. Runner refresh recommendation is separate
from app update or environment migration. External package ownership respected.

## Safety and scientific acceptance
App startup is not permission to control UI or execute scientific operations.
Use separate owned workspace, per-app prefix/VM, no unrestricted host mount,
credentials/network/device access or elevated execution, verify actual OS
isolation; Wine/Darling prefix alone is not a security sandbox. Exact app,
runner, host/platform, environment, policy and test identity; verify license
and host entitlement, smoke, isolation, adapter, scientific parity before
review. No automatic download, execution, remote transfer or fallback.
Seven lenses: developer version/ABI and tests; astrophysicist exact FITS/WCS
and observation metadata; mathematician exact vs approximate and CAS parity;
mathematical physicist conservation/convergence and backend differences;
physics student reproducible examples and prerequisites; scientist/engineer
units and numeric tolerance and validated drivers; everyday user discover,
install plan, launch/readiness/errors, no hidden setup. UI accessibility
cross-cutting. Actual physical tests all HOLD.

compatibility_market.py adds immutable proposal and separate runner refresh
target into existing market_discovery.Target. Six synthetic test methods.
No adapter or application is installed, launched or validated. No new
dependency or permission. Source metadata and actual transaction remain HOLD.
