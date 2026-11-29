#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""困难/反复踩坑时的自评状态（方案 B 的只读回注层）

职责边界：
- Stop（wrap_cleanup.py）静默读本轮 transcript 的【自评】块，低把握度写状态文件。
- 下一次 SessionStart（pitfall_inject.py）读出并注入一行，随后清除。
- 只写状态文件，不改判定、不拦截、stdout 永远为空；任何异常一律 fail-open。

状态文件放在**空间内**（按空间隔离，不进全局），7 天过期。
规则主本在 references/research-trigger.md，本模块不读云端、不依赖插件版本哈希路径。

只依赖标准库。
"""
from __future__ import annotations

import datetime as dt
import io
import json
import os
import re
from collections import deque

STATE_REL = os.path.join(".workbuddy", "research-pending.json")
TTL_DAYS = 7
CONFIDENCE_THRESHOLD = 0.7

# 【自评】收敛=是/否 把握度=0.xx 理由=一句
# 理由遇到引号/反斜杠就停：transcript 是 JSON 行，转义符后面全是结构文本。
ASSessment_RE = re.compile(
    r"【自评】\s*收敛\s*=\s*(是|否)\s*把握度\s*=\s*([0-9]*\.?[0-9]+)\s*理由\s*=\s*([^\"\\\n]{0,120})",
    re.U,
)
USER_MSG_RE = re.compile(r'"role"\s*:\s*"user"')


def state_path(cwd: str) -> str:
    return os.path.join(os.path.abspath(cwd), STATE_REL)


def read_pending(cwd: str):
    """读状态；缺文件/损坏/过期一律返回 None。"""
    p = state_path(cwd)
    if not os.path.isfile(p):
        return None
    try:
        d = json.loads(io.open(p, encoding="utf-8").read())
        ts = dt.datetime.strptime(d.get("t", ""), "%Y-%m-%dT%H:%M:%S")
        if (dt.datetime.now() - ts).days > TTL_DAYS:
            return None
        if not isinstance(d.get("reason"), str):
            return None
        return d
    except Exception:
        return None


def write_pending(cwd: str, rec: dict) -> bool:
    """原子写状态。失败返回 False，绝不抛到 hook 外。"""
    p = state_path(cwd)
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        rec = dict(rec)
        rec.setdefault("t", dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%S"))
        tmp = p + ".tmp"
        with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(rec, ensure_ascii=False))
        os.replace(tmp, p)
        return True
    except Exception:
        return False


def clear_pending(cwd: str) -> None:
    try:
        os.remove(state_path(cwd))
    except Exception:
        pass


def _tail_objects(path: str, maxlines: int = 800):
    """只读 transcript 尾部；逐行 JSON，坏行跳过。"""
    with io.open(path, encoding="utf-8", errors="replace") as f:
        tail = deque(f, maxlen=maxlines)
    rows = []
    for ln in tail:
        ln = ln.strip()
        if not ln:
            continue
        try:
            rows.append(json.loads(ln))
        except Exception:
            continue
    return rows


def _turn_start_index(objs):
    """最后一条用户消息的位置；之后的内容算本轮。"""
    for i in range(len(objs) - 1, -1, -1):
        o = objs[i]
        if o.get("type") == "message" and o.get("role") == "user":
            return i
        # 兼容不同 transcript 结构
        if USER_MSG_RE.search(json.dumps(o, ensure_ascii=False)[:400]):
            return i
    return None


def parse_self_assessment(transcript_path: str):
    """取本轮最后一个【自评】块；没有/解析失败返回 None。"""
    if not transcript_path or not os.path.isfile(transcript_path):
        return None
    try:
        objs = _tail_objects(transcript_path)
        idx = _turn_start_index(objs)
        if idx is None:
            return None
        found = None
        for o in objs[idx + 1:]:
            # 直接扫整行 JSON 文本：不管正文嵌在 text/content/arguments 哪一层都能命中
            raw = json.dumps(o, ensure_ascii=False)
            for m in ASSessment_RE.finditer(raw):
                found = m
        if not found:
            return None
        converged = found.group(1) == "是"
        try:
            conf = float(found.group(2))
        except ValueError:
            return None
        return {"converged": converged, "confidence": conf,
                "reason": found.group(3).strip()[:120]}
    except Exception:
        return None


def is_low(a) -> bool:
    """收敛=否 或 把握度 < 0.7 → 需要提示去调研。"""
    if not a:
        return False
    return (not a.get("converged")) or a.get("confidence", 1.0) < CONFIDENCE_THRESHOLD


def inject_text(pending) -> str:
    """SessionStart 注入的一行提示。"""
    if not pending:
        return ""
    reason = (pending.get("reason") or "").strip()[:70] or "未说明"
    conf = pending.get("confidence", "?")
    return ("<research-pending>\n上次未收敛（把握度 %s，理由：%s）。"
            "按 references/research-trigger.md 先联网/GitHub 查，再答；只提示不阻断。\n"
            "</research-pending>" % (conf, reason))
