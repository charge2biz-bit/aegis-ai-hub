"""ビルドに関係しない変更だけなら重い CI を省く（標準ライブラリのみ）."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
from pathlib import PurePosixPath

CONTENT = {
    ".md",
    ".rst",
    ".txt",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".pdf",
    ".mp4",
    ".mp3",
}
SOURCE = {
    "src",
    "backend",
    "frontend",
    "packages",
    "tests",
    "kb_creator",
    "electron",
    "mobile",
    "subsystems",
    "public",
    "assets",
    "data",
    "templates",
    "config",
    "test_vault",
}
BUILD_NAMES = {
    "package.json",
    "package-lock.json",
    "pyproject.toml",
    "uv.lock",
    "Dockerfile",
    "CMakeLists.txt",
}
AGENT_DIRS = {".claude", ".agents", ".codex", ".vscode"}


def non_build(path: str) -> bool:
    """不明なパスや実行時設定は検査側に倒す。テスト素材もソースの一部として扱う。"""
    p = PurePosixPath(path)
    if p.is_absolute() or ".." in p.parts or not p.parts:
        return False
    if p.parts[0] == ".github" or p.name in BUILD_NAMES or p.name.startswith("requirements"):
        return False
    if p.parts[0] in SOURCE and (
        p.parts[0] == "tests" or p.name not in {"README.md", "CONTRIBUTING.md"}
    ):
        return False
    if p.parts[0] in AGENT_DIRS:
        return (
            p.suffix.lower() in {".md", ".rst", ".txt", ".json", ".yaml", ".yml", ".toml"}
            and "scripts" not in p.parts
        )
    return p.suffix.lower() in CONTENT or path in {
        "LICENSE",
        ".gitignore",
        ".gitattributes",
        ".editorconfig",
    }


def needs_build(paths: list[str], scope: str = "") -> bool:
    if scope:
        paths = [
            p
            for p in paths
            if p.startswith(scope + "/")
            or p
            in {
                ".github/workflows/ops-console.yml",
                ".github/scripts/ci_scope.py",
                ".github/scripts/test_ci_scope.py",
            }
        ]
    return any(not non_build(p) for p in paths)


def changed_paths(base: str, head: str, *, pull_request: bool) -> list[str] | None:
    # Why: 初回push・差分取得不能時は省略せず検査する。リネームは削除＋追加として旧パスも見る。
    if not re.fullmatch(r"[0-9a-fA-F]{40,64}", base) or set(base) == {"0"}:
        return None
    if not re.fullmatch(r"[0-9a-fA-F]{40,64}", head):
        return None
    revision = f"{base}...{head}" if pull_request else f"{base}..{head}"
    result = subprocess.run(
        ["git", "diff", "--name-only", "--no-renames", "-z", revision], capture_output=True
    )
    if result.returncode:
        print("差分を取得できないため検査を実行する")
        return None
    return [p for p in result.stdout.decode("utf-8", errors="surrogateescape").split("\0") if p]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", default="")
    args = parser.parse_args()
    event = os.environ.get("EVENT_NAME", "")
    paths = changed_paths(
        os.environ.get("BASE_SHA", ""),
        os.environ.get("HEAD_SHA", ""),
        pull_request=event == "pull_request",
    )
    run = event not in {"push", "pull_request"} or paths is None or needs_build(paths, args.scope)
    value = str(run).lower()
    print(f"build={value}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8", newline="\n") as output:
        output.write(f"build={value}\n")


if __name__ == "__main__":
    main()
