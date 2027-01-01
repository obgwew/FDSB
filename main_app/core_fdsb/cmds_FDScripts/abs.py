# cmds_FDScripts/abs.py
import re

from FDScript import ExecutionContext, FDSyntaxError, FDLogicError


_NUMBER_RE = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")

def resolve_inline(args: list[str], ctx: ExecutionContext) -> str:
    if len(args) != 1:
        ctx._abort_with_error(FDSyntaxError(
            "`$abs` — requires exactly 1 argument: `$abs[Number]`"
        ))

    value = ctx.resolve(args[0]).strip()
    if not _NUMBER_RE.fullmatch(value):
        ctx._abort_with_error(FDLogicError(
            f"`$abs` — invalid number: `{value}`"
        ))

    result = value.lstrip("+-")
    ctx.log_event(f"abs → {result}")
    return result