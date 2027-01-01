# cmds_FDScripts/shardID.py
from FDScript import ExecutionContext, FDSyntaxError, FDLogicError


def resolve_inline(args: list[str], ctx: ExecutionContext) -> str:
    if len(args) > 1:
        ctx._abort_with_error(FDSyntaxError(
            "`$shardID` — accepts at most 1 argument: `$shardID[(Guild ID)]`"
        ))

    guild_id = ctx.resolve(args[0]).strip() if args else ""

    if not guild_id and not args:
        guild_id = ctx.builtins.get("guildID", "DM")
        if guild_id == "DM":
            ctx.log_event("shardID → 0 (DM)")
            return "0"

    if not (guild_id.isascii() and guild_id.isdigit()):
        ctx._abort_with_error(FDLogicError(f"`$shardID` — invalid guild ID: `{guild_id}`"))

    shard_count = ctx.bot.shard_count or 1
    result = str((int(guild_id) >> 22) % shard_count)
    ctx.log_event(f"shardID → {result}")
    return result