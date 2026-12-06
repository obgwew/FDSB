# cmds_FDScripts/awaitReactions.py
import discord
from FDScript import (
    ExecutionContext, Command,
    FDSyntaxError, FDLogicError, FDEnvironmentError,
    _send_error, _extract_all_emojis,
)
from main_app.core_fdsb.event_FDScripts.onReaction import register_wait, emoji_key


async def execute(cmd: Command, args: list[str], ctx: ExecutionContext, ch: discord.abc.Messageable) -> None:
    if len(args) < 2 or len(args) % 2 != 0:
        await _send_error(ch, FDSyntaxError(
            "`$awaitReactions` requires (name; emoji) pairs: `$awaitReactions[name; emoji; name; emoji; ...]`\n"
            "Example: `$awaitReactions[yes; ✅; no; ❌]`"
        ))
        return

    bot_msg = ctx.last_bot_message
    if bot_msg is None:
        await _send_error(ch, FDEnvironmentError(
            "`$awaitReactions` — no bot message was sent yet in this script execution"))
        return
    if not getattr(bot_msg, "id", 0):
        await _send_error(ch, FDEnvironmentError(
            "`$awaitReactions` — the message could not be sent, so there is nothing to await reactions on"))
        return

    user = ctx.interaction.user if getattr(ctx, "interaction", None) else getattr(ctx.message, "author", None)
    if user is None:
        await _send_error(ch, FDEnvironmentError("`$awaitReactions` — cannot determine the user who runs this script"))
        return

    bindings: list[tuple[str, str]] = []
    seen_keys: set[str] = set()
    for i in range(0, len(args), 2):
        name = ctx.resolve(args[i]).strip()
        emoji_raw = ctx.resolve(args[i + 1]).strip()
        if not name:
            await _send_error(ch, FDLogicError(
                f"`$awaitReactions` — command name #{i // 2 + 1} cannot be empty"))
            return
        found = _extract_all_emojis(emoji_raw)
        if len(found) != 1:
            await _send_error(ch, FDLogicError(
                f"`$awaitReactions` — expected exactly one valid emoji for `{name}` (got `{emoji_raw}`)"))
            return
        key = emoji_key(found[0])
        if key in seen_keys:
            await _send_error(ch, FDLogicError(
                f"`$awaitReactions` — emoji `{emoji_raw}` is used more than once"))
            return
        seen_keys.add(key)
        bindings.append((name, found[0]))

    channel_id = getattr(getattr(bot_msg, "channel", None), "id", None) or ctx.message.channel.id
    register_wait(channel_id, bot_msg.id, user.id, bindings)
    ctx.log_event(f"awaitReactions → awaiting {len(bindings)} reaction(s) on message {bot_msg.id} "
                  f"({', '.join(n for n, _ in bindings)})")