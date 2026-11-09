#!/usr/bin/env python3
"""Check that a directory holds exactly the release assets expected for a version.

Usage:
    python3 scripts/check_release_assets.py --version VERSION DIR

Expected names for VERSION (V):
    fds-V-x86_64-unknown-linux-gnu
    fds-V-x86_64-apple-darwin
    fds-V-aarch64-apple-darwin
    fds-V-x86_64-pc-windows-msvc.exe
    fds-V-aarch64-pc-windows-msvc.exe
    fds_V-1_amd64.deb        (stable versions only)
    fds-V-1.x86_64.rpm       (stable versions only)

A stable version is MAJOR.MINOR.PATCH; a pre-release is MAJOR.MINOR.PATCH-IDENT, where IDENT is one or
more characters from [0-9A-Za-z.-]. Anything else (a leading "v", build metadata "+x", missing parts,
spaces) is invalid. Linux packages are not built for pre-releases.

Exit codes:
    0  DIR holds exactly the expected names; prints them to stdout, one per line, sorted
    1  something is missing or extra (any entry in DIR that is not expected counts as extra, including
       sub-directories and hidden files); lists both to stderr
    2  invalid VERSION, or DIR is not a directory

Only the Python standard library is used, and the code runs on Python 3.12 (GitHub's ubuntu-24.04).
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections.abc import Sequence


def _binaries(version: str) -> list[str]:
    """Return the list of binary asset names for a given version."""
    return [
        f"fds-{version}-x86_64-unknown-linux-gnu",
        f"fds-{version}-x86_64-apple-darwin",
        f"fds-{version}-aarch64-apple-darwin",
        f"fds-{version}-x86_64-pc-windows-msvc.exe",
        f"fds-{version}-aarch64-pc-windows-msvc.exe",
    ]


def _packages(version: str) -> list[str]:
    """Return the list of package asset names for a stable version."""
    return [
        f"fds_{version}-1_amd64.deb",
        f"fds-{version}-1.x86_64.rpm",
    ]


def expected_assets(version: str) -> list[str]:
    """Return the expected asset names for version, sorted. Raises ValueError for an invalid version."""
    # Stable: MAJOR.MINOR.PATCH where each part is ASCII digits.
    stable_pat = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
    # Pre-release: MAJOR.MINOR.PATCH-IDENT where IDENT uses allowed characters.
    prerelease_pat = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+-[0-9A-Za-z.\-]+$")

    if stable_pat.fullmatch(version):
        assets = _binaries(version) + _packages(version)
    elif prerelease_pat.fullmatch(version):
        assets = _binaries(version)
    else:
        raise ValueError(f"invalid version: {version!r}")

    return sorted(assets)


def main(argv: Sequence[str] | None = None) -> int:
    """Command-line entry. Returns the exit code (see the module docstring).

    Missing or unknown arguments end with code 2 (argparse's SystemExit(2) may propagate).
    """
    parser = argparse.ArgumentParser(
        prog="check_release_assets",
        description="Validate that a directory contains exactly the expected release assets.",
    )
    parser.add_argument("--version", required=True, help="Version string (e.g., 0.8.2)")
    parser.add_argument("directory", help="Directory containing the assets")
    args = parser.parse_args(argv)

    if not os.path.isdir(args.directory):
        return 2

    try:
        expected = set(expected_assets(args.version))
    except ValueError:
        return 2

    actual_files: set[str] = set()
    extra: set[str] = set()

    for entry in os.listdir(args.directory):
        path = os.path.join(args.directory, entry)
        if not os.path.isfile(path):
            extra.add(entry)  # directories, symlinks, etc. count as extra
            continue
        if entry in expected:
            actual_files.add(entry)
        else:
            extra.add(entry)

    missing = expected - actual_files

    if missing or extra:
        for name in sorted(missing):
            print(f"missing: {name}", file=sys.stderr)
        for name in sorted(extra):
            print(f"extra: {name}", file=sys.stderr)
        return 1

    for name in sorted(expected):
        print(name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
