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

Only the Python standard library is used, and the code runs on Python 3.9 or later (Rocky Linux 9,
where the release workflow builds the Linux binary).
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Callable, Sequence

Runner = Callable[[list[str]], subprocess.CompletedProcess]


def parse_version(text: str) -> tuple[int, ...]:
    """Turn "2.34" into a comparable tuple.

    - Accepts two or more dot-separated decimal numbers ("2.34", "2.3.4", "2.34.0").
    - Trailing ".0" parts do not change the value: "2.34" == "2.34.0".
    - Compares numerically: "2.3.4" < "2.4" < "2.34" < "2.39".
    Raises ValueError for anything else ("", "2", "2.", "x.y", " 2.34", "2.34a", "-2.34").
    """
    # Only ASCII digits are allowed.
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", text):
        raise ValueError(f"invalid version string: {text!r}")

    parts = [int(p) for p in text.split(".")]
    if len(parts) < 2:
        raise ValueError(f"invalid version string: {text!r}")

    # Strip trailing zeros (but keep at least one component).
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def _extract_needs_section(readelf_output: str) -> list[str]:
    """Return the lines belonging to the 'Version needs' section, or an empty list."""
    lines = readelf_output.splitlines()
    start_idx = None
    for i, line in enumerate(lines):
        if line.startswith("Version needs section"):
            start_idx = i + 1
            break
    if start_idx is None:
        return []

    section: list[str] = []
    for line in lines[start_idx:]:
        if line.strip() == "":
            break
        if line.startswith("Version symbols section"):
            break
        section.append(line)
    return section


def evaluate(readelf_output: str, max_version: str) -> tuple[int, str]:
    """Decide the exit code for the text printed by `readelf -V -W`.

    Returns (exit code, message) with the codes in the module docstring:
    0 when every non-weak GLIBC_ version need is <= max_version; 1 when one is newer, or a non-weak
    GLIBC_ need is not a version number (the message names every offending entry); 2 when
    max_version is invalid, or the text has no "Version needs" section or no GLIBC_ entry in it.
    Weak needs are ignored even when they are newer than max_version.
    """
    try:
        max_ver_tuple = parse_version(max_version)
    except ValueError:
        return 2, f"invalid --max {max_version!r}"

    needs_lines = _extract_needs_section(readelf_output)
    if not needs_lines:
        return 2, "no 'Version needs' section in the readelf output"

    # Regex to capture Name and Flags (Flags may contain spaces and '|')
    entry_re = re.compile(r"Name:\s+(\S+)\s+Flags:\s+([^ ]+(?:\s*\|\s*[^ ]+)*)")
    offending: set[str] = set()
    required_versions: dict[str, tuple[int, ...]] = {}

    for line in needs_lines:
        m = entry_re.search(line)
        if not m:
            continue
        name, flags = m.group(1), m.group(2)
        if not name.startswith("GLIBC_"):
            continue  # ignore non-glibc entries (GCC_, GLIBCXX_, ...)

        # Weak entries are ignored.
        if "WEAK" in flags.split():
            continue

        ver_part = name[len("GLIBC_") :]
        try:
            ver_tuple = parse_version(ver_part)
        except ValueError:
            # A required GLIBC_ entry that is not a version (such as GLIBC_PRIVATE) always fails.
            offending.add(name)
            continue

        required_versions[name] = ver_tuple
        if ver_tuple > max_ver_tuple:
            offending.add(name)

    # Checked before "no entry" so that a binary needing only GLIBC_PRIVATE fails with 1.
    if offending:
        return 1, f"required glibc versions not allowed with --max {max_version}: " + ", ".join(sorted(offending))

    if not required_versions:
        return 2, "no required GLIBC_ entry in the 'Version needs' section"

    highest_name = max(required_versions, key=lambda n: required_versions[n])
    return 0, f"OK: the highest required glibc version is {highest_name} (max {max_version})"


def main(argv: Sequence[str] | None = None, run: Runner | None = None) -> int:
    """Command-line entry. Returns the exit code.

    run(cmd) executes cmd and returns a CompletedProcess with text stdout; it defaults to
    subprocess.run(cmd, capture_output=True, text=True). OSError raised by run (for example a missing
    PROGRAM) and a non-zero returncode both give exit code 2. BINARY must be an existing file before
    run is called (exit code 2 otherwise). Messages for code 0 go to stdout, others to stderr.
    Missing or unknown arguments end with code 2 (argparse's SystemExit(2) may propagate).
    """
    parser = argparse.ArgumentParser(
        prog="check_linux_glibc",
        description="Check GLIBC version requirements of a Linux ELF binary.",
    )
    parser.add_argument("binary", help="Path to the ELF binary")
    parser.add_argument("--max", required=True, help="Maximum allowed GLIBC version")
    parser.add_argument(
        "--readelf",
        default="readelf",
        help="Program to invoke (default: readelf)",
    )
    args = parser.parse_args(argv)

    if not os.path.isfile(args.binary):
        print(f"not a file: {args.binary}", file=sys.stderr)
        return 2

    if run is None:
        # readelf translates "Name:" and "Flags:" under other locales, so force the C locale.
        env = dict(os.environ, LC_ALL="C")
        run = lambda cmd: subprocess.run(cmd, capture_output=True, text=True, check=False, env=env)

    try:
        result = run([args.readelf, "-V", "-W", args.binary])
    except OSError as e:
        print(f"cannot run {args.readelf}: {e}", file=sys.stderr)
        return 2

    if result.returncode != 0:
        print(f"{args.readelf} exited with {result.returncode}: {result.stderr}", file=sys.stderr)
        return 2

    code, message = evaluate(result.stdout, args.max)
    print(message, file=sys.stdout if code == 0 else sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
