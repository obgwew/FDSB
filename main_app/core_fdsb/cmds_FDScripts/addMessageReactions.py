# cmds_FDScripts/addMessageReactions.py
import asyncio
import discord
from FDScript import (
    ExecutionContext, Command,
    FDSyntaxError, FDLogicError, FDEnvironmentError,
    _send_error, _extract_all_emojis,
    _REACTIONS_MAX,
)


async def execute(cmd: Command, args: list[str], ctx: ExecutionContext, ch: discord.abc.Messageable) -> None:
    if len(args) < 3:
        await _send_error(ch, FDSyntaxError(
            "`$addMessageReactions` requires at least three arguments: "
            "`$addMessageReactions[channel_id; message_id; emoji; ...]`\n"
            "Example: `$addMessageReactions[$channelID; $message[1]; 👍; ✨]`"
        ))
        return

    channel_raw = ctx.resolve(args[0]).strip()
    message_raw = ctx.resolve(args[1]).strip()

    if not channel_raw.isdigit():
        await _send_error(ch, FDLogicError(
            f"`$addMessageReactions` — channel ID must be a numeric snowflake (got `{channel_raw}`)"))
        return
    if not message_raw.isdigit():
        await _send_error(ch, FDLogicError(
            f"`$addMessageReactions` — message ID must be a numeric snowflake (got `{message_raw}`)"))
        return

    resolved_text = "".join(ctx.resolve(a) for a in args[2:])
    emojis_to_add = _extract_all_emojis(resolved_text)

    if not emojis_to_add:
        await _send_error(ch, FDLogicError("`$addMessageReactions` — no valid emojis found in input"))
        return
    if len(emojis_to_add) > _REACTIONS_MAX:
        await _send_error(ch, FDLogicError(
            f"`$addMessageReactions` — too many emojis: `{len(emojis_to_add)}` (max `{_REACTIONS_MAX}`)"))
        return

    channel_id = int(channel_raw)
    message_id = int(message_raw)

    channel = ctx.bot.get_channel(channel_id)
    if channel is None:
        try:
            channel = await ctx.bot.fetch_channel(channel_id)
        except discord.NotFound:
            await _send_error(ch, FDLogicError(f"`$addMessageReactions` — channel `{channel_id}` was not found"))
            return
        except discord.Forbidden:
            await _send_error(ch, FDEnvironmentError(f"`$addMessageReactions` — the bot cannot access channel `{channel_id}`"))
            return
        except discord.HTTPException as e:
            await _send_error(ch, FDEnvironmentError(f"`$addMessageReactions` — failed to fetch channel `{channel_id}`: `{e.text}`"))
            return

    if not hasattr(channel, "fetch_message"):
        await _send_error(ch, FDLogicError(
            f"`$addMessageReactions` — channel `{channel_id}` does not hold messages (wrong channel type)"))
        return

    try:
        target = await channel.fetch_message(message_id)
    except discord.NotFound:
        await _send_error(ch, FDLogicError(
            f"`$addMessageReactions` — message `{message_id}` was not found in channel `{channel_id}`"))
        return
    except discord.Forbidden:
        await _send_error(ch, FDEnvironmentError(
            f"`$addMessageReactions` — the bot cannot read messages in channel `{channel_id}` "
            f"(needs View Channel and Read Message History)"))
        return
    except discord.HTTPException as e:
        await _send_error(ch, FDEnvironmentError(
            f"`$addMessageReactions` — failed to fetch message `{message_id}`: `{e.text}`"))
        return

    added = 0
    errors: list[str] = []

    for emoji in emojis_to_add:
        try:
            await target.add_reaction(emoji)
            added += 1
            await asyncio.sleep(0.35)
        except discord.Forbidden:
            await _send_error(ch, FDEnvironmentError(
                f"`$addMessageReactions` — bot lacks `Add Reactions` permission in channel `{channel_id}`"))
            return
        except discord.HTTPException as e:
            if e.status == 429:
                await asyncio.sleep(getattr(e, "retry_after", 1.5))
                try:
                    await target.add_reaction(emoji)
                    added += 1
                except Exception as e2:
                    errors.append(f"`{emoji}` retry failed: {e2}")
            elif e.status == 400:
                errors.append(f"`{emoji}` emoji not available to bot (maybe a custom emoji from another server?)")
            else:
                errors.append(f"`{emoji}` HTTP {e.status}: {e.text}")
        except Exception as ex:
            errors.append(f"`{emoji}` unexpected: {ex}")

    if errors:
        await _send_error(ch, FDEnvironmentError(
            "`$addMessageReactions` — some reactions failed:\n" + "\n".join(errors)))
    else:
        ctx.log_event(f"addMessageReactions → added {added} reaction(s) to message {message_id} in channel {channel_id}")