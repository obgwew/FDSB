# Copyright (C) 2026 obgwew
# SPDX-License-Identifier: AGPL-3.0-or-later

# -*- coding: utf-8 -*-
# main_app/load/gen_licenses.py
#
# Run this on your PC BEFORE building the app (inside the same venv you build with).
# It scans the WHOLE FDSB folder, every sub-folder, and collects the licenses of:
#
#   1. every library imported by any .py file (normal imports, imports inside
#      functions / try-blocks, and dynamic ones: importlib.import_module("x"),
#      __import__("x")) + every library those libraries need, + Python itself;
#   2. every library named in requirements*.txt / pyproject.toml found anywhere
#      in the project;
#   3. every library installed by a command written in the project
#      (pip / uv / poetry install lines inside .sh .bat .cmd .ps1 .yml .toml .md
#      .txt .spec .py ... files, and ["pip", "install", ...] lists in Python);
#   4. every license file that lives inside the project (LICENSE, COPYING, NOTICE,
#      OFL.txt, LICENSE-MIT ... next to fonts or vendored code, or inside folders
#      called licenses / third_party / vendor);
#   5. every source file carrying an "SPDX-License-Identifier" different from the
#      app's own license (vendored code);
#   6. hand-made extras (Flutter / Flet client, fonts ...).
#
# Folders such as build/, dist/, venv/, .git/ are ignored. Packages that are only
# installed on your PC but never used by the project are NOT included.
#
# Output (read by the full-page license viewer in the "!" dialog):
#   main_app/licenses/index.json   license type -> components
#                                  [name, version, text offset, text length, why-it-is-here]
#   main_app/licenses/texts.txt    every distinct license text, stored once
#
# Usage (from anywhere; the project root is found automatically):
#   python main_app/load/gen_licenses.py
#   python main_app/load/gen_licenses.py --root "C:/path/to/FDSB"
#   python main_app/load/gen_licenses.py -r extra_requirements.txt
#   python main_app/load/gen_licenses.py --extra main_app/licenses/extra
#
# --extra: folder of .txt files for things that are not Python packages.
# Name each file  Name__License.txt   e.g.  Flutter__BSD-3-Clause.txt
# (default: main_app/licenses/extra and tools/extra_licenses, whichever exist)

import os
import re
import ast
import sys
import json
import hashlib
import argparse
import warnings
from importlib import metadata

warnings.simplefilter('ignore')


def find_root() -> str:
    """The project root = the first parent folder that contains a 'main_app' folder."""
    here = os.path.dirname(os.path.abspath(__file__))
    cur = here
    while True:
        if os.path.isdir(os.path.join(cur, 'main_app')):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return os.path.dirname(os.path.dirname(here))      # main_app/load -> project root


ROOT = find_root()
OWN_LICENSE = 'AGPL-3.0-or-later'

MAX_FILE_BYTES = 100 * 1024     # per license file
MAX_SCAN_BYTES = 1024 * 1024    # per text file scanned for commands
MAX_FILES      = 5              # LICENSE + NOTICE + ... per package
LICENSE_RE     = re.compile(r'(^|/)(licen[cs]e|copying|notice|authors)[^/]*$', re.I)

# Same normalisation as the app, so the generated names look the same everywhere.
LICENSE_RULES = (
    (r'affero|agpl',                          'AGPL'),
    (r'lesser general public|lgpl',           'LGPL'),
    (r'\bgpl\b|general public license',       'GPL'),
    (r'\bmit\b',                              'MIT'),
    (r'apache',                               'Apache-2.0'),
    (r'bsd.*3|3.?clause|new bsd|modified bsd', 'BSD-3-Clause'),
    (r'bsd.*2|2.?clause|simplified bsd',      'BSD-2-Clause'),
    (r'\bbsd\b',                              'BSD'),
    (r'\bisc\b',                              'ISC'),
    (r'mozilla|\bmpl\b',                      'MPL-2.0'),
    (r'python software foundation|\bpsf\b',   'PSF-2.0'),
    (r'unlicense|public domain',              'Public Domain / Unlicense'),
    (r'\bzlib\b',                             'Zlib'),
    (r'\bcc0\b',                              'CC0-1.0'),
)

# import name -> distribution name, for the rare cases where Python cannot tell us
ALIASES = {
    'yaml': 'PyYAML', 'PIL': 'Pillow', 'cv2': 'opencv-python', 'sklearn': 'scikit-learn',
    'bs4': 'beautifulsoup4', 'dateutil': 'python-dateutil', 'dotenv': 'python-dotenv',
    'serial': 'pyserial', 'OpenSSL': 'pyOpenSSL', 'Crypto': 'pycryptodome',
    'jwt': 'PyJWT', 'attr': 'attrs', 'win32api': 'pywin32', 'win32con': 'pywin32',
    'flet_desktop': 'flet-desktop', 'flet_web': 'flet-web',
}


def normalize_license(raw: str) -> str:
    low = raw.lower()
    for pattern, name in LICENSE_RULES:
        if re.search(pattern, low):
            return name
    return raw.strip()[:60] or 'Unknown'


def license_name(md) -> str:
    expr = (md.get('License-Expression') or '').strip()
    if expr:
        return expr[:80]
    names = []
    for c in md.get_all('Classifier') or []:
        if c.startswith('License ::'):
            last = c.split('::')[-1].strip()
            if last and last != 'OSI Approved':
                n = normalize_license(last)
                if n not in names:
                    names.append(n)
    if names:
        return ' / '.join(names)[:80]
    lic = (md.get('License') or '').strip()
    if lic and '\n' not in lic and len(lic) <= 60:
        return normalize_license(lic)
    return 'Unknown'


def norm_name(name: str) -> str:
    return re.sub(r'[-_.]+', '-', name).lower()


def req_name(req: str):
    m = re.match(r'\s*([A-Za-z0-9][A-Za-z0-9._-]*)', req)
    return m.group(1) if m else None


def read_text(path: str, limit: int = MAX_FILE_BYTES) -> str:
    with open(path, 'rb') as fh:
        raw = fh.read(limit)
    return raw.decode('utf-8-sig', errors='replace').replace('\r\n', '\n').replace('\r', '\n')


# ══════════════════════════════════════════════════════════════════════════════
#  Walking the project
# ══════════════════════════════════════════════════════════════════════════════

SKIP_DIRS = {'build', 'dist', 'venv', '.venv', 'env', '.env', 'site-packages', '.git',
             '__pycache__', 'node_modules', '.idea', '.vscode', '.mypy_cache',
             '.pytest_cache', '.dart_tool', '.gradle', '__pypackages__', '.tox'}


def iter_project_files(root: str, prune: set):
    """All files of the project; `prune` = real paths of folders to skip (our own output)."""
    for dirpath, dirnames, filenames in os.walk(root):
        keep = []
        for d in dirnames:
            full = os.path.join(dirpath, d)
            if (d.lower() in SKIP_DIRS or os.path.realpath(full) in prune
                    or os.path.isfile(os.path.join(full, 'pyvenv.cfg'))):
                continue
            keep.append(d)
        dirnames[:] = keep
        for f in filenames:
            yield os.path.join(dirpath, f)


def rel_of(path: str, root: str) -> str:
    return os.path.relpath(path, root).replace('\\', '/')


# ══════════════════════════════════════════════════════════════════════════════
#  1. Imports (static + dynamic)
# ══════════════════════════════════════════════════════════════════════════════

def dynamic_module(node: ast.Call):
    f = node.func
    fname = f.attr if isinstance(f, ast.Attribute) else getattr(f, 'id', None)
    if fname in ('import_module', '__import__', 'find_spec') and node.args:
        a = node.args[0]
        if (isinstance(a, ast.Constant) and isinstance(a.value, str)
                and a.value and not a.value.startswith('.')):
            return a.value.split('.')[0]
    return None


def project_imports(root: str, files: list) -> tuple:
    """Top-level third-party module names used by the project.
    Returns ({module: {relative files}}, number of .py files read)."""
    stdlib = set(getattr(sys, 'stdlib_module_names', ())) | {'__future__'}
    py_files = [f for f in files if f.lower().endswith('.py')]
    cache: dict = {}

    def is_local(mod: str, start: str) -> bool:
        key = (mod, start)
        if key in cache:
            return cache[key]
        d, result = start, False
        while True:
            if (os.path.isfile(os.path.join(d, mod + '.py'))
                    or os.path.isdir(os.path.join(d, mod))):
                result = True
                break
            if d == root or len(d) <= len(root):
                break
            d = os.path.dirname(d)
        cache[key] = result
        return result

    found: dict = {}
    for path in py_files:
        try:
            with open(path, 'rb') as fh:
                tree = ast.parse(fh.read())
        except (SyntaxError, ValueError, OSError) as e:
            print(f'  could not read {rel_of(path, root)}: {e}')
            continue
        rel, fdir = rel_of(path, root), os.path.dirname(path)
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name.split('.')[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module.split('.')[0]]
            elif isinstance(node, ast.Call):
                dyn = dynamic_module(node)
                if dyn:
                    names = [dyn]
            for n in names:
                if n.isidentifier() and n not in stdlib and not is_local(n, fdir):
                    found.setdefault(n, set()).add(rel)
    return found, len(py_files)


# ══════════════════════════════════════════════════════════════════════════════
#  2. Requirement files   3. Install commands
# ══════════════════════════════════════════════════════════════════════════════

def read_roots(path: str) -> list:
    """Top-level dependency names from a pyproject.toml or a requirements file."""
    names = []
    try:
        if path.lower().endswith('.toml'):
            try:
                import tomllib
            except ImportError:
                print(f'  {path}: needs Python 3.11+ (tomllib), skipped')
                return []
            with open(path, 'rb') as f:
                data = tomllib.load(f)
            deps = list(data.get('project', {}).get('dependencies', []))
            deps += list(data.get('tool', {}).get('poetry', {}).get('dependencies', {}).keys())
            for d in deps:
                n = req_name(d)
                if n and n.lower() != 'python':
                    names.append(n)
        else:
            with open(path, 'r', encoding='utf-8', errors='replace') as f:
                for line in f:
                    line = line.split('#', 1)[0].strip()
                    if (not line or line.startswith(('-', '.', '/')) or '://' in line):
                        continue
                    n = req_name(line)
                    if n:
                        names.append(n)
    except Exception as e:
        print(f'  could not read {path}: {e}')
    return names


def is_requirements_file(path: str) -> bool:
    base = os.path.basename(path).lower()
    return base == 'pyproject.toml' or (base.endswith('.txt') and 'requirements' in base)


CMD_EXTS = {'.sh', '.bat', '.cmd', '.ps1', '.yml', '.yaml', '.toml', '.cfg', '.ini',
            '.txt', '.md', '.rst', '.spec', '.py'}
CMD_RE = re.compile(
    r'(?:\bpip[0-9.]*(?:\.exe)?\s+install|\buv\s+pip\s+install|\buv\s+add|\bpoetry\s+add)'
    r'\s+([^\n\r&|;#]*)', re.I)
LIST_RE = re.compile(r'["\']pip["\']\s*,\s*["\']install["\']((?:\s*,\s*["\'][^"\']*["\'])+)')
SKIP_WITH_ARG = {'-r', '--requirement', '-c', '--constraint', '-e', '--editable', '-i',
                 '--index-url', '--extra-index-url', '-f', '--find-links', '-t', '--target',
                 '--prefix', '--root', '--python', '--platform', '--implementation',
                 '--abi', '--python-version', '--cache-dir', '--proxy', '--trusted-host'}
NAME_TOKEN = re.compile(r'^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?(?:(?:[<>=!~]=?|===).*)?$')
NOT_A_PACKAGE = ('.txt', '.toml', '.cfg', '.whl', '.zip', '.gz', '.py', '.md')


def tokens_to_names(chunk: str) -> list:
    out, skip = [], False
    for tok in chunk.split():
        tok = tok.strip('"\'),]')
        if skip:
            skip = False
            continue
        if not tok:
            continue
        if tok.startswith('-'):
            skip = tok in SKIP_WITH_ARG
            continue
        if any(c in tok for c in '/\\:%$@{}') or tok.lower().endswith(NOT_A_PACKAGE):
            continue
        m = NAME_TOKEN.match(tok)
        if m:
            out.append(m.group(1))
    return out


def scan_commands(files: list, root: str) -> dict:
    """Packages installed by commands written anywhere in the project. {name: {files}}"""
    found: dict = {}
    me = os.path.realpath(__file__)
    for path in files:
        ext = os.path.splitext(path)[1].lower()
        base = os.path.basename(path).lower()
        if (ext not in CMD_EXTS and base not in ('dockerfile', 'makefile', 'procfile')) \
                or os.path.realpath(path) == me:
            continue
        try:
            if os.path.getsize(path) > MAX_SCAN_BYTES:
                continue
            text = read_text(path, MAX_SCAN_BYTES)
        except OSError:
            continue
        rel = rel_of(path, root)
        for m in CMD_RE.finditer(text):
            for n in tokens_to_names(m.group(1)):
                found.setdefault(n, set()).add(rel)
        if ext == '.py':
            for m in LIST_RE.finditer(text):
                items = re.findall(r'["\']([^"\']*)["\']', m.group(1))
                for n in tokens_to_names(' '.join(items)):
                    found.setdefault(n, set()).add(rel)
    return found


# ══════════════════════════════════════════════════════════════════════════════
#  Installed packages: closure + license texts
# ══════════════════════════════════════════════════════════════════════════════

def closure(roots: list) -> tuple:
    """Roots + all their (non-extra) installed dependencies.
    Returns ({key: (dist, parent display name or None)}, missing_roots, missing_deps)."""
    found, missing_roots, missing_deps = {}, [], []
    queue = [(r, None) for r in roots]
    seen = set()
    while queue:
        name, parent = queue.pop(0)
        key = norm_name(name)
        if key in seen:
            continue
        seen.add(key)
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            (missing_roots if parent is None else missing_deps).append(name)
            continue
        found[key] = (dist, parent)
        shown = dist.metadata['Name'] or name
        for req in dist.requires or []:
            if re.search(r'extra\s*==', req):
                continue
            n = req_name(req)
            if n:
                queue.append((n, shown))
    return found, missing_roots, missing_deps


def package_text(dist) -> str:
    parts = []
    files = [f for f in (dist.files or []) if LICENSE_RE.search(str(f).replace('\\', '/'))]
    # LICENSE / COPYING first, then NOTICE / AUTHORS
    files.sort(key=lambda f: (bool(re.search(r'notice|authors', str(f), re.I)), len(str(f))))
    for f in files[:MAX_FILES]:
        try:
            p = str(dist.locate_file(f))
            if not os.path.isfile(p):
                continue
            text = read_text(p).strip()
            if text:
                parts.append(f'----- {os.path.basename(str(f))} -----\n{text}')
        except Exception:
            continue
    if parts:
        return '\n\n'.join(parts) + '\n'

    md = dist.metadata
    lic = (md.get('License') or '').strip()
    home = (md.get('Home-page') or '').strip()
    if lic and len(lic) > 60:
        return lic[:MAX_FILE_BYTES] + '\n'
    return ('(the package does not ship a license file)\n'
            f'License: {license_name(md)}\n' + (f'Website: {home}\n' if home else ''))


def python_text() -> str:
    try:
        import builtins
        lic = builtins.license
        lic._Printer__setup()
        text = '\n'.join(lic._Printer__lines)
        if text.strip():
            return text[:MAX_FILE_BYTES] + '\n'
    except Exception:
        pass
    return ('Python is licensed under the Python Software Foundation License.\n'
            'https://docs.python.org/3/license.html\n')


# ══════════════════════════════════════════════════════════════════════════════
#  4. License files inside the project   5. SPDX tags
# ══════════════════════════════════════════════════════════════════════════════

FILE_NAME_RE = re.compile(r'^(licen[cs]es?|copying|notice|ofl|unlicense)([-_. ].*)?$', re.I)
NOT_LICENSE_EXT = {'.py', '.pyc', '.json', '.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg',
                   '.ttf', '.otf', '.woff', '.woff2', '.exe', '.dll', '.so', '.zip', '.js',
                   '.html', '.css', '.dart', '.bat', '.sh'}
LICENSE_DIR_NAMES = {'licenses', 'licences', 'license', 'licence', 'third_party',
                     'third-party', 'thirdparty', 'vendor', 'vendored'}
TEXT_LICENSE_EXT = {'', '.txt', '.md', '.rst'}
FONT_EXTS = {'.ttf', '.otf', '.woff', '.woff2'}
SPDX_EXTS = {'.py', '.js', '.ts', '.css', '.dart', '.c', '.h', '.cpp', '.java', '.kt',
             '.html', '.sh', '.rs', '.go'}
SPDX_RE = re.compile(
    r'^\s*(?:#|//|/\*|\*|<!--)\s*SPDX-License-Identifier:\s*(.+?)\s*(?:\*/|-->)?\s*$', re.M)


def is_license_file(path: str, rel: str) -> bool:
    base = os.path.basename(path)
    stem, ext = os.path.splitext(base)
    if '/' not in rel or 'faq' in base.lower():      # root-level LICENSE = the app's own
        return False
    if FILE_NAME_RE.match(base) and ext.lower() not in NOT_LICENSE_EXT:
        return True
    parent = os.path.basename(os.path.dirname(path)).lower()
    return parent in LICENSE_DIR_NAMES and ext.lower() in TEXT_LICENSE_EXT


def detect_license(text: str) -> str:
    t = text[:6000].lower()
    if 'sil open font license' in t:
        return 'OFL-1.1'
    if 'affero general public' in t:
        return 'AGPL'
    if 'lesser general public' in t:
        return 'LGPL'
    if 'gnu general public license' in t:
        return 'GPL'
    if 'apache license' in t and 'version 2.0' in t:
        return 'Apache-2.0'
    if 'mozilla public license' in t:
        return 'MPL-2.0'
    if 'permission is hereby granted, free of charge' in t:
        return 'MIT'
    if 'redistribution and use in source and binary forms' in t:
        return 'BSD-3-Clause' if ('neither the name' in t or 'the names of' in t) else 'BSD-2-Clause'
    if 'isc license' in t or 'permission to use, copy, modify, and/or distribute' in t:
        return 'ISC'
    if 'unlicense' in t or 'public domain' in t:
        return 'Public Domain / Unlicense'
    if 'creative commons' in t:
        return 'Creative Commons'
    return 'Unknown'


# ══════════════════════════════════════════════════════════════════════════════
#  Main
# ══════════════════════════════════════════════════════════════════════════════

def describe(labels: set) -> str:
    order = {'code': 0, 'req': 1, 'cmd': 2}
    items = sorted(labels, key=lambda s: (order.get(s.split(':', 1)[0], 9), s))
    kind, _, path = items[0].partition(':')
    word = {'code': 'imported by', 'req': 'listed in', 'cmd': 'installed by a command in'}[kind]
    more = f' +{len(items) - 1}' if len(items) > 1 else ''
    return f'{word} {path}{more}'


def main():
    ap = argparse.ArgumentParser(description='Collect the licenses of everything used inside the project folder.')
    ap.add_argument('--root', default=ROOT, help='project folder (default: found automatically)')
    ap.add_argument('-r', '--requirements', action='append', default=[],
                    help='extra requirements.txt / pyproject.toml outside the project (repeatable)')
    ap.add_argument('--extra', help='folder of Name__License.txt files')
    ap.add_argument('--exclude', action='append', default=[],
                    help='folder (relative to root) that is not scanned (repeatable)')
    ap.add_argument('-o', '--out', help='output folder (default: <root>/main_app/licenses)')
    args = ap.parse_args()

    root = os.path.abspath(args.root)
    out_dir = os.path.abspath(args.out or os.path.join(root, 'main_app', 'licenses'))
    extra_dirs = ([os.path.abspath(args.extra)] if args.extra else
                  [os.path.join(root, 'main_app', 'licenses', 'extra'),
                   os.path.join(root, 'tools', 'extra_licenses')])
    prune = {os.path.realpath(out_dir)} | {os.path.realpath(d) for d in extra_dirs}

    prune |= {os.path.realpath(os.path.join(root, d)) for d in args.exclude}

    files = list(iter_project_files(root, prune))
    print(f'Project: {root}')
    print(f'Scanning {len(files)} files in all sub-folders ...')

    # roots: normalized name -> [display name, set of "kind:path" labels]
    origins: dict = {}

    def add_root(name: str, label: str):
        entry = origins.setdefault(norm_name(name), [name, set()])
        entry[1].add(label)

    # 1. imports
    imports, n_py = project_imports(root, files)
    pd = metadata.packages_distributions()
    unresolved = []
    for mod in sorted(imports):
        dists = list(pd.get(mod) or [])
        if not dists:
            for guess in (ALIASES.get(mod), mod):
                if guess:
                    try:
                        dists = [metadata.distribution(guess).metadata['Name'] or guess]
                        break
                    except metadata.PackageNotFoundError:
                        pass
        if not dists:
            unresolved.append(mod)
            continue
        for d in dists:
            for src in imports[mod]:
                add_root(d, f'code:{src}')
    n_code = len(origins)

    # 2. requirement files (found in the project + given with -r)
    req_files = [(p, rel_of(p, root)) for p in files if is_requirements_file(p)]
    req_files += [(os.path.abspath(p), os.path.basename(p)) for p in args.requirements]
    for path, rel in req_files:
        for n in read_roots(path):
            add_root(n, f'req:{rel}')

    # 3. install commands
    for n, srcs in scan_commands(files, root).items():
        for s in srcs:
            add_root(n, f'cmd:{s}')

    print(f'Read {n_py} .py files, {len(req_files)} requirement file(s)')
    print(f'Libraries used directly ({len(origins)}): ' +
          ', '.join(sorted((v[0] for v in origins.values()), key=str.lower)))

    found, missing_roots, missing_deps = closure([v[0] for v in origins.values()])

    os.makedirs(out_dir, exist_ok=True)
    texts_path = os.path.join(out_dir, 'texts.txt')
    index_path = os.path.join(out_dir, 'index.json')

    groups: dict = {}
    seen_pkgs: set = set()
    offsets: dict = {}                 # sha1 of text -> (offset, length)
    indirect = 0
    project_files, spdx_files, lic_dirs = [], [], set()

    with open(texts_path, 'wb') as tf:
        def store(text: str) -> tuple:
            h = hashlib.sha1(text.encode('utf-8')).hexdigest()
            if h not in offsets:
                data = text.encode('utf-8')
                offsets[h] = (tf.tell(), len(data))
                tf.write(data)
            return offsets[h]

        def add(lic: str, name: str, version: str, text: str, src: str):
            off, ln = store(text)
            groups.setdefault(lic, []).append([name, version, off, ln, src])

        for key, (dist, parent) in found.items():
            try:
                md = dist.metadata
                name = (md['Name'] or '').strip()
                if not name or key in seen_pkgs:
                    continue
                seen_pkgs.add(key)
                if key in origins:
                    src = describe(origins[key][1])
                else:
                    indirect += 1
                    src = f'needed by {parent}' if parent else 'dependency'
                add(license_name(md), name, dist.version or '', package_text(dist), src)
            except Exception as e:
                print(f'  skipped one package: {e}')

        add('PSF-2.0', 'Python', sys.version.split()[0], python_text(), 'the Python interpreter')

        # 4. license files that live inside the project (fonts, vendored code ...)
        for path in files:
            rel = rel_of(path, root)
            if not is_license_file(path, rel):
                continue
            try:
                text = read_text(path)
            except OSError:
                continue
            add(detect_license(text), rel, '', text, 'license file inside the project')
            project_files.append(rel)
            lic_dirs.add(os.path.dirname(path))

        # 5. SPDX tags of vendored source files
        own = OWN_LICENSE.lower()
        for path in files:
            if os.path.splitext(path)[1].lower() not in SPDX_EXTS:
                continue
            try:
                head = read_text(path, 4096)
            except OSError:
                continue
            m = SPDX_RE.search(head)
            if not m:
                continue
            expr = m.group(1).strip()
            if expr.lower() == own:
                continue
            rel = rel_of(path, root)
            add(expr[:80], rel, '', '\n'.join(head.splitlines()[:30]) + '\n', 'SPDX tag inside the file')
            spdx_files.append(f'{rel}  ->  {expr}')

        # 6. hand-made extras
        for extra_dir in extra_dirs:
            if not os.path.isdir(extra_dir):
                continue
            for f in sorted(os.listdir(extra_dir)):
                stem, ext = os.path.splitext(f)
                if ext.lower() != '.txt' or '__' not in stem:
                    continue
                name, lic = stem.split('__', 1)
                add(normalize_license(lic) if lic.islower() else lic, name.replace('_', ' '), '',
                    read_text(os.path.join(extra_dir, f)), 'added by hand (extra)')

    out_groups = []
    for lic, pkgs in groups.items():
        pkgs.sort(key=lambda p: p[0].lower())
        out_groups.append({'license': lic, 'packages': pkgs})
    out_groups.sort(key=lambda g: (-len(g['packages']), g['license'].lower()))

    with open(index_path, 'w', encoding='utf-8') as f:
        json.dump({'groups': out_groups}, f, ensure_ascii=False, separators=(',', ':'))

    total = sum(len(g['packages']) for g in out_groups)
    print(f'\n{total} components, {len(out_groups)} license types '
          f'({len(origins)} used directly, {indirect} needed by those libraries, '
          f'{len(project_files)} license files and {len(spdx_files)} SPDX-tagged files in the project):\n')
    for g in out_groups:
        print(f"  {len(g['packages']):4d}  {g['license']}")

    if project_files:
        print('\nLicense files found inside the project:')
        for r in project_files:
            print('  ' + r)
    if spdx_files:
        print('\nSource files with a different license tag:')
        for r in spdx_files:
            print('  ' + r)

    # fonts without a license file next to them (or in a parent folder inside the project)
    lonely = []
    for path in files:
        if os.path.splitext(path)[1].lower() in FONT_EXTS:
            d, ok = os.path.dirname(path), False
            while len(d) > len(root):
                if d in lic_dirs:
                    ok = True
                    break
                d = os.path.dirname(d)
            if not ok:
                lonely.append(rel_of(path, root))
    if lonely:
        print('\nFonts with NO license file near them (add one, or an --extra file):')
        for r in lonely:
            print('  ' + r)

    unknown = [p[0] for g in out_groups if g['license'] == 'Unknown' for p in g['packages']]
    if unknown:
        print('\nCheck these by hand (license not recognised):')
        print('  ' + ', '.join(unknown))
    if unresolved:
        print('\nImported by your code but not installed in this environment '
              '(NOT included; install them and run again):')
        print('  ' + ', '.join(unresolved))
    if missing_roots:
        print('\nNamed in requirement files / commands but not installed here (NOT included):')
        print('  ' + ', '.join(sorted(set(missing_roots), key=str.lower)))
    if missing_deps:
        print('\nDependencies of those libraries that are not installed here '
              '(usually platform-specific, ignore if they do not apply to you):')
        print('  ' + ', '.join(sorted(set(missing_deps), key=str.lower)))
    size_kb = (os.path.getsize(texts_path) + os.path.getsize(index_path)) // 1024
    print(f'\nWrote {index_path}\n      {texts_path}  (total {size_kb} KB)')


if __name__ == '__main__':
    main()