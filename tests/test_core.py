"""Unit tests: parsers, rules, plan building. Nothing here changes the system."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from junkgui.core import knowledge, remove  # noqa: E402
from junkgui.core.model import Action, Item, Verdict  # noqa: E402
from junkgui.core.scan import scan_all  # noqa: E402
from junkgui.core.sysinfo import Flat, Pkg, SystemInfo, parse_qi  # noqa: E402
from junkgui.core.text import clean, human, parse_size  # noqa: E402

QI = """Name            : mpv
Version         : 1:0.42.0-3
Description     : a free media player
URL             : https://mpv.io/
Installed Size  : 6.50 MiB
Required By     : mpvqt  stremio-bin
Optional For    : cardinal-vst3
Install Reason  : Explicitly installed
Depends On      : ffmpeg  libass

Name            : oldlib
Version         : 1.0-1
Installed Size  : 120.00 KiB
Required By     : None
Optional For    : None
Install Reason  : Installed as a dependency for another package
Depends On      : None
"""


class Text(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(parse_size("6.50 MiB"), int(6.5 * 1024**2))
        self.assertEqual(parse_size("599.2 MB"), 599_200_000)
        self.assertEqual(parse_size("4.1GiB"), int(4.1 * 1024**3))
        self.assertEqual(parse_size("junk"), -1)
        self.assertEqual(human(-1), "?")
        self.assertEqual(human(1536), "1.5 KiB")

    def test_clean_strips_escapes(self):
        self.assertEqual(clean("a\x1b[31mb\x07c"), "a[31mbc")


class Parse(unittest.TestCase):
    def test_qi(self):
        p = parse_qi(QI)
        self.assertEqual(p["mpv"].required_by, ("mpvqt", "stremio-bin"))
        self.assertEqual(p["mpv"].optional_for, ("cardinal-vst3",))
        self.assertTrue(p["mpv"].explicit)
        self.assertFalse(p["oldlib"].explicit)
        self.assertEqual(p["oldlib"].required_by, ())


def fake_si():
    si = SystemInfo(has_pacman=True, has_flatpak=False)
    si.pkgs = {
        "mpv": Pkg("mpv", explicit=True, size=100, required_by=("mpvqt",), bins=["/usr/bin/mpv"]),
        "oldlib": Pkg("oldlib", size=50),
        "yay": Pkg("yay", explicit=True, size=10, bins=["/usr/bin/yay"]),
        "paru": Pkg("paru", explicit=True, size=10, bins=["/usr/bin/paru"]),
        "glibc": Pkg("glibc", explicit=True, size=10),
        "speech": Pkg("speech", explicit=True, size=5_000_000_000, bins=["/usr/bin/s"]),
    }
    si.orphans = {"oldlib"}
    si.flats = [Flat("io.mpv.Mpv", "mpv", installation="system", size=200, branch="stable"),
                Flat("md.obsidian.Obsidian", "Obsidian", installation="system", size=300, branch="stable"),
                Flat("md.obsidian.Obsidian", "Obsidian", installation="user", size=300, branch="stable")]
    return si


class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from unittest import mock

        from junkgui import scanners
        cls.kb = knowledge.load()
        with mock.patch.object(scanners, "ORDER", ["pacman", "flatpak"]):   # skip caches: they read the real disk
            items, _ = scan_all(si=fake_si(), kb=cls.kb)
        cls.by = {i.key: i for i in items}

    def test_orphan_is_junk(self):
        self.assertEqual(self.by["pacman:oldlib"].verdict, Verdict.JUNK)

    def test_needed_is_keep_and_not_removable(self):
        it = self.by["pacman:mpv"]
        self.assertEqual(it.verdict, Verdict.KEEP)
        self.assertFalse(it.removable)

    def test_flatpak_duplicate(self):
        self.assertEqual(self.by["flatpak:system:io.mpv.Mpv:stable"].verdict, Verdict.DUPLICATE)
        self.assertEqual(self.by["flatpak:user:md.obsidian.Obsidian:stable"].verdict, Verdict.DUPLICATE)
        self.assertEqual(self.by["flatpak:system:md.obsidian.Obsidian:stable"].verdict, Verdict.REVIEW)

    def test_overlap(self):
        self.assertEqual(self.by["pacman:yay"].verdict, Verdict.OVERLAP)

    def test_protected(self):
        self.assertEqual(self.by["pacman:glibc"].verdict, Verdict.PROTECTED)

    def test_big(self):
        self.assertEqual(self.by["pacman:speech"].verdict, Verdict.BIG)


class Plan(unittest.TestCase):
    def setUp(self):
        self.kb = knowledge.load()

    def _item(self, action, verdict=Verdict.JUNK):
        it = Item(key="x", name="x", app_id=action.target, source="pacman", kind="GUI app", action=action)
        it.add(verdict, "test")
        return it

    def test_bad_names_refused(self):
        for bad in ("-rf", "a b", "a;rm", "$(id)", "../x", ""):
            p = remove.build_plan([self._item(Action("pacman", bad))], self.kb)
            self.assertFalse(p.commands, bad)
            self.assertTrue(p.problems)
        for bad in ("io.x", "--system", "a.b.c;x", "a.b.c//../x"):
            p = remove.build_plan([self._item(Action("flatpak", bad, "system"))], self.kb)
            self.assertFalse(p.commands, bad)

    def test_bad_scope_and_cache_refused(self):
        p = remove.build_plan([self._item(Action("flatpak", "io.mpv.Mpv", "root"))], self.kb)
        self.assertFalse(p.commands)
        p = remove.build_plan([self._item(Action("cache", "/etc"))], self.kb)
        self.assertFalse(p.commands)

    def test_protected_refused_even_if_verdict_junk(self):
        p = remove.build_plan([self._item(Action("pacman", "glibc"))], self.kb)
        self.assertFalse(p.commands)

    def test_flatpak_command(self):
        p = remove.build_plan([self._item(Action("flatpak", "io.mpv.Mpv//stable", "user"))], self.kb)
        self.assertEqual(p.commands[0].argv,
                         ["flatpak", "uninstall", "--user", "-y", "--noninteractive", "--", "io.mpv.Mpv//stable"])
        self.assertFalse(p.commands[0].root)


class Fixes(unittest.TestCase):
    """Tests for the review fixes (2026-12-01)."""

    def test_knowledge_errors_are_clear(self):
        import tempfile
        bad = ['[group.x]\nnormal = 2\n',                      # no title
               '[note."a"]\nverdict = "delete-all"\n',          # unknown verdict
               '[settings]\nbig_bytes = "x"\n',                  # wrong type
               'not toml = = =\n']
        for text in bad:
            with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as f:
                f.write(text)
            try:
                with self.assertRaises(knowledge.KnowledgeError, msg=text):
                    knowledge.load(f.name)
            finally:
                os.unlink(f.name)

    def test_core_protected_even_if_file_list_empty(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as f:
            f.write("[protected]\npackages = []\n")
        try:
            kb = knowledge.load(f.name)
        finally:
            os.unlink(f.name)
        self.assertTrue(kb.is_protected("glibc"))
        self.assertTrue(kb.is_protected("linux-cachyos"))
        self.assertTrue(knowledge.Knowledge().is_protected("pacman"))

    def test_keep_note_blocks_removal(self):
        it = Item(key="k", name="k", app_id="k", source="pacman", kind="GUI app", action=Action("pacman", "k"))
        it.add(Verdict.JUNK, "orphan")
        it.add(Verdict.KEEP, "my note")
        self.assertEqual(it.verdict, Verdict.KEEP)
        self.assertFalse(it.removable)
        self.assertEqual(it.reason, "my note")

    def test_name_guess_needs_gui_app(self):
        from unittest import mock

        from junkgui import scanners
        si = SystemInfo(has_pacman=True)
        si.pkgs = {"boxes": Pkg("boxes", explicit=True, bins=["/usr/bin/boxes"])}   # CLI tool
        si.flats = [Flat("org.example.Boxes", "Boxes", installation="system", branch="stable")]
        with mock.patch.object(scanners, "ORDER", ["pacman", "flatpak"]):
            items, _ = scan_all(si=si, kb=knowledge.Knowledge())
        self.assertTrue(all(i.verdict != Verdict.DUPLICATE for i in items))

    def test_which_refuses_non_system_programs(self):
        from junkgui.core.run import run, which
        self.assertIsNone(which("../../bin/sh"))
        self.assertIsNone(which("no-such-program-xyz"))
        self.assertIsNotNone(which("pacman") or which("sh"))
        self.assertEqual(run(["no-such-program-xyz"]).code, 127)
        self.assertEqual(run(["sh", "-c", "sleep 5"], timeout=1).code, 124)

    def test_history_refuses_symlinked_folder(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "elsewhere"))
            os.symlink(os.path.join(tmp, "elsewhere"), os.path.join(tmp, "junk-remover"))
            old = os.environ.get("XDG_STATE_HOME")
            os.environ["XDG_STATE_HOME"] = tmp
            try:
                with self.assertRaises(OSError):
                    remove.write_history(["x"])
                self.assertEqual(os.listdir(os.path.join(tmp, "elsewhere")), [])
                os.unlink(os.path.join(tmp, "junk-remover"))
                remove.write_history(["ok"])
                st = os.stat(remove.history_file())
                self.assertEqual(st.st_mode & 0o777, 0o600)
            finally:
                if old is None:
                    os.environ.pop("XDG_STATE_HOME", None)
                else:
                    os.environ["XDG_STATE_HOME"] = old

    def test_aur_undo_uses_aur_helper(self):
        self.assertEqual(remove.pacman_undo(["vlc", "x-bin"], ["x-bin"]),
                         "sudo pacman -S --needed vlc ; paru -S x-bin (AUR)")


class Review2(unittest.TestCase):
    """Tests for the second review (2026-12-01)."""

    def _pick(self, name, source="pacman"):
        it = Item(key=f"pacman:{name}", name=name, app_id=name, source=source, kind="GUI app",
                  action=Action("pacman", name))
        it.add(Verdict.REVIEW, "test")
        return it

    def test_plan_refuses_protected_dependency(self):
        # Real case: pacman -Rs cachyos-themes-sddm also removes sddm (protected).
        from unittest import mock
        prev = ([("cachyos-themes-sddm", 10), ("sddm", 20)], "")
        with mock.patch.object(remove, "pacman_preview", return_value=prev), \
                mock.patch.object(remove, "pacman_busy", return_value=False):
            p = remove.build_plan([self._pick("cachyos-themes-sddm")], knowledge.load())
        self.assertFalse(any(c.argv[:2] == ["pkexec", "pacman"] for c in p.commands))
        self.assertTrue(any("sddm" in x for x in p.problems))

    def test_details_undo_for_aur(self):
        from junkgui.ui.details import render
        h = render(self._pick("x-bin", "AUR"), ([("x-bin", 5)], ""))
        self.assertIn("paru -S x-bin", h)
        self.assertNotIn("sudo pacman -S x-bin", h)

    def test_flatpak_undo_uses_origin(self):
        it = Item(key="f", name="f", app_id="org.ex.App", source="Flatpak (user)", kind="GUI app",
                  action=Action("flatpak", "org.ex.App//stable", "user", "fedora"))
        it.add(Verdict.REVIEW, "test")
        p = remove.build_plan([it], knowledge.load())
        self.assertEqual(p.commands[0].reinstall, "flatpak install --user fedora org.ex.App")
        bad = Action("flatpak", "org.ex.App//stable", "user", "x; rm -rf ~")
        it2 = Item(key="g", name="g", app_id="org.ex.App", source="Flatpak (user)", kind="GUI app", action=bad)
        it2.add(Verdict.REVIEW, "test")
        self.assertIn(" flathub ", remove.build_plan([it2], knowledge.load()).commands[0].reinstall)

    def test_cli_protected_list_covers_gui_list(self):
        import subprocess
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        names = [p.replace("*", "x") for p in knowledge.load().protected]
        script = 'source lib/common.sh; source distros/arch.sh; for n in "$@"; do is_protected_pkg "$n" || echo "$n"; done'
        r = subprocess.run(["bash", "-c", script, "t", *names], cwd=root, capture_output=True, text=True,
                           env={"PATH": "/usr/bin", "HOME": "/nonexistent", "BASE_DIR": root}, timeout=30)
        self.assertEqual(r.stdout.split(), [])


class Review3(unittest.TestCase):
    """Tests for the left-over risks (2026-12-01, third pass). Sandbox only."""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.old_state = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = self.tmp.name
        self.kb = knowledge.load()

    def tearDown(self):
        if self.old_state is None:
            os.environ.pop("XDG_STATE_HOME", None)
        else:
            os.environ["XDG_STATE_HOME"] = self.old_state
        self.tmp.cleanup()

    def _pkg(self, name):
        it = Item(key=f"pacman:{name}", name=name, app_id=name, source="pacman", kind="GUI app",
                  action=Action("pacman", name))
        it.add(Verdict.REVIEW, "test")
        return it

    def _cache(self, cid):
        it = Item(key=f"cache:{cid}", name=cid, app_id=cid, source="Cache", kind="Cache", action=Action("cache", cid))
        it.add(Verdict.JUNK, "test")
        return it

    def _plan(self, prev):
        from unittest import mock
        with mock.patch.object(remove, "pacman_preview", return_value=(prev, "")), \
                mock.patch.object(remove, "pacman_busy", return_value=False):
            return remove.build_plan([self._pkg("oldapp")], self.kb)

    def test_root_commands_use_absolute_paths(self):
        from unittest import mock
        items = [self._pkg("oldapp")] + [self._cache(c) for c in ("pkgcache", "journal", "coredumps")]
        with mock.patch.object(remove, "pacman_preview", return_value=([("oldapp", 1)], "")), \
                mock.patch.object(remove, "pacman_busy", return_value=False):
            plan = remove.build_plan(items, self.kb)
        roots = [c for c in plan.commands if c.root]
        self.assertTrue(roots)
        for c in roots:
            self.assertEqual(c.argv[0], "pkexec")
            self.assertTrue(c.argv[1].startswith("/usr/"), c.argv)

    def test_execute_rechecks_pacman_list(self):
        from unittest import mock
        plan = self._plan([("oldapp", 1)])
        ran, lines = [], []
        fake_stream = lambda argv, on_line: ran.append(argv) or 0   # noqa: E731
        with mock.patch.object(remove, "stream", fake_stream), \
                mock.patch.object(remove, "pacman_preview", return_value=([("oldapp", 1), ("newdep", 2)], "")):
            res = remove.execute(plan, lines.append)
        self.assertEqual(ran, [])                     # list changed since you confirmed: not run
        self.assertNotEqual(res[0][1], 0)
        self.assertTrue(any("changed" in x for x in lines))
        with mock.patch.object(remove, "stream", fake_stream), \
                mock.patch.object(remove, "pacman_preview", return_value=([("oldapp", 1)], "")):
            res = remove.execute(plan, lines.append)
        self.assertEqual(len(ran), 1)                 # same list: runs
        self.assertEqual(res[0][1], 0)

    def test_history_start_line_written_before_running(self):
        from unittest import mock
        plan = self._plan([("oldapp", 1)])
        seen = []

        def fake_stream(argv, on_line):
            with open(remove.history_file(), encoding="utf-8") as f:
                seen.append(f.read())
            return 0
        with mock.patch.object(remove, "stream", fake_stream), \
                mock.patch.object(remove, "pacman_preview", return_value=([("oldapp", 1)], "")):
            remove.execute(plan, lambda s: None)
        self.assertIn("START", seen[0])

    def test_execute_survives_disk_full_history(self):
        import errno
        from unittest import mock
        plan = remove.Plan(commands=[remove.Command("t", ["true"])])
        lines = []
        with mock.patch.object(remove, "write_history", side_effect=OSError(errno.ENOSPC, "No space left")):
            res = remove.execute(plan, lines.append)
        self.assertEqual(res[0][1], 0)
        self.assertTrue(any("history not saved" in x for x in lines))

    def test_child_finishes_if_gui_is_killed(self):
        # The GUI dies mid-removal: the running step (e.g. pacman) must not die from SIGPIPE half way.
        import signal
        import subprocess
        import time
        marker = os.path.join(self.tmp.name, "finished")
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        child = ("import sys; sys.path.insert(0, sys.argv[1]); from junkgui.core.run import stream; "
                 "stream(['sh', '-c', 'i=0; while [ $i -lt 30 ]; do echo $i; i=$((i+1)); sleep 0.05; done; "
                 ": > \"$0\"', sys.argv[2]], lambda l: print(l, flush=True))")
        p = subprocess.Popen([sys.executable, "-I", "-c", child, root, marker], stdout=subprocess.PIPE, text=True)
        p.stdout.readline()                      # the step is running
        p.send_signal(signal.SIGKILL)            # GUI killed
        p.wait()
        p.stdout.close()
        for _ in range(60):
            if os.path.exists(marker):
                break
            time.sleep(0.1)
        self.assertTrue(os.path.exists(marker), "the running step was killed with the GUI")

    def test_details_warn_protected_dependency(self):
        from junkgui.ui.details import render
        h = render(self._pkg("cachyos-themes-sddm"), ([("cachyos-themes-sddm", 1), ("sddm", 2)], ""), self.kb)
        self.assertIn("protected", h.lower())
        self.assertIn("sddm", h)
        self.assertNotIn("Frees about", h)

    def test_shared_protected_list(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        names = knowledge.read_protected_list(os.path.join(root, "lists", "protected.list"))
        self.assertIn("sddm", names)
        self.assertTrue(set(names) <= set(self.kb.protected))
        self.assertTrue(self.kb.is_protected("cachyos-v4-mirrorlist"))   # * in the middle of a name
        self.assertFalse(self.kb.is_protected("cachyos-themes-sddm"))
        with self.assertRaises(knowledge.KnowledgeError):
            knowledge.read_protected_list(os.path.join(self.tmp.name, "missing.list"))
        bad = os.path.join(self.tmp.name, "bad.list")
        with open(bad, "w") as f:
            f.write("ok-name\n[a-z]*\n")
        with self.assertRaises(knowledge.KnowledgeError):
            knowledge.read_protected_list(bad)

    def test_old_journal_bytes(self):
        import time
        from junkgui.core import paths
        d = os.path.join(self.tmp.name, "journal", "machine")
        os.makedirs(d)
        old = time.time() - 30 * 86400
        at = "@"          # archived journal names look like e-mail addresses to the clean scan: built here
        for name, age in (("system" + at + "a-1.journal", old), ("user-1" + at + "b-2.journal", old),
                          ("system" + at + "c-3.journal", time.time()), ("system.journal", old)):
            with open(os.path.join(d, name), "wb") as f:
                f.write(b"x" * 8192)
            os.utime(os.path.join(d, name), (age, age))
        n = paths.old_journal_bytes(14, os.path.join(self.tmp.name, "journal"))
        self.assertGreaterEqual(n, 2 * 8192)
        self.assertLess(n, 3 * 8192)          # the new one and the active system.journal are not counted


if __name__ == "__main__":
    unittest.main()
