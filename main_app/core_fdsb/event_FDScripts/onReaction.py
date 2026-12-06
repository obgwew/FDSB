# main_app/core_fdsb/event_FDScripts/onReaction.py
#
# Event:  #PREFIX:$onReaction[name]
#   Fires when the user who ran the script reacts to the bot message that was
#   registered by `$awaitReactions[name; emoji; ...]` with the matching emoji.
#
# Behavior (mirrors the awaited-reactions rules of the wiki):
#   - waits are kept in memory, keyed by message ID -> they vanish on restart;
#   - only the user who ran `$awaitReactions` can trigger it;
#   - when one awaited emoji is used the whole wait is consumed, so the others
#     stop working (group behavior); other emojis / other users do not consume it;
#   - inside the script: `$authorID`/`$authorName`/`$mention` = the reacting user,
#     `$channelID`/`$guildID` = where the reaction happened, `$messageID` = the
#     reacted message, `$usedEmoji` = the emoji used, `$message` = "" .
#   - matching scripts run sequentially, oldest file first.
import os
import re

import discord

from main_app.core_fdsb.event_FDScripts._event_scan import (
    iter_event_files, extract_bracket_content,
)

_PREFIX = "#prefix:$onreaction["
_CUSTOM_RE = re.compile(r'<a?:\w+:(\d+)>')

# message_id -> {"channel_id": int, "user_id": int, "names": {emoji_key: name}}
_WAITS: dict[int, dict] = {}

# Set to False once everything works.
_DEBUG = True


def _dbg(msg: str) -> None:
    if _DEBUG:
        print(f"[onReaction] {msg}")


def emoji_key(value) -> str:
    """Normalise an emoji (unicode, `<:n:id>`, `n:id`, or a bare ID) to a comparison key."""
    s = str(value).strip().replace("\ufe0f", "")
    m = _CUSTOM_RE.fullmatch(s)
    if m:
        return m.group(1)
    if ":" in s and s.rsplit(":", 1)[-1].isdigit():
        return s.rsplit(":", 1)[-1]
    return s


def _payload_key(pe: discord.PartialEmoji) -> str:
    return str(pe.id) if pe.id else (pe.name or "").replace("\ufe0f", "")


def register_wait(channel_id: int, message_id: int, user_id: int,
                  bindings: list[tuple[str, object]]) -> None:
    """Register (or replace) the wait for a message. bindings = [(name, emoji), ...]"""
    _WAITS[message_id] = {
        "channel_id": channel_id,
        "user_id": user_id,
        "names": {emoji_key(e): name for name, e in bindings},
    }
    _dbg(f"wait registered: message={message_id} user={user_id} names={_WAITS[message_id]['names']}")


class _ReactionMessage:
    """Fake discord.Message: author is the REACTING user, channel is the real one."""

    def __init__(self, message_id: int, channel, guild, author):
        self.id = message_id
        self.channel = channel
        self.guild = guild
        self.author = author
        self.content = ""


async def _get_channel(bot: discord.Client, channel_id: int):
    ch = bot.get_channel(channel_id)
    if ch is not None:
        return ch
    try:
        return await bot.fetch_channel(channel_id)
    except Exception:
        return None


def _matching_scripts(events_dir: str, name: str) -> list[str]:
    wanted = name.replace(" ", "").lower()
    found: list[tuple[float, str]] = []
    for fname, script_text, first_line_norm in iter_event_files(events_dir):
        first_line_norm = first_line_norm.lstrip("\ufeff")   # tolerate a UTF-8 BOM
        _dbg(f"scan {fname}: first line = {first_line_norm!r}")
        if not first_line_norm.startswith(_PREFIX):
            continue
        if extract_bracket_content(first_line_norm) != wanted:
            _dbg(f"  -> prefix ok but name {extract_bracket_content(first_line_norm)!r} != {wanted!r}")
            continue
        fpath = os.path.join(events_dir, fname)
        try:
            ctime = os.path.getctime(fpath)
        except OSError:
            ctime = os.path.getmtime(fpath)
        found.append((ctime, script_text))
    found.sort(key=lambda t: t[0])
    return [s for _, s in found]


async def handle_event(payload: discord.RawReactionActionEvent, bot: discord.Client,
                       events_dir: str) -> bool:
    wait = _WAITS.get(payload.message_id)
    if wait is None:
        _dbg(f"reaction on message {payload.message_id}: no wait registered "
             f"(known: {list(_WAITS)})")
        return False
    if bot.user and payload.user_id == bot.user.id:
        return False
    if payload.user_id != wait["user_id"]:
        _dbg(f"ignored: user {payload.user_id} is not the awaited user {wait['user_id']}")
        return False

    key = _payload_key(payload.emoji)
    name = wait["names"].get(key)
    if name is None:
        _dbg(f"ignored: emoji key {key!r} not in {list(wait['names'])}")
        return False

    _WAITS.pop(payload.message_id, None)  # consumed: the other awaited emojis stop working

    scripts = _matching_scripts(events_dir, name)
    _dbg(f"matched name={name!r}; scripts found in {events_dir}: {len(scripts)}")
    if not scripts:
        return False

    channel = await _get_channel(bot, payload.channel_id)
    if channel is None:
        print(f"[onReaction] channel {payload.channel_id} not reachable")
        return False

    guild = getattr(channel, "guild", None)
    author = payload.member
    if author is None:
        author = bot.get_user(payload.user_id)
        if author is None:
            try:
                author = await bot.fetch_user(payload.user_id)
            except Exception:
                print(f"[onReaction] user {payload.user_id} not reachable")
                return False

    from main_app.core_fdsb.Server import set_fgs_state, STATE_SYNCING
    from main_app.core_fdsb.FDScript import Interpreter, ExecutionContext
    set_fgs_state(STATE_SYNCING)

    ran = False
    for script_text in scripts:
        try:
            fake = _ReactionMessage(payload.message_id, channel, guild, author)
            ctx = ExecutionContext(message=fake, bot=bot, is_event=True)
            ctx.builtins["messageID"] = str(payload.message_id)
            ctx._used_emoji = str(payload.emoji)
            await Interpreter(script_text).run(ctx)
            ran = True
            _dbg("script executed")
        except Exception as e:
            import traceback
            print(f"[onReaction Event Error] : {e}")
            traceback.print_exc()
    return ran