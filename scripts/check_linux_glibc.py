#!/usr/bin/env python3
"""Check that a Linux ELF binary does not require a glibc newer than a given version.

Usage:
    python3 scripts/check_linux_glibc.py BINARY --max X.Y [--readelf PROGRAM]

It runs `PROGRAM -V -W BINARY` (default PROGRAM: readelf) and reads the "Version needs" section
('.gnu.version_r'). A GLIBC_x.y[.z] entry is required unless its Flags include WEAK (the loader
accepts a missing weak version). Entries from every file (libc.so.6, libm.so.6, ...) count.

Exit codes:
    0  every required GLIBC version is <= --max (prints the highest one to stdout)
    1  a required GLIBC version is newer than --max, or a required GLIBC_ entry has a name that is
       not a version number (such as GLIBC_PRIVATE); the offending names go to stderr
    2  cannot decide: bad --max, BINARY is not a file, PROGRAM cannot run or exits non-zero, or the
       output has no "Version needs" section or no GLIBC_ entry. An unknown result never passes.

Only the Python standard library is used, and the code runs on Python 3.12 (GitHub's ubuntu-24.04).
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence

Runner = Callable[[list[str]], subprocess.CompletedProcess]


def parse_version(text: str) -> tuple[int, ...]:
    """Turn "2.34" into a comparable tuple.

    - Accepts two or more dot-separated decimal numbers ("2.34", "2.3.4", "2.34.0").
    - Trailing ".0" parts do not change the value: "2.34" == "2.34.0".
    - Compares numerically: "2.3.4" < "2.4" < "2.34" < "2.39".
    Raises ValueError for anything else ("", "2", "2.", "x.y", " 2.34", "2.34a", "-2.34").
    """
    raise NotImplementedError


def evaluate(readelf_output: str, max_version: str) -> tuple[int, str]:
    """Decide the exit code for the text printed by `readelf -V -W`.

    Returns (exit code, message) with the codes in the module docstring:
    0 when every non-weak GLIBC_ version need is <= max_version; 1 when one is newer, or a non-weak
    GLIBC_ need is not a version number (the message names every offending entry); 2 when
    max_version is invalid, or the text has no "Version needs" section or no GLIBC_ entry in it.
    Weak needs are ignored even when they are newer than max_version.
    """
    raise NotImplementedError


def main(argv: Sequence[str] | None = None, run: Runner | None = None) -> int:
    """Command-line entry. Returns the exit code.

    run(cmd) executes cmd and returns a CompletedProcess with text stdout; it defaults to
    subprocess.run(cmd, capture_output=True, text=True). OSError raised by run (for example a missing
    PROGRAM) and a non-zero returncode both give exit code 2. BINARY must be an existing file before
    run is called (exit code 2 otherwise). Messages for code 0 go to stdout, others to stderr.
    Missing or unknown arguments end with code 2 (argparse's SystemExit(2) may propagate).
    """
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
