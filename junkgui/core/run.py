"""Run outside programs safely.

- argv list only, never a shell string (no shell injection)
- fixed PATH, program must resolve to a system folder (no PATH hijack)
- small, known environment; LC_ALL=C so output is parseable
- timeout on every read-only call
"""
import os
import shutil
import subprocess
from dataclasses import dataclass

SAFE_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin"
_SAFE_DIRS = tuple(SAFE_PATH.split(":"))
# Only these are passed on: needed for flatpak --user, pkexec agent and desktop trash.
_PASS_ENV = ("HOME", "USER", "LOGNAME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
             "DISPLAY", "WAYLAND_DISPLAY", "XDG_DATA_HOME", "XDG_CACHE_HOME",
             "XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE")


@dataclass
class Result:
    code: int
    out: str
    err: str

    @property
    def ok(self):
        return self.code == 0


def safe_env():
    env = {k: os.environ[k] for k in _PASS_ENV if k in os.environ}
    env["PATH"] = SAFE_PATH
    env["LC_ALL"] = "C"
    return env


def which(prog):
    """Absolute path of a system program, or None. Never from the user's PATH."""
    path = shutil.which(prog, path=SAFE_PATH)
    if not path:
        return None
    real = os.path.realpath(path)
    if not real.startswith(tuple(d + "/" for d in _SAFE_DIRS)) and not real.startswith("/usr/lib/"):
        return None
    try:
        st = os.stat(real)
    except OSError:
        return None
    if st.st_uid != 0 or st.st_mode & 0o022:      # must be root-owned, not group/world writable
        return None
    return path


def resolve(argv):
    if not argv or not isinstance(argv, (list, tuple)):
        raise ValueError("argv must be a non-empty list")
    if any(not isinstance(a, str) or "\x00" in a for a in argv):
        raise ValueError("bad argument")
    exe = which(argv[0])
    if not exe:
        raise FileNotFoundError(argv[0])
    return [exe, *argv[1:]]


def run(argv, timeout=60):
    """Run a read-only command and return its output. Never raises for a non-zero exit."""
    try:
        full = resolve(argv)
    except (FileNotFoundError, ValueError) as e:
        return Result(127, "", f"not found: {e}")
    try:
        p = subprocess.run(full, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           errors="replace", timeout=timeout, env=safe_env(), shell=False)
        return Result(p.returncode, p.stdout, p.stderr)
    except subprocess.TimeoutExpired:
        return Result(124, "", "timed out")
    except OSError as e:
        return Result(126, "", str(e))


def stream(argv, on_line):
    """Run a (changing) command, send every output line to on_line. Returns exit code.
    No timeout: a password prompt or a long removal may take time.
    restore_signals=False: the child keeps Python's "ignore SIGPIPE", so if the GUI is killed
    mid-step, pacman gets a write error instead of dying half way through a transaction."""
    full = resolve(argv)
    with subprocess.Popen(full, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace",
                          env=safe_env(), shell=False, bufsize=1, restore_signals=False) as p:
        for line in p.stdout:
            on_line(line.rstrip("\n"))
        return p.wait()
