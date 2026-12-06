# Copyright (C) 2026 obgwew
# SPDX-License-Identifier: AGPL-3.0-or-later

# -*- coding: utf-8 -*-
# main_app/version.py
from __future__ import annotations

import json
from pathlib import Path


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def get_app_version() -> str:
    root = _project_root()
    for name in ("version.txt", "VERSION", "version.json"):
        path = root / name
        if not path.exists():
            continue
        try:
            text = path.read_text(encoding="utf-8").strip()
            if not text:
                continue
            if name.endswith(".json"):
                data = json.loads(text)
                value = str(data.get("version", "")).strip()
                if value:
                    return value.lstrip("vV")
            else:
                return text.lstrip("vV")
        except Exception:
            pass


def get_app_version_display() -> str:
    return f"v{get_app_version()}"


APP_VERSION = get_app_version()
