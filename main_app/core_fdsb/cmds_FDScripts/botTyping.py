# cmds_FDScripts/botTyping.py
import discord
from FDScript import ExecutionContext, Command


async def _real_channel(ctx: ExecutionContext):
    if ctx.interaction is not None:
        return ctx.interaction.channel
    if ctx._channel_override is not None:
        return ctx._channel_override
    if ctx.dm_target is not None:
        return await ctx.dm_target.create_dm()
    return ctx.message.channel


async def execute(cmd: Command, args: list[str], ctx: ExecutionContext, ch: discord.abc.Messageable) -> None:
    channel = await _real_channel(ctx)
    if channel is None or not hasattr(channel, "typing"):
        ctx.log_event("botTyping → skipped (this destination has no typing indicator)")
        return
    ctx.stop_typing()
    ctx.start_typing(channel)
    ctx.log_event("botTyping → started")