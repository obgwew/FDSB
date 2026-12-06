# cmds_FDScripts/editButton.py
import discord
from FDScript import ExecutionContext, Command
from FDCore import BUTTON_STYLES, FDSyntaxError, FDLogicError, _send_error

try:
    from ..engine_FDScript.button_ops import MAX_LABEL_LEN, view_from_message, pending_views
except ImportError:
    from engine_FDScript.button_ops import MAX_LABEL_LEN, view_from_message, pending_views


def _find_button(view: discord.ui.View, target_id: str):
    for item in view.children:
        if isinstance(item, discord.ui.Button) and (item.custom_id == target_id or item.url == target_id):
            return item
    return None


def _apply(btn: discord.ui.Button, label: str, style: discord.ButtonStyle,
           style_str: str, disabled: bool, emoji: str | None) -> str | None:
    """Apply the edit. Returns an error text instead of letting Discord reject it later."""
    is_link_btn = btn.style == discord.ButtonStyle.link
    if style_str == "link" and not is_link_btn:
        return "a normal button can't be turned into a link button (and vice versa) — add a new one instead"

    if not (label and label.strip()) and not emoji:
        label = "\u200b"
    else:
        label = label or None

    btn.label = label
    btn.disabled = disabled
    btn.emoji = emoji
    if not is_link_btn:
        btn.style = style
    return None


def _channel(ctx: ExecutionContext):
    if ctx.interaction is not None and ctx.interaction.channel is not None:
        return ctx.interaction.channel
    return getattr(ctx.message, "channel", None)


def _sync_ctx_message(ctx: ExecutionContext, updated_message: discord.Message) -> None:
    if ctx.last_bot_message is not None and ctx.last_bot_message.id == updated_message.id:
        ctx.last_bot_message = updated_message
    if (
        ctx.interaction is not None
        and ctx.interaction.message is not None
        and ctx.interaction.message.id == updated_message.id
    ):
        ctx.interaction.message = updated_message


# ── Per-message batch cache ────────────────────────────────────────────
# {message_id: [message, view, dirty]} — a batch of $editButton lines becomes
# ONE edit per message, and edits on different messages no longer overwrite each other.
def _cache(ctx: ExecutionContext) -> dict:
    c = getattr(ctx, "_edit_views", None)
    if c is None:
        c = {}
        ctx._edit_views = c
    return c


def _cached_view(ctx: ExecutionContext, message: discord.Message) -> discord.ui.View:
    c = _cache(ctx)
    entry = c.get(message.id)
    if entry is None:
        entry = [message, view_from_message(message, timeout=None), False]
        c[message.id] = entry
    return entry[1]


def _mark_dirty(ctx: ExecutionContext, message_id: int) -> None:
    entry = _cache(ctx).get(message_id)
    if entry is not None:
        entry[2] = True


async def _commit(ctx: ExecutionContext, ch) -> None:
    c = _cache(ctx)
    pending = [e for e in c.values() if e[2]]
    c.clear()
    for message, view, _dirty in pending:
        try:
            updated = await message.edit(view=view)
        except discord.HTTPException as e:
            await _send_error(ch, FDLogicError(
                f"`$editButton` — failed to edit message `{message.id}`: `{e}`"
            ))
            continue
        _sync_ctx_message(ctx, updated)


def _candidate_messages(ctx: ExecutionContext) -> list[discord.Message]:
    out: list[discord.Message] = []
    seen: set[int] = set()
    for m in (
        ctx.interaction.message if ctx.interaction is not None else None,
        ctx.last_bot_message,
    ):
        if m is not None and m.id not in seen:
            seen.add(m.id)
            out.append(m)
    return out


async def _run(cmd: Command, args: list[str], ctx: ExecutionContext, ch) -> None:
    if len(args) < 3:
        await _send_error(ch, FDSyntaxError(
            "`$editButton` requires at least 3 arguments: "
            "`$editButton[ID/URL; label; style; (disabled; emoji; messageID)]`"
        ))
        return

    target_id = ctx.resolve(args[0]).strip()
    label = ctx.resolve(args[1])
    style_str = ctx.resolve(args[2]).strip().lower()
    disabled = len(args) > 3 and ctx.resolve(args[3]).strip().lower() == "yes"
    emoji = ctx.resolve(args[4]).strip() if len(args) > 4 and args[4].strip() else None
    message_id_arg = ctx.resolve(args[5]).strip() if len(args) > 5 and args[5].strip() else None

    if not target_id:
        await _send_error(ch, FDLogicError("`$editButton` — the ID/URL argument (1st arg) cannot be empty"))
        return

    if style_str not in BUTTON_STYLES:
        await _send_error(ch, FDLogicError(
            f"`$editButton` — unknown style `{style_str}`. "
            f"Valid styles: primary, secondary, success, danger, link"
        ))
        return

    if len(label) > MAX_LABEL_LEN:
        await _send_error(ch, FDLogicError(
            f"`$editButton` — the label is {len(label)} characters (max {MAX_LABEL_LEN})"
        ))
        return

    style = BUTTON_STYLES[style_str]

    # ── Case 1: explicit message ID ────────────────────────────────────
    if message_id_arg is not None:
        if not message_id_arg.isdigit():
            await _send_error(ch, FDLogicError(
                "`$editButton` — the message ID (6th arg) must be a valid snowflake (numbers only)"
            ))
            return

        channel = _channel(ctx)
        if channel is None:
            await _send_error(ch, FDLogicError(
                "`$editButton` — could not determine the channel to fetch the message from"
            ))
            return

        cached = _cache(ctx).get(int(message_id_arg))
        if cached is not None:
            target_message = cached[0]
        else:
            try:
                target_message = await channel.fetch_message(int(message_id_arg))
            except discord.NotFound:
                await _send_error(ch, FDLogicError(
                    f"`$editButton` — no message found with ID `{message_id_arg}` in this channel"
                ))
                return
            except discord.HTTPException as e:
                await _send_error(ch, FDLogicError(
                    f"`$editButton` — failed to fetch message `{message_id_arg}`: `{e}`"
                ))
                return

            if ctx.bot.user is None or target_message.author.id != ctx.bot.user.id:
                await _send_error(ch, FDLogicError(
                    "`$editButton` — the message ID (6th arg) must point to a message sent by this bot"
                ))
                return

        try:
            view = _cached_view(ctx, target_message)
        except ValueError as e:
            await _send_error(ch, FDLogicError(f"`$editButton` — {e}"))
            return

        btn = _find_button(view, target_id)
        if btn is None:
            await _send_error(ch, FDLogicError(
                f"`$editButton` — no button with ID `{target_id}` found on that message"
            ))
            return

        err = _apply(btn, label, style, style_str, disabled, emoji)
        if err:
            await _send_error(ch, FDLogicError(f"`$editButton` — {err}"))
            return
        _mark_dirty(ctx, target_message.id)
        ctx.log_event(f"$editButton → edited [{target_id}] on message {message_id_arg}")
        return

    # ── Case 2: a button still waiting to be sent (normal view or syncMode view) ──
    for view in pending_views(ctx):
        btn = _find_button(view, target_id)
        if btn is not None:
            err = _apply(btn, label, style, style_str, disabled, emoji)
            if err:
                await _send_error(ch, FDLogicError(f"`$editButton` — {err}"))
                return
            ctx.log_event(f"$editButton → edited [{target_id}] in pending view")
            return

    # ── Case 3: interaction source message, then the last message the bot sent ──
    for message in _candidate_messages(ctx):
        try:
            view = _cached_view(ctx, message)
        except ValueError as e:
            await _send_error(ch, FDLogicError(f"`$editButton` — {e}"))
            return
        btn = _find_button(view, target_id)
        if btn is None:
            continue
        err = _apply(btn, label, style, style_str, disabled, emoji)
        if err:
            await _send_error(ch, FDLogicError(f"`$editButton` — {err}"))
            return
        _mark_dirty(ctx, message.id)
        ctx.log_event(f"$editButton → edited [{target_id}] on message {message.id}")
        return

    await _send_error(ch, FDLogicError(
        f"`$editButton` — no button with ID `{target_id}` found "
        f"(nothing queued yet, and no messageID / interaction context to look in)"
    ))


async def execute(cmd: Command, args: list[str], ctx: ExecutionContext, ch: discord.abc.Messageable,
                  *, do_edit: bool = True) -> None:
    try:
        await _run(cmd, args, ctx, ch)
    finally:
        if do_edit:
            await _commit(ctx, ch)