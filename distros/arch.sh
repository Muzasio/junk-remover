# shellcheck shell=bash disable=SC2034  # TARGETS, TARGET_DESC, ROOT_TARGETS are read by junk-remover
# Arch / CachyOS cleaners. Sourced by junk-remover after lib/common.sh.
# Each target has: TARGET_DESC[name] and a function clean_<name>.
# In dry-run (APPLY=0) a cleaner only measures and prints; it changes nothing.

# Settings (overridable by flags in junk-remover)
: "${KEEP_VERSIONS:=2}"        # pacman cache: versions kept per installed package
: "${JOURNAL_KEEP:=2weeks}"    # journalctl --vacuum-time value

CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}"
[[ "$CACHE_DIR" == /* ]] || CACHE_DIR="$HOME/.cache"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}"
[[ "$DATA_DIR" == /* ]] || DATA_DIR="$HOME/.local/share"

COREDUMP_DIR=/var/lib/systemd/coredump
REMOVE_LIST="$BASE_DIR/lists/arch-remove.list"

# The only folders this module may empty.
allow_path "$CACHE_DIR/paru"
allow_path "$CACHE_DIR/yay"
allow_path "$CACHE_DIR/thumbnails"
allow_path "$DATA_DIR/Trash/files"
allow_path "$DATA_DIR/Trash/info"
allow_path "$COREDUMP_DIR"

# Order = run order. Name -> short description. Used by junk-remover.
ROOT_TARGETS="pkgcache,orphans,removelist,journal,coredumps"   # need sudo
TARGETS=(pkgcache orphans removelist aur journal coredumps thumbnails trash flatpak)
declare -A TARGET_DESC=(
    [pkgcache]="pacman cache: keep $KEEP_VERSIONS versions, drop removed pkgs"
    [orphans]="packages nothing needs any more"
    [removelist]="packages from lists/arch-remove.list"
    [aur]="paru / yay build cache"
    [journal]="systemd journal older than $JOURNAL_KEEP"
    [coredumps]="crash dumps in $COREDUMP_DIR"
    [thumbnails]="image thumbnails cache"
    [trash]="desktop Trash (asks first)"
    [flatpak]="unused Flatpak runtimes"
)

# Packages that are never removed, even if listed or pulled in by -s.
# The list is lists/protected.list (the GUI reads the same file). A small core list is built in,
# so the most important names stay protected even if that file is broken.
PROTECTED_LIST="$BASE_DIR/lists/protected.list"
PROTECTED=() PROTECTED_OK=0
load_protected() {
    local line name n=0
    [[ -f "$PROTECTED_LIST" && ! -L "$PROTECTED_LIST" && -r "$PROTECTED_LIST" ]] || return 1
    while IFS= read -r line || [[ -n "$line" ]]; do
        n=$((n + 1))
        name="${line%%#*}"
        name="${name//[[:space:]]/}"
        [[ -n "$name" ]] || continue
        # names and * only: the text is used as a shell pattern below, so no ? [ ] or other pattern chars
        [[ "$name" =~ ^[a-z0-9@_+*][a-z0-9@._+*-]{0,127}$ ]] \
            || { warn "lists/protected.list line $n: not a package name"; PROTECTED=(); return 1; }
        PROTECTED+=("$name")
    done < "$PROTECTED_LIST"
    (( ${#PROTECTED[@]} ))
}
load_protected && PROTECTED_OK=1

is_protected_pkg() {
    local p
    case "$1" in      # built-in core (same as CORE_PROTECTED in junkgui/core/knowledge.py)
        base|filesystem|glibc|bash|coreutils|pacman|sudo|systemd|systemd-libs|util-linux|shadow|pam|\
        linux|linux-*|mkinitcpio|grub|limine|efibootmgr|polkit|dbus|archlinux-keyring|cachyos-keyring)
            return 0 ;;
    esac
    for p in "${PROTECTED[@]}"; do
        # shellcheck disable=SC2053  # unquoted on purpose: * in the list matches any text
        [[ "$1" == $p ]] && return 0
    done
    return 1
}

pacman_busy() {
    if [[ -e /var/lib/pacman/db.lck ]]; then
        warn "pacman is running (db.lck exists); skipped"
        return 0
    fi
    return 1
}

# Sum of "Installed Size" for the given installed packages, in bytes.
pkgs_bytes() {
    (( $# )) || { echo 0; return; }
    LC_ALL=C pacman -Qi -- "$@" 2>/dev/null | awk -F': *' '
        /^Installed Size/ { split($2, a, " ")
            m = (a[2]=="KiB")?1024:(a[2]=="MiB")?1048576:(a[2]=="GiB")?1073741824:1
            s += a[1]*m }
        END { printf "%d\n", s }'
}

# Show what "pacman -Rns" would remove for these packages, then ask and remove.
remove_pkgs() {
    local label="$1"; shift
    local -a pkgs=("$@") preview
    mapfile -t preview < <(LC_ALL=C pacman -Rs -p --print-format '%n' -- "${pkgs[@]}" 2>/dev/null)
    (( PROTECTED_OK )) || { warn "lists/protected.list missing or broken; package removal refused"; return 1; }
    (( ${#preview[@]} )) || { warn "pacman preview failed; nothing removed"; return 1; }
    # -s also removes dependencies: never let it take a protected package with them.
    local p; local -a prot=()
    for p in "${preview[@]}"; do is_protected_pkg "$p" && prot+=("$p"); done
    if (( ${#prot[@]} )); then
        warn "refused: would also remove protected package(s): ${prot[*]}"
        return 1
    fi
    local bytes; bytes=$(pkgs_bytes "${preview[@]}")
    add_total "$bytes"
    info "will remove ${#preview[@]} package(s), $(hsize "$bytes"):"
    printf '    %s\n' "${preview[@]}"
    (( APPLY )) || return 0
    confirm "Remove these $label?" || { info "skipped"; return 0; }
    as_root pacman -Rns --noconfirm -- "${pkgs[@]}" && ok "removed"
}

# ---------- cleaners ----------

clean_pkgcache() {
    command -v paccache >/dev/null || { warn "paccache missing (pacman-contrib); skipped"; return; }
    pacman_busy && return
    local k="$KEEP_VERSIONS" line b args total=0
    for args in "-dk$k" "-duk0"; do
        line=$(LC_ALL=C paccache "$args" 2>/dev/null | tail -n1)
        # "==> finished dry run: 867 candidates (disk space saved: 4.1 GiB)"
        b=$(sed -nE 's/.*saved: ([0-9.]+) ([KMGT]i?)B.*/\1\2/p' <<<"$line" | numfmt --from=auto 2>/dev/null || echo 0)
        total=$(( total + ${b:-0} ))
    done
    add_total "$total"
    info "old package files: $(hsize "$total")"
    (( APPLY )) || return 0
    (( total > 0 )) || { ok "nothing to clean"; return; }
    as_root paccache -qrk"$k" && as_root paccache -qruk0 && ok "pacman cache cleaned"
}

clean_orphans() {
    pacman_busy && return
    local -a orph
    mapfile -t orph < <(pacman -Qdtq 2>/dev/null)
    (( ${#orph[@]} )) || { info "no orphans"; return; }
    remove_pkgs "orphan packages" "${orph[@]}"
}

clean_removelist() {
    [[ -f "$REMOVE_LIST" && ! -L "$REMOVE_LIST" ]] || { warn "list not found: lists/arch-remove.list"; return; }
    pacman_busy && return
    local line name extra n=0
    local -a want=()
    while IFS= read -r line || [[ -n "$line" ]]; do
        line="${line%%#*}"
        read -r name extra <<<"$line" || true
        [[ -n "${name:-}" ]] || continue
        n=$((n + 1))
        [[ -z "${extra:-}" ]] || warn "line has extra words, only '$name' used"
        if [[ ! "$name" =~ ^[a-z0-9@_+][a-z0-9@._+-]{0,127}$ ]]; then
            warn "invalid package name skipped: ${name:0:40}"; continue
        fi
        if is_protected_pkg "$name"; then
            warn "protected package, never removed: $name"; continue
        fi
        pacman -Q -- "$name" >/dev/null 2>&1 || continue   # not installed
        want+=("$name")
    done < "$REMOVE_LIST"

    (( ${#want[@]} )) || { info "$n listed, none installed"; return; }

    # Drop packages that other (non-listed) packages still need. Repeat until pacman agrees.
    local out bad i tries=${#want[@]}
    while (( ${#want[@]} && tries-- >= 0 )); do
        out=$(LC_ALL=C pacman -Rs -p -- "${want[@]}" 2>&1) && break   # "breaks dependency" goes to stdout
        # ":: removing vim breaks dependency 'vim' required by cachyos-zsh-config"
        mapfile -t bad < <(sed -nE "s/^:: removing ([^ ]+) breaks dependency .* required by ([^ ]+)$/\1 \2/p" <<<"$out")
        (( ${#bad[@]} )) || { warn "pacman refused: ${out%%$'\n'*}"; return; }
        for i in "${bad[@]}"; do
            warn "kept ${i%% *}: needed by ${i#* } (add it to the list to remove both)"
            local -a keep=()
            local p; for p in "${want[@]}"; do [[ "$p" == "${i%% *}" ]] || keep+=("$p"); done
            want=("${keep[@]}")
        done
    done
    (( ${#want[@]} )) || { info "nothing removable"; return; }
    remove_pkgs "listed packages" "${want[@]}"
}

clean_aur() {
    local d b sum=0 any=0
    for d in "$CACHE_DIR/paru" "$CACHE_DIR/yay"; do
        [[ -d "$d" ]] || continue
        any=1
        b=$(dir_bytes "$d"); sum=$((sum + b))
        info "${d/#$HOME/\~}: $(hsize "$b")"
    done
    (( any )) || { info "no AUR cache"; return; }
    add_total "$sum"
    (( APPLY )) || return 0
    if pgrep -x -u "$EUID" 'paru|yay|makepkg' >/dev/null 2>&1; then
        warn "paru/yay/makepkg is running; skipped"; return
    fi
    for d in "$CACHE_DIR/paru" "$CACHE_DIR/yay"; do empty_dir "$d"; done
    ok "AUR cache cleaned"
}

clean_journal() {
    local line
    line=$(LC_ALL=C journalctl --disk-usage 2>/dev/null) || true
    info "journal now: $(sed -nE 's/.*take up ([^ ]+).*/\1/p' <<<"$line"); keeps last $JOURNAL_KEEP"
    (( APPLY )) || return 0
    as_root journalctl -q --vacuum-time="$JOURNAL_KEEP" && ok "journal vacuumed"
}

clean_coredumps() {
    local b; b=$(dir_bytes "$COREDUMP_DIR")
    add_total "$b"
    info "core dumps: $(hsize "$b")"
    (( APPLY && b > 0 )) || return 0
    empty_dir "$COREDUMP_DIR" root && ok "core dumps removed"
}

clean_thumbnails() {
    local d="$CACHE_DIR/thumbnails" b
    b=$(dir_bytes "$d"); add_total "$b"
    info "thumbnails: $(hsize "$b")"
    (( APPLY && b > 0 )) || return 0
    empty_dir "$d" && ok "thumbnails removed"
}

clean_trash() {
    local b; b=$(dir_bytes "$DATA_DIR/Trash")
    add_total "$b"
    info "Trash: $(hsize "$b") (deleted for good, no undo)"
    (( APPLY && b > 0 )) || return 0
    confirm "Empty the Trash ($(hsize "$b"))?" || { info "skipped"; return 0; }
    if command -v ktrash6 >/dev/null; then
        ktrash6 --empty
    elif command -v gio >/dev/null; then
        gio trash --empty
    else
        empty_dir "$DATA_DIR/Trash/files" && empty_dir "$DATA_DIR/Trash/info"
    fi && ok "Trash emptied"
}

clean_flatpak() {
    command -v flatpak >/dev/null || { info "flatpak not installed"; return; }
    if (( ! APPLY )); then
        info "will run: flatpak uninstall --unused (it lists items and asks)"
        return
    fi
    local -a y=(); (( ASSUME_YES )) && y=(-y)
    flatpak uninstall --unused "${y[@]}" && ok "flatpak cleaned"
}
