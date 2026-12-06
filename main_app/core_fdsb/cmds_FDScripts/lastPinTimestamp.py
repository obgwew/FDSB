# cmds_FDScripts/lastPinTimestamp.py
import discord
from main_app.core_fdsb.FDScript import (
    ExecutionContext,
    FDSyntaxError, FDEnvironmentError,
    _send_error,
)


def _channel_of(ctx: ExecutionContext):
    msg = getattr(ctx, "message", None)
    return getattr(msg, "channel", None)


async def prefetch(args: list[str], ctx: ExecutionContext, dest) -> None:
    if any(a.strip() for a in args):
        await _send_error(dest, FDSyntaxError(
            "`$lastPinTimestamp` takes no arguments: `$lastPinTimestamp`"
        ))
        return

    channel = _channel_of(ctx)
    if channel is None or not hasattr(channel, "pins"):
        await _send_error(dest, FDEnvironmentError(
            "`$lastPinTimestamp` — the current channel does not support pinned messages"
        ))
        return

    cache = getattr(ctx, "_last_pin_ts", None)
    if cache is None:
        cache = ctx._last_pin_ts = {}

    try:
        newest = None
        async for m in channel.pins(limit=1):
            newest = m
            break
    except TypeError:
        await _send_error(dest, FDEnvironmentError(
            "`$lastPinTimestamp` — requires discord.py 2.6 or newer (pin timestamps are not available)"
        ))
        return
    except discord.Forbidden:
        await _send_error(dest, FDEnvironmentError(
            "`$lastPinTimestamp` — the bot needs View Channel and Read Message History in this channel"
        ))
        return
    except discord.HTTPException as e:
        await _send_error(dest, FDEnvironmentError(
            f"`$lastPinTimestamp` — failed to fetch pinned messages: `{e.text}`"
        ))
        return

    pinned_at = getattr(newest, "pinned_at", None) if newest is not None else None
    cache[channel.id] = str(int(pinned_at.timestamp())) if pinned_at else ""


def resolve_inline(args: list[str], ctx: ExecutionContext) -> str:
    channel = _channel_of(ctx)
    cache = getattr(ctx, "_last_pin_ts", None) or {}
    if channel is None or channel.id not in cache:
        ctx._abort_with_error(FDEnvironmentError(
            "`$lastPinTimestamp` — value was not loaded. Write it as `$lastPinTimestamp[]` "
            "(with empty brackets) so the engine can fetch it first."
        ))
    return cache[channel.id]