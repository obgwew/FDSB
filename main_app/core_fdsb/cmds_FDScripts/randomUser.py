# cmds_FDScripts/randomUser.py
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
            "`$randomUser` — takes no arguments (syntax: `$randomUser`)"
        )
    guild = ctx.message.guild
    if guild is None:
        return None, FDEnvironmentError(
            "`$randomUser` — no server in this context (cannot be used in DMs)"
        )
    members = guild.members
    if not members:
        return None, FDEnvironmentError(
            "`$randomUser` — the server has no cached members "
            "(check that the Server Members intent is enabled)"
        )
    return random.choice(members).name, None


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
    ctx.log_event(f"randomUser → {value!r}")