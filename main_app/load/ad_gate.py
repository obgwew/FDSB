# main_app/load/ad_gate.py
# Copyright (C) 2026 obgwew
# SPDX-License-Identifier: AGPL-3.0-or-later

import importlib

_impl = None
for _name in ('_ads.ad_impl', 'ads_src.ad_impl'):
    try:
        _impl = importlib.import_module(_name)
        break
    except ModuleNotFoundError as ex:
        if ex.name not in (_name, _name.split('.')[0]):
            raise

ADS_ENABLED = _impl is not None   # use it to hide "watch ad" texts


def ads_required(data_dir: str, has_bots: bool) -> bool:
    return _impl.ads_required(data_dir, has_bots) if _impl else False


def enable_ads(data_dir: str):
    if _impl:
        _impl.enable_ads(data_dir)


async def show_ad(page) -> bool:
    return await _impl.show_ad(page) if _impl else True


async def show_rewarded(page, on_reward) -> bool:
    if _impl:
        return await _impl.show_rewarded(page, on_reward)
    on_reward()
    return True
