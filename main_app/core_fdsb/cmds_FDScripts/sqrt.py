# cmds_FDScripts/sqrt.py
import math
from decimal import Decimal, ROUND_HALF_UP, localcontext

from FDScript import ExecutionContext, FDSyntaxError, FDLogicError


def _parse_places(arg: str, ctx: ExecutionContext) -> int:
    text = ctx.resolve(arg).strip()
    if not (text.isascii() and text.isdigit() and int(text) <= 15):
        ctx._abort_with_error(FDLogicError(
            f"`$sqrt` — Decimals must be a whole number from 0 to 15 (got `{text}`)"
        ))
    return int(text)


def _round_places(value: float, places: int) -> str:
    with localcontext() as dec:
        dec.prec = 400
        rounded = Decimal(repr(value)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    text = format(rounded.copy_abs(), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def resolve_inline(args: list[str], ctx: ExecutionContext) -> str:
    if len(args) not in (1, 2):
        ctx._abort_with_error(FDSyntaxError(
            "`$sqrt` — requires 1 or 2 arguments: `$sqrt[Number;(Decimals)]`"
        ))

    text = ctx.resolve(args[0]).strip()
    try:
        number = float(text)
    except ValueError:
        number = math.nan
    if not math.isfinite(number):
        ctx._abort_with_error(FDLogicError(f"`$sqrt` — invalid number: `{text}`"))
    if number < 0:
        ctx._abort_with_error(FDLogicError("`$sqrt` — the input number can't be negative"))

    root = math.sqrt(number)

    if len(args) == 2:
        result = _round_places(root, _parse_places(args[1], ctx))
    else:
        if not ctx.decimals_enabled:
            root = float(math.floor(root + 0.5))
        result = ctx._format_number(root)

    ctx.log_event(f"sqrt → {result}")
    return result