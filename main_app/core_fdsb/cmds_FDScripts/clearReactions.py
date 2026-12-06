# cmds_FDScripts/clearReactions.py
import discord
from FDScript import (
    ExecutionContext, Command,
    FDSyntaxError, FDLogicError, FDEnvironmentError,
    _send_error, _extract_all_emojis,
)

_ALL = "!all"


async def execute(cmd: Command, args: list[str], ctx: ExecutionContext, ch: discord.abc.Messageable) -> None:
    if len(args) != 3:
        await _send_error(ch, FDSyntaxError(
            "`$clearReactions` requires three arguments: `$clearReactions[channel_id; message_id; emoji]`\n"
            "Example: `$clearReactions[$channelID; $message; ✅]` or `$clearReactions[$channelID; $message; !all]`"
        ))
        return

    channel_raw = ctx.resolve(args[0]).strip()
    message_raw = ctx.resolve(args[1]).strip()
    emoji_raw   = ctx.resolve(args[2]).strip()

    if not channel_raw.isdigit():
        await _send_error(ch, FDLogicError(
            f"`$clearReactions` — channel ID must be a numeric snowflake (got `{channel_raw}`)"))
        return
    if not message_raw.isdigit():
        await _send_error(ch, FDLogicError(
            f"`$clearReactions` — message ID must be a numeric snowflake (got `{message_raw}`)"))
        return
    if not emoji_raw:
        await _send_error(ch, FDLogicError(
            "`$clearReactions` — emoji cannot be empty (use an emoji or `!all`)"))
        return

    clear_all = emoji_raw.lower() == _ALL
    emoji = None
    if not clear_all:
        found = _extract_all_emojis(emoji_raw)
        if len(found) != 1:
            await _send_error(ch, FDLogicError(
                f"`$clearReactions` — expected exactly one valid emoji or `!all` (got `{emoji_raw}`)"))
            return
        emoji = found[0]

    channel_id = int(channel_raw)
    message_id = int(message_raw)

    channel = ctx.bot.get_channel(channel_id)
    if channel is None:
        try:
            channel = await ctx.bot.fetch_channel(channel_id)
        except discord.NotFound:
            await _send_error(ch, FDLogicError(f"`$clearReactions` — channel `{channel_id}` was not found"))
            return
        except discord.Forbidden:
            await _send_error(ch, FDEnvironmentError(f"`$clearReactions` — the bot cannot access channel `{channel_id}`"))
            return
        except discord.HTTPException as e:
            await _send_error(ch, FDEnvironmentError(f"`$clearReactions` — failed to fetch channel `{channel_id}`: `{e.text}`"))
            return

    if not hasattr(channel, "fetch_message"):
        await _send_error(ch, FDLogicError(
            f"`$clearReactions` — channel `{channel_id}` does not hold messages (wrong channel type)"))
        return

    try:
        message = await channel.fetch_message(message_id)
    except discord.NotFound:
        await _send_error(ch, FDLogicError(
            f"`$clearReactions` — message `{message_id}` was not found in channel `{channel_id}`"))
        return
    except discord.Forbidden:
        await _send_error(ch, FDEnvironmentError(
            f"`$clearReactions` — the bot cannot read messages in channel `{channel_id}` "
            f"(needs View Channel and Read Message History)"))
        return
    except discord.HTTPException as e:
        await _send_error(ch, FDEnvironmentError(
            f"`$clearReactions` — failed to fetch message `{message_id}`: `{e.text}`"))
        return

    try:
        if clear_all:
            await message.clear_reactions()
        else:
            await message.clear_reaction(emoji)
    except discord.Forbidden:
        await _send_error(ch, FDEnvironmentError(
            f"`$clearReactions` — the bot lacks `Manage Messages` in channel `{channel_id}`"))
        return
    except discord.NotFound:
        await _send_error(ch, FDLogicError(
            f"`$clearReactions` — emoji `{emoji}` was not found on message `{message_id}`"))
        return
    except discord.HTTPException as e:
        await _send_error(ch, FDLogicError(
            f"`$clearReactions` — failed to clear reactions: `{e.text}`"))
        return

    ctx.log_event(f"clearReactions → cleared {'all reactions' if clear_all else emoji} "
                  f"on message {message_id} in channel {channel_id}")