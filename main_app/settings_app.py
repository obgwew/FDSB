# Copyright (C) 2026 obgwew
# SPDX-License-Identifier: AGPL-3.0-or-later

# -*- coding: utf-8 -*-
# main_app/settings_app.py . migrated to Flet 0.85.2+ / v1 API u

import os
import re
import gc
import sys
import json
import time
import colorsys
import base64
import asyncio
import weakref
from dataclasses import dataclass

import flet as ft

from main_app.langs._translations import Translations
from main_app.theme.theme_engine import (
    ThemeEngine, DEFAULT_THEME,
    CUSTOM_SURFACE, DEFAULT_CUSTOM_BG, DEFAULT_CUSTOM_CARD,
)
from main_app.version import get_app_version as _read_project_version


# ══════════════════════════════════════════════════════════════════════════════
#  Platform & storage
# ══════════════════════════════════════════════════════════════════════════════

def _get_app_icon_b64() -> str | None:
    current_dir  = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(current_dir)

    search_dirs = []
    for folder in ('icons', 'icon'):
        search_dirs += [
            os.path.join(current_dir, folder),
            os.path.join(project_root, 'main_app', folder),
            os.path.join(project_root, folder),
            os.path.join(os.getcwd(), 'main_app', folder),
        ]

    exts  = ('.png', '.jpg', '.jpeg', '.webp', '.gif')
    names = ('fdsb', 'icon', 'logo')

    for d in search_dirs:
        if not os.path.isdir(d):
            continue
        files = os.listdir(d)

        for n in names:
            for f in files:
                stem, ext = os.path.splitext(f)
                if stem.lower() == n and ext.lower() in exts:
                    return _read_b64(os.path.join(d, f))

        for f in files:
            if os.path.splitext(f)[1].lower() in exts:
                return _read_b64(os.path.join(d, f))

    print('[Settings] app icon not found in:', search_dirs)
    return None


def _read_b64(path: str) -> str | None:
    try:
        with open(path, 'rb') as fh:
            return base64.b64encode(fh.read()).decode('ascii')
    except Exception as e:
        print(f'[Settings] icon read failed ({path}): {e}')
        return None


def _get_app_version() -> str:
    try:
        return _read_project_version()
    except Exception:
        return "2.5.1"

def is_mobile() -> bool:
    return os.getenv('FLET_PLATFORM', '').lower() in ('android', 'ios')

def get_persistent_base_dir() -> str:
    storage_data = os.getenv('FLET_APP_STORAGE_DATA')
    if storage_data:
        return storage_data
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def get_app_data_dir() -> str:
    path = os.path.join(get_persistent_base_dir(), 'app_data')
    os.makedirs(path, exist_ok=True)
    return path

_SETTINGS_PATH = os.path.join(get_app_data_dir(), 'settings.json')

def load_settings() -> dict:
    try:
        with open(_SETTINGS_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}

def save_settings(patch: dict):
    data = load_settings()
    data.update(patch)
    try:
        with open(_SETTINGS_PATH, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f'[Settings] save failed: {e}')

# ── Custom accent colour (picked by the user) ─────────────────────────────────
# Stored as a hex string in settings.json and registered in ThemeEngine.accents
# under one extra key, so the engine treats it like any built-in accent.

CUSTOM_ACCENT_KEY = 'custom'
_HEX_RE = re.compile(r'^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$')

def normalize_hex(value) -> str | None:
    """'#abc' / 'abc' / '#AABBCC' / 'aabbcc'  ->  '#AABBCC', or None if invalid."""
    m = _HEX_RE.match(str(value or '').strip())
    if not m:
        return None
    h = m.group(1)
    if len(h) == 3:
        h = ''.join(ch * 2 for ch in h)
    return '#' + h.upper()

def get_custom_accent() -> str | None:
    return normalize_hex(load_settings().get('custom_accent'))

def _register_custom_accent():
    hexv = get_custom_accent()
    if not hexv:
        return
    try:
        ThemeEngine.accents[CUSTOM_ACCENT_KEY] = (hexv, 'accent_custom')
    except Exception as e:
        print(f'[Settings] custom accent registration failed: {e}')

def set_custom_accent(hexv: str) -> bool:
    hexv = normalize_hex(hexv)
    if not hexv:
        return False
    save_settings({'custom_accent': hexv})
    _register_custom_accent()
    return True

def get_custom_surface_colors() -> tuple:
    """(background, card) of the user-made theme, defaults if never edited."""
    d = load_settings()
    return (normalize_hex(d.get('custom_bg'))   or DEFAULT_CUSTOM_BG,
            normalize_hex(d.get('custom_card')) or DEFAULT_CUSTOM_CARD)

def _register_custom_surface():
    try:
        ThemeEngine.register_custom_surface(*get_custom_surface_colors())
    except Exception as e:
        print(f'[Settings] custom surface registration failed: {e}')

def set_custom_surface_color(which: str, hexv: str) -> bool:
    """which: 'bg' or 'card'."""
    hexv = normalize_hex(hexv)
    if which not in ('bg', 'card') or not hexv:
        return False
    save_settings({f'custom_{which}': hexv})
    _register_custom_surface()
    return True

def _hsv_to_hex(h: float, s: float, v: float) -> str:
    r, g, b = colorsys.hsv_to_rgb((h % 360) / 360.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return '#%02X%02X%02X' % (round(r * 255), round(g * 255), round(b * 255))

def _hex_to_hsv(hexv: str) -> tuple:
    hexv = normalize_hex(hexv) or '#5865F2'
    r, g, b = (int(hexv[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    return h * 360.0, s, v

def _on_color(hexv: str) -> str:
    """Readable text colour (black or white) on top of `hexv`."""
    hexv = normalize_hex(hexv) or '#000000'
    r, g, b = (int(hexv[i:i + 2], 16) for i in (1, 3, 5))
    return '#000000' if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else '#FFFFFF'

def _saved_theme() -> tuple:
    _register_custom_accent()
    _register_custom_surface()
    d     = load_settings()
    style = d.get('_style') or {}
    return ThemeEngine.resolve(d.get('theme', DEFAULT_THEME),
                               style.get('accent'), style.get('outline'))

def get_current_theme() -> str:
    return _saved_theme()[0]

def get_current_accent() -> str:
    return _saved_theme()[1]

def get_current_outline() -> bool:
    return _saved_theme()[2]

# ── Editor settings: live notification ────────────────────────────────────────
# The command editor subscribes here so that a change made in the settings
# screen is applied to an already-open editor immediately (instead of only on
# the next load() / on_show()).

_editor_listeners: list = []

def subscribe_editor_settings(callback):
    ref = (weakref.WeakMethod(callback) if hasattr(callback, '__self__')
           else weakref.ref(callback))
    _editor_listeners.append(ref)

def unsubscribe_editor_settings(callback):
    _editor_listeners[:] = [r for r in _editor_listeners
                            if r() is not None and r() != callback]

def _notify_editor_settings():
    alive = []
    for ref in list(_editor_listeners):
        fn = ref()
        if fn is None:
            continue
        alive.append(ref)
        try:
            fn()
        except Exception as e:
            print(f'[Settings] editor listener error: {e}')
    _editor_listeners[:] = alive

def get_syntax_highlighting() -> bool:
    """Editor syntax colors on/off (persisted, default: on)."""
    return bool(load_settings().get('syntax_highlighting', True))

def set_syntax_highlighting(enabled: bool):
    save_settings({'syntax_highlighting': bool(enabled)})
    _notify_editor_settings()

def get_show_editor_stats() -> bool:
    """Lines/characters counter above the editor (persisted, default: on)."""
    return bool(load_settings().get('show_editor_stats', True))

def set_show_editor_stats(enabled: bool):
    save_settings({'show_editor_stats': bool(enabled)})
    _notify_editor_settings()

def get_editor_autocomplete() -> bool:
    """Command suggestions popup while typing "$" (persisted, default: on)."""
    return bool(load_settings().get('editor_autocomplete', True))

def set_editor_autocomplete(enabled: bool):
    save_settings({'editor_autocomplete': bool(enabled)})
    _notify_editor_settings()

def get_editor_auto_brackets() -> bool:
    """Auto-insert the closing bracket / quote when typing [ ( { ' " (persisted, default: on)."""
    return bool(load_settings().get('editor_auto_brackets', True))

def set_editor_auto_brackets(enabled: bool):
    save_settings({'editor_auto_brackets': bool(enabled)})
    _notify_editor_settings()

def get_stay_in_editor_after_save() -> bool:
    """Keep the command editor open after pressing Save (persisted, default: on).
    Off -> the editor closes and returns to the commands list after a save."""
    return bool(load_settings().get('stay_in_editor_after_save', True))

def set_stay_in_editor_after_save(enabled: bool):
    save_settings({'stay_in_editor_after_save': bool(enabled)})
    _notify_editor_settings()

def get_silent_var_creation() -> bool:
    """Create new variables silently: no warning, script keeps running (default: off)."""
    return bool(load_settings().get('silent_var_creation', False))

def set_silent_var_creation(enabled: bool):
    save_settings({'silent_var_creation': bool(enabled)})

# ── Developer settings ────────────────────────────────────────────────────────

def get_developer_mode() -> bool:
    """Master switch for the developer section (persisted, default: off)."""
    return bool(load_settings().get('developer_mode', False))

def set_developer_mode(enabled: bool):
    save_settings({'developer_mode': bool(enabled)})

def get_developer_option(key: str, default: bool = False) -> bool:
    return bool(load_settings().get(key, default))

def set_developer_option(key: str, enabled: bool):
    save_settings({key: bool(enabled)})

INACTIVITY_MAX_MINUTES = 360

def get_inactivity_config() -> tuple:
    data = load_settings()
    enabled = bool(data.get('dev_inactivity_enabled', False))
    try:
        minutes = int(data.get('dev_inactivity_minutes', 60))
    except (TypeError, ValueError):
        minutes = 60
    return enabled, max(30, min(INACTIVITY_MAX_MINUTES, minutes))

def set_inactivity_enabled(enabled: bool):
    save_settings({'dev_inactivity_enabled': bool(enabled)})

def set_inactivity_minutes(minutes: int):
    try:
        value = int(minutes)
    except (TypeError, ValueError):
        value = 60
    save_settings({'dev_inactivity_minutes': max(30, min(INACTIVITY_MAX_MINUTES, value))})

def get_show_translation_ids() -> bool:
    return bool(load_settings().get('show_translation_ids', False))

def set_show_translation_ids(enabled: bool):
    enabled = bool(enabled)
    save_settings({'show_translation_ids': enabled})
    Translations.show_debug_ids = enabled

def init_app_settings():
    """Apply persisted app-wide preferences that are not theme-related."""
    Translations.show_debug_ids = get_show_translation_ids()

def get_current_lang() -> str:
    return (load_settings().get('lang', 'en') or 'en').lstrip('_') or 'en'

_LANG_DETAILS: dict[str, dict[str, str]] = {
    'ar': {'name': 'العربية',  'sub': 'Arabic',    'code': 'AR'},
    'en': {'name': 'English',  'sub': 'English',   'code': 'EN'},
    'fa': {'name': 'فارسی',    'sub': 'Persian',   'code': 'FA'},
    'ur': {'name': 'اردو',     'sub': 'Urdu',      'code': 'UR'},
    'fr': {'name': 'Français', 'sub': 'French',    'code': 'FR'},
    'de': {'name': 'Deutsch',  'sub': 'German',    'code': 'DE'},
    'tr': {'name': 'Türkçe',   'sub': 'Turkish',   'code': 'TR'},
    'ch': {'name': '中文',     'sub': 'Chinese',   'code': 'ZH'},
    'ru': {'name': 'Русский',  'sub': 'Russian',   'code': 'RU'},
    'pl': {'name': 'Polski',   'sub': 'Polish',    'code': 'PL'},
    'es': {'name': 'Español',  'sub': 'Spanish',   'code': 'ES'},
    'id': {'name': 'Bahasa Indonesia', 'sub': 'Indonesian', 'code': 'ID'},
    'ja': {'name': '日本語',   'sub': 'Japanese',  'code': 'JA'},
    'hi': {'name': 'हिंदी',    'sub': 'Hindi',     'code': 'HI'},
}

def available_languages() -> list:
    return [k.lstrip('_') for k in Translations.translations.keys()]

def language_info(code: str) -> dict:
    return _LANG_DETAILS.get(code, {'name': code.upper(), 'sub': code, 'code': code.upper()})

def _t(key: str) -> str:
    return Translations.get(key, get_current_lang())

def _tr(key: str, fallback: str) -> str:
    """Translation with an English fallback for keys that are not translated yet."""
    try:
        value = Translations.get(key, get_current_lang())
    except Exception:
        return fallback
    return fallback if (not value or value == key) else value

_lang_listeners: list = []

def subscribe_language(callback):
    ref = (weakref.WeakMethod(callback) if hasattr(callback, '__self__')
           else weakref.ref(callback))
    _lang_listeners.append(ref)

def unsubscribe_language(callback):
    _lang_listeners[:] = [r for r in _lang_listeners
                          if r() is not None and r() != callback]

def set_language(code: str) -> bool:
    if not code or code == get_current_lang():
        return False
    save_settings({'lang': code})
    alive = []
    for ref in list(_lang_listeners):
        fn = ref()
        if fn is None:
            continue
        alive.append(ref)
        try:
            fn(code)
        except Exception as e:
            print(f'[Settings] language listener error: {e}')
    _lang_listeners[:] = alive
    return True

def _ensure_theme_loaded():
    if not ThemeEngine.loaded:
        ThemeEngine.apply(*_saved_theme())

def theme_hex(key: str, fallback: str = '#888888') -> str:
    _ensure_theme_loaded()
    return ThemeEngine.hex(key, fallback)

def _c(key: str) -> str:
    return theme_hex(key)

def theme_data() -> dict:
    _ensure_theme_loaded()
    return ThemeEngine.data

def theme_loaded() -> bool:
    return ThemeEngine.loaded

def subscribe_theme(callback):
    _ensure_theme_loaded()
    ThemeEngine.subscribe(callback)

def unsubscribe_theme(callback):
    ThemeEngine.unsubscribe(callback)

def is_dark_theme(theme_key: str = None) -> bool:
    return ThemeEngine.is_dark(theme_key or get_current_theme())

def list_themes() -> list:
    return ThemeEngine.visible_keys

def list_accents() -> list:
    return [(k, v[0], v[1]) for k, v in ThemeEngine.accents.items()]

def preview_theme(surface: str, accent: str, outline: bool = False) -> dict:
    return ThemeEngine.preview(surface, accent, outline)

def get_theme_info(theme_key: str):
    return ThemeEngine.info(theme_key)

def init_theme():
    enforce_premium()          # the pass may have ended while the app was closed
    ThemeEngine.apply(*_saved_theme())


# ── Premium themes (unlocked by rewarded ads) ─────────────────────────────────
# The user-made surface and the custom accent are premium. Every watched ad adds
# PREMIUM_SECONDS to 'premium_until' in settings.json, with no upper limit.
PREMIUM_SECONDS = 24 * 60 * 60
_premium_label: 'weakref.ref | None' = None


def premium_left() -> float:
    """Seconds left on the pass, 0 when it is over."""
    try:
        until = float(load_settings().get('premium_until', 0))
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, until - time.time())


def add_premium_day():
    save_settings({'premium_until': time.time() + premium_left() + PREMIUM_SECONDS})


def is_premium_choice(surface: str, accent: str) -> bool:
    return surface == CUSTOM_SURFACE or accent == CUSTOM_ACCENT_KEY


def enforce_premium() -> bool:
    """Go back to the last free theme if the pass is over.
    Returns True when the theme changed."""
    if premium_left() > 0:
        return False
    surface, accent, outline = _saved_theme()
    if not is_premium_choice(surface, accent):
        return False
    free = load_settings().get('_free_theme') or {}
    if surface == CUSTOM_SURFACE:
        surface = free.get('theme') or DEFAULT_THEME
    if accent == CUSTOM_ACCENT_KEY:
        accent = free.get('accent') or next(
            k for k in ThemeEngine.accents if k != CUSTOM_ACCENT_KEY)
    apply_theme_globally(surface, accent, outline)
    return True


def premium_status() -> str:
    left = int(premium_left())
    if not left:
        return _tr('premium_locked', 'Locked. Watch an ad to unlock for 24 hours.')
    days, rest = divmod(left, 86400)
    hours, rest = divmod(rest, 3600)
    return _tr('premium_left', 'Time left: {d} d {h} h {m} min').format(
        d=days, h=hours, m=rest // 60)


def _update_premium_label():
    label = _premium_label() if _premium_label else None
    if label is None:
        return
    try:
        label.value = premium_status()
        label.update()
    except Exception:
        pass                   # the settings screen is no longer on the page


async def watch_premium(page: ft.Page, on_expired=None):
    """Run once for the whole app: ends the pass on time while it is open."""
    while True:
        left = premium_left()
        await asyncio.sleep(min(max(left, 1), 15) if left else 15)
        try:
            _update_premium_label()
            if enforce_premium():
                apply_page_theme(page)
                if on_expired:
                    on_expired()
                page.update()
        except Exception as e:
            print(f'[Premium] check failed: {e}')

def _flet_theme() -> ft.Theme:
    """Material theme built from the chosen surface + accent.

    Every native control (switches, dropdown menus, sliders, text-field
    cursors, ripples, dialogs, scrollbars ...) reads from this, so they follow
    the user's theme automatically, in every screen, without per-control colours.
    """
    accent = theme_hex('accent')
    on_acc = _on_color(accent)
    card   = theme_hex('card_bg')
    text   = theme_hex('text')
    dim    = theme_hex('text_dim')
    line   = theme_hex('card_border')
    div    = theme_hex('divider')
    field  = theme_hex('input_bg')

    scheme = ft.ColorScheme(
        primary=accent,
        on_primary=on_acc,
        secondary=accent,
        primary_container=ft.Colors.with_opacity(0.20, accent),
        on_primary_container=text,
        surface=card,
        on_surface=text,
        on_surface_variant=dim,
        surface_container=card,
        surface_container_high=field,
        outline=line,
        outline_variant=div,
    )
    return ft.Theme(
        color_scheme=scheme,
        scaffold_bgcolor=theme_hex('bg'),
        divider_color=div,
        splash_color=ft.Colors.with_opacity(0.14, accent),
        hover_color=ft.Colors.with_opacity(0.07, accent),
        highlight_color=ft.Colors.with_opacity(0.08, accent),
    )

def apply_page_theme(page: ft.Page):
    page.bgcolor = theme_hex('bg')
    page.theme_mode = ft.ThemeMode.DARK if is_dark_theme() else ft.ThemeMode.LIGHT
    t = _flet_theme()
    page.theme = t
    page.dark_theme = t

def apply_theme_globally(theme_key: str, accent: str = None, outline: bool = None):
    cur_surface, cur_accent, cur_outline = _saved_theme()
    surface, acc, out = ThemeEngine.resolve(
        theme_key, accent or cur_accent, cur_outline if outline is None else outline)

    ThemeEngine.apply(surface, acc, out)

    free = dict(load_settings().get('_free_theme') or {})
    if surface != CUSTOM_SURFACE:
        free['theme'] = surface
    if acc != CUSTOM_ACCENT_KEY:
        free['accent'] = acc

    save_settings({
        'theme':  surface,
        '_style': {'accent': acc, 'outline': out},
        '_free_theme': free,
    })


# ══════════════════════════════════════════════════════════════════════════════
#  Shared UI helpers (also imported by settings_bot.py)
# ══════════════════════════════════════════════════════════════════════════════

def _border_all(w: float, color: str) -> ft.Border:
    s = ft.BorderSide(w, color)
    return ft.Border(left=s, top=s, right=s, bottom=s)

def _soft_shadow(blur: int = 16, dy: int = 6, opacity: float = 0.10) -> ft.BoxShadow:
    return ft.BoxShadow(
        spread_radius=0,
        blur_radius=blur,
        color=ft.Colors.with_opacity(opacity, '#000000'),
        offset=ft.Offset(0, dy),
    )

def _card_container(content: ft.Control) -> ft.Container:
    return ft.Container(
        content=content,
        bgcolor=_c('card_bg'),
        border=_border_all(1, _c('card_border')),
        border_radius=14,
        padding=ft.Padding(left=16, top=14, right=16, bottom=14),
        shadow=_soft_shadow(),
    )

def _icon_chip(icon: str, bgcolor: str = None, icon_color: str = None,
               size: int = 30) -> ft.Container:
    return ft.Container(
        content=ft.Icon(icon, size=15, color=icon_color or '#FFFFFF'),
        width=size, height=size,
        border_radius=size * 0.34,
        bgcolor=bgcolor or _c('accent'),
        alignment=ft.Alignment(0, 0),
    )

def _section_title(text: str, icon: str = None) -> ft.Control:
    if not icon:
        return ft.Text(text, size=12, weight=ft.FontWeight.BOLD, color=_c('text_dim'))
    return ft.Row(
        [
            _icon_chip(icon, bgcolor=_c('bg'), icon_color=_c('accent'), size=24),
            ft.Text(text, size=13, weight=ft.FontWeight.BOLD, color=_c('text')),
        ],
        spacing=8,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def _divider() -> ft.Divider:
    return ft.Divider(color=_c('divider'), height=1)

def _themed_switch(value: bool, on_change) -> ft.Switch:
    """Switch whose on/off states both follow the active theme."""
    accent = _c('accent')
    return ft.Switch(
        value=value,
        active_color=_on_color(accent),                       # thumb when ON
        active_track_color=accent,                            # track when ON
        inactive_thumb_color=_c('text_dim'),                  # thumb when OFF
        inactive_track_color=_c('input_bg'),                  # track when OFF
        track_outline_color={
            ft.ControlState.SELECTED: accent,
            ft.ControlState.DEFAULT:  _c('card_border'),
        },
        on_change=on_change,
    )


# ── About links (shown in the "About" list at the end of the settings) ────────
APP_PRIVACY_URL = 'https://github.com/obgwew/FDSB/blob/main/PRIVACY.md'   # <- put your real privacy-policy URL here
APP_GITHUB_URL  = 'https://github.com/obgwew/FDSB'
APP_DISCORD_URL = 'https://discord.gg/y8ka8fezb5'


# ══════════════════════════════════════════════════════════════════════════════
#  Settings screen
# ══════════════════════════════════════════════════════════════════════════════

class SettingsAppScreen:

    def __init__(self, page: ft.Page, on_back: callable,
                 on_lang_change=None, on_theme_change=None):
        self._page            = page
        self._on_back         = on_back
        self._on_lang_change  = on_lang_change
        self._on_theme_change = on_theme_change

        self._lang          = get_current_lang()
        self._current_theme   = get_current_theme()
        self._current_accent  = get_current_accent()
        self._current_outline = get_current_outline()
        self._is_committing = False
        self._root: ft.Column | None = None

    # ── Layout ────────────────────────────────────────────────────────────────

    def _build_header(self) -> ft.Control:
        return ft.Container(
            content=ft.Row(
                [
                    ft.IconButton(
                        icon=ft.Icons.ARROW_BACK_ROUNDED,
                        icon_color=_c('text'),
                        on_click=lambda _: self._on_back(),
                    ),
                    ft.Text(
                        _t('tab_settings'),
                        size=20,
                        weight=ft.FontWeight.BOLD,
                        color=_c('title_bcfd'),
                        expand=True,
                    ),
                    ft.Container(
                        content=ft.Text('!', size=17, weight=ft.FontWeight.BOLD,
                                        color=_c('accent')),
                        width=32, height=32, border_radius=16,
                        border=_border_all(2, _c('accent')),
                        alignment=ft.Alignment(0, 0),
                        ink=True,
                        tooltip=_tr('app_info_tooltip', 'About & licenses'),
                        on_click=lambda _: self._open_app_info(),
                    ),
                ],
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding(left=8, top=10, right=18, bottom=10),
        )

    def _build_body(self) -> ft.Control:
        return ft.Container(
            content=ft.Column(
                [
                    self._build_language_section(),
                    self._build_design_section(),
                    self._build_editor_section(),
                    self._build_developer_section(),
                    self._build_about_section(),
                    ft.Container(height=24),
                ],
                spacing=20,
                scroll=ft.ScrollMode.AUTO,
                expand=True,
            ),
            padding=ft.Padding(left=16, top=8, right=16, bottom=0),
            expand=True,
        )

    def build(self) -> ft.Control:
        self._root = ft.Column(
            [self._build_header(), self._build_body()],
            spacing=0,
            expand=True,
        )
        return self._root

    def _rebuild(self):
        if self._root is None:
            return
        self._root.controls = [self._build_header(), self._build_body()]
        self._page.update()

    # ── App info + licenses dialog ────────────────────────────────────────────

    def _open_app_info(self):
        AppInfoDialog(self._page).show()

    # ── Language ──────────────────────────────────────────────────────────────

    def _build_language_section(self) -> ft.Control:
        return ft.Column(
            [
                _section_title(_t('general_section'), ft.Icons.TUNE_ROUNDED),
                _card_container(
                    ft.Row(
                        [
                            ft.Text(
                                _t('language'),
                                size=13,
                                color=_c('text'),
                                expand=True,
                                weight=ft.FontWeight.W_500,
                            ),
                            self._build_lang_button(),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                ),
            ],
            spacing=8,
        )

    def _build_lang_button(self) -> ft.Control:
        info = language_info(self._lang)

        code_badge = ft.Container(
            content=ft.Text(
                info['code'],
                size=11,
                weight=ft.FontWeight.BOLD,
                color=_c('accent'),
            ),
            bgcolor=ft.Colors.with_opacity(0.13, _c('accent')),
            border_radius=6,
            padding=ft.Padding(left=6, top=2, right=6, bottom=2),
        )

        return ft.Container(
            content=ft.Row(
                [
                    _icon_chip(ft.Icons.TRANSLATE_ROUNDED, bgcolor=_c('bg'), icon_color=_c('accent'), size=24),
                    ft.Text(info['name'], size=13, weight=ft.FontWeight.BOLD, color=_c('text')),
                    code_badge,
                    ft.Icon(ft.Icons.KEYBOARD_ARROW_DOWN_ROUNDED, size=18, color=_c('text_dim')),
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=_c('input_bg'),
            border=_border_all(1, _c('input_border')),
            border_radius=10,
            padding=ft.Padding(left=10, top=6, right=8, bottom=6),
            ink=True,
            on_click=lambda _: self._open_lang_modal(),
        )

    def _open_lang_modal(self):
        available_codes = available_languages()
        languages_col = ft.Column(spacing=6, scroll=ft.ScrollMode.AUTO, expand=True)

        def _select_lang(code: str):
            self._page.pop_dialog()
            self._page.run_task(self._apply_language, code)

        def _populate_languages(filter_query: str = ''):
            languages_col.controls.clear()
            q = filter_query.strip().lower()

            for code in available_codes:
                info = language_info(code)
                name = info['name']
                sub  = info.get('sub', '')

                if q and (q not in name.lower() and q not in sub.lower() and q not in code.lower()):
                    continue

                is_active = (code == self._lang)

                code_badge = ft.Container(
                    content=ft.Text(
                        info['code'],
                        size=10,
                        weight=ft.FontWeight.BOLD,
                        color=_c('accent') if is_active else _c('text_dim'),
                    ),
                    bgcolor=ft.Colors.with_opacity(0.13, _c('accent')) if is_active else _c('card_border'),
                    border_radius=6,
                    padding=ft.Padding(left=6, top=2, right=6, bottom=2),
                )

                trailing_icon = ft.Icon(
                    ft.Icons.CHECK_CIRCLE_ROUNDED if is_active else ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED,
                    size=18,
                    color=_c('accent') if is_active else _c('card_border'),
                )

                row = ft.Container(
                    content=ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Row([ft.Text(name, size=13, weight=ft.FontWeight.BOLD, color=_c('text')), code_badge], spacing=6),
                                    ft.Text(sub, size=11, color=_c('text_dim')) if sub else ft.Container(),
                                ],
                                spacing=2,
                                expand=True,
                            ),
                            trailing_icon,
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    bgcolor=ft.Colors.with_opacity(0.08, _c('accent')) if is_active else _c('card_bg'),
                    border=_border_all(1, _c('accent') if is_active else _c('card_border')),
                    border_radius=10,
                    padding=ft.Padding(left=12, top=10, right=12, bottom=10),
                    ink=True,
                    on_click=lambda _, c=code: _select_lang(c),
                )
                languages_col.controls.append(row)

            if not languages_col.controls:
                languages_col.controls.append(
                    ft.Container(
                        content=ft.Text(_t('no_languages_found'), color=_c('text_dim'), size=12),
                        alignment=ft.Alignment(0, 0),
                        padding=20,
                    )
                )

        _populate_languages()

        search_field = ft.TextField(
            hint_text=_t('search_lang'),
            prefix_icon=ft.Icons.SEARCH_ROUNDED,
            dense=True,
            border_color=_c('card_border'),
            focused_border_color=_c('accent'),
            cursor_color=_c('accent'),
            text_style=ft.TextStyle(color=_c('text'), size=13),
            bgcolor=_c('input_bg'),
            border_radius=10,
            content_padding=ft.Padding(left=8, right=8, top=0, bottom=0),
            on_change=lambda e: (_populate_languages(e.control.value), self._page.update()),
        )

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=_c('popup_bg'),
            shape=ft.RoundedRectangleBorder(radius=16),
            title=ft.Row(
                [
                    _icon_chip(ft.Icons.LANGUAGE_ROUNDED, bgcolor=_c('bg'), icon_color=_c('accent'), size=28),
                    ft.Text(_t('select_language'), weight=ft.FontWeight.BOLD, size=15, color=_c('text')),
                ],
                spacing=8,
            ),
            content=ft.Container(
                content=ft.Column(
                    [
                        search_field,
                        ft.Container(
                            content=languages_col,
                            expand=True,
                            padding=ft.Padding(top=6, bottom=0, left=0, right=0),
                        ),
                    ],
                    spacing=8,
                    tight=True,
                ),
                width=380,
                height=420,
            ),
            actions=[
                ft.TextButton(
                    content=ft.Text(_t('cancel'), color=_c('text_dim')),
                    on_click=lambda _: self._page.pop_dialog(),
                )
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )

        self._page.show_dialog(dlg)

    async def _apply_language(self, selected: str):
        if not selected or selected == self._lang:
            return
        from main_app.load.loading_view import LoadingScreen

        set_language(selected)
        self._lang = selected

        async def _apply(ls: 'LoadingScreen'):
            ls.set_progress(0.3, _t('language'))
            if self._on_lang_change:
                try:
                    self._on_lang_change(selected)
                except Exception as e:
                    print(f'[Settings] on_lang_change failed: {e}')
            ls.set_progress(0.7, _t('language'))
            self._rebuild()
            ls.set_progress(1.0, _t('language'))

        ls = LoadingScreen(page=self._page, title=_t('language'))
        await ls.run_overlay(_apply)

    # ── Editor ────────────────────────────────────────────────────────────────

    def _switch_row(self, label: str, desc: str, value: bool, on_change) -> ft.Control:
        return ft.Row(
            [
                ft.Column(
                    [
                        ft.Text(label, size=13, color=_c('text'),
                                weight=ft.FontWeight.W_500),
                        ft.Text(desc, size=11, color=_c('text_dim')),
                    ],
                    spacing=2, expand=True,
                ),
                _themed_switch(
                    value,
                    lambda e: on_change(bool(e.control.value)),
                ),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _build_editor_section(self) -> ft.Control:
        return ft.Column(
            [
                _section_title(_t('editor_section'), ft.Icons.CODE_ROUNDED),
                _card_container(
                    ft.Column(
                        [
                            self._switch_row(
                                _t('syntax_color_label'), _t('syntax_switch_tooltip'),
                                get_syntax_highlighting(), set_syntax_highlighting),
                            _divider(),
                            self._switch_row(
                                _t('editor_stats_label'), _t('editor_stats_desc'),
                                get_show_editor_stats(), set_show_editor_stats),
                            _divider(),
                            self._switch_row(
                                _t('editor_autocomplete_label'), _t('editor_autocomplete_desc'),
                                get_editor_autocomplete(), set_editor_autocomplete),
                            _divider(),
                            self._switch_row(
                                _t('editor_auto_brackets_label'), _t('editor_auto_brackets_desc'),
                                get_editor_auto_brackets(), set_editor_auto_brackets),
                            _divider(),
                            self._switch_row(
                                _t('silent_var_label'), _t('silent_var_desc'),
                                get_silent_var_creation(), set_silent_var_creation),
                            _divider(),
                            self._switch_row(
                                _tr('editor_stay_after_save_label', 'Stay in editor after saving'),
                                _tr('editor_stay_after_save_desc',
                                    'Keep the editor open after Save. When off, you return to the commands list'),
                                get_stay_in_editor_after_save(), set_stay_in_editor_after_save),
                        ],
                        spacing=10,
                    ),
                ),
            ],
            spacing=8,
        )

    # ── Developer ─────────────────────────────────────────────────────────────

    def _on_developer_mode_change(self, enabled: bool):
        set_developer_mode(enabled)
        self._rebuild()

    def _on_developer_option_change(self, key: str, enabled: bool):
        set_developer_option(key, enabled)
        self._page.update()

    def _on_show_translation_ids_change(self, enabled: bool):
        set_show_translation_ids(enabled)
        self._rebuild()

    def _on_inactivity_duration_select(self, e: ft.ControlEvent):
        set_inactivity_minutes(e.control.value)
        self._page.update()

    def _duration_label(self, minutes: int) -> str:
        if minutes % 60 == 0:
            return _t('dev_duration_hour').format(n=minutes // 60)
        if minutes > 60:
            return f'{minutes // 60}:{minutes % 60:02d}'
        return _t('dev_duration_min').format(n=minutes)

    def _build_inactivity_duration_row(self) -> ft.Control:
        _, minutes = get_inactivity_config()
        options = [30, 60, 120, 180, 240, 300, INACTIVITY_MAX_MINUTES]

        return ft.Row(
            [
                ft.Column(
                    [
                        ft.Text(_t('dev_inactivity_duration_label'), size=13,
                                color=_c('text'), weight=ft.FontWeight.W_500),
                        ft.Text(_t('dev_inactivity_duration_desc'), size=11,
                                color=_c('text_dim')),
                    ],
                    spacing=2, expand=True,
                ),
                ft.Dropdown(
                    value=str(minutes),
                    width=110,
                    dense=True,
                    border_color=_c('card_border'),
                    focused_border_color=_c('accent'),
                    bgcolor=_c('card_bg'),
                    fill_color=_c('input_bg'),
                    filled=True,
                    color=_c('text'),
                    text_style=ft.TextStyle(color=_c('text'), size=13),
                    options=[
                        ft.DropdownOption(key=str(m), text=self._duration_label(m))
                        for m in options
                    ],
                    on_select=self._on_inactivity_duration_select,
                ),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _build_developer_section(self) -> ft.Control:
        dev_on = get_developer_mode()
        rows: list = [
            self._switch_row(
                _t('dev_mode_label'), _t('dev_mode_desc'),
                dev_on, self._on_developer_mode_change),
        ]

        if dev_on:
            rows += [
                _divider(),
                ft.Text(_t('dev_restrictions_title'), size=12,
                        weight=ft.FontWeight.BOLD, color=_c('text_dim')),
                self._switch_row(
                    _t('dev_block_loops_label'), _t('dev_block_loops_desc'),
                    get_developer_option('dev_block_loops'),
                    lambda v: self._on_developer_option_change('dev_block_loops', v)),
                self._switch_row(
                    _t('dev_block_http_label'), _t('dev_block_http_desc'),
                    get_developer_option('dev_block_http'),
                    lambda v: self._on_developer_option_change('dev_block_http', v)),
                self._switch_row(
                    _t('dev_block_scripts_label'), _t('dev_block_scripts_desc'),
                    get_developer_option('dev_block_scripts'),
                    lambda v: self._on_developer_option_change('dev_block_scripts', v)),
                _divider(),
                ft.Text(_t('dev_inactivity_title'), size=12,
                        weight=ft.FontWeight.BOLD, color=_c('text_dim')),
                self._switch_row(
                    _t('dev_inactivity_enable_label'), _t('dev_inactivity_enable_desc'),
                    get_inactivity_config()[0], set_inactivity_enabled),
                self._build_inactivity_duration_row(),
                _divider(),
                ft.Text(_t('dev_translation_title'), size=12,
                        weight=ft.FontWeight.BOLD, color=_c('text_dim')),
                self._switch_row(
                    _t('dev_translation_ids_label'), _t('dev_translation_ids_desc'),
                    get_show_translation_ids(), self._on_show_translation_ids_change),
            ]

        return ft.Column(
            [
                _section_title(_t('dev_section'), ft.Icons.BUG_REPORT_ROUNDED),
                _card_container(ft.Column(rows, spacing=10)),
            ],
            spacing=8,
        )

    # ── About: plain list (last section) ──────────────────────────────────────

    async def _open_link(self, url: str):
        try:
            await self._page.launch_url(url)
        except Exception as e:
            print(f'[Settings] open link failed: {e}')

    def _about_link_row(self, label: str, url: str) -> ft.Control:
        return ft.Container(
            content=ft.Row(
                [
                    ft.Text(label, size=14, color=_c('text'), expand=True),
                    ft.Icon(ft.Icons.OPEN_IN_NEW_ROUNDED, size=16, color=_c('text_dim')),
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            height=48,
            padding=ft.Padding(left=4, top=0, right=4, bottom=0),
            ink=True,
            on_click=lambda _, u=url: self._page.run_task(self._open_link, u),
        )

    def _build_about_section(self) -> ft.Control:
        links = [
            (_tr('privacy_policy_link', 'FDSB Privacy Policy'), APP_PRIVACY_URL),
            (_t('github'),                                     APP_GITHUB_URL),
            (_tr('discord_server', 'Discord Server'),          APP_DISCORD_URL),
        ]
        items: list = [
            ft.Text(_tr('about_section', 'About'), size=12,
                    weight=ft.FontWeight.BOLD, color=_c('text_dim')),
        ]
        for label, url in links:
            items.append(_divider())
            items.append(self._about_link_row(label, url))
        items.append(_divider())
        items.append(ft.Container(
            content=ft.Column(
                [
                    ft.Text('FDSB', size=13, weight=ft.FontWeight.BOLD, color=_c('text'),
                            text_align=ft.TextAlign.CENTER),
                    ft.Text(_copyright_line(), size=11, color=_c('text_dim'),
                            text_align=ft.TextAlign.CENTER),
                    ft.Text(_tr('about_licensed_under',
                                'Free software, licensed under {license}.'
                                ).format(license=APP_LICENSE_ID),
                            size=11, color=_c('text_dim'),
                            text_align=ft.TextAlign.CENTER),
                ],
                spacing=2,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            alignment=ft.Alignment(0, 0),
            padding=ft.Padding(left=0, top=18, right=0, bottom=0),
        ))
        return ft.Column(items, spacing=0)

    # ── Design: style x accent x borders ──────────────────────────────────────

    def _build_design_section(self) -> ft.Control:
        surfaces = list(list_themes())
        hidden   = ThemeEngine.hidden_key
        if hidden and hidden not in surfaces:
            surfaces.append(hidden)
        surfaces.append(CUSTOM_SURFACE)

        acc_name = next((n for k, _h, n in list_accents() if k == self._current_accent), '')
        if self._current_accent == CUSTOM_ACCENT_KEY:
            acc_label = f"{_tr('accent_custom', 'Custom color')} · {get_custom_accent() or ''}"
        else:
            acc_label = _t(acc_name) if acc_name else ''

        return ft.Column(
            [
                _section_title(_t('design_section'), ft.Icons.PALETTE_OUTLINED),
                _card_container(
                    ft.Column(
                        [
                            ft.Text(_t('theme_style'), size=12,
                                    weight=ft.FontWeight.BOLD, color=_c('text_dim')),
                            *self._surface_rows(surfaces),
                            _divider(),
                            ft.Row(
                                [
                                    ft.Text(_t('accent_color'), size=12,
                                            weight=ft.FontWeight.BOLD,
                                            color=_c('text_dim'), expand=True),
                                    ft.Text(acc_label, size=12,
                                            color=_c('text')),
                                ],
                            ),
                            self._accent_picker(),
                            _divider(),
                            self._outline_row(),
                            _divider(),
                            self._premium_row(),
                        ],
                        spacing=10,
                    ),
                ),
            ],
            spacing=8,
        )

    # ── Premium pass ──────────────────────────────────────────────────────────

    def _premium_row(self) -> ft.Control:
        global _premium_label
        label = ft.Text(premium_status(), size=11, color=_c('text_dim'))
        _premium_label = weakref.ref(label)
        return ft.Row(
            [
                ft.Column(
                    [
                        ft.Text(_tr('premium_title', 'Custom themes'), size=13,
                                color=_c('text'), weight=ft.FontWeight.W_500),
                        label,
                    ],
                    spacing=2, expand=True,
                ),
                ft.TextButton(
                    content=ft.Text(_tr('premium_watch', 'Watch ad +24 h'),
                                    color=_c('accent')),
                    on_click=lambda _: self._page.run_task(self._watch_ad, None),
                ),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _require_premium(self, action):
        """Run `action` if the pass is active, otherwise offer an ad first."""
        if premium_left() > 0:
            action()
            return

        def _cancel(_):
            self._page.pop_dialog()

        def _watch(_):
            self._page.pop_dialog()
            self._page.run_task(self._watch_ad, action)

        self._page.show_dialog(ft.AlertDialog(
            title=ft.Text(_tr('premium_title', 'Custom themes'), color=_c('text')),
            content=ft.Text(
                _tr('premium_offer',
                    'Watch an ad to unlock custom themes for 24 hours. '
                    'Each extra ad adds another day.'),
                color=_c('text')),
            actions=[
                ft.TextButton(content=ft.Text(_tr('premium_cancel', 'Not now'),
                                              color=_c('text_dim')), on_click=_cancel),
                ft.TextButton(content=ft.Text(_tr('premium_watch', 'Watch ad +24 h'),
                                              color=_c('accent')), on_click=_watch),
            ],
            bgcolor=_c('popup_bg'),
        ))

    async def _watch_ad(self, action):
        from main_app.load import ad_gate

        earned = []

        def _reward():
            add_premium_day()
            earned.append(True)
            _update_premium_label()

        if not await ad_gate.show_rewarded(self._page, _reward):
            self._page.show_dialog(ft.AlertDialog(
                content=ft.Text(
                    _tr('ad_unavailable',
                        'The ad could not be shown. Check your connection and try again.'),
                    color=_c('text')),
                bgcolor=_c('popup_bg'),
            ))
            return
        if earned:
            self._rebuild()
            if action:
                action()

    def refresh_theme(self):
        """Redraw after the theme was changed from outside this screen."""
        self._current_theme, self._current_accent = _saved_theme()[:2]
        self._rebuild()

    def _surface_rows(self, surfaces: list) -> list:
        rows: list = []
        for k in surfaces:
            rows.append(self._surface_row(k))
            if k == CUSTOM_SURFACE and self._current_theme == CUSTOM_SURFACE:
                rows.append(self._custom_colors_editor())
        return rows

    def _color_dot(self, label: str, hexv: str, on_click) -> ft.Control:
        return ft.Column(
            [
                ft.Container(
                    content=ft.Icon(ft.Icons.COLORIZE_ROUNDED, size=18,
                                    color=_on_color(hexv)),
                    width=44, height=44, border_radius=22,
                    bgcolor=hexv,
                    alignment=ft.Alignment(0, 0),
                    border=_border_all(2, _c('card_border')),
                    ink=True,
                    tooltip=label,
                    on_click=on_click,
                ),
                ft.Text(label, size=11, color=_c('text_dim'),
                        text_align=ft.TextAlign.CENTER),
            ],
            spacing=6,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _custom_colors_editor(self) -> ft.Control:
        bg, card = get_custom_surface_colors()
        return ft.Container(
            content=ft.Column(
                [
                    ft.Text(_tr('custom_colors_title', 'Custom theme colors'),
                            size=12, weight=ft.FontWeight.BOLD, color=_c('text_dim')),
                    ft.Row(
                        [
                            self._color_dot(
                                _tr('custom_bg_color', 'Background'), bg,
                                lambda _: self._open_surface_picker('bg')),
                            self._color_dot(
                                _tr('custom_card_color', 'Cards'), card,
                                lambda _: self._open_surface_picker('card')),
                            self._color_dot(
                                _t('accent_color'), theme_hex('accent'),
                                lambda _: self._open_color_picker()),
                        ],
                        spacing=28,
                        alignment=ft.MainAxisAlignment.CENTER,
                    ),
                ],
                spacing=12,
            ),
            padding=ft.Padding(left=12, top=8, right=12, bottom=12),
        )

    def _open_surface_picker(self, which: str):
        bg, card = get_custom_surface_colors()
        ColorPickerPage(
            self._page,
            bg if which == 'bg' else card,
            lambda hexv, w=which: self._page.run_task(
                self._apply_custom_surface, w, hexv),
        ).show()

    async def _apply_custom_surface(self, which: str, hexv: str):
        if not set_custom_surface_color(which, hexv):
            return
        await self._commit_theme(CUSTOM_SURFACE, None, None, force=True)

    def _surface_row(self, surface_key: str) -> ft.Control:
        is_sel = surface_key == self._current_theme
        prev   = preview_theme(surface_key, self._current_accent, self._current_outline)
        colors = [prev['bg'], prev['card_bg'], prev['accent']]

        swatch = ft.Container(
            content=ft.Row(
                [
                    ft.Container(
                        width=18, height=34, bgcolor=col,
                        border_radius=ft.BorderRadius(
                            top_left=8 if i == 0 else 0,
                            bottom_left=8 if i == 0 else 0,
                            top_right=8 if i == len(colors) - 1 else 0,
                            bottom_right=8 if i == len(colors) - 1 else 0,
                        ),
                    )
                    for i, col in enumerate(colors)
                ],
                spacing=0,
            ),
            border=_border_all(1, _c('card_border')),
            border_radius=10,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            width=18 * len(colors),
            height=34,
            shadow=_soft_shadow(blur=8, dy=3, opacity=0.14),
        )

        return ft.Container(
            content=ft.Row(
                [
                    swatch,
                    ft.Text(
                        _tr(ThemeEngine.surfaces[surface_key]['name_key'],
                            'Custom' if surface_key == CUSTOM_SURFACE
                            else ThemeEngine.surfaces[surface_key]['name_key']),
                        size=13, color=_c('text'),
                        weight=ft.FontWeight.W_500, expand=True,
                    ),
                    ft.Icon(
                        ft.Icons.LOCK_OUTLINE_ROUNDED
                        if surface_key == CUSTOM_SURFACE and not premium_left()
                        else ft.Icons.CHECK_CIRCLE_ROUNDED if is_sel
                        else ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED,
                        size=20,
                        color=_c('accent') if is_sel else _c('card_border'),
                    ),
                ],
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            height=56,
            border_radius=12,
            bgcolor=ft.Colors.with_opacity(0.09, _c('accent')) if is_sel else 'transparent',
            border=_border_all(1, _c('accent')) if is_sel else None,
            padding=ft.Padding(left=8, right=12, top=0, bottom=0),
            ink=True,
            on_click=lambda _, k=surface_key: self._select_surface(k),
        )

    def _select_surface(self, key: str):
        def _apply():
            self._page.run_task(self._commit_theme, key, None, None)

        if key == CUSTOM_SURFACE:
            self._require_premium(_apply)
        else:
            _apply()

    def _accent_picker(self) -> ft.Control:
        circles = []
        for key, hex_, name_key in list_accents():
            if key == CUSTOM_ACCENT_KEY:
                continue
            is_sel = key == self._current_accent
            on_col = preview_theme(self._current_theme, key, False)['text_on_accent']
            circles.append(
                ft.Container(
                    content=ft.Icon(ft.Icons.CHECK_ROUNDED, size=20, color=on_col) if is_sel else None,
                    width=40, height=40, border_radius=20,
                    bgcolor=hex_,
                    alignment=ft.Alignment(0, 0),
                    border=_border_all(3, _c('text')) if is_sel else _border_all(1, _c('card_border')),
                    tooltip=_t(name_key),
                    ink=True,
                    on_click=lambda _, k=key: self._page.run_task(self._commit_theme, None, k, None),
                )
            )
        circles.append(self._custom_accent_circle())
        return ft.Row(circles, wrap=True, spacing=10, run_spacing=10)

    def _custom_accent_circle(self) -> ft.Control:
        custom_hex = get_custom_accent()
        is_sel = bool(custom_hex) and self._current_accent == CUSTOM_ACCENT_KEY
        if custom_hex:
            icon = ft.Icon(ft.Icons.CHECK_ROUNDED if is_sel else ft.Icons.COLORIZE_ROUNDED,
                           size=20, color=_on_color(custom_hex))
            fill = {'bgcolor': custom_hex}
        else:
            icon = ft.Icon(ft.Icons.ADD_ROUNDED, size=22, color='#FFFFFF')
            fill = {'gradient': ft.LinearGradient(
                begin=ft.Alignment(-1, -1), end=ft.Alignment(1, 1),
                colors=['#FF3B30', '#FF9500', '#FFCC00', '#34C759',
                        '#00C7BE', '#007AFF', '#AF52DE'])}
        return ft.Container(
            content=icon,
            width=40, height=40, border_radius=20,
            alignment=ft.Alignment(0, 0),
            border=_border_all(3, _c('text')) if is_sel else _border_all(1, _c('card_border')),
            tooltip=_tr('accent_custom', 'Custom color'),
            ink=True,
            on_click=lambda _: self._require_premium(self._open_color_picker),
            **fill,
        )

    def _open_color_picker(self):
        ColorPickerPage(
            self._page,
            get_custom_accent() or theme_hex('accent'),
            lambda hexv: self._page.run_task(self._apply_custom_accent, hexv),
        ).show()

    async def _apply_custom_accent(self, hexv: str):
        if not set_custom_accent(hexv):
            return
        await self._commit_theme(None, CUSTOM_ACCENT_KEY, None, force=True)

    def _outline_row(self) -> ft.Control:
        return ft.Row(
            [
                ft.Column(
                    [
                        ft.Text(_t('accent_borders'), size=13, color=_c('text'),
                                weight=ft.FontWeight.W_500),
                        ft.Text(_t('accent_borders_desc'), size=11, color=_c('text_dim')),
                    ],
                    spacing=2, expand=True,
                ),
                _themed_switch(
                    self._current_outline,
                    lambda e: self._page.run_task(
                        self._commit_theme, None, None, bool(e.control.value)),
                ),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    async def _commit_theme(self, surface=None, accent=None, outline=None, force=False):
        if self._is_committing:
            return
        surface = surface or self._current_theme
        accent  = accent  or self._current_accent
        outline = self._current_outline if outline is None else bool(outline)
        if is_premium_choice(surface, accent) and not premium_left():
            return
        if not force and (surface, accent, outline) == (
                self._current_theme, self._current_accent, self._current_outline):
            return

        self._is_committing = True
        try:
            from main_app.load.loading_view import LoadingScreen

            async def _apply(ls: 'LoadingScreen'):
                ls.set_progress(0.3, _t('design_section'))

                apply_theme_globally(surface, accent, outline)
                self._current_theme   = surface
                self._current_accent  = accent
                self._current_outline = outline
                apply_page_theme(self._page)

                ls.set_progress(0.6, _t('design_section'))

                if self._on_theme_change:
                    try:
                        self._on_theme_change(surface)
                    except Exception as e:
                        print(f'[Settings] on_theme_change failed: {e}')

                self._rebuild()
                ls.set_progress(1.0, _t('design_section'))

            ls = LoadingScreen(page=self._page, title=_t('design_section'))
            await ls.run_overlay(_apply)
        finally:
            self._is_committing = False

APP_COPYRIGHT_YEAR   = '2026'
APP_COPYRIGHT_HOLDER = 'obgwew'
APP_LICENSE_ID       = 'AGPL-3.0-or-later'

_LICENSE_FILE_NAMES = ('license', 'license.txt', 'license.md', 'copying', 'copying.txt')

_CHUNK_BYTES    = 16 * 1024
_MAX_VIEW_BYTES = 512 * 1024
_SEARCH_MIN_ITEMS = 10          # show the search box when a license type has more components

_OFF_OWN      = -2      # the app's own license

# Standard GNU notice, used when no LICENSE file is shipped with the app.
_APP_LICENSE_NOTICE = (
    "Free Design Studio Bot - FDSB\n"
    "Copyright (C) {year} {holder}\n\n"
    "This program is free software: you can redistribute it and/or modify it "
    "under the terms of the GNU Affero General Public License as published by "
    "the Free Software Foundation, either version 3 of the License, or (at your "
    "option) any later version.\n\n"
    "This program is distributed in the hope that it will be useful, but WITHOUT "
    "ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or "
    "FITNESS FOR A PARTICULAR PURPOSE. See the GNU Affero General Public License "
    "for more details.\n\n"
    "You should have received a copy of the GNU Affero General Public License "
    "along with this program. If not, see <https://www.gnu.org/licenses/>.\n"
)


def _copyright_line() -> str:
    try:
        return _tr('copyright_notice', 'Copyright © {year} {holder}').format(
            year=APP_COPYRIGHT_YEAR, holder=APP_COPYRIGHT_HOLDER)
    except Exception:
        return f'Copyright © {APP_COPYRIGHT_YEAR} {APP_COPYRIGHT_HOLDER}'


@dataclass(slots=True)
class _Pkg:
    name:    str
    version: str = ''
    off:     int = _OFF_OWN          # position in texts.txt, or _OFF_OWN
    length:  int = 0
    src:     str = ''                # why it is listed ("imported by ...", "needed by ...")


@dataclass(slots=True)
class _Group:
    name: str
    pkgs: list


def _license_candidates() -> list:
    current = os.path.dirname(os.path.abspath(__file__))
    root    = os.path.dirname(current)
    return [os.path.join(current, 'licenses'),
            os.path.join(root, 'licenses'),
            os.path.join(os.getcwd(), 'main_app', 'licenses')]


def _license_dirs() -> list:
    dirs, seen = [], set()
    for d in _license_candidates():
        real = os.path.realpath(d)
        if real not in seen and os.path.isdir(real):
            seen.add(real)
            dirs.append(real)
    return dirs


def _find_own_license_file() -> str:
    current = os.path.dirname(os.path.abspath(__file__))
    root    = os.path.dirname(current)
    for d in _license_dirs() + [root, current]:
        try:
            for f in os.listdir(d):
                p = os.path.join(d, f)
                if f.lower() in _LICENSE_FILE_NAMES and os.path.isfile(p):
                    return p
        except OSError:
            continue
    return ''


def _sort_groups(groups: list) -> list:
    for g in groups:
        g.pkgs.sort(key=lambda p: p.name.lower())
    groups.sort(key=lambda g: (-len(g.pkgs), g.name.lower()))
    return groups


def _read_index(path: str) -> list:
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    groups = []
    for g in data.get('groups', []):
        pkgs = [_Pkg(str(p[0]), str(p[1]), int(p[2]), int(p[3]),
                     str(p[4]) if len(p) > 4 else '')
                for p in g.get('packages', []) if len(p) >= 4]
        if pkgs:
            groups.append(_Group(str(g.get('license') or 'Unknown'), pkgs))
    return _sort_groups(groups)


def _load_license_groups() -> tuple:
    """Blocking (worker thread). Returns (groups, path_of_texts_file, diagnostic_lines)."""
    groups, texts, notes = [], '', []
    for d in _license_candidates():
        idx = os.path.join(d, 'index.json')
        if not os.path.isfile(idx):
            notes.append(f'not found: {idx}')
            continue
        try:
            groups, texts = _read_index(idx), os.path.join(d, 'texts.txt')
            n = sum(len(g.pkgs) for g in groups)
            notes.append(f'loaded: {idx} ({n} components)')
            if not os.path.isfile(texts):
                notes.append(f'missing next to it: {texts}')
                texts = ''
            break
        except Exception as e:
            notes.append(f'bad index {idx}: {e}')
            print(f'[Licenses] bad index {idx}: {e}')

    # the app's own license always comes first
    own = _Pkg('FDSB', _get_app_version().lstrip('vV'), _OFF_OWN, 0, 'this application')
    for g in groups:
        if g.name == APP_LICENSE_ID:
            g.pkgs.insert(0, own)
            groups.remove(g)
            groups.insert(0, g)
            break
    else:
        groups.insert(0, _Group(APP_LICENSE_ID, [own]))
    return groups, texts, notes


def _read_chunk(path: str, offset: int, end: int = None) -> tuple:
    """Blocking. Reads at most _CHUNK_BYTES from `offset` (never past `end`),
    cut at a line end. Returns (text, new_offset, reached_end)."""
    if end is None:
        with open(path, 'rb') as fh:
            fh.seek(offset)
            raw = fh.read(_CHUNK_BYTES + 1)
        eof = len(raw) <= _CHUNK_BYTES
        raw = raw[:_CHUNK_BYTES]
    else:
        n = max(0, min(_CHUNK_BYTES, end - offset))
        with open(path, 'rb') as fh:
            fh.seek(offset)
            raw = fh.read(n)
        eof = len(raw) < n or offset + len(raw) >= end
    if not eof:
        cut = raw.rfind(b'\n')
        if cut > 0:
            raw = raw[:cut + 1]
    text = raw.decode('utf-8-sig', errors='replace').replace('\r\n', '\n').replace('\r', '\n')
    return text, offset + len(raw), eof


def _slice_text(text: str, offset: int) -> tuple:
    part = text[offset: offset + _CHUNK_BYTES]
    end  = offset + len(part)
    if end < len(text):
        cut = part.rfind('\n')
        if cut > 0:
            part = part[:cut + 1]
            end  = offset + len(part)
    return part, end, end >= len(text)


# ── Small dialog opened by "!" ────────────────────────────────────────────────

class AppInfoDialog:
    """App image + version + copyright, with a "Licenses" button (opens the full
    page) next to the close button."""

    def __init__(self, page: ft.Page):
        self._page = page

        self._dlg = ft.AlertDialog(
            modal=True,
            bgcolor=_c('popup_bg'),
            shape=ft.RoundedRectangleBorder(radius=16),
            title=self._build_title(),
            actions=[
                ft.TextButton(
                    content=ft.Text(_tr('licenses_title', 'Licenses'), color=_c('text_dim'),
                                    weight=ft.FontWeight.W_600),
                    on_click=self._open_licenses,
                ),
                ft.TextButton(
                    content=ft.Text(_tr('close', 'Close'), color=_c('accent'),
                                    weight=ft.FontWeight.W_600),
                    on_click=self._close,
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )

    def show(self):
        self._page.show_dialog(self._dlg)

    def _close(self, _=None):
        try:
            self._page.pop_dialog()
        except Exception as e:
            print(f'[AppInfo] close failed: {e}')

    def _open_licenses(self, _=None):
        self._close()
        LicensesPage(self._page).show()

    def _build_title(self) -> ft.Control:
        icon_b64 = _get_app_icon_b64()
        fallback = ft.Icon(ft.Icons.SMART_TOY_ROUNDED, size=34, color=_c('accent'))
        image = (ft.Image(src=icon_b64, width=48, height=48, fit=ft.BoxFit.CONTAIN,
                          border_radius=12, error_content=fallback)
                 if icon_b64 else fallback)
        return ft.Row(
            [
                image,
                ft.Column(
                    [
                        ft.Text(_t('main_title'), size=15, weight=ft.FontWeight.BOLD,
                                color=_c('text')),
                        ft.Text(f"v{_get_app_version().lstrip('vV')}", size=12,
                                weight=ft.FontWeight.BOLD, color=_c('accent')),
                        ft.Text(_copyright_line(), size=10, color=_c('text_dim')),
                    ],
                    spacing=1, expand=True,
                ),
            ],
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )


# ── Full-page licenses browser ────────────────────────────────────────────────

class LicensesPage:
    """Covers the whole window (page overlay): types -> components -> license text."""

    def __init__(self, page: ft.Page):
        self._page     = page
        self._disposed = False
        self._root: ft.Control | None = None

        self._groups: list = []
        self._texts_path = ''
        self._notes: list = []
        self._view   = 'main'             # 'main' | 'group' | 'text'
        self._group: _Group | None = None
        self._filter = ''

        self._src_kind = ''               # 'file' | 'text'
        self._src_ref  = ''
        self._offset   = 0
        self._end      = None
        self._viewed   = 0
        self._busy     = False
        self._more_ctrl = None

        self._title    = ft.Text('', size=17, weight=ft.FontWeight.BOLD, color=_c('text'),
                                 max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)
        self._subtitle = ft.Text('', size=12, color=_c('text_dim'), max_lines=2,
                                 overflow=ft.TextOverflow.ELLIPSIS)
        self._toolbar  = ft.Column(spacing=0)
        self._search   = ft.TextField(
            hint_text=_tr('licenses_search', 'Search components'),
            prefix_icon=ft.Icons.SEARCH_ROUNDED,
            dense=True,
            border_color=_c('card_border'),
            focused_border_color=_c('accent'),
            cursor_color=_c('accent'),
            text_style=ft.TextStyle(color=_c('text'), size=13),
            bgcolor=_c('input_bg'),
            border_radius=10,
            content_padding=ft.Padding(left=8, top=0, right=8, bottom=0),
            on_change=self._on_search,
        )
        self._list = ft.ListView(spacing=0, expand=True,
                                 padding=ft.Padding(left=4, top=6, right=4, bottom=32))

    # ── lifecycle ────────────────────────────────────────────────────────────

    def show(self):
        width = max(280, min(860, int(self._page.width or 860) - 24))

        header = ft.Container(
            content=ft.Row(
                [
                    ft.IconButton(icon=ft.Icons.ARROW_BACK_ROUNDED, icon_color=_c('text'),
                                  on_click=self._back),
                    ft.Column([self._title, self._subtitle], spacing=1, expand=True),
                    ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_color=_c('text_dim'),
                                  on_click=self._close),
                ],
                spacing=4,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding(left=6, top=6, right=6, bottom=6),
        )

        body = ft.Row(
            [ft.Column([self._toolbar, self._list], spacing=6, width=width)],
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            expand=True,
        )

        self._title.value = _tr('licenses_title', 'Licenses')
        self._list.controls.append(self._loading_row())

        self._root = ft.Container(
            content=ft.SafeArea(
                content=ft.Column(
                    [header, _divider(), body],
                    spacing=0, expand=True,
                ),
                expand=True,
            ),
            bgcolor=_c('bg'),
            expand=True,
        )
        self._page.overlay.append(self._root)
        self._page.update()
        self._page.run_task(self._load)

    def _close(self, _=None):
        root = self._root
        self._dispose()
        try:
            if root is not None and root in self._page.overlay:
                self._page.overlay.remove(root)
            self._page.update()
        except Exception as e:
            print(f'[Licenses] close failed: {e}')

    def _dispose(self):
        if self._disposed:
            return
        self._disposed = True
        self._list.controls.clear()
        self._toolbar.controls.clear()
        self._groups = []
        self._group = None
        self._src_ref = ''
        self._more_ctrl = None
        self._root = None
        gc.collect()

    async def _load(self):
        try:
            groups, texts, notes = await asyncio.to_thread(_load_license_groups)
        except Exception as e:
            print(f'[Licenses] load failed: {e}')
            groups, texts, notes = [], '', [f'load failed: {e}']
        if self._disposed:
            return
        self._groups, self._texts_path, self._notes = groups, texts, notes
        self._show_main()

    # ── pieces ───────────────────────────────────────────────────────────────

    @staticmethod
    def _loading_row() -> ft.Control:
        return ft.Container(content=ft.ProgressRing(), alignment=ft.Alignment(0, 0),
                            padding=32)

    def _set_header(self, title: str, subtitle: str = ''):
        self._title.value = title
        self._subtitle.value = subtitle
        self._subtitle.visible = bool(subtitle)

    @staticmethod
    def _row(title: str, subtitle: str, badge: str, on_click) -> ft.Control:
        left = [ft.Text(title, size=14, weight=ft.FontWeight.W_500, color=_c('text'),
                        max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)]
        if subtitle:
            left.append(ft.Text(subtitle, size=11, color=_c('text_dim'), max_lines=2,
                                overflow=ft.TextOverflow.ELLIPSIS))
        cells = [ft.Column(left, spacing=2, expand=True)]
        if badge:
            cells.append(ft.Container(
                content=ft.Text(badge, size=12, weight=ft.FontWeight.BOLD,
                                color=_c('accent')),
                bgcolor=ft.Colors.with_opacity(0.13, _c('accent')),
                border_radius=8,
                padding=ft.Padding(left=8, top=3, right=8, bottom=3),
            ))
        cells.append(ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, size=20, color=_c('text_dim')))
        return ft.Container(
            content=ft.Row(cells, spacing=10,
                           vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=ft.Padding(left=12, top=12, right=10, bottom=12),
            border=ft.Border(bottom=ft.BorderSide(1, _c('divider'))),
            ink=True,
            on_click=on_click,
        )

    def _back(self, _=None):
        if self._view == 'text':
            self._show_group(self._group)
        elif self._view == 'group':
            self._show_main()
        else:
            self._close()

    # ── views ────────────────────────────────────────────────────────────────

    def _show_main(self):
        self._view, self._group = 'main', None
        self._clear_text()
        total = sum(len(g.pkgs) for g in self._groups)
        self._set_header(
            _tr('licenses_title', 'Licenses'),
            f"{total} {_tr('licenses_components', 'components')} · {len(self._groups)} "
            f"{_tr('licenses_types', 'license types')}")
        self._toolbar.controls.clear()
        self._list.controls.clear()
        for g in self._groups:
            self._list.controls.append(
                self._row(g.name, '', str(len(g.pkgs)),
                          lambda _, g=g: self._show_group(g)))
        if not self._groups:
            self._list.controls.append(ft.Text(_tr('licenses_empty', 'Nothing found'),
                                               size=13, color=_c('text_dim')))
        if not self._texts_path or total <= 1:
            self._list.controls.append(ft.Container(
                content=ft.Text(
                    _tr('licenses_not_generated',
                        'The full license list has not been generated yet. '
                        'Run main_app/load/gen_licenses.py before building.'),
                    size=12, color=_c('text_dim')),
                padding=12))
            if self._notes:
                self._list.controls.append(ft.Container(
                    content=ft.Text('\n'.join(self._notes), size=11,
                                    color=_c('text_dim'), selectable=True),
                    padding=ft.Padding(left=12, top=0, right=12, bottom=12)))
        self._page.update()

    def _show_group(self, group: _Group):
        self._view, self._group = 'group', group
        self._filter = ''
        self._search.value = ''
        self._clear_text()
        self._set_header(group.name, f"{len(group.pkgs)} {_tr('licenses_components', 'components')}")
        self._toolbar.controls.clear()
        if len(group.pkgs) > _SEARCH_MIN_ITEMS:
            self._toolbar.controls.append(ft.Container(
                content=self._search,
                padding=ft.Padding(left=8, top=4, right=8, bottom=6)))
        self._render_group()

    def _on_search(self, e):
        self._filter = (e.control.value or '')
        if self._view == 'group':
            self._render_group()

    def _render_group(self):
        group = self._group
        if group is None:
            return
        q = self._filter.strip().lower()
        shown = [p for p in group.pkgs if not q or q in p.name.lower()]
        self._list.controls.clear()
        for p in shown:
            self._list.controls.append(
                self._row(f'{p.name} {p.version}'.strip(), p.src, '',
                          lambda _, p=p: self._page.run_task(self._open_pkg, p)))
        if not shown:
            self._list.controls.append(ft.Container(
                content=ft.Text(_tr('licenses_empty', 'Nothing found'), size=13,
                                color=_c('text_dim')),
                alignment=ft.Alignment(0, 0), padding=24))
        self._page.update()

    async def _open_pkg(self, pkg: _Pkg):
        if self._disposed or self._view != 'group':
            return
        self._view = 'text'
        self._set_header(f'{pkg.name} {pkg.version}'.strip(),
                         self._group.name if self._group else '')
        self._toolbar.controls.clear()
        self._list.controls.clear()
        self._list.controls.append(self._loading_row())
        self._clear_text()
        self._page.update()

        end = None
        if pkg.off >= 0:
            kind, ref, offset, end = 'file', self._texts_path, pkg.off, pkg.off + pkg.length
        else:                                   # the app's own license
            own = _find_own_license_file()
            if own:
                kind, ref, offset = 'file', own, 0
            else:
                kind, ref, offset = 'text', _APP_LICENSE_NOTICE.format(
                    year=APP_COPYRIGHT_YEAR, holder=APP_COPYRIGHT_HOLDER), 0
        if self._disposed or self._view != 'text':
            return
        self._src_kind, self._src_ref, self._offset, self._end = kind, ref, offset, end
        self._list.controls.clear()
        await self._load_more()

    def _clear_text(self):
        self._src_kind, self._src_ref = '', ''
        self._offset, self._end, self._viewed = 0, None, 0
        self._more_ctrl = None

    async def _load_more(self, _=None):
        if self._disposed or self._view != 'text' or self._busy:
            return
        self._busy = True
        try:
            if self._src_kind == 'file':
                text, new_off, eof = await asyncio.to_thread(
                    _read_chunk, self._src_ref, self._offset, self._end)
            else:
                text, new_off, eof = _slice_text(self._src_ref, self._offset)
        except Exception as ex:
            text = f"{_tr('licenses_read_error', 'Could not read the license text')}: {ex}"
            new_off, eof = self._offset, True
        finally:
            self._busy = False
        if self._disposed or self._view != 'text':
            return

        self._viewed += max(0, new_off - self._offset)
        self._offset = new_off
        truncated = False
        if not eof and self._viewed >= _MAX_VIEW_BYTES:
            eof, truncated = True, True

        ctrls = self._list.controls
        if self._more_ctrl is not None:
            ctrls[:] = [c for c in ctrls if c is not self._more_ctrl]
            self._more_ctrl = None
        if text:
            ctrls.append(ft.Container(
                content=ft.Text(text, size=13, color=_c('text'), selectable=True,
                                style=ft.TextStyle(height=1.5)),
                padding=ft.Padding(left=12, top=8, right=12, bottom=8)))
        elif not ctrls:
            ctrls.append(ft.Container(
                content=ft.Text(
                    _tr('licenses_no_text', 'No license text is bundled for this component.'),
                    size=13, color=_c('text_dim')),
                padding=12))
        if truncated:
            ctrls.append(ft.Container(
                content=ft.Text(
                    _tr('licenses_truncated', 'The text is long and was cut here.'),
                    size=12, color=_c('text_dim')),
                padding=12))
        elif not eof:
            self._more_ctrl = ft.Container(
                content=ft.TextButton(
                    content=ft.Text(_tr('licenses_load_more', 'Show more'),
                                    color=_c('accent'), weight=ft.FontWeight.W_600),
                    on_click=lambda _: self._page.run_task(self._load_more),
                ),
                alignment=ft.Alignment(0, 0),
                padding=ft.Padding(left=0, top=4, right=0, bottom=12),
            )
            ctrls.append(self._more_ctrl)
        self._page.update()


# ── Full-page colour picker ───────────────────────────────────────────────────

_PICKER_HUES  = list(range(0, 360, 30))
_PICKER_ROWS  = [(0.25, 1.0), (0.5, 1.0), (0.75, 1.0), (1.0, 1.0),
                 (1.0, 0.75), (1.0, 0.5), (1.0, 0.3)]               # (saturation, brightness)
_PICKER_GRAYS = [1.0, 0.92, 0.84, 0.76, 0.68, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.0]


class ColorPickerPage:
    """Covers the whole window: palette grid (tap / click), hue-saturation-brightness
    sliders and a hex field - all of them edit the same colour. `on_apply(hex)` is
    called with '#RRGGBB' when the user presses Apply."""

    def __init__(self, page: ft.Page, initial_hex: str, on_apply):
        self._page     = page
        self._on_apply = on_apply
        self._root: ft.Control | None = None

        start = normalize_hex(initial_hex) or '#5865F2'
        self._h, self._s, self._v = _hex_to_hsv(start)

        self._preview_text = ft.Text('', size=22, weight=ft.FontWeight.BOLD)
        self._preview = ft.Container(
            content=self._preview_text,
            height=96, border_radius=14,
            alignment=ft.Alignment(0, 0),
            border=_border_all(1, _c('card_border')),
        )
        self._sl_h = self._slider(0, 360, self._h)
        self._sl_s = self._slider(0, 100, self._s * 100)
        self._sl_v = self._slider(0, 100, self._v * 100)
        self._hex_field = ft.TextField(
            label=_tr('color_hex_label', 'Hex code'),
            value=start,
            max_length=7,
            dense=True,
            prefix_icon=ft.Icons.TAG_ROUNDED,
            border_color=_c('card_border'),
            focused_border_color=_c('accent'),
            cursor_color=_c('accent'),
            label_style=ft.TextStyle(color=_c('text_dim'), size=12),
            text_style=ft.TextStyle(color=_c('text'), size=14),
            bgcolor=_c('input_bg'),
            border_radius=10,
            on_change=self._on_hex_change,
            on_submit=self._on_hex_change,
        )
        self._apply_label = ft.Text('', size=14, weight=ft.FontWeight.BOLD)
        self._apply_btn = ft.Container(
            content=ft.Row(
                [ft.Icon(ft.Icons.CHECK_ROUNDED, size=20), self._apply_label],
                alignment=ft.MainAxisAlignment.CENTER, spacing=8),
            height=48, border_radius=12, ink=True,
            on_click=self._apply,
        )
        self._apply_icon = self._apply_btn.content.controls[0]

    # ── helpers ──────────────────────────────────────────────────────────────

    def _slider(self, lo: float, hi: float, value: float) -> ft.Slider:
        return ft.Slider(min=lo, max=hi, value=value, on_change=self._on_slider,
                         inactive_color=_c('card_border'))

    def _hex(self) -> str:
        return _hsv_to_hex(self._h, self._s, self._v)

    def _refresh(self, sliders: bool = True, hex_field: bool = True):
        hexv, on_col = self._hex(), _on_color(self._hex())
        self._preview.bgcolor = hexv
        self._preview_text.value = hexv
        self._preview_text.color = on_col
        self._apply_btn.bgcolor = hexv
        self._apply_label.value = _tr('color_apply', 'Apply')
        self._apply_label.color = on_col
        self._apply_icon.color = on_col
        for sl in (self._sl_h, self._sl_s, self._sl_v):
            sl.active_color = hexv
            sl.thumb_color = hexv
        if sliders:
            self._sl_h.value = self._h
            self._sl_s.value = self._s * 100
            self._sl_v.value = self._v * 100
        if hex_field:
            self._hex_field.value = hexv
            self._hex_field.error_text = None

    def _slider_row(self, label_key: str, fallback: str, slider: ft.Slider) -> ft.Control:
        return ft.Column(
            [ft.Text(_tr(label_key, fallback), size=12, color=_c('text_dim')), slider],
            spacing=0,
        )

    def _swatch(self, hexv: str) -> ft.Control:
        return ft.Container(
            width=34, height=34, border_radius=8, bgcolor=hexv,
            border=_border_all(1, _c('card_border')),
            ink=True,
            on_click=lambda _, x=hexv: self._pick(x),
        )

    # ── events ───────────────────────────────────────────────────────────────

    def _pick(self, hexv: str):
        self._h, self._s, self._v = _hex_to_hsv(hexv)
        self._refresh()
        self._page.update()

    def _on_slider(self, _=None):
        self._h = float(self._sl_h.value or 0)
        self._s = float(self._sl_s.value or 0) / 100.0
        self._v = float(self._sl_v.value or 0) / 100.0
        self._refresh(sliders=False)
        self._page.update()

    def _on_hex_change(self, e):
        text = (e.control.value or '').strip()
        hexv = normalize_hex(text)
        if hexv:
            self._h, self._s, self._v = _hex_to_hsv(hexv)
            self._refresh(hex_field=False)
            self._hex_field.error_text = None
        else:
            self._hex_field.error_text = (
                _tr('color_hex_invalid', 'Invalid color code')
                if len(text.lstrip('#')) >= 6 else None)
        self._page.update()

    def _apply(self, _=None):
        hexv = self._hex()
        self._close()
        try:
            self._on_apply(hexv)
        except Exception as e:
            print(f'[ColorPicker] apply failed: {e}')

    # ── lifecycle ────────────────────────────────────────────────────────────

    def show(self):
        width = max(280, min(560, int(self._page.width or 560) - 24))

        palette = ft.Row(
            [self._swatch(_hsv_to_hex(h, s, v)) for s, v in _PICKER_ROWS for h in _PICKER_HUES]
            + [self._swatch(_hsv_to_hex(0, 0, g)) for g in _PICKER_GRAYS],
            wrap=True, spacing=8, run_spacing=8,
        )

        header = ft.Container(
            content=ft.Row(
                [
                    ft.IconButton(icon=ft.Icons.ARROW_BACK_ROUNDED, icon_color=_c('text'),
                                  on_click=self._close),
                    ft.Text(_tr('color_picker_title', 'Pick a color'), size=17,
                            weight=ft.FontWeight.BOLD, color=_c('text'), expand=True),
                ],
                spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding(left=6, top=6, right=6, bottom=6),
        )

        content = ft.ListView(
            [
                self._preview,
                ft.Container(height=14),
                ft.Text(_tr('color_picker_palette', 'Palette'), size=12,
                        weight=ft.FontWeight.BOLD, color=_c('text_dim')),
                ft.Container(height=6),
                palette,
                ft.Container(height=16),
                ft.Text(_tr('color_picker_adjust', 'Fine tune'), size=12,
                        weight=ft.FontWeight.BOLD, color=_c('text_dim')),
                self._slider_row('color_hue', 'Hue', self._sl_h),
                self._slider_row('color_saturation', 'Saturation', self._sl_s),
                self._slider_row('color_brightness', 'Brightness', self._sl_v),
                ft.Container(height=8),
                self._hex_field,
                ft.Container(height=14),
                self._apply_btn,
                ft.Container(height=24),
            ],
            spacing=0, expand=True,
            padding=ft.Padding(left=4, top=8, right=4, bottom=16),
        )

        body = ft.Row(
            [ft.Column([content], width=width)],
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            expand=True,
        )

        self._refresh()
        self._root = ft.Container(
            content=ft.SafeArea(
                content=ft.Column(
                    [header, _divider(), body],
                    spacing=0, expand=True,
                ),
                expand=True,
            ),
            bgcolor=_c('bg'),
            expand=True,
        )
        self._page.overlay.append(self._root)
        self._page.update()

    def _close(self, _=None):
        root, self._root = self._root, None
        try:
            if root is not None and root in self._page.overlay:
                self._page.overlay.remove(root)
            self._page.update()
        except Exception as e:
            print(f'[ColorPicker] close failed: {e}')