# cmds_FDScripts/serverOwnerID.py
# Syntax: $serverOwnerID[(Guild ID)]
#   Returns the user ID of the owner of the given server.
#   When the Guild ID is omitted, the current server is used.
import discord
from FDScript import (
    ExecutionContext, Command,
    FDSyntaxError, FDLogicError, FDEnvironmentError,
    _send_error,
)


def _get_owner_id(ctx: ExecutionContext, args: list[str]):
    """Return (owner_id, error). Exactly one of them is None."""
    if len(args) > 1:
        return None, FDSyntaxError(
            "`$serverOwnerID` — takes at most 1 argument "
            "(syntax: `$serverOwnerID[(Guild ID)]`)"
        )
    guild_id = ctx.resolve(args[0]).strip() if args else ""

    if guild_id:
        if not guild_id.isdigit():
            return None, FDLogicError(
                f"`$serverOwnerID` — guild ID must be a numeric snowflake (got `{guild_id}`)"
            )
        guild = ctx.bot.get_guild(int(guild_id))
        if guild is None:
            return None, FDLogicError(
                f"`$serverOwnerID` — the bot is not in a server with ID `{guild_id}`"
            )
    else:
        guild = ctx.message.guild
        if guild is None:
            return None, FDEnvironmentError(
                "`$serverOwnerID` — no server in this context "
                "(cannot be used in DMs without a guild ID)"
            )

    if guild.owner_id is None:
        return None, FDEnvironmentError(
            f"`$serverOwnerID` — the owner of server `{guild.id}` is unknown"
        )
    return str(guild.owner_id), None


def resolve_inline(args: list[str], ctx: ExecutionContext) -> str:
    value, err = _get_owner_id(ctx, args)
    if err is not None:
        ctx._abort_with_error(err)
    return value or ""


async def execute(cmd: Command, args: list[str], ctx: ExecutionContext, ch: discord.abc.Messageable) -> None:
    value, err = _get_owner_id(ctx, args)
    if err is not None:
        await _send_error(ch, err)
        return

    ctx.stop_typing()
    await ch.send(value)
    ctx.log_event(f"serverOwnerID → {value}")