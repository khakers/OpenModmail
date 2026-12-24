import asyncio
import json
import logging
import re
import typing
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from urllib.request import url2pathname

import aiohttp
from packaging.version import InvalidVersion, Version

logger = logging.getLogger(__name__)

DEFAULT_PLUGIN_REGISTRY_URL = (
    "https://raw.githubusercontent.com/modmail-dev/modmail/master/plugins/registry.json"
)
DEFAULT_REGISTRY_TIMEOUT_SECONDS = 15.0
SUPPORTED_REGISTRY_SCHEMES = frozenset({"http", "https", "file"})
GITHUB_AUTH_HOSTS = frozenset({"raw.githubusercontent.com", "api.github.com", "github.com"})
OPTIONAL_STR_FIELDS = ("branch", "description", "title", "icon_url", "thumbnail_url", "image_url")


class RegistryFetchError(Exception):
    """Raised when a plugin registry source cannot be fetched or parsed."""


@dataclass
class RegistryLoadResult:
    plugins: dict[str, dict[str, typing.Any]] = field(default_factory=dict)
    sources: dict[str, str] = field(default_factory=dict)
    source_counts: dict[str, int] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)
    succeeded_count: int = 0
    configured_count: int = 0


def parse_registry_urls(
    base_url: typing.Optional[str],
    extra_urls: typing.Union[str, list[str], None],
) -> list[str]:
    """Combine base and extra registry URL settings into a deduplicated ordered list."""
    urls: list[str] = []
    seen: set[str] = set()

    def _add(raw_item: str) -> None:
        item = raw_item.strip()
        if item and item not in seen:
            seen.add(item)
            urls.append(item)

    if isinstance(base_url, str):
        stripped = base_url.strip()
        if stripped and stripped.lower() != "none":
            _add(stripped)

    if isinstance(extra_urls, list):
        for item in extra_urls:
            if item is None:
                continue
            _add(str(item))
    elif isinstance(extra_urls, str):
        for item in extra_urls.split(","):
            _add(item)

    return urls


def _fallback_sanitize_url(url: str) -> str:
    stripped = url.split("#", 1)[0].split("?", 1)[0]
    return re.sub(r"(://)[^/@]+@", r"\1", stripped)


def sanitize_registry_url(url: str) -> str:
    """Strip credentials, query parameters, and fragments from a registry URL."""
    try:
        parsed = urlsplit(url)
    except ValueError:
        return _fallback_sanitize_url(url)

    scheme = parsed.scheme.lower()
    if scheme in {"http", "https"}:
        try:
            hostname = parsed.hostname
            port = parsed.port
        except ValueError:
            return _fallback_sanitize_url(url)
        if not hostname:
            return _fallback_sanitize_url(url)
        host = f"[{hostname}]" if ":" in hostname else hostname
        clean_netloc = f"{host}:{port}" if port is not None else host
        return urlunsplit((parsed.scheme, clean_netloc, parsed.path, "", ""))

    if scheme == "file":
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))

    return _fallback_sanitize_url(url)


def file_url_to_path(url: str) -> Path:
    """Convert a file:// URL into a local filesystem Path."""
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise RegistryFetchError(f"Invalid file URL: {exc}") from exc

    if parsed.scheme.lower() != "file":
        raise RegistryFetchError(f"Expected file:// URL, got scheme {parsed.scheme or '<none>'!r}.")

    if parsed.netloc and parsed.netloc.lower() != "localhost":
        raise RegistryFetchError(
            "file:// registry URLs must use an absolute path like "
            "'file:///path/to/registry.json' or 'file://localhost/path/to/registry.json'."
        )

    if not parsed.path:
        raise RegistryFetchError("file:// registry URL must include a file path.")

    return Path(url2pathname(parsed.path))


def _is_valid_repository(repository: typing.Any) -> bool:
    if not isinstance(repository, str):
        return False
    parts = repository.split("/")
    if len(parts) != 2:
        return False
    for part in parts:
        if not part or part in {".", ".."} or any(ch.isspace() for ch in part):
            return False
    return True


def validate_registry_payload(
    payload: typing.Any,
    source_label: str,
) -> dict[str, dict[str, typing.Any]]:
    """Validate a decoded registry JSON object, skipping malformed plugin entries."""
    if not isinstance(payload, dict):
        raise RegistryFetchError("Registry JSON root must be an object.")

    valid: dict[str, dict[str, typing.Any]] = {}
    for name, details in payload.items():
        if not isinstance(name, str) or not name or name != name.strip():
            logger.warning("Skipping invalid plugin key %r in registry %s.", name, source_label)
            continue
        if "/" in name or "\\" in name or ".." in name:
            logger.warning("Skipping invalid plugin name %r in registry %s.", name, source_label)
            continue
        if not isinstance(details, dict):
            logger.warning(
                "Skipping plugin %r in registry %s: entry must be an object.",
                name,
                source_label,
            )
            continue
        if not _is_valid_repository(details.get("repository")):
            logger.warning(
                "Skipping plugin %r in registry %s: invalid or missing 'repository'.",
                name,
                source_label,
            )
            continue

        invalid_field = False
        for field_name in OPTIONAL_STR_FIELDS:
            if field_name not in details or details[field_name] is None:
                continue
            value = details[field_name]
            if not isinstance(value, str):
                logger.warning(
                    "Skipping plugin %r in registry %s: %r must be a string.",
                    name,
                    source_label,
                    field_name,
                )
                invalid_field = True
                break
            if field_name == "branch" and not value.strip():
                logger.warning(
                    "Skipping plugin %r in registry %s: 'branch' must not be empty.",
                    name,
                    source_label,
                )
                invalid_field = True
                break
        if invalid_field:
            continue

        bot_version = details.get("bot_version")
        if bot_version is not None and bot_version is not False and bot_version != "":
            if not isinstance(bot_version, str):
                logger.warning(
                    "Skipping plugin %r in registry %s: 'bot_version' must be a string.",
                    name,
                    source_label,
                )
                continue
            try:
                Version(bot_version)
            except InvalidVersion:
                logger.warning(
                    "Skipping plugin %r in registry %s: invalid 'bot_version' %r.",
                    name,
                    source_label,
                    bot_version,
                )
                continue

        valid[name] = dict(details)

    return valid


async def fetch_registry_from_url(
    session: typing.Any,
    url: str,
    *,
    github_token: typing.Optional[str] = None,
    timeout: float = DEFAULT_REGISTRY_TIMEOUT_SECONDS,
) -> dict[str, dict[str, typing.Any]]:
    """Fetch, parse, and validate a single plugin registry source."""
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise RegistryFetchError(f"Invalid URL: {exc}") from exc

    scheme = parsed.scheme.lower()
    if scheme not in SUPPORTED_REGISTRY_SCHEMES:
        raise RegistryFetchError(f"Unsupported URL scheme: {scheme or '<none>'}")

    safe_url = sanitize_registry_url(url)

    if scheme == "file":
        path = file_url_to_path(url)
        try:
            text = await asyncio.to_thread(path.read_text, encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise RegistryFetchError(str(exc) or type(exc).__name__) from exc
    else:
        try:
            hostname = parsed.hostname
        except ValueError as exc:
            raise RegistryFetchError(f"Invalid hostname in URL: {exc}") from exc
        if not hostname:
            raise RegistryFetchError("Missing hostname in URL.")
        if session is None:
            raise RegistryFetchError("HTTP session is not initialized.")

        client_timeout = aiohttp.ClientTimeout(total=timeout)
        is_github_https = scheme == "https" and hostname.lower() in GITHUB_AUTH_HOSTS
        should_retry_with_token = False

        async with session.get(url, timeout=client_timeout) as resp:
            if resp.status in {401, 403, 404} and is_github_https and github_token:
                should_retry_with_token = True
            elif not (200 <= resp.status < 300):
                raise RegistryFetchError(f"HTTP {resp.status}")
            else:
                text = await resp.text()

        if should_retry_with_token:
            headers = {"Authorization": f"token {github_token}"}
            async with session.get(url, headers=headers, timeout=client_timeout) as resp:
                if not (200 <= resp.status < 300):
                    raise RegistryFetchError(f"HTTP {resp.status}")
                text = await resp.text()

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RegistryFetchError(f"Invalid JSON: {exc}") from exc

    return validate_registry_payload(data, safe_url)


async def load_plugin_registries(
    session: typing.Any,
    urls: list[str],
    *,
    github_token: typing.Optional[str] = None,
    timeout: float = DEFAULT_REGISTRY_TIMEOUT_SECONDS,
) -> RegistryLoadResult:
    """Fetch and merge multiple plugin registries in order (later sources override earlier ones)."""
    result = RegistryLoadResult(configured_count=len(urls))

    for url in urls:
        safe_url = sanitize_registry_url(url)
        try:
            entries = await fetch_registry_from_url(
                session,
                url,
                github_token=github_token,
                timeout=timeout,
            )
        except (RegistryFetchError, aiohttp.ClientError, asyncio.TimeoutError, OSError) as exc:
            err_msg = str(exc) or type(exc).__name__
            logger.warning("Failed to load plugin registry %s: %s", safe_url, err_msg)
            result.errors[safe_url] = err_msg
            continue

        result.succeeded_count += 1
        result.source_counts[safe_url] = len(entries)
        for plugin_name, details in entries.items():
            if plugin_name in result.plugins:
                logger.info(
                    "Plugin %r from registry %s overrides entry from %s.",
                    plugin_name,
                    safe_url,
                    result.sources[plugin_name],
                )
            result.plugins[plugin_name] = details
            result.sources[plugin_name] = safe_url

    return result
