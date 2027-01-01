# cmds_FDScripts/isEmojiGif.py
from FDScript import ExecutionContext, FDSyntaxError, FDLogicError


def resolve_inline(args: list[str], ctx: ExecutionContext) -> str:
    if len(args) != 1:
        ctx._abort_with_error(FDSyntaxError(
            "`$isEmojiGif` — requires exactly 1 argument: `$isEmojiGif[Emoji ID]`"
        ))

    emoji_id = ctx.resolve(args[0]).strip()
    if not (emoji_id.isascii() and emoji_id.isdigit()):
        ctx._abort_with_error(FDLogicError(
            f"`$isEmojiGif` — invalid emoji ID: `{emoji_id}`"
        ))

    emoji = ctx.bot.get_emoji(int(emoji_id))
    if emoji is None:
        ctx._abort_with_error(FDLogicError(
            f"`$isEmojiGif` — emoji `{emoji_id}` not found in the bot's servers"
        ))

    result = "true" if emoji.animated else "false"
    ctx.log_event(f"isEmojiGif → {result}")
    return result