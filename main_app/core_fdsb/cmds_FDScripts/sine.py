# cmds_FDScripts/sine.py
import math
from decimal import Decimal, ROUND_HALF_UP

from FDScript import ExecutionContext, FDSyntaxError, FDLogicError


def resolve_inline(args: list[str], ctx: ExecutionContext) -> str:
    if len(args) not in (1, 2):
        ctx._abort_with_error(FDSyntaxError(
            "`$sine` — requires 1 or 2 arguments: `$sine[Number;(Unit)]`"
        ))

    text = ctx.resolve(args[0]).strip()
    try:
        number = float(text)
    except ValueError:
        number = math.nan
    if not math.isfinite(number):
        ctx._abort_with_error(FDLogicError(f"`$sine` — invalid number: `{text}`"))

    unit = ctx.resolve(args[1]).strip().lower() if len(args) == 2 else "rad"
    if unit not in ("rad", "deg"):
        ctx._abort_with_error(FDLogicError(f"`$sine` — unit must be `rad` or `deg` (got `{unit}`)"))

    if unit == "deg":
        number = math.radians(math.fmod(number, 360))

    value = Decimal(repr(round(math.sin(number), 12)))
    if not ctx.decimals_enabled:
        value = value.quantize(Decimal(1), rounding=ROUND_HALF_UP)

    result = format(value, "f")
    if "." in result:
        result = result.rstrip("0").rstrip(".")
    if result == "-0":
        result = "0"

    ctx.log_event(f"sine → {result}")
    return result