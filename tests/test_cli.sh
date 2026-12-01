#!/usr/bin/env bash
# CLI tests. Sandbox HOME and a fake pacman function: nothing on the real system changes.
# Usage: bash tests/test_cli.sh
set -uo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'chmod -R u+rwx "$TMP" 2>/dev/null; rm -rf -- "$TMP"' EXIT
pass=0 fail=0
check() {   # check "name" <command...>
    local name="$1"; shift
    if "$@"; then pass=$((pass + 1)); echo "ok   $name"; else fail=$((fail + 1)); echo "FAIL $name"; fi
}

# 1. dir_bytes prints one number, even if part of the folder can't be read
t_dir_bytes_unreadable() {
    mkdir -p "$TMP/d/locked/x"
    head -c 4096 /dev/zero > "$TMP/d/f"
    chmod 000 "$TMP/d/locked"
    local out
    out=$(APPLY=0 ASSUME_YES=0 bash -c 'set -euo pipefail; source "$1/lib/common.sh"; dir_bytes "$2"' t "$ROOT" "$TMP/d")
    chmod 700 "$TMP/d/locked"
    [[ "$out" =~ ^[0-9]+$ ]]
}
check "dir_bytes: one number when a subfolder is unreadable" t_dir_bytes_unreadable

# 2. a dry run with an unreadable folder still runs every target
t_dry_run_continues() {
    local h="$TMP/home"
    mkdir -p "$h/.cache/thumbnails/locked" "$h/.local/share/Trash/files"
    head -c 4096 /dev/zero > "$h/.cache/thumbnails/a"
    chmod 000 "$h/.cache/thumbnails/locked"
    local out
    out=$(env -i HOME="$h" PATH=/usr/bin bash "$ROOT/junk-remover" --only thumbnails,trash --no-color 2>&1)
    chmod 700 "$h/.cache/thumbnails/locked"
    [[ "$out" == *"== trash:"* && "$out" != *"syntax error"* ]]
}
check "dry run: unreadable folder does not stop the next target" t_dry_run_continues

# 3. --only with a glob character is a target name, not a file pattern
t_only_no_glob() {
    local out
    touch "$TMP/pkgX"
    out=$(cd "$TMP" && env -i HOME="$TMP" PATH=/usr/bin bash "$ROOT/junk-remover" --only 'pkg*' 2>&1)
    [[ "$out" == *"unknown target: pkg*"* ]]
}
check "--only: no glob expansion" t_only_no_glob

# 4. remove_pkgs refuses when pacman would also remove a protected package
t_remove_refuses_protected_dep() {
    local out
    out=$(APPLY=1 ASSUME_YES=1 HOME="$TMP" BASE_DIR="$ROOT" bash -c '
        source "$1/lib/common.sh"; source "$1/distros/arch.sh"
        pacman() { case "$*" in *" -p "*) printf "%s\n" cachyos-themes-sddm sddm ;; *) echo "REMOVED $*" ;; esac; }
        as_root() { "$@"; }
        remove_pkgs "test" cachyos-themes-sddm' t "$ROOT" 2>&1)
    [[ "$out" != *REMOVED* && "$out" == *sddm* ]]
}
check "remove_pkgs: refuses a protected package pulled in by -s" t_remove_refuses_protected_dep

# 5. remove_pkgs still removes when nothing protected is involved
t_remove_ok() {
    local out
    out=$(APPLY=1 ASSUME_YES=1 HOME="$TMP" BASE_DIR="$ROOT" bash -c '
        source "$1/lib/common.sh"; source "$1/distros/arch.sh"
        pacman() { case "$*" in *" -p "*) printf "%s\n" oldlib ;; *) echo "REMOVED $*" ;; esac; }
        as_root() { "$@"; }
        remove_pkgs "test" oldlib' t "$ROOT" 2>&1)
    [[ "$out" == *"REMOVED -Rns --noconfirm -- oldlib"* ]]
}
check "remove_pkgs: normal package still removed" t_remove_ok

# 6. protected list file missing -> removal refused (fail closed); core names still protected
t_missing_list_fails_closed() {
    local copy="$TMP/copy" out
    mkdir -p "$copy" && cp -r "$ROOT/lib" "$ROOT/distros" "$copy/" && mkdir -p "$copy/lists"
    out=$(APPLY=1 ASSUME_YES=1 HOME="$TMP" BASE_DIR="$copy" bash -c '
        source "$1/lib/common.sh"; source "$1/distros/arch.sh"
        is_protected_pkg glibc || echo "GLIBC-NOT-PROTECTED"
        pacman() { case "$*" in *" -p "*) printf "%s\n" oldlib ;; *) echo "REMOVED $*" ;; esac; }
        as_root() { "$@"; }
        remove_pkgs "test" oldlib' t "$copy" 2>&1)
    [[ "$out" != *REMOVED* && "$out" != *GLIBC-NOT-PROTECTED* && "$out" == *protected.list* ]]
}
check "protected.list missing: removal refused" t_missing_list_fails_closed

# 7. CLI and GUI read the same protected list file
t_cli_reads_list_file() {
    grep -q 'protected.list' "$ROOT/distros/arch.sh" && ! grep -q 'cachyos-settings' "$ROOT/distros/arch.sh"
}
check "CLI reads lists/protected.list (no second copy)" t_cli_reads_list_file

echo "passed $pass, failed $fail"
(( fail == 0 ))
