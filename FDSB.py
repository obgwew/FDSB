# Copyright (C) 2026 obgwew
# SPDX-License-Identifier: AGPL-3.0-or-later

# -*- coding: utf-8 -*-
# FDSB.py (root) . Flet 0.85.2+ / v1 API

import os
import re
import sys
import json
import shutil
import logging
import asyncio
import time
import zipfile 

import flet as ft

# ══════════════════════════════════════════════════════════════════════════════
#  PLATFORM DETECTION 
# ══════════════════════════════════════════════════════════════════════════════

def get_platform() -> str:
    env = os.getenv('FLET_PLATFORM', '').lower()
    if env in ('android', 'ios', 'windows', 'macos', 'linux', 'web'):
        return env
    if sys.platform.startswith('win'):
        return 'windows'
    if sys.platform.startswith('darwin'):
        return 'macos'
    if sys.platform.startswith('linux'):
        return 'linux'
    return 'unknown'


def is_mobile() -> bool:
    return get_platform() in ('android', 'ios')


def is_desktop() -> bool:
    return get_platform() in ('windows', 'macos', 'linux')


# ══════════════════════════════════════════════════════════════════════════════
#  WINDOW CONFIGURATION
# ══════════════════════════════════════════════════════════════════════════════

def _configure_window(page: ft.Page):
    platform = get_platform()

    if platform == 'windows':
        page.window.width  = 1350
        page.window.height = 700

    elif platform in ('macos', 'linux'):
        page.window.width      = 420
        page.window.height     = 720
        page.window.min_width  = 360
        page.window.min_height = 600
        page.window.resizable  = False

    elif platform in ('android', 'ios'):
        page.padding = 0 

    elif platform == 'web':
        page.padding = 0

    else:
        page.window.width  = 420
        page.window.height = 720


# ══════════════════════════════════════════════════════════════════════════════
#  PERSISTENT STORAGE PATHS
# ══════════════════════════════════════════════════════════════════════════════

def get_persistent_base_dir() -> str:
    storage_data = os.getenv('FLET_APP_STORAGE_DATA')
    if storage_data:
        return storage_data
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def get_app_data_dir() -> str:
    path = os.path.join(get_persistent_base_dir(), 'app_data')
    os.makedirs(path, exist_ok=True)
    return path


def _server_running() -> bool:
    fn = getattr(Server, 'is_running', None)
    if not callable(fn):
        print('[FDSB] Server.is_running missing - update Server.py and fgs_service.py')
        return True
    try:
        return bool(fn())
    except Exception as ex:
        print(f'[FDSB] Server.is_running failed: {ex}')
        return True


def clear_app_cache():
    protected = os.path.abspath(get_persistent_base_dir())
    cache_dir = os.getenv('FLET_APP_STORAGE_TEMP')
    if not cache_dir:
        return
    cache_dir = os.path.abspath(cache_dir)
    if (not os.path.isdir(cache_dir) or cache_dir == protected
            or protected.startswith(cache_dir + os.sep)):
        return
    for e in os.scandir(cache_dir):
        try:
            if e.is_dir(follow_symlinks=False):
                shutil.rmtree(e.path)
            else:
                os.remove(e.path)
        except Exception as ex:
            print(f'[Cache] could not remove {e.path}: {ex}')


def get_resource_path(*parts: str) -> str:
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


from main_app.langs._translations import Translations
from main_app.settings_app import (
    get_current_lang, init_theme, init_app_settings, apply_page_theme,
)
from main_app.theme.theme_engine import ThemeEngine
from main_app.main import BotDashboardScreen, TOKEN_NOTICE, token_notice_seen
from main_app.load.motion import SlideStack
from main_app.load.updater import check_for_updates
from main_app.load.token_vault import TokenVault
from main_app.settings_app import SettingsAppScreen

logging.getLogger('discord').setLevel(logging.INFO)

from main_app.core_fdsb import Server

icon_path = get_resource_path('main_app', 'icons', 'FDSB.png')

# ══════════════════════════════════════════════════════════════════════════════
#  TRANSLATION HELPER
# ══════════════════════════════════════════════════════════════════════════════

def _t(key: str) -> str:
    return Translations.get(key, get_current_lang())


def _tr(key: str, fallback: str) -> str:
    try:
        value = _t(key)
    except Exception:
        return fallback
    return fallback if (not value or value == key) else value


def _ar(text: str) -> str:
    return text

# ══════════════════════════════════════════════════════════════════════════════
#  LINKS
# ══════════════════════════════════════════════════════════════════════════════

DISCORD_POLICY_URL = 'https://support-dev.discord.com/hc/en-us/articles/8563934450327-Discord-Developer-Policy'
DISCORD_PORTAL_URL = 'https://discord.com/developers/applications'
PRIVACY_POLICY_URL = 'https://obgwew.github.io/FDSB/privacy-policy.html'
DISCORD_INVITE_URL = 'https://discord.gg/y8ka8fezb5'


async def _open_url(page: ft.Page, url: str):
    try:
        await page.launch_url(url)
    except Exception as ex:
        print(f'[FDSB] could not open {url}: {ex}')

# ══════════════════════════════════════════════════════════════════════════════
#  STORAGE
# ══════════════════════════════════════════════════════════════════════════════

APP_DATA_DIR = get_app_data_dir()


def ensure_app_data_dir():
    os.makedirs(APP_DATA_DIR, exist_ok=True)


COUNTER_FILE = os.path.join(APP_DATA_DIR, 'counter.json')


def get_bot_dir(bot_name: str) -> str:
    safe = "".join(c for c in bot_name if c.isalnum() or c in (' ', '-', '_')).strip()
    return os.path.join(APP_DATA_DIR, safe.replace(' ', '_') or 'bot')


def get_bot_dir_by_id(bot_id: int) -> str:
    return os.path.join(APP_DATA_DIR, f'bot_{int(bot_id):04d}')


def _next_bot_number() -> int:
    ensure_app_data_dir()
    last = 0
    try:
        with open(COUNTER_FILE, 'r', encoding='utf-8') as f:
            last = int(json.load(f).get('last_id', 0))
    except Exception:
        last = 0
    for e in os.scandir(APP_DATA_DIR):
        m = re.fullmatch(r'bot_(\d+)', e.name)
        if e.is_dir() and m:
            last = max(last, int(m.group(1)))
    n = last + 1
    tmp = COUNTER_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'last_id': n}, f)
    os.replace(tmp, COUNTER_FILE)
    return n


def rename_bot(bot_dir: str, new_name: str) -> bool:
    path = os.path.join(bot_dir, 'bot_files', 'config.json')
    try:
        with open(path, 'r', encoding='utf-8') as f:
            config = json.load(f)
        config['name'] = new_name.strip() or config.get('name', 'My Bot')
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f'[Storage] rename failed {path}: {e}')
        return False


def save_bot_data(bot_data: dict) -> dict:
    ensure_app_data_dir()
    bot_id        = _next_bot_number()
    bot_dir       = get_bot_dir_by_id(bot_id)
    bot_files_dir = os.path.join(bot_dir, 'bot_files')
    os.makedirs(bot_dir,       exist_ok=True)
    os.makedirs(bot_files_dir, exist_ok=True)

    saved_image_path = ''
    original_image   = bot_data.get('image', '')
    if original_image and os.path.isfile(original_image):
        ext  = os.path.splitext(original_image)[1]
        dest = os.path.join(bot_dir, f'avatar{ext}')
        shutil.copy2(original_image, dest)
        saved_image_path = dest

    config = {
        'id':            bot_id,
        'name':          bot_data.get('name', 'My Bot'),
        'image':         saved_image_path,
        'token_storage': 'secure',
    }
    with open(os.path.join(bot_files_dir, 'config.json'), 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    config['_dir'] = bot_dir
    return config


def load_all_bots() -> list:
    ensure_app_data_dir()
    bots = []
    for entry in os.scandir(APP_DATA_DIR):
        if not entry.is_dir():
            continue
        config_path = os.path.join(entry.path, 'bot_files', 'config.json')
        if not os.path.isfile(config_path):
            continue
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            if config.get('image') and not os.path.isfile(config['image']):
                config['image'] = ''
            config['_dir'] = entry.path
            bots.append(config)
        except Exception as e:
            print(f"[Storage] error {config_path}: {e}")
    return bots


def bot_exists(bot_name: str) -> bool:
    return os.path.isfile(
        os.path.join(get_bot_dir(bot_name), 'bot_files', 'config.json')
    )

_BACKUP_ROOTS      = ('bot_commands', 'bot_events', 'bot_vars')
_BACKUP_KNOWN_TOPS = _BACKUP_ROOTS + ('bot_files',)
_BACKUP_MAX_BYTES  = 300 * 1024 * 1024
_CONFIG_PROTECTED  = {'id', 'name', 'image', 'token_storage', 'token', '_dir'}


def _backup_members(zf: zipfile.ZipFile) -> list:
    """[(ZipInfo, [path parts], is_dir)] with unsafe names dropped and a single
    wrapper folder (e.g. "MyBot_backup/") stripped."""
    entries = []
    for info in zf.infolist():
        name  = info.filename.replace('\\', '/')
        parts = [p for p in name.split('/') if p not in ('', '.')]
        if (not parts or name.startswith('/') or '..' in parts
                or re.match(r'^[A-Za-z]:', parts[0]) or parts[0] == '__MACOSX'):
            continue
        entries.append((info, parts, info.is_dir() or name.endswith('/')))

    tops = {p[0] for _, p, _ in entries}
    if (len(tops) == 1 and next(iter(tops)) not in _BACKUP_KNOWN_TOPS
            and any(len(p) > 1 for _, p, _ in entries)):
        entries = [(i, p[1:], d) for i, p, d in entries if len(p) > 1]
    return entries


def is_valid_backup_zip(path: str) -> bool:
    try:
        with zipfile.ZipFile(path, 'r') as zf:
            entries = _backup_members(zf)
    except Exception:
        return False
    return any(parts[0] in _BACKUP_ROOTS for _, parts, _ in entries)


def restore_bot_backup(bot_dir: str, zip_path: str, keep_image: bool = False) -> tuple:
    """Blocking. Returns (restored_file_count, error_text). keep_image=True when the
    user picked an image for the new bot (the backup's avatar is then ignored)."""
    root        = os.path.realpath(bot_dir)
    restored    = 0
    old_cfg     = None
    avatar_dest = ''

    try:
        with zipfile.ZipFile(zip_path, 'r') as zf:
            entries = _backup_members(zf)
            if sum(i.file_size for i, _, d in entries if not d) > _BACKUP_MAX_BYTES:
                return 0, 'backup is too large'

            for info, parts, is_dir in entries:
                if is_dir:
                    continue
                rel = '/'.join(parts)

                if rel == 'bot_files/config.json':
                    try:
                        old_cfg = json.loads(zf.read(info).decode('utf-8'))
                    except Exception:
                        old_cfg = None
                    continue
                if rel.endswith('.tmp'):
                    continue

                is_avatar = len(parts) == 1 and os.path.splitext(parts[0])[0] == 'avatar'
                if is_avatar and keep_image:
                    continue

                dest = os.path.realpath(os.path.join(root, *parts))
                if dest != root and not dest.startswith(root + os.sep):
                    continue                       # path escapes the bot folder
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with zf.open(info) as src, open(dest, 'wb') as out:
                    shutil.copyfileobj(src, out)
                restored += 1
                if is_avatar:
                    avatar_dest = dest
    except Exception as ex:
        return restored, str(ex)

    # Merge the backup's extra config keys into the NEW bot's config
    cfg_path = os.path.join(root, 'bot_files', 'config.json')
    try:
        with open(cfg_path, 'r', encoding='utf-8') as f:
            cfg = json.load(f)
        changed = False
        if isinstance(old_cfg, dict):
            for k, v in old_cfg.items():
                if k not in _CONFIG_PROTECTED:
                    cfg[k] = v
                    changed = True
        if avatar_dest and not cfg.get('image'):
            cfg['image'] = avatar_dest
            changed = True
        if changed:
            with open(cfg_path, 'w', encoding='utf-8') as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception as ex:
        return restored, str(ex)

    return restored, ''


# ══════════════════════════════════════════════════════════════════════════════
#  TOKEN VALIDATOR
# ══════════════════════════════════════════════════════════════════════════════

DISCORD_TOKEN_RE = re.compile(
    r'^[A-Za-z0-9_-]{24,28}'   
    r'\.'
    r'[A-Za-z0-9_-]{6}'        
    r'\.'
    r'[A-Za-z0-9_-]{27,38}$'   
)


def is_valid_discord_token(token: str) -> bool:
    if token == 'admin':
        return True
    return bool(DISCORD_TOKEN_RE.match(token))


def _c(key: str) -> str:
    return ThemeEngine.hex(key)


# ══════════════════════════════════════════════════════════════════════════════
#  BACK-BUTTON HANDLING
# ══════════════════════════════════════════════════════════════════════════════

_NAV_STACK: list = []  
_CURRENT_SCREEN = {'kind': None, 'dashboard': None, 'main_view': None}


def _nav_push(back_fn):
    _NAV_STACK.append(back_fn)


def _nav_pop() -> bool:
    if _NAV_STACK:
        fn = _NAV_STACK.pop()
        fn()
        return True
    return False


def _nav_clear():
    _NAV_STACK.clear()


def _dashboard_back(dashboard) -> bool:
    if dashboard is None:
        return False

    handler = getattr(dashboard, 'handle_back', None)
    if callable(handler):
        try:
            return bool(handler())
        except Exception as ex:
            print(f'[FDSB] dashboard.handle_back failed: {ex}')
            return False

    try:
        children = list(vars(dashboard).values())
    except TypeError:
        children = []
    for child in children:
        if child is dashboard or isinstance(child, (str, int, float, bool, dict, list, tuple, set)):
            continue
        child_handler = getattr(child, 'handle_back', None)
        if callable(child_handler):
            try:
                if child_handler():
                    return True
            except Exception as ex:
                print(f'[FDSB] child.handle_back failed: {ex}')
    return False

_EXIT_STATE = {'dialog': None, 'view': None, 'asking': False}


async def _resolve_pop(should_pop: bool):
    view = _EXIT_STATE.get('view')
    if view is None:
        return
    try:
        await view.confirm_pop(should_pop)
    except Exception as ex:
        print(f'[FDSB] confirm_pop({should_pop}) failed: {ex}')


def _show_exit_confirm(page: ft.Page):
    if _EXIT_STATE['asking']:
        return
    _EXIT_STATE['asking'] = True

    async def _stay(_=None):
        _EXIT_STATE['asking'] = False
        page.pop_dialog()
        await _resolve_pop(False)     

    async def _exit(_=None):
        _EXIT_STATE['asking'] = False
        page.pop_dialog()
        await _resolve_pop(True)

    async def _dismissed(_=None):
        if _EXIT_STATE['asking']:
            _EXIT_STATE['asking'] = False
            await _resolve_pop(False)

    dlg = ft.AlertDialog(
        modal=False,
        title=ft.Text(
            _t('exit_title'),
            color=_c('text'),
            weight=ft.FontWeight.BOLD,
            text_align=ft.TextAlign.CENTER,
        ),
        content=ft.Text(
            _t('exit_message'),
            color=_c('text'),
            text_align=ft.TextAlign.CENTER,
        ),
        actions=[
            ft.TextButton(
                content=ft.Text(_t('exit_stay'), color=_c('text')),
                on_click=_stay,
            ),
            ft.TextButton(
                content=ft.Text(_t('exit_confirm'), color=_c('danger')),
                on_click=_exit,
            ),
        ],
        actions_alignment=ft.MainAxisAlignment.CENTER,
        bgcolor=_c('popup_bg'),
        shape=ft.RoundedRectangleBorder(radius=16),
        on_dismiss=_dismissed,
    )
    _EXIT_STATE['dialog'] = dlg
    page.show_dialog(dlg)


def _perform_back(page: ft.Page = None, ask_exit: bool = True) -> bool:
    try:
        if page is not None and page.pop_dialog() is not None:
            return True

        if _CURRENT_SCREEN.get('kind') == 'dashboard':
            if _dashboard_back(_CURRENT_SCREEN.get('dashboard')):
                return True

        if _nav_pop():
            return True

        if page is not None and ask_exit:
            _show_exit_confirm(page)
        return True
    except Exception as ex:
        print(f'[FDSB] back failed: {ex}')
        return True


_ROOT = {'stack': None, 'prev_kind': None}


def _root_stack(page: ft.Page) -> SlideStack:
    if _ROOT['stack'] is None:
        _ROOT['stack'] = SlideStack(page)
    return _ROOT['stack']


def _set_body(page: ft.Page, content: ft.Control):
    body = ft.SafeArea(content=content, expand=True) if is_mobile() else content

    body.key = f"screen_{_CURRENT_SCREEN['kind']}_{time.time()}"

    root = _root_stack(page)
    prev, kind = _ROOT['prev_kind'], _CURRENT_SCREEN['kind']
    _ROOT['prev_kind'] = kind
    if prev == 'main' and kind in ('dashboard', 'settings', 'create'):
        direction = 1
    elif prev in ('dashboard', 'settings', 'create') and kind == 'main':
        direction = -1
    else:
        direction = 0

    async def _handle_view_pop(e):
        view = page.views[0] if page.views else None
        _EXIT_STATE['view'] = view
        _perform_back(page)
        if not _EXIT_STATE['asking'] and view is not None:
            try:
                await view.confirm_pop(False)
            except Exception:
                pass

    if not page.views:
        page.views.append(
            ft.View(
                route='/',
                controls=[root.control],
                padding=0,
                can_pop=False,
                on_confirm_pop=_handle_view_pop,
            )
        )
    else:
        if page.views[0].controls != [root.control]:
            page.views[0].controls = [root.control]
        page.views[0].can_pop = False
        page.views[0].on_confirm_pop = _handle_view_pop

    root.show(body, direction, push=False)
    page.update()


# ══════════════════════════════════════════════════════════════════════════════
#  WARNING DIALOG
# ══════════════════════════════════════════════════════════════════════════════

def _show_warning(page: ft.Page, message: str):
    def _close(_):
        page.pop_dialog()

    dlg = ft.AlertDialog(
        modal=True,
        title=ft.Text(
            '!',
            color=_c('danger'),
            size=28,
            weight=ft.FontWeight.BOLD,
            text_align=ft.TextAlign.CENTER,
        ),
        content=ft.Text(
            message,
            color=_c('text'),
            text_align=ft.TextAlign.CENTER,
        ),
        actions=[
            ft.TextButton(
                content=ft.Text(_t('ok'), color=_c('danger')),
                on_click=_close,
            ),
        ],
        actions_alignment=ft.MainAxisAlignment.CENTER,
        bgcolor=_c('popup_bg'),
        shape=ft.RoundedRectangleBorder(radius=16),
    )
    page.show_dialog(dlg)

def _count_files(folder: str, suffix: str) -> int:
    n = 0
    try:
        with os.scandir(folder) as it:
            for e in it:
                if e.is_file() and e.name.endswith(suffix):
                    n += 1
    except Exception:
        pass
    return n


def _var_names(folder: str) -> set:
    names = set()
    try:
        entries = [e for e in os.scandir(folder)
                   if e.is_file() and e.name.endswith('.json')]
    except Exception:
        return names
    for e in entries:
        try:
            with open(e.path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict):
                name = (data.get('name') or '').strip().lower()
                if name:
                    names.add(name)
        except Exception:
            pass
    return names


def count_bot_items(bot_dir: str) -> tuple:
    """Blocking. Returns (commands_count, variables_count)."""
    cmds = (_count_files(os.path.join(bot_dir, 'bot_commands'), '.fds')
            + _count_files(os.path.join(bot_dir, 'bot_events'), '.fds'))
    names = _var_names(os.path.join(bot_dir, 'bot_vars'))
    for scoped in ('user_vars', 'guild_vars'):
        names |= _var_names(os.path.join(bot_dir, scoped))
    return cmds, len(names)


# ══════════════════════════════════════════════════════════════════════════════
#  BOT CARD
# ══════════════════════════════════════════════════════════════════════════════

def build_bot_card(
    bot_data: dict,
    on_open_dashboard,
) -> ft.Container:

    img_path = bot_data.get('image', '')
    if img_path and os.path.isfile(img_path):
        avatar = ft.Image(
            src=img_path,
            width=42, height=42,
            fit=ft.BoxFit.COVER,
            border_radius=21,
        )
    else:
        avatar = ft.Container(
            content=ft.Text(_t('avatar_none'), size=11, color=_c('text_dim')),
            width=42, height=42,
            border_radius=21,
            bgcolor=_c('icon_bg'),
            alignment=ft.Alignment(0, 0),
        )

    name_lbl = ft.Text(
        bot_data.get('name', 'Bot'),
        size=14,
        weight=ft.FontWeight.BOLD,
        color=_c('text'),
    )

    # yellow "token needed" badge: hidden until MainView.refresh_badges() finds
    # out that this bot lost its token (app data came back after a reinstall)
    badge = ft.Container(
        content=ft.Row(
            [ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, size=12, color=_c('warning')),
             ft.Text(_tr('token_archived_badge', 'Token needed'), size=10,
                     color=_c('warning'), weight=ft.FontWeight.W_700)],
            spacing=4, tight=True,
        ),
        bgcolor=ft.Colors.with_opacity(0.14, _c('warning')),
        border_radius=8,
        padding=ft.Padding(left=8, top=2, right=8, bottom=2),
        visible=False,
    )

    go_btn = ft.IconButton(
        icon=ft.Icons.ARROW_FORWARD_ROUNDED,
        icon_color=_c('text_on_accent'),
        bgcolor=_c('accent'),
        icon_size=18,
        on_click=lambda _: on_open_dashboard(bot_data),
        tooltip=_t('open_dashboard'),
        style=ft.ButtonStyle(shape=ft.CircleBorder()),
    )

    # counters, centred at the bottom of the card; the real numbers are filled
    # in by MainView.fill_counts() so opening the list stays instant
    def _stat(icon, color_key='text_dim'):
        lbl = ft.Text('', size=11, color=_c('text_dim'), weight=ft.FontWeight.W_500)
        return lbl, ft.Row(
            [ft.Icon(icon, size=13, color=_c('text_dim')), lbl],
            spacing=4, tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    cmds_lbl, cmds_row = _stat(ft.Icons.CODE_ROUNDED)
    vars_lbl, vars_row = _stat(ft.Icons.TUNE_ROUNDED)
    cmds_lbl.value = _t('total_cmds_count').format(count='…')
    vars_lbl.value = _t('total_vars_count').format(count='…')

    counters = ft.Row(
        [cmds_row, vars_row],
        alignment=ft.MainAxisAlignment.CENTER,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=18, run_spacing=2, wrap=True,
    )

    side = ft.BorderSide(1, _c('card_border'))
    return ft.Container(
        content=ft.Column(
            [
                ft.Row(
                    [avatar, ft.Column([name_lbl, badge], spacing=3, expand=True), go_btn],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                ),
                counters,
            ],
            spacing=6,
        ),
        padding=ft.Padding(left=14, top=10, right=14, bottom=10),
        bgcolor=_c('card_bg'),
        border_radius=12,
        border=ft.Border(left=side, top=side, right=side, bottom=side),
        data={'dir': bot_data.get('_dir', ''), 'cmds': cmds_lbl, 'vars': vars_lbl,
              'badge': badge},
        # tapping anywhere on the card opens the bot (the arrow button still works)
        ink=True,
        on_click=lambda _: on_open_dashboard(bot_data),
    )


# ══════════════════════════════════════════════════════════════════════════════
#  COMMUNITY CARD (compact strip shown under the bots list)
#  The banner lives inside the same strip: a wave that is faint on one side and
#  fully visible on the other. It is drawn from a small generated SVG, so it
#  always follows the theme's Discord colour.
#  Optional artwork: main_app/icons/community_banner.png (shown with the same
#  fade instead of the wave) and main_app/icons/community_logo.png (square logo).
# ══════════════════════════════════════════════════════════════════════════════

def _community_wave_svg(color: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 84" '
        'preserveAspectRatio="none">'
        '<defs>'
        f'<linearGradient id="a" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0" stop-color="{color}" stop-opacity="0.03"/>'
        f'<stop offset="0.55" stop-color="{color}" stop-opacity="0.32"/>'
        f'<stop offset="1" stop-color="{color}" stop-opacity="0.95"/></linearGradient>'
        f'<linearGradient id="b" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0" stop-color="{color}" stop-opacity="0.0"/>'
        f'<stop offset="0.6" stop-color="{color}" stop-opacity="0.18"/>'
        f'<stop offset="1" stop-color="{color}" stop-opacity="0.55"/></linearGradient>'
        '</defs>'
        '<path d="M0,38 C110,8 230,68 380,40 S660,6 800,32 L800,84 L0,84 Z" fill="url(#b)"/>'
        '<path d="M0,56 C130,30 250,82 420,56 S690,30 800,52 L800,84 L0,84 Z" fill="url(#a)"/>'
        '</svg>'
    )


def _community_banner_src(color: str) -> str:
    """Path of the wave SVG (rewritten only when the colour changed)."""
    path = os.path.join(APP_DATA_DIR, 'community_banner.svg')
    svg  = _community_wave_svg(color)
    try:
        old = ''
        if os.path.isfile(path):
            with open(path, 'r', encoding='utf-8') as f:
                old = f.read()
        if old != svg:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(svg)
    except Exception as ex:
        print(f'[FDSB] could not write community banner: {ex}')
        return ''
    return path


def build_community_card(on_open) -> ft.Container:
    blurple     = _c('discord')
    png_path    = get_resource_path('main_app', 'icons', 'community_banner.png')
    logo_path   = get_resource_path('main_app', 'icons', 'community_logo.png')
    strip_h     = 84
    logo_size   = 48

    # ── banner (fills the whole strip) ───────────────────────────────────────
    layers = []
    if os.path.isfile(png_path):
        layers.append(ft.Container(
            content=ft.Image(src=png_path, fit=ft.BoxFit.COVER, width=4000, height=strip_h),
            left=0, right=0, top=0, bottom=0,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
        ))
        # fade: card colour on the left -> transparent on the right
        layers.append(ft.Container(
            left=0, right=0, top=0, bottom=0,
            gradient=ft.LinearGradient(
                begin=ft.Alignment(-1, 0), end=ft.Alignment(1, 0),
                colors=[_c('card_bg'), _c('card_bg') + '99', '#00000000'],
            ),
        ))
    else:
        wave = _community_banner_src(blurple)
        if wave:
            layers.append(ft.Container(
                content=ft.Image(src=wave, fit=ft.BoxFit.FILL, width=4000, height=strip_h),
                left=0, right=0, top=0, bottom=0,
                clip_behavior=ft.ClipBehavior.HARD_EDGE,
            ))

    # ── logo ─────────────────────────────────────────────────────────────────
    if os.path.isfile(logo_path):
        logo_content = ft.Image(src=logo_path, width=logo_size, height=logo_size,
                                fit=ft.BoxFit.COVER)
    else:
        logo_content = ft.Icon(ft.Icons.FORUM_ROUNDED, color='#FFFFFF', size=24)

    logo = ft.Container(
        content=logo_content,
        width=logo_size, height=logo_size,
        border_radius=logo_size // 2,
        bgcolor=blurple,
        alignment=ft.Alignment(0, 0),
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
    )

    # ── join pill (white on the fully visible side of the wave) ──────────────
    join_btn = ft.Container(
        content=ft.Row(
            [ft.Text(_tr('community_join', 'Join the Discord server'),
                     color=blurple, size=12, weight=ft.FontWeight.W_700),
             ft.Icon(ft.Icons.OPEN_IN_NEW_ROUNDED, color=blurple, size=14)],
            spacing=6, tight=True,
        ),
        bgcolor='#FFFFFF',
        border_radius=18,
        padding=ft.Padding(left=14, top=8, right=14, bottom=8),
    )

    info = ft.Row(
        [
            logo,
            ft.Column(
                [
                    ft.Text(_tr('community_title', 'Join our community'),
                            size=14, weight=ft.FontWeight.BOLD, color=_c('text')),
                    ft.Text(_tr('community_subtitle',
                                'Get help, share your bots and follow every update. '
                                'We have your back.'),
                            size=11, color=_c('text_dim'), max_lines=2,
                            overflow=ft.TextOverflow.ELLIPSIS),
                ],
                spacing=2, expand=True,
                alignment=ft.MainAxisAlignment.CENTER,
            ),
            join_btn,
        ],
        spacing=12,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    layers.append(ft.Container(
        content=info,
        left=0, right=0, top=0, bottom=0,
        padding=ft.Padding(left=14, top=0, right=14, bottom=0),
    ))

    side = ft.BorderSide(1, _c('card_border'))
    return ft.Container(
        content=ft.Stack(layers, height=strip_h),
        height=strip_h,
        bgcolor=_c('card_bg'),
        border=ft.Border(left=side, top=side, right=side, bottom=side),
        border_radius=16,
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
        ink=True,
        on_click=lambda _: on_open(),
    )


# ══════════════════════════════════════════════════════════════════════════════
#  CREATE BOT (full page)
# ══════════════════════════════════════════════════════════════════════════════

async def create_bot(page: ft.Page, data: dict) -> bool:
    """Create the bot folder, store the token in the vault and (optionally)
    restore a backup into it. Returns True when the bot exists afterwards."""
    token = data.get('token', '')

    try:
        config = save_bot_data(data)
    except Exception as e:
        print(f'[FDSB] create bot failed: {e}')
        _show_warning(
            page,
            _tr('create_bot_failed', 'Could not create the bot: {error}').format(error=e),
        )
        return False

    bot_dir = config['_dir']

    try:
        await TokenVault.set(TokenVault.bot_id_from_dir(bot_dir), token)
    except Exception as e:
        print(f'[FDSB] secure token storage failed: {e}')
        shutil.rmtree(bot_dir, ignore_errors=True)
        _show_warning(page, _t('token_store_failed'))
        return False

    import_zip = data.get('import_zip', '')
    if import_zip and os.path.isfile(import_zip):
        count, err = await asyncio.to_thread(
            restore_bot_backup, bot_dir, import_zip, bool(data.get('image')))
        if os.path.basename(os.path.dirname(import_zip)) == '_import_tmp':
            shutil.rmtree(os.path.dirname(import_zip), ignore_errors=True)
        if err:
            print(f'[FDSB] backup restore failed after {count} files: {err}')
            _show_warning(
                page,
                _tr('import_zip_restore_failed',
                    'The bot was created, but restoring the backup failed: {error}'
                    ).format(error=err),
            )

    return True


class CreateBotScreen:

    def __init__(self, page: ft.Page, on_back: callable, on_create: callable):
        self._page      = page
        self._on_back   = on_back
        self._on_create = on_create
        self._img_path  = ''
        self._busy      = False
        self._built     = False

        self._agree_policy  = False
        self._agree_privacy = False

        self._file_picker        = ft.FilePicker()
        self._import_file_picker = ft.FilePicker()
        self._import_zip_path    = ''

        # ── avatar ───────────────────────────────────────────────────────────
        self._avatar_stack = ft.Stack(
            [
                ft.Container(
                    content=ft.Text(
                        _t('image_label'),
                        size=12,
                        color=_c('text'),
                        text_align=ft.TextAlign.CENTER,
                    ),
                    width=80, height=80,
                    bgcolor=_c('icon_bg'),
                    border_radius=40,
                    alignment=ft.Alignment(0, 0),
                )
            ],
            width=80, height=80,
        )
        self._pick_btn = ft.TextButton(
            content=ft.Row(
                [ft.Icon(ft.Icons.ADD_PHOTO_ALTERNATE_OUTLINED, color=_c('accent')),
                 ft.Text(_t('image_label'), color=_c('accent'))],
                spacing=4, tight=True,
            ),
            on_click=self._pick_image,
        )

        # ── name / token ─────────────────────────────────────────────────────
        self._name_field = ft.TextField(
            label=_t('name_label'),
            hint_text=_t('name_hint'),
            border_color=_c('input_border'),
            focused_border_color=_c('accent'),
            cursor_color=_c('accent'),
            bgcolor=_c('input_bg'),
            border_radius=10,
            label_style=ft.TextStyle(color=_c('text'), size=13),
            text_style=ft.TextStyle(color=_c('text'), size=13),
            hint_style=ft.TextStyle(color=_c('text_dim'), size=13),
            on_change=lambda e: self._refresh_state(),
        )
        self._token_field = ft.TextField(
            label=_t('token_label'),
            hint_text=_t('token_hint'),
            password=True,
            can_reveal_password=True,
            border_color=_c('input_border'),
            focused_border_color=_c('accent'),
            cursor_color=_c('accent'),
            bgcolor=_c('input_bg'),
            border_radius=10,
            label_style=ft.TextStyle(color=_c('text'), size=13),
            text_style=ft.TextStyle(color=_c('text'), size=13),
            hint_style=ft.TextStyle(color=_c('text_dim'), size=13),
            on_change=self._on_token_change,
        )
        self._portal_btn = ft.TextButton(
            content=ft.Row(
                [ft.Icon(ft.Icons.OPEN_IN_NEW_ROUNDED, size=16, color=_c('accent')),
                 ft.Text(
                     _tr('discord_portal_link',
                         'Create a bot in the Discord Developer Portal'),
                     size=12, color=_c('accent'), expand=True,
                 )],
                spacing=6, tight=True,
            ),
            on_click=lambda _: self._page.run_task(_open_url, self._page, DISCORD_PORTAL_URL),
        )

        # ── backup import ────────────────────────────────────────────────────
        self._import_status_text = ft.Text('', size=11)
        self._import_btn = ft.OutlinedButton(
            content=ft.Row(
                [ft.Icon(ft.Icons.UNARCHIVE_OUTLINED, size=16, color=_c('accent')),
                 ft.Text(_t('import_zip_btn'), size=13, color=_c('accent'))],
                spacing=6, tight=True,
            ),
            on_click=self._pick_import_zip,
            disabled=True,
            style=ft.ButtonStyle(
                side=ft.BorderSide(1, _c('accent')),
                shape=ft.RoundedRectangleBorder(radius=10),
                padding=ft.Padding(left=12, top=8, right=12, bottom=8),
            ),
        )
        self._import_clear_btn = ft.IconButton(
            icon=ft.Icons.CLOSE,
            icon_size=16,
            icon_color=_c('danger'),
            visible=False,
            tooltip=_t('import_zip_clear'),
            on_click=self._clear_import_zip,
        )

        # ── agreements ───────────────────────────────────────────────────────
        self._policy_switch = ft.Switch(
            value=False, active_color=_c('accent'), on_change=self._on_policy_change)
        self._privacy_switch = ft.Switch(
            value=False, active_color=_c('accent'), on_change=self._on_privacy_change)
        self._consent_hint = ft.Text(
            _tr('consent_required_hint', 'Turn on both switches to create the bot.'),
            size=11, color=_c('text_dim'),
        )

        # ── create button ────────────────────────────────────────────────────
        self._create_label = ft.Text(
            _t('make'), color='#FFFFFF', size=14, weight=ft.FontWeight.W_600)
        self._create_btn = ft.FilledButton(
            content=ft.Row(
                [ft.Icon(ft.Icons.ADD_ROUNDED, color='#FFFFFF', size=18),
                 self._create_label],
                spacing=6, tight=True,
                alignment=ft.MainAxisAlignment.CENTER,
            ),
            on_click=self._submit,
            disabled=True,
            height=46,
            style=ft.ButtonStyle(
                bgcolor={ft.ControlState.DEFAULT: _c('accent'),
                         ft.ControlState.DISABLED: _c('card_border')},
                color='#FFFFFF',
                shape=ft.RoundedRectangleBorder(radius=12),
            ),
        )

        self._refresh_state()

    # ── helpers ──────────────────────────────────────────────────────────────

    def _ensure_service(self, service):
        try:
            if service not in self._page.services:
                self._page.services.append(service)
        except Exception as ex:
            print(f'[CreateBot] could not register picker: {ex}')

    def _link_text(self, template: str, link_text: str, url: str) -> ft.Text:
        """Text with a tappable link inside it. `template` holds "{link}" where the
        link goes, so every language can place it where its grammar wants."""
        before, _sep, after = template.partition('{link}')
        spans = []
        if before:
            spans.append(ft.TextSpan(before))
        spans.append(ft.TextSpan(
            link_text,
            style=ft.TextStyle(
                color=_c('accent'),
                weight=ft.FontWeight.BOLD,
                decoration=ft.TextDecoration.UNDERLINE,
            ),
            on_click=lambda _, u=url: self._page.run_task(_open_url, self._page, u),
        ))
        if after:
            spans.append(ft.TextSpan(after))
        return ft.Text(spans=spans, size=13, color=_c('text'), expand=True)

    def _consent_row(self, switch: ft.Switch, text: ft.Control) -> ft.Control:
        return ft.Row(
            [switch, text],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _section_label(self, text: str) -> ft.Control:
        return ft.Text(text, size=12, weight=ft.FontWeight.BOLD, color=_c('text_dim'))

    # ── state ────────────────────────────────────────────────────────────────

    def _consent_ok(self) -> bool:
        return self._agree_policy and self._agree_privacy

    def _refresh_state(self):
        name_ok  = bool((self._name_field.value or '').strip())
        token    = (self._token_field.value or '').strip()
        token_ok = bool(token) and is_valid_discord_token(token)
        ready    = name_ok and token_ok

        self._import_btn.disabled = (not ready) or self._busy

        if self._import_zip_path:
            pass
        elif not ready:
            self._import_status_text.value = _t('import_zip_disabled_hint')
            self._import_status_text.color = _c('text_dim')
        else:
            self._import_status_text.value = ''

        self._create_btn.disabled  = (not self._consent_ok()) or self._busy
        self._consent_hint.visible = not self._consent_ok()

        if self._built:
            self._page.update()

    def _on_token_change(self, _=None):
        if self._token_field.error:
            self._token_field.error = None
        self._refresh_state()

    def _on_policy_change(self, e):
        self._agree_policy = bool(e.control.value)
        self._refresh_state()

    def _on_privacy_change(self, e):
        self._agree_privacy = bool(e.control.value)
        self._refresh_state()

    # ── image / backup pickers ───────────────────────────────────────────────

    async def _pick_image(self, _):
        self._ensure_service(self._file_picker)
        files = await self._file_picker.pick_files(
            dialog_title=_t('choose_bot_image'),
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=['png', 'jpg', 'jpeg', 'gif', 'webp'],
        )
        if not files:
            return
        path = files[0].path
        if not path or not os.path.isfile(path):
            return

        self._img_path = path
        self._avatar_stack.controls.clear()
        self._avatar_stack.controls.append(
            ft.Container(
                content=ft.Image(
                    src=path,
                    width=80, height=80,
                    fit=ft.BoxFit.COVER,
                    border_radius=40,
                ),
                width=80, height=80,
                border_radius=40,
                clip_behavior=ft.ClipBehavior.HARD_EDGE,
            )
        )
        self._page.update()

    def _import_msg(self, text: str, color_key: str = 'danger'):
        self._import_status_text.value = text
        self._import_status_text.color = _c(color_key)
        self._page.update()

    async def _pick_zip_files(self, with_data: bool = False):
        # On phones the system picker greys out files whose MIME type it does not
        # map to "zip" (zips sent through chat apps often arrive as octet-stream),
        # so there the extension filter is dropped; the content is validated below.
        kwargs = dict(dialog_title=_t('import_zip_pick_title'))
        if is_mobile():
            kwargs['file_type'] = ft.FilePickerFileType.ANY
        else:
            kwargs['file_type'] = ft.FilePickerFileType.CUSTOM
            kwargs['allowed_extensions'] = ['zip']
        if with_data:
            kwargs['with_data'] = True
        return await self._import_file_picker.pick_files(**kwargs)

    async def _pick_import_zip(self, _):
        try:
            self._ensure_service(self._import_file_picker)
            files = await self._pick_zip_files()
            if not files:
                return
            path = files[0].path

            if not path or not os.path.isfile(path):
                # The platform gave no usable file path (happens on some phones):
                # ask again, this time receiving the file content itself.
                files = await self._pick_zip_files(with_data=True)
                if not files:
                    return
                f = files[0]
                data = getattr(f, 'bytes', None)
                if not data:
                    self._import_msg(_tr(
                        'import_zip_no_access',
                        'The system did not give the app access to this file. '
                        'Move it to the Downloads folder and pick it again.'))
                    return
                tmp_dir = os.path.join(APP_DATA_DIR, '_import_tmp')
                os.makedirs(tmp_dir, exist_ok=True)
                path = os.path.join(tmp_dir, 'backup.zip')
                with open(path, 'wb') as out:
                    out.write(data)

            if not await asyncio.to_thread(is_valid_backup_zip, path):
                self._import_zip_path = ''
                self._import_clear_btn.visible = False
                self._import_msg(_t('import_zip_invalid'))
                return

            self._import_zip_path = path
            self._import_clear_btn.visible = True
            self._import_msg(
                _t('import_zip_selected').format(file_name=os.path.basename(path)),
                'success')
        except Exception as ex:
            print(f'[CreateBot] import zip pick failed: {ex!r}')
            self._import_zip_path = ''
            self._import_clear_btn.visible = False
            self._import_msg(
                f"{_tr('import_zip_error', 'Could not read the file')}: {ex}")

    def _clear_import_zip(self, _):
        self._import_zip_path = ''
        self._import_clear_btn.visible = False
        self._refresh_state()

    # ── submit ───────────────────────────────────────────────────────────────

    async def _submit(self, _):
        if self._busy or not self._consent_ok():
            return

        name  = (self._name_field.value or '').strip() or _t('default_bot_name')
        token = (self._token_field.value or '').strip()

        if not token:
            self._token_field.error = _t('token_required')
            self._page.update()
            return

        if not is_valid_discord_token(token):
            self._token_field.error = _t('token_invalid_format')
            self._page.update()
            return

        self._token_field.error = None
        self._busy = True
        self._create_label.value = _tr('creating_bot', 'Creating…')
        self._refresh_state()

        ok = False
        try:
            ok = await self._on_create({
                'name': name,
                'token': token,
                'image': self._img_path,
                'import_zip': self._import_zip_path,
            })
        finally:
            if not ok:
                # still on this page: let the user fix things and try again
                self._busy = False
                self._create_label.value = _t('make')
                self._refresh_state()

    # ── layout ───────────────────────────────────────────────────────────────

    def build(self) -> ft.Control:
        header = ft.Container(
            content=ft.Row(
                [
                    ft.IconButton(
                        icon=ft.Icons.ARROW_BACK_ROUNDED,
                        icon_color=_c('text'),
                        on_click=lambda _: self._on_back(),
                    ),
                    ft.Text(
                        _t('new_bot'),
                        size=20,
                        weight=ft.FontWeight.BOLD,
                        color=_c('title_bcfd'),
                    ),
                ],
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding(left=8, top=10, right=18, bottom=10),
        )

        def _card(content: ft.Control) -> ft.Container:
            side = ft.BorderSide(1, _c('card_border'))
            return ft.Container(
                content=content,
                bgcolor=_c('card_bg'),
                border=ft.Border(left=side, top=side, right=side, bottom=side),
                border_radius=14,
                padding=ft.Padding(left=16, top=14, right=16, bottom=14),
            )

        info_card = _card(ft.Column(
            [
                ft.Row(
                    [self._avatar_stack, self._pick_btn],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=16,
                ),
                self._name_field,
                self._token_field,
                ft.Row([self._portal_btn], alignment=ft.MainAxisAlignment.START),
            ],
            spacing=12,
        ))

        import_card = _card(ft.Column(
            [
                ft.Row(
                    [self._import_btn, self._import_clear_btn],
                    spacing=4,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Text(
                    _tr('import_zip_includes',
                        'Restores commands, events, variables and all other bot data '
                        'from the backup.'),
                    size=11, color=_c('text_dim'),
                ),
                self._import_status_text,
            ],
            spacing=8,
        ))

        agree_card = _card(ft.Column(
            [
                self._consent_row(
                    self._policy_switch,
                    self._link_text(
                        _tr('discord_policy_agree', 'I agree to the {link}.'),
                        _tr('discord_policy_link', 'Discord Developer Policy'),
                        DISCORD_POLICY_URL,
                    ),
                ),
                ft.Divider(color=_c('divider'), height=1),
                self._consent_row(
                    self._privacy_switch,
                    self._link_text(
                        _tr('privacy_policy_agree', 'I have read and agree to the {link}.'),
                        _tr('privacy_policy_link', 'FDSB Privacy Policy'),
                        PRIVACY_POLICY_URL,
                    ),
                ),
                self._consent_hint,
            ],
            spacing=10,
        ))

        body = ft.Column(
            [
                self._section_label(_t('new_bot')),
                info_card,
                self._section_label(_t('import_zip_btn')),
                import_card,
                self._section_label(_tr('agreements_title', 'Agreements')),
                agree_card,
                self._create_btn,
                ft.Container(height=24),
            ],
            spacing=12,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )

        # Responsive width: full width on phones, centred card on larger screens.
        # (xs <576px, sm >=576, md >=768, lg >=992, xl >=1200)
        holder = ft.Container(
            content=body,
            col={'xs': 12, 'sm': 10, 'md': 8, 'lg': 6, 'xl': 5},
        )
        form = ft.ResponsiveRow(
            [holder],
            alignment=ft.MainAxisAlignment.CENTER,
            run_spacing=0,
        )

        # alignment=CENTER centres the form vertically when it is shorter than
        # the window; when it is taller, the column simply scrolls.
        scroll = ft.Column(
            [form],
            scroll=ft.ScrollMode.AUTO,
            expand=True,
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )

        self._built = True
        return ft.Column(
            [
                header,
                ft.Container(
                    content=scroll,
                    padding=ft.Padding(left=16, top=8, right=16, bottom=0),
                    expand=True,
                ),
            ],
            spacing=0,
            expand=True,
        )


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN VIEW
# ══════════════════════════════════════════════════════════════════════════════

class MainView:

    def __init__(self, page: ft.Page, on_open_dashboard: callable,
                 on_open_settings: callable, on_open_create: callable):
        self._page              = page
        self._on_open_dashboard = on_open_dashboard
        self._on_open_settings  = on_open_settings
        self._on_open_create    = on_open_create

        self._count_label = ft.Text(
            value="",
            size=11,
            color=_c('text_dim'),
        )

        # bots only (the count label relies on this column holding bot cards)
        self._cards_col = ft.Column(spacing=10)

        self._empty_label = ft.Container(
            content=ft.Text(
                _t('no_bots_hint'),
                size=14,
                color=_c('text_dim'),
                text_align=ft.TextAlign.CENTER,
            ),
            alignment=ft.Alignment(0, 0),
            height=160,
        )

        self._community = build_community_card(
            lambda: self._page.run_task(self._open_link, DISCORD_INVITE_URL)
        )

        # one scrolling list: [empty hint] -> bots -> community card
        self._list_col = ft.Column(
            [self._empty_label, self._cards_col, self._community],
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

        self._load_saved_bots()
        self._update_bot_count()

    def _update_bot_count(self):
        count = len(self._cards_col.controls)
        self._count_label.value = _t('total_bots_count').format(count=count)

    async def _open_link(self, url: str):
        await self._page.launch_url(url)

    def build(self) -> ft.Control:
        header = ft.Container(
            content=ft.Row(
                [
                    ft.Column(
                        [
                            self._count_label,
                            ft.Text(
                                _t('main_title'),
                                size=22,
                                weight=ft.FontWeight.BOLD,
                                color=_c('title_bcfd'),
                            ),
                        ],
                        spacing=2,
                        expand=True,
                    ),
                    ft.IconButton(
                        icon=ft.Icons.SETTINGS_ROUNDED,
                        icon_color=_c('text'),
                        icon_size=24,
                        tooltip=_t('tab_settings'),
                        on_click=lambda _: self._on_open_settings(),
                    ),
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding(left=18, top=10, right=10, bottom=10),
        )

        self._empty_label.visible = not self._cards_col.controls
        self._content_area = ft.Container(
            content=self._list_col,
            expand=True,
            padding=ft.Padding(left=16, top=8, right=16, bottom=8),
        )

        # large pill, centred, lifted a bit above the bottom edge; no own
        # background so it blends into the page
        footer = ft.Container(
            content=ft.Row(
                [
                    ft.FilledButton(
                        content=ft.Row(
                            [ft.Icon(ft.Icons.ADD_ROUNDED, color='#FFFFFF', size=22),
                             ft.Text(_t('new_bot'), color='#FFFFFF', size=16,
                                     weight=ft.FontWeight.W_600)],
                            spacing=8, tight=True,
                        ),
                        height=52,
                        style=ft.ButtonStyle(
                            bgcolor=_c('accent'),
                            color='#FFFFFF',
                            shape=ft.RoundedRectangleBorder(radius=26),
                            padding=ft.Padding(left=28, top=12, right=28, bottom=12),
                        ),
                        on_click=lambda _: self._on_open_create(),
                    ),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding(left=14, top=10, right=14, bottom=26),
        )

        return ft.Column(
            [header, self._content_area, footer],
            spacing=0,
            expand=True,
        )

    async def fill_counts(self):
        """Fill the commands / variables counters of every card (off the UI thread)."""
        for card in list(self._cards_col.controls):
            info = getattr(card, 'data', None)
            if not isinstance(info, dict) or not info.get('dir'):
                continue
            try:
                cmds, vars_ = await asyncio.to_thread(count_bot_items, info['dir'])
            except Exception as ex:
                print(f'[FDSB] counting failed for {info.get("dir")}: {ex}')
                continue
            info['cmds'].value = _t('total_cmds_count').format(count=cmds)
            info['vars'].value = _t('total_vars_count').format(count=vars_)
            try:
                self._page.update()
            except Exception:
                pass

    def refresh_badges(self):
        """Show the yellow "token needed" badge on every bot listed in
        TOKEN_NOTICE['missing'] (bots that lost their token and whose owner was
        not told yet). The dashboard removes an id once it showed the notice."""
        missing = TOKEN_NOTICE['missing']
        for card in self._cards_col.controls:
            info = getattr(card, 'data', None)
            if not isinstance(info, dict) or not info.get('dir'):
                continue
            badge = info.get('badge')
            if badge is not None:
                badge.visible = os.path.basename(os.path.normpath(info['dir'])) in missing
        try:
            self._page.update()
        except Exception:
            pass

    def _load_saved_bots(self):
        for bot_data in load_all_bots():
            self._push_card(bot_data)

    def _push_card(self, bot_data: dict):
        card = build_bot_card(
            bot_data=bot_data,
            on_open_dashboard=self._on_open_dashboard,
        )
        self._cards_col.controls.append(card)

    def _refresh_content_area(self):
        if not hasattr(self, '_content_area'):
            return
        self._empty_label.visible = not self._cards_col.controls


# ══════════════════════════════════════════════════════════════════════════════
#  NAVIGATION HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _dispose_current_dashboard():
    old = _CURRENT_SCREEN.get('dashboard')
    if old is not None:
        try:
            old.dispose()
        except Exception as e:
            print(f'[FDSB] dashboard dispose failed: {e}')
    _CURRENT_SCREEN['dashboard'] = None


def _show_main(page: ft.Page):
    _dispose_current_dashboard()

    def open_dashboard(bot_data: dict):
        _show_dashboard(page, bot_data)

    def open_settings():
        _show_settings(page)

    def open_create():
        _show_create(page)

    view = MainView(
        page=page,
        on_open_dashboard=open_dashboard,
        on_open_settings=open_settings,
        on_open_create=open_create,
    )

    _CURRENT_SCREEN['kind']      = 'main'
    _CURRENT_SCREEN['dashboard'] = None
    _CURRENT_SCREEN['main_view'] = view
    _nav_clear()        

    _set_body(page, view.build())
    view.refresh_badges()
    page.run_task(view.fill_counts)


def _show_dashboard(page: ft.Page, bot_data: dict, push: bool = True):
    _dispose_current_dashboard()
    bot_dir = bot_data.get('_dir') or get_bot_dir(bot_data.get('name', 'bot'))

    def switch_bot(other: dict):
        # jump straight to another bot's dashboard (back still returns to the list)
        _show_dashboard(page, other, push=False)

    dashboard = BotDashboardScreen(
        page=page,
        bot_dir=bot_dir,
        on_back=lambda: _show_main(page),
        bots_provider=load_all_bots,
        on_switch_bot=switch_bot,
    )

    _CURRENT_SCREEN['kind']      = 'dashboard'
    _CURRENT_SCREEN['dashboard'] = dashboard
    _CURRENT_SCREEN['main_view'] = None
    if push:
        _nav_push(lambda: _show_main(page))

    _set_body(page, dashboard.build())


def _show_settings(page: ft.Page):
    screen = SettingsAppScreen(page=page, on_back=lambda: _show_main(page))

    _CURRENT_SCREEN['kind']      = 'settings'
    _CURRENT_SCREEN['dashboard'] = None
    _CURRENT_SCREEN['main_view'] = None
    _nav_push(lambda: _show_main(page))

    _set_body(page, screen.build())


def _show_create(page: ft.Page):
    async def _create(data: dict) -> bool:
        ok = await create_bot(page, data)
        if ok:
            _show_main(page)          
        return ok

    screen = CreateBotScreen(
        page=page,
        on_back=lambda: _show_main(page),
        on_create=_create,
    )

    _CURRENT_SCREEN['kind']      = 'create'
    _CURRENT_SCREEN['dashboard'] = None
    _CURRENT_SCREEN['main_view'] = None
    _nav_push(lambda: _show_main(page))

    _set_body(page, screen.build())


async def _find_bots_needing_token(skip: list):
    missing = await TokenVault.bots_without_token(APP_DATA_DIR)
    unseen  = set()
    for bot_id in missing:
        if bot_id in skip:
            continue          
        bot_dir = os.path.join(APP_DATA_DIR, bot_id)
        if not await asyncio.to_thread(token_notice_seen, bot_dir):
            unseen.add(bot_id)
    TOKEN_NOTICE['missing'] = unseen

    if _CURRENT_SCREEN.get('kind') == 'main':
        view = _CURRENT_SCREEN.get('main_view')
        if view is not None:
            view.refresh_badges()


# ══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════

async def main(page: ft.Page):
    page.title   = 'FDSB'
    page.padding = 0
    page.views[0].padding = 0
    page.views[0].controls = [
        ft.Container(
            content=ft.Column(
                [ft.ProgressRing(), ft.Text(_t('starting_app'))],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=16,
            ),
            expand=True,
            alignment=ft.Alignment(0, 0),
        )
    ]
    page.update()
    await asyncio.sleep(0.2)

    if is_desktop():
        page.window.icon = icon_path

    _configure_window(page)

    fonts_dir = get_resource_path('main_app', 'langs', 'fonts')
    fonts = {}
    if os.path.isdir(fonts_dir):
        for file in os.listdir(fonts_dir):
            if file.lower().endswith('.ttf'):
                name = os.path.splitext(file)[0]
                fonts[name] = os.path.join(fonts_dir, file)

    page.fonts = fonts
    default_font = "Cairo" if "Cairo" in fonts else next(iter(fonts), "Cairo")
    page.theme = ft.Theme(font_family=default_font)
    page.dark_theme = ft.Theme(font_family=default_font)

    init_theme()
    init_app_settings()
    apply_page_theme(page)

    def _sync_page_bg(data: dict):
        page.bgcolor = data.get('bg', '#FFFFFF')
        page.update()

    page._bg_sync = _sync_page_bg
    ThemeEngine.subscribe(page._bg_sync)
    page.bgcolor = ThemeEngine.hex('bg')
    
    _show_main(page)

    async def _initialize_background_mode():
        await asyncio.sleep(0.2)
        try:
            if not _server_running():
                clear_app_cache()
            Server.ensure_background_mode(page)
        except Exception as e:
            print(f'[FDSB] background mode failed: {e}')

    page.run_task(_initialize_background_mode)

    try:
        TokenVault.attach(page)
    except Exception as e:
        print(f'[FDSB] token vault attach failed: {e}')

    async def _initialize_token_vault():
        migration_failed: list[str] = []
        try:
            _, migration_failed = await TokenVault.migrate_plaintext(APP_DATA_DIR)
            await TokenVault.preload(APP_DATA_DIR)
            await _find_bots_needing_token(migration_failed)
        except Exception as e:
            print(f'[FDSB] token vault init failed: {e}')

        if migration_failed:
            _show_warning(
                page,
                _t('token_migration_failed').format(names=', '.join(migration_failed)),
            )

    page.run_task(_initialize_token_vault)

    def _on_lifecycle(e: ft.AppLifecycleStateChangeEvent):
        if e.state == ft.AppLifecycleState.DETACH and not _server_running():
            clear_app_cache()

    page.on_app_lifecycle_state_change = _on_lifecycle

    def _on_key(e: ft.KeyboardEvent):
        if e.key in ('Escape', 'Back', 'Go Back'):
            _perform_back(page, ask_exit=False)

    page.on_keyboard_event = _on_key

    page.run_task(check_for_updates, page, APP_DATA_DIR, get_platform())

if __name__ == '__main__':
    ft.run(main)