# Copyright (C) 2026 obgwew
# SPDX-License-Identifier: AGPL-3.0-or-later

# main_app/core_fdsb/engine_FDScript/dev_guard.py

import os

_CACHE = {"mtime": None, "data": {}}

HTTP_COMMANDS = frozenset({
    "httpget", "httppost", "httpput", "httppatch", "httpdelete", "httpaddheader",
})
LOOP_COMMANDS = frozenset({"while", "for"})


def _settings_path() -> str:
    try:
        from main_app.settings_app import _SETTINGS_PATH
        return _SETTINGS_PATH
    except Exception:
        return ""


def _load_settings() -> dict:
    path = _settings_path()
    mtime = None
    if path:
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            mtime = None

    if mtime == _CACHE["mtime"] and (mtime is not None or _CACHE["data"]):
        return _CACHE["data"]

    try:
        from main_app.settings_app import load_settings
        data = load_settings() or {}
    except Exception:
        data = {}

    _CACHE["mtime"] = mtime
    _CACHE["data"] = data
    return data


def _flag(key: str, default: bool = False) -> bool:
    try:
        return bool(_load_settings().get(key, default))
    except Exception:
        return default


def _translate(key: str, **kwargs) -> str:
    try:
        from main_app.langs._translations import Translations
        from main_app.settings_app import get_current_lang
        text = Translations.get(key, get_current_lang())
    except Exception:
        text = key

    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text


def developer_mode_enabled() -> bool:
    return _flag("developer_mode", False)


def loops_blocked() -> bool:
    return developer_mode_enabled() and _flag("dev_block_loops", False)


def http_blocked() -> bool:
    return developer_mode_enabled() and _flag("dev_block_http", False)


def scripts_blocked() -> bool:
    return developer_mode_enabled() and _flag("dev_block_scripts", False)


def is_loop_command(name: str) -> bool:
    return (name or "").strip().lower() in LOOP_COMMANDS


def is_command_blocked(name: str) -> bool:
    if not developer_mode_enabled():
        return False

    cmd = (name or "").strip().lower()
    if not cmd:
        return False

    if http_blocked() and cmd in HTTP_COMMANDS:
        return True
    return False


def blocked_command_message(name: str) -> str:
    return _translate("dev_blocked_command", name=f"${name}")


def blocked_loops_message() -> str:
    return _translate("dev_blocked_loops")


def blocked_scripts_message() -> str:
    return _translate("dev_blocked_scripts")
