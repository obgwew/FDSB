# cmds_FDScripts/pinMessage.py
import discord
from main_app.core_fdsb.FDScript import (
    ExecutionContext, Command,
    FDSyntaxError, FDLogicError, FDEnvironmentError,
    _send_error,
)

_PIN_LIMIT_CODE = 30003


async def execute(cmd: Command, args: list[str], ctx: ExecutionContext, ch: discord.abc.Messageable) -> None:
    if len(args) != 2:
        await _send_error(ch, FDSyntaxError(
            "`$pinMessage` requires two arguments: `$pinMessage[channel_id; message_id]`\n"
            "Example: `$pinMessage[$channelID; $messageID]`"
        ))
        return

    channel_raw = ctx.resolve(args[0]).strip()
    message_raw = ctx.resolve(args[1]).strip()

    if not channel_raw.isdigit():
        await _send_error(ch, FDLogicError(
            f"`$pinMessage` — channel ID must be a numeric snowflake (got `{channel_raw}`)"
        ))
        return
    if not message_raw.isdigit():
        await _send_error(ch, FDLogicError(
            f"`$pinMessage` — message ID must be a numeric snowflake (got `{message_raw}`)"
        ))
        return

    channel_id = int(channel_raw)
    message_id = int(message_raw)

    channel = ctx.bot.get_channel(channel_id)
    if channel is None:
        try:
            channel = await ctx.bot.fetch_channel(channel_id)
        except discord.NotFound:
            await _send_error(ch, FDLogicError(
                f"`$pinMessage` — channel `{channel_id}` was not found"
            ))
            return
        except discord.Forbidden:
            await _send_error(ch, FDEnvironmentError(
                f"`$pinMessage` — the bot cannot access channel `{channel_id}`"
            ))
            return
        except discord.HTTPException as e:
            await _send_error(ch, FDEnvironmentError(
                f"`$pinMessage` — failed to fetch channel `{channel_id}`: `{e.text}`"
            ))
            return

    if not hasattr(channel, "fetch_message"):
        await _send_error(ch, FDLogicError(
            f"`$pinMessage` — channel `{channel_id}` does not hold messages (wrong channel type)"
        ))
        return

    try:
        message = await channel.fetch_message(message_id)
    except discord.NotFound:
        await _send_error(ch, FDLogicError(
            f"`$pinMessage` — message `{message_id}` was not found in channel `{channel_id}`"
        ))
        return
    except discord.Forbidden:
        await _send_error(ch, FDEnvironmentError(
            f"`$pinMessage` — the bot cannot read messages in channel `{channel_id}` "
            f"(needs View Channel and Read Message History)"
        ))
        return
    except discord.HTTPException as e:
        await _send_error(ch, FDEnvironmentError(
            f"`$pinMessage` — failed to fetch message `{message_id}`: `{e.text}`"
        ))
        return

    try:
        await message.pin()
    except discord.Forbidden:
        await _send_error(ch, FDEnvironmentError(
            f"`$pinMessage` — the bot lacks permission to pin messages in channel `{channel_id}` "
            f"(needs Manage Messages / Pin Messages)"
        ))
        return
    except discord.HTTPException as e:
        if e.code == _PIN_LIMIT_CODE:
            await _send_error(ch, FDLogicError(
                f"`$pinMessage` — channel `{channel_id}` already has the maximum of 250 pinned messages"
            ))
        else:
            await _send_error(ch, FDLogicError(
                f"`$pinMessage` — failed to pin message `{message_id}`: `{e.text}`"
            ))
        return

    ctx.log_event(f"pinMessage → pinned message {message_id} in channel {channel_id}")