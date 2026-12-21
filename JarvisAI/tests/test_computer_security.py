"""Security tests for plugins/computer + sunday.computer_use."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sunday.computer_use import FileService, GitTool, ScopeConfig, ScopeError
from sunday.computer_use.web import fetch_url, validate_public_url


class ScopeSecurityTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "docs"
        self.root.mkdir()
        self.outside = Path(self._tmp.name) / "outside"
        self.outside.mkdir()
        (self.outside / "secret.txt").write_text("x", encoding="utf-8")
        self.scope = ScopeConfig([self.root])

    def tearDown(self):
        self._tmp.cleanup()

    def assertDenied(self, path):
        with self.assertRaises((ScopeError, ValueError, PermissionError)):
            self.scope.check(path)

    def test_traversal_variants_denied(self):
        for path in ("../outside/secret.txt", "..\\outside\\secret.txt",
                     "sub/../../outside/secret.txt",
                     "sub\\..\\..\\outside\\secret.txt",
                     "../docs/../outside/secret.txt"):
            self.assertDenied(path)

    def test_absolute_outside_denied(self):
        self.assertDenied(str(self.outside / "secret.txt"))
        self.assertDenied("/etc/passwd")
        self.assertDenied("C:\\Windows\\System32\\config\\SAM")

    def test_symlink_escape_denied(self):
        link = self.root / "escape"
        try:
            link.symlink_to(self.outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        self.assertDenied("escape/secret.txt")

    def test_windows_tricks_denied(self):
        for path in ("\\\\server\\share\\file.txt", "//server/share/file.txt",
                     "file.txt:stream", "file.txt:$DATA", "note.txt.",
                     "note.txt ", "CON", "con.txt", "NUL", "COM1", "lpt9.txt",
                     "DOCUME~1/file.txt", "C:relative.txt"):
            self.assertDenied(path)

    def test_credential_files_denied_case_insensitive(self):
        for path in (".env", ".ENV", ".env.local", ".ssh/id_rsa", ".SSH/ID_RSA",
                     "id_rsa", "id_ed25519.pub", ".aws/credentials",
                     "credentials.json", "vault.kdbx", "VAULT.KDBX",
                     "Login Data", "Cookies", "Web Data", "logins.json",
                     "key4.db", "cert9.db", ".git-credentials", "auth.json",
                     "server.pem", "private.key", "my_secret.txt"):
            self.assertDenied(path)

    def test_normal_file_allowed(self):
        target = self.scope.check("notes/todo.txt")
        self.assertTrue(str(target).startswith(str(self.root.resolve())))


class WriteApprovalTests(unittest.TestCase):
    def test_file_service_writes_denied_without_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = FileService(ScopeConfig([tmp]))  # no approval callback
            with self.assertRaises(PermissionError):
                service.create_file("a.txt", "hi")
            self.assertFalse((Path(tmp) / "a.txt").exists())

    def test_plugin_write_without_token_does_not_execute(self):
        # Registry-level proof lives in test_registry_approvals; here the
        # manifest risk must stay confirm so the gate applies.
        import json
        manifest = json.loads((Path(__file__).resolve().parents[1] / "plugins"
                               / "computer" / "plugin.json").read_text("utf-8"))
        risks = {t["name"]: t["risk"] for t in manifest["tools"]}
        self.assertEqual(risks["create_scoped_file"], "confirm")
        self.assertEqual(risks["edit_scoped_file"], "confirm")


class WebSecurityTests(unittest.TestCase):
    def assertUrlDenied(self, url, resolver=None):
        with self.assertRaises(ValueError):
            validate_public_url(url, resolver or (lambda host: ["93.184.216.34"]))

    def test_ssrf_targets_denied(self):
        for url in ("http://localhost/admin", "http://localhost:11434/api",
                    "http://127.0.0.1/", "http://127.1/", "https://[::1]/",
                    "http://169.254.169.254/latest/meta-data/",
                    "http://10.0.0.5/", "http://172.16.0.1/", "http://192.168.1.1/",
                    "http://0.0.0.0/", "http://2130706433/", "http://0x7f000001/",
                    "http://metadata.google.internal/",
                    "ftp://example.com/", "file:///etc/passwd",
                    "http://user:pass@example.com/"):
            self.assertUrlDenied(url)

    def test_dns_rebinding_to_private_denied(self):
        self.assertUrlDenied("http://evil.example.com/",
                             resolver=lambda host: ["10.1.2.3"])

    def test_redirect_into_private_denied(self):
        class FakeResponse:
            url = "http://127.0.0.1/admin"
            status = 200
            headers = {"Content-Type": "text/plain"}

            def read(self, n=-1):
                return b"secret"

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        with self.assertRaises(ValueError):
            fetch_url("http://example.com/",
                      opener=lambda req, timeout=None: FakeResponse(),
                      resolver=lambda host: ["93.184.216.34"])


class GitSecurityTests(unittest.TestCase):
    def test_git_uses_arg_list_no_shell(self):
        import inspect
        from sunday.computer_use import devtools
        source = inspect.getsource(devtools)
        self.assertNotIn("shell=True", source)
        self.assertIn("shell=False", source)

    def test_git_cannot_run_arbitrary_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            tool = GitTool(tmp, ScopeConfig([tmp]))
            for name in ("run", "exec", "shell", "command"):
                self.assertFalse(hasattr(tool, name), name)
            with patch("sunday.computer_use.devtools.subprocess.run") as run, \
                    patch("sunday.computer_use.devtools.shutil.which",
                          return_value="git"):
                run.return_value.returncode = 0
                run.return_value.stdout = ""
                run.return_value.stderr = ""
                tool.recent_log(count=9999)
                args, kwargs = run.call_args
                self.assertIsInstance(args[0], list)
                self.assertFalse(kwargs.get("shell"))
                self.assertIn("-n", args[0])
                self.assertNotIn("9999", args[0])  # clamped

    def test_git_commit_requires_approval_and_explicit_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            tool = GitTool(tmp, ScopeConfig([tmp]))  # no approval
            with self.assertRaises(PermissionError):
                tool.commit("msg", ["a.txt"])
            with self.assertRaises(ValueError):
                tool.commit("msg", [])


if __name__ == "__main__":
    unittest.main()
