# -*- coding: utf-8 -*-
"""Çıktı dili: sonuç yapısındaki metinleri çeviri tablosuyla seçili dile çevirir (anahtar adları değişmez).
Çevirisi olmayan metinler Türkçe kalır."""
from .translate import tr_to


def localize(obj, lang):
    if not lang or lang == "tr":
        return obj
    if isinstance(obj, str):
        return tr_to(obj, lang)
    if isinstance(obj, list):
        return [localize(x, lang) for x in obj]
    if isinstance(obj, dict):
        return {k: localize(v, lang) for k, v in obj.items()}
    return obj
