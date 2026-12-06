# cmds_FDScripts/randomCategoryID.py
import random

import discord
from FDScript import (
    ExecutionContext, Command,
    FDSyntaxError, FDLogicError, FDEnvironmentError,
    _send_error,
)


def _pick(ctx: ExecutionContext, args: list[str]):
    if len(args) > 1:
        return None, FDSyntaxError(
            "`$randomCategoryID` — takes at most 1 argument "
            "(syntax: `$randomCategoryID[(Guild ID)]`)"
        )
    guild_id = ctx.resolve(args[0]).strip() if args else ""

    if guild_id:
        if not guild_id.isdigit():
            return None, FDLogicError(
                f"`$randomCategoryID` — guild ID must be a numeric snowflake (got `{guild_id}`)"
            )
        guild = ctx.bot.get_guild(int(guild_id))
        if guild is None:
            return None, FDLogicError(
                f"`$randomCategoryID` — the bot is not in a server with ID `{guild_id}`"
            )
    else:
        guild = ctx.message.guild
        if guild is None:
            return None, FDEnvironmentError(
                "`$randomCategoryID` — no server in this context "
                "(cannot be used in DMs without a guild ID)"
            )

    categories = guild.categories
    if not categories:
        return None, FDEnvironmentError(
            f"`$randomCategoryID` — the server `{guild.id}` has no categories"
        )
    return str(random.choice(categories).id), None


def resolve_inline(args: list[str], ctx: ExecutionContext) -> str:
    value, err = _pick(ctx, args)
    if err is not None:
        ctx._abort_with_error(err)
    return value or ""


async def execute(cmd: Command, args: list[str], ctx: ExecutionContext, ch: discord.abc.Messageable) -> None:
    value, err = _pick(ctx, args)
    if err is not None:
        await _send_error(ch, err)
        return
    ctx.stop_typing()
    await ch.send(value)
    ctx.log_event(f"randomCategoryID → {value}")