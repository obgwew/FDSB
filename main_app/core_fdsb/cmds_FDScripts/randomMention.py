# cmds_FDScripts/randomMention.py
import random

import discord
from FDScript import (
    ExecutionContext, Command,
    FDSyntaxError, FDEnvironmentError,
    _send_error,
)


def _pick(ctx: ExecutionContext, args: list[str]):
    """Return (value, error). Exactly one of them is None."""
    if any(a.strip() for a in args):
        return None, FDSyntaxError(
            "`$randomMention` — takes no arguments (syntax: `$randomMention`)"
        )
    guild = ctx.message.guild
    if guild is None:
        return None, FDEnvironmentError(
            "`$randomMention` — no server in this context (cannot be used in DMs)"
        )
    members = guild.members
    if not members:
        return None, FDEnvironmentError(
            "`$randomMention` — the server has no cached members "
            "(check that the Server Members intent is enabled)"
        )
    return random.choice(members).mention, None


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
    ctx.log_event(f"randomMention → {value}")