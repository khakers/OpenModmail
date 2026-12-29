import json
import os
import re
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

_COMMIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
_GITHUB_REPO = "khakers/OpenModmail"


def _clean_str(value: object) -> Optional[str]:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned or None


def _run_git(args: list[str], cwd: Path) -> Optional[str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


@dataclass(frozen=True)
class BuildInfo:
    version: str
    git_commit: Optional[str] = None
    git_ref: Optional[str] = None
    dirty: bool = False
    image_variant: Optional[str] = None

    @property
    def short_commit(self) -> Optional[str]:
        return self.git_commit[:7] if self.git_commit else None

    @property
    def commit_label(self) -> Optional[str]:
        if not self.short_commit:
            return None
        return f"{self.short_commit}-dirty" if self.dirty else self.short_commit

    @property
    def display_version(self) -> str:
        return f"{self.version} ({self.commit_label})" if self.commit_label else self.version

    @property
    def commit_url(self) -> Optional[str]:
        if self.git_commit and _COMMIT_SHA_RE.fullmatch(self.git_commit):
            return f"https://github.com/{_GITHUB_REPO}/commit/{self.git_commit}"
        return None


def _load_baked_build_info(repo_root: Path) -> dict[str, object]:
    build_info_path = repo_root / "build_info.json"
    if not build_info_path.is_file():
        return {}
    try:
        data = json.loads(build_info_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _load_pyproject_version(repo_root: Path) -> Optional[str]:
    pyproject_path = repo_root / "pyproject.toml"
    if not pyproject_path.is_file():
        return None
    try:
        with pyproject_path.open("rb") as fp:
            data = tomllib.load(fp)
    except (OSError, tomllib.TOMLDecodeError):
        return None
    project = data.get("project")
    if not isinstance(project, dict):
        return None
    return _clean_str(project.get("version"))


def load_build_info(root: Optional[Path] = None) -> BuildInfo:
    repo_root = root or Path(__file__).resolve().parent.parent
    baked = _load_baked_build_info(repo_root)

    version = _load_pyproject_version(repo_root) or _clean_str(baked.get("version")) or "0.0.0-unknown"

    git_commit = _clean_str(baked.get("git_commit")) or _clean_str(
        os.environ.get("OPENMODMAIL_GIT_COMMIT") or os.environ.get("GIT_COMMIT")
    )
    dirty = False
    if git_commit is None:
        git_commit = _run_git(["rev-parse", "HEAD"], repo_root)
        if git_commit is not None:
            status = _run_git(["status", "--porcelain"], repo_root)
            dirty = bool(status)

    git_ref = (
        _clean_str(baked.get("git_ref"))
        or _clean_str(os.environ.get("OPENMODMAIL_GIT_REF") or os.environ.get("GIT_REF"))
        or _run_git(["symbolic-ref", "--short", "HEAD"], repo_root)
        or _run_git(["describe", "--tags", "--exact-match"], repo_root)
    )

    image_variant = _clean_str(baked.get("image_variant")) or _clean_str(
        os.environ.get("OPENMODMAIL_IMAGE_VARIANT")
    )

    return BuildInfo(
        version=version,
        git_commit=git_commit,
        git_ref=git_ref,
        dirty=dirty,
        image_variant=image_variant,
    )


BUILD_INFO = load_build_info()
__version__ = BUILD_INFO.version
