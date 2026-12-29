#!/usr/bin/env python3
"""Stdlib-only release management helper for OpenModmail."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PYPROJECT = REPO_ROOT / "pyproject.toml"
DEFAULT_CHANGELOG = REPO_ROOT / "CHANGELOG.md"

_PRE_ORDER = {"alpha": 0, "beta": 1, "rc": 2}
_MANAGED_SEMVER_RE = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<pre_label>alpha|beta|rc)\.(?P<pre_num>0|[1-9]\d*))?$"
)
_FULL_SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
)
_PROJECT_SECTION_RE = re.compile(r"^\[project\]\s*(?:#.*)?$")
_TABLE_HEADER_RE = re.compile(r"^\[.+\]\s*(?:#.*)?$")
_PROJECT_VERSION_RE = re.compile(
    r'^(?P<prefix>\s*version\s*=\s*)(?P<quote>["\'])(?P<val>[^"\']*)(?P=quote)(?P<suffix>.*)$'
)
_UNRELEASED_HEADING_RE = re.compile(r"^#\s*\[UNRELEASED\]\s*$", re.IGNORECASE | re.MULTILINE)


class ReleaseError(ValueError):
    """Raised when a release operation cannot be safely completed."""


@dataclass(frozen=True)
class SemVer:
    major: int
    minor: int
    patch: int
    pre_label: Optional[str] = None
    pre_num: Optional[int] = None

    @property
    def is_prerelease(self) -> bool:
        return self.pre_label is not None

    def __str__(self) -> str:
        base = f"{self.major}.{self.minor}.{self.patch}"
        if self.pre_label is not None:
            return f"{base}-{self.pre_label}.{self.pre_num}"
        return base


def parse_managed_semver(version: str) -> SemVer:
    cleaned = version.strip().lstrip("vV")
    match = _MANAGED_SEMVER_RE.fullmatch(cleaned)
    if not match:
        raise ReleaseError(
            f"Unsupported version format '{version}'. Expected X.Y.Z or X.Y.Z-(alpha|beta|rc).N."
        )
    pre_label = match.group("pre_label")
    pre_num = int(match.group("pre_num")) if pre_label is not None else None
    return SemVer(
        major=int(match.group("major")),
        minor=int(match.group("minor")),
        patch=int(match.group("patch")),
        pre_label=pre_label,
        pre_num=pre_num,
    )


def validate_explicit_semver(version: str) -> str:
    cleaned = version.strip().lstrip("vV")
    if not _FULL_SEMVER_RE.fullmatch(cleaned):
        raise ReleaseError(f"Invalid SemVer version '{version}'.")
    return cleaned


def is_prerelease_version(version: str) -> bool:
    # SemVer build metadata (+...) can contain hyphens; inspect only before '+'.
    core_and_pre = version.strip().lstrip("vV").split("+", 1)[0]
    return "-" in core_and_pre


def compute_next_version(current: str, target: str, base: str = "patch") -> str:
    cleaned_target = target.strip()
    if cleaned_target in ("patch", "minor", "major"):
        cur = parse_managed_semver(current)
        if cur.is_prerelease:
            raise ReleaseError(
                f"Cannot bump '{cleaned_target}' from prerelease '{current}'. "
                "Use 'finalize' to release the stable version or pass an explicit version."
            )
        if cleaned_target == "patch":
            return str(SemVer(cur.major, cur.minor, cur.patch + 1))
        if cleaned_target == "minor":
            return str(SemVer(cur.major, cur.minor + 1, 0))
        return str(SemVer(cur.major + 1, 0, 0))

    if cleaned_target == "finalize":
        cur = parse_managed_semver(current)
        if not cur.is_prerelease:
            raise ReleaseError(f"Version '{current}' is already a stable release.")
        return str(SemVer(cur.major, cur.minor, cur.patch))

    if cleaned_target in _PRE_ORDER:
        cur = parse_managed_semver(current)
        if cur.is_prerelease:
            assert cur.pre_label is not None and cur.pre_num is not None
            if cleaned_target == cur.pre_label:
                return str(SemVer(cur.major, cur.minor, cur.patch, cleaned_target, cur.pre_num + 1))
            if _PRE_ORDER[cleaned_target] < _PRE_ORDER[cur.pre_label]:
                raise ReleaseError(
                    f"Cannot downgrade prerelease stage from '{cur.pre_label}' to '{cleaned_target}' "
                    f"(current: '{current}'). Pass an explicit version if intended."
                )
            return str(SemVer(cur.major, cur.minor, cur.patch, cleaned_target, 1))

        if base == "patch":
            return str(SemVer(cur.major, cur.minor, cur.patch + 1, cleaned_target, 1))
        if base == "minor":
            return str(SemVer(cur.major, cur.minor + 1, 0, cleaned_target, 1))
        if base == "major":
            return str(SemVer(cur.major + 1, 0, 0, cleaned_target, 1))
        raise ReleaseError(f"Invalid prerelease base '{base}'. Expected patch, minor, or major.")

    explicit = validate_explicit_semver(cleaned_target)
    if explicit == current.strip().lstrip("vV"):
        raise ReleaseError(f"Target version '{explicit}' matches the current version.")
    return explicit


def read_pyproject_version(pyproject_path: Path = DEFAULT_PYPROJECT) -> str:
    with pyproject_path.open("rb") as fp:
        data = tomllib.load(fp)
    version = data.get("project", {}).get("version")
    if not isinstance(version, str) or not version.strip():
        raise ReleaseError(f"Could not find non-empty [project].version in {pyproject_path}.")
    return version.strip()


def update_pyproject_version(pyproject_path: Path, next_version: str) -> None:
    content = pyproject_path.read_text(encoding="utf-8")
    lines = content.splitlines(keepends=True)
    in_project = False
    replaced = False

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if _PROJECT_SECTION_RE.match(stripped):
            in_project = True
            continue
        if in_project and _TABLE_HEADER_RE.match(stripped):
            in_project = False
            continue
        if in_project:
            match = _PROJECT_VERSION_RE.match(line.rstrip("\r\n"))
            if match:
                newline = line[len(line.rstrip("\r\n")) :]
                lines[idx] = f"{match.group('prefix')}\"{next_version}\"{match.group('suffix')}{newline}"
                replaced = True
                break

    if not replaced:
        raise ReleaseError(f"Could not locate version key inside [project] section of {pyproject_path}.")

    pyproject_path.write_text("".join(lines), encoding="utf-8")
    verified = read_pyproject_version(pyproject_path)
    if verified != next_version:
        raise ReleaseError(
            f"Verification failed after updating {pyproject_path}: expected '{next_version}', got '{verified}'."
        )


def _version_heading_pattern(version: str) -> re.Pattern[str]:
    clean = re.escape(version.strip().lstrip("vV"))
    return re.compile(
        rf"^#\s*(?:\[?\s*v?{clean}\s*\]?)(?:\s*(?:[-–—]\s*\d{{4}}-\d{{2}}-\d{{2}}|\(\d{{4}}-\d{{2}}-\d{{2}}\)))?\s*$",
        re.IGNORECASE | re.MULTILINE,
    )


def promote_changelog(changelog_path: Path, next_version: str, release_date: str) -> None:
    content = changelog_path.read_text(encoding="utf-8")
    if _version_heading_pattern(next_version).search(content):
        raise ReleaseError(f"CHANGELOG.md already contains a heading for v{next_version}.")

    match = _UNRELEASED_HEADING_RE.search(content)
    if not match:
        raise ReleaseError(f"Could not find '# [UNRELEASED]' heading in {changelog_path}.")

    replacement = f"# [UNRELEASED]\n\n# v{next_version} - {release_date}"
    updated = content[: match.start()] + replacement + content[match.end() :]
    changelog_path.write_text(updated, encoding="utf-8")


def extract_changelog_notes(changelog_path: Path, version: str) -> str:
    content = changelog_path.read_text(encoding="utf-8")
    match = _version_heading_pattern(version).search(content)
    if not match:
        return ""
    rest = content[match.end() :]
    next_heading = re.search(r"^#\s+", rest, re.MULTILINE)
    section = rest[: next_heading.start()] if next_heading else rest
    return section.strip()


def _run_git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def _ensure_git_clean_and_tag_absent(repo_root: Path, tag: str) -> None:
    status = _run_git(["status", "--porcelain"], repo_root)
    if status.returncode != 0:
        raise ReleaseError(f"git status failed: {status.stderr.strip()}")
    if status.stdout.strip():
        raise ReleaseError("Working tree is not clean. Commit or stash changes before cutting a release.")

    tag_check = _run_git(["rev-parse", "-q", "--verify", f"refs/tags/{tag}"], repo_root)
    if tag_check.returncode == 0:
        raise ReleaseError(f"Tag '{tag}' already exists.")


def _default_date() -> str:
    return dt.date.today().isoformat()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="OpenModmail release management CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("current", help="Print the current [project].version from pyproject.toml")

    bump_parser = sub.add_parser("bump", help="Bump pyproject.toml and promote CHANGELOG.md")
    bump_parser.add_argument(
        "target", help="patch, minor, major, alpha, beta, rc, finalize, or explicit version"
    )
    bump_parser.add_argument("--base", choices=("patch", "minor", "major"), default="patch")
    bump_parser.add_argument("--date", default=_default_date())
    bump_parser.add_argument("--dry-run", action="store_true")
    bump_parser.add_argument("--json", action="store_true", dest="as_json")

    cut_parser = sub.add_parser("cut", help="Bump files, commit chore(release), and create annotated tag")
    cut_parser.add_argument(
        "target", help="patch, minor, major, alpha, beta, rc, finalize, or explicit version"
    )
    cut_parser.add_argument("--base", choices=("patch", "minor", "major"), default="patch")
    cut_parser.add_argument("--date", default=_default_date())
    cut_parser.add_argument("--dry-run", action="store_true")

    notes_parser = sub.add_parser(
        "extract-notes", help="Extract release notes for a version from CHANGELOG.md"
    )
    notes_parser.add_argument("version", help="Version or tag (e.g. 5.0.0 or v5.0.0)")

    check_parser = sub.add_parser("check-version", help="Verify a git tag matches [project].version")
    check_parser.add_argument("tag", help="Git tag to verify (e.g. v5.0.0)")

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "current":
            print(read_pyproject_version(DEFAULT_PYPROJECT))
            return 0

        if args.command == "bump":
            current = read_pyproject_version(DEFAULT_PYPROJECT)
            next_version = compute_next_version(current, args.target, base=args.base)
            tag = f"v{next_version}"
            prerelease = is_prerelease_version(next_version)
            if not args.dry_run:
                update_pyproject_version(DEFAULT_PYPROJECT, next_version)
                promote_changelog(DEFAULT_CHANGELOG, next_version, args.date)
            if args.as_json:
                print(
                    json.dumps(
                        {
                            "current_version": current,
                            "next_version": next_version,
                            "tag": tag,
                            "is_prerelease": prerelease,
                        }
                    )
                )
            else:
                prefix = "[dry-run] " if args.dry_run else ""
                print(f"{prefix}Bumped version: {current} -> {next_version} ({tag})")
            return 0

        if args.command == "cut":
            current = read_pyproject_version(DEFAULT_PYPROJECT)
            next_version = compute_next_version(current, args.target, base=args.base)
            tag = f"v{next_version}"
            _ensure_git_clean_and_tag_absent(REPO_ROOT, tag)
            if args.dry_run:
                print(f"[dry-run] Would bump {current} -> {next_version}, commit, and tag {tag}")
                return 0
            update_pyproject_version(DEFAULT_PYPROJECT, next_version)
            promote_changelog(DEFAULT_CHANGELOG, next_version, args.date)
            for git_cmd in (
                ["add", "pyproject.toml", "CHANGELOG.md"],
                ["commit", "-m", f"chore(release): {tag}"],
                ["tag", "-a", tag, "-m", f"Release {tag}"],
            ):
                proc = _run_git(git_cmd, REPO_ROOT)
                if proc.returncode != 0:
                    raise ReleaseError(f"git {' '.join(git_cmd)} failed: {proc.stderr.strip()}")
            print(f"Created release commit and annotated tag {tag}.")
            print("Push with: git push --follow-tags")
            return 0

        if args.command == "extract-notes":
            notes = extract_changelog_notes(DEFAULT_CHANGELOG, args.version)
            if notes:
                print(notes)
            return 0

        if args.command == "check-version":
            expected = read_pyproject_version(DEFAULT_PYPROJECT)
            actual = args.tag.strip().lstrip("vV")
            if actual != expected:
                raise ReleaseError(
                    f"Tag version '{actual}' (from '{args.tag}') does not match "
                    f"pyproject.toml [project].version '{expected}'."
                )
            print(f"OK: tag {args.tag} matches pyproject.toml version {expected}")
            return 0

        parser.error(f"Unknown command: {args.command}")
    except ReleaseError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
