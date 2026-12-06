# Copyright (C) 2026 obgwew
# SPDX-License-Identifier: AGPL-3.0-or-later

# main_app/core_fdsb/engine_FDScript/errors.py

import re

try:
    import discord
except Exception:
    discord = None


def _send_kwargs() -> dict:
    if discord is None:
        return {}
    return {"allowed_mentions": discord.AllowedMentions.none()}


class StopExecution(Exception):
    pass

class _FDError(Exception):
    _category: str = "Error"
    _icon: str = "❌"
    def __init__(self, message: str, line: int | None = None, col: int | None = None,
                 source_line: str | None = None):
        super().__init__(message)
        self.msg = message
        self.line = line
        self.col = col
        self.source_line = source_line

    def set_location(self, line: int | None = None, col: int | None = None,
                     source_line: str | None = None) -> "_FDError":
        if line is not None:
            self.line = line
        if col is not None:
            self.col = col
        if source_line is not None:
            self.source_line = source_line
        return self

    def location(self) -> str:
        parts = []
        if self.line is not None:
            parts.append(f"Line {self.line}")
        if self.col is not None:
            parts.append(f"Col {self.col}")
        return ", ".join(parts)

    def formatted(self) -> str:
        loc = self.location()
        if not loc:
            return self.msg
        if re.match(r'^\[(?:Line|Col)\b', self.msg):
            return self.msg
        return f"[{loc}] {self.msg}"

    def snippet(self, width: int = 160) -> str:
        if self.line is None or self.source_line is None:
            return ""
        src = self.source_line.rstrip('\r\n')
        if not src.strip():
            return ""

        col = self.col if self.col is not None else 1
        col = max(1, min(col, len(src) + 1))
        src = src.replace('```', '`\u200b``')

        if len(src) > width:
            start = max(0, col - 60)
            end = min(len(src), start + width)
            if end - start < width:
                start = max(0, end - width)
            prefix_ellipsis = '…' if start > 0 else ''
            suffix_ellipsis = '…' if end < len(src) else ''
            src = prefix_ellipsis + src[start:end] + suffix_ellipsis
            col = col - start + len(prefix_ellipsis)

        display = src.expandtabs(4)
        caret_prefix = src[:max(0, col - 1)].expandtabs(4)
        caret = ' ' * len(caret_prefix) + '^'
        return f"\n```\n{display}\n{caret}\n```"

    def display(self) -> str:
        return self.formatted() + self.snippet()

class FDSyntaxError(_FDError):
    _category = "Syntax Error"
    _icon = "🔴"

class FDLogicError(_FDError):
    _category = "Logic Error"
    _icon = "🟠"

class FDRuntimeError(_FDError):
    _category = "Runtime Error"
    _icon = "🟡"

class FDEnvironmentError(_FDError):
    _category = "Environment Error"
    _icon = "🔵"

class FDAbortScript(Exception):
    pass


def _attach_location(ch, error: _FDError) -> None:
    ctx = getattr(ch, 'ctx', None)
    if ctx is None:
        return
    try:
        current_line = getattr(ctx, 'current_line_no', None)
        line = error.line if error.line is not None else current_line
        col = error.col
        if col is None and line == current_line:
            col = getattr(ctx, 'current_col', None)
        source_line = error.source_line
        if source_line is None and line is not None:
            source_line = ctx.source_line(line)
        error.set_location(line, col, source_line)
    except Exception:
        pass


async def _send_error(ch, error) -> None:
    if isinstance(error, _FDError):
        _attach_location(ch, error)

    ctx = getattr(ch, 'ctx', None)
    if isinstance(error, _FDError):
        text = error.display()
        category = error._category
        icon = error._icon
    else:
        text = str(error)
        category = "Error"
        icon = "❌"

    if ctx is not None and getattr(ctx, 'suppress_errors', False):
        ctx.log_event(f"[suppressed] {category}: {error.formatted() if isinstance(error, _FDError) else text}")
        custom_msg = getattr(ctx, 'suppress_errors_message', None)
        if custom_msg and ch is not None:
            try:
                await ch.send(custom_msg, **_send_kwargs())
            except Exception as e:
                print(f"[FDScript Error Logger] Failed to send suppressed-error message: {e}")
        raise FDAbortScript()

    if ch is not None:
        try:
            await ch.send(f"{icon} **{category}** — {text}", **_send_kwargs())
        except Exception as e:
            print(f"[FDScript Error Logger] Failed to send error to channel: {e}")
    else:
        print(f"[FDScript Console Error] {category}: {text}")
    raise FDAbortScript()
