"""変更種別・混在・改名・差分取得失敗で CI の実行判断を確認する."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ci_scope


class ScopeTests(unittest.TestCase):
    def test_content_only(self) -> None:
        for path in [
            "README.md",
            "docs/guide.txt",
            "images/日本語.png",
            ".claude/settings.json",
            ".vscode/settings.json",
        ]:
            with self.subTest(path=path):
                self.assertFalse(ci_scope.needs_build([path]))

    def test_code_build_config_and_runtime_config(self) -> None:
        for path in [
            "backend/main.py",
            "tests/fixtures/input.txt",
            "src/logo.png",
            "package-lock.json",
            "requirements-ci.txt",
            "frontend/tsconfig.json",
            "pyproject.toml",
            ".github/workflows/ci.yml",
            "config/settings.yaml",
            ".claude/scripts/hook.ps1",
        ]:
            with self.subTest(path=path):
                self.assertTrue(ci_scope.needs_build([path]))

    def test_mixed_and_rename(self) -> None:
        for path in [
            "public/logo.png",
            "assets/icon.svg",
            "templates/article.md",
            "data/sample.txt",
        ]:
            self.assertTrue(ci_scope.needs_build([path]))
        self.assertTrue(ci_scope.needs_build(["docs/a.md", "backend/a.py"]))
        self.assertTrue(ci_scope.needs_build(["src/old.py", "docs/new.txt"]))
        self.assertFalse(ci_scope.needs_build([]))

    def test_ops_scope(self) -> None:
        scope = "subsystems/ops-console"
        self.assertFalse(ci_scope.needs_build(["backend/main.py", "README.md"], scope))
        self.assertTrue(ci_scope.needs_build([scope + "/frontend/package-lock.json"], scope))
        self.assertTrue(ci_scope.needs_build([".github/workflows/ops-console.yml"], scope))

    def test_diff_uses_old_and_new_paths(self) -> None:
        result = type("Result", (), {"returncode": 0, "stdout": b"src/old.py\0docs/new.txt\0"})()
        with patch.object(ci_scope.subprocess, "run", return_value=result) as run:
            self.assertEqual(
                ci_scope.changed_paths("a" * 40, "b" * 40, pull_request=True),
                ["src/old.py", "docs/new.txt"],
            )
            self.assertIn("--no-renames", run.call_args.args[0])
            self.assertIn("a" * 40 + "..." + "b" * 40, run.call_args.args[0])

    def test_unknown_base_runs(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "output"
            with patch.dict(
                ci_scope.os.environ,
                {
                    "EVENT_NAME": "push",
                    "BASE_SHA": "0" * 40,
                    "HEAD_SHA": "a" * 40,
                    "GITHUB_OUTPUT": str(output),
                },
            ):
                with patch("sys.argv", ["ci_scope.py"]):
                    ci_scope.main()
            self.assertEqual(output.read_text(), "build=true\n")

    def test_diff_failure_runs(self) -> None:
        result = type("Result", (), {"returncode": 128})()
        with patch.object(ci_scope.subprocess, "run", return_value=result):
            self.assertIsNone(ci_scope.changed_paths("a" * 40, "b" * 40, pull_request=False))

    def test_cli_content_skips_but_manual_runs(self) -> None:
        for event, expected in [("pull_request", "false"), ("workflow_dispatch", "true")]:
            with self.subTest(event=event), tempfile.TemporaryDirectory() as folder:
                output = Path(folder) / "output"
                with patch.dict(
                    ci_scope.os.environ, {"EVENT_NAME": event, "GITHUB_OUTPUT": str(output)}
                ):
                    with patch.object(ci_scope, "changed_paths", return_value=["docs/a.md"]):
                        with patch("sys.argv", ["ci_scope.py"]):
                            ci_scope.main()
                self.assertEqual(output.read_text(), f"build={expected}\n")


if __name__ == "__main__":
    unittest.main()
