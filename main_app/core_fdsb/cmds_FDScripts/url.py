# cmds_FDScripts/url.py
from urllib.parse import quote_plus, unquote_plus

import discord
from main_app.core_fdsb.FDScript import (
    ExecutionContext, Command,
    FDSyntaxError, FDLogicError,
    _send_error,
)

_MODES = ("encode", "decode")


def _convert(args: list[str], ctx: ExecutionContext) -> tuple[str | None, Exception | None, str]:
    if len(args) < 1 or not args[0].strip():
        return None, FDSyntaxError(
            "`$url` requires a mode: `$url[mode; text]`\n"
            "Example: `$url[encode; Hello world!!]`"
        ), ""

    mode = ctx.resolve(args[0]).strip().lower()
    if mode not in _MODES:
        return None, FDLogicError(
            f"`$url` — invalid mode `{mode}`. Valid modes: `encode`, `decode`"
        ), mode

    text = ";".join(ctx.resolve(a) for a in args[1:])

    if mode == "encode":
        return quote_plus(text), None, mode
    return unquote_plus(text), None, mode


def resolve_inline(args: list[str], ctx: ExecutionContext) -> str:
    result, err, _ = _convert(args, ctx)
    if err is not None:
        ctx._abort_with_error(err)
    return result


async def execute(cmd: Command, args: list[str], ctx: ExecutionContext, ch: discord.abc.Messageable) -> None:
    result, err, mode = _convert(args, ctx)
    if err is not None:
        await _send_error(ch, err)
        return

    if result:
        ctx.stop_typing()
        sent = await ch.send(result)
        ctx.last_bot_message = sent
    ctx.log_event(f"url [{mode}] → {len(result)} chars")