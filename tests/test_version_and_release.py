from __future__ import annotations

import asyncio
import importlib
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core import version as version_mod  # noqa: E402
from scripts import release as release_mod  # noqa: E402


def _load_changelog_with_stubs():
    """Import core.changelog with minimal stubs if optional runtime deps are absent."""
    injected: dict[str, types.ModuleType] = {}

    if "discord" not in sys.modules:
        try:
            importlib.import_module("discord")
        except ModuleNotFoundError:
            discord_stub = types.ModuleType("discord")

            class FakeEmbed:
                def __init__(self, color=None, description=""):
                    self.color = color
                    self.description = description
                    self.author = None
                    self.fields = []
                    self.footer = None
                    self.thumbnail = None

                def set_author(self, **kwargs):
                    self.author = kwargs

                def add_field(self, **kwargs):
                    self.fields.append(kwargs)

                def set_footer(self, **kwargs):
                    self.footer = kwargs

                def set_thumbnail(self, **kwargs):
                    self.thumbnail = kwargs

            discord_stub.Embed = FakeEmbed
            injected["discord"] = discord_stub

    if "aiohttp" not in sys.modules:
        try:
            importlib.import_module("aiohttp")
        except ModuleNotFoundError:
            aiohttp_stub = types.ModuleType("aiohttp")

            class FakeClientError(Exception):
                pass

            class FakeClientTimeout:
                def __init__(self, total=None):
                    self.total = total

            aiohttp_stub.ClientError = FakeClientError
            aiohttp_stub.ClientTimeout = FakeClientTimeout
            injected["aiohttp"] = aiohttp_stub

    if "packaging" not in sys.modules:
        try:
            importlib.import_module("packaging.version")
        except ModuleNotFoundError:
            packaging_stub = types.ModuleType("packaging")
            pv_stub = types.ModuleType("packaging.version")

            class FakeInvalidVersion(ValueError):
                pass

            class FakeVersion:
                def __init__(self, raw: str):
                    if not raw or not raw[0].isdigit():
                        raise FakeInvalidVersion(raw)
                    self.raw = raw
                    core_part = raw.split("+", 1)[0]
                    self.is_prerelease = "-" in core_part
                    self.is_devrelease = "dev" in core_part

            pv_stub.InvalidVersion = FakeInvalidVersion
            pv_stub.Version = FakeVersion
            packaging_stub.version = pv_stub
            injected["packaging"] = packaging_stub
            injected["packaging.version"] = pv_stub

    if "core.models" not in sys.modules:
        models_stub = types.ModuleType("core.models")
        models_stub.getLogger = lambda name: types.SimpleNamespace(
            debug=lambda *a, **kw: None,
            info=lambda *a, **kw: None,
            warning=lambda *a, **kw: None,
            error=lambda *a, **kw: None,
        )
        injected["core.models"] = models_stub

    if "core.utils" not in sys.modules:
        utils_stub = types.ModuleType("core.utils")

        def truncate(text: str, limit: int = 50) -> str:
            return text if len(text) <= limit else text[: limit - 3] + "..."

        utils_stub.truncate = truncate
        injected["core.utils"] = utils_stub

    sys.modules.update(injected)
    sys.modules.pop("core.changelog", None)
    try:
        return importlib.import_module("core.changelog")
    finally:
        for name in injected:
            sys.modules.pop(name, None)


class TestBuildInfo(unittest.TestCase):
    def test_reads_pyproject_as_primary_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pyproject.toml").write_text('[project]\nversion = "5.1.0"\n', encoding="utf-8")
            (root / "build_info.json").write_text(
                json.dumps(
                    {
                        "version": "4.0.0",
                        "git_commit": "abcdef1234567890",
                        "git_ref": "v5.1.0",
                        "image_variant": "pip",
                    }
                ),
                encoding="utf-8",
            )
            info = version_mod.load_build_info(root)
            self.assertEqual(info.version, "5.1.0")
            self.assertEqual(info.short_commit, "abcdef1")
            self.assertEqual(info.commit_label, "abcdef1")
            self.assertEqual(info.display_version, "5.1.0 (abcdef1)")
            self.assertEqual(info.git_ref, "v5.1.0")
            self.assertEqual(info.image_variant, "pip")
            self.assertEqual(
                info.commit_url,
                "https://github.com/khakers/OpenModmail/commit/abcdef1234567890",
            )

    def test_falls_back_to_env_vars_and_corrupt_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "build_info.json").write_text("{not valid json", encoding="utf-8")
            (root / "pyproject.toml").write_text('[project]\nversion = "5.0.0-alpha.2"\n', encoding="utf-8")
            env = {
                "OPENMODMAIL_GIT_COMMIT": "1234567890abcdef",
                "OPENMODMAIL_GIT_REF": "stable",
                "OPENMODMAIL_IMAGE_VARIANT": "supportutils",
            }
            with mock.patch.dict(os.environ, env, clear=False):
                info = version_mod.load_build_info(root)
            self.assertEqual(info.version, "5.0.0-alpha.2")
            self.assertEqual(info.short_commit, "1234567")
            self.assertEqual(info.git_ref, "stable")
            self.assertEqual(info.image_variant, "supportutils")
            self.assertFalse(info.dirty)

    def test_falls_back_to_live_git_repo(self):
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("OPENMODMAIL_GIT_COMMIT", "GIT_COMMIT", "OPENMODMAIL_GIT_REF", "GIT_REF")
        }
        with mock.patch.dict(os.environ, clean_env, clear=True):
            info = version_mod.load_build_info(REPO_ROOT)
        self.assertEqual(info.version, release_mod.read_pyproject_version(REPO_ROOT / "pyproject.toml"))
        self.assertIsNotNone(info.git_commit)
        self.assertEqual(len(info.short_commit or ""), 7)


class TestReleaseTooling(unittest.TestCase):
    def test_compute_next_version_transitions(self):
        cases = [
            ("5.0.0-alpha.2", "alpha", "patch", "5.0.0-alpha.3"),
            ("5.0.0-alpha.2", "beta", "patch", "5.0.0-beta.1"),
            ("5.0.0-beta.3", "rc", "patch", "5.0.0-rc.1"),
            ("5.0.0-alpha.2", "finalize", "patch", "5.0.0"),
            ("5.0.0", "patch", "patch", "5.0.1"),
            ("5.0.0", "minor", "patch", "5.1.0"),
            ("5.0.0", "major", "patch", "6.0.0"),
            ("5.0.0", "alpha", "patch", "5.0.1-alpha.1"),
            ("5.0.0", "beta", "minor", "5.1.0-beta.1"),
            ("5.0.0", "rc", "major", "6.0.0-rc.1"),
            ("5.0.0-alpha.2", "v5.0.0-rc.2", "patch", "5.0.0-rc.2"),
            ("5.0.0-alpha.2", "5.0.0+build.1", "patch", "5.0.0+build.1"),
        ]
        for current, target, base, expected in cases:
            with self.subTest(current=current, target=target, base=base):
                self.assertEqual(release_mod.compute_next_version(current, target, base), expected)

    def test_compute_next_version_rejects_invalid_transitions(self):
        invalid = [
            ("5.0.0-alpha.2", "patch"),
            ("5.0.0-alpha.2", "minor"),
            ("5.0.0-alpha.2", "major"),
            ("5.0.0", "finalize"),
            ("5.0.0-rc.1", "alpha"),
            ("5.0.0-beta.1", "alpha"),
            ("5.0.0", "5.0.0"),
            ("5.0.0", "not-a-version"),
        ]
        for current, target in invalid:
            with self.subTest(current=current, target=target):
                with self.assertRaises(release_mod.ReleaseError):
                    release_mod.compute_next_version(current, target)

    def test_is_prerelease_version_ignores_build_metadata(self):
        self.assertTrue(release_mod.is_prerelease_version("v5.0.0-alpha.2"))
        self.assertTrue(release_mod.is_prerelease_version("5.0.0-rc.1+build-7"))
        self.assertFalse(release_mod.is_prerelease_version("v5.0.0"))
        self.assertFalse(release_mod.is_prerelease_version("5.0.0+build-7"))

    def test_update_pyproject_preserves_formatting(self):
        original = (
            "[tool.demo]\n"
            'version = "0.0.1" # keep me\n\n'
            "[project]\n"
            'name = "Discord-OpenModmail"\n'
            'version = "5.0.0-alpha.2" # project version\n'
            'description = "Example"\n'
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pyproject.toml"
            path.write_text(original, encoding="utf-8")
            release_mod.update_pyproject_version(path, "5.0.0-alpha.3")
            updated = path.read_text(encoding="utf-8")
            self.assertIn('[tool.demo]\nversion = "0.0.1" # keep me', updated)
            self.assertIn('version = "5.0.0-alpha.3" # project version', updated)
            self.assertEqual(release_mod.read_pyproject_version(path), "5.0.0-alpha.3")

    def test_promote_and_extract_changelog_round_trip(self):
        sample = (
            "# Changelog\n\n"
            "# [UNRELEASED]\n\n"
            "### Added\n\n"
            "- New feature A\n\n"
            "# v4.1.0\n\n"
            "### Fixed\n\n"
            "- Old fix\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "CHANGELOG.md"
            path.write_text(sample, encoding="utf-8")
            release_mod.promote_changelog(path, "5.0.0-alpha.3", "2026-12-28")
            updated = path.read_text(encoding="utf-8")
            self.assertIn("# [UNRELEASED]\n\n# v5.0.0-alpha.3 - 2026-12-28", updated)
            notes = release_mod.extract_changelog_notes(path, "v5.0.0-alpha.3")
            self.assertEqual(notes, "### Added\n\n- New feature A")
            old_notes = release_mod.extract_changelog_notes(path, "4.1.0")
            self.assertEqual(old_notes, "### Fixed\n\n- Old fix")
            self.assertEqual(release_mod.extract_changelog_notes(path, "9.9.9"), "")

            with self.assertRaises(release_mod.ReleaseError):
                release_mod.promote_changelog(path, "5.0.0-alpha.3", "2026-12-29")

    def test_check_version_cli(self):
        current = release_mod.read_pyproject_version(REPO_ROOT / "pyproject.toml")
        self.assertEqual(release_mod.main(["check-version", f"v{current}"]), 0)
        self.assertEqual(release_mod.main(["check-version", "v0.0.1"]), 1)


class TestChangelogModule(unittest.TestCase):
    def setUp(self):
        self.changelog_mod = _load_changelog_with_stubs()
        self.changelog_mod.Changelog.clear_cache()
        self.bot = types.SimpleNamespace(
            main_color=0x123456,
            version="5.0.0-alpha.2",
            user=types.SimpleNamespace(display_avatar=types.SimpleNamespace(url="https://example.com/a.png")),
            build_info=version_mod.BuildInfo(version="5.0.0-alpha.2", git_commit="abcdef123456"),
        )

    def test_parse_markdown_sections_and_duplicate_headings(self):
        body = (
            "Summary intro line.\n\n"
            "## Added\n\n- Feature 1\n\n"
            "### Fixed\n\n- Bug 1\n\n"
            "### Fixed\n\n- Bug 2\n"
        )
        ver = self.changelog_mod.Version(
            self.bot,
            "v5.0.0-alpha.3",
            body,
            html_url="https://github.com/khakers/OpenModmail/releases/tag/v5.0.0-alpha.3",
            prerelease=True,
        )
        self.assertEqual(ver.version, "5.0.0-alpha.3")
        self.assertTrue(ver.is_prerelease)
        self.assertEqual(ver.description, "Summary intro line.")
        self.assertEqual(
            ver.fields,
            {"Added": "- Feature 1", "Fixed": "- Bug 1", "Fixed (2)": "- Bug 2"},
        )
        embed = ver.embed
        self.assertIn("Prerelease", embed.author["name"])
        self.assertIn("5.0.0-alpha.2 (abcdef1)", embed.footer["text"])

    def test_changelog_skips_drafts_and_selects_latest_stable(self):
        releases = [
            {"tag_name": "v5.1.0-alpha.1", "body": "Draft", "draft": True, "prerelease": True},
            {"tag_name": "v5.0.1-alpha.1", "body": "Pre notes", "draft": False, "prerelease": True},
            {"tag_name": "v5.0.0", "body": "Stable notes", "draft": False, "prerelease": False},
        ]
        cl = self.changelog_mod.Changelog(self.bot, releases)
        self.assertEqual(len(cl.versions), 2)
        self.assertEqual(cl.latest_version.version, "5.0.1-alpha.1")
        self.assertEqual(cl.latest_stable.version, "5.0.0")

    def test_empty_releases_and_cache_fallback(self):
        class FakeResponse:
            def __init__(self, status: int, data):
                self.status = status
                self._data = data

            async def json(self):
                return self._data

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

        class FakeSession:
            def __init__(self, responses):
                self.responses = list(responses)
                self.calls = 0

            def get(self, url, headers=None, timeout=None):
                self.calls += 1
                return self.responses.pop(0)

        self.bot.session = FakeSession([FakeResponse(200, [])])
        cl_empty = asyncio.run(self.changelog_mod.Changelog.from_url(self.bot, "https://example.test/empty"))
        self.assertEqual(cl_empty.versions, [])
        self.assertIsNone(cl_empty.latest_version)
        self.assertIsNone(cl_empty.latest_stable)

        sample = [{"tag_name": "v5.0.0", "body": "Initial", "draft": False, "prerelease": False}]
        self.bot.session = FakeSession([FakeResponse(200, sample), FakeResponse(503, {})])
        url = "https://example.test/releases"
        first = asyncio.run(self.changelog_mod.Changelog.from_url(self.bot, url))
        self.assertEqual(first.latest_version.version, "5.0.0")
        # Cache hit avoids second HTTP call
        second = asyncio.run(self.changelog_mod.Changelog.from_url(self.bot, url))
        self.assertEqual(self.bot.session.calls, 1)
        self.assertEqual(second.latest_stable.version, "5.0.0")
        # Expired cache falls back to stale entry when API returns 503
        self.changelog_mod.Changelog._cache[url] = (0.0, sample)
        third = asyncio.run(self.changelog_mod.Changelog.from_url(self.bot, url))
        self.assertEqual(self.bot.session.calls, 2)
        self.assertEqual(third.latest_stable.version, "5.0.0")


if __name__ == "__main__":
    unittest.main()
