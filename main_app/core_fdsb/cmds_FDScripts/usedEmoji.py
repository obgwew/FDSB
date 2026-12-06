# cmds_FDScripts/usedEmoji.py
from FDScript import ExecutionContext, FDSyntaxError


def resolve_inline(args: list[str], ctx: ExecutionContext) -> str:
    if any(a.strip() for a in args):
        ctx._abort_with_error(FDSyntaxError("`$usedEmoji` takes no arguments: `$usedEmoji`"))
    return getattr(ctx, "_used_emoji", "")