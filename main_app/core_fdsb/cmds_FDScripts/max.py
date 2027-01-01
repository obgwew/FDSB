# cmds_FDScripts/max.py
import math

from FDScript import ExecutionContext, FDSyntaxError, FDLogicError


def resolve_inline(args: list[str], ctx: ExecutionContext) -> str:
    if len(args) < 2:
        ctx._abort_with_error(FDSyntaxError(
            "`$max` — requires at least 2 arguments: `$max[1; 2; ...]`"
        ))

    values = []
    for arg in args:
        text = ctx.resolve(arg).strip()
        try:
            number = float(text)
        except ValueError:
            number = math.nan
        if not math.isfinite(number):
            ctx._abort_with_error(FDLogicError(f"`$max` — invalid number: `{text}`"))
        values.append(number)

    result = ctx._format_number(max(values))
    ctx.log_event(f"max → {result}")
    return result