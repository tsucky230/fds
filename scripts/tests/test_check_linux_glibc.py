"""Tests for scripts/check_linux_glibc.py (the glibc floor of the Linux release binary)."""

import subprocess
import sys
from pathlib import Path

import pytest

import check_linux_glibc as g

FIXTURE = Path(__file__).parent / "fixtures" / "readelf-V-fds-0.8.1-x86_64-linux-gnu.txt"
# `LC_ALL=C readelf -V -W` of the published fds 0.8.1 x86_64-unknown-linux-gnu binary.
# Highest non-weak need: GLIBC_2.34. GLIBC_2.39 (pidfd_*) is WEAK. GLIBC_2.27 is WEAK in libc.so.6
# but required in libm.so.6.
REAL = FIXTURE.read_text(encoding="utf-8")
SCRIPT = Path(__file__).resolve().parent.parent / "check_linux_glibc.py"


def needs_text(*entries, symbols=""):
    """Build `readelf -V -W` text in the real layout. entries: (file, name, flags)."""
    files = {}
    for file, name, flags in entries:
        files.setdefault(file, []).append((name, flags))
    lines = []
    if symbols:
        lines += ["Version symbols section '.gnu.version' contains 4 entries:",
                  " Addr: 0x0000000000000a30  Offset: 0x00000a30  Link: 6 (.dynsym)",
                  "  000:   " + symbols, ""]
    lines += [f"Version needs section '.gnu.version_r' contains {len(files)} entries:",
              " Addr: 0x000000000000139c  Offset: 0x0000139c  Link: 8 (.dynstr)"]
    offset, version = 0, 2
    for file, items in files.items():
        lines.append(f"  {offset:06x}: Version: 1  File: {file}  Cnt: {len(items)}")
        for name, flags in items:
            offset += 0x10
            lines.append(f"  0x{offset:04x}:   Name: {name}  Flags: {flags}  Version: {version}")
            version += 1
    return "\n".join(lines) + "\n"


def libc(*names_flags):
    return needs_text(("libc.so.6", "GLIBC_2.2.5", "none"),
                      *[("libc.so.6", n, f) for n, f in names_flags])


def code_of(call):
    """Exit code of main(): its return value, or the code of SystemExit (argparse errors)."""
    try:
        return call()
    except SystemExit as e:
        return e.code


# --- parse_version: numeric comparison and strict syntax ---------------------------------------

def test_parse_version_orders_numerically():
    # A string comparison would put "2.34" before "2.4" and "2.3.4" after "2.34".
    assert g.parse_version("2.3.4") < g.parse_version("2.4") < g.parse_version("2.34") < g.parse_version("2.39")
    assert g.parse_version("2.9") < g.parse_version("2.10") < g.parse_version("2.17")


@pytest.mark.parametrize("a, b", [("2.34", "2.34.0"), ("2.34", "2.34.0.0"), ("2.3", "2.3.0")])
def test_parse_version_trailing_zero_is_equal(a, b):
    assert g.parse_version(a) == g.parse_version(b)


@pytest.mark.parametrize("text", ["", "2", "2.", ".2", "2..34", "x.y", "2.x", " 2.34", "2.34 ",
                                  "2.34a", "-2.34", "2.-34", "２.３４", "v2.34", "2,34"])
def test_parse_version_rejects(text):
    with pytest.raises(ValueError):
        g.parse_version(text)


# --- evaluate: the real binary ----------------------------------------------------------------

@pytest.mark.parametrize("max_version, code", [
    ("2.34", 0), ("2.34.0", 0), ("2.35", 0), ("2.39", 0), ("3.0", 0),  # at and above the real floor
    ("2.33", 1), ("2.33.9", 1), ("2.3.4", 1), ("2.4", 1),              # just below, and string traps
])
def test_evaluate_real_binary(max_version, code):
    assert g.evaluate(REAL, max_version)[0] == code


def test_evaluate_real_binary_names_the_offender():
    code, message = g.evaluate(REAL, "2.33")
    assert code == 1
    assert "GLIBC_2.34" in message
    assert "GLIBC_2.39" not in message  # weak, so never an offender


def test_evaluate_ignores_the_version_symbols_section():
    # '.gnu.version' lists GLIBC_2.40 for a symbol, but only '.gnu.version_r' decides the needs.
    text = needs_text(("libc.so.6", "GLIBC_2.34", "none"), symbols="0 (*local*)  3 (GLIBC_2.40)")
    assert g.evaluate(text, "2.34")[0] == 0


# --- evaluate: rules over synthetic needs (max 2.34) ------------------------------------------

@pytest.mark.parametrize("name, flags, code", [
    ("GLIBC_2.34", "none", 0),        # boundary
    ("GLIBC_2.35", "none", 1),        # just above
    ("GLIBC_2.39", "none", 1),
    ("GLIBC_2.3.4", "none", 0),       # 2.3.4 < 2.34 (string trap)
    ("GLIBC_2.4", "none", 0),         # 2.4 < 2.34 (string trap)
    ("GLIBC_2.17", "none", 0),
    ("GLIBC_2.35", "WEAK", 0),        # weak needs never count
    ("GLIBC_2.39", "WEAK", 0),
    ("GLIBC_2.40", "WEAK | INFO", 0),
    ("GLIBC_2.35", "BASE", 1),        # other flags are still required
    ("GLIBC_PRIVATE", "none", 1),     # required, but not a version number
    ("GLIBC_PRIVATE", "WEAK", 0),
])
def test_evaluate_rules(name, flags, code):
    assert g.evaluate(libc((name, flags)), "2.34")[0] == code


def test_evaluate_counts_every_file():
    # Same name: weak in libc.so.6, required in libm.so.6 -> required.
    text = needs_text(("libc.so.6", "GLIBC_2.38", "WEAK"), ("libm.so.6", "GLIBC_2.38", "none"))
    assert g.evaluate(text, "2.34")[0] == 1
    text = needs_text(("libc.so.6", "GLIBC_2.34", "none"), ("libm.so.6", "GLIBC_2.36", "none"))
    assert g.evaluate(text, "2.34")[0] == 1


def test_evaluate_ignores_other_libraries_versions():
    text = needs_text(("libgcc_s.so.1", "GCC_4.2.0", "none"),
                      ("libstdc++.so.6", "GLIBCXX_3.4.32", "none"),
                      ("libc.so.6", "GLIBC_2.34", "none"))
    assert g.evaluate(text, "2.34")[0] == 0


def test_evaluate_names_every_offender():
    code, message = g.evaluate(libc(("GLIBC_2.35", "none"), ("GLIBC_2.36", "none"),
                                    ("GLIBC_PRIVATE", "none")), "2.34")
    assert code == 1
    for name in ("GLIBC_2.35", "GLIBC_2.36", "GLIBC_PRIVATE"):
        assert name in message


# --- evaluate: unknown never passes -------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "",
    "\nNo version information found in this file.\n",                      # static binary
    needs_text(("libgcc_s.so.1", "GCC_3.0", "none")),                     # needs, but no GLIBC_
    needs_text(("libc.so.6", "GLIBC_2.39", "WEAK")).replace("Version needs", "Version nedes"),
])
def test_evaluate_unknown_output_is_code_2(text):
    assert g.evaluate(text, "2.34")[0] == 2


@pytest.mark.parametrize("max_version", ["", "2", "latest", "2.34a", " 2.34", "２.３４"])
def test_evaluate_bad_max_is_code_2(max_version):
    assert g.evaluate(REAL, max_version)[0] == 2


# --- main: the command-line entry and readelf failures ------------------------------------------

class FakeRun:
    def __init__(self, returncode=0, stdout="", raises=None):
        self.returncode, self.stdout, self.raises = returncode, stdout, raises
        self.calls = []

    def __call__(self, cmd):
        self.calls.append(list(cmd))
        if self.raises:
            raise self.raises
        return subprocess.CompletedProcess(cmd, self.returncode, stdout=self.stdout, stderr="readelf: oops")


@pytest.fixture
def binary(tmp_path):
    path = tmp_path / "fds"
    path.write_bytes(b"\x7fELF")
    return path


def test_main_real_output_passes(binary, capsys):
    run = FakeRun(stdout=REAL)
    assert code_of(lambda: g.main([str(binary), "--max", "2.34"], run=run)) == 0
    assert "2.34" in capsys.readouterr().out
    assert run.calls == [["readelf", "-V", "-W", str(binary)]]


def test_main_uses_the_given_readelf(binary):
    run = FakeRun(stdout=REAL)
    assert code_of(lambda: g.main([str(binary), "--max", "2.34", "--readelf", "/opt/x/readelf"], run=run)) == 0
    assert run.calls == [["/opt/x/readelf", "-V", "-W", str(binary)]]


def test_main_too_new_is_code_1(binary, capsys):
    assert code_of(lambda: g.main([str(binary), "--max", "2.33"], run=FakeRun(stdout=REAL))) == 1
    assert "GLIBC_2.34" in capsys.readouterr().err


@pytest.mark.parametrize("run", [
    FakeRun(raises=FileNotFoundError("readelf")),   # readelf not installed
    FakeRun(raises=PermissionError("readelf")),
    FakeRun(returncode=1, stdout=""),               # readelf fails (not an ELF file, ...)
    FakeRun(returncode=1, stdout=REAL),             # non-zero exit even with output
    FakeRun(returncode=0, stdout=""),               # no output
])
def test_main_readelf_failure_is_code_2(binary, run):
    assert code_of(lambda: g.main([str(binary), "--max", "2.34"], run=run)) == 2


def test_main_missing_binary_is_code_2(tmp_path):
    missing = tmp_path / "nope"
    assert code_of(lambda: g.main([str(missing), "--max", "2.34"], run=FakeRun(stdout=REAL))) == 2
    assert code_of(lambda: g.main([str(tmp_path), "--max", "2.34"], run=FakeRun(stdout=REAL))) == 2  # a directory


@pytest.mark.parametrize("argv", [[], ["fds"], ["--max", "2.34"]])
def test_main_usage_error_is_code_2(argv):
    assert code_of(lambda: g.main(argv, run=FakeRun(stdout=REAL))) == 2


def test_main_bad_max_is_code_2(binary):
    assert code_of(lambda: g.main([str(binary), "--max", "two"], run=FakeRun(stdout=REAL))) == 2


def test_script_entry_point(tmp_path):
    # Runs the file as a program: a missing binary must exit with 2, not crash or pass.
    result = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "nope"), "--max", "2.34"],
                            capture_output=True, text=True)
    assert result.returncode == 2
