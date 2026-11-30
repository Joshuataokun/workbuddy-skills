#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""目标锁 · 状态读写（my-project-card 2.5.0）

数据落在 <工作区>/.workbuddy/goal-state.json：
  core_goal   : 原始目标（用户原话，只读；改口径必须留 supersede 链）
  acceptance  : 验收清单 [{"text", "evidence", "status"}]
  requirements: 当前有效需求 [{"text", "status": active|withdrawn, "reason"}]
  corrections : 用户纠正记录 ["原话"]
  turns       : 自上次复述目标以来经过的助手轮数

只依赖标准库。任何异常返回空/False，绝不抛给 hook。
"""
from __future__ import annotations

import io
import json
import os
import re
import time

REL = os.path.join(".workbuddy", "goal-state.json")
REVIEW_EVERY = 5
CORRECTION_WORDS = (
    "不是这个", "不是我要的", "偏了", "跑偏", "错了", "不对", "我说的是",
    "我改主意", "改成", "撤回", "别做", "不要这个", "重来", "方向不对",
)


def path_of(cwd: str) -> str:
    return os.path.join(cwd, REL)


def empty() -> dict:
    return {"core_goal": "", "acceptance": [], "requirements": [],
            "corrections": [], "turns": 0, "updated": 0}


def load(cwd: str) -> dict:
    try:
        p = path_of(cwd)
        if not os.path.isfile(p):
            return empty()
        d = json.load(io.open(p, encoding="utf-8"))
        if not isinstance(d, dict):
            return empty()
        base = empty()
        base.update(d)
        return base
    except Exception:
        return empty()


def save(cwd: str, data: dict) -> bool:
    try:
        p = path_of(cwd)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        data = dict(data)
        data["updated"] = int(time.time())
        tmp = p + ".tmp"
        with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, p)
        return True
    except Exception:
        return False


def set_goal(cwd: str, text: str) -> bool:
    """首次写入原话；已有目标时必须带 supersede 标记，否则拒绝覆盖。"""
    text = " ".join((text or "").split())
    if not text:
        return False
    d = load(cwd)
    if d.get("core_goal") and d["core_goal"] != text:
        return False
    d["core_goal"] = text
    return save(cwd, d)


def supersede_goal(cwd: str, old: str, new: str, reason: str = "") -> bool:
    d = load(cwd)
    if not d.get("core_goal") or not new:
        return False
    d["requirements"].append({
        "text": d["core_goal"], "status": "withdrawn",
        "reason": reason or ("改为:" + new),
    })
    d["core_goal"] = " ".join(new.split())
    d["turns"] = 0
    return save(cwd, d)


def add_acceptance(cwd: str, text: str) -> bool:
    text = " ".join((text or "").split())
    if not text:
        return False
    d = load(cwd)
    if any(x.get("text") == text for x in d.get("acceptance", [])):
        return False
    d.setdefault("acceptance", []).append(
        {"text": text, "evidence": "", "status": "pending"})
    return save(cwd, d)


def mark_acceptance(cwd: str, text: str, evidence: str = "") -> bool:
    d = load(cwd)
    hit = False
    for x in d.get("acceptance", []):
        if x.get("text") == text:
            x["status"] = "done"
            x["evidence"] = evidence[:300]
            hit = True
    return save(cwd, d) if hit else False


def withdraw(cwd: str, text: str) -> bool:
    d = load(cwd)
    hit = False
    for r in d.get("requirements", []):
        if r.get("text") == text:
            r["status"] = "withdrawn"
            hit = True
    if not hit:
        d.setdefault("requirements", []).append(
            {"text": text, "status": "withdrawn", "reason": "用户撤回"})
    return save(cwd, d)


def add_correction(cwd: str, text: str) -> bool:
    d = load(cwd)
    s = " ".join((text or "").split())[:300]
    if not s or s in d.get("corrections", []):
        return False
    d.setdefault("corrections", []).append(s)
    d["turns"] = 0
    return save(cwd, d)


def is_correction(text: str) -> bool:
    s = (text or "").lower()
    return any(w in s for w in CORRECTION_WORDS)


def bump_turn(cwd: str) -> dict:
    d = load(cwd)
    d["turns"] = int(d.get("turns", 0)) + 1
    save(cwd, d)
    return d


def needs_review(d: dict) -> bool:
    return bool(d.get("core_goal")) and int(d.get("turns", 0)) >= REVIEW_EVERY


def claim_done_without_acceptance(d: dict) -> bool:
    acc = d.get("acceptance") or []
    return bool(acc) and all(x.get("status") == "done" for x in acc) is False


def inject_text(d: dict) -> str:
    """给 SessionStart 注入的提醒文本（空则注入空）。"""
    if not d or not d.get("core_goal"):
        return ""
    lines = ["<goal-lock>", "本空间原话目标（只读，动手前先对照）：" + d["core_goal"]]
    withdrawn = [r for r in d.get("requirements", []) if r.get("status") == "withdrawn"]
    if withdrawn:
        lines.append("已撤回/改过的要求（**不得再执行**）："
                     + "；".join(r.get("text", "")[:60] for r in withdrawn[-5:]))
    pending = [x for x in d.get("acceptance", []) if x.get("status") != "done"]
    if pending:
        lines.append("验收未完成：" + "；".join(x.get("text", "")[:50] for x in pending[:5]))
    if d.get("corrections"):
        lines.append("最近纠正：" + d["corrections"][-1][:100])
    if needs_review(d):
        lines.append("⚠ 已 %d 轮未复述目标：请先把上面的原话目标复述一遍，"
                     "确认当前方向仍对齐，再继续动手。" % d.get("turns", 0))
    lines.append("</goal-lock>")
    return "\n".join(lines)


def clear(cwd: str) -> bool:
    try:
        os.remove(path_of(cwd))
        return True
    except Exception:
        return False
