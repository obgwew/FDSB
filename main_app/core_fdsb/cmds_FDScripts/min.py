# cmds_FDScripts/min.py
import math

from FDScript import ExecutionContext, FDSyntaxError, FDLogicError


def resolve_inline(args: list[str], ctx: ExecutionContext) -> str:
    if len(args) < 2:
        ctx._abort_with_error(FDSyntaxError(
            "`$min` — requires at least 2 arguments: `$min[1; 2; ...]`"
        ))

    values = []
    for arg in args:
        text = ctx.resolve(arg).strip()
        try:
            number = float(text)
        except ValueError:
            number = math.nan
        if not math.isfinite(number):
            ctx._abort_with_error(FDLogicError(f"`$min` — invalid number: `{text}`"))
        values.append(number)

    result = ctx._format_number(min(values))
    ctx.log_event(f"min → {result}")
    return result