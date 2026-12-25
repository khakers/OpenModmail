from typing import Optional

from discord.ext import commands
from discord.ext.commands.view import StringView

from core.models import HostingMethod, PermissionLevel, getLogger

logger = getLogger(__name__)


def resolve_command_chain(bot, command_text: str) -> list[commands.Command]:
    """Resolve a command text string into its command/subcommand chain."""
    view = StringView(command_text)
    view.skip_ws()
    word = view.get_word().lower()
    if not word:
        return []

    cmd = bot.all_commands.get(word)
    if cmd is None:
        return []

    chain = [cmd]
    while isinstance(cmd, commands.Group):
        view.skip_ws()
        next_word = view.get_word().lower()
        if not next_word:
            break
        sub = cmd.all_commands.get(next_word)
        if sub is None:
            break
        chain.append(sub)
        cmd = sub

    return chain


def validate_internal_command(
    bot,
    command_text: str,
    max_level: PermissionLevel,
    *,
    forbid_eval: bool = False,
) -> Optional[str]:
    """Validate that an internally invoked command exists and stays within max_level."""
    view = StringView(command_text)
    view.skip_ws()
    first = view.get_word().lower()
    chain = resolve_command_chain(bot, command_text)
    if not chain:
        return f"Command `{first}` does not exist."

    for cmd in chain:
        if forbid_eval and cmd.qualified_name == "eval":
            return "Command `eval` cannot be used here."
        perm = bot.command_perm(cmd.qualified_name)
        if perm is PermissionLevel.INVALID:
            return f"Command `{cmd.qualified_name}` does not have a valid permission level."
        if perm > max_level:
            return (
                f"Command `{cmd.qualified_name}` requires `{perm.name}` permission, "
                f"which exceeds the allowed `{max_level.name}` limit."
            )

    return None


def has_permissions_predicate(
    permission_level: PermissionLevel = PermissionLevel.REGULAR,
):
    async def predicate(ctx):
        return await check_permissions(ctx, ctx.command.qualified_name)

    predicate.permission_level = permission_level
    return predicate


def has_permissions(permission_level: PermissionLevel = PermissionLevel.REGULAR):
    """
    A decorator that checks if the author has the required permissions.

    Parameters
    ----------

    permission_level : PermissionLevel
        The lowest level of permission needed to use this command.
        Defaults to REGULAR.

    Examples
    --------
    ::
        @has_permissions(PermissionLevel.OWNER)
        async def setup(ctx):
            await ctx.send('Success')
    """

    return commands.check(has_permissions_predicate(permission_level))


async def check_permissions(ctx, command_name) -> bool:
    """Logic for checking permissions for a command for a user"""
    permission_level = ctx.bot.command_perm(command_name)

    internal_max_level = getattr(ctx, "_internal_max_permission_level", None)
    if internal_max_level is not None:
        if permission_level is PermissionLevel.INVALID:
            logger.warning(
                "Invalid permission level for command %s during internal invocation; denying.",
                command_name,
            )
            return False
        if getattr(ctx, "_menu_invoked", False) and command_name == "eval":
            logger.warning("Denying eval invocation from thread creation menu.")
            return False
        return permission_level <= internal_max_level

    if await ctx.bot.is_owner(ctx.author) or ctx.author.id == ctx.bot.user.id:
        # Bot owner(s) (and creator) has absolute power over the bot
        return True

    if permission_level is PermissionLevel.INVALID:
        logger.warning("Invalid permission level for command %s; denying.", command_name)
        return False

    if (
        permission_level is not PermissionLevel.OWNER
        and ctx.channel.permissions_for(ctx.author).administrator
        and ctx.guild == ctx.bot.modmail_guild
    ):
        # Administrators have permission to all non-owner commands in the Modmail Guild
        logger.debug("Allowed due to administrator.")
        return True

    command_permissions = ctx.bot.config["command_permissions"]
    checkables = {*getattr(ctx.author, "roles", ()), ctx.author}

    if command_name in command_permissions:
        # -1 is for @everyone
        if -1 in command_permissions[command_name] or any(
            str(check.id) in command_permissions[command_name] for check in checkables
        ):
            return True

    level_permissions = ctx.bot.config["level_permissions"]

    for level in PermissionLevel:
        if level >= permission_level and level.name in level_permissions:
            # -1 is for @everyone
            if -1 in level_permissions[level.name] or any(
                str(check.id) in level_permissions[level.name] for check in checkables
            ):
                return True
    return False


def thread_only():
    """
    A decorator that checks if the command
    is being ran within a Modmail thread.
    """

    async def predicate(ctx):
        """
        Parameters
        ----------
        ctx : Context
            The current discord.py `Context`.

        Returns
        -------
        Bool
            `True` if the current `Context` is within a Modmail thread.
            Otherwise, `False`.
        """
        return ctx.thread is not None

    predicate.fail_msg = "This is not a Modmail thread."
    return commands.check(predicate)


def github_token_required(ignore_if_not_heroku=False):
    """
    A decorator that ensures github token
    is set
    """

    async def predicate(ctx):
        if ignore_if_not_heroku and ctx.bot.hosting_method != HostingMethod.HEROKU:
            return True
        else:
            return ctx.bot.config.get("github_token")

    predicate.fail_msg = (
        "You can only use this command if you have a "
        "configured `GITHUB_TOKEN`. Get a "
        "personal access token from developer settings."
    )
    return commands.check(predicate)


def updates_enabled():
    """
    A decorator that ensures
    updates are enabled
    """

    async def predicate(ctx):
        return not ctx.bot.config["disable_updates"]

    predicate.fail_msg = (
        "Updates are disabled on this bot instance. "
        "View `?config help disable_updates` for "
        "more information."
    )
    return commands.check(predicate)
