"""Read the system once per scan (read-only). Scanners and rules share this."""
import configparser
import os
from dataclasses import dataclass, field

from .run import run, which
from .text import clean, parse_size

APPS_DIR = "/usr/share/applications"


@dataclass
class Pkg:
    name: str
    version: str = ""
    desc: str = ""
    url: str = ""
    size: int = -1
    explicit: bool = False
    required_by: tuple = ()
    optional_for: tuple = ()
    install_date: str = ""
    packager: str = ""
    licenses: str = ""
    groups: str = ""
    depends: tuple = ()
    foreign: bool = False
    desktop: list = field(default_factory=list)   # (path, {Name, Comment, NoDisplay})
    bins: list = field(default_factory=list)      # files in /usr/bin


@dataclass
class Flat:
    app_id: str
    name: str = ""
    desc: str = ""
    version: str = ""
    branch: str = ""
    origin: str = ""
    installation: str = ""      # system / user
    size: int = -1
    runtime: str = ""


@dataclass
class SystemInfo:
    pkgs: dict = field(default_factory=dict)        # name -> Pkg
    orphans: set = field(default_factory=set)
    optional_only: set = field(default_factory=set) # deps only optionally needed
    flats: list = field(default_factory=list)       # apps
    runtimes: list = field(default_factory=list)    # (ref, installation, size)
    has_pacman: bool = False
    has_flatpak: bool = False
    errors: list = field(default_factory=list)


def _split_list(v):
    v = v.strip()
    return () if v in ("", "None") else tuple(v.split())


def parse_qi(text):
    """Parse 'pacman -Qi' output (LC_ALL=C) into {name: Pkg}."""
    pkgs = {}
    for block in text.split("\n\n"):
        fields, last = {}, None
        for line in block.splitlines():
            if not line.strip():
                continue
            if line[:1] == " " and last:        # continuation line
                fields[last] += " " + line.strip()
                continue
            key, sep, val = line.partition(":")
            if not sep:
                continue
            last = key.strip()
            fields[last] = val.strip()
        name = fields.get("Name")
        if not name:
            continue
        pkgs[name] = Pkg(
            name=clean(name, 128),
            version=clean(fields.get("Version", ""), 80),
            desc=clean(fields.get("Description", ""), 500),
            url=clean(fields.get("URL", ""), 300),
            size=parse_size(fields.get("Installed Size", "")),
            explicit=fields.get("Install Reason", "").startswith("Explicitly"),
            required_by=_split_list(fields.get("Required By", "")),
            optional_for=_split_list(fields.get("Optional For", "")),
            install_date=clean(fields.get("Install Date", ""), 80),
            packager=clean(fields.get("Packager", ""), 120),
            licenses=clean(fields.get("Licenses", ""), 200),
            groups=clean(fields.get("Groups", ""), 200),
            depends=_split_list(fields.get("Depends On", "")),
        )
    return pkgs


def read_desktop(path):
    """Name, Comment, Categories, NoDisplay from a .desktop file; None if unreadable."""
    try:
        real = os.path.realpath(path)
        if not real.startswith("/usr/") or os.path.getsize(real) > 256_000:
            return None
        path = real
        cp = configparser.ConfigParser(interpolation=None, strict=False)
        cp.optionxform = str
        cp.read(path, encoding="utf-8")
        e = cp["Desktop Entry"]
    except (OSError, KeyError, configparser.Error, UnicodeDecodeError):
        return None
    return {
        "Name": clean(e.get("Name", ""), 120),
        "Comment": clean(e.get("Comment", ""), 300),
        "NoDisplay": e.get("NoDisplay", "").lower() == "true",
    }


def _flatpak_list(kind, cols, errors):
    r = run(["flatpak", "list", f"--{kind}", f"--columns={','.join(cols)}"], timeout=60)
    if not r.ok:
        errors.append(f"flatpak list --{kind} failed: " + clean(r.err, 200))
        return []
    rows = []
    for line in r.out.splitlines():
        parts = line.split("\t")
        if len(parts) == len(cols):
            rows.append(dict(zip(cols, (clean(p, 500) for p in parts))))
    return rows


def collect(progress=lambda msg: None):
    si = SystemInfo()
    si.has_pacman = which("pacman") is not None
    si.has_flatpak = which("flatpak") is not None

    if si.has_pacman:
        progress("Reading installed packages (pacman -Qi)…")
        r = run(["pacman", "-Qi"], timeout=120)
        if r.ok:
            si.pkgs = parse_qi(r.out)
            if not si.pkgs:
                si.errors.append("pacman -Qi gave no packages")
        else:
            si.errors.append("pacman -Qi failed: " + clean(r.err, 200))
        for name in run(["pacman", "-Qqm"]).out.split():
            if name in si.pkgs:
                si.pkgs[name].foreign = True
        si.orphans = set(run(["pacman", "-Qdtq"]).out.split())          # exit 1 when none: fine
        si.optional_only = set(run(["pacman", "-Qdttq"]).out.split()) - si.orphans

        progress("Reading package files (pacman -Ql)…")
        r = run(["pacman", "-Ql"], timeout=180)
        if not r.ok:
            si.errors.append("pacman -Ql failed (app type and menu names missing): " + clean(r.err, 200))
        for line in r.out.splitlines():
            name, _, path = line.partition(" ")
            p = si.pkgs.get(name)
            if p is None:
                continue
            if path.startswith(APPS_DIR + "/") and path.endswith(".desktop"):
                d = read_desktop(path)
                if d and not d["NoDisplay"]:
                    p.desktop.append((path, d))
            elif path.startswith("/usr/bin/") and not path.endswith("/"):
                p.bins.append(clean(path, 300))

    if si.has_flatpak:
        progress("Reading Flatpak apps…")
        for row in _flatpak_list("app", ["application", "name", "description", "version", "branch",
                                         "origin", "installation", "size", "runtime"], si.errors):
            si.flats.append(Flat(app_id=row["application"], name=row["name"], desc=row["description"],
                                 version=row["version"], branch=row["branch"], origin=row["origin"],
                                 installation=row["installation"], size=parse_size(row["size"]),
                                 runtime=row["runtime"]))
        for row in _flatpak_list("runtime", ["ref", "installation", "size"], si.errors):
            si.runtimes.append((row["ref"], row["installation"], parse_size(row["size"])))
    return si
