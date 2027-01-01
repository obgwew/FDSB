# Copyright (C) 2026 obgwew
# SPDX-License-Identifier: AGPL-3.0-or-later

# main_app/core_fdsb/engine_FDScript/definitions.py

# Commands Triggers.
KNOWN_COMMANDS: set[str] = {
    # a
    "abs",
    "addBotReactions", "addButton", "addMessageReactions", "addSelectMenuOption", "addTimestamp", "addUserReactions",
    "and", "author", "authorAvatar", "authorIcon", "authorID",
    "authorName", "authorServerAvatar", "authorURL", "awaitInput", "awaitReactions",
    # b
    "ban", "blackListRoles", "blackListServer", "blackListUsers", "boostCount",
    "boostLevel", "botID", "botLeave", "botName", "break",
    "botTyping",
    # c
    "call", "ceil", "changeUsername", "channelExists", "channelID",
    "channelName", "channelType", "charCount", "checkContains", "clear", "clearReactions",
    "cloneChannel", "cloneRole", "color", "cooldown","createChannel",
    "createRole", "cropText", "customID",
    # d
    "day", "deleteChannels", "deletecommand", "deleteIn", "deleteRole",
    "description", "displayName", "div", "dm",
    # e
    "editButton", "editChannelPerms", "editChannelTopic", "editEmbed", "editEmbedIn",
    "editIn", "editMessage", "editSelectMenu", "editSelectMenuOption", "editSplitOut",
    "elif", "else", "emojiExists", "emojiName", "emoteCount", "enableDecimals", "endfor",
    "endfunc", "endif", "endwhile", "ephemeral",
    # f
    "findChannel", "findRole", "findUser", "floor", "footer", "footerIcon",
    "for", "func",
    # g
    "getBotInvent", "getCreationDateTimestamp", "getGuildVar", "getLeaderboardPosition", "getLeaderboardValue",
    "getMessage", "getServerInvite", "getSplitOutLength", "getTimestamp", "getUserStatus",
    "getUserVar", "getVar", "globalUserLeaderboard", "guildBanner", "guildID",
    "guildName", "guildVerificationLvl",
    # h
    "hour", "httpAddHeader", "httpDelete", "httpGet", "httpPatch",
    "httpPost", "httpPut", "httpResult", "httpStatus",
    # i
    "if", "image", "isAdmin", "isBooster", "isBot", "isEmojiGif",
    "isNSFW", "isNumber", "isOwner",
    # j
    "joinSplitOut",
    # k
    "kick",
    # l
    "lastBotMessageID", "lastUserMessageID", "lineCount", "log", "lastPinTimestamp",
    # m
    "math", "max", "membersCount", "mention", "mentioned", "message", "messageID",
    "min", "minute", "mod", "modifyChannel", "modifyRolePerms", "month",
    "moveChannel", "mul",
    # n
    "newSelectMenu", "not", "numberAbbreviate", "numberSeparator",
    # o
    "onlyAdmin", "onlyBotPerms", "onlyFor", "onlyIf", "onlyIn",
    "onlyNSFW", "onlyUserPerms", "or",
    # p
    "ping", "power", "pinMessage",
    # r
    "randomCategoryID", "randomChannelID", "randomGuildID", "randomint", "randomMention",
    "randomRoleID", "randomRoleMention", "randomstr", "randomUser", "randomUserID",
    "removeAllComponents", "removeButtons", "removeComponent", "removeLinks", "removeSplitOutElement",
    "repeatMessage", "replaceRegex", "replaceText", "reply", "replyIn",
    "resetGuildVar", "resetUserVar", "return", "returnBotGuildsID", "returnGetReactions", "returnGuildBansID",
    "returnGuildChannelsID", "returnGuildEmojisID", "returnGuildRolesID", "returnGuildUsersID", "roleAssign",
    "round",
    # s
    "second", "sendEmbedMessage", "sendMessage", "serverIcon", "serverLeaderboard",
    "serverOwnerID", "setBotStatus", "shardID", "sign", "sine", "setGuildVar", "setUserVar", "setVar",
    "slowmode", "sort", "splitIn", "splitOut", "sqrt", "strictArgs", "sub",
    "sum", "suppressErrors", "switch", "syncChannel", "syncMode",
    # t
    "textCount", "thumbnail", "time", "timeout", "title", "toLowercase",
    "toUppercase", "tts",
    # u
    "unban", "untimeout", "uptime", "useChannel", "usedEmoji", "userBanner",
    "userBannerColor", "userLeaderboard", "url", "unpinMessage",
    # v
    "var", "voiceUsersLimit",
    # w
    "wait", "while",
    # y
    "year",
}

CONTROL_FLOW_COMMANDS: set[str] = {
    "if", "elif", "else", "endif",
    "while", "endwhile",
    "for", "endfor",
    "break", "return",
    "and", "or",
    "onlyIf", "onlyAdmin", "log",
    "onlyUserPerms", "onlyBotPerms", "onlyNSFW", "onlyFor", "onlyIn",
}

FUNCTION_COMMANDS: set[str] = {
    "func", "endfunc", "call",
}

# Events Triggers.
EVENT_COMMANDS: set[str] = {
    # messages
    "$alwaysReply", "$messageContains", "$messageContainsAll", "$onBotMessage",
    "$awaitedCommand", "$awaitedCommandError",
    
    # members, voice, server
    "$onJoined", "$onLeave", "$onVoiceJoined", "$onVoiceLeave",
    "$onBanAdd", "$onBanRemove", "$onBoostServer",
    
    # reactions, components
    "$onReaction", "$onReactionChange", "$onInteraction",
    
    # bot
    "$onBotOnline", "$task",
}

def get_reserved_names() -> set[str]:
    return KNOWN_COMMANDS