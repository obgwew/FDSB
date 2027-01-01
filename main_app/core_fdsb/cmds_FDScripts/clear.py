# cmds_FDScripts/clear.py
import re
from datetime import timedelta

import discord
from FDScript import (
    ExecutionContext, Command,
    FDSyntaxError, FDLogicError, FDRuntimeError, FDEnvironmentError,
    _send_error, _CLEAR_DEFAULT, _CLEAR_MAX,
)

_SCAN_CAP   = 200
_BULK_AGE   = timedelta(days=14) - timedelta(minutes=5)
_USER_RE    = re.compile(r'^(?:<@!?(\d{15,25})>|(\d{15,25}))$')
_TRUE_WORDS  = {"true", "yes", "1", "on"}
_FALSE_WORDS = {"false", "no", "0", "off"}

_URL_RE           = re.compile(r'https?://\S+', re.IGNORECASE)
_CUSTOM_EMOJI_RE  = re.compile(r'<a?:\w{2,32}:\d{15,25}>')
_UNICODE_EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B50\u2B55\u231A\u231B\u23E9-\u23F3\u23F8-\u23FA]"
)
_IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tiff", ".avif", ".heic")

def _is_image_attachment(a) -> bool:
    ct = (getattr(a, "content_type", None) or "").lower()
    if ct:
        return ct.startswith("image/")
    return (getattr(a, "filename", "") or "").lower().endswith(_IMAGE_EXT)


def _f_images(m) -> bool:
    if any(_is_image_attachment(a) for a in m.attachments):
        return True
    return any(getattr(e, "type", None) == "image" for e in m.embeds)


def _f_emoji(m) -> bool:
    c = m.content or ""
    return bool(_CUSTOM_EMOJI_RE.search(c) or _UNICODE_EMOJI_RE.search(c))


_FILTERS = {
    "all":       lambda m: True,
    "mentions":  lambda m: bool(m.mentions or m.role_mentions or m.mention_everyone),
    "images":    _f_images,
    "files":     lambda m: bool(m.attachments),
    "stickers":  lambda m: bool(m.stickers),
    "links":     lambda m: bool(_URL_RE.search(m.content or "")),
    "embeds":    lambda m: bool(m.embeds),
    "reactions": lambda m: bool(m.reactions),
    "emoji":     _f_emoji,
    "bot":       lambda m: m.author.bot,
    "human":     lambda m: not m.author.bot,
    "webhook":   lambda m: m.webhook_id is not None,
    "system":    lambda m: m.is_system(),
    "replies":   lambda m: m.type is discord.MessageType.reply,
    "text":      lambda m: bool((m.content or "").strip())
                           and not (m.attachments or m.embeds or m.stickers),
    "voice":     lambda m: bool(getattr(m.flags, "voice", False)),
    "edited":    lambda m: m.edited_at is not None,
}

_FILTER_NAMES = " ".join(f"`{n}`" for n in _FILTERS)


def _matches(msg, filters: list[str]) -> bool:
    return any(_FILTERS[f](msg) for f in filters)

def _target_channel(ctx: ExecutionContext):
    override = getattr(ctx, "_channel_override", None)
    if override is not None:
        return override
    if ctx.interaction is not None:
        return ctx.interaction.channel
    return ctx.message.channel if ctx.message is not None else None


def _trigger_anchor(ctx: ExecutionContext, channel):
    if ctx.interaction is not None or ctx.message is None:
        return None
    mid = getattr(ctx.message, "id", 0)
    if not mid or getattr(ctx.message.channel, "id", None) != getattr(channel, "id", None):
        return None
    return discord.Object(id=mid)


async def _delete_messages(channel, msgs: list) -> int:
    cutoff = discord.utils.utcnow() - _BULK_AGE
    recent = [m for m in msgs if m.created_at > cutoff]
    old    = [m for m in msgs if m.created_at <= cutoff]
    done = 0

    for i in range(0, len(recent), 100):
        chunk = recent[i:i + 100]
        if len(chunk) == 1:
            try:
                await chunk[0].delete()
            except discord.NotFound:
                continue
        else:
            await channel.delete_messages(chunk)
        done += len(chunk)

    for m in old:
        try:
            await m.delete()
            done += 1
        except discord.NotFound:
            pass
    return done

async def execute(cmd: Command, args: list[str], ctx: ExecutionContext, ch: discord.abc.Messageable) -> None:
    if len(args) > 4:
        await _send_error(ch, FDSyntaxError(
            f"`$clear` — takes at most 4 arguments "
            f"`$clear[Amount;User/Bot ID;Filter;Remove pinned]`, got {len(args)}"
        ))
        return

    raw = [ctx.resolve(a).strip() for a in args] + [""] * (4 - len(args))
    raw_amount, raw_user, raw_filter, raw_pinned = raw

    if not raw_amount:
        amount = _CLEAR_DEFAULT
    else:
        if not re.fullmatch(r"-?\d+", raw_amount):
            await _send_error(ch, FDLogicError(
                f"`$clear` — expected an integer between `1` and `{_CLEAR_MAX}`, got: `{raw_amount}`"
            ))
            return
        amount = int(raw_amount)
        if amount < 1:
            await _send_error(ch, FDLogicError(
                f"`$clear` — amount must be at least `1`, got: `{amount}`"
            ))
            return
        if amount > _CLEAR_MAX:
            await _send_error(ch, FDLogicError(
                f"`$clear` — amount `{amount}` exceeds the maximum allowed (`{_CLEAR_MAX}`)"
            ))
            return

    user_id = None
    if raw_user:
        m = _USER_RE.match(raw_user)
        if not m:
            await _send_error(ch, FDLogicError(
                f"`$clear` — invalid user ID or mention: `{raw_user}`"
            ))
            return
        user_id = int(m.group(1) or m.group(2))

    filters = ["all"]
    if raw_filter:
        names = [p.strip().lower() for p in raw_filter.split(",")]
        for name in names:
            if not name:
                await _send_error(ch, FDLogicError(
                    f"`$clear` — empty filter name in: `{raw_filter}`. Valid filters: {_FILTER_NAMES}"
                ))
                return
            if name not in _FILTERS:
                await _send_error(ch, FDLogicError(
                    f"`$clear` — unknown filter `{name}`. Valid filters: {_FILTER_NAMES}"
                ))
                return
        filters = names

    remove_pinned = False
    if raw_pinned:
        word = raw_pinned.lower()
        if word in _TRUE_WORDS:
            remove_pinned = True
        elif word in _FALSE_WORDS:
            remove_pinned = False
        else:
            await _send_error(ch, FDLogicError(
                f"`$clear` — `remove pinned` must be `true` or `false`, got: `{raw_pinned}`"
            ))
            return

    channel = _target_channel(ctx)
    guild   = getattr(channel, "guild", None)
    if channel is None or guild is None or not hasattr(channel, "delete_messages"):
        await _send_error(ch, FDEnvironmentError(
            "`$clear` — can only be used in a server channel (not in DMs)"
        ))
        return

    perms = channel.permissions_for(guild.me)
    if not perms.manage_messages or not perms.read_message_history:
        await _send_error(ch, FDEnvironmentError(
            "`$clear` — bot needs `Manage Messages` and `Read Message History` in this channel"
        ))
        return

    try:
        found = []
        async for msg in channel.history(limit=_SCAN_CAP, before=_trigger_anchor(ctx, channel)):
            if user_id is not None and msg.author.id != user_id:
                continue
            if msg.pinned and not remove_pinned:
                continue
            if not _matches(msg, filters):
                continue
            found.append(msg)
            if len(found) >= amount:
                break
        deleted = await _delete_messages(channel, found) if found else 0
    except discord.Forbidden:
        ctx.log_event("clear → ✗ no permission")
        await _send_error(ch, FDEnvironmentError(
            "`$clear` — bot lacks `Manage Messages` permission in this channel"
        ))
        return
    except discord.HTTPException as e:
        ctx.log_event(f"clear → ✗ HTTP error: {e.status}")
        await _send_error(ch, FDRuntimeError(
            f"`$clear` — Discord API error: `{e.text}`"
        ))
        return

    scope = f"user {user_id}" if user_id is not None else "everyone"
    pins  = "pinned included" if remove_pinned else "pinned kept"
    ctx.log_event(
        f"clear [{amount}; {scope}; filter={','.join(filters)}; {pins}] → deleted {deleted} message(s)"
    )