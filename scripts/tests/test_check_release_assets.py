"""Tests for scripts/check_release_assets.py (the gate before checksums and the GitHub Release)."""

import subprocess
import sys
from pathlib import Path

import pytest

import check_release_assets as a

SCRIPT = Path(__file__).resolve().parent.parent / "check_release_assets.py"


def binaries(v):
    return [f"fds-{v}-x86_64-unknown-linux-gnu", f"fds-{v}-x86_64-apple-darwin",
            f"fds-{v}-aarch64-apple-darwin", f"fds-{v}-x86_64-pc-windows-msvc.exe",
            f"fds-{v}-aarch64-pc-windows-msvc.exe"]


def packages(v):
    return [f"fds_{v}-1_amd64.deb", f"fds-{v}-1.x86_64.rpm"]


def make_dir(tmp_path, names):
    d = tmp_path / "dist"
    d.mkdir()
    for name in names:
        (d / name).write_bytes(b"x")
    return d


def code_of(call):
    try:
        return call()
    except SystemExit as e:
        return e.code


# --- expected_assets ---------------------------------------------------------------------------

def test_expected_assets_exact_list_for_0_8_2():
    assert a.expected_assets("0.8.2") == sorted([
        "fds-0.8.2-x86_64-unknown-linux-gnu",
        "fds-0.8.2-x86_64-apple-darwin",
        "fds-0.8.2-aarch64-apple-darwin",
        "fds-0.8.2-x86_64-pc-windows-msvc.exe",
        "fds-0.8.2-aarch64-pc-windows-msvc.exe",
        "fds_0.8.2-1_amd64.deb",
        "fds-0.8.2-1.x86_64.rpm",
    ])


@pytest.mark.parametrize("version", ["0.8.2", "1.0.0", "10.20.30", "0.0.1"])
def test_expected_assets_stable_includes_packages(version):
    assert a.expected_assets(version) == sorted(binaries(version) + packages(version))


@pytest.mark.parametrize("version", ["0.9.0-rc.1", "1.0.0-alpha", "1.0.0-0.3.7", "1.0.0-x-y", "2.0.0-RC1"])
def test_expected_assets_prerelease_has_no_packages(version):
    assert a.expected_assets(version) == sorted(binaries(version))


@pytest.mark.parametrize("version", ["", "0.8", "0", "v0.8.2", "0.8.2.1", "0.8.2+build.1", "0.8.2-rc.1+b",
                                     " 0.8.2", "0.8.2 ", "0.8.2-", "0.8.2-rc_1", "0.8.2-rc 1", "０.8.2",
                                     "0.8.x", "0.8.2/../x"])
def test_expected_assets_rejects_invalid_versions(version):
    with pytest.raises(ValueError):
        a.expected_assets(version)


# --- main --------------------------------------------------------------------------------------

def test_main_exact_match_prints_sorted_names(tmp_path, capsys):
    names = binaries("0.8.2") + packages("0.8.2")
    d = make_dir(tmp_path, names)
    assert code_of(lambda: a.main(["--version", "0.8.2", str(d)])) == 0
    assert capsys.readouterr().out.splitlines() == sorted(names)


@pytest.mark.parametrize("drop", packages("0.8.2") + ["fds-0.8.2-x86_64-unknown-linux-gnu",
                                                      "fds-0.8.2-aarch64-pc-windows-msvc.exe"])
def test_main_missing_asset_is_code_1(tmp_path, capsys, drop):
    names = [n for n in binaries("0.8.2") + packages("0.8.2") if n != drop]
    d = make_dir(tmp_path, names)
    assert code_of(lambda: a.main(["--version", "0.8.2", str(d)])) == 1
    assert drop in capsys.readouterr().err


def test_main_stable_without_any_package_is_code_1(tmp_path):
    # The Linux package jobs were skipped or failed: the release must not go ahead.
    d = make_dir(tmp_path, binaries("0.8.2"))
    assert code_of(lambda: a.main(["--version", "0.8.2", str(d)])) == 1


@pytest.mark.parametrize("extra", [
    "fds_0.0.1-1_amd64.deb",            # the upgrade-test package must never be published
    "fds-0.0.1-1.x86_64.rpm",
    "fds-0.8.2-checksums.sha256",
    "fds-0.8.1-x86_64-unknown-linux-gnu",  # another version
    ".DS_Store",
])
def test_main_extra_file_is_code_1(tmp_path, capsys, extra):
    d = make_dir(tmp_path, binaries("0.8.2") + packages("0.8.2") + [extra])
    assert code_of(lambda: a.main(["--version", "0.8.2", str(d)])) == 1
    assert extra in capsys.readouterr().err


def test_main_subdirectory_is_code_1(tmp_path):
    d = make_dir(tmp_path, binaries("0.8.2") + packages("0.8.2"))
    (d / "bin-x86_64-apple-darwin").mkdir()
    assert code_of(lambda: a.main(["--version", "0.8.2", str(d)])) == 1


def test_main_prerelease_binaries_only(tmp_path, capsys):
    d = make_dir(tmp_path, binaries("0.9.0-rc.1"))
    assert code_of(lambda: a.main(["--version", "0.9.0-rc.1", str(d)])) == 0
    assert capsys.readouterr().out.splitlines() == sorted(binaries("0.9.0-rc.1"))


def test_main_prerelease_with_packages_is_code_1(tmp_path):
    d = make_dir(tmp_path, binaries("0.9.0-rc.1") + packages("0.9.0-rc.1"))
    assert code_of(lambda: a.main(["--version", "0.9.0-rc.1", str(d)])) == 1


@pytest.mark.parametrize("version", ["", "v0.8.2", "0.8"])
def test_main_invalid_version_is_code_2(tmp_path, version):
    d = make_dir(tmp_path, binaries("0.8.2") + packages("0.8.2"))
    assert code_of(lambda: a.main(["--version", version, str(d)])) == 2


def test_main_dir_problems_are_code_2(tmp_path):
    assert code_of(lambda: a.main(["--version", "0.8.2", str(tmp_path / "nope")])) == 2
    f = tmp_path / "file"
    f.write_bytes(b"x")
    assert code_of(lambda: a.main(["--version", "0.8.2", str(f)])) == 2


@pytest.mark.parametrize("argv", [[], ["--version", "0.8.2"], ["dist"]])
def test_main_usage_error_is_code_2(argv):
    assert code_of(lambda: a.main(argv)) == 2


def test_script_entry_point(tmp_path):
    names = binaries("0.8.2") + packages("0.8.2")
    d = make_dir(tmp_path, names)
    result = subprocess.run([sys.executable, str(SCRIPT), "--version", "0.8.2", str(d)],
                            capture_output=True, text=True)
    assert result.returncode == 0
    assert result.stdout.splitlines() == sorted(names)
