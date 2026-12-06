# cmds_FDScripts/randomGuildID.py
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
            "`$randomGuildID` — takes no arguments (syntax: `$randomGuildID`)"
        )
    guilds = ctx.bot.guilds
    if not guilds:
        return None, FDEnvironmentError(
            "`$randomGuildID` — the bot is not in any server"
        )
    return str(random.choice(guilds).id), None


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
    ctx.log_event(f"randomGuildID → {value}")