"""Security helpers of server.py (plan Golden Rule 4, Stage 3 Item 1)."""
import os
import tempfile
import unittest
from pathlib import Path

import _fixture as F

import server


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.root = self.repo / "playground/_output"
        F.write(self.root / "x/full/a.png", F.PNG_1x1, binary=True)
        F.write(self.repo / "secret.txt", "no")
        self.roots = [self.root]

    def tearDown(self):
        self.tmp.cleanup()

    def test_file_guard(self):
        ok = server.resolve_file("playground/_output/x/full/a.png", self.repo, self.roots)
        self.assertEqual(ok, (self.root / "x/full/a.png").resolve())
        for bad in ("playground/_output/../../secret.txt", "..\\..\\Windows\\win.ini", r"C:\Windows\win.ini",
                    "playground%2F_output%2F..%2F..%2Fsecret.txt", "secret.txt", ""):
            self.assertIsNone(server.resolve_file(bad, self.repo, self.roots), bad)

    @unittest.skipUnless(hasattr(os, "symlink"), "no symlink support")
    def test_symlink_out_of_root(self):
        link = self.root / "x" / "link.txt"
        try:
            os.symlink(self.repo / "secret.txt", link)
        except OSError:
            self.skipTest("symlinks need privileges on this machine")
        self.assertIsNone(server.resolve_file("playground/_output/x/link.txt", self.repo, self.roots))

    def test_post_checks(self):
        origin = "http://127.0.0.1:8130"
        self.assertFalse(server.post_allowed({}, origin)[0])
        self.assertFalse(server.post_allowed({"X-NOSP-Viewer": "1", "Origin": "http://evil.example"}, origin)[0])
        self.assertTrue(server.post_allowed({"X-NOSP-Viewer": "1"}, origin)[0])
        self.assertTrue(server.post_allowed({"X-NOSP-Viewer": "1", "Origin": origin}, origin)[0])

    def test_stdlib_only(self):
        import ast
        import sys
        local = {"decisions", "interpret", "jobs", "sources", "server"}
        if hasattr(sys, "stdlib_module_names"):
            stdlib = set(sys.stdlib_module_names)
        else:
            # Python < 3.10 (CTest's interpreter is 3.9): a module is stdlib when it is
            # built in or lives under the stdlib directory, outside site-packages.
            import importlib.util
            import sysconfig
            stdlib_dir = Path(sysconfig.get_paths()["stdlib"]).resolve()

            class _Stdlib:
                def __contains__(self, top):
                    if top in sys.builtin_module_names:
                        return True
                    spec = importlib.util.find_spec(top)
                    if spec is None or spec.origin is None:
                        return False
                    if spec.origin in ("built-in", "frozen"):
                        return True
                    origin = Path(spec.origin).resolve()
                    return stdlib_dir in origin.parents and "site-packages" not in origin.parts
            stdlib = _Stdlib()
        for py in F.VIEWER.rglob("*.py"):
            tree = ast.parse(py.read_text(encoding="utf-8"))
            for n in ast.walk(tree):
                names = ([a.name for a in n.names] if isinstance(n, ast.Import) else
                         [n.module] if isinstance(n, ast.ImportFrom) and n.module and n.level == 0 else [])
                for name in names:
                    top = name.split(".")[0]
                    self.assertTrue(top in stdlib or top in local, f"{py.name} imports {name}")


if __name__ == "__main__":
    unittest.main()
