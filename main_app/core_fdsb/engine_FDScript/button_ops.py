# Copyright (C) 2026 obgwew
# SPDX-License-Identifier: AGPL-3.0-or-later

# main_app/core_fdsb/engine_FDScript/button_ops.py
# Shared button/view mechanics for $addButton, $editButton and syncMode.

import discord

MAX_BUTTONS_PER_MESSAGE = 25
MAX_BUTTONS_PER_ROW = 5
MAX_ROWS = 5
MAX_LABEL_LEN = 80
MAX_CUSTOM_ID_LEN = 100
MAX_URL_LEN = 512


def item_row(item) -> int:
    """The row an item really sits in (explicit .row, else the one discord.py assigned)."""
    row = getattr(item, "row", None)
    if row is None:
        row = getattr(item, "_rendered_row", None)
    return row if row is not None else 0


_SELECT_CLASSES: dict = {}
for _ct_name, _cls_name in (
    ("string_select", "Select"),
    ("user_select", "UserSelect"),
    ("role_select", "RoleSelect"),
    ("mentionable_select", "MentionableSelect"),
    ("channel_select", "ChannelSelect"),
):
    _ct = getattr(discord.ComponentType, _ct_name, None)
    _cls = getattr(discord.ui, _cls_name, None)
    if _ct is not None and _cls is not None:
        _SELECT_CLASSES[_ct] = _cls


def view_from_message(message: discord.Message, *, timeout=None) -> discord.ui.View:
    """Rebuild a View from a message while keeping the REAL row of every component.

    discord.ui.View.from_message() can re-pack items (row=None -> auto placement),
    which silently changes the layout the moment you add/edit a button.
    Raises ValueError for component types it cannot rebuild (so nothing is dropped silently).
    """
    view = discord.ui.View(timeout=timeout)
    for row_idx, action_row in enumerate(message.components):
        children = getattr(action_row, "children", None)
        if children is None:
            children = [action_row]
        for component in children:
            ctype = getattr(component, "type", None)
            if ctype == discord.ComponentType.button:
                item = discord.ui.Button.from_component(component)
            elif ctype in _SELECT_CLASSES:
                item = _SELECT_CLASSES[ctype].from_component(component)
            else:
                raise ValueError(f"unsupported component type on that message: {ctype}")
            item.row = row_idx
            view.add_item(item)
    return view


def next_free_row(view: discord.ui.View, new_line: bool, width: int = 1) -> int | None:
    """Row for the next item. Counts every item (buttons AND selects) by its width."""
    items = list(view.children)
    if not items:
        return 0
    used: dict[int, int] = {}
    for it in items:
        r = item_row(it)
        used[r] = used.get(r, 0) + getattr(it, "width", 1)
    last_row = max(used)
    if not new_line and used[last_row] + width <= MAX_BUTTONS_PER_ROW:
        return last_row
    nxt = last_row + 1
    return nxt if nxt < MAX_ROWS else None


def sync_active(ctx) -> bool:
    """Same condition ctx.get_dest() uses to hand out the syncMode collector."""
    return bool(
        ctx.sync_mode
        and not ctx._sync_flushing
        and (ctx.interaction is not None
             or (ctx._channel_override is None and getattr(ctx, "dm_target", None) is None))
    )


def get_pending_view(ctx, create: bool = True):
    """The view buttons should be added to right now.
    In syncMode everything lives in ONE view (ctx._sync_view), so newLine yes/no
    is counted across the whole message instead of per $addButton chain."""
    if sync_active(ctx):
        if ctx._sync_view is None and create:
            ctx._sync_view = discord.ui.View(timeout=None)
        if ctx._sync_view is not None:
            ctx._sync_used = True
        return ctx._sync_view
    if ctx.view is None and create:
        ctx.view = discord.ui.View(timeout=None)
    return ctx.view


def pending_views(ctx) -> list:
    """Every not-yet-sent view that currently holds components."""
    out = []
    for v in (ctx.view, ctx._sync_view):
        if v is not None and getattr(v, "children", None) and all(v is not o for o in out):
            out.append(v)
    return out