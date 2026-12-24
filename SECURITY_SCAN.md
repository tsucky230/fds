# Security Scan Report

**Date**: 2026-12-25  
**Scanned version**: 0.8.1 (`Cargo.lock`, 316 crates)  
**Tools**: Grype 0.124.0 on `sbom/fds.cdx.json`; cargo-audit 0.23.0 (RustSec advisory database, 1691 advisories) on `Cargo.lock`  
**Status**: ⚠️ 3 known vulnerabilities in dependencies (none known to be reachable), plus 6 warnings

---

## Executive Summary

- **Grype** finds no vulnerabilities in the SBOM.
- **cargo-audit** finds 3 vulnerabilities and 6 warnings. Grype does not report them because they are RustSec advisories without a matching GitHub advisory.
- The `zip` crate, which was the only finding of the 2026-11-01 scan, is fixed: `Cargo.toml` requires 9.0.5 and `Cargo.lock` has 9.2.0.
- The 3 vulnerabilities are fixed in newer releases of the crates. They are not updated in 0.8.1.

Run the scans again before each release: new advisories appear between releases.

---

## Findings

### Vulnerabilities (cargo-audit)

| Crate (version) | Advisory | Severity | Fixed in | How FDS uses it | Likely impact |
|---|---|---|---|---|---|
| pulldown-cmark 0.13.4 | RUSTSEC-2026-0414: exponential event growth with `ENABLE_WIKILINKS` | 7.5 (high) | 0.13.5 | Direct dependency, Markdown preview | Only when the `ENABLE_WIKILINKS` option is on. FDS does not use that option (no match in `src`), so it is probably not reachable. Not verified by running a crafted file |
| pulldown-cmark 0.13.4 | RUSTSEC-2026-0433: quadratic parsing of nested image wikilinks with `ENABLE_WIKILINKS` | 7.5 (high) | 0.13.6 | Same as above | Same as above |
| curve25519-dalek 5.0.0 | RUSTSEC-2026-0620: scalar multiplication arithmetic bug in the AVX-512 backend | Not rated | 5.1.0 | Through `ed25519-dalek` 3.0.0, which checks the Supporter license signature | Affects only builds and CPUs that use the AVX-512 backend. Whether the shipped binaries use it is not checked |

### Warnings (cargo-audit)

| Crate (version) | Kind | Advisory | Fixed in |
|---|---|---|---|
| rustix 1.1.5 | unsound (xattr functions with a zero-length buffer) | RUSTSEC-2026-0486 | 1.1.6 |
| chrono 0.4.44 | unmaintained | RUSTSEC-2026-0543 | No fixed version |
| pin-project-lite 0.2.17 | yanked | - | Newer release |
| serde, serde_core, serde_derive 1.0.229 | yanked | - | Newer release |

A yanked version was withdrawn by its author, usually because of a defect. `cargo update` normally moves to a working release.

---

## Remediation (not done yet)

1. Update the locked versions. `Cargo.toml` already allows the fixed versions, so only `Cargo.lock` changes. A dry run on 2026-12-25 resolved `curve25519-dalek` 5.1.0, `rustix` 1.1.7, `serde*` 1.0.230 and `pin-project-lite` 0.2.19 without touching `ed25519-dalek`:
   ```bash
   cargo update -p pulldown-cmark -p curve25519-dalek -p rustix@1.1.5 -p serde -p serde_core -p serde_derive -p pin-project-lite
   ```
   `pulldown-cmark` resolves to 0.13.6 in a separate dry run.
2. Build and test: `cargo test --locked`.
3. Scan again:
   ```bash
   cargo audit
   grype sbom:sbom/fds.cdx.json
   ```
4. Commit `Cargo.toml` and `Cargo.lock`. The SBOM workflow regenerates `sbom/fds.cdx.json` after the push.
5. Add a line under `[Unreleased]` in `CHANGELOG.md` and `CHANGELOG_jp.md`.

`chrono` has no fixed version; replacing it is a separate decision.

---

## Compliance Status

### GPL-3.0-only Requirements

| Requirement | Status |
|-------------|--------|
| LICENSE file | ✓ Present |
| Source code available | ✓ GitHub |
| Dependencies listed | ✓ SBOM + NOTICE |
| License info per dependency | ✓ 315 of 315 SBOM components have a license |
| Security scan performed | ✓ Grype and cargo-audit, 2026-12-25 |

The vulnerabilities above do not affect GPL-3.0-only compliance. They are a maintenance matter.

---

## References

- **Grype**: https://github.com/anchore/grype
- **cargo-audit / RustSec**: https://rustsec.org/
- **SBOM**: [sbom/fds.cdx.json](sbom/fds.cdx.json)
- Advisories: [RUSTSEC-2026-0414](https://rustsec.org/advisories/RUSTSEC-2026-0414.html), [RUSTSEC-2026-0433](https://rustsec.org/advisories/RUSTSEC-2026-0433.html), [RUSTSEC-2026-0620](https://rustsec.org/advisories/RUSTSEC-2026-0620.html), [RUSTSEC-2026-0486](https://rustsec.org/advisories/RUSTSEC-2026-0486.html), [RUSTSEC-2026-0543](https://rustsec.org/advisories/RUSTSEC-2026-0543.html)
