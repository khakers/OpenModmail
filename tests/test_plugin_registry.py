import asyncio
import enum
import importlib.util
import json
import sys
import types
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote

import pytest


def _install_missing_dep_stubs() -> None:
    """Install minimal stubs only for third-party packages absent from the current environment."""

    if importlib.util.find_spec("aiohttp") is None:
        aiohttp_mod = types.ModuleType("aiohttp")

        class ClientError(Exception):
            pass

        class ClientTimeout:
            def __init__(self, total=None, **kwargs):
                self.total = total

        aiohttp_mod.ClientError = ClientError
        aiohttp_mod.ClientTimeout = ClientTimeout
        sys.modules["aiohttp"] = aiohttp_mod

    if importlib.util.find_spec("dotenv") is None:
        dotenv_mod = types.ModuleType("dotenv")
        dotenv_mod.load_dotenv = lambda *args, **kwargs: False
        sys.modules["dotenv"] = dotenv_mod

    if importlib.util.find_spec("isodate") is None:
        isodate_mod = types.ModuleType("isodate")

        class Duration:
            def __eq__(self, other):
                return isinstance(other, Duration)

        class ISO8601Error(Exception):
            pass

        isodate_mod.Duration = Duration
        isodate_mod.ISO8601Error = ISO8601Error
        isodate_mod.parse_duration = lambda value: Duration()
        isodate_mod.duration_isoformat = lambda value: "PT0S"
        sys.modules["isodate"] = isodate_mod

    if importlib.util.find_spec("parsedatetime") is None:
        pdt_mod = types.ModuleType("parsedatetime")

        class Calendar:
            def __init__(self, *args, **kwargs):
                pass

        class pdtContext:
            ACU_HALFDAY = 0

        pdt_mod.Calendar = Calendar
        pdt_mod.VERSION_CONTEXT_STYLE = 2
        pdt_mod.pdtContext = pdtContext
        pdt_mod.pdtLocales = {"en_US": SimpleNamespace(units={"minutes": [], "seconds": []})}
        sys.modules["parsedatetime"] = pdt_mod

    if importlib.util.find_spec("dateutil") is None:
        dateutil_mod = types.ModuleType("dateutil")
        relativedelta_mod = types.ModuleType("dateutil.relativedelta")

        class relativedelta:
            pass

        relativedelta_mod.relativedelta = relativedelta
        dateutil_mod.relativedelta = relativedelta_mod
        sys.modules["dateutil"] = dateutil_mod
        sys.modules["dateutil.relativedelta"] = relativedelta_mod

    if importlib.util.find_spec("discord") is None:
        discord_mod = types.ModuleType("discord")
        ext_mod = types.ModuleType("discord.ext")
        commands_mod = types.ModuleType("discord.ext.commands")
        ui_mod = types.ModuleType("discord.ui")
        app_commands_mod = types.ModuleType("discord.app_commands")
        utils_mod = types.ModuleType("discord.utils")

        class Color:
            def __init__(self, value=0):
                self.value = value

            def __str__(self):
                return f"#{self.value:06x}"

            @classmethod
            def blurple(cls):
                return cls(0x7289DA)

            @classmethod
            def red(cls):
                return cls(0xE74C3C)

            @classmethod
            def gold(cls):
                return cls(0xF1C40F)

            @classmethod
            def green(cls):
                return cls(0x2ECC71)

        class Embed:
            def __init__(self, title=None, description=None, color=None, url=None, **kwargs):
                self.title = title
                self.description = description
                self.color = color
                self.url = url
                self.fields = []
                self.author = {}
                self.thumbnail = None
                self.image = None
                self.footer = {}

            def add_field(self, *, name, value, inline=True):
                self.fields.append({"name": name, "value": value, "inline": inline})
                return self

            def set_author(self, *, name, icon_url=None, url=None):
                self.author = {"name": name, "icon_url": icon_url, "url": url}
                return self

            def set_thumbnail(self, *, url=None):
                self.thumbnail = url
                return self

            def set_image(self, *, url=None):
                self.image = url
                return self

            def set_footer(self, *, text=None, icon_url=None):
                self.footer = {"text": text, "icon_url": icon_url}
                return self

        class Status(enum.Enum):
            online = "online"
            idle = "idle"
            dnd = "dnd"
            invisible = "invisible"

        class ActivityType(enum.Enum):
            playing = 0
            streaming = 1
            listening = 2
            watching = 3

        class ButtonStyle(enum.Enum):
            primary = 1
            secondary = 2
            success = 3
            danger = 4
            link = 5

        class Interaction:
            pass

        class Message:
            pass

        class Object:
            def __init__(self, id):
                self.id = id

        class Button:
            def __init__(self, *args, **kwargs):
                pass

        class Select:
            def __init__(self, *args, **kwargs):
                pass

        class View:
            def __init__(self, *args, **kwargs):
                pass

        class _StubCommand:
            def __init__(self, func, name=None, aliases=None, **kwargs):
                self.callback = func
                self.name = name or func.__name__
                self.aliases = list(aliases or [])
                self.commands = set()

            async def __call__(self, *args, **kwargs):
                return await self.callback(*args, **kwargs)

            def command(self, name=None, aliases=None, **kwargs):
                def decorator(func):
                    cmd = _StubCommand(func, name=name, aliases=aliases, **kwargs)
                    self.commands.add(cmd)
                    return cmd

                return decorator

            def group(self, name=None, aliases=None, **kwargs):
                return self.command(name=name, aliases=aliases, **kwargs)

        class Cog:
            @classmethod
            def listener(cls, name=None):
                return lambda func: func

        class BadArgument(Exception):
            pass

        class ExtensionError(Exception):
            pass

        class ExtensionNotLoaded(ExtensionError):
            pass

        class Context:
            pass

        class MemberConverter:
            pass

        class UserConverter:
            pass

        class CategoryChannelConverter:
            pass

        class Converter:
            pass

        class ChannelNotFound(BadArgument):
            pass

        def _make_command(name=None, aliases=None, **kwargs):
            def decorator(func):
                return _StubCommand(func, name=name, aliases=aliases, **kwargs)

            return decorator

        commands_mod.Cog = Cog
        commands_mod.BadArgument = BadArgument
        commands_mod.ExtensionError = ExtensionError
        commands_mod.ExtensionNotLoaded = ExtensionNotLoaded
        commands_mod.Context = Context
        commands_mod.MemberConverter = MemberConverter
        commands_mod.UserConverter = UserConverter
        commands_mod.CategoryChannelConverter = CategoryChannelConverter
        commands_mod.Converter = Converter
        commands_mod.ChannelNotFound = ChannelNotFound
        commands_mod.check = lambda predicate: (lambda func: func)
        commands_mod.group = _make_command
        commands_mod.command = _make_command

        class AppCommandError(Exception):
            pass

        class Transformer:
            pass

        app_commands_mod.AppCommandError = AppCommandError
        app_commands_mod.Transformer = Transformer

        abc_mod = types.ModuleType("discord.abc")

        class Messageable:
            pass

        abc_mod.Messageable = Messageable

        class HTTPException(Exception):
            pass

        class CategoryChannel:
            pass

        class Member:
            pass

        class SelectOption:
            pass

        class MessageReferenceType(enum.Enum):
            default = 0

        class MessageType(enum.Enum):
            default = 0

        ui_mod.Button = Button
        ui_mod.Select = Select
        ui_mod.View = View

        utils_mod.escape_markdown = lambda text, *args, **kwargs: text
        utils_mod.utcnow = lambda: datetime.now(timezone.utc)

        discord_mod.Color = Color
        discord_mod.Embed = Embed
        discord_mod.Status = Status
        discord_mod.ActivityType = ActivityType
        discord_mod.ButtonStyle = ButtonStyle
        discord_mod.Interaction = Interaction
        discord_mod.Message = Message
        discord_mod.Object = Object
        discord_mod.HTTPException = HTTPException
        discord_mod.CategoryChannel = CategoryChannel
        discord_mod.Member = Member
        discord_mod.SelectOption = SelectOption
        discord_mod.MessageReferenceType = MessageReferenceType
        discord_mod.MessageType = MessageType
        discord_mod.abc = abc_mod
        discord_mod.utils = utils_mod
        discord_mod.ui = ui_mod
        discord_mod.app_commands = app_commands_mod
        discord_mod.ext = ext_mod
        ext_mod.commands = commands_mod

        sys.modules["discord"] = discord_mod
        sys.modules["discord.abc"] = abc_mod
        sys.modules["discord.ext"] = ext_mod
        sys.modules["discord.ext.commands"] = commands_mod
        sys.modules["discord.ui"] = ui_mod
        sys.modules["discord.app_commands"] = app_commands_mod
        sys.modules["discord.utils"] = utils_mod


REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

_install_missing_dep_stubs()

import aiohttp  # noqa: E402

import cogs.plugins as plugins_module  # noqa: E402
from cogs.plugins import Plugins  # noqa: E402
from core.config import ConfigManager  # noqa: E402
from core.plugin_registry import (  # noqa: E402
    DEFAULT_PLUGIN_REGISTRY_URL,
    RegistryFetchError,
    fetch_registry_from_url,
    file_url_to_path,
    load_plugin_registries,
    parse_registry_urls,
    sanitize_registry_url,
    validate_registry_payload,
)


class _FakeResponse:
    def __init__(self, status=200, text=""):
        self.status = status
        self._text = text

    async def text(self):
        return self._text


class _FakeSession:
    def __init__(self, handler):
        self._handler = handler
        self.calls = []

    @asynccontextmanager
    async def get(self, url, headers=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "timeout": timeout})
        outcome = self._handler(url, headers, timeout)
        if isinstance(outcome, BaseException):
            raise outcome
        yield outcome


class _FakeContext:
    def __init__(self):
        self.sent = []

    async def send(self, content=None, *, embed=None, **kwargs):
        self.sent.append({"content": content, "embed": embed, **kwargs})
        return SimpleNamespace(edit=lambda **kw: None)

    @asynccontextmanager
    async def typing(self):
        yield


class _FakeBot:
    def __init__(self, config_overrides=None, session=None, version="4.5.0"):
        from packaging.version import Version

        self.config = {
            "enable_plugins": True,
            "registry_plugins_only": False,
            "plugin_registry_url": DEFAULT_PLUGIN_REGISTRY_URL,
            "plugin_registry_extra_urls": None,
            "github_token": None,
            "plugins": [],
        }
        if config_overrides:
            self.config.update(config_overrides)
        self.session = session
        self.version = Version(version)
        self.prefix = "?"
        self.main_color = 0x7289DA
        self.error_color = 0xE74C3C
        self.cogs = {}
        self.user = SimpleNamespace(display_avatar=SimpleNamespace(url="https://example.com/avatar.png"))


# --- URL parsing & sanitization ---


def test_parse_registry_urls_default_and_override():
    assert parse_registry_urls(DEFAULT_PLUGIN_REGISTRY_URL, None) == [DEFAULT_PLUGIN_REGISTRY_URL]
    assert parse_registry_urls("https://custom.example/reg.json", None) == ["https://custom.example/reg.json"]


def test_parse_registry_urls_disable_base():
    for disabled in ("", "   ", "NONE", "none", "None", None):
        assert parse_registry_urls(disabled, None) == []
    assert parse_registry_urls("NONE", "https://extra.example/a.json") == ["https://extra.example/a.json"]


def test_parse_registry_urls_extra_csv_list_and_dedup():
    csv_urls = parse_registry_urls(
        "https://base.example/reg.json",
        " https://a.example/reg.json, , https://base.example/reg.json , https://b.example/reg.json ",
    )
    assert csv_urls == [
        "https://base.example/reg.json",
        "https://a.example/reg.json",
        "https://b.example/reg.json",
    ]

    list_urls = parse_registry_urls(
        "https://base.example/reg.json",
        [None, " https://a.example/reg.json ", "", "https://a.example/reg.json", "file:///tmp/reg.json"],
    )
    assert list_urls == [
        "https://base.example/reg.json",
        "https://a.example/reg.json",
        "file:///tmp/reg.json",
    ]


def test_parse_registry_urls_preserves_malformed_for_error_reporting():
    assert parse_registry_urls("ftp://bad.example/reg.json", None) == ["ftp://bad.example/reg.json"]


def test_sanitize_registry_url():
    assert (
        sanitize_registry_url("https://user:secret@example.com:8443/path/reg.json?token=abc#frag")
        == "https://example.com:8443/path/reg.json"
    )
    assert (
        sanitize_registry_url("http://user:pass@[::1]:8080/reg.json?key=1#top")
        == "http://[::1]:8080/reg.json"
    )
    assert (
        sanitize_registry_url("file:///tmp/my%20plugins/registry.json?foo=bar#baz")
        == "file:///tmp/my%20plugins/registry.json"
    )
    assert sanitize_registry_url("ftp://user:pass@host/reg.json?secret=1#h") == "ftp://host/reg.json"


# --- file:// URL support ---


def test_file_url_to_path_and_loading(tmp_path):
    spaced_dir = tmp_path / "my plugins"
    spaced_dir.mkdir()
    reg_file = spaced_dir / "registry.json"
    payload = {"alpha": {"repository": "owner/repo", "branch": "main"}}
    reg_file.write_text(json.dumps(payload), encoding="utf-8")

    file_url = f"file://{quote(str(reg_file))}"
    assert file_url_to_path(file_url) == reg_file
    assert file_url_to_path(f"file://localhost{quote(str(reg_file))}") == reg_file

    loaded = asyncio.run(fetch_registry_from_url(None, file_url))
    assert loaded == payload


def test_file_url_rejects_non_localhost_host_and_missing_file(tmp_path):
    with pytest.raises(RegistryFetchError):
        file_url_to_path("file://relative/path.json")

    missing = tmp_path / "does-not-exist.json"
    with pytest.raises(RegistryFetchError):
        asyncio.run(fetch_registry_from_url(None, missing.as_uri()))


# --- Validation ---


def test_validate_registry_payload_accepts_full_and_minimal_and_skips_invalid():
    payload = {
        "full": {
            "repository": "owner/repo",
            "branch": "main",
            "title": "Full Plugin",
            "description": "Desc",
            "bot_version": "4.0.0",
            "icon_url": "https://example.com/icon.png",
            "thumbnail_url": "https://example.com/thumb.png",
            "image_url": "https://example.com/img.png",
        },
        "minimal": {"repository": "owner/minimal"},
        "bad-no-slash": {"repository": "noslash"},
        "bad-extra-slash": {"repository": "a/b/c"},
        "bad-space": {"repository": "owner/my repo"},
        "bad-dotdot": {"repository": "owner/.."},
        "bad-version": {"repository": "owner/repo", "bot_version": "not-a-version"},
        "bad-title-type": {"repository": "owner/repo", "title": 123},
        "bad-branch-empty": {"repository": "owner/repo", "branch": "   "},
        "bad/name": {"repository": "owner/repo"},
        "not-a-dict": "nope",
    }
    valid = validate_registry_payload(payload, "test-source")
    assert set(valid.keys()) == {"full", "minimal"}
    assert valid["minimal"] == {"repository": "owner/minimal"}


def test_validate_registry_payload_rejects_non_dict_root():
    with pytest.raises(RegistryFetchError):
        validate_registry_payload(["not", "a", "dict"], "test-source")


# --- Merging, errors, timeouts & scoped GitHub auth ---


def test_load_plugin_registries_merge_order_and_partial_failure(tmp_path):
    base_file = tmp_path / "base.json"
    extra1_file = tmp_path / "extra1.json"
    extra2_file = tmp_path / "extra2.json"

    base_file.write_text(
        json.dumps(
            {
                "shared": {"repository": "base/shared"},
                "only-base": {"repository": "base/only"},
            }
        ),
        encoding="utf-8",
    )
    extra1_file.write_text(
        json.dumps(
            {
                "shared": {"repository": "extra1/shared"},
                "later": {"repository": "extra1/later"},
            }
        ),
        encoding="utf-8",
    )
    extra2_file.write_text(
        json.dumps(
            {
                "later": {"repository": "extra2/later"},
            }
        ),
        encoding="utf-8",
    )

    def handler(url, headers, timeout):
        if "timeout" in url:
            return asyncio.TimeoutError("timed out")
        if "http-err" in url:
            return _FakeResponse(status=500, text="error")
        if "bad-json" in url:
            return _FakeResponse(status=200, text="{not valid json")
        return _FakeResponse(status=200, text="{}")

    session = _FakeSession(handler)
    urls = [
        base_file.as_uri(),
        extra1_file.as_uri(),
        "https://timeout.example/reg.json",
        "https://http-err.example/reg.json",
        "https://bad-json.example/reg.json",
        "ftp://unsupported.example/reg.json",
        extra2_file.as_uri(),
    ]
    result = asyncio.run(load_plugin_registries(session, urls))

    assert result.configured_count == 7
    assert result.succeeded_count == 3
    assert len(result.errors) == 4
    assert result.plugins["only-base"]["repository"] == "base/only"
    assert result.plugins["shared"]["repository"] == "extra1/shared"
    assert result.plugins["later"]["repository"] == "extra2/later"
    assert result.sources["shared"] == extra1_file.as_uri()
    assert result.sources["later"] == extra2_file.as_uri()


def test_load_plugin_registries_total_failure():
    session = _FakeSession(lambda url, headers, timeout: _FakeResponse(status=404, text="Not Found"))
    result = asyncio.run(load_plugin_registries(session, ["https://example.com/missing.json"]))
    assert result.configured_count == 1
    assert result.succeeded_count == 0
    assert result.plugins == {}
    assert "https://example.com/missing.json" in result.errors


def test_github_token_auth_scoping():
    # Non-GitHub host never receives Authorization even on 401/403/404.
    for status in (401, 403, 404):
        s_other = _FakeSession(lambda u, h, t, st=status: _FakeResponse(status=st, text="nope"))
        with pytest.raises(RegistryFetchError):
            asyncio.run(
                fetch_registry_from_url(s_other, "https://evil.example/reg.json", github_token="secret")
            )
        assert len(s_other.calls) == 1
        assert s_other.calls[0]["headers"] is None

    # Plain http:// GitHub URL never receives Authorization.
    s_http = _FakeSession(lambda u, h, t: _FakeResponse(status=404, text="nope"))
    with pytest.raises(RegistryFetchError):
        asyncio.run(
            fetch_registry_from_url(
                s_http,
                "http://raw.githubusercontent.com/org/repo/main/registry.json",
                github_token="secret",
            )
        )
    assert len(s_http.calls) == 1
    assert s_http.calls[0]["headers"] is None

    # HTTPS GitHub URL retries once with Authorization on 401/403/404 and succeeds.
    for status in (401, 403, 404):

        def make_handler(st):
            def handler(url, headers, timeout):
                if headers and headers.get("Authorization") == "token secret":
                    return _FakeResponse(
                        status=200,
                        text=json.dumps({"priv": {"repository": "org/priv"}}),
                    )
                return _FakeResponse(status=st, text="denied")

            return handler

        s_gh = _FakeSession(make_handler(status))
        data = asyncio.run(
            fetch_registry_from_url(
                s_gh,
                "https://raw.githubusercontent.com/org/repo/main/registry.json",
                github_token="secret",
            )
        )
        assert data == {"priv": {"repository": "org/priv"}}
        assert len(s_gh.calls) == 2
        assert s_gh.calls[0]["headers"] is None
        assert s_gh.calls[1]["headers"] == {"Authorization": "token secret"}

    # HTTPS GitHub URL returning 200 does not retry or send token.
    s_ok = _FakeSession(
        lambda u, h, t: _FakeResponse(status=200, text=json.dumps({"pub": {"repository": "org/pub"}}))
    )
    data = asyncio.run(
        fetch_registry_from_url(
            s_ok,
            "https://raw.githubusercontent.com/org/repo/main/registry.json",
            github_token="secret",
        )
    )
    assert data == {"pub": {"repository": "org/pub"}}
    assert len(s_ok.calls) == 1
    assert s_ok.calls[0]["headers"] is None


# --- ConfigManager ---


def test_config_manager_registry_keys_are_protected(monkeypatch):
    assert "plugin_registry_url" in ConfigManager.protected_keys
    assert "plugin_registry_extra_urls" in ConfigManager.protected_keys
    assert "plugin_registry_url" not in ConfigManager.public_keys
    assert "plugin_registry_extra_urls" not in ConfigManager.public_keys

    monkeypatch.setenv("PLUGIN_REGISTRY_URL", "https://custom.example/reg.json")
    monkeypatch.setenv("PLUGIN_REGISTRY_EXTRA_URLS", "file:///tmp/extra.json")

    manager = ConfigManager(SimpleNamespace())
    cache = manager.populate_cache()
    assert cache["plugin_registry_url"] == "https://custom.example/reg.json"
    assert cache["plugin_registry_extra_urls"] == "file:///tmp/extra.json"

    filtered = ConfigManager.filter_valid(cache)
    assert "plugin_registry_url" not in filtered
    assert "plugin_registry_extra_urls" not in filtered


# --- Plugins cog integration ---


def test_plugins_cog_populate_preserves_prior_on_failure_and_fails_closed_cold(tmp_path):
    reg_file = tmp_path / "reg.json"
    reg_file.write_text(json.dumps({"alpha": {"repository": "owner/repo"}}), encoding="utf-8")

    # Cold-start failure stays empty.
    cold_bot = _FakeBot(
        config_overrides={"plugin_registry_url": "https://fail.example/reg.json"},
        session=_FakeSession(lambda u, h, t: _FakeResponse(status=503, text="down")),
    )
    cold_cog = Plugins(cold_bot)
    asyncio.run(cold_cog.populate_registry())
    assert cold_cog.registry == {}
    assert cold_cog.registry_errors

    # Successful load followed by total failure keeps previous registry.
    bot = _FakeBot(config_overrides={"plugin_registry_url": reg_file.as_uri()})
    cog = Plugins(bot)
    asyncio.run(cog.populate_registry())
    assert "alpha" in cog.registry
    assert cog.registry_errors == {}

    bot.config["plugin_registry_url"] = "https://fail.example/reg.json"
    bot.session = _FakeSession(lambda u, h, t: aiohttp.ClientError("boom"))
    asyncio.run(cog.populate_registry())
    assert "alpha" in cog.registry
    assert "https://fail.example/reg.json" in cog.registry_errors


def test_plugins_cog_registry_plugins_only_with_custom_registry(tmp_path):
    reg_file = tmp_path / "custom.json"
    reg_file.write_text(json.dumps({"allowed": {"repository": "owner/repo"}}), encoding="utf-8")

    bot = _FakeBot(
        config_overrides={
            "plugin_registry_url": reg_file.as_uri(),
            "registry_plugins_only": True,
        }
    )
    cog = Plugins(bot)
    cog._ready_event.set()
    asyncio.run(cog.populate_registry())

    ctx = _FakeContext()
    plugin = asyncio.run(cog.parse_user_input(ctx, "allowed", check_version=True))
    assert plugin is not None
    assert str(plugin) == "owner/repo/allowed@stable"

    rejected = asyncio.run(cog.parse_user_input(ctx, "other/repo/unlisted"))
    assert rejected is None
    assert len(ctx.sent) == 1
    assert "not in the registry" in ctx.sent[0]["embed"].description


def test_plugins_registry_empty_and_error_embeds(tmp_path):
    # Intentionally empty registry.
    bot = _FakeBot(config_overrides={"plugin_registry_url": "NONE"})
    cog = Plugins(bot)
    ctx = _FakeContext()
    asyncio.run(cog.plugins_registry.callback(cog, ctx))
    assert len(ctx.sent) == 1
    assert "empty" in ctx.sent[0]["embed"].description.lower()
    assert ctx.sent[0]["embed"].color == bot.main_color

    # Fetch error with empty registry.
    bot_err = _FakeBot(
        config_overrides={"plugin_registry_url": "https://fail.example/reg.json"},
        session=_FakeSession(lambda u, h, t: _FakeResponse(status=500, text="err")),
    )
    cog_err = Plugins(bot_err)
    ctx_err = _FakeContext()
    asyncio.run(cog_err.plugins_registry.callback(cog_err, ctx_err))
    assert len(ctx_err.sent) == 1
    assert "failed to load" in ctx_err.sent[0]["embed"].description.lower()
    assert ctx_err.sent[0]["embed"].color == bot_err.error_color

    # Compact view matches.
    ctx_compact = _FakeContext()
    asyncio.run(cog.plugins_registry_compact.callback(cog, ctx_compact))
    assert "empty" in ctx_compact.sent[0]["embed"].description.lower()
    ctx_compact_err = _FakeContext()
    asyncio.run(cog_err.plugins_registry_compact.callback(cog_err, ctx_compact_err))
    assert "failed to load" in ctx_compact_err.sent[0]["embed"].description.lower()


def test_plugins_registry_single_plugin_index_zero_and_minimal_metadata(tmp_path, monkeypatch):
    reg_file = tmp_path / "single.json"
    reg_file.write_text(json.dumps({"alpha": {"repository": "owner/repo"}}), encoding="utf-8")

    captured = []

    class _FakePaginator:
        def __init__(self, ctx, *embeds):
            self.ctx = ctx
            self.embeds = embeds
            self.current = 0
            captured.append(self)

        async def run(self):
            return None

    monkeypatch.setattr(plugins_module, "EmbedPaginatorSession", _FakePaginator)

    bot = _FakeBot(
        config_overrides={
            "plugin_registry_url": reg_file.as_uri(),
            "plugin_registry_extra_urls": "https://broken.example/reg.json",
        },
        session=_FakeSession(lambda u, h, t: _FakeResponse(status=500, text="err")),
    )
    cog = Plugins(bot)

    # Lookup by first plugin name (index 0).
    ctx_name = _FakeContext()
    asyncio.run(cog.plugins_registry.callback(cog, ctx_name, plugin_name="alpha"))
    assert len(captured) == 1
    assert captured[-1].current == 0
    embed = captured[-1].embeds[0]
    assert embed.author["name"] == "alpha"
    assert embed.description == "No description provided."
    assert "failed to load" in embed.footer["text"].lower()

    # Lookup by page number 1 (index 0).
    ctx_page = _FakeContext()
    asyncio.run(cog.plugins_registry.callback(cog, ctx_page, plugin_name=1))
    assert len(captured) == 2
    assert captured[-1].current == 0

    # Compact view handles minimal metadata + partial-failure footer.
    ctx_compact = _FakeContext()
    asyncio.run(cog.plugins_registry_compact.callback(cog, ctx_compact))
    assert len(captured) == 3
    compact_embed = captured[-1].embeds[0]
    assert "No description provided." in compact_embed.description
    assert "failed to load" in compact_embed.footer["text"].lower()

    # Unknown name still returns not-found embed.
    ctx_missing = _FakeContext()
    asyncio.run(cog.plugins_registry.callback(cog, ctx_missing, plugin_name="nonexistent"))
    assert len(ctx_missing.sent) == 1
    assert "could not find" in ctx_missing.sent[0]["embed"].description.lower()


def test_plugins_add_and_update_refresh_registry(monkeypatch):
    bot = _FakeBot(config_overrides={"plugins": ["owner/repo/a@stable", "owner/repo/b@stable"]})
    cog = Plugins(bot)
    cog._ready_event.set()

    calls = {"populate": 0, "parse": 0, "update": 0}

    async def fake_populate():
        calls["populate"] += 1

    async def fake_parse(ctx, plugin_name, check_version=False):
        calls["parse"] += 1
        return None

    async def fake_update(ctx, plugin_name):
        calls["update"] += 1

    monkeypatch.setattr(cog, "populate_registry", fake_populate)
    monkeypatch.setattr(cog, "parse_user_input", fake_parse)
    monkeypatch.setattr(cog, "update_plugin", fake_update)

    ctx = _FakeContext()
    asyncio.run(cog.plugins_add.callback(cog, ctx, plugin_name="alpha"))
    assert calls["populate"] == 1
    assert calls["parse"] == 1

    calls["populate"] = 0
    asyncio.run(cog.plugins_update.callback(cog, ctx, plugin_name=None))
    assert calls["populate"] == 1
    assert calls["update"] == 2


def test_no_new_registry_subcommands():
    command_names = {cmd.name for cmd in Plugins.plugins_registry.commands}
    assert command_names == {"compact"}
