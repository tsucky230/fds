# fds Release & Version Management Plan

**Status**: In operation (release pipeline, winget and Homebrew are live)  
**Last Updated**: 2026-12-25  
**Latest Release**: 0.8.1  
**Next Version**: 0.8.2 (adds DEB / RPM packages for Linux x86_64)

---

## 📌 Current State

### Version Inventory
| Item | Current | Status |
|------|---------|--------|
| `Cargo.toml` | 0.8.1 | ✅ Single source of truth |
| `sbom/fds.cdx.json` | 0.8.1 | ✅ Auto-synced via CI (`sbom.yml`) |
| `CHANGELOG.md` / `CHANGELOG_jp.md` | Latest release entry 0.8.1; `[Unreleased]` holds the Linux packages | ✅ Maintained |
| GitHub Releases / Git tags | `v0.8.0`, `v0.8.1` | ✅ Created by `release.yml` |
| winget | `QraftNodeKyoto.fds` 0.8.1 | ✅ Available |
| Homebrew | Tap `tsucky230/tap/fds` (formula still at 0.8.0; 0.8.1 changes only the Windows binaries) | ✅ Available |
| Linux DEB / RPM | In `release.yml`, first published with 0.8.2 | 🚧 Not released yet |
| crates.io | Not published (the name `fds` belongs to an unrelated project) | — |

### What is still open
1. **Release 0.8.2** so that the DEB / RPM packages reach users
2. **Local pre-push version check** (Phase 1, Option A) is optional; only the CI check (`pre-release-check.yml`) is in place
3. **Linux distribution repositories** (AUR, PPA, Copr) are not started (see 3.4)

---

## 🎯 Phase 1: Version Validation (Immediate)

### 1.1 Pre-Push Version Check Hook

**Goal**: Ensure version consistency before any push  
**Trigger**: `git push` (via pre-push hook or CI)

**Checklist to Validate**:
```
□ Cargo.toml version
□ CHANGELOG.md has entry for current version
□ CHANGELOG_jp.md has entry for current version
□ sbom/fds.cdx.json version (if regenerated)
□ Version follows Semantic Versioning (X.Y.Z)
```

**Implementation Option A: Local Git Hook** (Developer level)
```bash
#!/bin/bash
# .git/hooks/pre-push
VERSION=$(awk -F'"' '/^\[/{p=($0=="[package]")} p && /^version *=/{print $2; exit}' Cargo.toml)
if ! grep -q "## \[$VERSION\]" CHANGELOG.md; then
  echo "❌ Version $VERSION not found in CHANGELOG.md"
  exit 1
fi
echo "✓ Version validation passed: $VERSION"
```

**Implementation Option B: CI Validation** (Automatic)
```yaml
# .github/workflows/pre-release-check.yml
on:
  push:
    branches: [main]

jobs:
  validate-version:
    runs-on: ubuntu-latest
    steps:
      - name: Extract Cargo.toml version
        id: version
        run: |
          VERSION=$(awk -F'"' '/^\[/{p=($0=="[package]")} p && /^version *=/{print $2; exit}' Cargo.toml)
          echo "version=$VERSION" >> $GITHUB_OUTPUT
      - name: Validate CHANGELOG entries
        run: |
          grep -q "## \[$VERSION\]" CHANGELOG.md || exit 1
          grep -q "## \[$VERSION\]" CHANGELOG_jp.md || exit 1
          echo "✓ Version $VERSION found in both CHANGELOG files"
      - name: Validate SBOM version (warning only; sbom.yml commits the regenerated SBOM after a bump)
        run: |
          SBOM_VERSION=$(jq -r '.metadata.component.version' sbom/fds.cdx.json)
          [ "$SBOM_VERSION" = "$VERSION" ] || echo "::warning::SBOM is $SBOM_VERSION"
```

Only the `[package]` section is read: `[[package.metadata.cyclonedx.components]]` also has `version =` lines.

---

## 🚀 Phase 2: Automated Release (Sprint 1)

### 2.1 Release Workflow

**Trigger**: Tag creation (`git tag v0.8.0` → `git push origin v0.8.0`).
Running the workflow manually (`workflow_dispatch`) is a dry run: it validates, tests, builds and checksums, but creates no Release.

**Release Process** (`release.yml`):
```
Tag pushed (e.g., v0.8.0)
        ↓
[Step 1] Tag = Cargo.toml version, CHANGELOG entries, SBOM version, cargo test
        ↓
[Step 2] Build binaries for Windows / macOS / Linux
         (Linux x86_64 in a Rocky Linux 9 container: glibc 2.34 or older required)
        ↓
[Step 3] Stable versions only: build DEB / RPM with nFPM, then install, upgrade,
         start and remove them on Debian 12 / 13, Ubuntu 22.04 / 24.04, Fedora 45, Rocky Linux 9
        ↓
[Step 4] Check the asset set (scripts/check_release_assets.py), generate checksums (SHA256)
        ↓
[Step 5] Create GitHub Release with:
         - Release notes from CHANGELOG
         - Binary attachments, and DEB / RPM for stable versions
         - Checksum file
         - SBOM (fds-X.Y.Z-sbom.cdx.json)
        ↓
[Step 6] winget / homebrew update (manual, Phase 3)
```

### 2.2 Binary Build Matrix

```yaml
strategy:
  matrix:
    include:
      # Linux x86_64 is a separate job (build-linux) in a rockylinux/rockylinux:9
      # container, so that the binary needs glibc 2.34 or older
      
      # macOS (Intel)
      - os: macos-latest
        target: x86_64-apple-darwin
        artifact_name: fds
      
      # macOS (Apple Silicon)
      - os: macos-latest
        target: aarch64-apple-darwin
        artifact_name: fds
      
      # Windows x86_64
      - os: windows-latest
        target: x86_64-pc-windows-msvc
        artifact_name: fds.exe
      
      # Windows ARM64 (Surface devices)
      - os: windows-latest
        target: aarch64-pc-windows-msvc
        artifact_name: fds.exe
```

### 2.3 Checksum & Integrity

**SHA256 Checksums** (`fds-0.8.0-checksums.sha256`, `sha256sum` format):
```
abc123...  fds-0.8.0-aarch64-apple-darwin
def456...  fds-0.8.0-aarch64-pc-windows-msvc.exe
ghi789...  fds-0.8.0-x86_64-apple-darwin
jkl012...  fds-0.8.0-x86_64-pc-windows-msvc.exe
mno345...  fds-0.8.0-x86_64-unknown-linux-gnu
```

**Usage**:
```bash
# Verify after download (only the files you downloaded)
sha256sum -c --ignore-missing fds-0.8.0-checksums.sha256
# Output: fds-0.8.0-x86_64-unknown-linux-gnu: OK
```

---

## 📦 Phase 3: Package Manager Integration (Sprint 2)

### 3.1 Rust / Cargo

**Status**: Not published to crates.io. The crate name `fds` is already taken there by an unrelated project, so `cargo install fds` would install someone else's tool.

**User will run**:
```bash
cargo install --git https://github.com/tsucky230/fds --tag v0.8.0 --locked
```

### 3.2 Windows Package Manager (`winget`)

**Status**: ✅ Available as `QraftNodeKyoto.fds` (0.8.1, [microsoft/winget-pkgs#468247](https://github.com/microsoft/winget-pkgs/pull/468247)). 0.8.0 was submitted but never merged.

**Registration Process**: see [PACKAGE_MANAGER_GUIDE.md](PACKAGE_MANAGER_GUIDE.md).
The manifests (multi-file, schema 1.28.0) live in [packaging/winget/0.8.1/](packaging/winget/0.8.1/) and go to
`manifests/q/QraftNodeKyoto/fds/0.8.1/` in a PR to `microsoft/winget-pkgs`. Each new version needs a new set with the SHA-256 of its Windows zip files.

**User will run**:
```bash
winget install QraftNodeKyoto.fds
```

### 3.3 macOS / Linux Homebrew

**Status**: ✅ Available through the tap [tsucky230/homebrew-tap](https://github.com/tsucky230/homebrew-tap) (formula at v0.8.0). Not in `homebrew/core`: a self-submission needs 90 forks, 90 watchers or 225 stars (https://docs.brew.sh/Package-Acceptance-Policy).

The formula (`Formula/fds.rb` in the tap) builds the tagged source with `cargo install` (`std_cargo_args`, i.e. `--locked`). Each release only changes its `url` and `sha256`; the tap's CI runs audit, install from source and `fds --version` on macOS and Linux.

**User will run**:
```bash
brew install tsucky230/tap/fds
```

### 3.4 Linux Distributions

**Status**: DEB / RPM files on GitHub Releases from 0.8.2 (see `PACKAGE_MANAGER_GUIDE.md`); ❌ not in any distribution repository

**ABI policy**: x86_64 only. The Linux binary is built on glibc 2.34 (Rocky Linux 9), so it runs on glibc 2.34 or later; Debian 11, Ubuntu 20.04 and RHEL 8 are not supported.

**Potential Targets**:
- **Arch Linux** (AUR - Arch User Repository)
- **Ubuntu/Debian** (PPA or official repos)
- **Fedora** (Copr)

Each has different requirements; can be added incrementally.

---

## 🔄 Phase 4: Version Update Workflow (Ongoing)

### 4.1 How to Bump Version

**Semver Rules**:
- **MAJOR** (X.0.0): Breaking changes
- **MINOR** (0.Y.0): New features (backward compatible)
- **PATCH** (0.0.Z): Bug fixes

**Process** (before `git push origin main`):

1. **Update Cargo.toml**:
```toml
[package]
version = "0.8.0"  # Changed from 0.7.0
```

2. **Update CHANGELOG.md**:
```markdown
## [0.8.0] - 2026-11-15

### Added
- Feature 1
- Feature 2

### Fixed
- Bug 1

### Changed
- Breaking change if any
```

3. **Update CHANGELOG_jp.md** (Japanese):
```markdown
## [0.8.0] - 2026-11-15

### 追加
- 機能1
- 機能2

### 修正
- バグ1

### 変更
- 互換性を破る変更（ある場合）
```

4. **Commit** (include `Cargo.lock`; release builds use `--locked`):
```bash
cargo check --locked   # updates nothing if Cargo.lock is already in sync
git add Cargo.toml Cargo.lock CHANGELOG.md CHANGELOG_jp.md
git commit -m "Bump version to 0.8.0"
git push origin main
```

5. **CI runs**: CI (tests), Pre-Release Validation, and SBOM. SBOM commits the regenerated `sbom/fds.cdx.json`.

6. **Dry run** after `git pull` (picks up the SBOM commit):
   Actions → Release → Run workflow. All 5 builds and checksums must pass.

7. **Tag the commit that contains the SBOM update**:
```bash
git tag -a v0.8.0 -m "Release version 0.8.0"
git push origin v0.8.0
```

8. **CI runs release workflow** ✓ (Phase 2)
   - Builds binaries
   - Creates GitHub Release

9. **Manual (or automated) package manager updates**:
   - winget manifest (can be automated)
   - homebrew formula (community-driven or manual)

---

## 📋 Implementation Timeline

| Phase | Feature | Effort | Timeline | Owner |
|-------|---------|--------|----------|-------|
| **1** | Version Check Hook | Small | Week 1 | CI/CD |
| **1** | Pre-Release CI Validation | Small | Week 1 | CI/CD |
| **2** | Build Binaries (release.yml) | Medium | Week 2-3 | CI/CD |
| **2** | GitHub Release Creation | Small | Week 2-3 | CI/CD |
| **2** | Checksum Generation | Small | Week 2-3 | CI/CD |
| **3** | winget Manifest & Registration | Medium | Week 3-4 | Manual |
| **3** | Homebrew Formula & Registration | Medium | Week 3-4 | Manual |
| **3** | AUR/Linux Distro Registration | Medium | Sprint 2+ | Manual |

---

## 🛡️ Security Considerations

1. **Checksum Verification**: All downloads should verify SHA256
2. **Code Signing** (Optional): Sign binaries with certificate
3. **SBOM in Release**: Include `fds-0.8.0-sbom.cdx.json` for supply chain transparency
4. **Vulnerability Scan**: Run `grype` before release
5. **GitHub Release Artifacts**: Ensure all checksums are in release notes

---

## ✅ Acceptance Criteria

**Phase 1 Complete** when:
- [x] CI validates version consistency (`pre-release-check.yml`)
- [ ] Pre-push version check hook (optional, local; not installed)

**Phase 2 Complete** when:
- [x] Binaries build for 5 targets (Windows x2, macOS x2, Linux x86_64)
- [x] GitHub Release created with all artifacts (0.8.0, 0.8.1)
- [x] Checksums generated and verified
- [ ] DEB / RPM for Linux x86_64 published (first in 0.8.2)

**Phase 3 Complete** when:
- [x] `winget install QraftNodeKyoto.fds` works
- [x] `brew install tsucky230/tap/fds` works
- [x] `cargo install --git https://github.com/tsucky230/fds --locked` works (not on crates.io)

---

## 📚 References

- [Semantic Versioning](https://semver.org/)
- [Keep a Changelog](https://keepachangelog.com/)
- [Windows Package Manager](https://learn.microsoft.com/en-us/windows/package-manager/)
- [Homebrew Formula Development](https://docs.brew.sh/Formula-Cookbook)

---

## 🤔 Questions for Review

1. Should we automate winget registration, or keep it manual?
2. Should we sign binaries with a certificate?
3. Should we create a `choco` (Chocolatey) package for Windows?
4. Should we support other architectures (riscv64, s390x)?
5. Should we maintain binary archives (e.g., `.tar.gz`, `.zip`) separate from installers?
