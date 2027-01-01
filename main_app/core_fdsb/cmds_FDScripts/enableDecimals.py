# cmds_FDScripts/enableDecimals.py
import discord

from FDScript import ExecutionContext, Command, FDSyntaxError, _send_error


async def execute(cmd: Command, args: list[str], ctx: ExecutionContext, ch: discord.abc.Messageable) -> None:
    if args:
        await _send_error(ch, FDSyntaxError("`$enableDecimals` — takes no arguments"))
        return
    ctx.log_event("enableDecimals → on")