# main_app/core_fdsb/event_FDScripts/onReactionChange.py
import os
import re

import discord

from main_app.core_fdsb.FDScript import Interpreter
from main_app.core_fdsb.FDCore import ExecutionContext
from main_app.core_fdsb.event_FDScripts._event_scan import iter_event_files, extract_words

_PREFIX = "#prefix:$onreactionchange["
_TYPES = {"add": "REACTION_ADD", "remove": "REACTION_REMOVE"}
_CUSTOM_EMOJI_RE = re.compile(r"<a?:\w+:(\d+)>")


class _ReactionMessage:
    """The reacted message, but with the reacting user as its author."""

    def __init__(self, channel, guild, user, message_id: int, content: str):
        self.id = message_id
        self.channel = channel
        self.guild = guild
        self.author = user
        self.content = content

    def __getattr__(self, name):
        return getattr(self.channel.get_partial_message(self.id), name)


def _emoji_matches(target: str, emoji: discord.PartialEmoji) -> bool:
    custom = _CUSTOM_EMOJI_RE.fullmatch(target)
    if custom:
        target = custom.group(1)
    if emoji.id is not None:
        return target == str(emoji.id)
    return target.replace("\ufe0f", "") == emoji.name.replace("\ufe0f", "")


def _matching_scripts(payload: discord.RawReactionActionEvent, events_dir: str) -> list[str]:
    matches = []
    for fname, script_text, first_line in iter_event_files(events_dir):
        if not first_line.startswith(_PREFIX):
            continue
        words = extract_words(first_line)
        if len(words) == 2:
            words.append("add")
        if len(words) != 3 or words[2] not in _TYPES:
            print(f"[onReactionChange] {fname}: expected [messageID; emoji; (add|remove)]")
            continue
        # the line is lower-cased; unicode emoji and IDs are unaffected
        message_id, emoji, reaction_type = words
        if _TYPES[reaction_type] != payload.event_type:
            continue
        if message_id == str(payload.message_id) and _emoji_matches(emoji, payload.emoji):
            matches.append((os.path.getctime(os.path.join(events_dir, fname)), script_text))
    matches.sort(key=lambda item: item[0])
    return [script for _, script in matches]


async def _get_user(payload, bot, guild):
    if payload.member is not None:  # only filled on add
        return payload.member
    if guild is not None:
        member = guild.get_member(payload.user_id)
        if member is not None:
            return member
        try:
            return await guild.fetch_member(payload.user_id)
        except discord.HTTPException:
            pass
    return bot.get_user(payload.user_id) or await bot.fetch_user(payload.user_id)


async def handle_event(payload: discord.RawReactionActionEvent, bot: discord.Client, events_dir: str):
    scripts = _matching_scripts(payload, events_dir)
    if not scripts:
        return

    from main_app.core_fdsb.Server import set_fgs_state, STATE_SYNCING
    set_fgs_state(STATE_SYNCING)

    guild = bot.get_guild(payload.guild_id) if payload.guild_id else None
    channel = bot.get_channel(payload.channel_id) or await bot.fetch_channel(payload.channel_id)
    user = await _get_user(payload, bot, guild)

    try:
        content = (await channel.fetch_message(payload.message_id)).content
    except discord.HTTPException:
        content = ""

    for script_text in scripts:
        ctx = ExecutionContext(bot=bot, is_event=True)
        ctx.message = _ReactionMessage(channel, guild, user, payload.message_id, content)
        ctx.builtins = {
            "authorID": str(user.id),
            "authorName": user.name,
            "botID": str(bot.user.id) if bot.user else "",
            "botName": bot.user.name if bot.user else "",
            "channelID": str(channel.id),
            "channelName": getattr(channel, "name", "DM"),
            "guildID": str(guild.id) if guild else "DM",
            "guildName": guild.name if guild else "DM",
            "mention": user.mention,
            "customID": "",
            "messageID": str(payload.message_id),
        }
        ctx._used_emoji = str(payload.emoji)
        try:
            await Interpreter(script_text).run(ctx)
        except Exception as e:
            print(f"[onReactionChange Error] : {e}")