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

from collections.abc import Sequence


def expected_assets(version: str) -> list[str]:
    """Return the expected asset names for version, sorted. Raises ValueError for an invalid version."""
    raise NotImplementedError


def main(argv: Sequence[str] | None = None) -> int:
    """Command-line entry. Returns the exit code (see the module docstring).

    Missing or unknown arguments end with code 2 (argparse's SystemExit(2) may propagate).
    """
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
