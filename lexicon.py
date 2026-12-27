#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""词库层：识别到某个词，就输出成你指定的东西。纯标准库，无第三方依赖。"""
from __future__ import annotations

import json
from pathlib import Path


def load_lexicon(path: str | None):
    """
    词库 JSON，支持两种写法混用::

        { "人工智能": "AI",
          "元宝": { "to": "Yuanbao", "aliases": ["元保", "元包"] },
          "呃": "" }

    返回 (mapping, aliases, hotwords)
    """
    mapping: dict[str, str] = {}
    aliases: dict[str, str] = {}
    if not path:
        return mapping, aliases, []
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"词库文件不存在: {p}")
    for key, val in json.loads(p.read_text(encoding="utf-8")).items():
        if isinstance(val, str):
            mapping[key] = val
        elif isinstance(val, dict):
            to = val.get("to", key)
            if to != key:          # 纯别名归一时不必记为空命中
                mapping[key] = to
            for a in val.get("aliases", []):
                aliases[str(a)] = key
        else:
            raise ValueError(f"词库格式错误: {key} -> {val!r}")
    return mapping, aliases, list(mapping) + list(aliases)


def longest_replace(text: str, table: dict[str, str]) -> tuple[str, list]:
    """最长优先的一次性扫描替换；替换结果不会被二次匹配。"""
    if not table:
        return text, []
    keys = sorted(table, key=len, reverse=True)
    src = text.lower()
    kmap = {k.lower(): k for k in keys}
    out, hits, i = [], [], 0
    while i < len(src):
        matched = None
        for k in keys:
            kk = k.lower()
            if src.startswith(kk, i):
                matched = (kk, k)
                break
        if matched:
            kk, orig = matched
            out.append(table[kmap[kk]])
            hits.append((i, i + len(kk), orig))
            i += len(kk)
        else:
            out.append(text[i])
            i += 1
    return "".join(out), hits


def _ratio(a: str, b: str) -> float:
    """Levenshtein 相似度，纯 Python。"""
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return 1.0 - prev[len(b)] / max(len(a), len(b))


def fuzzy_correct(text: str, words: list[str], threshold: float = 0.8) -> tuple[str, list]:
    """保守的英文专名纠偏：只处理 >=4 字符 ASCII 专名，中文一律不动。"""
    if not words or threshold >= 1.0:
        return text, []
    cands = [w for w in dict.fromkeys(words)
             if len(w) >= 4 and all(ord(c) < 128 for c in w)]
    if not cands:
        return text, []
    corrections, out = [], []
    i = 0
    while i < len(text):
        best = None
        for c in sorted(cands, key=len, reverse=True):
            L = len(c)
            if i + L > len(text):
                continue
            seg = text[i:i + L]
            if not all(ord(ch) < 128 for ch in seg):
                continue
            r = _ratio(seg.lower(), c.lower())
            if r >= threshold and (best is None or r > best[0]):
                best = (r, seg, c, L)
        if best:
            r, seg, c, L = best
            out.append(c)
            corrections.append((seg, c, round(r, 2)))
            i += L
        else:
            out.append(text[i])
            i += 1
    return "".join(out), corrections


def apply_lexicon(text: str, mapping, aliases, hotwords,
                  threshold: float = 0.8, use_fuzzy: bool = True):
    """返回 (最终文本, 明细 dict)"""
    detail = {"raw": text, "fuzzy": [], "exact": [], "result": text}
    work = text
    if use_fuzzy and hotwords:
        work, corr = fuzzy_correct(work, hotwords, threshold)
        detail["fuzzy"] = [{"from": a, "to": b, "score": s} for a, b, s in corr]
    norm = {a: std for a, std in aliases.items() if a != std}
    if norm:
        work, _ = longest_replace(work, norm)
    final, hits = longest_replace(work, mapping)
    detail["exact"] = [{"word": w, "to": mapping[w], "pos": s} for s, e, w in hits]
    detail["result"] = final
    return final, detail
