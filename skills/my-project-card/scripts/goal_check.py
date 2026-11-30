#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""my-project-card 2.5.0 · Stop hook：目标对齐状态更新（只提示、绝不阻断）

对照 Laban et al. 2025（多轮平均掉 39%，早期假设一旦错了就不恢复）与
IntentFlux/StateForge（改主意后旧要求残留，显式维护"当前有效需求"有效但不完全），
在 Stop 时静默做三件只读/轻量写的事：

  1. 数本轮助手轮数写进 goal-state.json；满 5 轮 → 下次 SessionStart 提醒复述目标
  2. 本轮用户消息命中纠正词 → 记一条 correction，turns 归零（强制重新对齐）
  3. 本轮助手出现"已完成/验收通过"但验收清单还有 pending → 记一条未验收提醒

协议：stdout 永远为空、exit 0；任何异常 fail-open；不碰卡片、不删任何文件。
停用：~/.workbuddy/.goal-check-off 存在即静默返回。
"""
from __future__ import annotations

import io
import json
import os
import re
import sys
from collections import deque
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
try:
    import goal_state as gs
except Exception:
    gs = None

HOME = os.path.abspath(os.environ.get("GOAL_CHECK_HOME") or os.path.expanduser("~"))
OFF = os.path.join(HOME, ".workbuddy", ".goal-check-off")
LOG = os.path.join(HOME, ".workbuddy", "pitfalls", "goal-check.log")

DONE_WORDS = ("验收通过", "已完成", "全部完成", "做完了", "已上线", "已发布", "收工")


def log(rec: dict) -> None:
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        # 验收时用 GOAL_CHECK_HOME 指向临时目录，目录可能尚未建
        os.makedirs(os.path.join(HOME, ".workbuddy"), exist_ok=True)
        rec.setdefault("t", datetime.now().strftime("%Y-%m-%dT%H:%M:%S"))
        with io.open(LOG, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        lines = io.open(LOG, encoding="utf-8", errors="replace").read().splitlines()
        if len(lines) > 2000:
            tmp = LOG + ".tmp"
            with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(lines[-400:]) + "\n")
            os.replace(tmp, LOG)
    except Exception:
        pass


def read_tail(path: str, n: int = 600):
    try:
        with io.open(path, encoding="utf-8", errors="replace") as f:
            lines = deque(f, maxlen=n)
    except Exception:
        return []
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except Exception:
            continue
    return out


def text_of(row: dict) -> str:
    parts = []
    c = row.get("content")
    if isinstance(c, str):
        parts.append(c)
    elif isinstance(c, list):
        for x in c:
            if isinstance(x, dict) and isinstance(x.get("text"), str):
                parts.append(x["text"])
    return " ".join(parts)


def turn_split(rows):
    idx = None
    for i in range(len(rows) - 1, -1, -1):
        if rows[i].get("type") == "message" and rows[i].get("role") == "user":
            idx = i
            break
    if idx is None:
        return [], []
    return rows[:idx], rows[idx:]


def main() -> None:
    if gs is None:
        return
    try:
        raw = sys.stdin.read() or "{}"
        inp = json.loads(raw)
    except Exception:
        return
    if os.path.isfile(OFF):
        return
    cwd = os.path.abspath(str(inp.get("cwd") or os.getcwd()))
    tp = inp.get("transcript_path") or ""
    if not tp or not os.path.isfile(tp):
        return
    # 只管具体工作空间，不碰个人目录/盘符根
    if not os.path.isdir(os.path.join(cwd, ".workbuddy")):
        return
    low = os.path.normcase(cwd)
    for name in ("desktop", "downloads", "documents", "appdata", ".ssh"):
        p = os.path.normcase(os.path.join(HOME, name))
        if low == p or low.startswith(p + os.sep):
            return

    d = gs.load(cwd)
    if not d.get("core_goal"):
        return  # 没锁目标的会话不打扰

    rows = read_tail(tp)
    prev, cur = turn_split(rows)
    cur_user = [x for x in cur if x.get("role") == "user"]
    cur_asst = [x for x in cur if x.get("role") == "assistant"]

    # 1. 数助手轮：本轮多轮往返都算，至少 1
    n = 0
    for o in cur:
        if o.get("type") == "message" and o.get("role") == "assistant":
            n += 1
    if n == 0:
        n = 1
    for _ in range(n):
        d = gs.bump_turn(cwd)

    # 2. 纠正词：一旦出现，清轮数并记原话
    for o in cur_user:
        s = text_of(o)
        if s and gs.is_correction(s):
            gs.add_correction(cwd, s)
            log({"k": "correction", "cwd": cwd, "text": s[:120]})
            d = gs.load(cwd)
            break

    # 3. 声称完成但验收清单没勾全 → 记一次提醒
    claim = any(any(w in text_of(o) for w in DONE_WORDS) for o in cur_asst)
    pending = [x for x in d.get("acceptance", []) if x.get("status") != "done"]
    if claim and pending:
        log({"k": "unverified-claim", "cwd": cwd,
             "pending": [x.get("text", "")[:80] for x in pending[:5]]})

    if gs.needs_review(gs.load(cwd)):
        log({"k": "review-due", "cwd": cwd, "turns": gs.load(cwd).get("turns")})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass  # fail-open：stdout 永远为空，不阻断收工
    sys.exit(0)
