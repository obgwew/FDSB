# cmds_FDScripts/addButton.py
import discord

from FDScript import ExecutionContext, Command
from FDCore import BUTTON_STYLES, FDSyntaxError, FDLogicError, _send_error

try:
    from ..engine_FDScript.button_ops import (
        MAX_BUTTONS_PER_MESSAGE, MAX_BUTTONS_PER_ROW, MAX_ROWS,
        MAX_LABEL_LEN, MAX_CUSTOM_ID_LEN, MAX_URL_LEN,
        next_free_row, view_from_message, get_pending_view,
    )
except ImportError:
    from engine_FDScript.button_ops import (
        MAX_BUTTONS_PER_MESSAGE, MAX_BUTTONS_PER_ROW, MAX_ROWS,
        MAX_LABEL_LEN, MAX_CUSTOM_ID_LEN, MAX_URL_LEN,
        next_free_row, view_from_message, get_pending_view,
    )


def _build_button(is_link: bool, url_or_id: str, label: str, style: discord.ButtonStyle,
                  disabled: bool, emoji: str | None, row: int) -> discord.ui.Button:
    if is_link:
        return discord.ui.Button(label=label, url=url_or_id, disabled=disabled, emoji=emoji, row=row)
    return discord.ui.Button(custom_id=url_or_id, label=label, style=style, disabled=disabled, emoji=emoji, row=row)


def _has_duplicate_id(view: discord.ui.View, custom_id: str) -> bool:
    return any(
        isinstance(item, discord.ui.Button) and item.custom_id == custom_id
        for item in view.children
    )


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


async def _edit_target_with_button(ch, ctx: ExecutionContext, target_message: discord.Message,
                                   existing_view: discord.ui.View, btn: discord.ui.Button) -> bool:
    try:
        existing_view.add_item(btn)
    except ValueError as e:
        await _send_error(ch, FDLogicError(f"`$addButton` — could not place the button: `{e}`"))
        return False
    try:
        updated_message = await target_message.edit(view=existing_view)
    except discord.HTTPException as e:
        await _send_error(ch, FDLogicError(
            f"`$addButton` — failed to edit message `{target_message.id}`: `{e}`"
        ))
        return False
    _sync_ctx_message(ctx, updated_message)
    return True


async def execute(cmd: Command, args: list[str], ctx: ExecutionContext, ch: discord.abc.Messageable) -> None:
    if len(args) < 4:
        await _send_error(ch, FDSyntaxError(
            "`$addButton` requires at least 4 arguments: "
            "`$addButton[newLine; ID/URL; label; style; (disabled; emoji; messageID)]`"
        ))
        return

    new_line = ctx.resolve(args[0]).strip().lower() == "yes"
    url_or_id = ctx.resolve(args[1]).strip()
    label = ctx.resolve(args[2])
    style_str = ctx.resolve(args[3]).strip().lower()
    disabled = len(args) > 4 and ctx.resolve(args[4]).strip().lower() == "yes"
    emoji = ctx.resolve(args[5]).strip() if len(args) > 5 and args[5].strip() else None
    message_id_arg = ctx.resolve(args[6]).strip() if len(args) > 6 and args[6].strip() else None

    if not label.strip() and not emoji:
        label = "\u200b"
        _log_label = f"{url_or_id} (blank label)"
    else:
        _log_label = label or url_or_id

    if style_str not in BUTTON_STYLES:
        await _send_error(ch, FDLogicError(
            f"`$addButton` — unknown style `{style_str}`. "
            f"Valid styles: primary, secondary, success, danger, link"
        ))
        return

    is_link = style_str == "link"

    if not url_or_id:
        await _send_error(ch, FDLogicError(
            "`$addButton` — the ID/URL argument (2nd arg) cannot be empty"
        ))
        return

    if is_link and not (url_or_id.startswith("http://") or url_or_id.startswith("https://")):
        await _send_error(ch, FDLogicError(
            "`$addButton` — link buttons need a URL starting with http:// or https://"
        ))
        return

    if len(label) > MAX_LABEL_LEN:
        await _send_error(ch, FDLogicError(
            f"`$addButton` — the label is {len(label)} characters (max {MAX_LABEL_LEN})"
        ))
        return

    if is_link and len(url_or_id) > MAX_URL_LEN:
        await _send_error(ch, FDLogicError(f"`$addButton` — the URL is too long (max {MAX_URL_LEN})"))
        return

    if not is_link and len(url_or_id) > MAX_CUSTOM_ID_LEN:
        await _send_error(ch, FDLogicError(
            f"`$addButton` — the button ID is {len(url_or_id)} characters (max {MAX_CUSTOM_ID_LEN})"
        ))
        return

    style = BUTTON_STYLES[style_str]

    # ── Case 1: attach to an existing message sent by the bot ──────────
    if message_id_arg is not None:
        if not message_id_arg.isdigit():
            await _send_error(ch, FDLogicError(
                "`$addButton` — the message ID (7th arg) must be a valid snowflake (numbers only)"
            ))
            return

        channel = _channel(ctx)
        if channel is None:
            await _send_error(ch, FDLogicError(
                "`$addButton` — could not determine the channel to fetch the message from"
            ))
            return

        try:
            target_message = await channel.fetch_message(int(message_id_arg))
        except discord.NotFound:
            await _send_error(ch, FDLogicError(
                f"`$addButton` — no message found with ID `{message_id_arg}` in this channel"
            ))
            return
        except discord.HTTPException as e:
            await _send_error(ch, FDLogicError(
                f"`$addButton` — failed to fetch message `{message_id_arg}`: `{e}`"
            ))
            return

        if ctx.bot.user is None or target_message.author.id != ctx.bot.user.id:
            await _send_error(ch, FDLogicError(
                "`$addButton` — the message ID (7th arg) must point to a message sent by this bot"
            ))
            return

        try:
            existing_view = view_from_message(target_message, timeout=None)
        except ValueError as e:
            await _send_error(ch, FDLogicError(f"`$addButton` — {e}"))
            return

        if len(existing_view.children) >= MAX_BUTTONS_PER_MESSAGE:
            await _send_error(ch, FDLogicError(
                f"`$addButton` — that message already has {MAX_BUTTONS_PER_MESSAGE} buttons"
            ))
            return

        if not is_link and _has_duplicate_id(existing_view, url_or_id):
            await _send_error(ch, FDLogicError(
                f"`$addButton` — duplicate custom_id `{url_or_id}` on that message"
            ))
            return

        row = next_free_row(existing_view, new_line)
        if row is None:
            await _send_error(ch, FDLogicError(
                f"`$addButton` — that message has no room left "
                f"(max {MAX_ROWS} rows × {MAX_BUTTONS_PER_ROW} buttons)"
            ))
            return

        btn = _build_button(is_link, url_or_id, label, style, disabled, emoji, row)
        if not await _edit_target_with_button(ch, ctx, target_message, existing_view, btn):
            return

        ctx.log_event(f"$addButton → attached [{_log_label}] to message {message_id_arg} (row {row})")
        return

    # ── Case 2: queue into the pending view of the message being built ─
    # (in syncMode this is the ONE shared view, so newLine is counted globally)
    view = get_pending_view(ctx)

    if len(view.children) >= MAX_BUTTONS_PER_MESSAGE:
        await _send_error(ch, FDLogicError(
            f"`$addButton` — a message can have at most {MAX_BUTTONS_PER_MESSAGE} buttons"
        ))
        return

    if not is_link and _has_duplicate_id(view, url_or_id):
        await _send_error(ch, FDLogicError(
            f"`$addButton` — duplicate custom_id `{url_or_id}` in the same message"
        ))
        return

    row = next_free_row(view, new_line)
    if row is None:
        await _send_error(ch, FDLogicError(
            f"`$addButton` — no room left "
            f"(max {MAX_ROWS} rows × {MAX_BUTTONS_PER_ROW} buttons)"
        ))
        return

    btn = _build_button(is_link, url_or_id, label, style, disabled, emoji, row)
    try:
        view.add_item(btn)
    except ValueError as e:
        await _send_error(ch, FDLogicError(f"`$addButton` — could not place the button: `{e}`"))
        return

    ctx.log_event(f"$addButton → queued [{_log_label}] style={style_str} id={url_or_id} row={row}")