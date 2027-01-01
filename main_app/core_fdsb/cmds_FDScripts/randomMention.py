# cmds_FDScripts/randomMention.py
import random

import discord
from FDScript import (
    ExecutionContext, Command,
    FDSyntaxError, FDLogicError, FDEnvironmentError,
    _send_error,
)

_TYPES = {
    "users": "users", "user": "users", "humans": "users", "human": "users",
    "bots": "bots", "bot": "bots",
    "all": "all", "everyone": "all",
}


def _pick(ctx: ExecutionContext, args: list[str]):
    """Return (value, error). Exactly one of them is None."""
    if len(args) > 1:
        return None, FDSyntaxError(
            "`$randomMention` — takes at most 1 argument "
            "(syntax: `$randomMention[(users|bots|all)]`)"
        )
    raw = ctx.resolve(args[0]).strip().lower() if args else ""
    kind = _TYPES.get(raw) if raw else "users"
    if kind is None:
        return None, FDLogicError(
            f"`$randomMention` — invalid type `{raw}`. Use `users`, `bots` or `all`"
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
    if kind == "users":
        members = [m for m in members if not m.bot]
    elif kind == "bots":
        members = [m for m in members if m.bot]
    if not members:
        return None, FDEnvironmentError(
            f"`$randomMention` — no matching members found for type `{kind}`"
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
    ctx.log_event(f"randomMention → {value!r}")