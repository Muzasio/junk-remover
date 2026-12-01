# shellcheck shell=bash
# Shared helpers: output, prompts, sizes, safe delete. Distro-neutral.
# Sourced by junk-remover; expects APPLY, ASSUME_YES to be set.

# ---------- output ----------
if [[ -t 1 && -z "${NO_COLOR:-}" ]]; then
    C_B=$'\e[1m' C_G=$'\e[32m' C_Y=$'\e[33m' C_R=$'\e[31m' C_D=$'\e[2m' C_0=$'\e[0m'
else
    C_B='' C_G='' C_Y='' C_R='' C_D='' C_0=''
fi

TOTAL_BYTES=0

say()   { printf '%s\n' "$*"; }
head1() { printf '\n%s== %s ==%s\n' "$C_B" "$*" "$C_0"; }
ok()    { printf '  %s✓%s %s\n' "$C_G" "$C_0" "$*"; }
info()  { printf '  %s%s%s\n' "$C_D" "$*" "$C_0"; }
warn()  { printf '  %s!%s %s\n' "$C_Y" "$C_0" "$*" >&2; }
die()   { printf '%serror:%s %s\n' "$C_R" "$C_0" "$*" >&2; exit 1; }

# human size from bytes
hsize() { numfmt --to=iec-i --suffix=B --format='%.1f' -- "${1:-0}" 2>/dev/null || printf '%sB' "${1:-0}"; }

# bytes used by a dir (same filesystem only, never follows symlinks); 0 if missing.
# du exits 1 on an unreadable subfolder but still prints the total: keep that one number.
dir_bytes() {
    [[ -d "$1" && ! -L "$1" ]] || { echo 0; return; }
    local b
    b=$(du -sxb -- "$1" 2>/dev/null | cut -f1) || true
    [[ "$b" =~ ^[0-9]+$ ]] && echo "$b" || echo 0
}

add_total() { TOTAL_BYTES=$(( TOTAL_BYTES + ${1:-0} )); }

# ---------- prompts ----------
# confirm "question" -> 0 = yes. Reads the terminal, never stdin pipes.
confirm() {
    (( ASSUME_YES )) && return 0
    { : < /dev/tty; } 2>/dev/null || { warn "no terminal to ask; skipped (use --yes)"; return 1; }
    local a
    printf '  %s?%s %s [y/N] ' "$C_Y" "$C_0" "$1" > /dev/tty
    read -r a < /dev/tty || return 1
    [[ "$a" == [yY] || "$a" == [yY][eE][sS] ]]
}

# run a command as root via sudo (only the exact command, never a shell string)
as_root() {
    if (( EUID == 0 )); then "$@"; else sudo -- "$@"; fi
}

# ---------- safe delete ----------
# Paths allowed to be emptied. Anything else is refused.
# Filled by the distro module via allow_path.
ALLOWED_PATHS=()
allow_path() { ALLOWED_PATHS+=("$1"); }

# Path must be absolute, plain (no .., no //), not a symlink anywhere,
# and exactly one of ALLOWED_PATHS.
path_is_safe() {
    local p="$1" a
    [[ -n "$p" && "$p" == /* && "$p" != / ]] || return 1
    [[ "$p" != *'/../'* && "$p" != *'/..' && "$p" != *'//'* && "$p" != *'/./'* ]] || return 1
    # resolved path must equal given path: no symlinked parents
    [[ "$(readlink -m -- "$p")" == "$p" ]] || return 1
    for a in "${ALLOWED_PATHS[@]}"; do
        [[ "$p" == "$a" ]] && return 0
    done
    return 1
}

# empty_dir DIR [root]
# Deletes the CONTENTS of DIR (keeps DIR). Same filesystem only.
# find -delete removes symlinks themselves, never their targets.
empty_dir() {
    local d="$1" root="${2:-}"
    path_is_safe "$d" || { warn "refused unsafe path: $d"; return 1; }
    [[ -d "$d" ]] || return 0
    if [[ "$root" == root ]]; then
        as_root find "$d" -xdev -mindepth 1 -delete
    else
        find "$d" -xdev -mindepth 1 -delete
    fi
}
