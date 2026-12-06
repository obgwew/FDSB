# cmds_FDScripts/randomChannelID.py
import random

import discord
from FDScript import (
    ExecutionContext, Command,
    FDSyntaxError, FDEnvironmentError,
    _send_error,
)


def _pick(ctx: ExecutionContext, args: list[str]):
    if any(a.strip() for a in args):
        return None, FDSyntaxError(
            "`$randomChannelID` — takes no arguments (syntax: `$randomChannelID`)"
        )
    guild = ctx.message.guild
    if guild is None:
        return None, FDEnvironmentError(
            "`$randomChannelID` — no server in this context (cannot be used in DMs)"
        )
    channels = [c for c in guild.channels if not isinstance(c, discord.CategoryChannel)]
    if not channels:
        return None, FDEnvironmentError(
            "`$randomChannelID` — the server has no channels"
        )
    return str(random.choice(channels).id), None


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
    ctx.log_event(f"randomChannelID → {value}")