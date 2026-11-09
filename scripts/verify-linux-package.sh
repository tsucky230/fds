#!/usr/bin/env bash
# Verifies an fds DEB or RPM inside a clean container of a target distribution (Issue #1).
# Run as root in the container, for example:
#   docker run --rm -v "$PWD:/w" -w /w debian:12 \
#     bash scripts/verify-linux-package.sh deb dist/fds_0.8.2-1_amd64.deb old/fds_0.0.1-1_amd64.deb 0.8.2
#
# Usage: verify-linux-package.sh deb|rpm NEW_PACKAGE OLD_PACKAGE VERSION
#   NEW_PACKAGE  the package under test (version VERSION, release 1)
#   OLD_PACKAGE  an older fds package with the same layout, used to test the upgrade
# Checks: package metadata and dependencies, file modes, install of OLD_PACKAGE, upgrade to
# NEW_PACKAGE, `fds --version`, TUI start in a pseudo terminal, removal, and that the user's
# ~/.config/fds survives the removal. Signature checks are left as the distribution sets them.
# Exit codes: 0 all checks passed, 1 a check failed, 2 bad arguments or not root.
set -euo pipefail

usage() { echo "usage: $0 deb|rpm NEW_PACKAGE OLD_PACKAGE VERSION" >&2; exit 2; }
fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "ok: $*"; }
expect() { # expect NAME ACTUAL EXPECTED
    [ "$2" = "$3" ] || fail "$1 is '$2', expected '$3'"
    ok "$1 = $3"
}

[ $# -eq 4 ] || usage
kind=$1 version=$4
case $kind in deb|rpm) ;; *) usage ;; esac
[ -f "$2" ] || { echo "not a file: $2" >&2; exit 2; }
[ -f "$3" ] || { echo "not a file: $3" >&2; exit 2; }
[ "$(id -u)" -eq 0 ] || { echo "run as root" >&2; exit 2; }
new=$(realpath "$2")
old=$(realpath "$3")

maintainer='Qraft Node Kyoto <44319113+tsucky230@users.noreply.github.com>'
# shellcheck source=/dev/null
. /etc/os-release
echo "== $PRETTY_NAME, glibc $(ldd --version 2>&1 | head -n1 | awk '{print $NF}'), $kind $version"

# --- 1. Package metadata, dependencies and files ---------------------------------------------
if [ "$kind" = deb ]; then
    export DEBIAN_FRONTEND=noninteractive
    f() { dpkg-deb -f "$new" "$1"; }
    expect Package "$(f Package)" fds
    expect Version "$(f Version)" "$version-1"
    expect Architecture "$(f Architecture)" amd64
    expect Maintainer "$(f Maintainer)" "$maintainer"
    expect Depends "$(f Depends)" "libc6 (>= 2.34), libgcc-s1"
    expect Homepage "$(f Homepage)" "https://tsucky230.github.io/fds/"
    listing=$(dpkg-deb -c "$new")
    license_file=/usr/share/doc/fds/copyright
else
    q() { rpm -qp --qf "$1" "$new"; }
    expect Name "$(q '%{NAME}')" fds
    expect Version "$(q '%{VERSION}-%{RELEASE}')" "$version-1"
    expect Arch "$(q '%{ARCH}')" x86_64
    expect License "$(q '%{LICENSE}')" GPL-3.0-only
    expect URL "$(q '%{URL}')" "https://tsucky230.github.io/fds/"
    expect Requires "$(rpm -qpR "$new" | grep -v '^rpmlib(' | sort | paste -sd';')" "glibc >= 2.34;libgcc"
    listing=$(rpm -qplv "$new")
    license_file=/usr/share/licenses/fds/LICENSE
fi
# The binary: a regular file, mode 0755, owned by root:root.
echo "$listing" | grep -E '^-rwxr-xr-x .*root[ /]+root .*/usr/bin/fds$' >/dev/null \
    || fail "/usr/bin/fds is not -rwxr-xr-x root:root: $(echo "$listing" | grep /usr/bin/fds)"
ok "/usr/bin/fds is -rwxr-xr-x root:root"
for path in "$license_file" /usr/share/doc/fds/NOTICE.md /usr/share/doc/fds/README.md; do
    echo "$listing" | grep -E "^-rw-r--r-- .*$path\$" >/dev/null || fail "$path is missing or not 0644"
    ok "$path"
done

# --- 2. Install the old package, keep a user config, upgrade ------------------------------------
installed_version() {
    if [ "$kind" = deb ]; then dpkg-query -W -f='${Version}' fds; else rpm -q --qf '%{VERSION}-%{RELEASE}' fds; fi
}
install_pkg() {
    if [ "$kind" = deb ]; then apt-get install -y -q "$1" >/tmp/pkg.log 2>&1
    else dnf install -y -q "$1" >/tmp/pkg.log 2>&1; fi || { cat /tmp/pkg.log >&2; fail "install of $1"; }
}

install_pkg "$old"
old_version=$(installed_version)
ok "installed the old package ($old_version)"

config_dir="${XDG_CONFIG_HOME:-$HOME/.config}/fds"
mkdir -p "$config_dir"
printf '# kept by verify-linux-package.sh\n' > "$config_dir/config.toml"
config_sum=$(sha256sum "$config_dir/config.toml")

install_pkg "$new"
expect "installed version after upgrade" "$(installed_version)" "$version-1"
expect "fds --version" "$(fds --version)" "fds $version"
# The dynamic loader prints warnings such as "weak version `GLIBC_2.39' not found" to stderr on
# every start when the binary was linked against a newer glibc than the system has.
expect "stderr of fds --version" "$(fds --version 2>&1 >/dev/null)" ""

# --- 3. The TUI starts in a pseudo terminal and keeps running -----------------------------------
if ! command -v script >/dev/null; then
    dnf install -y -q /usr/bin/script >/tmp/pkg.log 2>&1 || { cat /tmp/pkg.log >&2; fail "install of script"; }
fi
set +e
# --foreground keeps fds in the terminal's foreground process group; otherwise reading the
# terminal stops it with SIGTTIN. -k 2 kills it if it ignores SIGTERM.
TERM=xterm-256color script -qec "stty rows 30 cols 100; timeout --foreground -k 2 3 fds" /dev/null >/tmp/tui.log 2>&1
tui_exit=$?
set -e
# 124 = still running when timeout stopped it after 3 seconds.
[ "$tui_exit" -eq 124 ] || { tail -c 2000 /tmp/tui.log >&2; fail "TUI exited with $tui_exit, expected 124"; }
ok "TUI kept running for 3 seconds"

# --- 4. Remove: the binary goes, the user config stays -----------------------------------------
if [ "$kind" = deb ]; then apt-get remove -y -q fds >/tmp/pkg.log 2>&1
else dnf remove -y -q fds >/tmp/pkg.log 2>&1; fi || { cat /tmp/pkg.log >&2; fail "remove"; }
[ ! -e /usr/bin/fds ] || fail "/usr/bin/fds still exists after removal"
ok "removed /usr/bin/fds"
expect "config after removal" "$(sha256sum "$config_dir/config.toml" 2>&1)" "$config_sum"

echo "== all checks passed on $PRETTY_NAME ($kind)"
