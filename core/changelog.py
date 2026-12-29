import asyncio
import re
import time
from typing import Dict, List, Optional, Tuple

import aiohttp
from discord import Embed
from packaging.version import InvalidVersion, Version as PackagingVersion

from core.models import getLogger
from core.utils import truncate

logger = getLogger(__name__)

GITHUB_REPO = "khakers/OpenModmail"
RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases?per_page=30"
RELEASES_HTML_URL = f"https://github.com/{GITHUB_REPO}/releases"
CACHE_TTL_SECONDS = 600.0


class Version:
    """Represents a single published GitHub Release of OpenModmail."""

    HEADING_REGEX = re.compile(r"^#{2,3}\s+(.+?)\s*$", re.MULTILINE)

    def __init__(
        self,
        bot,
        version: str,
        body: str = "",
        *,
        html_url: str = "",
        prerelease: bool = False,
        tag_name: str = "",
    ):
        self.bot = bot
        self.version = version.lstrip("vV")
        self.tag_name = tag_name or f"v{self.version}"
        self.lines = (body or "").strip()
        self.prerelease = bool(prerelease)
        self.changelog_url = RELEASES_HTML_URL
        self.url = html_url or f"{RELEASES_HTML_URL}/tag/{self.tag_name}"
        self.description = ""
        self.fields: Dict[str, str] = {}
        self.parse()

    def __repr__(self) -> str:
        return f"Version(v{self.version}, prerelease={self.is_prerelease})"

    @property
    def parsed_version(self) -> Optional[PackagingVersion]:
        try:
            return PackagingVersion(self.version)
        except InvalidVersion:
            return None

    @property
    def is_prerelease(self) -> bool:
        parsed = self.parsed_version
        return self.prerelease or (parsed is not None and parsed.is_prerelease)

    def parse(self) -> None:
        """Split release notes Markdown into `description` and section `fields`."""
        self.fields = {}
        if not self.lines:
            self.description = ""
            return

        matches = list(self.HEADING_REGEX.finditer(self.lines))
        if not matches:
            self.description = self.lines.strip()
            return

        self.description = self.lines[: matches[0].start()].strip()

        for i, match in enumerate(matches):
            raw_name = match.group(1).strip()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(self.lines)
            value = self.lines[match.end() : end].strip()
            if not value:
                continue

            name = raw_name
            suffix = 2
            while name in self.fields:
                name = f"{raw_name} ({suffix})"
                suffix += 1
            self.fields[name] = value

    @property
    def embed(self) -> Embed:
        """Formatted Discord `Embed` for this release."""
        description = self.description
        if not description and not self.fields:
            description = "No release notes provided."
        description = truncate(description, 2048) if description else ""

        embed = Embed(color=self.bot.main_color, description=description)
        label = (
            f"v{self.version} (Prerelease) - Changelog"
            if self.is_prerelease
            else f"v{self.version} - Changelog"
        )
        icon_url = (
            self.bot.user.display_avatar.url if self.bot.user and self.bot.user.display_avatar else None
        )
        embed.set_author(name=label, icon_url=icon_url, url=self.url)

        footer_text = f"Current version: v{self.bot.build_info.display_version}"
        total_chars = len(label) + len(description) + len(footer_text)
        field_count = 0

        for name, value in self.fields.items():
            if field_count >= 25:
                break
            field_name = truncate(name, 256)
            field_value = truncate(value, 1024)
            added = len(field_name) + len(field_value)
            if total_chars + added > 5900:
                break
            embed.add_field(name=field_name, value=field_value, inline=False)
            total_chars += added
            field_count += 1

        embed.set_footer(text=footer_text)
        embed.set_thumbnail(url=icon_url)
        return embed


class Changelog:
    """Release history loaded from the GitHub Releases API with in-memory TTL caching."""

    _cache: Dict[str, Tuple[float, List[dict]]] = {}

    def __init__(self, bot, releases: List[dict], *, url: str = RELEASES_HTML_URL):
        self.bot = bot
        self.changelog_url = url
        self.versions: List[Version] = []
        for release in releases:
            if not isinstance(release, dict) or release.get("draft"):
                continue
            tag_name = str(release.get("tag_name") or "").strip()
            if not tag_name:
                continue
            self.versions.append(
                Version(
                    bot,
                    tag_name,
                    str(release.get("body") or ""),
                    html_url=str(release.get("html_url") or ""),
                    prerelease=bool(release.get("prerelease")),
                    tag_name=tag_name,
                )
            )

    @property
    def latest_version(self) -> Optional[Version]:
        return self.versions[0] if self.versions else None

    @property
    def latest_stable(self) -> Optional[Version]:
        return next((v for v in self.versions if not v.is_prerelease), None)

    @property
    def embeds(self) -> List[Embed]:
        return [v.embed for v in self.versions]

    @classmethod
    def clear_cache(cls) -> None:
        cls._cache.clear()

    @classmethod
    async def from_url(cls, bot, url: str = "") -> "Changelog":
        """Fetch releases from the GitHub Releases API with TTL caching and graceful fallback."""
        api_url = url or RELEASES_API_URL
        now = time.monotonic()
        cached = cls._cache.get(api_url)
        if cached is not None and (now - cached[0]) < CACHE_TTL_SECONDS:
            return cls(bot, cached[1])

        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": f"OpenModmail/{bot.version}",
        }
        timeout = aiohttp.ClientTimeout(total=10)

        try:
            async with bot.session.get(api_url, headers=headers, timeout=timeout) as resp:
                if resp.status != 200:
                    logger.warning("GitHub Releases API returned HTTP %s for %s.", resp.status, api_url)
                    return cls(bot, cached[1] if cached is not None else [])
                payload = await resp.json()
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as exc:
            logger.warning("Failed to fetch GitHub Releases from %s: %s", api_url, exc)
            return cls(bot, cached[1] if cached is not None else [])

        if not isinstance(payload, list):
            logger.warning(
                "Unexpected GitHub Releases payload type (%s) from %s.", type(payload).__name__, api_url
            )
            return cls(bot, cached[1] if cached is not None else [])

        cls._cache[api_url] = (now, payload)
        return cls(bot, payload)

    from_releases = from_url
