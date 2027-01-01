# cmds_FDScripts/sign.py
import math

from FDScript import ExecutionContext, FDSyntaxError, FDLogicError


def resolve_inline(args: list[str], ctx: ExecutionContext) -> str:
    if len(args) != 1:
        ctx._abort_with_error(FDSyntaxError(
            "`$sign` — requires exactly 1 argument: `$sign[Number]`"
        ))

    text = ctx.resolve(args[0]).strip()
    try:
        number = float(text)
    except ValueError:
        number = math.nan
    if not math.isfinite(number):
        ctx._abort_with_error(FDLogicError(f"`$sign` — invalid number: `{text}`"))

    result = str((number > 0) - (number < 0))
    ctx.log_event(f"sign → {result}")
    return result